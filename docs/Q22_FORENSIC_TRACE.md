# Q22 forensic trace

**Question**: In the substituted rule 19 of 2025, which form is used to apply for a cultivated medicinal plant certificate of origin?

The frozen amendment, physical PDF page 4, has separate Rule 19 clauses for the committee’s record and the applicant’s request. Rule 19(1) contains Form 11. Rule 19(2), normalized page offsets `[520,720)`, contains the application statement and the complete Form 11A suffix. The source bytes match SHA-256 `a32a3bcac48955f0285e7a5c589880e6bfa00ac9f5d53c3d969616761d4dc63a`. [Frozen source location](https://nbaindia.nic.in/sites/default/files/2026-05/AmendmentBD_Rules.pdf#page=4)

| Stage | E02 prefix | P02 whole clause |
|---|---|---|
| Hybrid ranking | Same relevant child `bd-amendment-2025:p4:t0`, rank 2 | Same relevant child, rank 2 |
| Input size | 426 tokens | 510 tokens |
| Anchor token subsequence | Absent | Begins at input token offset 89, zero-based |
| Raw decoded FLAN | `FORM-11` | `Form-11A` |
| Verified response | Abstain | `Form 11A` with Rule 19(2), PDF page 4 |

The original packing takes the first 120 FLAN tokens from the rank-2 child, which ends before the application clause. It also delivers passages referencing Form 11. The new packer starts from the same ranked children, ranks Rule 19(2) first for the scoped application question and includes the complete statement under the same 512-token cap. The verifier independently compares the whole delivered clause, exact identifier and frozen source provenance. It rejects Form 11, Form 11AB, altered citations and additional unsupported claims.

`reports/Q22_TRACE.json` preserves the historical trace, both reproduced prompts, normalized source coordinates, exact token IDs, output strings and citation verdict. `research/reporting/forensics.py` reconstructs the original token IDs from the original context fragments and confirms the reconstruction decodes to the saved input.
