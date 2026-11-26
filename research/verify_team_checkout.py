"""Check the frozen research inputs and optionally import or verify exact PDF bytes."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
CORPUS = "3d9e238d051d134487855086b2dd2af4401792dc134a1fe34208113aed75f655"
BENCHMARK = "2e569511b4c21286042e5d68f6176b1f6ec6e4fbf991640452bd097bcbdead8f"
RUNS = [*(f"E{i:02}" for i in range(15)), "E08F", "E12I", "P00", "P01", "P02"]


def read(path):
    return json.loads(path.read_text())


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def verify():
    docs, benchmark = [read(ROOT / name) for name in ("corpus-pages.json", "benchmark.json")]
    if digest(docs) != CORPUS or digest(benchmark) != BENCHMARK:
        raise ValueError("The frozen corpus or benchmark has changed.")
    passages = read(ROOT.parent / "prototype/public/research/passages.json")
    editions = {d["id"]: d for d in docs}
    if len(passages) != 347 or len({p["id"] for p in passages}) != 347 or len(benchmark["cases"]) != 40:
        raise ValueError("Unexpected passage or benchmark inventory.")
    for passage in passages:
        doc = editions[passage["documentId"]]
        text = next(p["text"] for p in doc["content"] if p["page"] == passage["page"])
        if passage["documentHash"] != doc["sha256"] or passage["text"] not in text:
            raise ValueError(f"Passage provenance mismatch: {passage['id']}")
    for run in RUNS:
        if read(ROOT / "experiments" / f"{run}.yaml")["id"] != run:
            raise ValueError(f"Invalid configuration: {run}")
    for filename in ("models.json", "cli.py", "evidence.py", "generation.py", "neural.py", "local_run.py",
                     "test_pipeline.py", "test_neural_execution.py",
                     *(f"requirements-{profile}.txt" for profile in ("core", "gemma", "bge", "mlx"))):
        if not (ROOT / "evidence_v2" / filename).is_file():
            raise FileNotFoundError(filename)
    page_count = sum(len(doc["content"]) for doc in docs)
    print(f"Verified {len(docs)} PDF identities, {page_count} frozen extracted pages, 347 passages, 40 questions and {len(RUNS)} configurations.")
    return docs


def check_pdf(path, expected):
    if not path.is_file():
        return False
    data = path.read_bytes()
    return data.startswith(b"%PDF-") and hashlib.sha256(data).hexdigest() == expected


def stage_pdfs(docs, source=None, fetch=False):
    target = ROOT / "raw"
    target.mkdir(exist_ok=True)
    failures = []
    for doc in docs:
        name = f"{doc['id']}.pdf"
        path = target / name
        if check_pdf(path, doc["sha256"]):
            continue
        if path.exists():
            failures.append(f"{path} already exists with different bytes. Move it aside before retrying.")
            continue
        pending = target / f".{name}.download"
        try:
            if source:
                shutil.copyfile(source / name, pending)
            elif (bundled := ROOT.parent / "prototype/public/research/sources" / name).is_file():
                shutil.copyfile(bundled, pending)
            elif fetch:
                request = Request(doc["finalUrl"], headers={"User-Agent": "IP-SAKTI research source retrieval"})
                with urlopen(request, timeout=45) as response, pending.open("wb") as output:
                    shutil.copyfileobj(response, output)
            if not check_pdf(pending, doc["sha256"]):
                raise ValueError("Missing PDF or SHA-256 mismatch")
            pending.rename(path)
        except (OSError, ValueError) as exc:
            failures.append(f"{name}: {exc}\n  Official URL: {doc['finalUrl']}\n  Expected SHA-256: {doc['sha256']}")
        finally:
            pending.unlink(missing_ok=True)
    if failures:
        raise SystemExit("\n".join(failures))
    print(f"All {len(docs)} raw PDFs match the frozen edition hashes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--fetch-pdfs", action="store_true", help="Download from the frozen official URLs")
    inputs.add_argument("--import-pdfs", type=Path, help="Directory containing local PDFs named by source ID")
    args = parser.parse_args()
    documents = verify()
    if args.import_pdfs or args.fetch_pdfs:
        stage_pdfs(documents, source=args.import_pdfs, fetch=args.fetch_pdfs)
