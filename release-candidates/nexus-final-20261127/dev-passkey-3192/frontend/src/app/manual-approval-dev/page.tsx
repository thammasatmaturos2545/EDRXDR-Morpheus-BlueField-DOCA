
"use client";

import { useState } from "react";
import Link from "next/link";

export default function ManualApprovalDev() {
  const [result, setResult] = useState("Ready");
  const [busy, setBusy] = useState(false);

  async function check() {
    setBusy(true);
    try {
      const response = await fetch(
        "/api/nexus/v1/live008-alert-manual",
        {
          method: "POST",
          cache: "no-store",
          redirect: "error"
        }
      );

      const data = await response.json();
      setResult(JSON.stringify(data, null, 2));

    } catch {
      setResult("SAFETY_CHECK_UNAVAILABLE");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main style={{padding: 32, maxWidth: 900}}>
      <Link href="/overview">Back to NEXUS Overview</Link>
      <h1>Manual Response - DEV 3187</h1>
      <p>Read-only Journal Safety Check</p>
      <p>No live dispatch. Administrator approval remains required.</p>

      <button
        disabled={busy}
        onClick={check}
        style={{
          padding: 12,
          border: "1px solid #64748b",
          borderRadius: 8
        }}
      >
        {busy ? "Checking..." : "Check Manual Response Safety"}
      </button>

      <pre style={{padding: 20, whiteSpace: "pre-wrap"}}>
        {result}
      </pre>
    </main>
  );
}
