"""Page-anchored clauses, whole-span packing and conservative citation checks."""

import hashlib
import json
import re
import unicodedata
from dataclasses import asdict, dataclass

from research.engine import CONFIG, tokens

DASHES = "‐‑‒–—−-"
IDENTIFIER = re.compile(
    rf"(?<!\w)(?P<kind>Form|Section|Rule|Annexure|Proviso)[\s{DASHES}]+"
    r"[‘’'\"]?(?P<number>[0-9]+[A-Z]*(?:\([0-9a-z]+\))*|[IVXLCDM]+)(?![\w(])",
    re.IGNORECASE,
)
DATE = re.compile(r"(?<!\w)(?:\d{4}-\d{2}-\d{2}|\d{1,2}(?:st|nd|rd|th)?\s+(?:day of\s+)?"
                  r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
                  r",?\s+\d{4})(?!\w)", re.I)
BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=(?:[–—]\s*)?(?:\(\d+\)\s+|\d+\.\s+)?[A-Z])")
QUALIFIER = re.compile(r"(?i)^(?:provided\b|except\b|unless\b|subject to\b|notwithstanding\b)")
RULE_TITLE = re.compile(r"(?<!\w)19\.\s+Procedure for obtaining a certificate of origin", re.I)
RULE_END = re.compile(r"(?<!\w)3\.\s+In the First Schedule", re.I)
APPLICATION = re.compile(r"\bapplication for obtaining (?:a )?certificate of origin\b.*?\bshall be made\b", re.I | re.S)
SCOPE = re.compile(r"\b(?:substituted rule 19 of 2025|2025 (?:amendment|substituted rule 19))\b", re.I)
FORM_QUESTION = re.compile(r"\b(?:which|what)\s+(?:application\s+)?form\b", re.I)
APPLICATION_INTENT = re.compile(r"\b(?:apply|application|filing|file|submit)\b", re.I)
OTHER_FORM_INTENT = re.compile(r"\b(?:issued|issuing|recordkeeping|maintained|generated|generating|versus)\b", re.I)


def identifiers(text):
    # Preserve raw spelling and offsets. Apply NFKC per code point to common PDF variants.
    normalized_chars = [unicodedata.normalize("NFKC", char) for char in text]
    normalized = "".join(normalized_chars)
    offsets = [index for index, group in enumerate(normalized_chars) for _ in group]
    output = []
    for match in IDENTIFIER.finditer(normalized):
        kind = match["kind"].capitalize()
        number = match["number"].upper()
        # Form I/l OCR confusion must not be accepted as a numeric form.
        if kind in {"Form", "Section", "Rule"} and not number[0].isdigit():
            continue
        start, end = offsets[match.start()], offsets[match.end() - 1] + 1
        output.append({"raw": text[start:end], "normalized": f"{kind} {number}", "start": start, "end": end})
    for match in DATE.finditer(normalized):
        start, end = offsets[match.start()], offsets[match.end() - 1] + 1
        output.append({"raw": text[start:end], "normalized": f"Date {' '.join(match[0].split())}",
                       "start": start, "end": end})
    return sorted(output, key=lambda item: item["start"])


def form_ids(text):
    return {item["normalized"] for item in identifiers(text) if item["normalized"].startswith("Form ")}


def compact(text):
    return re.sub(r"\W+", "", unicodedata.normalize("NFKC", text).casefold())


@dataclass(frozen=True)
class Span:
    id: str
    document_id: str
    version: str
    page: int
    section: str
    start: int
    end: int
    text: str
    url: str
    issuer: str
    content_sha256: str
    extraction: str


def sections(page):
    text = page["text"]
    start = RULE_TITLE.search(text)
    end = RULE_END.search(text, start.end()) if start else None
    if start and end:
        return [(0, start.start(), "PDF page preamble"), (start.start(), end.start(), "Rule 19"),
                (end.start(), len(text), "Schedule")]
    return [(0, len(text), "PDF page section (unclassified)")]


class EvidenceCorpus:
    def __init__(self, documents, tokenizer, passages):
        self.documents = {doc["id"]: doc for doc in documents}
        self.pages = {(doc["id"], page["page"]): page["text"] for doc in documents for page in doc["content"]}
        self.clauses = {}
        self.children = {}
        self.sections = {}
        self.offsets = {}
        self.passage_ids = set()
        page_clauses = {}
        for doc in documents:
            for page in doc["content"]:
                key = (doc["id"], page["page"])
                text = page["text"]
                page_clauses[key] = []
                self.offsets[key] = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
                for lo, hi, section in sections(page):
                    section_id = f"{doc['id']}:{doc['sha256']}:p{page['page']}:s{lo}-{hi}"
                    self.sections[section_id] = {"page": page["page"], "name": section, "start": lo, "end": hi}
                    boundaries = [lo]
                    for match in BOUNDARY.finditer(text, lo, hi):
                        if not QUALIFIER.match(text[match.end():hi].lstrip("–— ")) and not text[lo:match.start()].endswith("19."):
                            boundaries.append(match.end())
                    boundaries.append(hi)
                    for left, right in zip(boundaries, boundaries[1:]):
                        fragment = text[left:right]
                        if not fragment.strip():
                            continue
                        left += len(fragment) - len(fragment.lstrip())
                        right -= len(fragment) - len(fragment.rstrip())
                        content = text[left:right]
                        span = Span(
                            f"{section_id}:c{left}-{right}", doc["id"], doc["sha256"], page["page"],
                            section, left, right, content, doc["finalUrl"], doc["issuer"],
                            hashlib.sha256(content.encode()).hexdigest(), doc["extraction"],
                        )
                        self.clauses[span.id] = span
                        page_clauses[key].append(span)
        for hit in passages:
            key = hit["documentId"], hit["page"]
            start = int(hit["id"].rsplit(":t", 1)[1])
            offsets = self.offsets[key]
            left = offsets[start][0]
            right = offsets[min(start + CONFIG["chunkTokens"], len(offsets)) - 1][1]
            if self.pages[key][left:right] != hit["text"]:
                raise ValueError(f"Frozen passage offset mismatch: {hit['id']}")
            self.passage_ids.add(hit["id"])
            self.children[hit["id"]] = tuple(span for span in page_clauses[key] if span.start < right and left < span.end)

    def citation(self, span):
        return {
            "evidence_id": span.id,
            "source_id": span.document_id,
            "document_version": span.version,
            "page": span.page,
            "section": span.section,
            "quoted_span": span.text,
            "span_start": span.start,
            "span_end": span.end,
            "url": span.url + f"#page={span.page}",
            "content_sha256": span.content_sha256,
        }

    def valid_citation(self, citation):
        span = self.clauses.get(citation.get("evidence_id"))
        return bool(span and self.citation(span) == citation
                    and self.pages[span.document_id, span.page][span.start:span.end] == span.text)

    def parents(self, hits):
        unique = {}
        for rank, hit in enumerate(hits, start=1):
            for span in self.children[hit["id"]]:
                unique.setdefault(span.id, (rank, span))
        return list(unique.values())

    def expected(self, case):
        anchor = compact(case["anchor"])
        return [span for span in self.clauses.values()
                if span.document_id == case["documentId"] and span.page == case["page"] and anchor in compact(span.text)]


def route(question):
    if (FORM_QUESTION.search(question) and "certificate of origin" in question.casefold()
            and SCOPE.search(question) and APPLICATION_INTENT.search(question)
            and not OTHER_FORM_INTENT.search(question)):
        return "scoped_certificate_application_form"
    if identifiers(question):
        return "explicit_identifier"
    if re.search(r"\b(?:table|figure|scan|layout)\b", question, re.I):
        return "visual_candidate"
    return "general_text"


def ranked_clauses(question, corpus, hits):
    query_tokens = set(tokens(question))
    exact = {item["normalized"] for item in identifiers(question)}
    scoped = route(question) == "scoped_certificate_application_form"

    def key(item):
        rank, span = item
        span_ids = {entry["normalized"] for entry in identifiers(span.text)}
        role = scoped and span.section == "Rule 19" and bool(APPLICATION.search(span.text))
        overlap = len(query_tokens.intersection(tokens(span.text)))
        return -int(role), -len(exact & span_ids), -overlap, rank, span.id

    return [span for _, span in sorted(corpus.parents(hits), key=key)]


def flan_prompt(question, spans):
    return ("Answer the question using only the evidence below. If the evidence is insufficient, "
            f"say you cannot determine the answer.\nQuestion: {question}\nEvidence:\n"
            + "\n".join(f"[{i}] {span.text}" for i, span in enumerate(spans, 1)) + "\nAnswer:")


def pack(question, candidates, count_tokens, budget, prompt_builder=flan_prompt):
    if count_tokens(prompt_builder(question, [])) > budget:
        raise ValueError("Question and prompt exceed token budget")
    selected, omitted = [], []
    for span in candidates:
        proposed = prompt_builder(question, [*selected, span])
        if count_tokens(proposed) <= budget:
            selected.append(span)
        else:
            omitted.append({"evidence_id": span.id, "reason": "would_exceed_budget"})
    prompt = prompt_builder(question, selected)
    return selected, omitted, prompt


def exact_spans_in_prompt(clauses, prompt):
    def normalized(text):
        # Tokenizer decode changes whitespace in the legacy trace. Punctuation and suffixes stay significant.
        return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))
    normalized_prompt = normalized(prompt)
    return [span for span in clauses if normalized(span.text) in normalized_prompt]


def abstain(reason, status="abstain", case_facts=None):
    return {"answer": "", "claim_evidence": [], "exact_identifiers": [],
            "known_formulation_facts": case_facts or {}, "missing_facts": [],
            "applicability_conditions": [], "conflicts_or_uncertainties": [reason],
            "status": status, "limitations": ["Source-scoped evidence screening."]}


def verify(question, raw_answer, delivered, corpus):
    if route(question) != "scoped_certificate_application_form":
        return abstain("Automated support is limited to the scoped certificate application form.")
    candidates = [
        span for span in delivered
        if span.section == "Rule 19" and APPLICATION.search(span.text)
        and corpus.documents[span.document_id]["versionLabel"].startswith("2025 amending instrument")
    ]
    supported = set().union(*(form_ids(span.text) for span in candidates))
    if len(supported) != 1:
        return abstain("Application clause missing or conflicting.",
                       "needs_expert_review" if len(supported) > 1 else "abstain")
    raw = raw_answer.strip()
    matches = identifiers(raw)
    if len(matches) != 1 or form_ids(raw) != supported or raw[:matches[0]["start"]].strip():
        return abstain("Generated identifier does not match the application clause.")
    if raw[matches[0]["end"]:].strip(" \t\r\n.‘’\"'"):
        return abstain("Generated answer includes an unverified additional claim.")
    span = next(span for span in candidates if form_ids(span.text) == supported)
    citation = corpus.citation(span)
    if not corpus.valid_citation(citation):
        return abstain("Citation failed page and version verification.")
    identifier = next(iter(supported))
    return {
        "answer": identifier, "claim_evidence": [{"claim": identifier, **citation}],
        "exact_identifiers": [identifier], "known_formulation_facts": {}, "missing_facts": [],
        "applicability_conditions": ["Application for certificate of origin under the cited instrument."],
        "conflicts_or_uncertainties": [], "status": "supported",
        "limitations": ["Answer scoped to the named 2025 amending instrument."],
    }


def span_records(spans):
    return [asdict(span) for span in spans]
