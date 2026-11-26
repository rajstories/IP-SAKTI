# Experimental methodology

### Design and endpoints

The frozen cohort includes 24 biodiversity/ABS and 16 Ayush questions. Each item has one provisional known page and evidence anchor. No relevance-exhaustive labels or independent legal answer grades are available. The corpus and question identities are held fixed throughout. The modern model matrix records attempts independently of completion. E07 predeclares Qwen dense as the first fusion input because there is no reviewed development split for selecting a winner.

- **Known-anchor Hit@k and MRR@k.** Search the top k children for the frozen label at the labeled document and physical PDF page. This exactly recovers the historical Hit@5. Complete Recall and graded nDCG require relevance judgments across the corpus.
- **Parent clause hit.** Check whether a ranked child intersects any full clause containing the frozen page anchor.
- **Complete clause delivery.** At least one full labeled parent appears in the decoded model input. Ignore Unicode compatibility and whitespace differences, retaining punctuation and identifier suffixes. Clauses are deterministically expanded from the 40 frozen anchors. Arbitrary visible qualifiers beyond the labeled page are outside this metric.
- **Citation and generated identifiers.** The verified output presents one only when a narrow rule-specific answer is an exact identifier and the cited delivered span matches its page, version and offsets. Q22 is the only positively assessed case for exact form correctness. The recorded 1/40 verified coverage is expected for this narrowly scoped verifier.
- **Timing and memory.** Each configuration runs in a separate process with four CPU threads and one warm-up. Per-query stage time uses a monotonic clock. Setup time covers local models and corpus preparation. RSS is the process high-water mark. Generator timing excludes load and includes greedy inference. Different answer lengths and one run per configuration limit timing comparisons.

### Evidence preservation

Original 180-token children with 30 overlap are mapped back to the source through their original tokenizer offsets. The snapshot derives from whitespace-normalized physical PDF page text. Known Rule 19 and schedule ranges are segmented from source headings. Other pages are classified as generic sections with sentence-level boundary heuristics. Local provisos stay with the preceding span. Page-crossing clauses, lengthy tables, OCR and complex legal hierarchy require further annotation. The original parser remains available, and the alternative pypdf layout-mode audit records extraction failures. Layout extraction was a parser audit without hand-scored layout accuracy.

The original prefix path sends at most 120 generator tokens from each of the top three children. Whole-clause mode expands from the same top-five ranked children, ranks candidate parent spans by query overlap, exact identifier and relevant statutory application role, and packs complete spans under the same 512-token total FLAN budget. This ablation tests span expansion, selection and packing together. It does not isolate each heuristic or equalize the count of actual input tokens. Evaluation labels are never read by ranking or packing. The explicitly scoped Q22 policy is a development intervention. The 39-question Q22-excluded change in complete delivery is +16, +15 and +20 net questions for BM25, MiniLM and hybrid respectively.

### Deep learning

FLAN-T5-small is a 77M-class instruction-tuned encoder–decoder. The encoder creates contextual evidence representations with self-attention. A decoder generates a token at a time through causal self-attention and encoder–decoder cross-attention. The unchanged greedy generation uses at most 96 output tokens. Packing modifies the information available to the pretrained model.

Qwen3 embeddings are produced independently for the query and each passage. Query-only task instructions and last-token pooling yield vectors, which are L2-normalized for cosine via dot product. EmbeddingGemma 2 applies search/document prompts, mask-aware mean pooling and 768-dimensional normalized vectors. The vision tower projects rendered page images into the shared embedding space. A visual result identifies a page candidate. The evidence quotation is obtained independently from verified extraction.

BGE-M3 has separate dense and learned sparse representations. Its sparse score is an inner product of learned token weights. BM25 instead uses term frequency, inverse document frequency and length normalization. Rank fusion combines rank contributions, and does not require raw score calibration. The Qwen3 reranker evaluates a joint question and passage sequence. The yes/no next-token logits yield a two-label probability used to order the same candidate set. Joint inference per candidate adds runtime relative to querying a precomputed embedding matrix.

The Qwen3.5 adapter uses a 4-bit MLX checkpoint on Apple Silicon as a separate local inference profile. Quantization changes stored weights and runtime memory demand. It does not train a new architecture. For the intended comparison, FLAN selects evidence once and the Qwen adapter receives the same evidence IDs. The chat template, schema and generation runtime differ and are retained in the trace. Candidate neural scores remain unmeasured.

Paired percentile intervals resample the same case IDs together 10,000 times with seed 681. They quantify variation over this exploratory cohort and do not certify generalization. No pretraining, finetuning or independently graded user study was performed.
