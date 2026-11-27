import os
import sys
import json
import time
import stat
import fcntl
import getpass
import socketserver
import subprocess
import urllib.request
import urllib.error

from pathlib import Path

from secure_live_adapter import prepare, IPS
from live_lab_coordinator007 import execute
from live_lab_journal007 import ResponseJournal

os.umask(0o077)

SOURCE = Path(__file__).resolve().parent
ROOT = Path("/home/saiuser/nexus007-transport-candidate-qFl2oS/runtime007")

ROOT.mkdir(mode=0o700, exist_ok=True)

assert not ROOT.is_symlink()
assert ROOT.stat().st_uid == os.getuid()
assert stat.S_IMODE(ROOT.stat().st_mode) == 0o700

SOCKET = ROOT / "bridge.sock"
MANAGER = "wazuh-wazuh.manager-1"

lock = (ROOT / "bridge.lock").open("a")
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

assert not SOCKET.exists(), "SOCKET_ALREADY_EXISTS"

journal = ResponseJournal(ROOT / "journal.sqlite3")

user = getpass.getpass("Wazuh API Username: ")
password = getpass.getpass("Wazuh API Password: ")
token = getpass.getpass("Agent007 Receipt Token: ")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise RuntimeError("REDIRECT_DENIED")

opener = urllib.request.build_opener(
    urllib.request.ProxyHandler({}),
    NoRedirect()
)

def receipt_get(path):
    req = urllib.request.Request(
        "http://127.0.0.1:40871" + path,
        headers={"Authorization": "Bearer " + token}
    )

    with opener.open(req, timeout=5) as response:
        raw = response.read(4097)

    assert len(raw) <= 4096
    return json.loads(raw)

def preflight():
    try:
        result = receipt_get("/health")
        return (
            result.get("ok") is True
            and result.get("agent_id") == "007"
            and result.get("mode") == "receipt-only"
        )
    except Exception:
        return False

REMOTE = "import sys, types\n"

for name in ("secure_live_adapter", "live_lab_transport007"):
    source = (SOURCE / (name + ".py")).read_text()
    REMOTE += (
        f"m = types.ModuleType({name!r})\n"
        f"sys.modules[{name!r}] = m\n"
        f"exec(compile({source!r}, {name!r}, 'exec'), m.__dict__)\n"
    )

REMOTE += r'''
import json
import base64

from secure_live_adapter import secure_request
from live_lab_transport007 import submit_once

try:
    params = json.load(sys.stdin)

    basic = base64.b64encode(
        (params["user"] + ":" + params["password"]).encode()
    ).decode()

    status, data = secure_request(
        "POST",
        "/security/user/authenticate",
        {"Authorization": "Basic " + basic}
    )

    assert status == 200 and data.get("error") == 0

    token = data["data"]["token"]

    status, data = secure_request(
        "GET",
        "/agents?agents_list=007",
        {"Authorization": "Bearer " + token}
    )

    assert status == 200 and data.get("error") == 0

    agents = data["data"]["affected_items"]

    assert len(agents) == 1
    assert agents[0]["id"] == "007"
    assert agents[0]["name"] == "nexus-wsl-fewxs-01"
    assert agents[0]["status"] == "active"

    assert params["request"]["operation"] in ("status", "block", "unblock")

    print(submit_once(
        params["request"],
        token,
        secure_request
    ))

except Exception:
    print("OUTCOME_UNKNOWN_DO_NOT_RETRY")
'''

def submit(request):
    result = subprocess.run(
        [
            "docker", "exec", "-i", MANAGER,
            "/var/ossec/framework/python/bin/python3",
            "-I", "-B", "-c", REMOTE
        ],
        input=json.dumps({
            "user": user,
            "password": password,
            "request": request
        }),
        text=True,
        capture_output=True,
        timeout=70
    )

    if result.returncode != 0:
        return "OUTCOME_UNKNOWN_DO_NOT_RETRY"

    return result.stdout.strip()

class Handler(socketserver.StreamRequestHandler):

    def handle(self):
        self.connection.settimeout(5)

        answer = {
            "ok": False,
            "automated_response_allowed": False
        }

        try:
            raw = self.rfile.readline(1025)

            if len(raw) > 1024:
                raise ValueError("BODY_TOO_LARGE")

            command = json.loads(raw)

            allowed = ["status"]

            if os.environ.get("NEXUS_LIVE007_MANUAL") == "1":
                allowed.extend(["block", "unblock"])

            if (
                not isinstance(command, dict)
                or set(command) != {"operation", "ip"}
                or command["operation"] not in allowed
                or command["ip"] not in IPS
            ):
                answer["reason"] = "TARGET_NOT_AUTHORIZED"
            else:
                request = prepare(
                    "007", command["ip"], command["operation"]
                )

                receipts = []

                def read_receipt(rid):
                    for attempt in range(15):
                        try:
                            data = receipt_get("/receipt/" + rid)
                            receipts.append(data)
                            return data
                        except urllib.error.HTTPError as e:
                            if e.code not in (404, 409):
                                raise
                            time.sleep(2)
                    raise RuntimeError("RECEIPT_TIMEOUT")

                result = execute(
                    request,
                    preflight,
                    submit,
                    read_receipt,
                    journal
                )

                answer["reason"] = result

                if result == "ENDPOINT_EXECUTION_VERIFIED":
                    answer.update({
                        "ok": True,
                        "mode": (
                            "live_lab_status"
                            if request["operation"] == "status"
                            else "live_lab_manual"
                        ),
                        "operation": request["operation"],
                        "agent_id": "007",
                        "ip": request["ip"],
                        "blocked": receipts[0]["blocked"],
                        "firewall_changed": receipts[0]["firewall_changed"],
                        "request_id": request["request_id"],
                        "endpoint_execution_confirmed": True
                    })

        except Exception:
            answer["reason"] = "BRIDGE_REQUEST_FAILED"

        self.wfile.write(
            (json.dumps(answer) + "\n").encode()
        )

assert preflight(), "RECEIPT_PREFLIGHT_FAILED"

with socketserver.UnixStreamServer(str(SOCKET), Handler) as server:
    os.chmod(SOCKET, 0o600)

    print("LIVE_BRIDGE007_READY", flush=True)
    print(
        "MODE: " + (
            "MANUAL_LAB"
            if os.environ.get("NEXUS_LIVE007_MANUAL") == "1"
            else "STATUS_ONLY"
        ),
        flush=True
    )
    print("SOCKET:", SOCKET, flush=True)

    try:
        server.serve_forever()
    finally:
        SOCKET.unlink(missing_ok=True)
