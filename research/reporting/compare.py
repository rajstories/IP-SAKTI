"""Build report tables from recorded manifests and query traces."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

PAIRS = [("E00", "P00", "BM25"), ("E01", "P01", "MiniLM"), ("E02", "P02", "Hybrid RRF")]
METRICS = ("hit1", "hit3", "hit5", "rr5", "rr10", "anchor_candidate_hit", "known_page_hit5",
           "parent_clause_hit5", "strict_clause_hit5", "ndcg5_known_anchor", "complete_clause_delivered", "cited_answer", "q22_raw_exact", "visual_page_hit1", "visual_page_hit3", "visual_page_hit5", "visual_page_mrr5",
           "visual_page_ndcg5", "human_answer_correct", "human_citation_supported")
TIMINGS = ("retrieval_ms", "rerank_ms", "packing_ms", "generation_ms", "total_ms")


def load(path):
    return json.loads(path.read_text())


def run_rows(directory):
    return {path.parent.name: load(path) for path in sorted((directory / "runs").glob("*/run.json"))}


def csv_table(path, rows):
    rows = list(rows)
    if not rows:
        return
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def comparison(runs):
    for name, run in runs.items():
        manifest = run["manifest"]
        if manifest["status"] != "completed":
            continue
        config = manifest["config"]
        result = {"experiment": name, "queries": len(run["traces"]), "retriever": config["retriever"],
                  "packer": config.get("packing"), "generator": config.get("generator"),
                  "code_revision": manifest["revision"], "code_hash": manifest["code_hash"],
                  "corpus_hash": manifest["corpus_hash"], "benchmark_hash": manifest["benchmark_hash"],
                  "platform": manifest["platform"], "device": manifest["device"],
                  "model_revision_data": json.dumps({"legacy": manifest.get("legacy_models"), "neural": manifest.get("model"),
                                                     "generator": manifest.get("generator")}, sort_keys=True),
                  "peak_rss_mib": manifest["process_peak_rss_mib"], "setup_ms": manifest.get("setup_ms"),
                  "timing_scope": manifest.get("timing_scope", "query-stage wall clock; model setup excluded"),
                  "index_ms": manifest.get("index_ms", manifest.get("legacy_index_ms")),
                  "index_bytes": manifest.get("index_bytes", manifest.get("legacy_index_bytes"))}
        gpu_peaks = [row["answer"]["mlx_peak_memory_gb"] for row in run["traces"]
                     if row.get("answer", {}).get("mlx_peak_memory_gb") is not None]
        result["mlx_peak_memory_gb"] = max(gpu_peaks) if gpu_peaks else None
        for metric in METRICS:
            values = [row["metrics"][metric] for row in run["traces"] if row["metrics"].get(metric) is not None]
            result[f"{metric}_n"] = len(values)
            result[f"{metric}_sum"] = sum(values) if values else None
            result[metric] = float(np.mean(values)) if values else None
        for metric in TIMINGS:
            values = [r["timings"][metric] for r in run["traces"] if r["timings"].get(metric) is not None]
            result[f"{metric}_p50"] = float(np.percentile(values, 50)) if values else None
            result[f"{metric}_p95"] = float(np.percentile(values, 95)) if values else None
        yield result


def paired(runs):
    comparisons = [(baseline, neural, f"{baseline} vs {neural}")
                   for baseline in ("E00", "E01", "E02") for neural in ("E03", "E04", "E05", "E06")]
    extras = [*comparisons, ("E03", "E07", "BM25 fusion"), ("E07", "E08", "Qwen reranker"), ("E08F", "E09", "Whole-clause after Qwen rerank"),
              ("E09", "E10", "Generation with fixed evidence"), ("E11", "E12", "Page image fusion"),
              ("E11", "E12I", "Page image only")]
    for before, after, label in [*PAIRS, *extras]:
        if not all(name in runs and runs[name]["manifest"]["status"] == "completed" for name in (before, after)):
            continue
        base_manifest, new_manifest = (runs[name]["manifest"] for name in (before, after))
        for identity in ("corpus_hash", "benchmark_hash", "visual_annotation_hash", "visual_page_set_hash"):
            if base_manifest.get(identity) != new_manifest.get(identity):
                raise ValueError(f"Cannot pair mismatched datasets: {before} and {after}")
        base, new = ({r["case_id"]: r for r in runs[name]["traces"]} for name in (before, after))
        if base.keys() != new.keys():
            raise ValueError(f"Missing paired rows: {before} and {after}")
        if before.startswith("E0") and after.startswith("P"):
            for case_id in base:
                base_hits, new_hits = (items[case_id]["hits"] for items in (base, new))
                if [hit["id"] for hit in base_hits] != [hit["id"] for hit in new_hits]:
                    raise ValueError(f"Packing ablation used different retrieval: {before} and {after}, {case_id}")
        if before == "E07" and after == "E08":
            for case_id, row in new.items():
                candidate_ids = {h["id"] for h in base[case_id]["hits"]}
                if candidate_ids != {h["id"] for h in row["hits"]}:
                    raise ValueError(f"Reranking changed candidate pool: {case_id}")
        if (before, after) in {("E08F", "E09"), ("E09", "E10")}:
            for key in base:
                if [h["id"] for h in base[key]["hits"]] != [h["id"] for h in new[key]["hits"]]:
                    raise ValueError(f"Ablation changed ranked context: {key}")
                if after == "E10" and (base[key]["answer"]["actualPrompt"] != new[key]["answer"]["sharedFlanInput"]
                        or base[key]["delivered"] != new[key]["delivered"]):
                    raise ValueError(f"Generators saw different evidence: {key}")
        for metric in ("hit1", "hit3", "hit5", "rr5", "ndcg5_known_anchor", "strict_clause_hit5", "parent_clause_hit5",
                       "complete_clause_delivered", "cited_answer", "q22_raw_exact", "visual_page_hit5",
                       "visual_page_mrr5", "visual_page_ndcg5", "human_answer_correct", "human_citation_supported"):
            values = [(base[key]["metrics"].get(metric), new[key]["metrics"].get(metric)) for key in sorted(base)]
            valid = [(x, y) for x, y in values if x is not None and y is not None]
            if not valid:
                continue
            original, updated = np.asarray(valid).T
            delta = updated - original
            random = np.random.default_rng(681)
            draws = random.choice(delta, size=(10000, len(delta)), replace=True).mean(axis=1)
            low, high = np.percentile(draws, [2.5, 97.5])
            yield {"before": before, "after": after, "comparison": label, "metric": metric, "n": len(delta),
                   "before_mean": float(original.mean()), "after_mean": float(updated.mean()),
                   "delta": float(delta.mean()), "improved": int((delta > 0).sum()),
                   "degraded": int((delta < 0).sum()), "unchanged": int((delta == 0).sum()),
                   "ci95_low": float(low), "ci95_high": float(high), "bootstrap_draws": len(draws), "seed": 681}


def short(value, precision=2):
    return f"{value:.{precision}f}" if isinstance(value, (int, float)) else "—"


def count(row, metric):
    return f"{int(row[metric + '_sum'])}/{row[metric + '_n']}" if row.get(metric + "_n") else "—"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("outputs"))
    parser.add_argument("--baseline", type=Path, help="Optional read-only directory for legacy packing comparison")
    parser.add_argument("--generation-reviews", type=Path)
    args = parser.parse_args()
    legacy = run_rows(args.baseline) if args.baseline else {}
    runs = {**{name: run for name, run in legacy.items() if name in {exp for pair in PAIRS for exp in pair[:2]}},
            **run_rows(args.out)}
    if args.generation_reviews:
        from research.reporting.neural_audit import apply_reviews
        apply_reviews(runs, args.generation_reviews)
    output = args.out / "reports"
    output.mkdir(parents=True, exist_ok=True)
    metrics, contrasts = list(comparison(runs)), list(paired(runs))
    statuses = [{"experiment": exp, "status": r["manifest"]["status"], "queries": len(r["traces"]),
                 "reason": r["manifest"].get("error", "")} for exp, r in runs.items()]
    csv_table(output / "MODEL_COMPARISON.csv", metrics)
    csv_table(output / "PAIRED_ABLATIONS.csv", contrasts)
    csv_table(output / "EXPERIMENT_STATUS.csv", statuses)
    with (output / "QUERY_LEVEL_EVIDENCE.jsonl").open("w") as stream:
        for experiment, run in runs.items():
            for row in run["traces"]:
                stream.write(json.dumps({"experiment": experiment, **row}, ensure_ascii=False) + "\n")
    (output / "REPRODUCIBILITY_MANIFEST.json").write_text(
        json.dumps({name: run["manifest"] for name, run in runs.items()}, ensure_ascii=False, indent=2) + "\n"
    )
    table = [
        "# DTU report tables and figure captions", "",
        "## Executed experiments", "",
        "| ID | Method | N | Hit@1 | Hit@3 | Hit@5 | MRR@5 | Anchor nDCG@5 | Strict clause Hit@5 | Complete clause delivered | Verified answer coverage | p50 / p95 ms | peak RSS MiB |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in metrics:
        table.append(f"| {row['experiment']} | {row['retriever']} | {row['queries']} | "
                     f"{count(row, 'hit1')} | {count(row, 'hit3')} | {count(row, 'hit5')} | {short(row['rr5'],4)} | "
                     f"{short(row['ndcg5_known_anchor'],4)} | {count(row, 'strict_clause_hit5')} | "
                     f"{count(row, 'complete_clause_delivered')} | "
                     f"{count(row, 'cited_answer')} | {short(row['total_ms_p50'],1)} / {short(row['total_ms_p95'],1)} | "
                     f"{short(row['peak_rss_mib'],1)} |")
    visual = [row for row in metrics if row["visual_page_hit5_n"]]
    if visual:
        table += ["", "## Measured visual page retrieval", "",
                  "| ID | N | Page Hit@1 | Page Hit@3 | Page Hit@5 | MRR@5 | nDCG@5 |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for row in visual:
            table.append(f"| {row['experiment']} | {row['queries']} | {count(row, 'visual_page_hit1')} | "
                         f"{count(row, 'visual_page_hit3')} | {count(row, 'visual_page_hit5')} | "
                         f"{short(row['visual_page_mrr5'],4)} | {short(row['visual_page_ndcg5'],4)} |")
    generation = [row for row in metrics if row["experiment"] in {"E09", "E10"}]
    if generation:
        table += ["", "## Fixed-evidence generator comparison", "",
                  "| ID | Q22 exact form | Independently correct | Independently supported citations | p50 generation ms | Peak RSS MiB |",
                  "|---|---:|---:|---:|---:|---:|"]
        for row in generation:
            table.append(f"| {row['experiment']} | {count(row, 'q22_raw_exact')} | "
                         f"{count(row, 'human_answer_correct')} | {count(row, 'human_citation_supported')} | "
                         f"{short(row['generation_ms_p50'],1)} | {short(row['peak_rss_mib'],1)} |")
    table += ["", "## Matched whole-clause ablations", "",
              "| Method | Eligible N | Improved | Degraded | Unchanged | Change, pp | Paired bootstrap 95% interval, pp |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for row in contrasts:
        if row["metric"] != "complete_clause_delivered":
            continue
        table.append(f"| {row['comparison']} | {row['n']} | {row['improved']} | {row['degraded']} | {row['unchanged']} | "
                     f"{row['delta']*100:+.1f} | [{row['ci95_low']*100:+.1f}, {row['ci95_high']*100:+.1f}] |")
    table += ["", "## Run register", "", "| ID | Execution status | Queries | Reason |", "|---|---|---:|---|"]
    for row in statuses:
        reason = row["reason"].replace("|", "\\|")
        table.append(f"| {row['experiment']} | {row['status']} | {row['queries']} | {reason} |")
    table += ["", "## Figure captions", "",
              "1. **Measured and experimental paths.** Both measured lanes search the same frozen child spans. Dashed boxes identify candidate backends. Sources are engine.py, evidence_v2 and EXPERIMENT_STATUS.csv.",
              "2. **Versioned PDF update.** A local fixture exercises version identity, conditional retrieval and atomic publication. Failed staged validation retains the previous pointer. Sources are updates.py, test_pipeline.py and source_audit.json.",
              "3. **Q22 forensic trace.** The same hybrid child ranks second in both runs. The application clause is Rule 19(2) on physical PDF page 4. Prompt tokens, outputs and verified citations derive from Q22_TRACE.json.",
              "4. **Complete clause delivery.** Full source anchor-bearing clause delivery is measured in decoded FLAN input for forty paired questions per method. The cap is 512 tokens. Source is MODEL_COMPARISON.csv.",
              "5. **Paired delivery change.** Points show percentage point differences. Bars show 95% percentile intervals from 10,000 paired bootstrap draws over the frozen pilot cases. Source is PAIRED_ABLATIONS.csv.",
              "6. **Local efficiency.** Median and 95th-percentile warmed query latency and process high-water RSS use one Apple M3 CPU process per configuration. Source is MODEL_COMPARISON.csv.",
              "7. **Neural and multimodal adapters.** Bi-encoder vectors and fixed-pool cross-encoder reranking are shown as candidate profiles. Image page ranking and literal quotation verification remain distinct operations. Sources are official cards in docs/04_model_cards_and_licenses.md and neural.py.",
              "8. **Failure stages and research gates.** Extraction, retrieval, context packing, generation, version scope and missing facts are assessed separately. Sources are evidence.py, live.py and docs/06_architecture_and_failure_analysis.md.",
              "9. **Known-anchor Hit@5 and MRR@5.** Forty frozen questions per retriever. Ranking is unchanged within each paired packing comparison. Sources are MODEL_COMPARISON.csv and LEGACY_REPRODUCTION.json."]
    (output / "REPORT_TABLES_AND_FIGURE_CAPTIONS.md").write_text("\n".join(table) + "\n")


if __name__ == "__main__":
    main()
