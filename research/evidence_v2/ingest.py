"""Byte audit, layout extraction, and source-linked PDF page rasterisation."""

import hashlib
import io
from contextlib import closing
from pathlib import Path

from pypdf import PdfReader


def sha256(blob):
    return hashlib.sha256(blob).hexdigest()


def pdf_bytes(document, raw_dir):
    path = Path(raw_dir) / f"{document['id']}.pdf"
    blob = path.read_bytes()
    if not blob.startswith(b"%PDF-") or sha256(blob) != document["sha256"]:
        raise ValueError(f"PDF bytes do not match the frozen registry: {document['id']}")
    return blob


def normalized(text):
    return " ".join((text or "").split())


def extract_pages(blob, *, mode="plain"):
    reader = PdfReader(io.BytesIO(blob), strict=False)
    records = []
    for index, page in enumerate(reader.pages, 1):
        try:
            content = page.extract_text(extraction_mode=mode) or ""
            records.append({"page": index, "text": content,
                            "status": "extracted" if content.strip() else "review_required"})
        except Exception as exc:
            records.append({"page": index, "text": "", "status": "review_required", "error": str(exc)})
    return records


def audit(documents, raw_dir):
    outcomes = []
    for document in documents:
        blob = pdf_bytes(document, raw_dir)
        raw_pages = extract_pages(blob)
        layout = extract_pages(blob, mode="layout")
        matches = [normalized(raw_pages[p["page"] - 1]["text"]) == p["text"] for p in document["content"]]
        outcomes.append({"document_id": document["id"], "source_url": document["finalUrl"],
                         "bytes": len(blob), "sha256": sha256(blob), "pdf_pages": len(raw_pages),
                         "frozen_pages": len(matches), "frozen_text_exact_matches": sum(matches),
                         "layout_extracted_pages": sum(p["status"] == "extracted" for p in layout),
                         "layout_review_pages": [p["page"] for p in layout if p["status"] != "extracted"]})
    return outcomes


def render_pages(documents, raw_dir, output, scale=1.5, targets=None, include_all=False):
    import pypdfium2 as pdfium

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for document in documents:
        blob = pdf_bytes(document, raw_dir)
        with pdfium.PdfDocument(blob) as pdf:
            candidates = extract_pages(blob) if include_all else document["content"]
            for frozen in candidates:
                number = frozen["page"]
                if targets is not None and (document["id"], number) not in targets:
                    continue
                with closing(pdf[number - 1]) as page:
                    bounds = [0, 0, page.get_width(), page.get_height()]
                    with closing(page.render(scale=scale)) as bitmap:
                        image = bitmap.to_pil()
                        name = f"{document['id']}-{document['sha256'][:12]}-p{number}.png"
                        path = output / name
                        image.save(path)
                        yield {"id": f"{document['id']}:p{number}", "document_id": document["id"],
                               "version": document["sha256"], "page": number,
                               "source_url": document["finalUrl"], "bounds_pdf_points": bounds,
                               "image_sha256": sha256(path.read_bytes()), "image": str(path),
                               "text": frozen["text"], "render_scale": scale,
                               "text_status": frozen.get("status", "frozen_extracted_text")}
