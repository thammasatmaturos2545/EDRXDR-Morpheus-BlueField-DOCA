/* Unified, explicitly typed model evidence. Reads stored scores; never runs inference. */
(() => {
  'use strict';
  const HEX = /^[a-f0-9]{64}$/;
  const DFP_MODEL = 'b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e';
  const SEVERITY_MODEL = 'wazuh-severity-context-v2-balanced-20261008T190719Z-1398863';
  const need = (ok, code) => { if (!ok) throw new Error(code); };
  const uid = value => typeof value === 'string' && HEX.test(value) ? value : null;

  function validateDfp(data, ids) {
    need(data?.source === 'dfp_combined_experimental_store' && data.experimental === true &&
      data.calibrated === false && data.source_gates_approved === false &&
      data.snapshot_only === true && data.continuous_scoring_implemented === false &&
      Array.isArray(data.statuses) && data.statuses.length === ids.length &&
      Array.isArray(data.scores) && data.scores.length <= ids.length, 'Invalid DFP response');
    const result = new Map();
    for (const entry of data.statuses) {
      need(entry && ids.includes(entry.event_uid) && !result.has(entry.event_uid) &&
        ['scored_snapshot', 'pending_window', 'not_in_store'].includes(entry.status), 'Invalid DFP status');
      result.set(entry.event_uid, {status: entry.status});
    }
    const seen = new Set();
    for (const score of data.scores) {
      need(score && ids.includes(score.event_uid) && !seen.has(score.event_uid) &&
        result.get(score.event_uid)?.status === 'scored_snapshot' &&
        typeof score.raw_anomaly_score === 'number' && Number.isFinite(score.raw_anomaly_score) &&
        score.raw_anomaly_score >= 0 && score.model_sha256 === DFP_MODEL &&
        (
          (
            ['step120_store','private_candidate_job'].includes(score.score_origin) &&
            score.gpu_backend === 'native_morpheus_dfp' &&
            score.ai_status === 'experimental_gpu_scored_uncalibrated' &&
            score.inference_device !== 'cpu'
          ) ||
          (
            score.score_origin === 'private_candidate_job' &&
            score.inference_device === 'cpu' &&
            score.inference_backend === 'native_morpheus_dfp_cpu' &&
            score.gpu_inference_executed === false &&
            !Object.hasOwn(score, 'gpu_backend') &&
            score.ai_status === 'experimental_cpu_scored_uncalibrated' &&
            HEX.test(score.lineage?.cpu_evidence_sha256 || '') &&
            score.lineage?.score_artifact_files_rehashed === true &&
            !Object.hasOwn(score.lineage, 'experimental_job_scope_sha256')
          )
        ) &&
        score.score_scope === 'subject_5min_window' &&
        score.ai_severity === null && score.ai_risk_level === null &&
        score.source_coverage_accepted === false && score.source_sync_completeness_validated === false &&
        score.eligibility_policy_approved === false && Number.isSafeInteger(score.window_revision) &&
        score.window_revision > 0 && typeof score.window_start_utc === 'string' &&
        Number.isFinite(Date.parse(score.window_start_utc)), 'Invalid DFP score');
      seen.add(score.event_uid);
      result.set(score.event_uid, {status: 'scored_snapshot', score});
    }
    need([...result].every(([id, entry]) => entry.status !== 'scored_snapshot' || seen.has(id)), 'Missing DFP score');
    return result;
  }

  function validateSeverity(data, ids) {
    need(data?.source === 'verified_severity_score_store' &&
      data.processing_mode === 'mixed_verified_checks' &&
      data.production_ready === false && data.automated_response_allowed === false &&
      Array.isArray(data.statuses) && data.statuses.length === ids.length &&
      Array.isArray(data.scores) && data.scores.length <= ids.length,
      'Invalid severity response');
    const statuses = new Map();
    for (const entry of data.statuses) {
      need(entry && ids.includes(entry.event_uid) && !statuses.has(entry.event_uid) &&
        ['scored', 'not_in_store', 'conflict'].includes(entry.status),
        'Invalid severity status');
      statuses.set(entry.event_uid, entry.status);
    }
    const result = new Map();
    for (const score of data.scores) {
      need(score && ids.includes(score.event_uid) && !result.has(score.event_uid) &&
        statuses.get(score.event_uid) === 'scored' &&
        score.model_name === SEVERITY_MODEL &&
        ['isolated_historical_check', 'new_event_shadow'].includes(score.score_origin) &&
        typeof score.high_severity_score === 'number' &&
        Number.isFinite(score.high_severity_score) &&
        score.high_severity_score >= 0 && score.high_severity_score <= 1 &&
        score.predicted_label === (score.high_severity_score >= 0.5 ?
          'high_severity' : 'low_severity'), 'Invalid severity score');
      result.set(score.event_uid, score);
    }
    need([...statuses].every(([id, status]) =>
      (status === 'scored') === result.has(id)), 'Missing severity score');
    result.statuses = statuses;
    return result;
  }

  function analysis(event, dfp, severity) {
    const id = uid(event.event_uid);
    const lines = [];
    if (!id) {
      lines.push('No verified Event UID');
    } else {
      const item = dfp.state === 'available' ? dfp.items.get(id) : null;
      if (item?.score) {
        const score = item.score;
        lines.push('Raw DFP: ' + score.raw_anomaly_score.toPrecision(6));
        lines.push(
          score.inference_device === 'cpu'
            ? 'CPU · Experimental · 5-minute behavior window'
            : 'H100 · Experimental · 5-minute behavior window'
        );
        lines.push('Window ' + score.window_start_utc + ' · revision ' + score.window_revision);
        lines.push('DFP model ' + score.model_sha256.slice(0, 12) + '…');
      } else if (item?.status === 'pending_window') {
        lines.push('DFP: Pending window / inference');
      } else {
        lines.push(dfp.state === 'loading' ? 'DFP: Checking evidence…' :
          dfp.state === 'available' ? 'DFP: No stored score' : 'DFP: Evidence unavailable');
      }
      const proxy = severity.state === 'available' ? severity.items.get(id) : null;
      if (proxy) {
        lines.push('Severity proxy: ' + proxy.predicted_label);
        lines.push('Severity model score: ' + proxy.high_severity_score.toFixed(8));
        lines.push('Experimental Wazuh severity proxy · ' +
          (proxy.score_origin === 'new_event_shadow' ? 'New-event shadow' : 'Historical check'));
      } else if (severity.state === 'available' &&
          severity.items.statuses?.get(id) === 'conflict') {
        lines.push('Severity model: Conflicting evidence');
      } else if (severity.state === 'available') {
        lines.push('Severity model: No stored score');
      } else {
        lines.push(severity.state === 'loading' ? 'Severity model: Checking evidence…' : 'Severity model: Evidence unavailable');
      }
      // Preserve an explicitly matched legacy result, but never relabel it as DFP/H100/risk.
      if (!proxy && event.ai_status === 'matched' && typeof event.ai_score === 'number' &&
          Number.isFinite(event.ai_score) && event.ai_score >= 0 && event.ai_score <= 1 &&
          ['low_severity', 'high_severity'].includes(event.ai_label)) {
        lines.push('History model score: ' + event.ai_score.toFixed(8) + ' · Experimental severity proxy');
      }
      if (event.ai_status === 'conflict') lines.push('History model: Conflicting evidence');
    }
    lines.push('AI Risk: Not assessed · Calibration pending');
    return lines;
  }


  function autoRefreshEligible(options) {
    return options.page === 1 && typeof options.search === 'string' &&
      options.search.trim() === '' && !options.hidden && !options.busy && !options.editing;
  }
  function loadingEvidence(current, cached, id, now) {
    if (current.state !== 'loading' || !cached || now < cached.at ||
        now - cached.at > 30000 || cached.value.state !== 'available') return current;
    const items = cached.value.items;
    return items.has(id) || items.statuses?.has(id) ? cached.value : current;
  }


  function isDisplayReady(event, severity) {
    const id = uid(event?.event_uid);
    if (!id || severity.state !== 'available' || event.ai_status === 'conflict') return false;
    const status = severity.items.statuses?.get(id);
    if (status === 'conflict') return false;
    const score = severity.items.get(id);
    if (status === 'scored') {
      return Boolean(score && score.event_uid === id && score.model_name === SEVERITY_MODEL &&
        ['isolated_historical_check', 'new_event_shadow'].includes(score.score_origin) &&
        typeof score.high_severity_score === 'number' && Number.isFinite(score.high_severity_score) &&
        score.high_severity_score >= 0 && score.high_severity_score <= 1 &&
        score.predicted_label === (score.high_severity_score >= 0.5 ? 'high_severity' : 'low_severity'));
    }
    return status === 'not_in_store' && event.ai_status === 'matched' &&
      typeof event.ai_score === 'number' && Number.isFinite(event.ai_score) &&
      event.ai_score >= 0 && event.ai_score <= 1 &&
      event.ai_label === (event.ai_score >= 0.5 ? 'high_severity' : 'low_severity');
  }

  const contract = Object.freeze({uid, validateDfp, validateSeverity, analysis, DFP_MODEL, SEVERITY_MODEL, autoRefreshEligible, loadingEvidence, isDisplayReady});
  if (typeof module === 'object' && module.exports) module.exports = contract;
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  window.NexusAllEventsAnalysis = contract;

  const $ = id => document.getElementById(id);
  let currentPage = 1;
  let active;
  let historyLoading = false;
  let evidenceCache = {dfp: null, severity: null};
  let generation = 0;
  let mountedRoot;
  const empty = state => ({state, items: new Map()});

  function addCell(tr, value) {
    const td = document.createElement('td');
    td.textContent = String(value ?? '');
    td.style.overflowWrap = 'anywhere';
    tr.appendChild(td);
    return td;
  }
  function paint(cell, event, dfp, severity) {
    const cacheId = uid(event.event_uid);
    // DFP is rechecked against the current source; do not reuse a prior membership assertion.
    severity = loadingEvidence(severity, evidenceCache.severity, cacheId, Date.now());
    cell.replaceChildren();
    const evidence = analysis(event, dfp, severity);
    const title = evidence[0];
    const details = evidence.slice(1);

    const heading = document.createElement('strong');
    heading.textContent = title;
    cell.appendChild(heading);
    for (const detail of details) {
      const line = document.createElement('div');
      line.textContent = detail;
      line.className = 'cell-secondary';
      cell.appendChild(line);
    }
    cell.title = evidence.join('\n') +
      '\nSeverity model is a learned Wazuh severity proxy, not attack probability.' +
      '\nAutomated response OFF.';
    cell.style.minWidth = '220px';
    cell.style.maxWidth = '340px';
    cell.style.whiteSpace = 'normal';
  }
  function claim(root) {
    root.dataset.scoreRenderer = 'unified-v1';
    root.querySelectorAll('[data-historical-severity-check], [data-dfp-store-owned]').forEach(node => node.remove());
    const header = root.querySelector('thead tr');
    if (header?.cells?.[4]) {
      header.cells[4].textContent = 'AI ANALYSIS';
      header.cells[4].title = 'Stored DFP and severity-model evidence are shown separately. AI Risk remains unassessed.';
    }
  }
  async function lookup(endpoint, ids, controller, validate) {
    if (!ids.length) return new Map();
    const response = await fetch('/api/nexus/v1/' + endpoint, {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({event_uids: ids}),
      credentials: 'same-origin', cache: 'no-store', redirect: 'error', signal: controller.signal
    });
    if (!response.ok) throw new Error('Stored evidence unavailable');
    return validate(await response.json(), ids);
  }
  function thaiTime(value) {
    if (!value) return '—';
    const time = new Date(value);
    if (Number.isNaN(time.getTime())) return '—';
    return time.toLocaleString('en-GB', {timeZone: 'Asia/Bangkok', year: 'numeric', month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false});
  }

  async function loadHistory(page, background = false) {
    const root = $('history-view');
    if (!root) return;
    mountedRoot = root;
    claim(root);
    active?.abort();
    const controller = new AbortController();
    active = controller;
    historyLoading = true;
    const version = ++generation;
    const isCurrent = () => active === controller && generation === version && !controller.signal.aborted &&
      $('history-view') === root && location.hash === '#allevents';
    const timeout = setTimeout(() => controller.abort(), 30000);
    if (!background) {
    $('history-error').textContent = '';
    $('history-summary').textContent = 'Loading history...';
    $('history-rows').replaceChildren();
    $('history-prev').disabled = true;
    $('history-next').disabled = true;
    }
    const params = new URLSearchParams({page: String(page), hours: $('history-hours').value, search: $('history-search').value.trim()});
    try {
      const response = await fetch('/api/nexus/v1/history?' + params, {
        cache: 'no-store', credentials: 'same-origin', redirect: 'error', signal: controller.signal
      });
      if (!response.ok) throw new Error('History API HTTP ' + response.status);
      const data = await response.json();
      need(Array.isArray(data.events) && data.events.length <= 100 && Number.isSafeInteger(data.total) && data.total >= 0 &&
        Number.isSafeInteger(data.page) && data.page > 0 && Number.isSafeInteger(data.total_pages) && data.total_pages >= data.page &&
        typeof data.has_next === 'boolean', 'Invalid history response');
      if (!isCurrent()) return;
      $('history-error').textContent = '';

      const ids = [...new Set(data.events.map(event => uid(event.event_uid)).filter(Boolean))];
      const readySeverity = null;
      const displayEvents = data.events;

      const fragment = document.createDocumentFragment();
      const cells = [];
      let dfp = empty('loading'), severity = readySeverity ?? empty('loading');
      for (const event of displayEvents) {
        const row = document.createElement('tr');
        addCell(row, thaiTime(event.timestamp_utc));
        addCell(row, event.rule_id);
        addCell(row, (event.agent_name || 'Unknown') + ' (' + (event.agent_id || '—') + ')');
        addCell(row, event.description);
        const cell = addCell(row, '');
        cell.dataset.aiAnalysis = 'unified-v1';
        paint(cell, event, dfp, severity);
        addCell(row, event.event_uid || '—');
        cells.push({cell, event});
        fragment.appendChild(row);
      }

      // Background refreshes stay detached until evidence has settled. Never
      // replace visible, checked scores with an intermediate loading state.
      const publish = () => {
        if (!isCurrent()) return;
        $('history-rows').replaceChildren(fragment);
        currentPage = data.page;
        $('history-summary').textContent = data.total.toLocaleString() + ' matching events · ' + displayEvents.length + ' displayed' +
          ' · Stored experimental scores where available';
        $('history-page').textContent = 'Page ' + currentPage + ' of ' + data.total_pages;
        $('history-prev').disabled = currentPage <= 1;
        $('history-next').disabled = !data.has_next;
      };
      if (!background) publish();

      const repaint = () => { if (isCurrent()) cells.forEach(({cell, event}) => paint(cell, event, dfp, severity)); };
      const tasks = [
        lookup('experimental-dfp-event-scores', ids, controller, validateDfp)
          .then(items => { if (!isCurrent()) return; dfp = {state: 'available', items}; evidenceCache.dfp = {at: Date.now(), value: dfp}; }, () => { if (!isCurrent()) return; dfp = empty('unavailable'); evidenceCache.dfp = null; }).then(repaint),
        readySeverity ? Promise.resolve() : lookup('severity-score-store-event-scores', ids, controller, validateSeverity)
          .then(items => { if (!isCurrent()) return; severity = {state: 'available', items}; evidenceCache.severity = {at: Date.now(), value: severity}; }, () => { if (!isCurrent()) return; severity = empty('unavailable'); evidenceCache.severity = null; }).then(repaint)
      ];
      const deadline = setTimeout(() => {
        if (!isCurrent()) return;
        if (dfp.state === 'loading') dfp = empty('unavailable');
        if (severity.state === 'loading') severity = empty('unavailable');
        repaint();
        if (background) publish();
        controller.abort();
      }, 10000);
      try {
        await Promise.allSettled(tasks);
        if (background) publish();
      } finally { clearTimeout(deadline); }
    } catch (error) {
      if (active === controller && $('history-view') === root) {
        if (background) {
          $('history-error').textContent = 'Automatic update unavailable; showing previously loaded events.';
        } else {
        $('history-rows').replaceChildren();
        $('history-summary').textContent = 'History could not be loaded';
        $('history-error').textContent = error.message || 'Unknown error';
        }
      }
    } finally { clearTimeout(timeout); if (active === controller) historyLoading = false; }
  }
  function activate() {
    if (location.hash === '#allevents') loadHistory(1);
    else { active?.abort(); active = undefined; generation++; }
  }
  document.addEventListener('click', event => {
    const id = event.target.closest('button')?.id;
    if (id === 'history-go') loadHistory(1);
    if (id === 'history-prev') loadHistory(currentPage - 1);
    if (id === 'history-next') loadHistory(currentPage + 1);
    if (id === 'refresh-button' && location.hash === '#allevents') loadHistory(currentPage);
  });
  document.addEventListener('change', event => { if (event.target.id === 'history-hours') loadHistory(1); });
  document.addEventListener('keydown', event => {
    if (event.target.id === 'history-search' && event.key === 'Enter') { event.preventDefault(); loadHistory(1); }
  });
  window.addEventListener('hashchange', activate);
  new MutationObserver(() => {
    const root = $('history-view');
    if (location.hash === '#allevents' && root && root !== mountedRoot) loadHistory(1);
  }).observe(document.body, {childList: true, subtree: true});
  function refreshNewEvents() {
    const root = $('history-view');
    if (location.hash !== '#allevents' || !root) return;
    const focused = document.activeElement;
    const editing = Boolean(focused && root.contains(focused) &&
      focused.matches('input, select, textarea'));
    if (!autoRefreshEligible({page: currentPage,
        search: $('history-search')?.value ?? '', hidden: document.hidden,
        busy: historyLoading, editing})) return;
    loadHistory(1, true);
  }
  setInterval(refreshNewEvents, 2000);
  window.addEventListener('focus', refreshNewEvents);
  document.addEventListener('visibilitychange', refreshNewEvents);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', activate);
  else activate();
})();
