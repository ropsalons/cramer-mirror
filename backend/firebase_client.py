"""
Thin Firebase Realtime DB wrapper, scoped to cramerMirror root path.

Rules are MERGED elsewhere (firebase_rules_snippet.json) — never replace
the project's full ruleset. This module only writes/reads inside its own
top-level path (charter §2).
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import requests

from . import config

log = logging.getLogger("cramer_mirror.firebase")


class FirebaseClient:
    """
    REST-only client. If FIREBASE_DATABASE_URL is unset, all calls become no-ops
    so the system still runs in a dry environment for tests.
    """

    def __init__(self):
        self.database_url = (config.FIREBASE_DATABASE_URL or "").rstrip("/")
        self.root = config.FIREBASE_ROOT_PATH.strip("/")
        self.enabled = bool(self.database_url)
        if not self.enabled:
            log.warning("FIREBASE_DATABASE_URL unset — Firebase writes will be no-ops.")

    def _url(self, path: str) -> str:
        path = path.strip("/")
        return f"{self.database_url}/{self.root}/{path}.json"

    def put(self, path: str, data: Any) -> None:
        if not self.enabled:
            log.info("[firebase no-op PUT] %s/%s = %s", self.root, path, json.dumps(data)[:200])
            return
        r = requests.put(self._url(path), data=json.dumps(data), timeout=10)
        if r.status_code >= 400:
            log.error("Firebase PUT %s failed: %s %s", path, r.status_code, r.text[:200])

    def patch(self, path: str, data: dict) -> None:
        if not self.enabled:
            log.info("[firebase no-op PATCH] %s/%s = %s", self.root, path, json.dumps(data)[:200])
            return
        r = requests.patch(self._url(path), data=json.dumps(data), timeout=10)
        if r.status_code >= 400:
            log.error("Firebase PATCH %s failed: %s %s", path, r.status_code, r.text[:200])

    def push(self, path: str, data: Any) -> str | None:
        if not self.enabled:
            log.info("[firebase no-op PUSH] %s/%s = %s", self.root, path, json.dumps(data)[:200])
            return None
        r = requests.post(self._url(path), data=json.dumps(data), timeout=10)
        if r.status_code >= 400:
            log.error("Firebase PUSH %s failed: %s %s", path, r.status_code, r.text[:200])
            return None
        return r.json().get("name")

    def get(self, path: str) -> Any:
        if not self.enabled:
            return None
        r = requests.get(self._url(path), timeout=10)
        if r.status_code >= 400:
            return None
        return r.json()
