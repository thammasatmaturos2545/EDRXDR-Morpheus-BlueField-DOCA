# Multi-Key Vault V2 Migration Contract

1. V1 source files remain unchanged.
2. Existing V1 cursor rows remain decryptable.
3. Existing V1 AAD remains byte-compatible.
4. V1 rows without key metadata use the explicitly
   configured legacy key identity.
5. New V2 rows store key_id and key_version in the
   cursor_key_metadata sidecar table.
6. V2 AAD authenticates source_ref, cursor_ref,
   offset, key_id and key_version.
7. New writes use the active KeyProvider identity.
8. Historical keys remain available for decryption.
9. Event, evidence, encrypted cursor, key metadata
   and checkpoint are committed atomically.
10. Unknown keys and authentication failures fail closed.
11. No plaintext cursor storage.
12. V1 source files are never modified.
13. Synthetic tests only.
14. No live journal, production key, training,
    GPU, deployment or push.
