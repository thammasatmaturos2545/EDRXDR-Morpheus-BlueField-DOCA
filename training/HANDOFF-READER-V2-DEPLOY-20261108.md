# Reader v2 deployment — 2026-11-08

- Baseline commit: 08e48b2c1f17704df00dd50a4a85f0c04c14c459.
- Candidate: /mnt/nexus-copilot-mQTssj/nexus-reader-v2-integration-_v0i_ran
- Source backup: /mnt/nexus-copilot-mQTssj/reader-v2-source-backup-2cnry0fq
- Release: /mnt/nexus-copilot-mQTssj/release-reader-v2-91d2tqx6/frontend
- Previous release: /mnt/nexus-copilot-mQTssj/release-human-review-no-llm-r2n1_jrx/frontend
- Rollback: remove only the new reader-v2 drop-in after checking current state, daemon-reload and restart frontend; retain other drop-ins.
- Python 17 cases and API/UI 17 groups passed on integrated frontend.
- Focused and full TypeScript checks, build and isolated HTTP preview passed.
- Production served decision-review.js SHA256: b7c12f931fadd04acc8a87b656b7737043ff4a484b884c57f49df5035e1ee019.
- Health HTTP200; decisions HTTP503 DECISION_REVIEW_DISABLED.
- NEXUS/WAZUH environment values preserved across deployment.
- Production review/catalog/DB provisioning and authenticated live history acceptance are not completed by this deployment.
- No publisher, actuator, collector, training or GPU started.
- No accepted BERT cutover or permanent automated response yet.
- Next: review existing private provisioning metadata and trusted publication policy before enabling review writes.
