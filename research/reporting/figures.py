"""Build editable SVG diagrams and measured plots, plus vector PDF and PNG previews."""

import argparse
import csv
import math
from contextlib import closing
from html import escape
from pathlib import Path

from .compare import PAIRS, run_rows

INK = "#17324d"
MUTED = "#4c6477"
BLUE = "#4578aa"
GREEN = "#117870"
GRAY = "#d5e0e7"
PALE = "#eef4f8"
WHITE = "#ffffff"
AMBER = "#9f5a12"
WIDTH = 1040


class Figure:
    def __init__(self, number, title, subtitle, height=400):
        self.height = height
        self.parts = []
        self.rect(0, 0, WIDTH, height, WHITE)
        self.text(46, 40, f"FIGURE {number}", 13, GREEN, True)
        self.text(46, 77, title, 30, INK, True)
        self.text(46, 106, subtitle, 15, MUTED)

    def text(self, x, y, value, size=16, color=INK, bold=False, align="start"):
        self.parts.append(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" fill="{color}" '
                          f'font-weight="{700 if bold else 400}">{escape(str(value))}</text>')

    def rect(self, x, y, w, h, fill=PALE, stroke="none", radius=0, dashed=False):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" '
                          f'stroke="{stroke}" stroke-width="1.4"{" stroke-dasharray=\"6 4\"" if dashed else ""}/>')

    def line(self, x, y, to_x, to_y, color=GRAY, width=1, arrow=False):
        self.parts.append(f'<line x1="{x}" y1="{y}" x2="{to_x}" y2="{to_y}" stroke="{color}" '
                          f'stroke-width="{width}"{" marker-end=\"url(#arrow)\"" if arrow else ""}/>')

    def circle(self, x, y, radius, color):
        self.parts.append(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{color}"/>')

    def box(self, x, y, w, title, body, color=BLUE, dashed=False):
        self.rect(x, y, w, 73, PALE if not dashed else WHITE, color, 7, dashed)
        self.text(x + 12, y + 24, title, 15, color, True)
        for i, line in enumerate(body):
            self.text(x + 12, y + 46 + 17 * i, line, 13, INK)

    def chain(self, y, nodes, color=BLUE, dashed=False):
        x0, gap = 46, 26
        width = (WIDTH - 2 * x0 - gap * (len(nodes) - 1)) / len(nodes)
        for i, (title, body) in enumerate(nodes):
            x = x0 + i * (width + gap)
            self.box(x, y, width, title, body, color, dashed)
            if i < len(nodes) - 1:
                self.line(x + width + 3, y + 37, x + width + gap - 4, y + 37, color, 1.5, True)

    def footer(self, detail):
        self.line(46, self.height - 43, WIDTH - 46, self.height - 43)
        self.text(46, self.height - 21, detail, 12, MUTED)

    def svg(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{self.height}" '
                f'viewBox="0 0 {WIDTH} {self.height}" font-family="DejaVu Sans, Arial, sans-serif">'
                '<defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" '
                f'orient="auto"><path d="M0 0L8 4L0 8Z" fill="{MUTED}"/></marker></defs>'
                + "".join(self.parts) + "</svg>")


def architecture():
    f = Figure("1", "Measured and experimental evidence paths",
               "Both executed paths search identical frozen child passages in the paired packing ablation.", 506)
    f.text(46, 144, "Frozen baseline", 16, BLUE, True)
    f.chain(154, [("PDF snapshot", ["5 PDFs · 82 indexed pages"]), ("Retrieval", ["BM25 · MiniLM · RRF"]),
                  ("Prefix context", ["First 120 tokens per hit"]), ("FLAN-T5-small", ["Raw answer and trace"])])
    f.text(46, 264, "Verified experimental path", 16, GREEN, True)
    f.chain(274, [("Same child hits", ["347 indexed passages"]), ("Parent clauses", ["Exact version and offsets"]),
                  ("Whole-clause FLAN", ["Tokenizer-counted budget"]), ("Citation screen", ["Answer or abstain"])], GREEN)
    f.chain(370, [("Neural candidates", ["Qwen · Gemma · BGE"]), ("Fixed-pool rerank", ["Qwen3 cross-encoder"]),
                  ("Page vectors", ["Gemma image tower"]), ("Generation candidate", ["Qwen3.5 4-bit"])], AMBER, True)
    f.footer("Dashed boxes are unmeasured candidates. Sources  research/engine.py, evidence_v2/ and EXPERIMENT_STATUS.csv")
    return f


def versions():
    f = Figure("2", "Versioned PDF ingestion and rollback",
               "Publication refers to an index pointer in a local fixture. Legal verification is tracked separately.", 405)
    f.chain(143, [("Permitted source", ["ETag / Last-Modified"]), ("Hash PDF bytes", ["Deduplicate by SHA-256"]),
                  ("Extract and diff", ["Layout and page hashes"]), ("Stage index", ["Validate candidate index"])])
    f.line(875, 219, 875, 267, GREEN, 1.5, True)
    f.box(748, 272, 244, "Valid → promote", ["Atomically replace active pointer"], GREEN)
    f.line(875, 242, 574, 242, AMBER, 1.4)
    f.line(574, 242, 574, 265, AMBER, 1.4, True)
    f.box(446, 272, 257, "Invalid → retain active", ["Keep old snapshot and version"], AMBER)
    f.line(398, 219, 398, 242, MUTED, 1.4)
    f.line(398, 242, 174, 242, MUTED, 1.4)
    f.line(174, 242, 174, 265, MUTED, 1.4, True)
    f.box(46, 272, 255, "Same hash → unchanged", ["Keep existing immutable bytes"], MUTED)
    f.footer("Sources  evidence_v2/updates.py, test_pipeline.py and source_audit.json")
    return f


def forensic(runs):
    before, after = [next(row for row in runs[exp]["traces"] if row["case_id"] == "Q22")
                     for exp in ("E02", "P02")]
    citation = after["verification"]["claim_evidence"][0]
    f = Figure("3", "Q22 · Form 11A versus Form 11",
               f"2025 amending instrument · physical PDF page {citation['page']} · {citation['section']}(2)", 431)
    f.text(46, 143, "Application clause contains Form 11A. Form 11 appears in the record-maintenance clause.", 16, INK, True)
    for y, row, label, color in ((171, before, "Original prefix", BLUE), (273, after, "Whole-clause", GREEN)):
        state = row["verification"]["status"]
        f.chain(y, [(label, [f"Gold child rank {row['metrics']['first_relevant_rank']}"]),
                    ("Model input", [f"{row['answer']['inputTokens']} tokens · clause "
                                     f"{'present' if row['metrics']['complete_clause_delivered'] else 'omitted'}"]),
                    ("FLAN output", [row["answer"]["text"]]), ("Citation screen", [state.capitalize()])], color)
    f.footer("Sources  E02 and P02 Q22 traces, AmendmentBD_Rules.pdf p. 4, frozen page offsets 520–720")
    return f


def result_plot(rows):
    f = Figure("4", "Complete clause delivery at a fixed token cap",
               "Forty frozen questions per method. Retrieval is identical within each pair.", 432)
    x, y, w = 224, 167, 720
    for tick in range(0, 101, 20):
        position = x + tick * w / 100
        f.line(position, y, position, 349)
        f.text(position, 370, f"{tick}%", 13, MUTED, align="middle")
    f.rect(224, 130, 14, 12, BLUE)
    f.text(246, 141, "Prefix", 14)
    f.rect(328, 130, 14, 12, GREEN)
    f.text(350, 141, "Whole clause", 14)
    for i, (before, after, label) in enumerate(PAIRS):
        top = y + i * 64
        f.text(46, top + 29, label, 17, INK, True)
        for j, (key, color) in enumerate(((before, BLUE), (after, GREEN))):
            row = rows[key]
            value = float(row["complete_clause_delivered"])
            yy = top + 6 + j * 22
            f.rect(x, yy, w * value, 16, color, radius=3)
            f.text(x + w * value + 8, yy + 13,
                   f"{float(row['complete_clause_delivered_sum']):.0f}/{row['complete_clause_delivered_n']}", 13, color, True)
    f.footer("Measured in decoded FLAN input, with a 512-token cap. Source  MODEL_COMPARISON.csv")
    return f


def paired_plot(contrasts):
    values = [r for r in contrasts if r["metric"] == "complete_clause_delivered"]
    f = Figure("5", "Paired change in complete clause delivery",
               "Point estimates and 95% percentile intervals over 10,000 paired resamples.", 377)
    start, width = 222, 686
    smallest = min([0.0, *(float(row["ci95_low"]) for row in values)])
    largest = max([0.2, *(float(row["ci95_high"]) for row in values)])
    lower, upper = math.floor(smallest * 5) * 20, math.ceil(largest * 5) * 20
    x = lambda value: start + (100 * float(value) - lower) / (upper - lower) * width
    for i in range(lower, upper + 1, 20):
        f.line(x(i / 100), 136, x(i / 100), 287, MUTED if i == 0 else GRAY)
        f.text(x(i / 100), 309, f"{i:+d}", 13, MUTED, align="middle")
    for index, row in enumerate(values):
        y = 162 + index * 48
        f.text(46, y + 5, row["comparison"], 17, INK, True)
        l, h, m = (x(row[key]) for key in ("ci95_low", "ci95_high", "delta"))
        f.line(l, y, h, y, GREEN, 3)
        f.line(l, y - 6, l, y + 6, GREEN, 2)
        f.line(h, y - 6, h, y + 6, GREEN, 2)
        f.circle(m, y, 6, INK)
        f.text(h + 11, y + 5, f"{float(row['delta'])*100:+.1f} pp", 14, GREEN, True)
    f.footer("Fixed cohort of 40 provisional labels. Unit  percentage points. Source  PAIRED_ABLATIONS.csv")
    return f


def efficiency(rows):
    f = Figure("6", "Latency and process memory on Apple M3",
               "One isolated CPU process per configuration. Query latency excludes setup and uses warmed FLAN.", 451)
    fields = [(210, 438, "Query latency (ms)"), (735, 235, "Peak RSS (MiB)")]
    keys = [key for before, after, _ in PAIRS for key in (before, after)]
    maximum_latency = max(float(rows[key]["total_ms_p95"]) for key in keys)
    rounded = max(200, (int(maximum_latency) // 200 + 1) * 200)
    peak_max = max(1000, max(float(rows[key]["peak_rss_mib"]) for key in keys))
    for (start, width, title), maximum in zip(fields, (rounded, peak_max)):
        f.text(start, 148, title, 16, INK, True)
        for i in range(5):
            x = start + i * width / 4
            f.line(x, 162, x, 367)
            f.text(x, 387, f"{i * maximum / 4:.0f}", 12, MUTED, align="middle")
    for index, key in enumerate(keys):
        row = rows[key]
        y = 179 + 33 * index
        color = GREEN if key.startswith("P") else BLUE
        name = dict((a, l) for a, _, l in PAIRS) | dict((b, l) for _, b, l in PAIRS)
        f.text(46, y + 4, f"{name[key]} · {'whole' if key.startswith('P') else 'prefix'}", 14, color, True)
        base, width, _ = fields[0]
        median, p95 = [base + float(row[field]) / rounded * width
                       for field in ("total_ms_p50", "total_ms_p95")]
        f.line(median, y, p95, y, color, 2)
        f.circle(median, y, 5, color)
        f.circle(p95, y, 3, color)
        base, width, _ = fields[1]
        x = base + float(row["peak_rss_mib"]) / peak_max * width
        f.circle(x, y, 5, color)
    f.footer("Latency marker size  ● p50, small dot p95. Process high-water RSS includes native allocations. Source  MODEL_COMPARISON.csv")
    return f


def retrieval_plot(rows):
    f = Figure("9", "Known-anchor retrieval quality",
               "Hit@5 and MRR@5 on the frozen benchmark. Each packing pair shares the same rankings.", 394)
    x, width = 214, 700
    for tick in range(0, 11, 2):
        position = x + tick * width / 10
        f.line(position, 151, position, 300)
        f.text(position, 322, f"{tick/10:.1f}", 13, MUTED, align="middle")
    f.text(214, 140, "●  Hit@5", 14, BLUE, True)
    f.text(325, 140, "●  MRR@5", 14, GREEN, True)
    for i, (before, _, label) in enumerate(PAIRS):
        row = rows[before]
        y = 180 + i * 48
        f.text(46, y + 5, label, 17, INK, True)
        hit, mrr = (x + width * float(row[key]) for key in ("hit5", "rr5"))
        f.line(mrr, y, hit, y, GRAY, 2)
        f.circle(hit, y, 6, BLUE)
        f.circle(mrr, y, 6, GREEN)
        f.text(hit + 12, y + 5, f"{float(row['hit5_sum']):.0f}/{row['hit5_n']}", 13, BLUE, True)
        f.text(mrr - 12, y + 5, f"{float(row['rr5']):.3f}", 13, GREEN, True, "end")
    f.footer("MRR summarizes the first matching rank. Source  MODEL_COMPARISON.csv and LEGACY_REPRODUCTION.json")
    return f


def neural():
    f = Figure("7", "Neural ranking and multimodal evidence",
               "Reference architecture for candidate adapters. Model inference remains unmeasured in this checkout.", 470)
    f.chain(145, [("Text bi-encoder", ["Query and text separately"]), ("Nearest neighbours", ["Normalized cosine scores"]),
                  ("Fixed candidate set", ["RRF lexical plus dense"]), ("Cross-encoder", ["Joint score per pair"])], AMBER, True)
    f.chain(249, [("Text query · PDF image", ["Separate encoder inputs"]), ("Gemma shared space", ["Text / image / fusion ranks"]),
                  ("Page provenance", ["PDF hash · page · bounds"]), ("Independent text span", ["Quote from verified extraction"])], AMBER, True)
    f.chain(341, [("Fixed evidence IDs", ["Selected by the FLAN packer"]), ("Transformer decoder", ["Text-only Qwen3.5 input"]),
                  ("Structured citations", ["Evidence reference or abstain"])], AMBER, True)
    f.footer("Sources  official cards in docs/04_model_cards_and_licenses.md and evidence_v2/neural.py")
    return f


def failure():
    f = Figure("8", "Failure stages and research gates",
               "A retrieved page, a delivered clause and a verified claim are distinct observations.", 382)
    f.chain(142, [("Extraction", ["Blank or unreadable page"]), ("Retrieval", ["Known anchor absent"]),
                  ("Packing", ["Clause omitted or altered"]), ("Generation", ["Wrong exact identifier"]),
                  ("Applicability", ["Unknown facts or version"])])
    f.chain(241, [("Clarification prototype", ["Source-linked cultivation fact"]), ("Bounded answer policy", ["Verify or abstain"]),
                  ("Graph research gate", ["Reviewed multi-hop gap needed"])], GREEN)
    f.footer("Sources  evidence_v2/evidence.py, live.py and docs/06_architecture_and_failure_analysis.md")
    return f


def export_figure(directory, name, figure, all_formats):
    svg = figure.svg()
    (directory / f"{name}.svg").write_text(svg)
    if not all_formats:
        return
    import pypdfium2 as pdfium
    from weasyprint import HTML

    pdf_path = directory / f"{name}.pdf"
    html = f"<style>@page{{size:{WIDTH}px {figure.height}px;margin:0}}body{{margin:0}}svg{{display:block}}</style>{svg}"
    HTML(string=html).write_pdf(pdf_path)
    with pdfium.PdfDocument(pdf_path) as pdf:
        with closing(pdf[0]) as page:
            with closing(page.render(scale=3.2)) as bitmap:
                bitmap.to_pil().save(directory / f"{name}.png", dpi=(300, 300))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("outputs"))
    parser.add_argument("--all-formats", action="store_true")
    args = parser.parse_args()
    directory = args.out / "figures"
    directory.mkdir(parents=True, exist_ok=True)
    with (args.out / "reports/MODEL_COMPARISON.csv").open() as stream:
        rows = {r["experiment"]: r for r in csv.DictReader(stream)}
    with (args.out / "reports/PAIRED_ABLATIONS.csv").open() as stream:
        contrasts = list(csv.DictReader(stream))
    plots = {
        "01-architecture": architecture(), "02-update": versions(), "03-q22": forensic(run_rows(args.out)),
        "04-delivery": result_plot(rows), "05-paired-effect": paired_plot(contrasts),
        "06-efficiency": efficiency(rows), "07-neural-multimodal": neural(), "08-failure-taxonomy": failure(),
        "09-known-anchor-retrieval": retrieval_plot(rows),
    }
    for name, figure in plots.items():
        export_figure(directory, name, figure, args.all_formats)


if __name__ == "__main__":
    main()
