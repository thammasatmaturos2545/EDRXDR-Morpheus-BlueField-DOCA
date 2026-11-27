
(() => {
  "use strict";

  const $ = id => document.getElementById(id);

  let currentPage = 1;
  let busy = false;

  function addCell(tr, value) {
    const td = document.createElement("td");
    td.textContent = String(value ?? "");
    td.style.overflowWrap = "anywhere";
    tr.appendChild(td);
  }

  function thaiTime(value) {
    if (!value) return "—";
    const d = new Date(value);
    if (Number.isNaN(d.getTime())) return "—";
    return d.toLocaleString("en-GB", {
      timeZone: "Asia/Bangkok",
      year: "numeric",
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false
    });
  }


  function validLegacyAi(event) {
    return (
      event.ai_status === "matched" &&
      typeof event.ai_score === "number" &&
      Number.isFinite(event.ai_score) &&
      event.ai_score >= 0 &&
      event.ai_score <= 1 &&
      ["low_severity", "high_severity"].includes(event.ai_label)
    );
  }

  function validH100Canary(value) {
    return !!value &&
      value.ai_status === "experimental_gpu_scored_uncalibrated" &&
      value.gpu_backend === "native_morpheus_dfp" &&
      value.score_scope === "subject_5min_window" &&
      value.ai_severity === null &&
      value.source_coverage_accepted === false &&
      value.source_sync_completeness_validated === false &&
      value.eligibility_policy_approved === false &&
      typeof value.raw_anomaly_score === "number" &&
      Number.isFinite(value.raw_anomaly_score) &&
      value.raw_anomaly_score >= 0;
  }

  function addAiCell(tr, event) {
    const td = document.createElement("td");
    const status = event.ai_status;
    const h100 =
      validH100Canary(event.dfp_h100_step120) &&
      event.dfp_h100_step120.score_origin === "step120_store"
        ? event.dfp_h100_step120
        : validH100Canary(event.dfp_h100_step119) &&
      event.dfp_h100_step119.score_origin === "step119_snapshot"
        ? event.dfp_h100_step119
        : event.dfp_h100_canary;
    if (validH100Canary(h100)) {
      const score = document.createElement("strong");
      score.textContent =
        "Raw DFP: " + h100.raw_anomaly_score.toPrecision(6);

      const label = document.createElement("div");
      label.textContent =
        h100.score_origin === "step120_store"
          ? "H100 GPU · Step120 Stored Snapshot · Experimental"
          : h100.score_origin === "step119_snapshot"
          ? "H100 GPU · Step119 Snapshot · Experimental"
          : "H100 GPU · Canary · Experimental";
      label.style.fontSize = "11px";
      label.style.opacity = "0.75";

      td.appendChild(score);
      td.appendChild(label);
      td.title =
        "H100 DFP five-minute window score. " +
        "Uncalibrated; source gates pending. Not AI severity.";

      tr.appendChild(td);
      return;
    }

    if (event.dfp_step120_status === "pending_window") {
      td.textContent = "Pending window / inference";
      td.title = "No current-revision score. AI Risk: Not assessed.";
      tr.appendChild(td);
      return;
    }

    const pilot = event.dfp_pilot;

    if (
      pilot &&
      pilot.ai_status === "experimental_scored_uncalibrated" &&
      pilot.ai_severity === null &&
      pilot.score_scope === "subject_5min_window" &&
      typeof pilot.raw_anomaly_score === "number" &&
      Number.isFinite(pilot.raw_anomaly_score) &&
      pilot.raw_anomaly_score >= 0
    ) {
      const score = document.createElement("strong");
      score.textContent = pilot.raw_anomaly_score.toPrecision(6);

      const label = document.createElement("div");
      label.textContent = "DFP Pilot · Experimental";
      label.style.fontSize = "12px";
      label.style.opacity = "0.8";

      td.append(score, label);
      td.title =
        "Morpheus DFP reconstruction error for a subject/5-minute " +
        "window. Uncalibrated; not attack probability or AI severity. " +
        "Model SHA256: " + pilot.model_sha256;

    } else if (validLegacyAi(event)) {
      const score = document.createElement("strong");
      score.textContent =
        (event.ai_score * 100).toFixed(1) + " / 100";

      const label = document.createElement("div");
      label.textContent =
        event.ai_label === "high_severity"
          ? "High severity"
          : "Low severity";

      label.style.fontSize = "12px";
      label.style.opacity = "0.8";

      td.append(score, label);

      td.title =
        "Learned Wazuh severity score. " +
        "Not DFP anomaly score or attack probability.";

    } else if (status === "matched") {
      td.textContent = "Invalid AI result";
    } else if (status === "not_scored") {
      td.textContent = "Not scored";
    } else if (status === "conflict") {
      td.textContent = "Conflict";
    } else if (status === "unavailable") {
      td.textContent = "Unavailable";
    } else {
      td.textContent = "Not verified";
    }

    td.style.whiteSpace = "nowrap";
    td.style.overflowWrap = "anywhere";
    tr.appendChild(td);
  }

  function renderAiCoverage(root, events) {
    root.querySelector("#history-ai-context-banner")?.remove();

    const counts = {
      scored: 0,
      pendingWindow: 0,
      h100Step120: 0,
      h100Step119: 0,
      h100Canary: 0,
      pilot: 0,
      notScored: 0,
      conflict: 0,
      unavailable: 0,
      invalid: 0
    };

    for (const event of events) {
      if (validH100Canary(event.dfp_h100_step120) &&
          event.dfp_h100_step120.score_origin === "step120_store") {
        counts.h100Step120++;
      } else if (validH100Canary(event.dfp_h100_step119) &&
          event.dfp_h100_step119.score_origin === "step119_snapshot") {
        counts.h100Step119++;
      } else if (validH100Canary(event.dfp_h100_canary)) {
        counts.h100Canary++;
      } else if (event.dfp_step120_status === "pending_window") {
        counts.pendingWindow++;
      } else if (event.dfp_pilot &&
          event.dfp_pilot.ai_status ===
            "experimental_scored_uncalibrated") {
        counts.pilot++;
      } else if (validLegacyAi(event)) {
        counts.scored++;
      } else if (event.ai_status === "not_scored") {
        counts.notScored++;
      } else if (event.ai_status === "conflict") {
        counts.conflict++;
      } else if (event.ai_status === "unavailable") {
        counts.unavailable++;
      } else {
        counts.invalid++;
      }
    }

    const box = document.createElement("div");
    box.id = "history-ai-context-banner";
    box.className = "notice";

    Object.assign(box.style, {
      padding: "16px",
      margin: "12px 16px",
      display: "grid",
      gap: "8px"
    });

    const title = document.createElement("strong");
    title.textContent = "AI Analysis · Current History Page";

    const stats = document.createElement("div");
    stats.textContent =
      counts.pendingWindow + " Pending window / inference · " +
      counts.h100Step120 + " H100 Step120 scored · " +
      counts.h100Step119 + " H100 Step119 scored · " +
      counts.h100Canary + " H100 canary scored · " +
      counts.pilot + " DFP pilot experimental · " +
      counts.scored + " Legacy scored · " +
      counts.notScored + " Not scored · " +
      counts.conflict + " Conflicts · " +
      counts.unavailable + " Unavailable · " +
      counts.invalid + " Invalid / unverified";

    const explanation = document.createElement("p");
    explanation.className = "form-help";
    explanation.textContent =
      "Counts apply only to this page. H100 snapshot and Canary " +
      "scores are associated by Event UID with experimental " +
      "5-minute behavior windows; they are not continuous scoring. " +
      "Raw DFP is not attack probability or calibrated severity. " +
      "AI Risk: Not assessed (calibration pending). " +
      "Legacy scores remain separate.";

    const link = document.createElement("a");
    link.href = "#modellab";
    link.textContent = "View Historical DFP AI Scores in Model Lab";

    box.append(title, stats, explanation, link);

    const header = root.querySelector(".panel-header");

    if (header) {
      header.insertAdjacentElement("afterend", box);
    } else {
      root.prepend(box);
    }
  }

  async function loadHistory(page) {
    const root = $("history-view");
    if (!root || busy) return;

    busy = true;
    root.querySelector("#history-ai-context-banner")?.remove();

    $("history-error").textContent = "";
    $("history-summary").textContent = "Loading history...";
    $("history-prev").disabled = true;
    $("history-next").disabled = true;

    const params = new URLSearchParams({
      page: String(page),
      hours: $("history-hours").value,
      search: $("history-search").value.trim()
    });

    try {
      const response = await fetch(
        "/api/nexus/v1/history?" + params,
        { cache: "no-store", credentials: "same-origin", redirect: "error", signal: AbortSignal.timeout(30000) }
      );

      if (!response.ok) {
        throw new Error("History API HTTP " + response.status);
      }

      const data = await response.json();

      if (
        !Array.isArray(data.events) ||
        !Number.isSafeInteger(data.total) || data.total < 0 ||
        data.events.length > 100
      ) {
        throw new Error("Invalid history response");
      }

      if ($("history-view") !== root) return;

      // Development-only pilot overlay. Legacy history remains intact.
      if (location.port === "3187") {
        try {
          const ids = data.events
            .map(event => event.event_uid)
            .filter(uid =>
              typeof uid === "string" &&
              /^[0-9a-f]{64}$/.test(uid)
            );

          if (ids.length > 0) {
            const pilotResponse = await fetch(
              "/api/nexus/v1/dfp-pilot-event-scores",
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ event_uids: [...new Set(ids)] }),
                credentials: "same-origin",
                cache: "no-store",
                redirect: "error",
                signal: AbortSignal.timeout(10000)
              }
            );

            if (pilotResponse.ok) {
              const pilotData = await pilotResponse.json();

              if (
                pilotData.experimental === true &&
                pilotData.calibrated === false &&
                Array.isArray(pilotData.scores)
              ) {
                const byUid = new Map();

                for (const score of pilotData.scores) {
                  if (
                    ids.includes(score.event_uid) &&
                    score.ai_status ===
                      "experimental_scored_uncalibrated" &&
                    score.ai_severity === null &&
                    Number.isFinite(score.raw_anomaly_score) &&
                    score.raw_anomaly_score >= 0
                  ) {
                    byUid.set(score.event_uid, score);
                  }
                }

                for (const event of data.events) {
                  if (byUid.has(event.event_uid)) {
                    event.dfp_pilot = byUid.get(event.event_uid);
                  }
                }
              }
            }
          }
        } catch {
          // Preserve existing Wazuh history on pilot API failure.
        }
      }

      if ($("history-view") !== root) return;
      if (window.location.port === "3187" &&
          Array.isArray(data.events)) {
        try {
          const ids = [...new Set(
            data.events
              .map(event => event.event_uid)
              .filter(uid =>
                typeof uid === "string" &&
                /^[0-9a-f]{64}$/.test(uid)
              )
          )];

          if (ids.length > 0 && ids.length <= 100) {
            const response = await fetch(
              "/api/nexus/v1/dfp-h100-canary-event-scores",
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ event_uids: ids }),
                credentials: "same-origin",
                cache: "no-store",
                redirect: "error",
                signal: AbortSignal.timeout(10000)
              }
            );

            if (response.ok) {
              const payload = await response.json();

              if (
                payload.source === "nvidia_morpheus_dfp_h100_canary" &&
                payload.experimental === true &&
                payload.calibrated === false &&
                payload.source_gates_approved === false &&
                Array.isArray(payload.scores)
              ) {
                const mapped = new Map();

                for (const score of payload.scores) {
                  if (
                    score &&
                    typeof score.event_uid === "string" &&
                    ids.includes(score.event_uid) &&
                    validH100Canary(score) &&
                    !mapped.has(score.event_uid)
                  ) {
                    mapped.set(score.event_uid, score);
                  }
                }

                for (const event of data.events) {
                  if (mapped.has(event.event_uid)) {
                    event.dfp_h100_canary = mapped.get(event.event_uid);
                  }
                }
              }
            }
          }
        } catch {
          // Preserve CPU Pilot and historical History on H100 failure.
        }
      }

      // STEP119: H100 experimental snapshot, not continuous scoring.
      if (window.location.port === "3187") {
        try {
          const ids = [...new Set(
            data.events.map(event => event.event_uid)
              .filter(uid =>
                typeof uid === "string" &&
                /^[0-9a-f]{64}$/.test(uid)
              )
          )];

          if (ids.length > 0 && ids.length <= 100) {
            const response = await fetch(
              "/api/nexus/v1/dfp-h100-step119-event-scores",
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ event_uids: ids }),
                credentials: "same-origin",
                cache: "no-store",
                redirect: "error",
                signal: AbortSignal.timeout(10000)
              }
            );

            if (response.ok) {
              const payload = await response.json();

              if (
                payload.source ===
                  "nvidia_morpheus_dfp_h100_step119_snapshot" &&
                payload.snapshot_only === true &&
                payload.experimental === true &&
                payload.calibrated === false &&
                payload.source_gates_approved === false &&
                payload.scored_windows === 8 &&
                payload.event_associations === 15 &&
                Array.isArray(payload.scores)
              ) {
                const mapped = new Map();

                for (const score of payload.scores) {
                  if (
                    score &&
                    ids.includes(score.event_uid) &&
                    validH100Canary(score) &&
                    score.score_origin === "step119_snapshot" &&
                    !mapped.has(score.event_uid)
                  ) {
                    mapped.set(score.event_uid, score);
                  }
                }

                for (const event of data.events) {
                  if (mapped.has(event.event_uid)) {
                    event.dfp_h100_step119 =
                      mapped.get(event.event_uid);
                  }
                }

                if (mapped.size > 0) {
                  const banner = root.querySelector(
                    "#history-ai-context-banner"
                  );

                  if (banner) {
                    const note = document.createElement("div");
                    note.textContent =
                      "H100 Step119 Snapshot: " + mapped.size +
                      " event associations on this page. " +
                      "Experimental · Uncalibrated · Not AI severity.";
                    banner.appendChild(note);
                  }
                }
              }
            }
          }
        } catch {
          // Preserve History, Canary, and CPU Pilot on failure.
        }
      }

      // STEP120: H100 experimental snapshot, not continuous scoring.
      if (window.location.port === "3187") {
        try {
          const ids = [...new Set(
            data.events.map(event => event.event_uid)
              .filter(uid =>
                typeof uid === "string" &&
                /^[0-9a-f]{64}$/.test(uid)
              )
          )];

          if (ids.length > 0 && ids.length <= 100) {
            const response = await fetch(
              "/api/nexus/v1/dfp-step120-store-event-scores",
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ event_uids: ids }),
                credentials: "same-origin",
                cache: "no-store",
                redirect: "error",
                signal: AbortSignal.timeout(10000)
              }
            );

            if (response.ok) {
              const payload = await response.json();

              if (
                payload.source ===
                  "step120_dynamic_store" &&
                payload.snapshot_only === true &&
                payload.experimental === true &&
                payload.calibrated === false &&
                payload.source_gates_approved === false &&
                payload.continuous_scoring_implemented === false &&
                Array.isArray(payload.statuses) &&
                Array.isArray(payload.scores)
              ) {
                for (const item of payload.statuses) {
                  if (item && ids.includes(item.event_uid) &&
                      ["pending_window", "scored_snapshot", "not_in_store"]
                        .includes(item.status)) {
                    for (const event of data.events) {
                      if (event.event_uid === item.event_uid) {
                        event.dfp_step120_status = item.status;
                      }
                    }
                  }
                }
                const mapped = new Map();

                for (const score of payload.scores) {
                  if (
                    score &&
                    ids.includes(score.event_uid) &&
                    validH100Canary(score) &&
                    score.score_origin === "step120_store" &&
                    !mapped.has(score.event_uid)
                  ) {
                    mapped.set(score.event_uid, score);
                  }
                }

                for (const event of data.events) {
                  if (mapped.has(event.event_uid)) {
                    event.dfp_h100_step120 =
                      mapped.get(event.event_uid);
                  }
                }

                if (mapped.size > 0) {
                  const banner = root.querySelector(
                    "#history-ai-context-banner"
                  );

                  if (banner) {
                    const note = document.createElement("div");
                    note.textContent =
                      "H100 Step120 Snapshot: " + mapped.size +
                      " event associations on this page. " +
                      "Experimental · Uncalibrated · Not AI severity.";
                    banner.appendChild(note);
                  }
                }
              }
            }
          }
        } catch {
          // Preserve History, Canary, and CPU Pilot on failure.
        }
      }

      if ($("history-view") !== root) return;
      renderAiCoverage(root, data.events);
      for (const th of root.querySelectorAll("th")) {
        if (th.textContent.trim().toLowerCase() === "ai severity") {
          th.textContent = "AI Score / Evidence";
        }
      }

      const fragment = document.createDocumentFragment();

      for (const event of data.events) {
        const tr = document.createElement("tr");

        addCell(tr, thaiTime(event.timestamp_utc));
        addCell(tr, event.rule_id);
        addCell(
          tr,
          (event.agent_name || "Unknown") +
          " (" + (event.agent_id || "—") + ")"
        );
        addCell(tr, event.description);
        addAiCell(tr, event);
        addCell(tr, event.event_uid || "—");


        fragment.appendChild(tr);
      }

      $("history-rows").replaceChildren(fragment);

      currentPage = data.page;

      $("history-summary").textContent =
        data.total.toLocaleString() +
        " matching events · " +
        data.events.length +
        " displayed · Historical snapshot";

      $("history-page").textContent =
        "Page " + currentPage + " of " + data.total_pages;

      $("history-prev").disabled = currentPage <= 1;
      $("history-next").disabled = !data.has_next;

    } catch (error) {
      if ($("history-view") === root) {
        $("history-rows").replaceChildren();
        $("history-summary").textContent =
          "History could not be loaded";
        $("history-error").textContent =
          error.message || "Unknown error";
      }
    } finally {
      busy = false;
    }
  }

  // Dev-only refresh reads persisted evidence; never starts inference.
  window.setInterval(() => {
    if (location.port === "3187" &&
        location.hash === "#allevents" && !document.hidden && !busy) {
      loadHistory(currentPage || 1);
    }
  }, 20000);

  function activate() {
    if (location.hash === "#allevents") {
      loadHistory(1);
    }
  }

  document.addEventListener("click", event => {
    const id = event.target.closest("button")?.id;

    if (id === "history-go") loadHistory(1);
    if (id === "history-prev") loadHistory(currentPage - 1);
    if (id === "history-next") loadHistory(currentPage + 1);
  });

  document.addEventListener("change", event => {
    if (event.target.id === "history-hours") loadHistory(1);
  });

  document.addEventListener("keydown", event => {
    if (
      event.target.id === "history-search" &&
      event.key === "Enter"
    ) {
      event.preventDefault();
      loadHistory(1);
    }
  });

  window.addEventListener("hashchange", activate);

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", activate);
  } else {
    activate();
  }
})();
