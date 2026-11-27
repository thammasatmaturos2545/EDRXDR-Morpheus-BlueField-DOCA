# Siam.AI NEXUS EDR/XDR
## Final Project Archive - 2026-11-27

This archive preserves the project source collected
after the final demonstration.

### Components

- production-3006: Production dashboard source snapshot.
- dev-passkey-3192: Development-only Passkey integration.
- dfp-pipeline: Morpheus DFP GPU pipeline.
- ai-source-candidates: Severity and DFP candidates.
- manual-response: Manual response bridge.
- endpoint-agent007: Endpoint handler and API candidates.
- original-repo-local: Original repository local changes.

### Demonstration results

- Wazuh SSH detection: Rule 5710 and Rule 5712.
- Severity and raw DFP scores displayed in the dashboard.
- Protected gateway IP behavior demonstrated.
- Manual IP blocking verified using endpoint nftables.
- Firewall set was subsequently observed empty.

### Safety and limitations

- Manual response requires independent endpoint approval.
- Passkey V3 remains development-only.
- No live dispatch was validated for Passkey V3.
- Raw DFP scores are not calibrated risk probabilities.
- GPU processing depends on GPU availability.
- No claim of automated production response.
- This archive is not a complete deployment package.

### Missing source files

The original endpoint approval_status.py and
approval_status_api_v2.py were unavailable after
collection from the temporary WSL directory.

Receipt API backup candidates are included, but
their equivalence to the last running version
has not been independently verified.

Secrets, private keys, runtime databases and
raw event logs must not be committed.
