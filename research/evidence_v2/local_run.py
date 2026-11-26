"""Execute pinned model experiments sequentially with separate Python environments."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from .download import ROOT

PROJECT = ROOT.parent
SUITES = {
    "baseline": (("core", (), ("E00", "E01", "E02")),),
    "qwen": (("core", ("qwen",), ("E03", "E07")), ("core", ("reranker",), ("E08", "E08F", "E09"))),
    "gemma": (("gemma", ("gemma",), ("E04",)),),
    "bge": (("bge", ("bge",), ("E05", "E06")),),
    "generation": (("generation", ("qwen35",), ("E10",)),),
    "visual": (("gemma", ("gemma",), ("E11", "E12I", "E12")),),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=(*SUITES, "all"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--hub", type=Path, default=PROJECT / ".research-runtime/huggingface/hub")
    parser.add_argument("--out", type=Path, default=PROJECT / "outputs-neural")
    parser.add_argument("--visual-annotations", type=Path)
    parser.add_argument("--page-manifest", type=Path, default=PROJECT / "outputs/reports/page_images.json")
    parser.add_argument("--page-images", type=Path, default=PROJECT / "outputs/pages")
    for environment in ("core", "gemma", "bge", "generation"):
        parser.add_argument(f"--{environment}-python", type=Path)
    args = parser.parse_args()
    hub = args.hub.resolve()
    out = args.out.resolve()
    environment = dict(os.environ, IP_SAKTI_HF_HUB=str(hub))
    environment.setdefault("HF_XET_CHUNK_CACHE_SIZE_BYTES", "0")
    environments = {name: str((getattr(args, f"{name}_python") or Path(sys.executable)).absolute())
                    for name in ("core", "gemma", "bge", "generation")}
    suites = ("baseline", "qwen", "gemma", "bge", "generation", "visual") if args.suite == "all" else (args.suite,)
    status = 0
    for suite in suites:
        for python_tag, weights, experiments in SUITES[suite]:
            interpreter = environments[python_tag]
            if args.download and weights and (suite != "visual" or args.visual_annotations is not None):
                downloaded = subprocess.run([interpreter, "-m", "research.evidence_v2.download",
                                             "--hub", str(hub), *weights], cwd=PROJECT, env=environment).returncode
                if downloaded:
                    status = max(status, downloaded)
            for experiment in experiments:
                command = [interpreter, "-m", "research.evidence_v2.cli", "--out", str(out), "run",
                           f"research/experiments/{experiment}.yaml"]
                if suite == "visual" and args.visual_annotations is not None:
                    command.extend(["--visual-annotations", str(args.visual_annotations.resolve()),
                                    "--page-manifest", str(args.page_manifest.resolve()),
                                    "--page-images", str(args.page_images.resolve())])
                result = subprocess.run(command, cwd=PROJECT, env=environment).returncode
                if result:
                    status = max(status, result if result > 0 else 1)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
