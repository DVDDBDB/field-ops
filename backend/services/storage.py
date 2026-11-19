"""Emergent Object Storage client + short-lived signed links for file downloads.

Files never live in Mongo: only a reference (`files` collection) pointing at the storage path.
Downloads go through the backend (Bearer auth with scope check, or an HMAC-signed link that
expires within ~10-20 minutes)."""
import asyncio
import hashlib
import hmac
import logging
import os
import time

import requests

log = logging.getLogger(__name__)
STORAGE_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
STORAGE_URL = STORAGE_BASE.rstrip("/") + "/objstore/api/v1/storage"
APP_NAME = "fieldpilot"
LINK_BUCKET_S = 600  # links stay identical for 10 min (cache friendly) and expire 10-20 min later

_storage_key = None


def init_storage(force: bool = False) -> str:
    global _storage_key
    if _storage_key and not force:
        return _storage_key
    resp = requests.post(f"{STORAGE_URL}/init", json={"emergent_key": os.environ.get("EMERGENT_LLM_KEY")}, timeout=30)
    resp.raise_for_status()
    _storage_key = resp.json()["storage_key"]
    return _storage_key


def _put(path: str, data: bytes, content_type: str) -> dict:
    for attempt in (0, 1):
        key = init_storage(force=attempt == 1)
        resp = requests.put(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": key, "Content-Type": content_type},
                            data=data, timeout=120)
        if resp.status_code == 404 and attempt == 0:
            continue
        resp.raise_for_status()
        return resp.json()
    raise RuntimeError("upload failed")


def _get(path: str) -> tuple[bytes, str]:
    for attempt in (0, 1):
        key = init_storage(force=attempt == 1)
        resp = requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": key}, timeout=60)
        if resp.status_code == 404 and attempt == 0:
            continue
        resp.raise_for_status()
        return resp.content, resp.headers.get("Content-Type", "application/octet-stream")
    raise RuntimeError("download failed")


async def put_object(path: str, data: bytes, content_type: str) -> dict:
    return await asyncio.to_thread(_put, path, data, content_type)


async def get_object(path: str) -> tuple[bytes, str]:
    return await asyncio.to_thread(_get, path)


def _sig(file_id: str, exp: int) -> str:
    return hmac.new(os.environ["JWT_SECRET"].encode(), f"file:{file_id}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]


def signed_url(file_id: str) -> str:
    exp = (int(time.time()) // LINK_BUCKET_S + 2) * LINK_BUCKET_S
    return f"/api/files/{file_id}/content?exp={exp}&sig={_sig(file_id, exp)}"


def verify_link(file_id: str, exp: int, sig: str) -> bool:
    return exp >= time.time() and hmac.compare_digest(_sig(file_id, exp), sig or "")
