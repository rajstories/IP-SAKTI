"""Regression tests on the frozen corpus and isolated update fixtures."""

import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from research.engine import Engine, ROOT
from .evidence import EvidenceCorpus, flan_prompt, form_ids, identifiers, pack, ranked_clauses, verify
from .generation import run_flan
from .ingest import extract_pages, pdf_bytes, render_pages
from .live import ask
from .neural import cached_index, normalize, rrf, score_index
from .updates import SnapshotStore


def fixture_pdf(text=None):
    import io

    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    if text is not None:
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})
        })
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 14 Tf 72 720 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class IdentifierTests(TestCase):
    def test_suffix_unicode_and_ocr_collision(self):
        text = "Form–11A / Form 11 / Form-\n11AB / FORM‑１１Ａ / Form IIA / Form l1A"
        self.assertEqual(form_ids(text), {"Form 11", "Form 11A", "Form 11AB"})
        self.assertEqual([text[i["start"]:i["end"]] for i in identifiers(text)],
                         ["Form–11A", "Form 11", "Form-\n11AB", "FORM‑１１Ａ"])
        self.assertEqual([i["normalized"] for i in identifiers("Section 7A(2), Annexure II and 1st day of November, 2025")],
                         ["Section 7A(2)", "Annexure II", "Date 1st day of November, 2025"])

    def test_rank_fusion_and_sparse_scoring(self):
        self.assertEqual(rrf(["a", "b"], ["b", "c"])[0][0], "b")
        scores = score_index([{"18": 2}, {"19": 3}], [{"19": 2}], sparse=True)
        self.assertEqual(scores.tolist(), [0, 6])
        with self.assertRaises(ValueError):
            normalize([[float("nan"), 2]], 2)
        with self.assertRaises(ValueError):
            normalize([[0, 0]], 2)

    def test_cache_key_changes_with_provenance(self):
        class UnitEncoder:
            meta, spec = {"model": "synthetic"}, {"dimension": 2}
            def encode(self, values, **kwargs):
                return normalize([[1, 1] for _ in values], 2)

        with TemporaryDirectory() as path:
            _, first, _ = cached_index(UnitEncoder(), ["text"], [("version_a",)], path)
            _, second, hit = cached_index(UnitEncoder(), ["text"], [("version_a",)], path)
            _, third, different_hit = cached_index(UnitEncoder(), ["text"], [("version_b",)], path)
            self.assertEqual(first, second)
            self.assertTrue(hit)
            self.assertFalse(different_hit)
            self.assertNotEqual(first, third)


class FrozenRegression(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine()
        cls.corpus = EvidenceCorpus(cls.engine.docs, cls.engine.tokenizer, cls.engine.passages)
        cases = json.loads((ROOT / "benchmark.json").read_text())["cases"]
        cls.question = next(case["query"] for case in cases if case["id"] == "Q22")
        cls.hits, _ = cls.engine.search(cls.question, "hybrid")
        cls.spans = ranked_clauses(cls.question, cls.corpus, cls.hits)

    def test_actual_pdf_extraction_regression(self):
        document = self.corpus.documents["bd-amendment-2025"]
        path = ROOT / "raw"
        if not (path / "bd-amendment-2025.pdf").is_file():
            self.skipTest("Raw amendment PDF required")
        source = extract_pages(pdf_bytes(document, path))[3]
        self.assertIn("along with the fee in Form 11A", " ".join(source["text"].split()))
        self.assertEqual(self.spans[0].page, 4)
        self.assertEqual(form_ids(self.spans[0].text), {"Form 11A"})
        self.assertTrue(any(form_ids(hit["text"]) >= {"Form 11A", "Form 11"} for hit in self.hits))

    def test_q22_real_generator_and_live_display_contract(self):
        prefix = run_flan(self.engine, self.corpus, self.question, self.hits, "prefix")
        whole = run_flan(self.engine, self.corpus, self.question, self.hits, "whole")
        self.assertEqual(form_ids(prefix["answer"]["text"]), {"Form 11"})
        self.assertNotIn("Form 11A", prefix["answer"]["actualPrompt"])
        self.assertEqual(prefix["verification"]["status"], "abstain")
        self.assertIn(self.spans[0], whole["delivered"])
        self.assertLessEqual(whole["answer"]["inputTokens"], 512)
        self.assertEqual(whole["verification"]["status"], "supported")
        self.assertEqual(whole["verification"]["answer"], "Form 11A")
        api = ask(self.engine, self.corpus, self.question, "hybrid")
        self.assertIsNone(api["answer"])
        self.assertEqual(api["verifiedAnswer"]["answer"], "Form 11A")

    def test_wrong_answer_and_wrong_version_never_pass(self):
        for answer in ("Form 11", "Form 11AB", "Use Form 11A", "Form 11A and pay no fee"):
            result = verify(self.question, answer, self.spans, self.corpus)
            self.assertEqual(result["status"], "abstain")
        citation = self.corpus.citation(self.spans[0])
        for key, value in (("page", 999), ("document_version", "earlier"),
                           ("quoted_span", "invented wording"), ("span_end", 0)):
            self.assertFalse(self.corpus.valid_citation({**citation, key: value}))
        conflicting = replace(self.spans[0], text=self.spans[0].text.replace("Form 11A", "Form 11"))
        result = verify(self.question, "Form 11A", [self.spans[0], conflicting], self.corpus)
        self.assertEqual(result["status"], "needs_expert_review")
        result = verify("Which form is issued for a certificate of origin under the 2025 amendment?",
                        "Form 11A", self.spans, self.corpus)
        self.assertEqual(result["status"], "abstain")

    def test_missing_budget_and_source_linked_clarification(self):
        count = lambda text: len(text.split())
        budget = count(flan_prompt(self.question, []))
        selected, omitted, _ = pack(self.question, [self.spans[0]], count, budget)
        self.assertEqual(selected, [])
        self.assertEqual(omitted[0]["reason"], "would_exceed_budget")
        result = verify(self.question, "Form 11A", selected, self.corpus)
        self.assertEqual(result["status"], "abstain")
        personal = "Which form do I apply with for my medicinal plant certificate of origin under the 2025 amendment?"
        answer = ask(self.engine, self.corpus, personal, "hybrid")["verifiedAnswer"]
        self.assertEqual(answer["status"], "needs_clarification")
        self.assertTrue(self.corpus.valid_citation(answer["missing_facts"][0]["source"]))

    def test_clause_expands_across_child_boundary_with_qualifier(self):
        tokenizer = self.engine.tokenizer
        text = (" A requirement applies to " + "eligible plants " * 90
                + "in Form 11A. Provided that the applicant submits the fee.")
        doc = {"id": "synthetic", "sha256": "fixture", "content": [{"page": 1, "text": text}],
               "finalUrl": "https://example.test/test.pdf", "issuer": "Fixture", "extraction": "fixture"}
        offsets = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
        hit = {"id": "synthetic:p1:t0", "documentId": "synthetic", "page": 1,
               "text": text[offsets[0][0]:offsets[179][1]]}
        corpus = EvidenceCorpus([doc], tokenizer, [hit])
        self.assertNotIn("submits the fee", hit["text"])
        self.assertIn("Provided that the applicant submits the fee.", corpus.children[hit["id"]][0].text)

    def test_real_pdf_page_image_provenance(self):
        if not (ROOT / "raw/bd-amendment-2025.pdf").is_file():
            self.skipTest("Raw amendment PDF required")
        with TemporaryDirectory() as tmp:
            rows = list(render_pages(self.engine.docs, ROOT / "raw", tmp, targets={("bd-amendment-2025", 4)}))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["page"], 4)
            self.assertEqual(rows[0]["version"], self.corpus.documents["bd-amendment-2025"]["sha256"])
            self.assertTrue(Path(rows[0]["image"]).is_file())


class SnapshotTests(TestCase):
    def test_duplicate_changed_failed_index_and_unextractable(self):
        a, b, c = (fixture_pdf(text) for text in ("Old rule", "New rule", "Unpublished rule"))
        self.assertEqual(extract_pages(fixture_pdf())[0]["status"], "review_required")
        url = "http://127.0.0.1:9000/frozen.pdf"
        responses = [
            (200, {"ETag": "one"}, a), (304, {}, b""), (200, {"ETag": "different"}, a),
            (200, {"ETag": "two"}, b), (200, {}, c), (200, {}, fixture_pdf()),
        ]
        with TemporaryDirectory() as tmp, patch("research.evidence_v2.updates.http_fetch") as fetch:
            fetch.side_effect = responses
            store = SnapshotStore(tmp, {"fixture": url}, fetch=fetch)

            def stage(path, pages, changed):
                self.assertEqual(changed, [1])
                (path / "index.txt").write_text(pages[0]["text"])

            def validate(path, index, pages):
                return (path / "index.txt").read_text().strip() == pages[0]["text"].strip() != "Unpublished rule"

            statuses = [store.refresh("fixture", stage, validate) for _ in responses]
            self.assertEqual([row["status"] for row in statuses],
                             ["published", "unchanged", "unchanged", "published", "rejected", "review_required"])
            self.assertEqual(fetch.call_args_list[1].args, (url, {"If-None-Match": "one"}))
            self.assertEqual(len(list((Path(tmp) / "fixture/versions").iterdir())), 2)
            self.assertEqual(statuses[-1]["active"], statuses[3]["active"])
            self.assertIsNone(statuses[-1]["active"]["effective_date_verified"])
