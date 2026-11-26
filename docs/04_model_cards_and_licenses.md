# Model cards, licenses and environment

| Checkpoint | License or terms | Local result |
|---|---|---|
| sentence-transformers/all-MiniLM-L6-v2 | Apache-2.0 | Pinned model at `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. CPU, Transformers 4.57.6. |
| google/flan-t5-small | Apache-2.0 | Pinned model at `0fc9ddf78a1e988dac52e2dac162b0ede4fd74ab`. Same runtime and greedy settings. |
| Qwen/Qwen3-Embedding-0.6B | Apache-2.0 | Target `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`. Query instruction, last-token pooling and 1024 dimensions. No local weights. |
| google/embeddinggemma-2 | Gemma Terms of Use | Target `c3f2237ce16fe33d1bb9dab8692c29c79865bdeb`. Float32, 768 dimensions. Vision and audio are disabled in text-only mode. Audio is disabled in image mode. Separate runtime and permitted access are needed. |
| BAAI/bge-m3 | MIT | Target `5617a9f61b028005a4858fdac845db406aefb181`. FlagEmbedding. Dense and learned sparse separately. |
| Qwen/Qwen3-Reranker-0.6B | Apache-2.0 | Target `e61197ed45024b0ed8a2d74b80b4d909f1255473`. Native yes/no logit scoring, max 512 tokens, fixed 20-candidate configuration. |
| Qwen/Qwen3.5-4B | Apache-2.0 | Candidate local artifact mlx-community/Qwen3.5-4B-MLX-4bit, 4-bit group size 64. No weights loaded or hashed in this session. |

Executed runtime: macOS arm64, Apple M3, 8 GB unified memory, Python 3.14.5, Torch 2.12.1, NumPy 2.4.6 and Transformers 4.57.6. Hardware and local cache checks are in `reports/HARDWARE_PREFLIGHT.json`. The experimental Gemma runtime is isolated from this baseline. Pin lists are under `research/evidence_v2/requirements-*.txt`; candidate runtime combinations still need execution against the cached snapshots.

## References

1. Y. Zhang et al., “Qwen3 Embedding: Advancing Text Embedding and Reranking Through Foundation Models,” arXiv:2506.05176, 2025. [Paper](https://arxiv.org/abs/2506.05176) · [Embedding weights](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) · [Reranker weights](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B)
2. Google, “EmbeddingGemma 2.” [Model documentation](https://huggingface.co/docs/transformers/en/model_doc/embedding_gemma2) · [Checkpoint](https://huggingface.co/google/embeddinggemma-2)
3. J. Chen et al., “BGE M3-Embedding: Multi-Lingual, Multi-Functionality, Multi-Granularity Text Embeddings Through Self-Knowledge Distillation,” arXiv:2402.03216, 2024. [Paper](https://arxiv.org/abs/2402.03216) · [Checkpoint](https://huggingface.co/BAAI/bge-m3) · [FlagEmbedding](https://github.com/FlagOpen/FlagEmbedding)
4. H. W. Chung et al., “Scaling Instruction-Finetuned Language Models,” arXiv:2210.11416, 2022. [Paper](https://arxiv.org/abs/2210.11416) · [FLAN-T5-small](https://huggingface.co/google/flan-t5-small)
5. Sentence Transformers, “all-MiniLM-L6-v2 model card.” [Checkpoint](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
6. Qwen, “Qwen3.5-4B model card.” [Base artifact](https://huggingface.co/Qwen/Qwen3.5-4B) · [4-bit MLX candidate](https://huggingface.co/mlx-community/Qwen3.5-4B-MLX-4bit)
