import json
import os
import re
import stat
import secrets
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer

BASE = Path("/var/lib/nexus-block-lab-007/live-receipts")
TOKEN = secrets.token_hex(32)

assert os.geteuid() == 0
assert os.uname().nodename == "Non"

identity = Path("/var/ossec/etc/client.keys").read_text().split()
assert identity[:2] == ["007", "nexus-wsl-fewxs-01"]

class Handler(BaseHTTPRequestHandler):

    def log_message(self, *args):
        pass

    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not secrets.compare_digest(
            self.headers.get("Authorization", ""),
            "Bearer " + TOKEN
        ):
            return self.reply(401, {"error": "unauthorized"})

        if self.path == "/health":
            return self.reply(200, {
                "ok": True,
                "agent_id": "007",
                "mode": "receipt-only"
            })

        match = re.fullmatch(r"/receipt/([0-9a-f]{32})", self.path)

        if not match:
            return self.reply(404, {"error": "not found"})

        rid = match.group(1)
        path = BASE / f"receipt-{rid}.json"

        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)

            with os.fdopen(fd) as f:
                info = os.fstat(f.fileno())

                assert stat.S_ISREG(info.st_mode)
                assert info.st_uid == 0
                assert stat.S_IMODE(info.st_mode) == 0o600
                assert info.st_size <= 8192

                r = json.loads(f.read(8193))

            if r.get("result") == "PENDING":
                return self.reply(409, {
                    "result": "RECOVERY_REVIEW_REQUIRED"
                })

            assert r["request_id"] == rid
            assert r["agent_id"] == "007"
            assert r["ip"] == "192.0.2.10"
            assert r["mode"] == "live_lab"
            assert r["duration_seconds"] == 300
            assert r["operation"] in ("block", "unblock", "status")
            assert r["result"] == "LIVE_SET_STATE_VERIFIED"
            assert type(r["blocked"]) is bool
            assert type(r["firewall_changed"]) is bool

            if r["operation"] == "block":
                assert r["blocked"] is True

            if r["operation"] == "unblock":
                assert r["blocked"] is False

            r["endpoint_execution_confirmed"] = True
            r["state_at_execution"] = True

            return self.reply(200, r)

        except FileNotFoundError:
            return self.reply(404, {"result": "RECEIPT_NOT_FOUND"})

        except Exception:
            return self.reply(409, {"result": "REVIEW_REQUIRED"})

server = HTTPServer(("127.0.0.1", 0), Handler)

print("LIVE_RECEIPT_API_PORT:", server.server_port, flush=True)
print("LIVE_RECEIPT_API_TOKEN:", TOKEN, flush=True)
print("LIVE_RECEIPT_API_READY", flush=True)

try:
    server.serve_forever()
except KeyboardInterrupt:
    pass
finally:
    server.server_close()
