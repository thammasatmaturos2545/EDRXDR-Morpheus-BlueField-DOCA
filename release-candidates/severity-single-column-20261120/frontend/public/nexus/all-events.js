/* Unified, explicitly typed model evidence. Reads stored scores; never runs inference. */
(() => {
  'use strict';
  const HEX = /^[a-f0-9]{64}$/;
  const DFP_MODEL = 'b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e';
  const SEVERITY_MODEL = 'wazuh-severity-context-v2-balanced-20261008T190719Z-1398863';
  const need = (ok, code) => { if (!ok) throw new Error(code); };
  const uid = value => typeof value === 'string' && HEX.test(value) ? value : null;

  function validateDfp(data, ids) {
    need(data?.source === 'step120_dynamic_store' && data.experimental === true &&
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
        score.score_origin === 'step120_store' && score.gpu_backend === 'native_morpheus_dfp' &&
        score.score_scope === 'subject_5min_window' && score.ai_status === 'experimental_gpu_scored_uncalibrated' &&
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
        lines.push('H100 · Experimental · 5-minute behavior window');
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
        lines.push('Scored · ' + proxy.predicted_label);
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

  const contract = Object.freeze({uid, validateDfp, validateSeverity, analysis, DFP_MODEL, SEVERITY_MODEL});
  if (typeof module === 'object' && module.exports) module.exports = contract;
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  window.NexusAllEventsAnalysis = contract;

  const $ = id => document.getElementById(id);
  let currentPage = 1;
  let active;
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
    cell.replaceChildren();
    const evidence = analysis(event, dfp, severity);
    const id = uid(event.event_uid);
    const score = id && severity.state === 'available'
      ? severity.items.get(id) : null;
    const status = id && severity.state === 'available'
      ? severity.items.statuses?.get(id) : null;
    let title;
    const details = [];

    if (!id) {
      title = 'No verified Event UID';
    } else if (status === 'conflict' || event.ai_status === 'conflict') {
      title = 'Conflicting evidence';
    } else if (score) {
      title = 'Scored · ' + (score.predicted_label === 'high_severity'
        ? 'High severity' : 'Low severity');
      details.push('Model score: ' + score.high_severity_score.toFixed(8));
      details.push((score.score_origin === 'new_event_shadow'
        ? 'New-event shadow' : 'Historical check') + ' · Experimental');
    } else if (event.ai_status === 'matched' &&
        typeof event.ai_score === 'number' && Number.isFinite(event.ai_score) &&
        event.ai_score >= 0 && event.ai_score <= 1 &&
        event.ai_label === (event.ai_score >= 0.5 ? 'high_severity' : 'low_severity')) {
      title = 'Scored · ' + (event.ai_label === 'high_severity'
        ? 'High severity' : 'Low severity');
      details.push('Model score: ' + event.ai_score.toFixed(8));
      details.push('History model · Experimental');
      if (severity.state !== 'available') {
        details.push('Severity Store: ' +
          (severity.state === 'loading' ? 'Checking…' : 'Unavailable'));
      }
    } else if (severity.state === 'loading') {
      title = 'Checking evidence…';
    } else if (severity.state !== 'available' ||
        !['not_scored', 'matched'].includes(event.ai_status)) {
      title = 'Unavailable';
    } else if (event.ai_status === 'matched') {
      title = 'Invalid history evidence';
    } else {
      title = 'Not scored';
    }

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
      header.cells[4].textContent = 'AI SEVERITY';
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

  async function loadHistory(page) {
    const root = $('history-view');
    if (!root) return;
    mountedRoot = root;
    claim(root);
    active?.abort();
    const controller = new AbortController();
    active = controller;
    const version = ++generation;
    const isCurrent = () => active === controller && generation === version && !controller.signal.aborted &&
      $('history-view') === root && location.hash === '#allevents';
    const timeout = setTimeout(() => controller.abort(), 30000);
    $('history-error').textContent = '';
    $('history-summary').textContent = 'Loading history...';
    $('history-rows').replaceChildren();
    $('history-prev').disabled = true;
    $('history-next').disabled = true;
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
      const fragment = document.createDocumentFragment();
      const cells = [];
      let dfp = empty('loading'), severity = empty('loading');
      for (const event of data.events) {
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
      $('history-rows').replaceChildren(fragment);
      currentPage = data.page;
      $('history-summary').textContent = data.total.toLocaleString() + ' matching events · ' + data.events.length + ' displayed · Historical snapshot';
      $('history-page').textContent = 'Page ' + currentPage + ' of ' + data.total_pages;
      $('history-prev').disabled = currentPage <= 1;
      $('history-next').disabled = !data.has_next;
      const ids = [...new Set(data.events.map(event => uid(event.event_uid)).filter(Boolean))];
      const repaint = () => { if (isCurrent()) cells.forEach(({cell, event}) => paint(cell, event, dfp, severity)); };
      const tasks = [
        lookup('dfp-step120-store-event-scores', ids, controller, validateDfp)
          .then(items => { dfp = {state: 'available', items}; }, () => { dfp = empty('unavailable'); }).then(repaint),
        lookup('severity-score-store-event-scores', ids, controller, validateSeverity)
          .then(items => { severity = {state: 'available', items}; }, () => { severity = empty('unavailable'); }).then(repaint)
      ];
      const deadline = setTimeout(() => {
        if (!isCurrent()) return;
        if (dfp.state === 'loading') dfp = empty('unavailable');
        if (severity.state === 'loading') severity = empty('unavailable');
        repaint();
        controller.abort();
      }, 10000);
      try { await Promise.allSettled(tasks); } finally { clearTimeout(deadline); }
    } catch (error) {
      if (active === controller && $('history-view') === root) {
        $('history-rows').replaceChildren();
        $('history-summary').textContent = 'History could not be loaded';
        $('history-error').textContent = error.message || 'Unknown error';
      }
    } finally { clearTimeout(timeout); }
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
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', activate);
  else activate();
})();
