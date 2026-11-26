# Evaluation report

The controlled result is evidence delivery on a frozen pilot. With identical rankings and an unchanged 512-token maximum, the revised analysis found 17, 16 and 21 additional complete labeled clauses delivered for BM25, MiniLM and hybrid retrieval respectively. Each comparison had 40 paired questions. The hybrid original versus whole-clause change was 9/40 to 30/40, with a descriptive paired-bootstrap 95% interval of +37.5 to +67.5 percentage points.

The Q22 result diagnoses the gap between document retrieval and usable evidence. The relevant hybrid child was already second, yet the application clause was absent in the original input. Passing the complete clause to the same FLAN model recovered the correct form suffix and enabled a versioned source citation. This case is a development regression. The unchanged retriever Hit@5 confirms that the measured improvement occurred downstream.

Compared with the prefix path, the whole-clause run consumed greater median query latency for each method. The hybrid process RSS peaks were approximately 796 and 761 MiB for prefix and whole-clause runs. Variation in setup, input and answer length and memory pressure limits comparison. The study did not establish an energy or throughput claim.

General generated-answer correctness, visual retrieval benefit, new model comparisons, legal applicability beyond the Q22 scope and clarification accuracy remain unmeasured. See `05_results_and_limitations.md` and the experiment status table. Prioritize E03 on the exact frozen cohort once a permitted pinned checkpoint is locally available. Next evaluate E07/E08 on the same fixed candidate pool.
