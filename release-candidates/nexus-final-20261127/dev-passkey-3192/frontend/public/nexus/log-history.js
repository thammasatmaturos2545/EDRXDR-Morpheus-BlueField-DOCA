(() => {
  'use strict';
  const endpoint = '/api/nexus/v1/logs';
  const numbers = new Intl.NumberFormat();
  const dates = new Intl.DateTimeFormat('en-GB', {timeZone: 'Asia/Bangkok', dateStyle: 'medium', timeStyle: 'medium'});
  let panel, queryInput, sourceInput, orderInput, summary, status, rows, previous, next, pageLabel;
  let hours, end, appliedQuery = '', externalKey, request, data;
  let snapshotByUid = new Map(), details = new Map();

  function uid(value) {
    return typeof value === 'string' && /^[a-f0-9]{64}$/.test(value) ? value : null;
  }

  function indexSnapshot(events) {
    const index = new Map();
    for (const event of events) {
      if (event.source !== 'Wazuh') continue;
      const keys = new Set([uid(event.raw?.event_uid), uid(event.id)].filter(Boolean));
      if (keys.size !== 1) continue;
      const key = [...keys][0];
      index.set(key, index.has(key) ? null : event);
    }
    return index;
  }

  function levelName(value) {
    if (!Number.isInteger(value) || value < 0 || value > 15) return 'unknown';
    if (value >= 12) return 'critical';
    if (value >= 7) return 'high';
    if (value >= 4) return 'medium';
    return value ? 'low' : 'info';
  }

  function cell(row, text) {
    const element = row.insertCell();
    element.textContent = text ?? '—';
    return element;
  }

  function show(result) {
    data = result;
    rows.replaceChildren();
    details = new Map();
    previous.disabled = !result || result.page <= 1;
    next.disabled = !result || result.page >= result.pages;
    panel.querySelector('#retained-log-export').disabled = !result?.events.length;
    pageLabel.textContent = result ? `Page ${numbers.format(result.page)} of ${numbers.format(result.pages)}` : '—';
    if (!result) return;
    const first = result.total ? (result.page - 1) * result.page_size + 1 : 0;
    summary.textContent = `${numbers.format(result.total)} MATCHES · Showing ${numbers.format(first)}–${numbers.format(first + result.events.length - (first ? 1 : 0))}`;
    status.textContent = result.unavailable_query_fields.length
      ? `Retained history has no stored values for ${result.unavailable_query_fields.join(', ')}.` : '';
    for (const [position, event] of result.events.entries()) {
      const row = rows.insertRow();
      const matched = snapshotByUid.get(uid(event.event_uid));
      const key = `retained-log-${result.end}-${result.page}-${position}`;
      const record = {id: key, timestamp: event.timestamp_utc, source: 'Wazuh', host: event.agent_name || event.agent_id,
        event_type: 'wazuh_alert', severity: levelName(event.rule_level), message: event.description,
        retained_metadata: event};
      details.set(key, record);
      const date = new Date(event.timestamp_utc);
      cell(row, Number.isFinite(date.getTime()) ? dates.format(date) : '—').className = 'mono';
      cell(row, 'Wazuh');
      cell(row, record.host).className = 'mono';
      const type = cell(row, record.event_type);
      const severity = document.createElement('span');
      severity.className = 'cell-secondary';
      severity.textContent = record.severity;
      type.appendChild(severity);
      const message = cell(row, record.message);
      const identity = document.createElement('span');
      identity.className = 'cell-secondary mono';
      identity.textContent = event.event_uid || '';
      message.appendChild(identity);
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'link-button';
      button.dataset.action = matched?.id ? 'event-detail' : 'retained-log-detail';
      button.dataset.id = matched?.id || key;
      button.textContent = 'Details';
      button.setAttribute('aria-label', `Details for ${record.message || 'Wazuh event'}`);
      cell(row, '').replaceChildren(button);
    }
    if (!result.events.length) {
      const message = cell(rows.insertRow(), 'No events match these filters.');
      message.colSpan = 6;
    }
  }

  async function load(page, fresh = false) {
    request?.abort();
    const controller = new AbortController();
    request = controller;
    if (fresh) end = undefined;
    const params = new URLSearchParams({hours: String(hours), page: String(page), query: appliedQuery,
      source: sourceInput.value, sort: orderInput.value});
    if (end) params.set('end', String(end));
    show(null);
    summary.textContent = 'Loading retained logs…';
    status.textContent = '';
    const deadline = setTimeout(() => controller.abort(), 20000);
    try {
      const response = await fetch(`${endpoint}?${params}`, {credentials: 'same-origin', cache: 'no-store',
        redirect: 'error', signal: controller.signal});
      if (!response.ok) throw new Error(response.status === 401 ? 'Sign in to view retained logs.' : 'Retained logs unavailable. Use Refresh to retry.');
      const result = await response.json();
      if (request !== controller) return;
      if (result.schema !== 'nexus-retained-logs-v1' || result.hours !== hours || result.query !== appliedQuery
          || result.source !== sourceInput.value || result.page_size !== 25 || !Number.isSafeInteger(result.end)
          || !Number.isSafeInteger(result.total) || result.total < 0 || !Number.isSafeInteger(result.page)
          || result.pages !== Math.max(1, Math.ceil(result.total / 25)) || result.page !== Math.min(page, result.pages)
          || !Array.isArray(result.events) || result.events.length !== Math.min(25, result.total - (result.page - 1) * 25)
          || !Array.isArray(result.unavailable_query_fields)) throw new Error('Retained log response is invalid.');
      end = result.end;
      show(result);
    } catch (error) {
      if (request !== controller) return;
      show(null);
      summary.textContent = error.name === 'AbortError' ? 'Request timed out. Use Refresh to retry.' : error.message;
    } finally {
      clearTimeout(deadline);
      if (request === controller) request = undefined;
    }
  }

  function exportPage() {
    if (!data?.events.length) return;
    const fields = ['timestamp_utc', 'agent_id', 'agent_name', 'rule_id', 'rule_level', 'description', 'event_uid'];
    const quote = value => {
      const text = String(value ?? '');
      const safe = /^[\s\uFEFF]*[=+@-]|^[\t\r\n]/.test(text) ? "'" + text : text;
      return '"' + safe.replaceAll('"', '""') + '"';
    };
    const content = [fields.join(','), ...data.events.map(event => fields.map(field => quote(event[field])).join(','))].join('\r\n');
    const url = URL.createObjectURL(new Blob([content], {type: 'text/csv;charset=utf-8'}));
    const link = document.createElement('a');
    link.href = url;
    link.download = `nexus-logs-page-${data.page}.csv`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function createPanel() {
    panel = document.createElement('section');
    panel.className = 'panel retained-detections';
    panel.innerHTML = `<div class="panel-header"><div><h2>Event search</h2><p class="panel-subtitle">Retained Wazuh event history</p></div>
      <span id="retained-log-summary" class="result-count" role="status"></span></div>
      <form class="table-toolbar" id="retained-log-form">
        <div class="table-search"><input id="retained-log-query" maxlength="256" placeholder='host:"edrxdr-lab-ubuntu-01"' aria-label="Event search query"></div>
        <select id="retained-log-source" class="select" aria-label="Filter events by source"><option value="">All sources</option><option value="Wazuh">Wazuh</option></select>
        <select id="retained-log-order" class="select" aria-label="Sort logs"><option value="newest">Newest first</option><option value="oldest">Oldest first</option></select>
        <button class="button primary" type="submit">Search</button>
        <button class="button" type="button" id="retained-log-export">Export page CSV</button>
      </form><p class="log-hint">Use <code>host:</code>, <code>source:</code>, <code>event:</code>, <code>rule:</code> or <code>id:</code>. Terms are combined with AND.</p>
      <p id="retained-log-status" class="log-hint" role="status"></p>
      <div class="table-wrapper"><table><thead><tr><th>TIME (ICT)</th><th>SOURCE</th><th>HOST</th><th>EVENT TYPE</th><th>MESSAGE</th><th></th></tr></thead><tbody></tbody></table></div>
      <div class="table-footer"><span id="retained-log-page"></span><div class="pagination"><button class="button" type="button" id="retained-log-previous">Previous</button><button class="button" type="button" id="retained-log-next">Next</button></div></div>`;
    queryInput = panel.querySelector('#retained-log-query');
    sourceInput = panel.querySelector('#retained-log-source');
    orderInput = panel.querySelector('#retained-log-order');
    summary = panel.querySelector('#retained-log-summary');
    status = panel.querySelector('#retained-log-status');
    rows = panel.querySelector('tbody');
    pageLabel = panel.querySelector('#retained-log-page');
    previous = panel.querySelector('#retained-log-previous');
    next = panel.querySelector('#retained-log-next');
    panel.querySelector('form').addEventListener('submit', event => {
      event.preventDefault();
      event.stopPropagation();
      appliedQuery = queryInput.value.trim();
      load(1);
    });
    sourceInput.addEventListener('change', () => load(1));
    orderInput.addEventListener('change', () => load(1));
    previous.addEventListener('click', () => load(data.page - 1));
    next.addEventListener('click', () => load(data.page + 1));
    panel.querySelector('#retained-log-export').addEventListener('click', exportPage);
  }

  window.NexusLogHistory = {
    mount(container, selectedHours, events, filters) {
      if (!container) { request?.abort(); request = undefined; return; }
      if (!panel) createPanel();
      snapshotByUid = indexSnapshot(events || []);
      container.replaceChildren(panel);
      const key = JSON.stringify([filters?.query || '', filters?.source || '']);
      const changed = externalKey !== key || hours !== selectedHours;
      if (externalKey !== key) {
        queryInput.value = appliedQuery = filters?.query || '';
        sourceInput.value = filters?.source === 'Wazuh' ? 'Wazuh' : '';
        if (filters?.source && filters.source !== 'Wazuh') appliedQuery += ` source:"${filters.source}"`;
      }
      externalKey = key;
      hours = selectedHours;
      if (changed) load(1, true);
      else if (data) show(data);
      else if (!request) load(1);
    },
    refresh() { if (panel?.isConnected) load(1, true); },
    detail(id) { return details.get(id); },
  };
})();
