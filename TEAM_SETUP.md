# Run the IP-SAKTI research experiments

## 1. Clone and verify the frozen inputs

Run these commands in macOS Terminal or an Ubuntu/Linux shell with Git and Python 3.12 available. On Ubuntu 24.04, `sudo apt install git python3.12 python3.12-venv` installs the required initial tools. On macOS with Homebrew, use `brew install python@3.12`.

```sh
git clone --single-branch --branch research/neural-evidence-retrieval https://github.com/rajstories/IP-SAKTI.git
cd IP-SAKTI
git branch --show-current
git rev-parse HEAD
python3.12 research/verify_team_checkout.py
python3.12 -m venv .venv-core
core="$PWD/.venv-core/bin/python"
"$core" -m pip install -r research/evidence_v2/requirements-core.txt
"$core" -m research.evidence_v2.download minilm flan
"$core" -m unittest discover -s research -p test_engine.py
"$core" -m unittest research.evidence_v2.test_neural_execution research.evidence_v2.test_pipeline
```

The clone contains the frozen normalised corpus, 347 indexed child passages and 40 benchmark questions. The index cache is rebuilt locally. Benchmark labels belong to the evaluator, which scores **after** inference. Pass only question text and retrieved sources into model inference. Keep the benchmark frozen. Raw PDFs are needed for source audit and the visual suite. PDF-only tests skip when the relevant file is absent.

The downloader uses the revisions in `research/evidence_v2/models.json` and `research/model-lock.json`. If the Hub requests access or login, complete it locally through Hugging Face and keep credentials outside the repo. Existing measured results used macOS CPU. Linux CPU is a separate environment and must report its own time and memory. Start one model process at a time on each laptop.

## 2. Rajat’s Qwen chain and integration

```sh
mkdir -p outputs-neural
"$core" -m research.evidence_v2.local_run qwen --download --out outputs-neural > outputs-neural/qwen.log 2>&1
"$core" -m research.reporting.neural_audit q22 --out outputs-neural
```

The suite executes E03, E07, E08, E08F and E09 in order. Check the log and manifests for `completed` before treating a stage as measured. E10 requires compatible Apple Silicon and the pinned 4-bit MLX conversion. Run the same checkout and place the completed E09 manifest and traces under the same output folder if using a different compatible Mac.

```sh
python3.12 -m venv .venv-mlx
mlx="$PWD/.venv-mlx/bin/python"
"$mlx" -m pip install -r research/evidence_v2/requirements-mlx.txt
"$core" -m research.evidence_v2.local_run generation --download --generation-python "$mlx" --out outputs-neural > outputs-neural/generation.log 2>&1
"$core" -m research.reporting.neural_audit q22 --out outputs-neural
"$core" -m research.reporting.neural_audit review-cards --out outputs-neural
```

Linux CPU users can run supported retrieval and FLAN profiles. Record E10 as pending if a compatible Apple Silicon machine or the pinned snapshot is unavailable. Keep the shared decoded E09 FLAN input and source spans fixed.

## 3. Sanchita’s text and sparse runs

```sh
mkdir -p outputs-neural
python3.12 -m venv .venv-gemma
gemma="$PWD/.venv-gemma/bin/python"
"$gemma" -m pip install -r research/evidence_v2/requirements-gemma.txt
"$core" -m research.evidence_v2.local_run gemma --download --gemma-python "$gemma" --out outputs-neural > outputs-neural/gemma.log 2>&1

python3.12 -m venv .venv-bge
bge="$PWD/.venv-bge/bin/python"
"$bge" -m pip install -r research/evidence_v2/requirements-bge.txt
"$core" -m research.evidence_v2.local_run bge --download --bge-python "$bge" --out outputs-neural > outputs-neural/bge.log 2>&1
```

These commands run E04 and E05/E06. If the Gemma adapter fails its output shape or checkpoint loading, keep the failure log and report the run as unevaluated. A fix requires recording the revised code and checking publisher-compatible pooling and projection before scoring.

## 4. Visual inputs and review

```sh
python3.12 research/verify_team_checkout.py --fetch-pdfs
# If an official site blocks downloads, obtain the exact source copies and use:
# python3.12 research/verify_team_checkout.py --import-pdfs /path/to/frozen-pdfs
"$core" -m research.evidence_v2.cli --out outputs audit
"$core" -m research.evidence_v2.cli --out outputs render
```

The five official URLs, filenames and full checksums come from `research/corpus-pages.json`. The importer prints the exact URL and expected hash on failure. A date-mismatched download cannot stand in for the frozen edition. The importer can use the matching Ayush guideline already bundled with the public prototype. If another official download fails, use an exact copy from the team archive via the local import command.

Have an independent reviewer compare each draft case at `research/evidence_v2/annotations/visual_draft.json` against the rendered pages and the extracted page text. Retain only unique, genuinely visual cases. In the reviewed copy set each retained case’s `review_status`, `reviewer_id`, `visual_only` and `review_note`. Verify each page image hash against the newly generated receipt before accepting its label. Review must be completed for the exact image set used in the run. Move the independently reviewed file into ignored `outputs/visual_reviewed.json`.

```sh
"$core" -m research.evidence_v2.local_run visual --download --gemma-python "$gemma" \
  --visual-annotations outputs/visual_reviewed.json \
  --page-manifest outputs/reports/page_images.json --page-images outputs/pages \
  --out outputs-neural > outputs-neural/visual.log 2>&1
```

## 5. Export and consolidate

```sh
"$core" -m research.reporting.compare --out outputs-neural
mkdir -p team-evidence
"$core" - <<'PY'
import tarfile
from pathlib import Path
root = Path("outputs-neural")
with tarfile.open("team-evidence/experiments.tar.gz", "w:gz") as archive:
    for item in [root / "runs", root / "reports", *root.glob("*.log")]:
        if item.exists():
            archive.add(item, arcname=item.name)
PY
```

Send the archive privately to Raj, with the reviewed label file when applicable. Raj combines the collected run folders by ID, regenerates comparison reports, and imports the merged folder into the report package. Keep alternate hardware runs in separate folders so their measured traces are preserved. For measured charts use `python -m research.reporting.figures --out outputs-neural` after a complete comparison with the frozen baseline runs.

Historical, already measured comparison and ablation tables are under `research/frozen-evidence/`. Their archived execution commit is `6f196d889bff08bae9284c19fde095da98a55fa1`. The new checkout’s Git commit will differ while the executable scorer remains identical to the later pinned research implementation.
