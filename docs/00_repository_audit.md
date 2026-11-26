# Repository and baseline audit

Original checkout `/Users/lxdia/Documents/ChatGPT/FInal_YEAR_Project` at `cbfc448`, remote `rajstories/IP-SAKTI`. Existing Git metadata is read-only under the managed permission profile. An isolated local checkout under `tmp/neural-evidence-worktree` holds branch `research/neural-evidence-retrieval`. No push.

- `research/engine.py`, `evaluate.py`, `server.py` contain real Python retrieval, FLAN inference, and a loopback HTTP API.
- `prototype/` contains the React/TypeScript guide, static measurements and local-inference UI. The formulation wizard uses curated examples.
- `research/corpus-pages.json`, `benchmark.json`, `results/latest.json` and `versions/nba-v1/` provide current and archived pilot evidence. The local raw PDFs are available. All five byte hashes match.
- Pinned original MiniLM revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` and FLAN-T5-small revision `0fc9ddf78a1e988dac52e2dac162b0ede4fd74ab` are present locally. Baseline rerun uses CPU, Python 3.14, Torch 2.12.1 and Transformers 4.57.6.
- The unchanged evaluator reran 120 queries/configurations on the saved five-source, 82-page, 347-passage snapshot. Hit@5 was 35/40 BM25, 27/40 MiniLM, 36/40 hybrid. MRR@5 was 0.66125, 0.48208, 0.62375 respectively. All 40 questions are provisional AI-authored source-span annotations.
- Q22 amendment physical page 4. Hybrid placed the anchor passage at rank 2. The decisive application clause was absent in the exact input, and FLAN emitted FORM-11.
- Apple M3, 8 GB unified memory, about 9 GiB free disk at audit. Shell DNS resolution for huggingface.co failed. Only the two original model snapshots were found.
