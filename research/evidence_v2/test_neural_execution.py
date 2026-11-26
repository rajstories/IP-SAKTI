"""Test scoring and immutable evaluation inputs without simulating checkpoint inference."""

import json
import tempfile
import unittest
from pathlib import Path

from .cli import binary_ndcg
from .ingest import sha256
from .visual import frozen_page_artifacts, page_set_hash, reviewed_cases
from .neural import CheckpointUnavailable
from research.reporting.neural_audit import q22_chain


class ExperimentalProtocolTest(unittest.TestCase):
    def test_ndcg_normalizes_against_all_known_relevant_chunks(self):
        self.assertEqual(binary_ndcg([True, True, False, False, False], 2), 1)
        self.assertAlmostEqual(binary_ndcg([False, True], 1), 0.6309297535714575)
        self.assertLess(binary_ndcg([True], 2), 1)
        self.assertEqual(binary_ndcg([False] * 5 + [True], 1), 0)
        self.assertIsNone(binary_ndcg([False], 0))

    def test_visual_page_identity_and_review_independence(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            (tmp / "page.png").write_bytes(b"test image bytes")
            image_hash = sha256((tmp / "page.png").read_bytes())
            manifest = [{"id": "doc:p4", "document_id": "doc", "version": "version", "page": 4,
                         "image": "/original/page.png", "image_sha256": image_hash, "render_scale": 1.5}]
            (tmp / "manifest").write_text(json.dumps(manifest))
            docs = [{"id": "doc", "sha256": "version", "content": [{"page": 4, "text": "Frozen text"}]}]
            pages = frozen_page_artifacts(docs, tmp / "manifest", tmp)
            self.assertEqual(pages[0]["text"], "Frozen text")
            self.assertEqual(page_set_hash(pages), page_set_hash(manifest))
            case = {"id": "V01", "query": "Layout question?", "page_id": "doc:p4", "image_sha256": image_hash,
                    "author_id": "author", "review_status": "reviewed", "reviewer_id": "author",
                    "visual_only": True, "review_note": "Answer uses shape."}
            (tmp / "annotations").write_text(json.dumps({"cases": [case]}))
            with self.assertRaises(CheckpointUnavailable):
                reviewed_cases(tmp / "annotations", pages)
            case["reviewer_id"] = "different-reviewer"
            (tmp / "annotations").write_text(json.dumps({"cases": [case]}))
            self.assertEqual(reviewed_cases(tmp / "annotations", pages), [case])
            (tmp / "page.png").write_bytes(b"different test bytes")
            with self.assertRaises(ValueError):
                frozen_page_artifacts(docs, tmp / "manifest", tmp)

    def test_neural_chain_requires_real_completed_runs(self):
        result = q22_chain({"E03": {"manifest": {"status": "not_run", "error": "missing checkpoint"}}})
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["missing"]["E03"], "missing checkpoint")
        self.assertIn("E10", result["missing"])
