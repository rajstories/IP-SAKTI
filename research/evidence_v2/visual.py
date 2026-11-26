"""Score reviewed visual questions against the byte-verified frozen page set."""

import json
from pathlib import Path

from research.engine import digest
from .ingest import sha256
from .neural import CheckpointUnavailable


def frozen_page_artifacts(documents, manifest_path, images_dir):
    if not manifest_path.is_file():
        raise CheckpointUnavailable(f"Missing frozen render manifest {manifest_path}")
    receipts = json.loads(manifest_path.read_text())
    by_id = {row["id"]: row for row in receipts}
    expected_count = sum(len(doc["content"]) for doc in documents)
    if len(receipts) != expected_count or len(by_id) != expected_count:
        raise ValueError(f"Expected {expected_count} unique physical page receipts, got {len(by_id)}")
    pages = []
    for doc in documents:
        for page in doc["content"]:
            key = f"{doc['id']}:p{page['page']}"
            receipt = by_id.get(key)
            if (not receipt or receipt["document_id"] != doc["id"] or receipt["page"] != page["page"]
                    or receipt["version"] != doc["sha256"]):
                raise ValueError(f"Invalid frozen image provenance for {key}")
            image = images_dir / Path(receipt["image"]).name
            if not image.is_file():
                raise CheckpointUnavailable(f"Frozen page image is missing: {image}")
            if sha256(image.read_bytes()) != receipt["image_sha256"]:
                raise ValueError(f"Frozen image bytes do not match receipt for {key}")
            pages.append({**receipt, "image": str(image), "text": page["text"]})
    return pages


def page_set_hash(pages):
    return digest([{key: row[key] for key in ("id", "version", "page", "image_sha256", "render_scale")}
                   for row in pages])


def reviewed_cases(annotation_path, pages):
    if annotation_path is None:
        raise CheckpointUnavailable("No independently reviewed visual annotations configured")
    cases = json.loads(annotation_path.read_text())["cases"]
    by_id = {row["id"]: row for row in pages}
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Visual annotation cases must be nonempty and unique")
    for case in cases:
        if (case.get("review_status") != "reviewed" or not case.get("reviewer_id")
                or not case.get("author_id") or case["reviewer_id"] == case["author_id"]
                or case.get("visual_only") is not True or not case.get("review_note")):
            raise CheckpointUnavailable(f"{case['id']} needs an independent visual-only relevance decision")
        page = by_id.get(case["page_id"])
        if not page or case["image_sha256"] != page["image_sha256"]:
            raise ValueError(f"{case['id']} is not tied to a verified frozen page image")
    return cases
