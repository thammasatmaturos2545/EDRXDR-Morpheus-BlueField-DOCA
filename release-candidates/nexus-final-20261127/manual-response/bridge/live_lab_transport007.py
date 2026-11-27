import json
import re

from secure_live_adapter import accepted, IPS

AGENT = "007"
# IP scope inherited from secure adapter

FIELDS = {
    "agent_id", "ip", "operation",
    "duration_seconds", "mode", "request_id"
}


def build_payload(request):
    if not isinstance(request, dict):
        raise ValueError("INVALID_REQUEST")

    if set(request) != FIELDS:
        raise ValueError("INVALID_FIELDS")

    if (
        request["agent_id"] != AGENT
        or request["ip"] not in IPS
        or request["operation"] not in (
            "status", "block", "unblock"
        )
        or type(request["duration_seconds"]) is not int
        or request["duration_seconds"] != 300
        or request["mode"] != "live_lab"
        or not isinstance(request["request_id"], str)
        or not re.fullmatch(
            r"[a-f0-9]{32}", request["request_id"]
        )
    ):
        raise ValueError("REQUEST_NOT_AUTHORIZED")

    return {
        "command": "!nexus-block-live-007",
        "arguments": [],
        "alert": {
            "data": {
                "nexus_live_lab": dict(request)
            }
        }
    }


def submit_once(request, token, transport):
    payload = build_payload(request)

    if (
        not isinstance(token, str)
        or not token
        or "\r" in token
        or "\n" in token
    ):
        raise ValueError("AUTHENTICATION_REQUIRED")

    headers = {
        "Authorization": "Bearer " + token,
        "Content-Type": "application/json"
    }

    status, body = transport(
        "GET",
        "/agents?agents_list=007",
        headers
    )

    agents = body.get("data", {}).get(
        "affected_items", []
    )

    if (
        status != 200
        or body.get("error") != 0
        or len(agents) != 1
        or agents[0].get("id") != AGENT
        or agents[0].get("status") != "active"
    ):
        return "AGENT_UNAVAILABLE"

    try:
        status, body = transport(
            "PUT",
            "/active-response?agents_list=007",
            headers,
            json.dumps(payload)
        )

        if accepted(status, body):
            return "ACCEPTED_AWAITING_RECEIPT"

    except Exception:
        pass

    return "OUTCOME_UNKNOWN_DO_NOT_RETRY"
