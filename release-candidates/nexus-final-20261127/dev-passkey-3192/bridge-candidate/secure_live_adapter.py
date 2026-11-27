import ssl
import hashlib
import http.client
import json
import re
import base64
import uuid

CERT = "/var/ossec/api/configuration/ssl/server.crt"

PIN = (
    "4180bba484dd74107f731c20242b4854"
    "e1fa53536825234ceaa44ce12258af26"
)

AGENT = "007"
IPS = ("192.0.2.10", "198.51.100.20")
DURATION = 300


def prepare(agent, ip, operation, request_id=None):
    if agent != AGENT or ip not in IPS:
        raise ValueError("TARGET_NOT_AUTHORIZED")

    if operation not in ("status", "block", "unblock"):
        raise ValueError("INVALID_OPERATION")


    if request_id is not None and (
        not isinstance(request_id, str)
        or not re.fullmatch(r"[a-f0-9]{32}", request_id)
    ):
        raise ValueError("INVALID_REQUEST_ID")

    return {
        "agent_id": AGENT,
        "ip": ip,
        "operation": operation,
        "duration_seconds": DURATION,
        "mode": "live_lab",
        "request_id": request_id or uuid.uuid4().hex,
    }


def secure_request(method, path, headers, body=None):
    context = ssl.create_default_context(cafile=CERT)

    connection = http.client.HTTPSConnection(
        "localhost",
        55000,
        context=context,
        timeout=15,
    )

    try:
        connection.connect()

        actual = hashlib.sha256(
            connection.sock.getpeercert(binary_form=True)
        ).hexdigest()

        if actual != PIN:
            raise RuntimeError("CERTIFICATE_MISMATCH")

        connection.auto_open = 0

        connection.request(
            method, path, body=body, headers=headers
        )

        response = connection.getresponse()
        data = response.read(65537)

        if len(data) > 65536:
            raise RuntimeError("RESPONSE_TOO_LARGE")

        return response.status, json.loads(data)

    finally:
        connection.close()


def accepted(status, body):
    if not isinstance(body, dict):
        return False

    data = body.get("data")

    if not isinstance(data, dict):
        return False

    return (
        status == 200
        and type(body.get("error")) is int
        and body["error"] == 0
        and data.get("affected_items") == ["007"]
        and type(data.get("total_affected_items")) is int
        and data["total_affected_items"] == 1
        and type(data.get("total_failed_items")) is int
        and data["total_failed_items"] == 0
    )


def verify_receipt(receipt, request):
    if not isinstance(receipt, dict):
        return False

    if any(
        receipt.get(key) != value
        for key, value in request.items()
    ):
        return False

    if receipt.get("result") != "LIVE_SET_STATE_VERIFIED":
        return False

    if receipt.get("endpoint_execution_confirmed") is not True:
        return False

    if type(receipt.get("blocked")) is not bool:
        return False

    if type(receipt.get("firewall_changed")) is not bool:
        return False

    operation = request["operation"]

    if operation == "block" and not receipt["blocked"]:
        return False

    if operation == "unblock" and receipt["blocked"]:
        return False

    if operation == "status" and receipt["firewall_changed"]:
        return False

    return True
