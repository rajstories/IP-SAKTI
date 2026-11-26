"""Frozen corpus CLI. One configuration per process, with explicit blocked/failed states."""

import argparse
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch

from research.engine import BM25, CONFIG, Engine, ROOT, digest, rank
from .evidence import EvidenceCorpus, compact, form_ids, span_records
from .generation import Qwen35, run_flan
from .ingest import audit, render_pages
from .neural import CheckpointUnavailable, NeuralEncoder, QwenReranker, cached_index, package_version, rrf, score_index

PROJECT = ROOT.parent
EXPERIMENTS = ROOT / "experiments"
DEFAULT_OUT = PROJECT / "outputs"
HUB = Path(os.getenv("IP_SAKTI_HF_HUB", PROJECT / ".research-runtime/huggingface/hub"))
METHODS = {"bm25", "dense", "hybrid"}
PASSAGE_MODELS = {"qwen", "gemma", "bge"}
QWEN_FORM = "Form 11A"


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def rss_mib():
    units = 1024 ** 2 if sys.platform == "darwin" else 1024
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / units


def revision():
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=PROJECT, text=True).strip()


def source_code_hash():
    files = [*Path(__file__).parent.glob("*.py"), *Path(__file__).parent.glob("*.json"),
             *EXPERIMENTS.glob("*.yaml"), ROOT / "engine.py"]
    return digest({str(file.relative_to(PROJECT)): hashlib.sha256(file.read_bytes()).hexdigest() for file in files})


def base_run(out, config, corpus_hash, benchmark_hash):
    path = out / "runs" / config["base"] / "run.json"
    if not path.is_file():
        raise CheckpointUnavailable(f"Upstream run {config['base']} has no output")
    result = read(path)
    manifest = result["manifest"]
    if manifest["status"] != "completed":
        raise CheckpointUnavailable(f"Upstream run {config['base']} is {manifest['status']}")
    if manifest["corpus_hash"] != corpus_hash or manifest["benchmark_hash"] != benchmark_hash:
        raise ValueError("Upstream corpus or benchmark mismatch")
    if manifest["config"]["candidate_k"] != config["candidate_k"]:
        raise ValueError("Upstream candidate pool size mismatch")
    return {row["case_id"]: row for row in result["traces"]}


def score_row(case, hits, corpus, expected):
    positions = [i for i, hit in enumerate(hits, 1)
                 if case["documentId"] == hit["documentId"] and case["page"] == hit["page"]
                 and compact(case["anchor"]) in compact(hit["text"])]
    first = positions[0] if positions else None
    expected_ids = {span.id for span in expected}
    return {
        "hit1": int(first is not None and first <= 1), "hit3": int(first is not None and first <= 3),
        "hit5": int(first is not None and first <= 5), "rr5": 1 / first if first is not None and first <= 5 else 0,
        "rr10": 1 / first if first is not None and first <= 10 else 0,
        "anchor_candidate_hit": int(first is not None), "first_relevant_rank": first,
        "known_page_hit5": int(any(hit["documentId"] == case["documentId"] and hit["page"] == case["page"]
                                  for hit in hits[:5])),
        "parent_clause_hit5": int(any(span.id in expected_ids for _, span in corpus.parents(hits[:5])))
        if expected_ids else None,
    }


def legacy_runtime(generation):
    return Engine(generation=generation)


def frozen_passages():
    # Verified against original tokenizer offsets by EvidenceCorpus.
    return read(PROJECT / "prototype/public/research/passages.json")


def local_tokenizer():
    from transformers import AutoTokenizer
    from research.engine import EMBEDDER
    paths = read(PROJECT / ".research-runtime/model-paths.json")
    return AutoTokenizer.from_pretrained(paths[EMBEDDER]["path"], local_files_only=True)


def run_visual(config, manifest, documents, out):
    if not config.get("annotations"):
        raise CheckpointUnavailable("No reviewed layout challenge annotations configured")
    cases = read(config["annotations"])["cases"]
    if not cases or any(c.get("review_status") != "reviewed" or not c.get("reviewer_id") for c in cases):
        raise CheckpointUnavailable("Visual challenge cases require recorded independent review")
    manifest["visual_annotation_hash"] = digest(cases)
    image_mode = config["retriever"] != "gemma-page-text"
    text_mode = config["retriever"] != "gemma-page-image"
    started = time.perf_counter()
    encoder = NeuralEncoder("gemma", HUB, vision=image_mode, device=config.get("device", "cpu"), batch_size=1)
    manifest.update(model=encoder.meta, model_load_ms=(time.perf_counter() - started) * 1000)
    started = time.perf_counter()
    pages = list(render_pages(documents, ROOT / "raw", out / "pages", include_all=True))
    page_meta = [{key: row[key] for key in ("id", "version", "page", "image_sha256", "render_scale")} for row in pages]
    ids = [row["id"] for row in pages]
    if any(case["page_id"] not in ids for case in cases):
        raise ValueError("Visual label points outside the candidate page corpus")
    indexes = [
        cached_index(encoder, [row["text"] if role == "document" else row["image"] for row in pages],
                     page_meta, out / "cache", role=role)
        for role, enabled in (("document", text_mode), ("image", image_mode)) if enabled
    ]
    manifest["index_ms"] = (time.perf_counter() - started) * 1000
    manifest["index_bytes"] = sum(path.stat().st_size for _, path, _ in indexes)
    for case in cases:
        started = time.perf_counter()
        query = encoder.encode([case["query"]], role="query")
        scores = [index @ query[0] for index, _, _ in indexes]
        orders = [[ids[i] for i in rank(vector)] for vector in scores]
        if len(orders) > 1:
            ordered = rrf(*(order[:50] for order in orders))
        else:
            ordered = [(key, float(scores[0][ids.index(key)])) for key in orders[0]]
        elapsed = (time.perf_counter() - started) * 1000
        yield {"case_id": case["id"], "query": case["query"], "expected_page": case["page_id"],
               "pages": [{**page_meta[ids.index(key)], "source_url": pages[ids.index(key)]["source_url"],
                          "bounds_pdf_points": pages[ids.index(key)]["bounds_pdf_points"], "score": score}
                         for key, score in ordered[:config["candidate_k"]]],
               "metrics": {"visual_page_hit5": int(case["page_id"] in dict(ordered[:5]))},
               "timings": {"retrieval_ms": elapsed, "total_ms": elapsed}}


def execute(config, manifest, documents, benchmark, out):
    retriever = config.get("retriever")
    generator = config.get("generator")
    k = config["candidate_k"]
    if "blocked" in config:
        raise CheckpointUnavailable(config["blocked"])
    if config.get("visual"):
        yield from run_visual(config, manifest, documents, out)
        return
    previous = base_run(out, config, manifest["corpus_hash"], manifest["benchmark_hash"]) if "base" in config else {}
    loading = time.perf_counter()
    baseline = legacy_runtime(generator == "flan") if retriever in METHODS or generator == "flan" else None
    if baseline:
        manifest.update(legacy_models=baseline.lock, legacy_index_hash=baseline.index_hash,
                        legacy_index_ms=baseline.index_seconds * 1000, legacy_index_cache=baseline.index_cache,
                        legacy_index_bytes=baseline.vectors.nbytes)
    passages = baseline.passages if baseline else frozen_passages()
    corpus = EvidenceCorpus(documents, baseline.tokenizer if baseline else local_tokenizer(), passages)
    by_id = {hit["id"]: hit for hit in passages}
    manifest.update(passages=len(passages), parsed_clauses=len(corpus.clauses), sections=len(corpus.sections))
    encoder = reranker = qwen = lexical = None
    device = config.get("device", "cpu")
    sparse = config.get("sparse", False)
    if retriever in PASSAGE_MODELS:
        encoder = NeuralEncoder(retriever, HUB, device=device)
        manifest["model"] = encoder.meta
    elif retriever == "reranker":
        reranker = QwenReranker(HUB, device=device)
        manifest["model"] = {"checkpoint": reranker.spec, "device": device, "dtype": "float32",
                             "batch": reranker.batch, "max_tokens": reranker.max_tokens}
    elif retriever == "rrf":
        lexical = BM25([hit["text"] for hit in passages])
    if generator == "qwen35":
        qwen = Qwen35(HUB)
        manifest["generator"] = {**qwen.spec, **qwen.runtime}
    manifest["setup_ms"] = (time.perf_counter() - loading) * 1000
    if encoder:
        index_started = time.perf_counter()
        vectors, path, hit_cache = cached_index(encoder, [hit["text"] for hit in passages],
                                               [(hit["id"], hit["documentHash"]) for hit in passages],
                                               out / "cache", sparse=sparse)
        manifest.update(index_cache=hit_cache, index_bytes=path.stat().st_size,
                        index_ms=(time.perf_counter() - index_started) * 1000)
        encoder.encode(["Warm up the encoder."], role="query", sparse=sparse)
    if baseline:
        if retriever in METHODS:
            baseline.search("Warm up search", retriever)
        if generator == "flan":
            baseline.generate("What is this document about?", passages[:1])
    for case in benchmark["cases"]:
        started = time.perf_counter()
        question = case["query"]
        hits, candidates = [], None
        if retriever in METHODS:
            hits, _ = baseline.search(question, retriever, k)
        elif encoder:
            values = score_index(vectors, encoder.encode([question], role="query", sparse=sparse), sparse=sparse)
            hits = [{**passages[i], "score": float(values[i])} for i in rank(values)[:k] if not sparse or values[i] > 0]
        elif retriever == "rrf":
            values = lexical.score(question)
            lexical_ids = [passages[i]["id"] for i in rank(values) if values[i] > 0][:k]
            order = rrf(lexical_ids, [hit["id"] for hit in previous[case["id"]]["hits"]])
            hits = [{**by_id[identifier], "score": score} for identifier, score in order[:k]]
        elif reranker:
            candidates = previous[case["id"]]["hits"]
            hits = reranker.rerank(question, candidates)
            if {hit["id"] for hit in hits} != {hit["id"] for hit in candidates}:
                raise ValueError("Reranker changed the candidate set")
        elif retriever == "replay":
            hits = previous[case["id"]]["hits"]
        else:
            raise ValueError(f"Unknown retriever {retriever}")
        search_ms = (time.perf_counter() - started) * 1000
        expected = corpus.expected(case)
        row = {"case_id": case["id"], "query": question, "cohort": case["cohort"], "expected_anchor": case["anchor"],
               "expected_clauses": span_records(expected), "hits": hits, "fixed_candidates": candidates,
               "metrics": score_row(case, hits, corpus, expected),
               "timings": {"retrieval_ms": search_ms} if not reranker else {"rerank_ms": search_ms}}
        if generator:
            result = (qwen.run(question, [corpus.clauses[span["id"]] for span in previous[case["id"]]["delivered"]], corpus)
                      if qwen else run_flan(baseline, corpus, question, hits[:5], config["packing"]))
            delivered = result.pop("delivered")
            row.update(result, delivered=span_records(delivered))
            expected_ids = {span.id for span in expected}
            row["metrics"]["complete_clause_delivered"] = (
                int(bool(expected_ids & {span.id for span in delivered})) if expected_ids else None)
            row["metrics"]["cited_answer"] = int(row["verification"]["status"] == "supported")
            row["metrics"]["q22_raw_exact"] = (
                int(form_ids(row["answer"]["text"]) == {QWEN_FORM}) if case["id"] == "Q22" else None)
            row["timings"].update(packing_ms=row.get("packing_ms"), generation_ms=row["answer"]["generationMs"])
        row["timings"]["total_ms"] = (time.perf_counter() - started) * 1000
        yield row


def run(config, out):
    if type(config.get("candidate_k")) is not int or config["candidate_k"] < 5:
        raise ValueError("candidate_k must be at least five")
    if not config["id"].isalnum():
        raise ValueError("Invalid experiment ID")
    torch.set_num_threads(CONFIG["threads"])
    torch.manual_seed(config["seed"])
    documents, benchmark = read(ROOT / "corpus-pages.json"), read(ROOT / "benchmark.json")
    manifest = {
        "status": "running", "config": config, "revision": revision(), "code_hash": source_code_hash(),
        "corpus_hash": digest(documents), "benchmark_hash": digest(benchmark),
        "source_hashes": {doc["id"]: doc["sha256"] for doc in documents},
        "started": datetime.now(timezone.utc).isoformat(), "platform": platform.platform(),
        "python": platform.python_version(), "packages": {name: package_version(name) for name in
        ("torch", "numpy", "transformers", "pypdf", "pypdfium2", "huggingface-hub", "FlagEmbedding", "mlx-vlm")},
        "threads": CONFIG["threads"], "command": [sys.executable, "-m", "research.evidence_v2.cli", *sys.argv[1:]],
        "device": config.get("device", "cpu"),
    }
    started = time.perf_counter()
    traces = []
    try:
        traces.extend(execute(config, manifest, documents, benchmark, out))
    except CheckpointUnavailable as exc:
        manifest.update(status="not_run", error=str(exc))
    except Exception as exc:
        manifest.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        import traceback
        manifest["traceback"] = traceback.format_exc()
    else:
        manifest["status"] = "completed"
    manifest.update(process_peak_rss_mib=rss_mib(), elapsed_ms=(time.perf_counter() - started) * 1000,
                    completed_queries=len(traces), finished=datetime.now(timezone.utc).isoformat())
    path = out / "runs" / config["id"] / "run.json"
    write(path, {"manifest": manifest, "traces": traces})
    print(config["id"], manifest["status"], len(traces), manifest.get("error", ""), str(path), flush=True)
    return manifest["status"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    commands = parser.add_subparsers(dest="command", required=True)
    cmds = commands.add_parser("run")
    cmds.add_argument("config", type=Path)
    commands.add_parser("audit")
    commands.add_parser("render")
    args = parser.parse_args()
    if args.command == "run":
        # Config files are JSON syntax, a strict subset of YAML.
        return {"completed": 0, "not_run": 2, "failed": 1}[run(read(args.config), args.out)]
    documents = read(ROOT / "corpus-pages.json")
    if args.command == "audit":
        results = audit(documents, ROOT / "raw")
        write(args.out / "reports/source_audit.json", results)
        print(f"Checked {len(results)} byte hashes and {sum(x['frozen_pages'] for x in results)} frozen pages.")
    else:
        items = list(render_pages(documents, ROOT / "raw", args.out / "pages"))
        write(args.out / "reports/page_images.json", [{k: v for k, v in row.items() if k != "text"} for row in items])
        print(f"Rendered {len(items)} page images.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
