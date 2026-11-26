"""Verify a real Q22 neural run chain and export model-blind human review cards."""

import argparse
import hashlib
import json
from pathlib import Path

from .compare import load, run_rows

NEURAL_CHAIN = ("E03", "E07", "E08", "E08F", "E09", "E10")


def digest(value):
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def q22_chain(runs):
    missing = {exp: runs.get(exp, {}).get("manifest", {}).get("error", "No completed artifact")
               for exp in NEURAL_CHAIN if runs.get(exp, {}).get("manifest", {}).get("status") != "completed"}
    if missing:
        return {"status": "blocked", "missing": missing}
    joined = {exp: {row["case_id"]: row for row in runs[exp]["traces"]} for exp in NEURAL_CHAIN}
    if len(joined["E03"]) != 40 or any(rows.keys() != joined["E03"].keys() for rows in joined.values()):
        raise ValueError("Missing or mismatched matched question rows")
    identities = [(runs[exp]["manifest"]["corpus_hash"], runs[exp]["manifest"]["benchmark_hash"])
                  for exp in NEURAL_CHAIN]
    if len(set(identities)) != 1:
        raise ValueError("Frozen benchmark changed between neural stages")
    for case_id in joined["E03"]:
        e03, e07, e08, e08f, e09, e10 = [joined[exp][case_id] for exp in NEURAL_CHAIN]
        if len({row["query"] for row in (e03, e07, e08, e08f, e09, e10)}) != 1:
            raise ValueError(f"Questions changed for {case_id}")
        if len(e03["full_ranking"]) != 347 or len({row["id"] for row in e03["full_ranking"]}) != 347:
            raise ValueError(f"E03 has incomplete frozen corpus ranking for {case_id}")
        child_ids = lambda hits: [hit["id"] for hit in hits]
        pool = child_ids(e07["hits"])
        if (len(pool) != len(set(pool)) or pool != child_ids(e08["fixed_candidates"])
                or set(pool) != set(child_ids(e08["hits"]))):
            raise ValueError(f"Fixed candidate pool changed for {case_id}")
        final_order = child_ids(e08["hits"])
        if any(final_order != child_ids(row["hits"]) for row in (e08f, e09, e10)):
            raise ValueError(f"Generation did not use the reranked context for {case_id}")
        if e09["answer"]["actualPrompt"] != e10["answer"]["sharedFlanInput"] or e09["delivered"] != e10["delivered"]:
            raise ValueError(f"Evidence input changed across generators for {case_id}")
    trace = {exp: joined[exp]["Q22"] for exp in NEURAL_CHAIN}
    final = trace["E10"]["verification"]
    result = final["status"] == "supported" and final["answer"] == "Form 11A"
    return {"status": "passed" if result else "regression_failed", "trace": trace,
            "generation_revisions": {exp: runs[exp]["manifest"].get("generator") for exp in ("E09", "E10")}}


def generation_cards(runs):
    mapping = {}
    cards = []
    for experiment in ("E09", "E10"):
        run = runs.get(experiment)
        if not run or run["manifest"]["status"] != "completed":
            raise ValueError(f"Complete {experiment} before exporting human review cards")
        for row in run["traces"]:
            verification = row["verification"]
            card = {"case_id": row["case_id"], "question": row["query"], "raw_answer": row["answer"]["text"],
                    "displayed_answer": verification["answer"], "citations": verification["claim_evidence"],
                    "source_context": [{k: span[k] for k in ("document_id", "version", "page", "section", "text", "url")}
                                       for span in row["delivered"]]}
            card_id = digest([experiment, card])
            mapping[card_id] = [experiment, row["case_id"]]
            cards.append({"card_id": card_id, **card, "answer_correct": None, "citation_supported": None, "review_note": None})
    return {"reviewer_id": None, "cards": sorted(cards, key=lambda card: card["card_id"])}, mapping


def apply_reviews(runs, path):
    cards, mapping = generation_cards(runs)
    originals = {card["card_id"]: card for card in cards["cards"]}
    reviewed = load(path)
    reviewer = reviewed.get("reviewer_id")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("A reviewer ID is required for independent evaluation")
    rows = {exp: {row["case_id"]: row for row in runs[exp]["traces"]} for exp in ("E09", "E10")}
    seen = set()
    for card in reviewed["cards"]:
        key = card["card_id"]
        if key in seen or key not in originals:
            raise ValueError("Review has a duplicate or unrecognized card")
        seen.add(key)
        decisions = {"answer_correct": card["answer_correct"], "citation_supported": card["citation_supported"],
                     "review_note": card["review_note"]}
        if {**card, "answer_correct": None, "citation_supported": None, "review_note": None} != originals[key]:
            raise ValueError(f"Reviewed card content was changed: {key}")
        if decisions["answer_correct"] is None and decisions["citation_supported"] is None:
            continue
        if not isinstance(decisions["review_note"], str) or not decisions["review_note"].strip():
            raise ValueError(f"Reviewed card needs a review note: {key}")
        experiment, case_id = mapping[key]
        metrics = rows[experiment][case_id]["metrics"]
        for name in ("answer_correct", "citation_supported"):
            decision = decisions[name]
            if decision is not None:
                if type(decision) is not bool:
                    raise ValueError("Review decisions must be true, false, or null")
                if name == "citation_supported" and not card["citations"]:
                    raise ValueError("Citation support is assessed only for answers that supplied citations")
                metrics["human_" + name] = int(decision)
    for experiment in rows:
        runs[experiment]["manifest"]["human_reviews_sha256"] = digest(reviewed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("q22", "review-cards"))
    parser.add_argument("--out", type=Path, default=Path("outputs-neural"))
    args = parser.parse_args()
    runs = run_rows(args.out)
    reports = args.out / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    if args.action == "q22":
        result = q22_chain(runs)
        (reports / "NEURAL_Q22_CHAIN.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        print("Neural Q22 chain:", result["status"], flush=True)
        return {"passed": 0, "regression_failed": 1, "blocked": 2}[result["status"]]
    cards, _ = generation_cards(runs)
    (reports / "GENERATION_REVIEW_CARDS.json").write_text(json.dumps(cards, ensure_ascii=False, indent=2) + "\n")
    print(f"Exported {len(cards['cards'])} model-blind human review cards.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
