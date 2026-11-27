import { execFileSync } from "node:child_process";
import { verify as verifySignature } from "node:crypto";
import { NextResponse } from "next/server";
import {
  lstatSync, readFileSync, writeFileSync,
  renameSync, unlinkSync, linkSync,
  realpathSync
} from "node:fs";
import { join } from "node:path";
import { randomBytes, createHash, timingSafeEqual } from "node:crypto";
import { requireHistoryAuth } from "@/lib/history-auth";

import {
  generateRegistrationOptions,
  verifyRegistrationResponse,
  generateAuthenticationOptions,
  verifyAuthenticationResponse,
  type WebAuthnCredential
} from "@simplewebauthn/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const ORIGIN = "http://localhost:13187";
const RP_ID = "localhost";
const SESSION_SECONDS = 600;

let credential: WebAuthnCredential | null = null;

function credentialPath() {
  const dir = process.env.NEXUS_DEV_CREDENTIAL_DIR;
  if (!dir) throw new Error("CREDENTIAL_STORE_UNAVAILABLE");

  const info = lstatSync(dir);

  if (
    !info.isDirectory() ||
    realpathSync(dir) !== dir ||
    info.uid !== process.getuid?.() ||
    (info.mode & 0o777) !== 0o700
  ) {
    throw new Error("INVALID_CREDENTIAL_DIRECTORY");
  }

  return join(dir, "credential.json");
}

function loadCredential(): WebAuthnCredential | null {
  const path = credentialPath();

  try {
    const info = lstatSync(path);

    if (
      !info.isFile() ||
      info.uid !== process.getuid?.() ||
      (info.mode & 0o777) !== 0o600 ||
      info.size > 16384
    ) {
      throw new Error("INVALID_CREDENTIAL_FILE");
    }

    const data = JSON.parse(readFileSync(path, "utf8"));

    if (
      typeof data.id !== "string" ||
      !/^[A-Za-z0-9_-]+$/.test(data.id) ||
      typeof data.publicKey !== "string" ||
      !/^[A-Za-z0-9_-]+$/.test(data.publicKey) ||
      !Number.isSafeInteger(data.counter) ||
      data.counter < 0
    ) {
      throw new Error("INVALID_CREDENTIAL");
    }

    return {
      id: data.id,
      publicKey: new Uint8Array(
        Buffer.from(data.publicKey, "base64url")
      ),
      counter: data.counter
    };

  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "ENOENT") {
      return null;
    }
    throw error;
  }
}

function saveCredential(
  value: WebAuthnCredential,
  createOnly = false
) {
  const path = credentialPath();
  const temp = path + "." + randomBytes(16).toString("hex");

  try {
    writeFileSync(temp, JSON.stringify({
      id: value.id,
      publicKey: Buffer.from(value.publicKey)
        .toString("base64url"),
      counter: value.counter
    }), {
      mode: 0o600,
      flag: "wx"
    });

    if (createOnly) {
      linkSync(temp, path);
    } else {
      renameSync(temp, path);
    }

  } finally {
    try { unlinkSync(temp); } catch {}
  }
}

let pending: {
  type: "register" | "login";
  challenge: string;
  browser: string;
  expires: number;
} | null = null;

let session: {
  subject: string;
  hash: string;
  expires: number;
} | null = null;


let mockRequest: {
  request_id: string;
  subject: string;
  session_hash: string;
  grant_hash: string;
  operation: "block" | "unblock";
  ip: string;
  expires: number;
} | null = null;

let busy = false;

function hash(value: string) {
  return createHash("sha256")
    .update(value)
    .digest("hex");
}

function equal(a: string, b: string) {
  return timingSafeEqual(
    Buffer.from(hash(a)),
    Buffer.from(hash(b))
  );
}

function cookie(request: Request, name: string) {
  return (request.headers.get("cookie") || "")
    .split(";")
    .map(v => v.trim())
    .find(v => v.startsWith(name + "="))
    ?.slice(name.length + 1) || "";
}

function reply(data: object, status = 200) {
  return NextResponse.json({
    ...data,
    mode: "passkey_dev_identity_only",
    endpoint_authorized: false,
    dispatch_executed: false,
    automated_response_allowed: false
  }, {
    status,
    headers: {
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff"
    }
  });
}

function enrollmentAllowed(request: Request) {
  const expected = process.env.NEXUS_DEV_ENROLLMENT_TOKEN || "";
  const supplied = request.headers.get("x-nexus-enrollment") || "";

  return /^[a-f0-9]{64}$/.test(expected) &&
    equal(expected, supplied);
}


function credentialFingerprint() {
  if (!credential) return null;

  return hash(JSON.stringify({
    id: credential.id,
    publicKey: Buffer.from(
      credential.publicKey
    ).toString("base64url")
  }));
}


function verifyDevGrant() {
  const dir = "/var/tmp/nexus-passkey-integration-kpvGrM/grant-test";

  try {
    const key = readFileSync(join(dir, "admin-public.pem"));

    const fingerprint = createHash("sha256")
      .update(key)
      .digest("hex");

    if (
      fingerprint !==
      "c32ce4702295ebc3c422b849baa46bed32b67232a7d0a3c0646f202a4f170a23"
    ) return false;

    const raw = readFileSync(join(dir, "dev-grant-test.json"));
    const signature = readFileSync(join(dir, "dev-grant-test.sig"));

    if (
      raw.length > 4096 ||
      signature.length !== 64 ||
      !verifySignature(null, raw, key, signature)
    ) return false;

    const g = JSON.parse(raw.toString("utf8"));
    const now = Math.floor(Date.now() / 1000);

    return (
      g.version === 3 &&
      g.audience === "NEXUS_DEV_TEST_ONLY" &&
      /^[a-f0-9]{32}$/.test(g.grant_id) &&
      credentialFingerprint() !== null &&
      g.subject === credentialFingerprint() &&
      g.agent_id === "007" &&
      Array.isArray(g.allowed_ips) &&
      g.allowed_ips.length === 2 &&
      g.allowed_ips.includes("192.0.2.10") &&
      g.allowed_ips.includes("198.51.100.20") &&
      Array.isArray(g.operations) &&
      g.operations.length === 2 &&
      g.operations.includes("block") &&
      g.operations.includes("unblock") &&
      g.duration_seconds === 300 &&
      Number.isSafeInteger(g.issued_at) &&
      Number.isSafeInteger(g.expires_at) &&
      g.issued_at <= now &&
      now < g.expires_at &&
      g.expires_at - g.issued_at <= 600 &&
      g.live_dispatch_allowed === false &&
      g.automated_response_allowed === false
    );

  } catch {
    return false;
  }
}

function validSession(request: Request) {
  const supplied = cookie(request, "nexus_pk_dev");

  return !!session &&
    Date.now() < session.expires &&
    session.subject === credentialFingerprint() &&
    equal(session.hash, hash(supplied));
}

export async function POST(request: Request) {

  const auth = await requireHistoryAuth(request);
  if (auth) return auth;

  if (
    request.headers.get("host") !== "localhost:13187" ||
    request.headers.get("origin") !== ORIGIN ||
    request.headers.get("content-type") !== "application/json"
  ) {
    return reply({ok:false, reason:"ORIGIN_DENIED"}, 403);
  }

  if (busy) {
    return reply({ok:false, reason:"BUSY"}, 429);
  }

  busy = true;

  try {
    credential = loadCredential();

    if (!request.body) throw new Error("EMPTY_BODY");

    const reader = request.body.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;

    while (true) {
      const {done, value} = await reader.read();
      if (done) break;

      size += value.byteLength;

      if (size > 65536) {
        await reader.cancel();
        throw new Error("BODY_TOO_LARGE");
      }

      chunks.push(value);
    }

    const input = JSON.parse(
      Buffer.concat(chunks).toString("utf8")
    );



    if (input.action === "mock-prepare") {
      if (!validSession(request) || !session ||
          !verifyDevGrant()) {
        return reply({
          ok:false,
          reason:"AUTHORIZATION_REQUIRED"
        }, 403);
      }

      if (
        !["block", "unblock"].includes(input.operation) ||
        !["192.0.2.10", "198.51.100.20"].includes(input.ip)
      ) {
        return reply({
          ok:false,
          reason:"TARGET_NOT_AUTHORIZED"
        }, 403);
      }

      if (mockRequest && Date.now() < mockRequest.expires) {
        return reply({
          ok:false,
          reason:"REQUEST_BUSY"
        }, 409);
      }

      const grantRaw = readFileSync(
        "/var/tmp/nexus-passkey-integration-kpvGrM/grant-test/dev-grant-test.json"
      );

      mockRequest = {
        request_id: randomBytes(16).toString("hex"),
        subject: credentialFingerprint()!,
        session_hash: session.hash,
        grant_hash: createHash("sha256").update(grantRaw).digest("hex"),
        operation: input.operation,
        ip: input.ip,
        expires: Math.min(
          Date.now() + 60000,
          session.expires
        )
      };

      return reply({
        ok:true,
        reason:"MOCK_REQUEST_PREPARED",
        request_id:mockRequest.request_id,
        agent_id:"007",
        operation:mockRequest.operation,
        ip:mockRequest.ip,
        duration_seconds:300
      });
    }

    if (input.action === "mock-confirm") {
      if (!validSession(request) || !session ||
          !verifyDevGrant() || !mockRequest) {
        return reply({
          ok:false,
          reason:"AUTHORIZATION_REQUIRED"
        }, 403);
      }

      const item = mockRequest;

      if (
        input.request_id !== item.request_id ||
        credentialFingerprint() !== item.subject ||
        session.hash !== item.session_hash ||
        Date.now() >= item.expires
      ) {
        return reply({
          ok:false,
          reason:"REQUEST_BINDING_DENIED"
        }, 403);
      }

      const grantRaw = readFileSync(
        "/var/tmp/nexus-passkey-integration-kpvGrM/grant-test/dev-grant-test.json"
      );

      if (
        createHash("sha256").update(grantRaw).digest("hex")
          !== item.grant_hash
      ) {
        return reply({
          ok:false,
          reason:"GRANT_CHANGED"
        }, 403);
      }


      const raw = input.endpoint_receipt;
      const sig = input.endpoint_signature;

      if (
        typeof raw !== "string" || raw.length > 4096 ||
        typeof sig !== "string" ||
        !/^[A-Za-z0-9_-]{86}$/.test(sig)
      ) throw new Error("ENDPOINT_PROOF_REQUIRED");

      const key = readFileSync(
        "/var/tmp/nexus-passkey-integration-kpvGrM/grant-test/admin-public.pem"
      );

      if (
        createHash("sha256").update(key).digest("hex") !==
        "c32ce4702295ebc3c422b849baa46bed32b67232a7d0a3c0646f202a4f170a23" ||
        !verifySignature(null, Buffer.from(raw), key,
          Buffer.from(sig, "base64url"))
      ) throw new Error("ENDPOINT_SIGNATURE_DENIED");

      const proof = JSON.parse(raw);
      const now = Math.floor(Date.now()/1000);

      if (
        proof.mode !== "DEV_INTEGRATION_ONLY" ||
        proof.request_id !== item.request_id ||
        proof.subject !== item.subject ||
        proof.grant_hash !== item.grant_hash ||
        proof.agent_id !== "007" ||
        proof.ip !== item.ip ||
        proof.operation !== item.operation ||
        proof.duration_seconds !== 300 ||
        proof.handler_test !== true ||
        proof.dispatch_executed !== false ||
        !Number.isSafeInteger(proof.expires_at) ||
        now >= proof.expires_at ||
        proof.expires_at - now > 60
      ) throw new Error("ENDPOINT_PROOF_MISMATCH");

      execFileSync("python3", [
        "-I", "-B", "-c",
        `import sys
sys.path.insert(0, "/home/saiuser/nexus-approval-v3-dev-CSKIrx/bridge-v3")
from secure_live_adapter import prepare
from live_lab_transport007 import build_payload
r = prepare("007", sys.argv[1], sys.argv[2], sys.argv[3])
assert r["request_id"] == sys.argv[3]
build_payload(r)`,
        item.ip, item.operation, item.request_id
      ], {timeout:5000});

      mockRequest = null;

      return reply({
        ok:true,
        reason:"MOCK_AUTHORIZATION_VERIFIED",
        endpoint_proof_verified:true,
        transport_payload_verified:true,
        request_id:item.request_id,
        agent_id:"007",
        operation:item.operation,
        ip:item.ip,
        firewall_changed:false,
        simulated:true
      });
    }

    if (input.action === "grant-preview") {
      if (!validSession(request)) {
        return reply({
          ok: false,
          reason: "SESSION_REQUIRED"
        }, 403);
      }

      const verified = verifyDevGrant();

      return reply({
        ok: verified,
        identity_verified: true,
        dev_grant_verified: verified,
        reason: verified
          ? "DEV_GRANT_VERIFIED"
          : "GRANT_INVALID_OR_EXPIRED"
      }, verified ? 200 : 403);
    }

    if (input.action === "session") {
      const verified = validSession(request);

      return reply({
        ok: verified,
        identity_verified: verified,
        credential_fingerprint: verified
          ? credentialFingerprint() : null,
        remaining_seconds: verified && session
          ? Math.floor((session.expires - Date.now()) / 1000)
          : 0
      });
    }

    if (input.action === "logout") {
      if (validSession(request)) session = null;

      const response = reply({ok:true});
      response.cookies.delete("nexus_pk_dev");
      return response;
    }

    if (input.action === "register-options") {
      if (!enrollmentAllowed(request) || credential) {
        throw new Error("ENROLLMENT_DENIED");
      }

      const options = await generateRegistrationOptions({
        rpName: "NEXUS DEV",
        rpID: RP_ID,
        userName: "nexus-dev-operator",
        userID: randomBytes(32),
        attestationType: "none",
        authenticatorSelection: {
          userVerification: "required",
          residentKey: "preferred"
        }
      });

      const browser = randomBytes(32).toString("hex");

      pending = {
        type: "register",
        challenge: options.challenge,
        browser: hash(browser),
        expires: Date.now() + 120000
      };

      const response = reply({ok:true, options});

      response.cookies.set("nexus_pk_challenge", browser, {
        httpOnly:true, sameSite:"strict",
        path:"/", maxAge:120
      });

      return response;
    }

    if (input.action === "login-options") {
      if (!credential) throw new Error("REGISTER_FIRST");

      const options = await generateAuthenticationOptions({
        rpID: RP_ID,
        userVerification: "required",
        allowCredentials: [{id:credential.id}]
      });

      const browser = randomBytes(32).toString("hex");

      pending = {
        type: "login",
        challenge: options.challenge,
        browser: hash(browser),
        expires: Date.now() + 120000
      };

      const response = reply({ok:true, options});

      response.cookies.set("nexus_pk_challenge", browser, {
        httpOnly:true, sameSite:"strict",
        path:"/", maxAge:120
      });

      return response;
    }

    const challenge = pending;

    if (
      !challenge ||
      Date.now() >= challenge.expires ||
      !equal(
        challenge.browser,
        hash(cookie(request, "nexus_pk_challenge"))
      )
    ) {
      throw new Error("CHALLENGE_DENIED");
    }

    pending = null;

    if (
      input.action === "register-verify" &&
      challenge.type === "register" &&
      enrollmentAllowed(request) &&
      !credential
    ) {
      const result = await verifyRegistrationResponse({
        response: input.response,
        expectedChallenge: challenge.challenge,
        expectedOrigin: ORIGIN,
        expectedRPID: RP_ID,
        requireUserVerification: true
      });

      if (!result.verified || !result.registrationInfo) {
        throw new Error("REGISTRATION_FAILED");
      }

      saveCredential(result.registrationInfo.credential, true);
      credential = result.registrationInfo.credential;

      return reply({
        ok:true,
        reason:"PASSKEY_REGISTERED"
      });
    }

    if (
      input.action === "login-verify" &&
      challenge.type === "login" &&
      credential
    ) {
      const result = await verifyAuthenticationResponse({
        response: input.response,
        expectedChallenge: challenge.challenge,
        expectedOrigin: ORIGIN,
        expectedRPID: RP_ID,
        credential,
        requireUserVerification: true
      });

      if (!result.verified) {
        throw new Error("AUTHENTICATION_FAILED");
      }

      credential.counter = result.authenticationInfo.newCounter;
      saveCredential(credential);

      const token = randomBytes(32).toString("hex");

      session = {
        subject: credentialFingerprint()!,
        hash: hash(token),
        expires: Date.now() + SESSION_SECONDS * 1000
      };

      const response = reply({
        ok:true,
        identity_verified:true,
        credential_fingerprint:credentialFingerprint(),
        remaining_seconds:SESSION_SECONDS
      });

      response.cookies.set("nexus_pk_dev", token, {
        httpOnly:true,
        sameSite:"strict",
        path:"/",
        maxAge:SESSION_SECONDS
      });

      return response;
    }

    throw new Error("ACTION_DENIED");

  } catch {
    return reply({
      ok:false,
      reason:"PASSKEY_REQUEST_DENIED"
    }, 403);

  } finally {
    busy = false;
  }
}
