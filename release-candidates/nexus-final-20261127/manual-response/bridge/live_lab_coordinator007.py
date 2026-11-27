from secure_live_adapter import verify_receipt
from live_lab_transport007 import build_payload


def execute(request, preflight, submit, receipt_reader, journal):

    build_payload(request)

    if preflight() is not True:
        return "BRIDGE_UNAVAILABLE"

    if journal.has_unresolved():
        return "RECOVERY_REVIEW_REQUIRED"

    if journal.begin(request) is not True:
        return "DUPLICATE_REQUEST_DENIED"

    try:
        result = submit(request)

        if result == "AGENT_UNAVAILABLE":
            journal.finish(request, "NOT_DISPATCHED")
            return result

        if result != "ACCEPTED_AWAITING_RECEIPT":
            return "OUTCOME_UNKNOWN_DO_NOT_RETRY"

        receipt = receipt_reader(request["request_id"])

        if not verify_receipt(receipt, request):
            return "RECEIPT_UNVERIFIED_DO_NOT_RETRY"

        journal.finish(request, "VERIFIED")

        return "ENDPOINT_EXECUTION_VERIFIED"

    except Exception:
        return "OUTCOME_UNKNOWN_DO_NOT_RETRY"
