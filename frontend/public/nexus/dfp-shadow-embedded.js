(() => {
  "use strict";

  let active = null;
  let generation = 0;

  const make = (tag, value, cls) => {
    const e = document.createElement(tag);
    if (value !== undefined) e.textContent = String(value);
    if (cls) e.className = cls;
    return e;
  };

  function mount() {
    const root = document.getElementById("dfp-shadow-embedded-root");
    if (!root) return;

    active?.abort();
    const token = ++generation;
    let page = 1;

    root.replaceChildren();

    root.append(
      make("h2", "Morpheus DFP · Historical AI Scores"),
      make("p",
        "คะแนนจริงจาก CPU Inference · Historical Shadow · ไม่ใช่ Live AI Severity",
        "form-help")
    );

    const metrics = make("div");
    Object.assign(metrics.style, {
      display: "grid",
      gridTemplateColumns: "repeat(3,minmax(0,1fr))",
      gap: "12px",
      margin: "18px 0"
    });

    function metric(label) {
      const card = make("div", undefined, "panel");
      card.style.padding = "14px";
      card.append(make("small", label));

      const value = make("div", "—");
      Object.assign(value.style, {
        fontSize: "25px",
        fontWeight: "700",
        marginTop: "5px"
      });

      card.append(value);
      metrics.append(card);
      return value;
    }

    const events = metric("Correlated Event Contexts");
    const windows = metric("Scored Windows");
    const maximum = metric("Maximum Raw Score");

    root.append(metrics);

    root.append(make("p",
      "Raw Reconstruction Error · Scored — Uncalibrated · AI Severity ยังไม่ผ่าน Calibration",
      "notice warn"));

    const toolbar = make("div");
    Object.assign(toolbar.style, {
      display: "flex",
      gap: "10px",
      margin: "16px 0",
      alignItems: "center",
      flexWrap: "wrap"
    });

    const filter = make("select");
    filter.setAttribute("aria-label", "DFP Score Filter");

    for (const [value, label] of [
      ["all", "All scores"],
      ["above1", "Raw Score > 1"],
      ["atmost1", "Raw Score ≤ 1"]
    ]) {
      const option = make("option", label);
      option.value = value;
      filter.append(option);
    }

    const reload = make("button", "Reload", "button");
    const previous = make("button", "Previous", "button");
    const next = make("button", "Next", "button");

    for (const button of [reload, previous, next]) {
      button.type = "button";
    }

    toolbar.append(filter, reload, previous, next);
    root.append(toolbar);

    const status = make("p", "Loading AI scores...");
    status.setAttribute("role", "status");
    root.append(status);

    const tableBox = make("div");
    tableBox.style.overflowX = "auto";

    const table = make("table");
    table.style.width = "100%";
    table.style.borderCollapse = "collapse";

    const thead = make("thead");
    const header = make("tr");

    for (const label of [
      "Event", "Window", "Raw AI Score", "AI Model", "Status"
    ]) {
      const th = make("th", label);
      th.style.padding = "12px";
      th.style.textAlign = "left";
      header.append(th);
    }

    thead.append(header);
    const tbody = make("tbody");
    table.append(thead, tbody);
    tableBox.append(table);
    root.append(tableBox);

    const pageInfo = make("p", "");
    root.append(pageInfo);

    const hex = v =>
      typeof v === "string" && /^[0-9a-f]{64}$/.test(v);

    const valid = (d, requested, wantedFilter) =>
      d &&
      d.schema_version === "nexus-dfp-shadow-score-lab-v1" &&
      d.source === "verified_historical_cpu_evidence" &&
      d.source_sha256 ===
        "0d9dbb960e6c77512b38d55926071132612cb5f041694d041081cee6ec5fb588" &&
      d.historical_only === true &&
      d.score_calibrated === false &&
      d.production_ready === false &&
      d.automated_response_allowed === false &&
      d.independent_quality_accepted === false &&
      d.score_semantics ===
        "mean_squared_reconstruction_error_transformed_numeric_features" &&
      d.summary?.total_events === 219 &&
      d.summary?.total_windows === 62 &&
      d.summary?.raw_score_above_one === 6 &&
      Number.isFinite(d.summary?.max_score) &&
      d.summary.max_score >= 0 &&
      d.page === requested &&
      d.page_size === 20 &&
      d.filter === wantedFilter &&
      Number.isSafeInteger(d.total_filtered) &&
      d.total_filtered >= 0 &&
      d.total_filtered <= 219 &&
      Array.isArray(d.rows) &&
      d.rows.length === Math.min(
        20, Math.max(0, d.total_filtered - (requested - 1) * 20)
      ) &&
      d.rows.every(r =>
        /^H-\d{4}$/.test(r.event_id) &&
        /^W-\d{3}$/.test(r.window_id) &&
        r.ai_model === "dfp_cpu_autoencoder" &&
        hex(r.model_sha256) &&
        typeof r.ai_score === "number" &&
        Number.isFinite(r.ai_score) &&
        r.ai_score >= 0 &&
        r.ai_status === "historical_window_scored_uncalibrated" &&
        r.ai_severity === null &&
        !("event_ref" in r) &&
        !("window_ref" in r)
      );

    async function load() {
      active?.abort();

      const controller = new AbortController();
      active = controller;

      const id = ++generation;
      const requested = page;
      const wantedFilter = filter.value;

      tbody.replaceChildren();
      status.textContent = "กำลังอ่านคะแนน AI...";
      pageInfo.textContent = "";
      previous.disabled = true;
      next.disabled = true;

      const timeout = setTimeout(() => controller.abort(), 15000);

      try {
        const params = new URLSearchParams({
          page: String(requested),
          filter: wantedFilter
        });

        const response = await fetch(
          "/api/nexus/v1/dfp-shadow-scores?" + params,
          {
            credentials: "same-origin",
            cache: "no-store",
            redirect: "error",
            signal: controller.signal
          }
        );

        if (id !== generation || !root.isConnected) return;

        if (response.status === 401) {
          status.textContent = "ต้องเข้าสู่ระบบ NEXUS ก่อน";
          return;
        }

        if (!response.ok) throw Error("API unavailable");

        const d = await response.json();

        if (id !== generation || !root.isConnected) return;
        if (!valid(d, requested, wantedFilter)) {
          throw Error("Invalid evidence");
        }

        events.textContent = d.summary.total_events;
        windows.textContent = d.summary.total_windows;
        maximum.textContent = d.summary.max_score.toFixed(4);

        const fragment = document.createDocumentFragment();

        for (const r of d.rows) {
          const tr = make("tr");

          for (const value of [
            r.event_id,
            r.window_id,
            r.ai_score.toFixed(6),
            r.ai_model,
            "Scored — Uncalibrated"
          ]) {
            const td = make("td", value);
            td.style.padding = "12px";
            td.style.borderBottom =
              "1px solid rgba(148,163,184,0.15)";
            tr.append(td);
          }

          tr.children[2].style.fontWeight = "700";
          fragment.append(tr);
        }

        tbody.replaceChildren(fragment);

        status.textContent = "Verified Historical Shadow Evidence";

        pageInfo.textContent =
          `${d.total_filtered} records · Page ${page} / ` +
          Math.max(1, Math.ceil(d.total_filtered / 20));

        previous.disabled = page <= 1;
        next.disabled = page * 20 >= d.total_filtered;

      } catch (error) {
        if (id !== generation) return;
        status.textContent =
          "AI evidence ไม่พร้อมใช้งาน — ไม่แสดงคะแนนจำลอง";
      } finally {
        clearTimeout(timeout);
      }
    }

    filter.onchange = () => { page = 1; load(); };
    reload.onclick = () => load();
    previous.onclick = () => {
      if (page > 1) { page--; load(); }
    };
    next.onclick = () => { page++; load(); };

    load();
  }

  window.addEventListener("hashchange", () => {
    active?.abort();
    generation++;
  });

  window.NexusDfpShadowEmbedded = Object.freeze({ mount });
})();
