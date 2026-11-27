
"use strict";

const fs = require("node:fs");
const crypto = require("node:crypto");
const assert = require("node:assert/strict");
const Module = require("node:module");
const path = require("node:path");

const frontend = process.cwd();
const localRequire = Module.createRequire(
  path.join(frontend, "package.json")
);
const ts = localRequire("typescript");

assert.equal(ts.version, "5.9.3");

const root = path.join(process.cwd(), "src/lib") + path.sep;

function loadPinned(name, expected) {
  const filename = root + name;
  const source = fs.readFileSync(filename, "utf8");

  const actual = crypto.createHash("sha256")
    .update(source).digest("hex");

  assert.equal(actual, expected, "SOURCE_HASH_DRIFT");

  const compiled = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
    },
  });

  const instance = new Module(filename, module);
  instance.filename = filename;
  instance.paths = [];
  instance._compile(compiled.outputText, filename);

  return instance.exports;
}

const quality = loadPinned(
  "model-quality.ts",
  "fda5bf8d6167cd6c5cc0b6dd065ab2645ae3351b753167f9ce00bae26808196b"
);

const risk = loadPinned(
  "threat-risk-evidence.ts",
  "14f176f21ffaed9efc0c29bd7f6b5c633ac652e60cf17469647f12a1f1a0355b"
);

let passed = 0;
let failed = 0;

function test(name, fn) {
  try {
    fn();
    passed++;
    console.log("PASS:", name);
  } catch (error) {
    failed++;
    console.log("FAIL:", name);
    console.log("  Reason:", String(error.message).slice(0, 160));
  }
}

const H = "a".repeat(64);
const H2 = "b".repeat(64);
const MODEL = risk.MODEL;

function metrics() {
  return {
    n: 2, tp: 1, fp: 0, tn: 1, fn: 0,
    precision: 1, recall: 1, f1: 1,
    false_positive_rate: 0,
  };
}

function qualityReport() {
  return {
    scope: "development_only",
    threshold: 0.5,
    overall: metrics(),
    per_rule: { "5402": metrics() },
    proposed_limits: {
      precision: 0.5,
      recall: 0.5,
      f1: 0.5,
      false_positive_rate: 0.5,
    },
    proposed_gate_results: {
      precision: true,
      recall: true,
      f1: true,
      false_positive_rate: true,
      per_rule: true,
    },
    development_numeric_gate_pass: false,
    shadow_authorized: false,
    production_ready: false,
    limitations: ["Synthetic contract fixture only"],
  };
}

function parityReport() {
  return {
    status: "PASS",
    rows: 2,
    compared_rows: 2,
    max_absolute_score_error: 0,
    threshold: 0.5,
    checkpoint: "synthetic-fixture",
    checkpoint_weights_sha256: H,
    dataset_manifest_sha256: H2,
    held_out_data_used: false,
    raw_event_check: {
      status: "PASS",
      reconstructed_rows: 2,
      held_out_data_used: false,
    },
  };
}

test("quality report valid structure", () => {
  assert.equal(
    quality.isQualityReport(qualityReport()), true
  );
});

test("quality report rejects incorrect confusion counts", () => {
  const r = qualityReport();
  r.overall.n = 99;
  assert.equal(quality.isQualityReport(r), false);
});

test("quality report rejects invalid metric range", () => {
  const r = qualityReport();
  r.overall.precision = 1.5;
  assert.equal(quality.isQualityReport(r), false);
});

test("quality report rejects production scope", () => {
  const r = qualityReport();
  r.scope = "production";
  assert.equal(quality.isQualityReport(r), false);
});

test("quality report rejects malformed gate", () => {
  const r = qualityReport();
  r.proposed_gate_results.f1 = "PASS";
  assert.equal(quality.isQualityReport(r), false);
});

test("parity report valid structure", () => {
  assert.equal(quality.isParityReport(parityReport()), true);
});

test("parity report rejects bad hash", () => {
  const r = parityReport();
  r.checkpoint_weights_sha256 = "invalid";
  assert.equal(quality.isParityReport(r), false);
});

test("quality evidence valid structure", () => {
  const evidence = {
    run_id: "synthetic",
    checked_at: "synthetic",
    source: {
      quality_sha256: H,
      parity_sha256: H2,
    },
    quality: qualityReport(),
    parity: parityReport(),
  };

  assert.equal(quality.isQualityEvidence(evidence), true);
});

function sourceData(source, status, scores = []) {
  return {
    source,
    experimental: true,
    calibrated: false,
    source_gates_approved: false,
    snapshot_only: true,
    continuous_scoring_implemented: false,
    statuses: [{ event_uid: H, status }],
    scores,
  };
}

function syntheticScore(origin = "private_candidate_job") {
  return {
    event_uid: H,
    model_sha256: MODEL,
    score_origin: origin,
    raw_anomaly_score: 0.25,
    score_scope: "subject_5min_window",
    gpu_backend: "native_morpheus_dfp",
    ai_severity: null,
    ai_risk_level: null,
    risk_level: null,
    risk_status: "not_assessed",
    risk_evidence_contract: "risk-lineage-v0-draft",
    source_coverage_accepted: false,
    source_sync_completeness_validated: false,
    eligibility_policy_approved: false,
    window_revision: 1,
    window_start_utc: "2026-11-23T00:00:00Z",
    lineage: {
      window_key_sha256: H,
      subject_ref_sha256: H,
      endpoint_ref_sha256: H,
      result_sha256_reference: H,
      candidate_sha256_reference: H,
      store_membership_checked: true,
      store_subject_endpoint_match_checked: true,
      current_window_revision_checked: true,
      artifact_files_rehashed: false,
      agent_model_scope_approved: false,
      experimental_job_scope_sha256: H,
      source_membership_reconciled_at_read: true,
      store_kind: "private_candidate_job",
    },
  };
}

test("missing score remains insufficient evidence", () => {
  const result = risk.projectRiskEvidence(
    sourceData("dfp_private_candidate_store", "not_in_store"),
    [H]
  );

  assert.equal(result.items[0].risk_status, "insufficient_evidence");
  assert.equal(result.items[0].risk_level, null);
  assert.equal(result.items[0].risk_score, null);
  assert.equal(result.production_ready, false);
});

test("pending window remains pending", () => {
  const result = risk.projectRiskEvidence(
    sourceData("dfp_private_candidate_store", "pending_window"),
    [H]
  );

  assert.equal(result.items[0].risk_status, "pending");
  assert.equal(result.items[0].risk_level, null);
});

test("raw DFP score does not create AI risk", () => {
  const result = risk.projectRiskEvidence(
    sourceData(
      "dfp_private_candidate_store",
      "scored_snapshot",
      [syntheticScore()]
    ),
    [H]
  );

  assert.equal(result.items[0].risk_status, "not_assessed");
  assert.equal(result.items[0].risk_level, null);
  assert.equal(result.items[0].risk_score, null);
  assert.equal(result.calibrated, false);
  assert.equal(result.automated_response_allowed, false);
});

test("unapproved AI risk level is rejected", () => {
  const score = syntheticScore();
  score.ai_risk_level = "high";

  assert.throws(() => risk.projectRiskEvidence(
    sourceData(
      "dfp_private_candidate_store",
      "scored_snapshot",
      [score]
    ),
    [H]
  ));
});

test("wrong model SHA is rejected", () => {
  const score = syntheticScore();
  score.model_sha256 = H2;

  assert.throws(() => risk.projectRiskEvidence(
    sourceData(
      "dfp_private_candidate_store",
      "scored_snapshot",
      [score]
    ),
    [H]
  ));
});

test("unapproved calibration is rejected", () => {
  const data = sourceData(
    "dfp_private_candidate_store",
    "not_in_store"
  );
  data.calibrated = true;

  assert.throws(() => risk.projectRiskEvidence(data, [H]));
});

test("duplicate event IDs are rejected", () => {
  assert.throws(() => risk.projectRiskEvidence(
    sourceData("dfp_private_candidate_store", "not_in_store"),
    [H, H]
  ));
});

test("ambiguous score store overlap is rejected", () => {
  const oldData = sourceData(
    "step120_dynamic_store",
    "scored_snapshot",
    [syntheticScore("step120_store")]
  );

  const newData = sourceData(
    "dfp_private_candidate_store",
    "scored_snapshot",
    [syntheticScore()]
  );

  assert.throws(() =>
    risk.mergeDfpEvidence(oldData, newData, [H])
  );
});

test("non-overlapping store merge preserves scope", () => {
  const oldData = sourceData(
    "step120_dynamic_store",
    "not_in_store"
  );

  const newData = sourceData(
    "dfp_private_candidate_store",
    "scored_snapshot",
    [syntheticScore()]
  );

  const combined = risk.mergeDfpEvidence(
    oldData, newData, [H]
  );

  const projected = risk.projectRiskEvidence(
    combined, [H]
  );

  assert.equal(
    combined.source,
    "dfp_combined_experimental_store"
  );
  assert.equal(projected.items[0].risk_level, null);
  assert.equal(projected.items[0].risk_score, null);
  assert.equal(projected.production_ready, false);
});

console.log("\n=== TEST SUMMARY ===");
console.log("Passed:", passed);
console.log("Failed:", failed);
console.log("Synthetic fixtures only: YES");
console.log("Live API calls: NO");
console.log("AI Risk acceptance: NOT GRANTED");

if (failed !== 0) process.exitCode = 1;
