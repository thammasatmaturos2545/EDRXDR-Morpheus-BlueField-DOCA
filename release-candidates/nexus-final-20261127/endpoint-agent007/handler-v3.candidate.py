#!/usr/bin/python3
import os
import sys
import re
import json
import fcntl
import stat
import subprocess
from pathlib import Path
from datetime import datetime, timezone

BASE = Path("/var/lib/nexus-block-lab-007")
IPS = ("192.0.2.10", "198.51.100.20")
TABLE = "nexus007_live"

POLICY = {
    "agent_id": "007",
    "allowed_ips": list(IPS),
    "duration_seconds": 300,
    "mode": "live_lab",
    "enabled": True
}

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def nft(*args):
    p = subprocess.run(
        ["/usr/sbin/nft", *args],
        capture_output=True,
        text=True,
        timeout=10,
        check=True
    )
    return p.stdout

def blocked(ip):
    require(ip in IPS, "INVALID_IP")
    found = False
    data = json.loads(
        nft("-j", "list", "set", "inet", TABLE, "blocked_ips")
    )
    sets = [x["set"] for x in data["nftables"] if "set" in x]

    require(len(sets) == 1, "UNEXPECTED_SET")
    s = sets[0]

    require(s["type"] == "ipv4_addr", "INVALID_SET_TYPE")
    require("timeout" in s.get("flags", []), "TIMEOUT_REQUIRED")

    elements = s.get("elem", [])
    if not isinstance(elements, list):
        elements = [elements]

    for item in elements:
        require(isinstance(item, dict), "UNTIMED_ELEMENT")
        element = item.get("elem", {})
        value = element.get("val")
        require(value in IPS, "UNEXPECTED_IP")

        if value == ip:
            found = True
        timeout = element.get("timeout", s.get("timeout"))
        expires = element.get("expires")

        require(type(timeout) is int and timeout == 300,
                "INVALID_TIMEOUT")

        require(type(expires) in (int, float)
                and 0 <= expires <= 300,
                "INVALID_EXPIRY")

    return found

def validate(r):
    require(set(r) == {
        "agent_id", "ip", "operation",
        "duration_seconds", "request_id", "mode"
    }, "INVALID_FIELDS")

    require(r["agent_id"] == "007", "INVALID_AGENT")
    require(r["ip"] in IPS, "INVALID_IP")
    require(r["mode"] == "live_lab", "INVALID_MODE")
    require(type(r["duration_seconds"]) is int
            and r["duration_seconds"] == 300, "INVALID_DURATION")
    require(r["operation"] in ("block", "unblock", "status"),
            "INVALID_OPERATION")
    require(isinstance(r["request_id"], str)
            and re.fullmatch(r"[0-9a-f]{32}", r["request_id"]),
            "INVALID_REQUEST_ID")

    # Retired unresolved request: never execute again.
    require(
        r["request_id"] != "67b7b882542046adb9abbb7c9ba13dba",
        "RETIRED_REQUEST_DENIED"
    )


def recovery_issues(folder):
    issues = []

    for p in folder.glob("receipt-*"):
        try:
            require(not p.is_symlink(), "SYMLINK")
            info = p.stat()
            require(info.st_uid == 0, "INVALID_OWNER")
            require(stat.S_IMODE(info.st_mode) == 0o600,
                    "INVALID_PERMISSIONS")
            require(info.st_size <= 8192, "INVALID_SIZE")
            r = json.loads(p.read_text())
            require(p.name == "receipt-" + r["request_id"] + ".json",
                    "INVALID_RECEIPT_NAME")

            if r.get("result") != "LIVE_SET_STATE_VERIFIED":
                issues.append(p.name)

        except Exception:
            issues.append(p.name)

    return issues



def consume_approval(r, base):
    import time

    if r["operation"] == "status":
        return

    info = base.stat()

    require(not base.is_symlink()
            and info.st_uid == 0
            and stat.S_IMODE(info.st_mode) == 0o700,
            "INVALID_APPROVAL_DIRECTORY")

    path = base / "manual-approval.json"

    fd = os.open(
        path,
        os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    )

    with os.fdopen(fd, "r") as f:
        info = os.fstat(f.fileno())

        require(stat.S_ISREG(info.st_mode)
                and info.st_uid == 0
                and stat.S_IMODE(info.st_mode) == 0o600
                and info.st_size <= 1024,
                "INVALID_APPROVAL_FILE")

        a = json.loads(f.read(1025))

    require(set(a) == {
        "agent_id", "ip", "operation", "expires_at", "request_id"
    }, "INVALID_APPROVAL_FIELDS")

    require(a["agent_id"] == r["agent_id"]
            and a["ip"] == r["ip"]
            and a["operation"] == r["operation"],
            "APPROVAL_SCOPE_MISMATCH")

    require(type(a["expires_at"]) is int
            and 0 < a["expires_at"] - time.time() <= 60,
            "APPROVAL_EXPIRED")


    require(
        a["request_id"] == r["request_id"],
        "APPROVAL_REQUEST_MISMATCH"
    )

    path.unlink()

def execute(r, folder):
    validate(r)
    folder.mkdir(mode=0o700, exist_ok=True)

    with (folder / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)

        if r["operation"] == "block":
            require(not recovery_issues(folder),
                    "RECOVERY_REVIEW_REQUIRED")

        path = folder / ("receipt-" + r["request_id"] + ".json")

        require(not path.exists()
                and not path.is_symlink(),
                "DUPLICATE_REQUEST")

        before = blocked(r["ip"])
        consume_approval(r, BASE)

        with path.open("x") as f:
            json.dump({**r, "result": "PENDING"}, f)
            f.flush()
            os.fsync(f.fileno())

        ip = r["ip"]
        op = r["operation"]

        if op == "block" and not before:
            nft("add", "element", "inet", TABLE, "blocked_ips",
                "{", ip, "timeout", "300s", "}")

        if op == "unblock" and before:
            nft("delete", "element", "inet", TABLE, "blocked_ips",
                "{", ip, "}")

        after = blocked(ip)

        if op == "block":
            require(after, "BLOCK_NOT_VERIFIED")
        elif op == "unblock":
            require(not after, "UNBLOCK_NOT_VERIFIED")

        result = {
            **r,
            "result": "LIVE_SET_STATE_VERIFIED",
            "blocked": after,
            "firewall_changed": before != after,
            "timestamp_utc": datetime.now(timezone.utc).isoformat()
        }

        temp = path.with_suffix(".tmp")
        with temp.open("x") as f:
            json.dump(result, f, indent=2)
            f.flush()
            os.fsync(f.fileno())

        os.replace(temp, path)
        return result

def main():
    os.umask(0o077)
    require(os.geteuid() == 0, "ROOT_REQUIRED")

    policy = BASE / "live-policy.json"
    require(policy.is_file() and not policy.is_symlink(),
            "LIVE_POLICY_NOT_ENABLED")

    info = policy.stat()
    require(info.st_uid == 0
            and stat.S_IMODE(info.st_mode) == 0o600,
            "INVALID_POLICY_PERMISSIONS")
    require(json.loads(policy.read_text()) == POLICY,
            "INVALID_POLICY")

    require(os.uname().nodename == "Non", "INVALID_HOST")

    identity = Path("/var/ossec/etc/client.keys").read_text().split()
    require(identity[:2] == ["007", "nexus-wsl-fewxs-01"],
            "INVALID_ENDPOINT")

    raw = sys.stdin.buffer.readline(65537)
    require(len(raw) <= 65536, "MESSAGE_TOO_LARGE")

    msg = json.loads(raw)

    require(msg["version"] == 1
            and msg["command"] == "add", "INVALID_COMMAND")

    r = msg["parameters"]["alert"]["data"]["nexus_live_lab"]

    print(json.dumps(execute(r, BASE / "live-receipts")))

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        sys.exit(1)
