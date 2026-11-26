"""Run the preregistered experiments in separate, sequential subprocesses."""

import argparse
import subprocess
import sys
from pathlib import Path

CORE = ("E00", "E01", "E02")
TEXT = ("E03", "E04", "E05", "E06", "E07", "E08", "E08F", "E09", "E10")
PACKING = ("P00", "P01", "P02")
VISUAL = ("E11", "E12I", "E12")
PROFILES = {
    "smoke": (),
    "text": (*CORE, *TEXT, *PACKING),
    "multimodal": VISUAL,
    "full": (*CORE, *TEXT, *PACKING, *VISUAL, "E13", "E14"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, default="full")
    parser.add_argument("--out", type=Path, default=Path("outputs"))
    args = parser.parse_args()
    if args.profile == "smoke":
        return subprocess.run([sys.executable, "-m", "unittest", "research.evidence_v2.test_pipeline"], check=False).returncode
    statuses = [
        subprocess.run([sys.executable, "-m", "research.evidence_v2.cli", "--out", str(args.out),
                        "run", f"research/experiments/{experiment}.yaml"], check=False).returncode
        for experiment in PROFILES[args.profile]
    ]
    return int(any(status not in (0, 2) for status in statuses))


if __name__ == "__main__":
    raise SystemExit(main())
