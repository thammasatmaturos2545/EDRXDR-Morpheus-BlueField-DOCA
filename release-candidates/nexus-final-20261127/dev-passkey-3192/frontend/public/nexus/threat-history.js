(() => {
  'use strict';
  const endpoint = '/api/nexus/v1/threat-detections';
  const formatNumber = new Intl.NumberFormat();
  const formatTime = new Intl.DateTimeFormat('en-GB', {timeZone: 'Asia/Bangkok', dateStyle: 'medium', timeStyle: 'medium'});
  const reviewLabels = {new: 'New', acknowledged: 'In review', resolved: 'Resolved'};
  let panel, input, severityFilter, order, summary, rows, pageLabel, previous, next, exportButton, activeRequest;
  let hours, end, data, requestedPage = 1, search = '', scopeLabel = '', scopeAlerts = [];
  let snapshot, byUid = new Map();
  let manualInFlight = false;
  let manualOutcomeUnknown = false;
  let manualReceiptNotice;

  function syncManualControls() {
    panel?.querySelectorAll('[data-nexus-manual]').forEach(button => {
      button.disabled =
        manualInFlight ||
        manualOutcomeUnknown ||
        button.dataset.nexusManualLocked === '1';
    });
  }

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

  function validRiskDevice(evidence) {
    const lineage = evidence?.lineage;
    if (!lineage) return false;

    if (evidence.inference_device === 'cpu') {
      return evidence.inference_backend === 'native_morpheus_dfp_cpu' &&
        evidence.gpu_inference_executed === false &&
        !Object.hasOwn(evidence, 'gpu_backend') &&
        typeof lineage.cpu_evidence_sha256 === 'string' &&
        /^[0-9a-f]{64}$/.test(lineage.cpu_evidence_sha256) &&
        lineage.score_artifact_files_rehashed === true &&
        !Object.hasOwn(lineage, 'experimental_job_scope_sha256');
    }

    return !Object.hasOwn(evidence, 'inference_device') &&
      !Object.hasOwn(evidence, 'inference_backend') &&
      !Object.hasOwn(evidence, 'gpu_inference_executed') &&
      !Object.hasOwn(lineage, 'cpu_evidence_sha256');
  }

  async function loadDfpEvidence(events, controller) {
    if (controller !== activeRequest || controller.signal.aborted) return;
    dfpEvidence = new Map();
    dfpState = 'loading';
    dfpFetchedAt = 0;
    const ids = [...new Set(events.map(event => retainedUid(event.event_uid)).filter(Boolean))];
    if (!ids.length) { dfpState = 'available'; dfpFetchedAt = Date.now(); return; }
    try {
      const response = await fetch('/api/nexus/v1/threat-risk-evidence', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, credentials: 'same-origin',
        cache: 'no-store', redirect: 'error', signal: controller.signal,
        body: JSON.stringify({event_uids: ids})
      });
      if (!response.ok) throw new Error('Risk evidence unavailable');
      const result = await response.json();
      if (controller !== activeRequest || controller.signal.aborted) return;
      if (result.source !== 'threat_risk_evidence_candidate' ||
          result.policy_version !== 'threat-risk-evidence-contract-v0-draft' ||
          result.experimental !== true || result.calibrated !== false || result.production_ready !== false ||
          result.automated_response_allowed !== false || result.snapshot_only !== true ||
          result.continuous_dfp_approved !== false || !Array.isArray(result.items) || result.items.length !== ids.length)
        throw new Error('Invalid risk evidence envelope');
      const mapped = new Map();
      const known = ['agent_model_scope_unverified', 'artifact_file_integrity_not_rechecked',
        'source_and_window_gates_unapproved', 'risk_policy_and_calibration_unapproved',
        'dfp_window_pending', 'no_stored_dfp_score'];
      const hex = value => typeof value === 'string' && /^[0-9a-f]{64}$/.test(value);
      for (const item of result.items) {
        if (!item || !ids.includes(item.event_uid) || mapped.has(item.event_uid) ||
            item.policy_version !== result.policy_version || item.risk_level !== null || item.risk_score !== null ||
            !['not_assessed', 'pending', 'insufficient_evidence'].includes(item.risk_status) ||
            !Array.isArray(item.reasons) || !item.reasons.length || new Set(item.reasons).size !== item.reasons.length ||
            !item.reasons.every(reason => known.includes(reason))) throw new Error('Invalid risk item');
        const evidence = item.evidence;
        if (item.risk_status === 'not_assessed') {
          const lineage = evidence?.lineage;
          if (!evidence || !validRiskDevice(evidence) || typeof evidence.raw_dfp_score !== 'number' || !Number.isFinite(evidence.raw_dfp_score) || evidence.raw_dfp_score < 0 ||
              evidence.model_sha256 !== dfpModel || !Number.isSafeInteger(evidence.window_revision) || evidence.window_revision <= 0 ||
              typeof evidence.window_start_utc !== 'string' || !Number.isFinite(Date.parse(evidence.window_start_utc)) || !lineage ||
              !['window_key_sha256', 'subject_ref_sha256', 'endpoint_ref_sha256', 'result_sha256_reference', 'candidate_sha256_reference'].every(k => hex(lineage[k])) ||
              lineage.store_membership_checked !== true || lineage.store_subject_endpoint_match_checked !== true || lineage.current_window_revision_checked !== true ||
              lineage.agent_model_scope_approved !== false || lineage.artifact_files_rehashed !== false ||
              item.reasons.length !== 4 || !known.slice(0,4).every(reason => item.reasons.includes(reason))) throw new Error('Invalid DFP lineage');
        } else if (evidence !== null || item.reasons.length !== 1 || item.reasons[0] !==
            (item.risk_status === 'pending' ? 'dfp_window_pending' : 'no_stored_dfp_score')) throw new Error('Inconsistent risk status');
        mapped.set(item.event_uid, item);
      }
      dfpEvidence = mapped; dfpState = 'available'; dfpFetchedAt = Date.now();
    } catch {
      if (controller !== activeRequest || controller.signal.aborted) return;
      dfpEvidence = new Map(); dfpState = 'unavailable'; dfpFetchedAt = 0;
    }
  }

  function addDfpCells(row, event) {
    const evidenceCell = cell(row, 'Evidence unavailable');
    const riskCell = cell(row, 'Not assessed');
    const riskNote = document.createElement('div');
    riskNote.className = 'cell-secondary';
    riskNote.textContent = 'Evidence unavailable';
    riskCell.appendChild(riskNote);
    const uid = retainedUid(event.event_uid);
    if (!uid) { evidenceCell.textContent = 'No verified Event UID'; riskNote.textContent = 'No verified Event UID'; return; }
    if (dfpState === 'scope_not_enriched') {
      evidenceCell.textContent = 'No DFP enrichment for this snapshot filter';
      riskNote.textContent = 'Snapshot filter not enriched'; return;
    }
    if (dfpState === 'loading') { riskNote.textContent = 'Checking evidence'; return; }
    if (dfpState !== 'available') return;
    if (Date.now() - dfpFetchedAt > 45000) {
      evidenceCell.textContent = 'Evidence response expired';
      riskNote.textContent = 'Refresh required to recheck evidence'; return;
    }
    const item = dfpEvidence.get(uid);
    if (!item) { riskNote.textContent = 'No verified risk evidence'; return; }
    if (item.risk_status === 'pending') {
      evidenceCell.textContent = 'Pending window / inference'; riskNote.textContent = 'Waiting for DFP evidence'; return;
    }
    if (item.risk_status === 'insufficient_evidence') {
      evidenceCell.textContent = 'No stored DFP score'; riskNote.textContent = 'Insufficient DFP evidence'; return;
    }
    const score = item.evidence;
    const reasons = {
      agent_model_scope_unverified: 'Agent/model scope not approved',
      artifact_file_integrity_not_rechecked: 'Artifact files not rechecked',
      source_and_window_gates_unapproved: 'Source/window gates not approved',
      risk_policy_and_calibration_unapproved: 'Risk policy/calibration not approved'
    };
    riskNote.textContent = item.reasons.map(reason => reasons[reason]).join(' · ');
    const value = document.createElement('strong');
    value.textContent = 'Raw DFP: ' + score.raw_dfp_score.toPrecision(6);
    const origin = document.createElement('div'); origin.className = 'cell-secondary';
    origin.textContent = score.inference_device === 'cpu'
      ? 'CPU · Experimental snapshot · 5-minute window'
      : 'H100 · Experimental snapshot · 5-minute window';
    const windowInfo = document.createElement('div'); windowInfo.className = 'cell-secondary mono';
    windowInfo.textContent = score.window_start_utc + ' · revision ' + score.window_revision;
    const modelInfo = document.createElement('div'); modelInfo.className = 'cell-secondary mono';
    modelInfo.textContent = 'Model ' + score.model_sha256.slice(0,12) + '…';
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
      addRealResponsePreview(action, event);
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


  function createResponsePreviewLab() {
    const root = document.createElement('section');
    root.className = 'panel section-gap';
    root.id = 'response-preview-lab';

    const title = document.createElement('h2');
    title.textContent = 'Manual Response Preview';

    const note = document.createElement('p');
    note.className = 'panel-subtitle';
    note.textContent =
      'Development MOCK ONLY. No live endpoint actions.';

    const label = document.createElement('label');
    label.textContent = 'Mock Alert / Target Agent';

    const select = document.createElement('select');
    select.id = 'response-preview-mock-agent';
    select.className = 'select';
    label.htmlFor = select.id;

    for (const [value, text] of [
      ['a', 'Agent007 - Mock Offline'],
      ['b', 'Agent008 - Mock Online']
    ]) {
      const option = document.createElement('option');
      option.value = value;
      option.textContent = text;
      select.appendChild(option);
    }

    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'button';
    button.textContent = 'Preview Response';

    const output = document.createElement('div');
    output.setAttribute('role', 'status');
    output.setAttribute('aria-live', 'polite');

    const blocked = document.createElement('button');
    blocked.type = 'button';
    blocked.className = 'button';
    blocked.disabled = true;
    blocked.textContent = 'Block IP - Disabled';

    let generation = 0;

    select.addEventListener('change', () => {
      generation++;
      output.replaceChildren();
      button.disabled = false;
    });

    button.addEventListener('click', async () => {
      const version = ++generation;
      const eventUid = select.value.repeat(64);

      button.disabled = true;
      output.textContent = 'Checking mock preview...';

      try {
        const response = await fetch(
          '/api/nexus/v1/alert-response-preview',
          {
            method: 'POST',
            credentials: 'same-origin',
            cache: 'no-store',
            redirect: 'error',
            signal: AbortSignal.timeout(5000),
            headers: {
              'Content-Type': 'application/json'
            },
            body: JSON.stringify({
              event_uid: eventUid
            })
          }
        );

        const result = await response.json();

        if (
          version !== generation ||
          !root.isConnected
        ) return;

        if (
          !response.ok ||
          result.ok !== true ||
          result.mode !== 'mock' ||
          result.event_uid !== eventUid ||
          result.preview_only !== true ||
          result.dispatch_allowed !== false ||
          result.automated_response_allowed !== false ||
          result.agent_id !== (
            eventUid === 'a'.repeat(64) ? '007' : '008'
          ) ||
          result.source_ip !== (
            eventUid === 'a'.repeat(64)
              ? '192.0.2.10'
              : '198.51.100.20'
          ) ||
          result.agent_status !== (
            eventUid === 'a'.repeat(64)
              ? 'offline'
              : 'online'
          )
        ) {
          throw new Error('PREVIEW_UNAVAILABLE');
        }

        output.replaceChildren();

        const fields = [
          ['Mode', 'MOCK - Preview only'],
          ['Event UID', result.event_uid],
          ['Source IP', result.source_ip],
          ['Target Agent', result.agent_id],
          ['Agent Status', result.agent_status + ' (Mock)'],
          ['Firewall Dispatch', 'Disabled'],
          ['Automated Response', 'OFF']
        ];

        for (const [key, value] of fields) {
          const line = document.createElement('div');
          const heading = document.createElement('strong');

          heading.textContent = key + ': ';

          line.appendChild(heading);
          line.appendChild(
            document.createTextNode(String(value))
          );

          output.appendChild(line);
        }

      } catch {
        if (version === generation && root.isConnected) {
          output.textContent =
            'Mock preview unavailable. No action executed.';
        }
      } finally {
        if (version === generation) {
          button.disabled = false;
        }
      }
    });

    root.append(
      title,
      note,
      label,
      select,
      button,
      output,
      blocked
    );

    return root;
  }


  function addRealResponsePreview(action, event) {
    const uid = event.event_uid;

    if (
      typeof uid !== 'string' ||
      !/^[a-f0-9]{64}$/.test(uid)
    ) return;

    const selectedAgent = event.agent_id;

    const authorizedAgent = id =>
      ['007', '008'].includes(id) &&
      (!selectedAgent || selectedAgent === id);

    if (
      selectedAgent &&
      !authorizedAgent(selectedAgent)
    ) return;

    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'link-button';
    button.textContent = 'Response Preview';

    const output = document.createElement('div');
    output.setAttribute('role', 'status');
    output.setAttribute('aria-live', 'polite');

    button.addEventListener('click', async ev => {
      ev.preventDefault();
      ev.stopPropagation();

      button.disabled = true;
      output.textContent = 'Verifying alert identity...';

      try {
        const response = await fetch(
          '/api/nexus/v1/real-alert-response-preview',
          {
            method: 'POST',
            credentials: 'same-origin',
            cache: 'no-store',
            redirect: 'error',
            signal: AbortSignal.timeout(50000),
            headers: {
              'Content-Type': 'application/json'
            },
            body: JSON.stringify({
              event_uid: uid
            })
          }
        );

        const result = await response.json();

        if (
          result.mode === 'dev_journal_safety_only' &&
          result.reason === 'RECOVERY_REVIEW_REQUIRED' &&
          result.dispatch_executed === false &&
          result.dispatch_allowed === false
        ) {
          if (!output.isConnected) return;

          output.textContent =
            'Recovery required: unresolved endpoint request. ' +
            'Block IP and Unblock IP are locked. ' +
            'No action dispatched.';

          output.style.color = '#fbbf24';
          return;
        }


        if (!output.isConnected) return;

        const evidence = result.evidence;

        const ipv4 = value => {
          if (typeof value !== 'string') return false;

          const parts = value.split('.');

          return parts.length === 4 &&
            parts.every(part =>
              /^(0|[1-9][0-9]{0,2})$/.test(part) &&
              Number(part) <= 255
            );
        };

        if (
          response.status === 422 &&
          result.ok === false &&
          result.reason === 'SOURCE_IP_PROTECTED' &&
          result.preview_only === true &&
          result.dispatch_allowed === false &&
          result.automated_response_allowed === false &&
          evidence?.event_uid === uid &&
          authorizedAgent(evidence?.agent_id) &&
          evidence?.identity_verified === true &&
          evidence?.source_ip_protected === true &&
          evidence?.response_authorized === false &&
          evidence?.source_ip_field === 'src_ip' &&
          ipv4(evidence.source_ip) &&
          (evidence.endpoint_ip === null ||
           ipv4(evidence.endpoint_ip))
        ) {
          output.replaceChildren();

          const fields = [
            ['Alert Identity', 'Verified'],
            ['Source IP', evidence.source_ip],
            ['Target Agent', evidence.agent_id],
            ['Endpoint IP', evidence.endpoint_ip ?? 'Unavailable'],
            ['Source Field', 'data.srcip'],
            ['Response Policy', 'Protected IP'],
            ['Firewall Dispatch', 'Disabled'],
            ['Auto Block', 'Disabled']
          ];

          for (const [key, value] of fields) {
            const line = document.createElement('div');
            const label = document.createElement('strong');

            label.textContent = key + ': ';

            line.append(
              label,
              document.createTextNode(String(value))
            );

            output.appendChild(line);
          }

          const warning = document.createElement('p');

          warning.textContent =
            'Protected IP - Blocking prohibited';

          warning.style.color = '#fbbf24';

          output.appendChild(warning);

          for (const operation of ['Block IP', 'Unblock IP']) {
            const control = document.createElement('button');

            control.type = 'button';
            control.className = 'button';
            control.textContent = operation;
            control.disabled = true;
            control.title = 'Protected IP';

            output.appendChild(control);
          }

          return;
        }


        if (
          !response.ok ||
          result.ok !== true ||
          result.mode !== 'real-alert-preview' ||
          result.event_uid !== uid ||
          !authorizedAgent(result.agent_id) ||
          result.preview_only !== true ||
          result.dispatch_allowed !== false ||
          result.automated_response_allowed !== false ||
          result.source_ip_field !== 'src_ip' ||
          result.agent_mapping_verified !== true
        ) {
          throw new Error('PREVIEW_UNAVAILABLE');
        }

        output.replaceChildren();

        const fields = [
          ['Source IP', result.source_ip],
          ['Target Agent', result.agent_id],
          ['Agent Status', result.agent_status],
          ['Source Field', 'data.srcip'],
          ['Event UID', result.event_uid],
          ['Mode', 'Verified alert preview only'],
          ['Firewall Dispatch', 'Disabled']
        ];

        for (const [key, value] of fields) {
          const line = document.createElement('div');
          const label = document.createElement('strong');

          label.textContent = key + ': ';

          line.append(
            label,
            document.createTextNode(String(value))
          );

          output.appendChild(line);
        }

        const note = document.createElement('p');

        note.textContent =
          'Source IP is evidence, not proof of malicious activity.';

        output.appendChild(note);

        const review = result.live_lab_review;

        const eligible = Boolean(
          review &&
          review.eligible_for_review === true &&
          review.confirmation_required === true &&
          review.dispatch_allowed === false &&
          review.automated_response_allowed === false &&
          result.identity_match === 'exact_event_uid' &&
          result.agent_id === '007' &&
          result.agent_status === 'online' &&
          ['192.0.2.10', '198.51.100.20'].includes(result.source_ip)
        );

        const eligibility = document.createElement('p');

        eligibility.textContent = eligible
          ? 'Controlled Demo: Agent007 - Endpoint approval required.'
          : 'Live response unavailable for this alert.';

        output.appendChild(eligibility);

        if (eligible) {
          const controls = document.createElement('div');

          const feedback = document.createElement('p');
          feedback.setAttribute('role', 'status');
          feedback.setAttribute('aria-live', 'polite');

          const blockButton = document.createElement('button');
          const unblockButton = document.createElement('button');

          blockButton.type = 'button';
          unblockButton.type = 'button';

          blockButton.className = 'button';
          unblockButton.className = 'button';

          blockButton.textContent = 'Block IP';
          unblockButton.textContent = 'Unblock IP';

          let busy = false;
          let locked = false;

          blockButton.dataset.nexusManual = '1';
          unblockButton.dataset.nexusManual = '1';

          function publishFeedback(message) {
            feedback.textContent = message;

            manualReceiptNotice.textContent =
              message +
              ' | Agent: ' + result.agent_id +
              ' | IP: ' + result.source_ip +
              ' | Event UID: ' + uid +
              ' | Time: ' + formatTime.format(new Date());

            manualReceiptNotice.hidden = false;
          }

          async function requestManual(body, timeout = 60000) {
            const response = await fetch(
              '/api/nexus/v1/live008-alert-manual',
              {
                method: 'POST',
                credentials: 'same-origin',
                cache: 'no-store',
                redirect: 'error',
                signal: AbortSignal.timeout(timeout),
                headers: {
                  'Content-Type': 'application/json',
                  'X-Nexus-Live-Manual': '1'
                },
                body: JSON.stringify(body)
              }
            );

            const result = await response.json();

            if (
              !response.ok ||
              result.ok !== true ||
              result.production_approved !== false ||
              result.automated_response_allowed !== false
            ) {
              
              if (
                result.reason === 'RECOVERY_REVIEW_REQUIRED' &&
                result.dispatch_executed === false &&
                result.production_approved === false &&
                result.automated_response_allowed === false
              ) {
                throw new Error('RECOVERY_REVIEW_REQUIRED');
              }

              throw new Error('MANUAL_RESPONSE_DENIED');

            }

            return result;
          }

          async function executeManual(operation) {
            if (busy || locked || manualInFlight ||
                manualOutcomeUnknown ||
                !output.isConnected) return;

            manualInFlight = true;
            syncManualControls();

            busy = true;
            blockButton.disabled = true;
            unblockButton.disabled = true;

            let confirming = false;

            publishFeedback('Verifying alert and policy...');

            try {
              const prepared = await requestManual({
                action: 'prepare',
                operation,
                event_uid: uid
              });

              if (
                prepared.mode !== 'alert_bound_manual_confirmation' ||
                prepared.event_uid !== uid ||
                prepared.agent_id !== result.agent_id ||
                prepared.ip !== result.source_ip ||
                prepared.operation !== operation ||
                prepared.duration_seconds !== 300 ||
                !Number.isInteger(prepared.expires_in) ||
                prepared.expires_in <= 0 ||
                prepared.expires_in > 60 ||
                prepared.dispatch_executed !== false ||
                typeof prepared.confirmation_id !== 'string' ||
                !/^[a-f0-9]{64}$/.test(prepared.confirmation_id)
              ) {
                throw new Error('INVALID_CONFIRMATION');
              }

              const confirmed = output.isConnected &&
                window.confirm(
                  `${operation.toUpperCase()} IP ${prepared.ip}\n` +
                  `Target Agent: ${prepared.agent_id}\n` +
                  `Event UID: ${uid}\n` +
                  `Block duration: 300 seconds\n\n` +
                  'Confirm manual response?'
                );

              if (!confirmed || !output.isConnected) {
                const cancelled = await requestManual({
                  action: 'cancel',
                  confirmation_id: prepared.confirmation_id
                });

                if (
                  cancelled.reason !== 'CONFIRMATION_CANCELLED' ||
                  cancelled.dispatch_executed !== false
                ) {
                  throw new Error('CANCEL_NOT_VERIFIED');
                }

                publishFeedback(
                  'Cancelled - No action executed.'
                );

                return;
              }

              confirming = true;

              publishFeedback(
                'Waiting for verified endpoint receipt...'
              );

              const receipt = await requestManual({
                action: 'confirm',
                confirmation_id: prepared.confirmation_id
              }, 250000);

              if (
                receipt.mode !== 'live_lab_manual' ||
                receipt.event_uid !== uid ||
                receipt.agent_id !== result.agent_id ||
                receipt.ip !== result.source_ip ||
                receipt.operation !== operation ||
                receipt.blocked !== (operation === 'block') ||
                typeof receipt.firewall_changed !== 'boolean' ||
                receipt.endpoint_execution_confirmed !== true ||
                receipt.reason !== 'ENDPOINT_EXECUTION_VERIFIED' ||
                typeof receipt.request_id !== 'string' ||
                !/^[a-f0-9]{32}$/.test(receipt.request_id)
              ) {
                throw new Error('UNVERIFIED_RECEIPT');
              }

              publishFeedback(
                'ENDPOINT VERIFIED - ' +
                (receipt.blocked ? 'BLOCKED' : 'UNBLOCKED') +
                ' | Request ID: ' + receipt.request_id
              );

              feedback.style.color = '#4ade80';

            } catch (error) {
              locked = true;

              if (confirming) manualOutcomeUnknown = true;

              if (
                !confirming &&
                error instanceof Error &&
                error.message === 'RECOVERY_REVIEW_REQUIRED'
              ) {
                publishFeedback(
                  'Recovery required - unresolved endpoint request. ' +
                  'Block and Unblock are locked. No action dispatched.'
                );
                feedback.style.color = '#fbbf24';
                return;
              }

              publishFeedback(confirming
                ? 'Outcome not verified. Do not retry. Review endpoint status.'
                : 'Manual response unavailable. No confirmation submitted.'
              );

              feedback.style.color = '#fbbf24';

            } finally {
              busy = false;
              manualInFlight = false;

              blockButton.dataset.nexusManualLocked =
                locked ? '1' : '0';

              unblockButton.dataset.nexusManualLocked =
                locked ? '1' : '0';

              syncManualControls();
            }
          }

          blockButton.addEventListener('click', ev => {
            ev.preventDefault();
            ev.stopPropagation();
            void executeManual('block');
          });

          unblockButton.addEventListener('click', ev => {
            ev.preventDefault();
            ev.stopPropagation();
            void executeManual('unblock');
          });

          controls.append(
            blockButton,
            unblockButton,
            feedback
          );

          output.appendChild(controls);
          syncManualControls();

          return;
        }







        const blocked = document.createElement('button');
        blocked.type = 'button';
        blocked.disabled = true;
        blocked.className = 'button';

        blocked.textContent = eligible
          ? 'Block IP - Awaiting Live Bridge'
          : 'Block IP - Disabled';

        blocked.title =
          'Real dispatch remains disabled until live validation.';

        
        output.appendChild(blocked);

        if (eligible) {
          const statusButton = document.createElement('button');

          statusButton.type = 'button';
          statusButton.className = 'button';
          statusButton.textContent = 'Check Live Firewall Status';

          const statusOutput = document.createElement('div');

          statusOutput.setAttribute('role', 'status');

          statusButton.addEventListener('click', async event => {
            event.preventDefault();
            event.stopPropagation();

            statusButton.disabled = true;
            statusOutput.textContent = 'Checking Agent008...';

            try {
              const response = await fetch(
                '/api/nexus/v1/live008-status',
                {
                  method: 'POST',
                  credentials: 'same-origin',
                  cache: 'no-store',
                  redirect: 'error',
                  signal: AbortSignal.timeout(200000),
                  headers: {
                    'Content-Type': 'application/json',
                    'X-Nexus-Live-Status': '1'
                  },
                  body: JSON.stringify({
                    operation: 'status'
                  })
                }
              );

              const data = await response.json();

              if (
                !response.ok ||
                data.ok !== true ||
                data.mode !== 'live_lab_status' ||
                data.agent_id !== '008' ||
                data.ip !== '192.0.2.10' ||
                data.endpoint_execution_confirmed !== true ||
                data.firewall_changed !== false ||
                data.dispatch_allowed !== false ||
                data.automated_response_allowed !== false ||
                typeof data.blocked !== 'boolean' ||
                !/^[a-f0-9]{32}$/.test(data.request_id)
              ) {
                throw new Error('UNVERIFIED_STATUS');
              }

              statusOutput.textContent =
                'Agent008 | 192.0.2.10 | ' +
                (data.blocked ? 'Blocked' : 'Unblocked') +
                ' | Endpoint verified';

            } catch {
              statusOutput.textContent =
                'Live status unavailable. Check bridge before retrying.';

            } finally {
              statusButton.disabled = false;
            }
          });

          output.append(statusButton, statusOutput);
        }


      } catch {
        if (output.isConnected) {
          output.textContent =
            'Preview unavailable or not authorized. No action executed.';
        }
      } finally {
        button.disabled = false;
      }
    });

    action.append(button, output);
  }

  
function createMockManualResponseLab() {

  const root = document.createElement("fieldset");

  root.style.padding = "16px";
  root.style.margin = "16px 0";
  root.style.border = "1px solid #64748b";

  const legend = document.createElement("legend");
  legend.textContent =
    "Manual Response Lab - SIMULATION ONLY";

  root.appendChild(legend);

  function text(value) {
    const p = document.createElement("p");
    p.textContent = value;
    root.appendChild(p);
    return p;
  }

  text("Mock endpoints only. No real firewall commands.");
  text("Auto Block: Disabled");

  const fixtures = [
    {
      event_uid: "a".repeat(64),
      agent_id: "007",
      source_ip: "192.0.2.10"
    },
    {
      event_uid: "b".repeat(64),
      agent_id: "008",
      source_ip: "198.51.100.20"
    }
  ];

  const select = document.createElement("select");

  select.setAttribute("aria-label", "Mock endpoint");

  fixtures.forEach((fixture, index) => {
    const option = document.createElement("option");
    option.value = String(index);
    option.textContent =
      "Mock Agent" + fixture.agent_id;
    select.appendChild(option);
  });

  root.appendChild(select);

  const target = text("");
  const status = text("Status: Not checked");
  const message = text("");

  message.setAttribute("role", "status");

  function button(label) {
    const element = document.createElement("button");
    element.type = "button";
    element.textContent = label;
    element.style.margin = "4px";
    root.appendChild(element);
    return element;
  }

  const check = button("Check Status");
  const block = button("Block IP (Mock)");
  const unblock = button("Unblock IP (Mock)");
  const confirm = button("Confirm (Mock)");
  const cancel = button("Cancel");

  let busy = false;
  let known = false;
  let blocked = false;
  let pending = null;

  function selected() {
    return fixtures[Number(select.value)];
  }

  function render() {
    const fixture = selected();

    target.textContent =
      "Agent: " + fixture.agent_id +
      " | Source IP: " + fixture.source_ip;

    status.textContent = !known
      ? "Status: Not checked"
      : blocked
        ? "Status: Blocked (Mock)"
        : "Status: Unblocked (Mock)";

    select.disabled = busy || Boolean(pending);
    check.disabled = busy || Boolean(pending);

    block.disabled =
      busy || !known || blocked || Boolean(pending);

    unblock.disabled =
      busy || !known || !blocked || Boolean(pending);

    confirm.hidden = !pending;
    cancel.hidden = !pending;

    confirm.disabled = busy || !pending;
    cancel.disabled = busy || !pending;
  }

  async function request(payload, fixture) {

    const response = await fetch(
      "/api/nexus/v1/mock-manual-response",
      {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify(payload),
        signal: AbortSignal.timeout(10000)
      }
    );

    const data = await response.json();

    if (
      !response.ok ||
      data.ok !== true ||
      data.mode !== "mock-manual-response" ||
      data.simulated !== true ||
      data.dispatch_allowed !== false ||
      data.automated_response_allowed !== false ||
      data.event_uid !== fixture.event_uid ||
      data.agent_id !== fixture.agent_id ||
      data.source_ip !== fixture.source_ip
    ) {
      throw new Error("MOCK_RESPONSE_DENIED");
    }

    return data;
  }

  async function execute(action) {
    if (busy) return;

    busy = true;
    render();

    try {
      await action();
    } catch {
      pending = null;
      known = false;

      message.textContent =
        "Mock response unavailable or denied.";

    } finally {
      busy = false;
      render();
    }
  }

  select.addEventListener("change", () => {
    pending = null;
    known = false;
    blocked = false;
    message.textContent = "";
    render();
  });

  check.addEventListener("click", () =>
    execute(async () => {

      const fixture = selected();

      const data = await request({
        action: "status",
        event_uid: fixture.event_uid
      }, fixture);

      if (typeof data.blocked !== "boolean") {
        throw new Error("INVALID_STATUS");
      }

      known = true;
      blocked = data.blocked;

      message.textContent =
        "Mock status verified.";
    })
  );

  function prepare(operation) {
    return execute(async () => {

      if (!known || pending) {
        throw new Error("STATUS_REQUIRED");
      }

      const fixture = selected();

      const data = await request({
        action: "prepare",
        event_uid: fixture.event_uid,
        operation
      }, fixture);

      if (
        data.confirmation_required !== true ||
        data.operation !== operation ||
        typeof data.confirmation_id !== "string" ||
        !/^[a-f0-9-]{36}$/.test(data.confirmation_id)
      ) {
        throw new Error("INVALID_CONFIRMATION");
      }

      pending = {
        fixture,
        operation,
        confirmation_id: data.confirmation_id,
        expires_at: Date.now() + 60000
      };

      message.textContent =
        "Confirm MOCK " + operation +
        " on Agent" + fixture.agent_id +
        " for " + fixture.source_ip +
        ". Confirmation expires in 60 seconds.";
    });
  }

  block.addEventListener(
    "click", () => prepare("block")
  );

  unblock.addEventListener(
    "click", () => prepare("unblock")
  );

  cancel.addEventListener("click", () => {
    pending = null;
    known = false;

    message.textContent =
      "Confirmation canceled locally. Check status again.";

    render();
  });

  confirm.addEventListener("click", () =>
    execute(async () => {

      const item = pending;
      pending = null;

      if (
        !item ||
        Date.now() >= item.expires_at ||
        selected() !== item.fixture
      ) {
        throw new Error("CONFIRMATION_EXPIRED");
      }

      const data = await request({
        action: "confirm",
        confirmation_id: item.confirmation_id
      }, item.fixture);

      if (
        data.operation !== item.operation ||
        data.blocked !== (item.operation === "block")
      ) {
        throw new Error("RECEIPT_MISMATCH");
      }

      known = true;
      blocked = data.blocked;

      message.textContent =
        "Mock " + item.operation +
        " completed. No real firewall command sent.";
    })
  );

  render();

  return root;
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
      <div class="table-wrapper"><table><thead><tr><th scope="col">WAZUH SEVERITY</th><th scope="col">DFP EVIDENCE</th><th scope="col">AI RISK</th><th scope="col">DETECTION</th><th scope="col">ENDPOINT</th><th scope="col">RULE</th><th scope="col">REVIEW STATUS</th><th scope="col">TIME (ICT)</th><th scope="col"><span class="sr-only">Details</span></th></tr></thead><tbody></tbody></table></div>
      <div class="table-footer"><button class="button" type="button" id="retained-detection-export">Export this page</button>
        <div class="pagination"><button class="button" type="button" id="retained-detection-prev">Previous</button><span id="retained-detection-page"></span><button class="button" type="button" id="retained-detection-next">Next</button></div>
      </div>`;
    const byId = id => panel.querySelector('#retained-detection-' + id);
    [input, severityFilter, order, summary, pageLabel, previous, next, exportButton] =
      ['search', 'severity', 'order', 'summary', 'page', 'prev', 'next', 'export'].map(byId);
    rows = panel.querySelector('tbody');

    manualReceiptNotice = document.createElement('p');
    manualReceiptNotice.setAttribute('role', 'status');
    manualReceiptNotice.setAttribute('aria-live', 'polite');
    manualReceiptNotice.style.padding = '12px';
    manualReceiptNotice.hidden = true;

    panel.insertBefore(
      manualReceiptNotice,
      panel.querySelector('.table-wrapper')
    );
    // Simulation panel disabled.
    // Mock preview disabled.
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
