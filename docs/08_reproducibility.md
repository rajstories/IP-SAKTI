# Reproduce the implementation and experiments

Run from the development checkout root. The original workspace was read-only at its Git metadata, so this branch is a separate checkout under `tmp/neural-evidence-worktree/`. Its local `.research-runtime/model-paths.json` references the original pinned cache, and its ignored research raw/index links point to the original workspace directories.

## Frozen baseline setup

Use a dedicated environment. This run used Python 3.14.5 with the observed direct pins in `research/evidence_v2/requirements-core.txt`. For a new checkout on a network-enabled machine, install those packages and run `python research/download_models.py`. The raw PDF audit/rasterization needs the five matching PDFs in `research/raw/`. Refer to the source hashes and URLs in `research/corpus-pages.json` before importing PDFs. The baseline text runs use the tracked frozen extracts without acquiring new source versions.

The unchanged original evaluator overwrites its local generated research results. Run it in a disposable copy, or first save the old results and restore the tracked originals after copying the reproduced result into `outputs/baseline/reproduced.json`.

```sh
python research/evaluate.py
python -m unittest research.evidence_v2.test_pipeline -v
PYTHONPATH=research python -m unittest research/test_engine.py -v
python -m research.evidence_v2.cli audit
python -m research.evidence_v2.cli render
python -m research.evidence_v2.matrix --profile full
python -m research.reporting.compare
python -m research.reporting.forensics
python -m research.reporting.figures --all-formats
```

The figure command generates SVG without external rendering dependencies. Vector PDF and 300-dpi PNG use WeasyPrint and PDFium. On this Mac the export command used WeasyPrint 62.3, Homebrew Pango via `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib` and a writable `XDG_CACHE_HOME`.

```sh
python research/server.py
# In a separate shell, from prototype/
node --import tsx --test src/lib/*.test.ts
npm run build
npm run dev -- --host 127.0.0.1
```

For the local demo, select **Ask the corpus**, select **Hybrid RRF · local server**, enable certificate form verification and use the example 2025 certificate application question. The local backend request returns `verifiedAnswer` and withholds the raw output from the verified UI. The managed session could not bind loopback ports. The real Q22 generator and the API response contract are tested independently of an interactive browser server.

## Neural profiles and resource controls

Use `IP_SAKTI_HF_HUB` to point to the Hugging Face hub cache. Acquire one pinned model at a time with the Hugging Face Hub CLI when download access is available. For example, `hf download Qwen/Qwen3-Embedding-0.6B --revision 97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3 --cache-dir <hub>`. Run E03 from the core environment, E04/E11/E12I/E12 with an appropriate Gemma environment, E05/E06 with FlagEmbedding, and E10 with an MLX-VLM environment. Verify milestones sequentially. Consult the model registry for revisions and record the exact Qwen3.5 artifact revision and hashes before scoring. The matrix runner is a sequential driver; for separate candidate dependency environments, run each configuration directly in dependency order.

```sh
python -m research.evidence_v2.cli run research/experiments/E03.yaml
python -m research.evidence_v2.cli run research/experiments/E07.yaml
python -m research.evidence_v2.cli run research/experiments/E08.yaml
python -m research.evidence_v2.cli run research/experiments/E08F.yaml
python -m research.evidence_v2.cli run research/experiments/E09.yaml
```

The CLI returns 0 for completed, 2 for a recorded unavailable checkpoint or prerequisite, and 1 for execution failure. A completed run includes full saved rankings. Compare E07 and E08 for a fixed-pool reranker ablation, E08F and E09 for matched packing after reranking, then E09 and E10 for fixed-evidence generation. Visual modes E11/E12I/E12 accept the same independent reviewed layout annotation file in the config. The draft example is provided as an annotation queue. The three modes index identical candidate page identities, including pages with absent text.

## Evidence packet

`reports/REPRODUCIBILITY_MANIFEST.json` contains configuration, per-run dependencies, Git revision and code digest, model and source snapshots, seed and artifact locations. `reports/QUERY_LEVEL_EVIDENCE.jsonl` preserves per-query evidence and scores. `runs/<id>/run.json` contains individual completed, failed or blocked attempts. `figures/` provides editable SVG, vector PDF and PNG. Fixture tests, source audits and page hashes are bundled. The packet excludes raw regulations and model weights.
