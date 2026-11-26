# IP-SAKTI Sahayak implementation summary

The completed work is a source-anchored evidence-delivery upgrade to the frozen retrieval pilot. The experiments used the original corpus, child chunks, rankers and FLAN-T5 checkpoint. All 40 questions were evaluated in each of six measured configurations with the same evidence budget within each pair.

| Component | Status | Implementation |
|---|---|---|
| Baseline | Pass | Unchanged evaluator, frozen datasets, published React results and BM25/MiniLM/RRF algorithms. Raw historical and rerun rankings and generations agree on 120/120 rows. |
| Provenance | Pass on frozen corpus | Five PDF hashes and 82 original normalized page texts reproduced from local PDF bytes. Original chunks map to 84 page sections and 980 clause spans. |
| Exact identifiers and packing | Pass on frozen corpus and fixtures | Unicode parsing, original character offsets, qualifier retention across overlapping child chunks, FLAN token counting and delivery checks. |
| Grounded generation | Pass on the scoped Q22 task | Local FLAN changes to the correct suffix under clause packing. Verifier checks source ID, PDF hash, page, section, literal quotation and offsets. Other free-text responses abstain in this mode. |
| Qwen, Gemma and BGE candidates | Implemented adapters, inference blocked | Official checkpoint interfaces, normalized vectors, BGE sparse scoring, versioned cache keys, RRF and fixed-pool reranking outputs. See the experiment status register. |
| Qwen3.5-4B | Implemented adapter, inference blocked | 4-bit MLX candidate, shared evidence from the FLAN run, JSON citation schema and fail-closed validation. |
| Multimodal | Partial | PDF-to-page image hash and bounds verified on 82 rendered pages. Text, image and fusion runner present. Model cache and independently reviewed visual labels unavailable. |
| Updates | Fixture pass | Immutable bytes, conditional request handling, page diffs, extraction review, staging, atomic index pointer and failure rollback using injected HTTP responses. |
| Clarification | Focused case test pass | Source-linked missing cultivation fact, with unknown, no and not applicable kept distinct. No reviewed paired outcomes. |
| Graph retrieval | Deferred | Independent cross-document challenge data absent. |
| Workflow | Bounded local policy | Classify, retrieve, pack, generate, verify or abstain. No autonomous tool agent. |
| Local UI | Build and contract pass | Opt-in certificate form verification, scoped answer and citation or visible abstention. Interactive loopback serving blocked in this session. |

Implementation lives in `research/evidence_v2/`. Experiment YAML files reside in `research/experiments/`. The reporting scripts live in `research/reporting/`. The opt-in API is in `research/server.py`, with compatible response types and display in `prototype/src/lib/pilot.ts` and `prototype/src/components/MeasuredPilot.tsx`.

See [methodology](03_methodology.md), [results](05_results_and_limitations.md), [commands](08_reproducibility.md) and the experiment results packet. In the packet, each result has a manifest with the run commit, digest, snapshot and exact invocation.
