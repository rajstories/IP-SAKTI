# Run the pinned neural experiments

Run these commands from the development checkout using a network-enabled Mac Terminal. The managed executor could not resolve Hugging Face or PyPI. The checkpoint cache test confirmed only the original MiniLM and FLAN models. The managed network failure occurred before any modern checkpoint inference.

## E03, fusion, reranking and FLAN packing on the prepared Mac

Enter the project checkout. Use the existing Torch environment and shared cache. Change the cache path to a writable external volume if free space gets low. The downloader checks disk capacity and fetches one checkpoint at a time.

```sh
cd "/Users/lxdia/Documents/ChatGPT/FInal_YEAR_Project/tmp/neural-evidence-worktree"
ip_core="../../.research-runtime/venv/bin/python"
ip_hub="$(cd ../.. && pwd)/.research-runtime/huggingface/hub"
"$ip_core" -m research.evidence_v2.local_run qwen --download --hub "$ip_hub"
```

This runs E03 → E07 → E08 → E08F/E09. Each stage is a new process. A fresh checkout can register the pinned baseline tokenizer and model paths using the same downloader.

```sh
"$ip_core" -m research.evidence_v2.download --hub "$ip_hub" minilm flan
"$ip_core" -m research.evidence_v2.local_run baseline --hub "$ip_hub"
```

## E04, E05/E06 and E10

Install these profiles from a connected terminal using Python 3.12. The candidate packages were verified against their published releases. Installation and modern inference could not be tested in the managed executor. Keep the windows and applications using substantial RAM closed during local inference. E10 uses the publisher-pinned 4-bit MLX files on Apple Silicon and checks the published model weight hash.

```sh
ip_profiles="$PWD/.research-runtime/profiles"
mkdir -p "$ip_profiles"
for ip_profile in gemma bge mlx; do
  uv venv --python 3.12 "$ip_profiles/$ip_profile"
  uv pip install --python "$ip_profiles/$ip_profile/bin/python" \
    -r "research/evidence_v2/requirements-$ip_profile.txt" || break
done
"$ip_core" -m research.evidence_v2.local_run gemma --download --hub "$ip_hub" \
  --gemma-python "$ip_profiles/gemma/bin/python"
"$ip_core" -m research.evidence_v2.local_run bge --download --hub "$ip_hub" \
  --bge-python "$ip_profiles/bge/bin/python"
"$ip_core" -m research.evidence_v2.local_run generation --download --hub "$ip_hub" \
  --generation-python "$ip_profiles/mlx/bin/python"
```

If Hugging Face requires acceptance or authentication for Gemma, accept access on that Hugging Face account and authenticate in the connected terminal. Keep tokens out of the project. The fetcher checks the stored model weights before contacting the Hub. To run against already downloaded weights, omit *--download*. If the Mac cannot fit E10, use an authorized Apple Silicon host with more unified memory to retain the same MLX checkpoint and backend. Measurements on different hosts need separate hardware reporting.

## Visual evaluation

The draft is in [visual_draft.json](../research/evidence_v2/annotations/visual_draft.json). An independent reviewer should compare each question against the 82 images and their extracted text. Confirm a unique target page within the set and confirm that the discriminating clue is visual. Keep the real reviewer ID and a reason, set *visual_only* to true when verified, and omit ambiguous items. Pass a separate reviewed file. The code checks every image hash and requires an independent reviewer ID. E12 fuses the exact saved E11 and E12I rankings instead of encoding the pages again.

```sh
"$ip_core" -m research.evidence_v2.local_run visual --download --hub "$ip_hub" \
  --gemma-python "$ip_profiles/gemma/bin/python" \
  --visual-annotations research/evidence_v2/annotations/visual_reviewed.json
```

The prepared checkout already has the render manifest and image directory. On another machine, copy *outputs/pages* and *outputs/reports/page_images.json* and use *--page-images* and *--page-manifest* if they are stored elsewhere. The question-to-page file contains the exact image hashes.

## Validate and report from saved runs

```sh
"$ip_core" -m research.reporting.neural_audit q22 --out outputs-neural
"$ip_core" -m research.reporting.compare --out outputs-neural --baseline outputs
"$ip_core" -m research.reporting.neural_audit review-cards --out outputs-neural
```

The Q22 command checks matched question IDs and exact candidate membership and verifies the identical generator evidence. It returns status 2 when model stages are blocked. The human-review export opens only after E09 and E10 exist. Give the model-blind cards to an independent reviewer to mark answer correctness and citation support separately. Record a reason and score citation support only on present citations. Re-run the comparison with *--generation-reviews reviewed_file.json*. Human-reviewed denominators appear in CSV columns. The local deterministic verifier's coverage stays separate.

Known-anchor nDCG@5 uses binary relevance for all frozen chunks that contain the original annotated anchor at its labeled source page. Strict clause Hit@5 requires the full anchor-bearing clause inside a returned chunk, while parent clause Hit@5 permits expansion from a child. The modern dense and sparse traces include all 347 raw scores. A sparse result with zero overlap stays in the audit trace but is ineligible for retrieval. Replayed reranking, fusion and generation stage wall-clock times exclude upstream inference. Only an actually completed checkpoint run provides new neural evidence.
