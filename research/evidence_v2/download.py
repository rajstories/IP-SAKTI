"""Fetch only required files for the registered immutable model revisions."""

import argparse
import fnmatch
import json
import os
import shutil
import socket
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = json.loads(Path(__file__).with_name("models.json").read_text())
LEGACY = json.loads((ROOT / "model-lock.json").read_text())
MINILM = "sentence-transformers/all-MiniLM-L6-v2"
FLAN = "google/flan-t5-small"
REGISTRY.update(minilm={"id": MINILM, **LEGACY[MINILM]}, flan={"id": FLAN, **LEGACY[FLAN]})
COMMON = ("*.json", "*.model", "*.jinja", "*.txt")
WEIGHTS = ("*.safetensors",)
BGE_WEIGHTS = ("pytorch_model.bin", "sparse_linear.pt", "colbert_linear.pt")


def snapshot_location(hub, spec):
    return hub / ("models--" + spec["id"].replace("/", "--")) / "snapshots" / spec["revision"]


def cache_ready(path, key):
    weights = BGE_WEIGHTS if key == "bge" else tuple(p.name for p in path.glob("*.safetensors"))
    if not weights or not (path / "config.json").is_file() or any(not (path / name).is_file() for name in weights):
        return False
    for index in path.glob("*.safetensors.index.json"):
        if any(not (path / name).is_file() for name in json.loads(index.read_text())["weight_map"].values()):
            return False
    return True


def register_legacy(hub):
    target = ROOT.parent / ".research-runtime/model-paths.json"
    current = json.loads(target.read_text()) if target.is_file() else {}
    for key, model_id in (("minilm", MINILM), ("flan", FLAN)):
        spec = REGISTRY[key]
        existing = current.get(model_id, {})
        if existing.get("revision") == spec["revision"] and cache_ready(Path(existing["path"]), key):
            continue
        path = snapshot_location(hub, spec)
        if cache_ready(path, key):
            current[model_id] = {"path": str(path), "revision": spec["revision"]}
    if current:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps(current, indent=2) + "\n")
        temporary.replace(target)


def download(key, hub):
    spec = REGISTRY[key]
    destination = snapshot_location(hub, spec)
    if cache_ready(destination, key):
        print(f"{key}: cache hit at {destination}", flush=True)
        return True
    try:
        socket.getaddrinfo("huggingface.co", 443, type=socket.SOCK_STREAM)
    except OSError as error:
        print(f"{key}: Hugging Face DNS unavailable: {error}", flush=True)
        return False

    from huggingface_hub import HfApi, snapshot_download

    patterns = (*COMMON, *(BGE_WEIGHTS if key == "bge" else WEIGHTS))
    info = HfApi().model_info(spec["id"], revision=spec["revision"], files_metadata=True, timeout=20)
    if info.sha != spec["revision"]:
        raise ValueError(f"Hub resolved an unexpected revision for {key}")
    files = [file for file in info.siblings if any(fnmatch.fnmatch(file.rfilename, pattern) for pattern in patterns)]
    if not files or not any(file.rfilename in BGE_WEIGHTS or file.rfilename.endswith(".safetensors") for file in files):
        raise ValueError(f"No selected checkpoint weights for {key}")
    needed = sum(file.size or 0 for file in files if not (destination / file.rfilename).is_file())
    hub.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(hub).free
    if free < needed + 1024 ** 3:
        raise OSError(f"{key}: {needed / 1024**3:.2f} GiB of model files, {free / 1024**3:.2f} GiB free; use a larger cache volume")
    print(f"{key}: requesting {spec['id']}@{spec['revision']} ({needed / 1024**3:.2f} GiB missing)", flush=True)
    snapshot = Path(snapshot_download(spec["id"], revision=spec["revision"], cache_dir=hub,
                                      allow_patterns=[file.rfilename for file in files], max_workers=1))
    if snapshot.resolve() != destination.resolve() or not cache_ready(snapshot, key):
        raise ValueError(f"Incomplete pinned snapshot for {key}")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keys", nargs="+", choices=tuple(REGISTRY))
    parser.add_argument("--hub", type=Path, default=ROOT.parent / ".research-runtime/huggingface/hub")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    hub = args.hub.resolve()
    result = True
    for key in args.keys:
        spec = REGISTRY[key]
        try:
            if args.check:
                path = snapshot_location(hub, spec)
                available = cache_ready(path, key)
                print(f"{key}: {'cached' if available else 'missing'} {spec['id']}@{spec['revision']}", flush=True)
            else:
                available = download(key, hub)
        except Exception as error:
            print(f"{key}: {type(error).__name__}: {error}", flush=True)
            available = False
        result &= available
    if not args.check and any(key in ("minilm", "flan") for key in args.keys):
        register_legacy(hub)
    return 0 if result else 2


if __name__ == "__main__":
    raise SystemExit(main())
