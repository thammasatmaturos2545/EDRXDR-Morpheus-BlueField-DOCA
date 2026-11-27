
(() => {
  'use strict';
  let dfpEvidence = new Map();
  let dfpState = 'unavailable';
  let dfpFetchedAt = 0;
  let activeRequest;
  let scheduled;
  const dfpModel =
    'b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e';
function retainedUid(value) {
    return typeof value === 'string' && /^[a-f0-9]{64}$/.test(value) ? value : null;
  }

function cell(row, value) {
    const td = row.insertCell();
    td.textContent = value || '—';
    return td;
  }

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
    const evidenceCell = cell(row, dfpState === 'loading' ? 'Loading evidence…' : 'Evidence unavailable');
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

  function historyRows(root) {
    const body = root.querySelector('#history-rows');
    if (!body) return [];
    return [...body.rows].map(row => ({
      row,
      uid: retainedUid(row.lastElementChild?.textContent.trim())
    })).filter(item => item.uid);
  }

  function owned(element) {
    element.dataset.dfpStoreOwned = 'true';
    return element;
  }

  function prepareHeaders(root) {
    const heading = root.querySelector('thead tr');
    if (!heading || heading.querySelector('[data-dfp-store-owned]')) return;
    const uidHeading = heading.lastElementChild;
    for (const label of ['H100 EVIDENCE', 'AI RISK']) {
      const th = owned(document.createElement('th'));
      th.scope = 'col';
      th.textContent = label;
      heading.insertBefore(th, uidHeading);
    }
    for (const th of heading.children) {
      if (th.textContent.trim().toUpperCase() === 'AI SEVERITY') {
        owned(th);
        th.textContent = 'EXISTING AI';
      }
    }
  }

  function paint(items) {
    for (const {row, uid} of items) {
      for (const old of row.querySelectorAll(
        'td[data-dfp-store-owned]')) old.remove();
      const uidCell = row.lastElementChild;
      addDfpCells(row, {event_uid: uid});
      const evidenceCell = owned(row.cells[row.cells.length-2]);
      const riskCell = owned(row.cells[row.cells.length-1]);
      row.insertBefore(evidenceCell, uidCell);
      row.insertBefore(riskCell, uidCell);
    }
  }

  async function updateEvidence() {
    activeRequest?.abort();
    activeRequest = undefined;
    if (location.hash !== '#allevents' || document.hidden) return;
    const root = document.getElementById('history-view');
    if (!root || root.dataset.scoreRenderer === 'unified-v1') return;
    const items = historyRows(root);
    if (!items.length || items.length > 100) return;

    prepareHeaders(root);
    dfpEvidence = new Map();
    dfpState = 'loading';
    paint(items);

    const controller = new AbortController();
    activeRequest = controller;
    const deadline = setTimeout(() => controller.abort(), 10000);
    try {
      await loadDfpEvidence(
        items.map(item => ({event_uid: item.uid})), controller
      );
      if (root.dataset.scoreRenderer === 'unified-v1' || activeRequest !== controller ||
          root !== document.getElementById('history-view') ||
          location.hash !== '#allevents') return;

      if (!items.every(item =>
          item.row.isConnected &&
          retainedUid(item.row.lastElementChild?.textContent.trim())
            === item.uid)) return;
      paint(items);

      let note = root.querySelector('#history-dfp-store-note');
      if (!note) {
        note = owned(document.createElement('p'));
        note.id = 'history-dfp-store-note';
        note.className = 'notice';
        note.style.padding = '12px 16px';
        root.prepend(note);
      }
      note.textContent = dfpState === 'available'
        ? 'H100 experimental evidence from the current score-store revision. ' +
          'Raw DFP is a 5-minute behavior-window reconstruction error. ' +
          'AI Risk: Not assessed; calibration pending. ' +
          'Existing AI is separate. Automated response OFF.'
        : 'H100 evidence unavailable. No current score is asserted. ' +
          'AI Risk: Not assessed.';
    } finally {
      clearTimeout(deadline);
      if (activeRequest === controller) activeRequest = undefined;
    }
  }

  function schedule() {
    clearTimeout(scheduled);
    scheduled = setTimeout(() => {
      updateEvidence().catch(() => {
        dfpEvidence = new Map();
        dfpState = 'unavailable';
      });
    }, 150);
  }

  function ownMutation(record) {
    const element = record.target.nodeType === 1
      ? record.target : record.target.parentElement;
    if (element?.closest('[data-dfp-store-owned]')) return true;
    const changed = [...record.addedNodes, ...record.removedNodes];
    return changed.length > 0 && changed.every(node =>
      node.nodeType === 1 && node.dataset?.dfpStoreOwned === 'true');
  }

  const observer = new MutationObserver(records => {
    if (records.some(record => {
      if (ownMutation(record)) return false;
      const element = record.target.nodeType === 1
        ? record.target : record.target.parentElement;
      return element?.closest('#history-view') ||
        [...record.addedNodes, ...record.removedNodes].some(node =>
          node.nodeType === 1 &&
          (node.id === 'history-view' ||
           node.querySelector?.('#history-view')));
    })) schedule();
  });

  observer.observe(document.body, {childList:true, subtree:true});
  window.addEventListener('hashchange', schedule);
  document.addEventListener('visibilitychange', schedule);
  window.setInterval(schedule, 20000);
  schedule();
})();
