"""Cross-check the original measurements and export the actual Q22 trace."""

import argparse
import json
from pathlib import Path

from transformers import AutoTokenizer

from research.engine import GENERATOR, ROOT
from .compare import load, run_rows


def q22(rows):
    return next(row for row in rows if row.get("case_id", row.get("caseId")) == "Q22"
                and row.get("method", "hybrid") == "hybrid")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("outputs"))
    args = parser.parse_args()
    target = args.out / "reports"
    target.mkdir(parents=True, exist_ok=True)
    historical = load(ROOT / "results/latest.json")
    reproduced = load(args.out / "baseline/reproduced.json")
    outcomes = run_rows(args.out)
    for result in [historical, reproduced]:
        if len(result["runs"]) != 120 or result["errors"]:
            raise ValueError("Expected complete 120-row original evaluation")
    audit = {}
    for method in ("bm25", "dense", "hybrid"):
        before, after = ({r["caseId"]: r for r in result["runs"] if r["method"] == method}
                         for result in (historical, reproduced))
        if before.keys() != after.keys():
            raise ValueError("Legacy case IDs changed")
        audit[method] = {
            "queries": len(before), "hit5_count": sum(r["metrics"]["hit5"] for r in after.values()),
            "mrr5": sum(r["metrics"]["rr5"] for r in after.values()) / len(after),
            "same_rankings": sum([p["id"] for p in before[k]["passages"]] ==
                                 [p["id"] for p in after[k]["passages"]] for k in before),
            "same_output": sum(before[k]["answer"]["text"] == after[k]["answer"]["text"] for k in before),
        }
    (target / "LEGACY_REPRODUCTION.json").write_text(json.dumps(audit, indent=2) + "\n")
    prefix, whole = (q22(outcomes[experiment]["traces"]) for experiment in ("E02", "P02"))
    if [h["id"] for h in prefix["hits"]] != [h["id"] for h in whole["hits"]]:
        raise ValueError("Different retrieval inputs in Q22 pair")
    paths = load(ROOT.parent / ".research-runtime/model-paths.json")
    tokenizer = AutoTokenizer.from_pretrained(paths[GENERATOR]["path"], local_files_only=True)
    contexts = "\n".join(f"[{i}] {row['text']}" for i, row in enumerate(prefix["answer"]["contexts"], 1))
    exact_legacy_input = (
        "Answer the question using only the evidence below. If the evidence is insufficient, "
        f"say you cannot determine the answer.\nQuestion: {prefix['query']}\nEvidence:\n{contexts}\nAnswer:"
    )
    prefix_ids = tokenizer(exact_legacy_input, truncation=True, max_length=512)["input_ids"]
    if tokenizer.decode(prefix_ids, skip_special_tokens=True) != prefix["answer"]["actualPrompt"]:
        raise ValueError("Reconstructed tokenizer input differs from recorded exact decoded prompt")
    source = whole["verification"]["claim_evidence"][0]
    anchor_ids = tokenizer.encode("along with the fee in Form 11A on web portal", add_special_tokens=False)
    for row, ids in ((prefix, prefix_ids), (whole, whole["answer"]["modelInputTokenIds"])):
        row["answer"]["reconstructed_input_token_ids"] = ids
        row["anchor_token_subsequence"] = next(
            (i for i in range(len(ids)) if ids[i:i + len(anchor_ids)] == anchor_ids), None)
    if prefix["anchor_token_subsequence"] is not None or whole["anchor_token_subsequence"] is None:
        raise ValueError("Unexpected Q22 anchor delivery")
    (target / "Q22_TRACE.json").write_text(json.dumps(
        {"historical": q22(historical["runs"]), "prefix": prefix, "whole": whole, "verified_citation": source,
         "anchor_token_ids": anchor_ids}, indent=2, ensure_ascii=False) + "\n")
    print(audit)
    print("Anchor token offsets", prefix["anchor_token_subsequence"], whole["anchor_token_subsequence"])


if __name__ == "__main__":
    main()
