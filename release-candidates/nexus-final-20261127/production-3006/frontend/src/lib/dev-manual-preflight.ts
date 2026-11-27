import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { resolve } from "node:path";

const run = promisify(execFile);

type Result = {
  ok: boolean;
  reason: string;
  expires_in?: number;
};

export async function checkApproval(
  agent?: string,
  ip?: string,
  operation?: string
): Promise<Result> {
  try {
    const journalOnly = agent === undefined &&
      ip === undefined && operation === undefined;

    if (!journalOnly && (
      agent !== "007" ||
      !["192.0.2.10", "198.51.100.20"].includes(ip || "") ||
      !["block", "unblock"].includes(operation || "")
    )) {
      return {ok: false, reason: "TARGET_NOT_AUTHORIZED"};
    }

    const started = performance.now();

    const {stdout} = await run(
      "/usr/bin/python3",
      ["-I", "-B",
        resolve(process.cwd(),
          "server/manual-approval/preflight.py"),
        ...(journalOnly
          ? ["--journal-only"]
          : [agent!, ip!, operation!])
      ],
      {timeout: 15000, maxBuffer: 4096}
    );

    const data = JSON.parse(stdout);

    if (
      data.mode !== "dev_approval_preflight" ||
      typeof data.ok !== "boolean" ||
      typeof data.reason !== "string" ||
      !/^[A-Z_]{1,64}$/.test(data.reason) ||
      data.dispatch_executed !== false ||
      data.approval_consumed !== false ||
      data.production_approved !== false ||
      data.automated_response_allowed !== false
    ) {
      throw new Error("INVALID_PREFLIGHT");
    }

    if (!data.ok) {
      return {ok: false, reason: data.reason};
    }

    if (journalOnly && data.reason === "JOURNAL_CLEAR") {
      return {ok: true, reason: data.reason};
    }

    if (
      journalOnly ||
      data.reason !== "APPROVAL_FILE_VALID" ||
      !Number.isInteger(data.expires_in) ||
      data.expires_in <= 0 ||
      data.expires_in > 60
    ) {
      throw new Error("INVALID_APPROVAL");
    }

    const remaining = Math.floor(
      data.expires_in - (performance.now() - started) / 1000
    );

    if (remaining <= 0) {
      return {ok: false, reason: "APPROVAL_EXPIRED"};
    }

    return {
      ok: true,
      reason: data.reason,
      expires_in: remaining
    };

  } catch {
    return {ok: false, reason: "APPROVAL_PREFLIGHT_FAILED"};
  }
}
