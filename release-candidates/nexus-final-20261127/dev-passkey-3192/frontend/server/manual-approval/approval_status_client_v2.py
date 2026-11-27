import json
import math
import re
import getpass
import urllib.request

BASE_URL = "http://127.0.0.1:40872"

DENIED_REASONS = {
    "TARGET_NOT_AUTHORIZED",
    "INVALID_APPROVAL_DIRECTORY",
    "APPROVAL_REQUIRED",
    "INVALID_APPROVAL_FILE",
    "INVALID_APPROVAL_FIELDS",
    "APPROVAL_SCOPE_MISMATCH",
    "APPROVAL_EXPIRED",
    "APPROVAL_CHECK_FAILED"
}


def require(condition):
    if not condition:
        raise ValueError("INVALID_STATUS_RESPONSE")


def unique_fields(pairs):
    result = {}

    for key, value in pairs:
        require(key not in result)
        result[key] = value

    return result


def denied(reason):
    return {
        "ok": False,
        "reason": reason,
        "mode": "approval_status_only_v2",
        "approval_consumed": False,
        "dispatch_executed": False,
        "automated_response_allowed": False
    }


def validate_response(raw, agent_id, ip, operation):

    require(len(raw) <= 4096)

    data = json.loads(
        raw,
        object_pairs_hook=unique_fields
    )

    require(isinstance(data, dict))

    require(
        data.get("mode") == "approval_status_only_v2"
    )

    require(type(data.get("ok")) is bool)

    require(data.get("agent_id") == agent_id)
    require(data.get("ip") == ip)
    require(data.get("operation") == operation)

    for field in (
        "approval_consumed",
        "dispatch_executed",
        "automated_response_allowed"
    ):
        require(data.get(field) is False)

    reason = data.get("reason")

    require(isinstance(reason, str))

    expected_fields = {
        "agent_id",
        "ip",
        "operation",
        "ok",
        "reason",
        "mode",
        "approval_consumed",
        "dispatch_executed",
        "automated_response_allowed"
    }

    if data["ok"]:

        require(reason == "APPROVAL_FILE_VALID")

        remaining = data.get("remaining_seconds")

        require(type(remaining) in (int, float))
        require(0 < remaining <= 60)
        require(math.isfinite(remaining))

        expected_fields.add("remaining_seconds")

    else:

        require(reason in DENIED_REASONS)

    require(set(data) == expected_fields)

    return data


class NoRedirect(
    urllib.request.HTTPRedirectHandler
):
    def redirect_request(self, *args, **kwargs):
        raise RuntimeError("REDIRECT_DENIED")


def check_status(token, agent_id, ip, operation):

    if (
        agent_id != "007"
        or ip not in (
            "192.0.2.10",
            "198.51.100.20"
        )
        or operation not in ("block", "unblock")
    ):
        return denied("TARGET_NOT_AUTHORIZED")

    if (
        not isinstance(token, str)
        or not re.fullmatch(r"[0-9a-f]{64}", token)
    ):
        return denied("INVALID_TOKEN_FORMAT")

    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        NoRedirect()
    )

    url = (
        BASE_URL
        + f"/approval-status/{agent_id}/{ip}/{operation}"
    )

    request = urllib.request.Request(
        url,
        headers={
            "Authorization": "Bearer " + token
        },
        method="GET"
    )

    try:

        with opener.open(
            request, timeout=5
        ) as response:

            require(response.status == 200)

            raw = response.read(4097)

    except Exception:

        return denied(
            "APPROVAL_STATUS_UNAVAILABLE"
        )

    try:

        return validate_response(raw, agent_id, ip, operation)

    except Exception:

        return denied(
            "INVALID_STATUS_RESPONSE"
        )


if __name__ == "__main__":

    token = getpass.getpass(
        "Approval Status Token: "
    )

    result = check_status(
        token,
        "007",
        "198.51.100.20",
        "block"
    )

    print(json.dumps(result, indent=2))

    if result["reason"] in {
        "APPROVAL_STATUS_UNAVAILABLE",
        "INVALID_STATUS_RESPONSE",
        "INVALID_TOKEN_FORMAT"
    }:
        raise SystemExit(1)

    print("DEV_APPROVAL_CLIENT_READ_ONLY: PASS")
