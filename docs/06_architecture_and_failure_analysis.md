# Architecture and observed failure modes

**Retrieval** returns ranked frozen children. **Evidence selection** expands to page-linked clauses and restates the model input under its exact token cap. **Verification** checks a source-scoped form claim against the same delivered span. **Review** retains unknown, conflicting or out-of-scope states. The React page preserves legacy raw FLAN mode and provides explicit verified mode.

| Stage | Observed evidence or test | Handling |
|---|---|---|
| Extraction | All frozen pages replayed; five nonindexed Ayush pages lacked layout text. | Record review queue, preserve immutable bytes. |
| Retrieval | Q22 relevant child rank 2 with hybrid. | Inspect complete child and parent spans. |
| Reranking | Candidate adapter blocked on weights and upstream E07 run. | Record not-run; benchmark a fixed pool when available. |
| Packing | Original 120-token child cap omits Q22 application clause. | Whole-clause selection, budget and round-trip delivery check. |
| Generation | FLAN emitted Form 11 in all three prefix runs. | Keep raw outputs in traces. Verify before displaying a form. |
| Applicability | Unknown cultivation facts in a test case. | Source-linked request for a missing fact, preserving unknown. |
| Versioning | Separate 2024 and 2025 texts. | Keep versioned citations and abstain when this scoped rule cannot resolve the request. |
| Update | Staging validation failure in fixture. | Preserve previous pointer; mark effective dates unverified. |

```mermaid
flowchart TD
    A["Question and case facts"] --> B["Frozen child retrieval"]
    B --> C{"Scoped request and facts"}
    C -->|Unknown case fact| D["Source-linked clarification"]
    C -->|Proceed| E["Budgeted parent evidence"]
    E --> F["FLAN inference"]
    F --> G{"Citation and identifier check"}
    G -->|Pass| H["Answer with PDF span"]
    G -->|Other| I["Abstain or review"]
```

Optional graph navigation needs reviewed cases where this pipeline cannot recover dated and connected provisions. The local workflow has no external tool actions.
