"""Immutable PDF snapshots and staged, verifier-gated local publication."""

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import json
import os
import re

from .ingest import extract_pages, sha256

SOURCE_ID = re.compile(r"[a-zA-Z0-9-]+\Z")


def http_fetch(url, validators, timeout=8):
    request = Request(url, headers=validators)
    try:
        with urlopen(request, timeout=timeout) as response:
            if response.geturl() != url:
                raise ValueError("Source redirects require explicit URL registry approval.")
            limit = 20 * 1024 ** 2
            content = response.read(limit + 1)
            if len(content) > limit:
                raise ValueError("Snapshot exceeds download size limit.")
            return response.status, response.headers, content
    except HTTPError as exc:
        if exc.code == 304:
            return 304, exc.headers, b""
        raise


class SnapshotStore:
    def __init__(self, root, permitted_urls, fetch=http_fetch):
        self.root = Path(root)
        self.urls = dict(permitted_urls)
        if any(not SOURCE_ID.fullmatch(key) for key in self.urls):
            raise ValueError("Invalid source ID")
        self.fetch = fetch

    def refresh(self, source, stage_index: Callable, validate_index: Callable):
        url = self.urls[source]
        root = self.root / source
        root.mkdir(parents=True, exist_ok=True)
        # A single process can publish for this source at any time.
        from fcntl import LOCK_EX, flock
        with (root / ".lock").open("a") as lock:
            flock(lock, LOCK_EX)
            return self._refresh(root, url, stage_index, validate_index)

    def _refresh(self, root, url, stage_index, validate_index):
        active_path = root / "active.json"
        old = json.loads(active_path.read_text()) if active_path.is_file() else {}
        validators = {key: old[value] for key, value in (("If-None-Match", "etag"),
                      ("If-Modified-Since", "last_modified")) if old.get(value)}
        try:
            status, headers, blob = self.fetch(url, validators)
        except OSError as exc:
            return {"status": "using_previous" if old else "unavailable", "active": old, "reason": str(exc)}
        if status == 304:
            if not old:
                raise ValueError("HTTP 304 without an active snapshot")
            return {"status": "unchanged", "active": old}
        if status != 200 or not blob.startswith(b"%PDF-"):
            return {"status": "rejected", "active": old, "reason": "Response did not contain PDF bytes"}
        version = sha256(blob)
        if version == old.get("version"):
            return {"status": "unchanged", "active": old}
        try:
            pages = extract_pages(blob, mode="layout")
        except Exception as exc:
            return {"status": "review_required", "active": old, "reason": str(exc)}
        if not pages or any(page["status"] != "extracted" for page in pages):
            return {"status": "review_required", "active": old, "reason": "Empty or unextractable page"}
        versions = root / "versions"
        versions.mkdir(exist_ok=True)
        previous_pages = {}
        if old:
            previous = json.loads((versions / old["version"] / "pages.json").read_text())
            previous_pages = {page["page"]: sha256(page["text"].encode()) for page in previous}
        new_pages = {page["page"]: sha256(page["text"].encode()) for page in pages}
        changed = sorted(page for page in set(previous_pages) | set(new_pages)
                         if previous_pages.get(page) != new_pages.get(page))
        record = {"version": version, "source_url": url, "acquired_at": datetime.now(timezone.utc).isoformat(),
                  "effective_date_verified": None, "legal_review_status": "unreviewed",
                  "etag": headers.get("ETag"), "last_modified": headers.get("Last-Modified"),
                  "changed_pages": changed}
        try:
            with TemporaryDirectory(dir=root) as staging:
                temp = Path(staging)
                version_dir = temp / "snapshot"
                version_dir.mkdir()
                (version_dir / "raw.pdf").write_bytes(blob)
                (version_dir / "pages.json").write_text(json.dumps(pages, ensure_ascii=False))
                (version_dir / "provenance.json").write_text(json.dumps(record))
                index = stage_index(version_dir, pages, changed)
                if not validate_index(version_dir, index, pages):
                    return {"status": "rejected", "active": old, "reason": "Staged index failed validation"}
                target = versions / version
                if not target.exists():
                    os.replace(version_dir, target)
                # Historical version contents are immutable. Validate stored artifacts on reactivation.
                elif not validate_index(target, None, pages):
                    return {"status": "rejected", "active": old, "reason": "Stored version failed validation"}
                next_active = temp / "active.json"
                next_active.write_text(json.dumps(record))
                os.replace(next_active, active_path)
        except (ValueError, OSError) as exc:
            return {"status": "rejected", "active": old, "reason": str(exc)}
        return {"status": "published", "active": record}
