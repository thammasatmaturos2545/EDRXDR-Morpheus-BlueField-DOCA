"""Operator-only, read-only check of the current principal's existing model reference.

Default preview never opens project/private files. --check-private-binding reads
the existing 32-byte source-reference HMAC key in process memory only. It never
prints the key, its digest, account names, subject refs, model paths or scores.
This is candidate-reference consistency, not accepted semantic/physical identity.
"""
import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys

BINDING = Path("/mnt/nexus-copilot-mQTssj/dfp-model-binding-ypgy8kyc/binding-private.json")
BINDING_SHA = "81332e53d4c30c37d77afe38ce71c01b93a7c41192922cba050535fc9e35bb0d"
KEY = Path("/home/saiuser/edrxdr-nvidia-lab-znmqaTGL/dfp-auth-cpu-development-eoriljcd/source-refs-private.key")
OBSERVER = Path("/mnt/nexus-copilot-mQTssj/dfp-observer-v2-package-w1WF8PGn/dfp-prospective-observer")
CODE_PINS = {
    "journal_core.py": "e10f136486dda25f1618d6b2193de15160f833f2c4b04279c16f37da2081df89",
    "store.py": "1d8c4b41df15c41e08f1d0dec46e8e477e57637d952036f2e6963376b1dbe02f",
}
REPO = Path("/home/saiuser/EDRXDR-Morpheus")
NORMALIZATION = "linux-journal-auth-normalization-candidate-0"
ENDPOINT_NAMESPACE = "agent003-private-candidate-source-not-physical-identity"
ACCOUNT_NAMESPACE = "linux-account-namespace-unverified"
HEX = re.compile(r"[0-9a-f]{64}\Z")


def need(ok, code):
    if not ok:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def derive_reference(key, principal):
    need(type(key) is bytes and len(key) == 32, "REFERENCE_KEY_SIZE")
    need(type(principal) is str and 0 < len(principal) <= 256 and principal == principal.strip()
         and not any(ord(c) < 32 or ord(c) == 127 for c in principal), "PRINCIPAL_SHAPE")
    endpoint = hmac.new(key, canonical([NORMALIZATION, "endpoint", ENDPOINT_NAMESPACE]), hashlib.sha256).hexdigest()
    return hmac.new(key, canonical([NORMALIZATION, "account", endpoint, ACCOUNT_NAMESPACE, principal]),
                    hashlib.sha256).hexdigest()


def validate_models(binding):
    need(type(binding) is dict and binding.get("schema") == "dfp-existing-cpu-model-binding-1"
         and binding.get("endpoint_id") == "003"
         and binding.get("feature_contract") == "linux-journal-auth-observed-counts-engineering-0"
         and binding.get("training_allowed") is False
         and binding.get("automated_response_allowed") is False, "BINDING_SCOPE")
    models = binding.get("models")
    need(type(models) is list and len(models) == 2, "TWO_MODELS_REQUIRED")
    seen = set()
    for model in models:
        need(type(model) is dict and all(type(model.get(k)) is str and HEX.fullmatch(model[k])
             for k in ("subject_ref", "model_sha256")), "MODEL_REFERENCE_SHAPE")
        need(model["subject_ref"] not in seen, "DUPLICATE_MODEL_SUBJECT")
        seen.add(model["subject_ref"])
    return models


def redacted_summary(matches):
    need(type(matches) is int and matches in (0, 1), "AMBIGUOUS_ACCOUNT_REFERENCE")
    return {
        "status": "ACCOUNT_REFERENCE_CONSISTENCY_ONLY",
        "bound_model_count": 2, "current_principal_matching_models": matches,
        "principal_selected_from_current_os_uid": True,
        "original_namespace_literals_remain_unverified": True,
        "semantic_account_mapping_accepted": False,
        "physical_endpoint_identity_verified": False,
        "writer_process_attribution_verified": False,
        "current_context_available": False,
        "source_coverage_accepted": False, "threshold_selected": False,
        "detection_quality_accepted": False,
        "reference_key_read_in_memory_only": True,
        "private_values_printed": False,
        "model_deserialized": False, "model_inference_performed": False,
        "collector_or_simulator_started": False, "response_executed": False,
        "files_modified": False,
    }


def preview():
    return {
        "status": "PREVIEW_ONLY_NO_PRIVATE_READS",
        "explicit_action": "--check-private-binding",
        "planned_reads": [
            "pin-checked existing model binding JSON; no weights",
            "two pin-checked existing observer source files; not imported/executed",
            "current OS principal from UID, not a user-supplied account name",
            "existing private 32-byte source-reference HMAC key in memory only",
        ],
        "planned_output": "only model count and matching count; all identity/quality gates remain unaccepted",
        "no_new_capture_inference_training_gpu_response_or_store_writes": True,
        "private_values_printed": False, "files_modified": False,
    }


def read_file(path, maximum, *, private=False, exact_size=None):
    need(path.is_absolute() and path.resolve() == path, "REDIRECTED_INPUT_PATH")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
             and before.st_uid == os.getuid() and before.st_size <= maximum, "INPUT_METADATA")
        if private:
            need(stat.S_IMODE(before.st_mode) == 0o600, "PRIVATE_INPUT_PERMISSION")
        if exact_size is not None:
            need(before.st_size == exact_size, "REFERENCE_KEY_SIZE")
        raw = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
    signature = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
    need(signature(before) == signature(after) and len(raw) == before.st_size, "INPUT_CHANGED_DURING_READ")
    return raw


def state():
    result = {}
    commands = {
        "head": ["git", "rev-parse", "HEAD"],
        "status": ["git", "status", "--porcelain=v1", "-z"],
        "staged": ["git", "diff", "--cached", "--raw", "--no-abbrev", "-z"],
        "services": ["systemctl", "--user", "show", "nexus-all-events-prod-3006.service",
                     "nexus-live-indexer.service", "--no-pager", "-p", "Id", "-p", "MainPID",
                     "-p", "ActiveState", "-p", "SubState", "-p", "WorkingDirectory"],
    }
    for label, args in commands.items():
        completed = subprocess.run(args, cwd=REPO, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, check=False)
        need(completed.returncode == 0 and len(completed.stdout) <= 2 * 1024 * 1024,
             "STATE_READ_FAILED")
        result[label] = sha(completed.stdout)
    return result


def run_check():
    import pwd
    need(sys.platform.startswith("linux") and socket.gethostname().split(".")[0] == "oa-hgx-h100-bu-02"
         and os.geteuid() != 0, "RUN_AS_SAIUSER_WITHOUT_SUDO_ON_EXPECTED_VM")
    principal = pwd.getpwuid(os.getuid()).pw_name
    need(principal == "saiuser", "RUN_AS_SAIUSER_WITHOUT_SUDO_ON_EXPECTED_VM")
    need(REPO.is_dir() and REPO.resolve() == REPO, "REPO_PATH")
    before = state()
    for name, expected in CODE_PINS.items():
        need(sha(read_file(OBSERVER / name, 512 * 1024)) == expected, "NAMESPACE_SOURCE_CHANGED")
    raw = read_file(BINDING, 2 * 1024 * 1024, private=True)
    need(sha(raw) == BINDING_SHA, "MODEL_BINDING_CHANGED")
    models = validate_models(json.loads(raw))
    key = read_file(KEY, 32, private=True, exact_size=32)
    subject = derive_reference(key, principal)
    matches = sum(model["subject_ref"] == subject for model in models)
    del key, subject, principal, raw
    need(state() == before, "GIT_OR_SELECTED_SERVICES_CHANGED_DURING_CHECK")
    result = redacted_summary(matches)
    result["git_and_selected_service_state_unchanged"] = True
    result["namespace_source_hashes_verified"] = 2
    result["model_binding_hash_verified"] = True
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-private-binding", action="store_true")
    args = parser.parse_args(argv)
    print(json.dumps(run_check() if args.check_private_binding else preview(), indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        code = str(exc) if type(exc) is ValueError else type(exc).__name__
        if not re.fullmatch(r"[A-Za-z0-9_]+", code):
            code = type(exc).__name__
        print(json.dumps({"status": "STOP", "code": code,
                          "private_values_printed": False, "no_new_collector_or_model_started": True,
                          "files_modified": False}))
        sys.exit(1)
