(() => {
  "use strict";

  const $ = id => document.getElementById(id);
  const endpoint = "/api/nexus/v1/dfp-shadow-scores";
  let page = 1;
  let generation = 0;
  let active = null;

  const hex = value =>
    typeof value === "string" && /^[0-9a-f]{64}$/.test(value);

  function valid(data, requestedPage, filter) {
    if (!data ||
        data.schema_version !== "nexus-dfp-shadow-score-lab-v1" ||
        data.source !== "verified_historical_cpu_evidence" ||
        !hex(data.source_sha256) ||
        data.historical_only !== true ||
        data.score_calibrated !== false ||
        data.production_ready !== false ||
        data.independent_quality_accepted !== false ||
        data.automated_response_allowed !== false ||
        data.score_semantics !==
          "mean_squared_reconstruction_error_transformed_numeric_features" ||
        data.summary?.total_events !== 219 ||
        data.summary?.total_windows !== 62 ||
        data.summary?.raw_score_above_one !== 6 ||
        data.page !== requestedPage ||
        data.page_size !== 20 ||
        data.filter !== filter ||
        !Number.isSafeInteger(data.total_filtered) ||
        data.total_filtered < 0 ||
        data.total_filtered > 219 ||
        !Array.isArray(data.rows) ||
        data.rows.length !== Math.min(
          20, Math.max(0, data.total_filtered - (requestedPage - 1) * 20)
        )) return false;

    return data.rows.every(row =>
      /^H-\d{4}$/.test(row.event_id) &&
      /^W-\d{3}$/.test(row.window_id) &&
      row.ai_model === "dfp_cpu_autoencoder" &&
      hex(row.model_sha256) &&
      typeof row.ai_score === "number" &&
      Number.isFinite(row.ai_score) &&
      row.ai_score >= 0 &&
      row.ai_status === "historical_window_scored_uncalibrated" &&
      row.ai_severity === null &&
      !("event_ref" in row) &&
      !("window_ref" in row)
    );
  }

  async function load() {
    active?.abort();
    const controller = new AbortController();
    active = controller;
    const token = ++generation;
    const requestedPage = page;
    const filter = $("filter").value;

    $("status").textContent = "กำลังอ่านคะแนน AI ที่ตรวจสอบแล้ว...";
    $("results").replaceChildren();
    $("login").hidden = true;
    $("previous").disabled = true;
    $("next").disabled = true;

    try {
      const url = endpoint + "?" + new URLSearchParams({
        page: String(requestedPage), filter
      });

      const response = await fetch(url, {
        credentials: "same-origin",
        cache: "no-store",
        redirect: "error",
        signal: controller.signal
      });

      if (token !== generation) return;

      if (response.status === 401) {
        $("status").textContent = "ต้องเข้าสู่ระบบ NEXUS ก่อนอ่านคะแนน AI";
        $("login").hidden = false;
        return;
      }

      if (!response.ok) throw Error("API unavailable");

      const data = await response.json();
      if (token !== generation) return;
      if (!valid(data, requestedPage, filter)) throw Error("Invalid AI evidence");

      $("events").textContent = data.summary.total_events;
      $("windows").textContent = data.summary.total_windows;
      $("maximum").textContent = data.summary.max_score.toFixed(4);

      const fragment = document.createDocumentFragment();

      for (const row of data.rows) {
        const tr = document.createElement("tr");

        for (const value of [
          row.event_id,
          row.window_id,
          row.ai_score.toFixed(6),
          row.ai_model,
          "Scored — Uncalibrated"
        ]) {
          const td = document.createElement("td");
          td.textContent = value;
          tr.append(td);
        }

        tr.children[2].className = "score";
        fragment.append(tr);
      }

      $("results").replaceChildren(fragment);
      $("status").textContent = "Verified Historical Shadow Evidence";
      $("page-info").textContent =
        `${data.total_filtered} records · Page ${page} / ${Math.max(1, Math.ceil(data.total_filtered / 20))}`;

      $("previous").disabled = page <= 1;
      $("next").disabled = page * 20 >= data.total_filtered;

    } catch (error) {
      if (token !== generation || error.name === "AbortError") return;
      $("status").textContent =
        "ไม่สามารถอ่านคะแนนที่ตรวจสอบแล้วได้ — ไม่แสดงคะแนนจำลองหรือข้อมูลเก่า";
      $("page-info").textContent = "";
    }
  }

  $("filter").addEventListener("change", () => { page = 1; load(); });
  $("reload").addEventListener("click", () => load());
  $("previous").addEventListener("click", () => {
    if (page > 1) { page--; load(); }
  });
  $("next").addEventListener("click", () => { page++; load(); });

  load();
})();
