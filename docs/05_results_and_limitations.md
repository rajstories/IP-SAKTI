# Results and limitations

| Fixed retrieval | Known-anchor Hit@5 | Complete clause in prefix | Complete clause in whole context | Paired difference |
|---|---:|---:|---:|---:|
| BM25 | 35/40 | 11/40 | 28/40 | +42.5 pp [27.5, 57.5] |
| MiniLM | 27/40 | 8/40 | 24/40 | +40.0 pp [25.0, 55.0] |
| Hybrid RRF | 36/40 | 9/40 | 30/40 | +52.5 pp [37.5, 67.5] |

Every paired ranking was identical. These are increases in delivery of a complete anchor-bearing clause. The whole-clause context changed the available evidence to the generator. The general verification scope was one question family. Q22 was the only verified answer in each whole-clause configuration, compared with zero verified answers under prefix packing. The evidence does not establish legal accuracy or answer quality on the other 39 cases.

For the hybrid pair, median/p95 query latency was 58.8/467.5 ms under prefix and 104.7/614.2 ms under whole-clause packing. Process peak RSS was 795.5 and 760.7 MiB. The single run per configuration and background memory pressure preclude a robust memory-improvement claim. Length and content of generated sequences vary. No watts, model throughput under load or GPU measurements were recorded.

The report uses 240 configuration-query rows across six executed runs on 40 distinct frozen questions, plus a separate unchanged baseline rerun of 120 rows. Historical rows agree with the original evaluation. The apparent hybrid lead over BM25 is a single question on Hit@5, and BM25 has the higher MRR@5.

The missing weights are Qwen3 Embedding, EmbeddingGemma 2, BGE-M3, Qwen3 reranker and Qwen3.5. Shell DNS for Hugging Face and PyPI failed and no cached modern snapshots were found. Visual annotations are draft only. E03–E14 candidate comparisons with missing prerequisites have blank score fields and explicit not-run reasons. Original PDF downloads were not refreshed. No paid service was used.
