(() => {
  'use strict';
  const endpoint = '/api/nexus/v1/attack-activity';
  const number = new Intl.NumberFormat();
  const date = new Intl.DateTimeFormat('en-GB', {timeZone: 'Asia/Bangkok', dateStyle: 'medium', timeStyle: 'medium'});
  let panel, hours, end, request, data, search = '', view = 'techniques', technique = '';
  const historyKey = 'nexusAttackActivity';
  let selection = null;
  const find = id => panel.querySelector('#attack-' + id);
  function text(id, value) { find(id).textContent = value; }
  function when(value) { const time = new Date(value); return Number.isFinite(time.getTime()) ? date.format(time) : '—'; }
  function cell(row, value, className = '') { const td = row.insertCell(); td.textContent = value ?? '—'; td.className = className; return td; }
  function saveHistory(method, value) {
    history[method]({...history.state, [historyKey]: value}, '');
  }
  function switchView(next, page, query, fresh = false) {
    selection = next;
    view = next?.view || 'techniques';
    technique = next?.technique || '';
    search = query;
    find('query').value = search;
    load(page, fresh);
    const heading = find('title');
    heading.focus({preventScroll: true});
    heading.scrollIntoView({block: 'start'});
  }
  function openEvents(id = '') {
    const previous = {hours, page: data?.page || 1, search};
    const next = {view: 'events', technique: id, previous};
    saveHistory('replaceState', {view: 'techniques', previous});
    saveHistory('pushState', next);
    switchView(next, 1, '');
  }
  function restoreHistory(fresh = false) {
    const next = history.state?.[historyKey] || null;
    const previous = next?.previous;
    const restoreList = next?.view === 'techniques' && previous?.hours === hours;
    switchView(next, restoreList ? previous.page : 1, restoreList ? previous.search : '', fresh);
  }
  window.addEventListener('popstate', () => {
    if (location.hash === '#coverage' && panel?.isConnected) restoreHistory();
  });

  function updateControls() {
    text('title', view === 'techniques' ? 'Observed techniques' : technique ? `Events mapped to ${technique}` : 'Mapped events');
    find('back').hidden = view === 'techniques';
    find('all-events').hidden = view === 'events';
    find('query').placeholder = view === 'techniques' ? 'Search technique ID or stored name…' : 'Search event UID, endpoint, rule or description…';
  }
  function clear(resetSummary = true) {
    data = undefined;
    find('rows').replaceChildren();
    if (resetSummary) {
      find('tactics').replaceChildren();
      find('tactic-panel').hidden = true;
      for (const id of ['events', 'mapped', 'techniques', 'unavailable']) text(id, '—');
      text('scope', '');
      text('notes', '');
    }
    for (const id of ['previous', 'next']) find(id).disabled = true;
    text('page', '—');
  }
  function show(result) {
    data = result;
    const summary = result.summary;
    for (const [id, value] of [['events',summary.total_events],['mapped',summary.mapped_events],['techniques',summary.techniques],['unavailable',summary.unavailable_metadata_events]]) text(id, number.format(value));
    text('notes', `${number.format(summary.unmapped_events)} events have no recorded technique. ${number.format(summary.unavailable_metadata_events)} events have unavailable or unreadable mapping metadata.`
      + (summary.mapping_warning_events ? ` ${number.format(summary.mapping_warning_events)} events include incomplete mapping values.` : ''));
    text('scope', `All retained events in the selected range · Updated ${when(result.end * 1000)}`);
    const first = result.total ? (result.page - 1) * 25 + 1 : 0;
    text('results', `${number.format(result.total)} ${view === 'techniques' ? 'TECHNIQUES' : 'EVENTS'} · Showing ${first}–${first ? first + result.rows.length - 1 : 0}`);
    text('page', `Page ${number.format(result.page)} of ${number.format(result.pages)}`);
    find('previous').disabled = result.page <= 1;
    find('next').disabled = result.page >= result.pages;
    const heading = panel.querySelector('thead tr');
    heading.replaceChildren();
    const titles = view === 'techniques' ? ['TECHNIQUE','STORED NAME','EVENTS','LAST SEEN (ICT)',''] : ['TIME (ICT)','ENDPOINT','TECHNIQUES','RULE','DETECTION'];
    for (const title of titles) { const th = document.createElement('th'); th.textContent = title; heading.append(th); }
    const body = find('rows');
    body.replaceChildren();
    for (const entry of result.rows) {
      const row = body.insertRow();
      if (view === 'techniques') {
        cell(row, entry.id, 'mono');
        cell(row, entry.name || 'Name unavailable');
        cell(row, number.format(entry.events));
        cell(row, when(entry.last_seen_utc));
        const button = document.createElement('button');
        button.type = 'button'; button.className = 'link-button'; button.textContent = 'View events';
        button.setAttribute('aria-label', `View events for ${entry.id}`);
        button.addEventListener('click', () => openEvents(entry.id));
        cell(row, '').append(button);
      } else {
        cell(row, when(entry.timestamp_utc));
        cell(row, entry.agent_name || entry.agent_id, 'mono');
        cell(row, entry.technique_ids.join(', '), 'mono');
        cell(row, entry.rule_id, 'mono');
        const detail = cell(row, entry.description);
        for (const value of [entry.event_uid, entry.tactics.length ? `Event tactics: ${entry.tactics.join(', ')}` : null]) {
          if (!value) continue;
          const secondary = document.createElement('span'); secondary.className = 'cell-secondary mono'; secondary.textContent = value; detail.append(secondary);
        }
      }
    }
    if (!result.rows.length) cell(body.insertRow(), 'No recorded ATT&CK activity matches these filters.').colSpan = titles.length;
    find('tactics').replaceChildren();
    for (const tactic of result.tactics) {
      const item = document.createElement('span'); item.className = 'attack-tactic'; item.textContent = `${tactic.name} · ${number.format(tactic.events)} events`; find('tactics').append(item);
    }
    find('tactic-panel').hidden = !result.tactics.length;
  }
  async function load(page, fresh = false) {
    request?.abort();
    const controller = new AbortController(); request = controller;
    if (fresh) end = undefined;
    const params = new URLSearchParams({hours: String(hours), page: String(page), view, technique, search});
    if (end) params.set('end', String(end));
    updateControls();
    clear(fresh); text('results', 'Loading ATT&CK history…');
    const timer = setTimeout(() => controller.abort(), 20000);
    try {
      const response = await fetch(`${endpoint}?${params}`, {credentials: 'same-origin', redirect: 'error', cache: 'no-store', signal: controller.signal});
      if (!response.ok) throw new Error(response.status === 401 ? 'Sign in to view ATT&CK history.' : 'ATT&CK history unavailable. Use Refresh to retry.');
      const result = await response.json();
      if (request !== controller) return;
      if (result.schema !== 'nexus-retained-attack-v1' || result.hours !== hours || result.view !== view || result.technique !== technique
          || result.search !== search || result.page_size !== 25 || !Number.isSafeInteger(result.end) || (end && result.end !== end)
          || !Number.isSafeInteger(result.total) || result.total < 0 || result.pages !== Math.max(1,Math.ceil(result.total/25))
          || result.page !== Math.min(page,result.pages) || !Array.isArray(result.rows)
          || result.rows.length !== Math.min(25,result.total-(result.page-1)*25) || !result.summary || !Array.isArray(result.tactics)
          || result.sampled !== false || result.original_payload_returned !== false) throw new Error('ATT&CK history response is invalid.');
      end = result.end; show(result);
    } catch (error) {
      if (request !== controller) return;
      clear(); text('results', error.name === 'AbortError' ? 'Request timed out. Use Refresh to retry.' : error.message);
    } finally {
      clearTimeout(timer);
      if (request === controller) request = undefined;
    }
  }
  function create() {
    panel = document.createElement('div'); panel.className = 'attack-history';
    panel.innerHTML = `<div class="notice section-gap"><span>Recorded ATT&CK activity across retained events. Counts show observed mappings, not prevention effectiveness.</span></div>
      <div class="attack-stats section-gap">
        <div class="panel"><span>Events in range</span><strong id="attack-events">—</strong></div>
        <div class="panel"><span>Mapped events</span><strong id="attack-mapped">—</strong></div>
        <div class="panel"><span>Techniques observed</span><strong id="attack-techniques">—</strong></div>
        <div class="panel"><span>Mapping unavailable</span><strong id="attack-unavailable">—</strong></div>
      </div><p class="log-hint" id="attack-scope"></p><p class="log-hint" id="attack-notes"></p>
      <section class="panel section-gap" id="attack-tactic-panel" hidden><div class="panel-header"><div><h2>Event tactics</h2><p class="panel-subtitle">Tactics recorded on mapped events. An event can appear under more than one tactic.</p></div></div><div class="panel-body attack-tactics" id="attack-tactics"></div></section>
      <section class="panel retained-detections"><div class="panel-header"><div><h2 id="attack-title" tabindex="-1">Observed techniques</h2><p class="panel-subtitle">Each event is counted once per technique. Technique totals can overlap.</p></div><span class="result-count" id="attack-results" role="status"></span></div>
      <form class="table-toolbar"><button class="button" type="button" id="attack-back" hidden>Back to techniques</button><div class="table-search"><input id="attack-query" maxlength="128" aria-label="Search ATT&CK activity" placeholder="Search technique ID or stored name…"></div><button class="button primary" type="submit">Search</button><button class="button" type="button" id="attack-all-events">All mapped events</button></form>
      <div class="table-wrapper"><table><thead><tr></tr></thead><tbody id="attack-rows"></tbody></table></div><div class="table-footer"><span id="attack-page">—</span><div class="pagination"><button class="button" type="button" id="attack-previous" disabled>Previous</button><button class="button" type="button" id="attack-next" disabled>Next</button></div></div></section>`;
    panel.querySelector('form').addEventListener('submit', event => { event.preventDefault(); event.stopPropagation(); search = find('query').value.trim(); load(1); });
    find('back').addEventListener('click', () => history.back());
    find('all-events').addEventListener('click', () => openEvents());
    find('previous').addEventListener('click', () => load(data.page - 1));
    find('next').addEventListener('click', () => load(data.page + 1));
  }
  window.NexusAttackHistory = {
    mount(container, selectedHours) {
      if (!container) { request?.abort(); request = undefined; return; }
      if (!panel) create();
      container.replaceChildren(panel);
      const changed = hours !== selectedHours;
      hours = selectedHours;
      if (selection !== (history.state?.[historyKey] || null)) restoreHistory(changed);
      else if (changed) load(1, true);
      else if (data) show(data);
      else if (!request) load(1);
    },
    refresh() { if (panel?.isConnected) load(1, true); },
  };
})();
