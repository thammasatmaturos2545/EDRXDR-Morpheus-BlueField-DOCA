"""Injected multi-key provider. Synthetic development only."""
import re


class KeyProviderError(ValueError):
    pass


class KeyProvider:

    def __init__(self, keys, active):
        if type(keys) is not dict or not keys:
            raise KeyProviderError("KEYRING_REQUIRED")

        self._keys = {}

        for identity, key in keys.items():
            if (type(identity) is not tuple or len(identity) != 2):
                raise KeyProviderError("KEY_IDENTITY_INVALID")

            key_id, version = identity

            if (type(key_id) is not str or
                not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", key_id)):
                raise KeyProviderError("KEY_ID_INVALID")

            if type(version) is not int or not 1 <= version <= 2**31-1:
                raise KeyProviderError("KEY_VERSION_INVALID")

            if type(key) is not bytes or len(key) != 32:
                raise KeyProviderError("AES256_KEY_REQUIRED")

            self._keys[(key_id, version)] = key

        if type(active) is not tuple or len(active) != 2:
            raise KeyProviderError("ACTIVE_IDENTITY_INVALID")

        if active not in self._keys:
            raise KeyProviderError("ACTIVE_KEY_UNAVAILABLE")

        self._active = active

    @property
    def active_identity(self):
        return self._active

    def get_key(self, key_id, version):
        identity = (key_id, version)

        if identity not in self._keys:
            raise KeyProviderError("KEY_UNAVAILABLE")

        return self._keys[identity]

    def activate(self, key_id, version):
        identity = (key_id, version)

        if identity not in self._keys:
            raise KeyProviderError("ACTIVE_KEY_UNAVAILABLE")

        self._active = identity
        return self.active_identity

    def has_key(self, key_id, version):
        return (key_id, version) in self._keys

    def summary(self):
        return {
            "active_key_id": self._active[0],
            "active_key_version": self._active[1],
            "available_key_count": len(self._keys),
            "key_material_exported": False,
        }

    def __repr__(self):
        return (
            f"KeyProvider(active={self._active!r}, "
            f"available_keys={len(self._keys)})"
        )
