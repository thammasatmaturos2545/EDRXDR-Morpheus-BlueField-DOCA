
(() => {
  "use strict";
  if (location.port !== "3187" ||
      !["localhost", "127.0.0.1"].includes(location.hostname)) return;

  const MODEL = "wazuh-severity-context-v2-balanced-20261008T190719Z-1398863";
  const HEX = /^[0-9a-f]{64}$/;
  let lastKey = "", lastFetch = 0, active, scheduled;
  let cachedMessage = "Checking historical evidence…";
  let cachedScores = new Map();
  const marks = "[data-historical-severity-check]";

  function rows() {
    const root = document.querySelector("#history-view");
    if (!root) return [];
    const found = [];
    for (const tr of root.querySelectorAll("tbody tr")) {
      const uid = Array.from(tr.cells)
        .filter(td => !td.hasAttribute("data-historical-severity-check"))
        .map(td => td.textContent.trim())
        .find(text => HEX.test(text));
      if (uid) found.push({tr, uid});
    }
    return found;
  }

  function paint(message, scores = new Map()) {
    cachedMessage = message;
    cachedScores = scores;
    for (const {tr, uid} of rows()) {
      const table = tr.closest("table");
      const head = table?.querySelector("thead tr");
      if (head && !head.querySelector(marks)) {
        const th = document.createElement("th");
        th.setAttribute("data-historical-severity-check", "");
        th.textContent = "AI SEVERITY · VERIFIED CHECKS";
        th.title = "Isolated historical model check; separate from live AI and DFP";
        head.appendChild(th);
      }
      let td = tr.querySelector(marks);
      if (!td) {
        td = document.createElement("td");
        td.setAttribute("data-historical-severity-check", "");
        tr.appendChild(td);
      }
      const score = scores.get(uid);
      const signature = JSON.stringify([
        uid, message, score?.score_origin, score?.high_severity_score,
        score?.predicted_label
      ]);
      if (td.dataset.severitySignature === signature &&
          td.childNodes.length > 0) continue;
      td.dataset.severitySignature = signature;
      td.removeAttribute("title");
      td.replaceChildren();
      if (!score) {
        td.textContent = message;
        continue;
      }
      const title = document.createElement("strong");
      title.textContent = "Scored · " + score.predicted_label;
      const detail = document.createElement("div");
      detail.textContent =
        "Raw score: " + score.high_severity_score.toFixed(8) +
        " · " + (score.score_origin === "new_event_shadow" ? "New-event shadow" : "Historical check");
      detail.style.fontSize = "12px";
      td.append(title, detail);
      td.title =
        "Learned Wazuh severity proxy; not attack probability. " +
        "Verified model check; production_ready=false. Mode: " + score.score_origin;
    }
  }

  async function refresh() {
    const current = rows();
    if (!current.length) {
      active?.abort();
      active = null;
      lastKey = "";
      return;
    }
    const ids = [...new Set(current.map(row => row.uid))].sort();
    if (ids.length > 100) {
      paint("Historical check unavailable");
      return;
    }
    const key = ids.join(",");
    const changed = key !== lastKey;
    if (!changed && Date.now() - lastFetch < 60000) {
      paint(cachedMessage, cachedScores);
      return;
    }
    lastKey = key;
    lastFetch = Date.now();
    active?.abort();
    const controller = new AbortController();
    active = controller;
    if (changed) paint("Checking historical evidence…");
    else paint(cachedMessage, cachedScores);
    const timeout = setTimeout(() => controller.abort(), 10000);

    try {
      const response = await fetch(
        "/api/nexus/v1/severity-score-store-event-scores", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          credentials: "same-origin",
          cache: "no-store",
          redirect: "error",
          signal: controller.signal,
          body: JSON.stringify({event_uids: ids})
        });
      if (!response.ok) throw new Error("Unavailable");
      const data = await response.json();
      if (active !== controller) return;
      if (data.source !== "verified_severity_score_store" ||
          data.processing_mode !== "mixed_verified_checks" ||
          data.production_ready !== false ||
          data.automated_response_allowed !== false ||
          !Array.isArray(data.scores) || data.scores.length > ids.length) {
        throw new Error("Invalid evidence");
      }
      const mapped = new Map();
      for (const score of data.scores) {
        if (!score || !ids.includes(score.event_uid) ||
            mapped.has(score.event_uid) ||
            score.model_name !== MODEL ||
            !["isolated_historical_check", "new_event_shadow"].includes(score.score_origin) ||
            typeof score.high_severity_score !== "number" ||
            !Number.isFinite(score.high_severity_score) ||
            score.high_severity_score < 0 ||
            score.high_severity_score > 1 ||
            score.predicted_label !== (
              score.high_severity_score >= 0.5
                ? "high_severity" : "low_severity"
            )) throw new Error("Invalid score");
        mapped.set(score.event_uid, score);
      }
      paint("No historical check", mapped);
    } catch {
      if (active === controller) paint("Historical check unavailable");
    } finally {
      clearTimeout(timeout);
    }
  }

  const observer = new MutationObserver(records => {
    const relevant = records.some(record => {
      const element = record.target instanceof Element
        ? record.target : record.target.parentElement;
      return !element?.closest(marks);
    });
    if (!relevant) return;
    clearTimeout(scheduled);
    scheduled = setTimeout(refresh, 150);
  });
  observer.observe(document.body, {childList: true, subtree: true});
  setInterval(refresh, 20000);
  refresh();
})();
