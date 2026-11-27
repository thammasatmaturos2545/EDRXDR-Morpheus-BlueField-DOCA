(() => {
  'use strict';
  const endpoint = '/api/nexus/v1/threat-detections';
  const formatNumber = new Intl.NumberFormat();
  const formatTime = new Intl.DateTimeFormat('en-GB', {timeZone: 'Asia/Bangkok', dateStyle: 'medium', timeStyle: 'medium'});
  const reviewLabels = {new: 'New', acknowledged: 'In review', resolved: 'Resolved'};
  let panel, input, severityFilter, order, summary, rows, pageLabel, previous, next, exportButton, activeRequest;
  let hours, end, data, requestedPage = 1, search = '', scopeLabel = '', scopeAlerts = [];
  let snapshot, byUid = new Map();

  function retainedUid(value) {
    return typeof value === 'string' && /^[a-f0-9]{64}$/.test(value) ? value : null;
  }

  function indexSnapshot(alerts) {
    const matches = new Map();
    for (const alert of alerts) {
      const uid = retainedUid(alert.evidence?.event_uid);
      if (!uid || alert.source !== 'Wazuh') continue;
      // If the snapshot gives more than one alert for a UID, leave it unenriched.
      matches.set(uid, matches.has(uid) ? null : alert);
    }
    return matches;
  }

  function validLevel(value) {
    return Number.isInteger(value) && value >= 0 && value <= 15;
  }

  function detailFor(event) {
    const snapshotAlert = scopeLabel ? event.snapshotAlert : byUid.get(retainedUid(event.event_uid));
    const liveLevel = snapshotAlert?.evidence?.wazuh_level;
    const level = validLevel(event.rule_level) ? event.rule_level : validLevel(liveLevel) ? liveLevel : null;
    return {snapshotAlert, level, reviewStatus: reviewLabels[snapshotAlert?.status] || ''};
  }

  function severity(level) {
    if (!validLevel(level)) return 'unknown';
    if (level >= 12) return 'critical';
    if (level >= 7) return 'high';
    if (level >= 4) return 'medium';
    return level ? 'low' : 'info';
  }

  function cell(row, value) {
    const td = row.insertCell();
    td.textContent = value || '—';
    return td;
  }

  function displayTime(value) {
    const date = new Date(value);
    return Number.isFinite(date.getTime()) ? formatTime.format(date) : '—';
  }


  let dfpEvidence = new Map();
  let dfpState = 'unavailable';
  let dfpFetchedAt = 0;
  const dfpModel =
    'b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e';

  function validDfpEvidence(score) {
    return score &&
      typeof score.raw_anomaly_score === 'number' &&
      Number.isFinite(score.raw_anomaly_score) &&
      score.raw_anomaly_score >= 0 &&
      score.model_sha256 === dfpModel &&
      score.score_origin === 'step120_store' &&
      score.gpu_backend === 'native_morpheus_dfp' &&
      score.score_scope === 'subject_5min_window' &&
      score.ai_status === 'experimental_gpu_scored_uncalibrated' &&
      score.ai_severity === null &&
      score.ai_risk_level === null &&
      score.source_coverage_accepted === false &&
      score.source_sync_completeness_validated === false &&
      score.eligibility_policy_approved === false &&
      Number.isSafeInteger(score.window_revision) &&
      score.window_revision > 0 &&
      typeof score.window_start_utc === 'string' &&
      Number.isFinite(Date.parse(score.window_start_utc));
  }

  async function loadDfpEvidence(events, controller) {
    dfpEvidence = new Map();
    dfpState = 'loading';
    dfpFetchedAt = 0;
    const ids = [...new Set(events.map(
      event => retainedUid(event.event_uid)
    ).filter(Boolean))];
    if (!ids.length) {
      dfpState = 'available';
      dfpFetchedAt = Date.now();
      return;
    }
    try {
      const response = await fetch(
        '/api/nexus/v1/dfp-step120-store-event-scores',
        {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          credentials: 'same-origin',
          cache: 'no-store',
          redirect: 'error',
          signal: controller.signal,
          body: JSON.stringify({event_uids: ids})
        }
      );
      if (!response.ok) throw new Error('DFP unavailable');
      const result = await response.json();
      if (controller !== activeRequest) return;
      if (result.source !== 'step120_dynamic_store' ||
          result.experimental !== true ||
          result.calibrated !== false ||
          result.source_gates_approved !== false ||
          !Array.isArray(result.statuses) ||
          result.statuses.length !== ids.length ||
          !Array.isArray(result.scores)) {
        throw new Error('Invalid DFP response');
      }

      const mapped = new Map();
      for (const item of result.statuses) {
        if (!item || !ids.includes(item.event_uid) ||
            mapped.has(item.event_uid) ||
            !['scored_snapshot','pending_window','not_in_store']
              .includes(item.status)) {
          throw new Error('Invalid DFP status');
        }
        mapped.set(item.event_uid, {status: item.status});
      }
      const seen = new Set();
      for (const score of result.scores) {
        if (!validDfpEvidence(score) ||
            !ids.includes(score.event_uid) ||
            mapped.get(score.event_uid)?.status !== 'scored_snapshot' ||
            seen.has(score.event_uid)) {
          throw new Error('Invalid DFP score');
        }
        seen.add(score.event_uid);
        mapped.set(score.event_uid, {status: 'scored_snapshot', score});
      }
      for (const [uid, item] of mapped) {
        if (item.status === 'scored_snapshot' && !seen.has(uid)) {
          throw new Error('Missing DFP score');
        }
      }
      dfpEvidence = mapped;
      dfpState = 'available';
      dfpFetchedAt = Date.now();
    } catch {
      if (controller !== activeRequest) return;
      dfpEvidence = new Map();
      dfpState = 'unavailable';
    }
  }

  function addDfpCells(row, event) {
    const evidenceCell = cell(row, 'Evidence unavailable');
    const riskCell = cell(row, 'Not assessed');
    const riskNote = document.createElement('div');
    riskNote.className = 'cell-secondary';
    riskNote.textContent = 'Calibration pending';
    riskCell.appendChild(riskNote);

    const uid = retainedUid(event.event_uid);
    if (!uid) {
      evidenceCell.textContent = 'No verified Event UID';
      return;
    }
    if (dfpState === 'scope_not_enriched') {
      evidenceCell.textContent = 'No DFP enrichment for this snapshot filter';
      return;
    }
    if (dfpState !== 'available') return;
    if (Date.now() - dfpFetchedAt > 45000) {
      evidenceCell.textContent = 'Evidence stale';
      return;
    }
    const item = dfpEvidence.get(uid);
    if (item?.status === 'pending_window') {
      evidenceCell.textContent = 'Pending window / inference';
      return;
    }
    if (!item?.score) {
      evidenceCell.textContent = 'No stored DFP score';
      return;
    }
    const score = item.score;
    const value = document.createElement('strong');
    value.textContent = 'Raw DFP: ' + score.raw_anomaly_score.toPrecision(6);
    const origin = document.createElement('div');
    origin.className = 'cell-secondary';
    origin.textContent = 'H100 · Experimental · 5-minute window';
    const windowInfo = document.createElement('div');
    windowInfo.className = 'cell-secondary mono';
    windowInfo.textContent =
      score.window_start_utc + ' · revision ' + score.window_revision;
    const modelInfo = document.createElement('div');
    modelInfo.className = 'cell-secondary mono';
    modelInfo.textContent = 'Model ' + score.model_sha256.slice(0, 12) + '…';
    evidenceCell.replaceChildren(value, origin, windowInfo, modelInfo);
  }

  function show(result) {
    data = result;
    if (!result) {
      dfpEvidence = new Map();
      dfpState = "loading";
    } else if (scopeLabel) {
      dfpEvidence = new Map();
      dfpState = "scope_not_enriched";
    }
    rows.replaceChildren();
    previous.disabled = !result || result.page <= 1;
    next.disabled = !result || result.page >= result.pages;
    exportButton.disabled = !result || result.events.length === 0;
    pageLabel.textContent = result ? `Page ${formatNumber.format(result.page)} of ${formatNumber.format(result.pages)}` : '—';
    if (!result) return;
    const start = result.total ? (result.page - 1) * 25 + 1 : 0;
    summary.textContent = result.total
      ? `${formatNumber.format(result.total)} RESULTS · Showing ${formatNumber.format(start)}–${formatNumber.format(start + result.events.length - 1)}`
      : '0 RESULTS · No detections match these filters';
    severityFilter.disabled = Boolean(scopeLabel) || !result.has_rule_levels;
    severityFilter.title = result.has_rule_levels ? 'Filter by stored Wazuh rule level' : 'Wazuh rule level is available only for matching recent alerts';
    for (const event of result.events) {
      const row = rows.insertRow();
      const detail = detailFor(event);
      const label = severity(detail.level);
      const badge = document.createElement('span');
      badge.className = `tag ${label}`;
      badge.textContent = label === 'unknown' ? 'Unknown' : label[0].toUpperCase() + label.slice(1);
      cell(row, '').replaceChildren(badge);
      addDfpCells(row, event);
      const description = cell(row, event.description);
      if (event.event_uid) {
        const uid = document.createElement('span');
        uid.className = 'cell-secondary mono';
        uid.textContent = event.event_uid;
        description.appendChild(uid);
      }
      cell(row, event.agent_name && event.agent_id ? `${event.agent_name} (${event.agent_id})` : event.agent_name || event.agent_id);
      cell(row, event.rule_id);
      cell(row, detail.reviewStatus);
      cell(row, displayTime(event.timestamp_utc));
      const action = cell(row, '');
      if (detail.snapshotAlert?.id) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'link-button';
        button.dataset.action = 'alert-detail';
        button.dataset.id = detail.snapshotAlert.id;
        button.textContent = 'Details';
        button.setAttribute('aria-label', `Details for ${event.description || 'Wazuh alert'}`);
        action.replaceChildren(button);
      }
    }
  }

  function showScopedPage(page) {
    const term = search.toLowerCase();
    const alerts = scopeAlerts.filter(alert => [alert.title, alert.description, alert.host, alert.ip,
      alert.rule_id, alert.evidence?.event_uid].some(value => typeof value === 'string' && value.toLowerCase().includes(term)));
    const sign = order.value === 'oldest' ? 1 : -1;
    alerts.sort((a, b) => sign * (Date.parse(a.last_seen) - Date.parse(b.last_seen)));
    const pages = Math.max(1, Math.ceil(alerts.length / 25));
    const index = Math.min(page, pages);
    requestedPage = index;
    show({total: alerts.length, page: index, pages, has_rule_levels: false,
      events: alerts.slice((index - 1) * 25, index * 25).map(alert => ({
        snapshotAlert: alert, event_uid: retainedUid(alert.evidence?.event_uid), timestamp_utc: alert.last_seen,
        rule_id: alert.rule_id, agent_name: alert.host, description: alert.title,
      }))});
  }

  async function load(page, fresh = false) {
    if (scopeLabel) { showScopedPage(page); return; }
    if (fresh) end = undefined;
    requestedPage = page;
    activeRequest?.abort();
    const controller = new AbortController();
    activeRequest = controller;
    const params = new URLSearchParams({hours: String(hours), page: String(page), search,
      severity: severityFilter.disabled ? 'all' : severityFilter.value, sort: order.value});
    if (end) params.set('end', String(end));
    show(null);
    summary.textContent = 'Loading retained detections…';
    const deadline = setTimeout(() => controller.abort(), 20000);
    try {
      const response = await fetch(`${endpoint}?${params}`, {
        credentials: 'same-origin', cache: 'no-store', redirect: 'error', signal: controller.signal
      });
      if (!response.ok) throw new Error(response.status === 401 ? 'Sign in to view retained detections.' : 'Retained detections unavailable. Use Refresh to retry.');
      const result = await response.json();
      if (controller !== activeRequest) return;
      if (result.schema !== 'nexus-retained-detections-v1' || result.hours !== hours || result.page_size !== 25
          || !Number.isSafeInteger(result.total) || result.total < 0 || !Number.isSafeInteger(result.end)
          || result.pages !== Math.max(1, Math.ceil(result.total / 25)) || result.page !== Math.min(page, result.pages)
          || !Array.isArray(result.events) || result.events.length > 25) throw new Error('Retained detections response is invalid.');
      await loadDfpEvidence(result.events, controller);
      if (controller !== activeRequest) return;
      end = result.end;
      show(result);
    } catch (error) {
      if (controller !== activeRequest) return;
      show(null);
      summary.textContent = error.name === 'AbortError' ? 'Request timed out. Use Refresh to retry.' : error.message;
    } finally {
      clearTimeout(deadline);
      if (controller === activeRequest) activeRequest = undefined;
    }
  }

  function exportPage() {
    if (!data?.events.length) return;
    const columns = ['timestamp_utc', 'rule_level', 'rule_id', 'agent_id', 'agent_name', 'description', 'event_uid', 'review_status'];
    // Guard spreadsheet formula prefixes in text from untrusted Wazuh events.
    const quote = value => {
      const text = String(value ?? '');
      const safe = /^[\s\uFEFF]*[=+@-]|^[\t\r\n]/.test(text) ? "'" + text : text;
      return '"' + safe.replaceAll('"', '""') + '"';
    };
    const exported = data.events.map(event => {
      const detail = detailFor(event);
      return {...event, rule_level: detail.level, review_status: detail.reviewStatus};
    });
    const csv = [columns.join(','), ...exported.map(event => columns.map(field => quote(event[field])).join(','))].join('\r\n');
    const url = URL.createObjectURL(new Blob([csv], {type: 'text/csv;charset=utf-8'}));
    const link = document.createElement('a');
    link.href = url;
    link.download = `nexus-retained-detections-page-${data.page}.csv`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function createPanel() {
    panel = document.createElement('section');
    panel.className = 'panel retained-detections';
    panel.innerHTML = `<div class="panel-header"><div><h2>Detections</h2><p class="panel-subtitle" id="retained-detection-scope">Retained Wazuh alerts · Details where a recent alert matches</p>
      <button class="link-button" type="button" data-action="clear-threat-filter" id="retained-detection-clear" hidden>Clear recent alert filter</button></div>
      <span id="retained-detection-summary" class="result-count" role="status"></span></div>
      <form id="retained-detection-form" class="table-toolbar">
        <div class="table-search"><input id="retained-detection-search" maxlength="128" placeholder="Search descriptions, endpoints, rule IDs or event UIDs…" aria-label="Search retained detections"></div>
        <select class="select" id="retained-detection-severity" aria-label="Wazuh severity">
          <option value="all">All severities</option><option value="critical">Critical</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option><option value="info">Info</option><option value="unknown">Unknown</option>
        </select>
        <select class="select" id="retained-detection-order" aria-label="Sort retained detections"><option value="newest">Newest first</option><option value="oldest">Oldest first</option></select>
        <button class="button" type="submit">Search</button>
      </form>
      <div class="table-wrapper"><table><thead><tr><th scope="col">WAZUH SEVERITY</th><th scope="col">H100 EVIDENCE</th><th scope="col">AI RISK</th><th scope="col">DETECTION</th><th scope="col">ENDPOINT</th><th scope="col">RULE</th><th scope="col">REVIEW STATUS</th><th scope="col">TIME (ICT)</th><th scope="col"><span class="sr-only">Details</span></th></tr></thead><tbody></tbody></table></div>
      <div class="table-footer"><button class="button" type="button" id="retained-detection-export">Export this page</button>
        <div class="pagination"><button class="button" type="button" id="retained-detection-prev">Previous</button><span id="retained-detection-page"></span><button class="button" type="button" id="retained-detection-next">Next</button></div>
      </div>`;
    const byId = id => panel.querySelector('#retained-detection-' + id);
    [input, severityFilter, order, summary, pageLabel, previous, next, exportButton] =
      ['search', 'severity', 'order', 'summary', 'page', 'prev', 'next', 'export'].map(byId);
    rows = panel.querySelector('tbody');
    byId('form').addEventListener('submit', event => {
      event.preventDefault();
      event.stopPropagation();
      search = input.value.trim();
      load(1);
    });
    severityFilter.addEventListener('change', () => load(1));
    order.addEventListener('change', () => load(1));
    previous.addEventListener('click', () => { if (data?.page > 1) load(data.page - 1); });
    next.addEventListener('click', () => { if (data && data.page < data.pages) load(data.page + 1); });
    exportButton.addEventListener('click', exportPage);
  }

  window.setInterval(() => {
    if (panel?.isConnected && !document.hidden &&
        !activeRequest && !scopeLabel) {
      load(requestedPage, requestedPage === 1);
    }
  }, 20000);

  window.NexusThreatHistory = {
    mount(target, selectedHours, snapshotAlerts, context) {
      if (!target) {
        if (activeRequest) {
          const previousRequest = activeRequest;
          activeRequest = undefined;
          previousRequest.abort();
        }
        return;
      }
      if (!panel) createPanel();
      target.appendChild(panel);
      const updated = snapshot !== snapshotAlerts;
      if (updated) {
        snapshot = snapshotAlerts;
        byUid = indexSnapshot(snapshotAlerts);
      }
      const label = context?.label || '';
      const newScope = scopeLabel !== label;
      scopeLabel = label;
      scopeAlerts = context?.alerts || [];
      panel.querySelector('#retained-detection-scope').textContent = scopeLabel || 'Retained Wazuh alerts · Details where a recent alert matches';
      panel.querySelector('#retained-detection-clear').hidden = !scopeLabel;
      if (newScope) {
        activeRequest?.abort();
        activeRequest = undefined;
        input.value = search = '';
        severityFilter.value = 'all';
        requestedPage = 1;
      }
      if (scopeLabel) {
        hours = selectedHours;
        showScopedPage(requestedPage);
      } else if (newScope || hours !== selectedHours) {
        hours = selectedHours;
        load(1, true);
      } else if (updated && data) {
        show(data);
      } else if (!data && !activeRequest && !summary.textContent) {
        load(requestedPage);
      } else if (!data && !activeRequest && summary.textContent === 'Loading retained detections…') {
        load(requestedPage);
      }
    },
    refresh() { if (panel?.isConnected) load(1, true); },
    search(value) {
      if (!panel?.isConnected || scopeLabel) return;
      input.value = search = value.trim().slice(0, 128);
      load(1);
    },
  };
})();
