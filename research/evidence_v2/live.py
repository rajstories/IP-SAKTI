"""Opt-in local verified mode. Existing retrieval and generation routes remain compatible."""

import re
import time

from .evidence import EvidenceCorpus, abstain, ranked_clauses, route
from .generation import run_flan

CASE_FIELDS = {"ingredient_list", "ingredient_origin", "manufacturing_process", "intended_use",
               "claims", "traditional_references", "novelty", "applicant", "jurisdiction", "cultivated"}
APPLICATION_CASE = re.compile(r"\b(?:my|our)\b", re.I)


def ask(engine, corpus, question, method, facts=None):
    started = time.perf_counter()
    facts = facts or {}
    if not isinstance(facts, dict) or set(facts) - CASE_FIELDS:
        raise ValueError("Unrecognized case facts")
    if "cultivated" in facts and facts["cultivated"] not in ("yes", "no", "unknown", "not_applicable"):
        raise ValueError("Invalid cultivation state")
    hits, search_ms = engine.search(question, method)
    extraction = None
    if (route(question) == "scoped_certificate_application_form" and APPLICATION_CASE.search(question)
            and facts.get("cultivated", "unknown") != "yes"):
        from .evidence import APPLICATION
        spans = [span for span in ranked_clauses(question, corpus, hits)
                 if span.section == "Rule 19" and APPLICATION.search(span.text)
                 and corpus.documents[span.document_id]["versionLabel"].startswith("2025 amending instrument")]
        span = spans[0] if spans else None
        if span and facts.get("cultivated", "unknown") == "unknown":
            verification = abstain("Cultivation status is needed to assess this pathway.", "needs_clarification", facts)
            verification["missing_facts"] = [{"field": "cultivated", "question": "Are the medicinal plants cultivated?",
                                              "source": corpus.citation(span)}]
        else:
            verification = abstain("The scoped cultivated-plant pathway could not be established.",
                                   "needs_expert_review", facts)
    else:
        result = run_flan(engine, corpus, question, hits, "whole")
        verification = result["verification"]
        verification["known_formulation_facts"] = facts
        extraction = result["answer"]
    # Verified display only receives the status, citations and vetted answer, never raw model prose.
    return {"query": question, "method": method, "passages": hits, "answer": None,
            "verifiedAnswer": verification, "retrievalMs": search_ms,
            "totalMs": (time.perf_counter() - started) * 1000, "corpusHash": engine.corpus_hash,
            "evidenceInputTokens": extraction["inputTokens"] if extraction else None}
