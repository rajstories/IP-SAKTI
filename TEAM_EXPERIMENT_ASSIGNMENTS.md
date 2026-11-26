# Team experiment assignments

Run each group on its assigned teammate’s computer. See [TEAM_SETUP.md](TEAM_SETUP.md) for commands and prerequisites.

| Owner | Experiments and handoff |
|---|---|
| Rajat Aggarwal | E03 Qwen3 embeddings → E07 fusion → E08 fixed-pool reranking → E08F prefix control and E09 whole-clause packing. Own local integration and the Q22 chain audit. Run E10 on compatible Apple Silicon using the exact E09 evidence. |
| Sanchita Thakur | E04 EmbeddingGemma 2 text, E05 BGE-M3 dense and E06 learned sparse. Run E11 page text, E12I page image and E12 fused retrieval after a separate reviewer approves the frozen visual cases. |
| Raj | Coordinate evidence consolidation and report refresh. Arrange independent visual-only review with someone who did not write the visual labels. Review run provenance and merge completed run folders before generating the comparison. |

Keep the same branch revision and pinned checkpoints. Save every run's raw `run.json`, execution log and derived reports. Each run manifest records checkpoint, code and data identity, hardware, completion state, memory and failure reason. Per-query traces retain ranks, scores and timing where the metric applies. Report blocked runs with their real status. Share run bundles privately with Raj.
