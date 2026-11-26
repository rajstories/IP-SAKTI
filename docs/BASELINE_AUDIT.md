# Legacy baseline reproduction

The original repository was inspected at commit `cbfc448f5cebbce4130a20bc236f8c926733a470`. The unmodified `research/evaluate.py` executed all 40 questions for three methods. All 120 experiments completed. For each method, all 40 top-five passage rankings and all 40 generated strings matched the historical JSON.

| Retriever | Hit@5 | MRR@5 |
|---|---:|---:|
| BM25 | 35/40 | 0.66125 |
| MiniLM | 27/40 | 0.48208 |
| Hybrid RRF | 36/40 | 0.62375 |

All five raw byte SHA-256 digests matched the corpus snapshot. The original pypdf extraction reproduced normalized text for all 82 frozen pages. The local Ayush PDF remains documented as a user-provided copy of the guidelines. Its official endpoint was unavailable in the original acquisition. Corpus and model references are in `research/corpus-pages.json` and `research/model-lock.json`. MiniLM and FLAN model revision hashes are unchanged.

Primary artifacts in the packet are `baseline/historical.json`, `baseline/reproduced.json`, `baseline/rerun.log`, `reports/LEGACY_REPRODUCTION.json` and `reports/source_audit.json`. Hit@5 denotes a frozen known-anchor retrieval hit. Raw output agreement is reproducibility of model output and supplies no independent correctness evidence.
