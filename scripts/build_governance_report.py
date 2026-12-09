"""Build the Data & AI Governance report outputs (DOCX and PDF) and its figures.

The Markdown file is the version-controlled source. This script:

1. Reads the figures' data from the governance documents and the evaluation results, so the
   charts follow the sources instead of hand-typed numbers.
2. Renders charts (matplotlib) into the report's ``assets/`` folder.
3. Renders each Mermaid block with mermaid-cli (same tool as ``scripts/render_mermaid.py``).
4. Writes DOCX (python-docx) and PDF (reportlab) next to the Markdown file.

Usage:
    python scripts/build_governance_report.py [--chrome PATH] [--skip-mermaid]

``--chrome`` points mermaid-cli at a local Chromium-based browser (for example Microsoft Edge).
Without it, mermaid-cli uses its own browser. ``--skip-mermaid`` keeps the source-code blocks as
text in the DOCX and PDF, which is only for quick local checks.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from docx import Document  # noqa: E402
from docx.enum.table import WD_TABLE_ALIGNMENT  # noqa: E402
from docx.shared import Cm, Pt, RGBColor  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.platypus import (  # noqa: E402
    Image,
    KeepTogether,
    ListFlowable,
    ListItem,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
GOV = ROOT / "docs" / "09_security_and_governance"
REPORT_DIR = GOV / "data-ai-governance"
REPORT_MD = REPORT_DIR / "DATA_AI_GOVERNANCE_REPORT.md"
ASSETS = REPORT_DIR / "assets"
RISK_REGISTER = GOV / "AI_RISK_REGISTER.md"
CONTROL_EVIDENCE = GOV / "AI_CONTROL_EVIDENCE.md"
EVAL_RESULTS = ROOT / "eval" / "results" / "planning_control_latest.json"
FONT_REGULAR = Path("C:/Windows/Fonts/arial.ttf")
FONT_BOLD = Path("C:/Windows/Fonts/arialbd.ttf")
MERMAID_BLOCK = re.compile(r"^```mermaid\n(.*?)^```", re.S | re.M)
LEVELS = {"Thấp": 0, "TB": 1, "Cao": 2}


# ---- data from the sources -------------------------------------------------------------------


def read_risks() -> list[dict[str, object]]:
    """Rows of the register table: ID, likelihood, impact, residual, owner, review status."""
    rows = []
    for line in RISK_REGISTER.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 7 and re.fullmatch(r"R-\d{2}", cells[0]) and cells[2] in LEVELS:
            rows.append(
                {
                    "id": cells[0],
                    "likelihood": LEVELS[cells[2]],
                    "impact": LEVELS[cells[3]],
                    "residual": cells[4],
                    "owner": cells[5],
                    "status": cells[6],
                }
            )
    if len(rows) != 14:
        raise SystemExit(f"expected 14 risks in the register, found {len(rows)}")
    return rows


def classify_control(status_text: str) -> str:
    if "Kế hoạch" in status_text:
        return "Chưa triển khai"
    if "Đã xác minh" in status_text and (
        "Xác minh một phần" in status_text or "chưa chạy" in status_text
    ):
        return "Đã xác minh một phần (mixed)"
    if "Xác minh một phần" in status_text:
        return "Một phần"
    if "Đã xác minh" in status_text:
        return "Đã xác minh"
    raise SystemExit(f"unrecognised control status: {status_text!r}")


def read_controls() -> dict[str, str]:
    result = {}
    for line in CONTROL_EVIDENCE.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\|\s*\*\*(C-\d{2})\*\*", line)
        if match:
            status = line.strip().strip("|").split("|")[-1]
            result[match.group(1)] = classify_control(status)
    if len(result) != 17:
        raise SystemExit(f"expected 17 controls, found {len(result)}")
    return result


def read_eval() -> dict[str, object]:
    return json.loads(EVAL_RESULTS.read_text(encoding="utf-8"))


def read_maturity(markdown: str) -> list[tuple[str, int]]:
    section = markdown.split("### 10.2", 1)[1].split("## 11.", 1)[0]
    rows = []
    for line in section.splitlines():
        match = re.match(r"^\|\s*([^|]+?)\s*\|\s*(\d)\s*\|", line)
        if match and match.group(1) != "Lĩnh vực":
            rows.append((match.group(1), int(match.group(2))))
    return rows


# ---- charts ----------------------------------------------------------------------------------


def chart_risk_heatmap(risks: list[dict[str, object]], out: Path) -> None:
    labels = ["Thấp", "TB", "Cao"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.4))
    for axis, mode in zip(axes, ("inherent", "residual"), strict=True):
        grid = [[[] for _ in range(3)] for _ in range(3)]
        for risk in risks:
            if mode == "inherent":
                x, y = int(risk["impact"]), int(risk["likelihood"])
            else:
                x, y = LEVELS[str(risk["residual"])], int(risk["impact"])
            grid[y][x].append(str(risk["id"]).replace("R-", ""))
        score = [[y * 3 + x + 1 for x in range(3)] for y in range(3)]
        axis.imshow(score, cmap="YlOrRd", vmin=1, vmax=9, origin="lower")
        for y in range(3):
            for x in range(3):
                axis.text(x, y, "\n".join(grid[y][x]), ha="center", va="center", fontsize=8)
        axis.set_xticks(range(3), labels)
        axis.set_yticks(range(3), labels)
        if mode == "inherent":
            axis.set_xlabel("Tác động")
            axis.set_ylabel("Khả năng xảy ra")
            title = "Trước kiểm soát (khả năng × tác động)"
        else:
            axis.set_xlabel("Mức còn lại sau kiểm soát")
            axis.set_ylabel("Tác động")
            title = "Sau kiểm soát (mức còn lại × tác động)"
        axis.set_title(title, fontsize=10)
    fig.suptitle("Bản đồ nhiệt rủi ro AI (số = mã rủi ro: 02 là R-02)", fontsize=10)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def chart_eval(results: dict[str, object], out: Path) -> None:
    categories = results["measured"]["by_category"]  # type: ignore[index]
    names = list(categories)
    total = [categories[n]["total"] for n in names]  # type: ignore[index]
    passed = [categories[n]["passed"] for n in names]  # type: ignore[index]
    fig, axis = plt.subplots(figsize=(9, 4.2))
    positions = range(len(names))
    axis.barh(
        [p + 0.2 for p in positions], total, height=0.4, color="#cfd8dc", label="Tổng kịch bản"
    )
    axis.barh([p - 0.2 for p in positions], passed, height=0.4, color="#2e7d32", label="Đạt")
    axis.set_yticks(list(positions), names, fontsize=8)
    axis.invert_yaxis()
    axis.set_xlabel("Số kịch bản")
    axis.set_title("Kiểm soát xác định: đạt theo nhóm (61/61, mô hình giả lập)", fontsize=10)
    axis.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def chart_control_status(controls: dict[str, str], out: Path) -> None:
    order = ["Đã xác minh", "Đã xác minh một phần (mixed)", "Một phần", "Chưa triển khai"]
    counts = [sum(1 for v in controls.values() if v == k) for k in order]
    colors_ = ["#2e7d32", "#9ccc65", "#fbc02d", "#9e9e9e"]
    fig, axis = plt.subplots(figsize=(8, 3.2))
    bars = axis.barh(order, counts, color=colors_)
    for bar, count in zip(bars, counts, strict=True):
        axis.text(
            bar.get_width() + 0.1, bar.get_y() + bar.get_height() / 2, str(count), va="center"
        )
    axis.invert_yaxis()
    axis.set_xlabel("Số kiểm soát (tổng 17)")
    axis.set_title("Trạng thái kiểm soát AI theo bằng chứng", fontsize=10)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def chart_maturity(rows: list[tuple[str, int]], out: Path) -> None:
    names = [r[0] for r in rows]
    scores = [r[1] for r in rows]
    fig, axis = plt.subplots(figsize=(9, 4.6))
    bars = axis.barh(names, scores, color="#1565c0")
    for bar, score in zip(bars, scores, strict=True):
        axis.text(score + 0.05, bar.get_y() + bar.get_height() / 2, str(score), va="center")
    axis.set_xlim(0, 5)
    axis.set_xticks(range(0, 6))
    axis.invert_yaxis()
    axis.set_xlabel("Mức trưởng thành (1–5, tự đánh giá theo tiêu chí mục 10.1)")
    axis.set_title("Mức trưởng thành theo lĩnh vực", fontsize=10)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


# ---- Mermaid ---------------------------------------------------------------------------------


def render_mermaid(blocks: list[str], out_dir: Path, chrome: Path | None) -> list[Path | None]:
    mmdc = shutil.which("mmdc")
    npx = shutil.which("npx")
    if mmdc is None and npx is None:
        raise SystemExit(
            "mermaid-cli not found: install @mermaid-js/mermaid-cli or use --skip-mermaid"
        )
    config = out_dir / "puppeteer.json"
    puppeteer = {"args": ["--no-sandbox"]}
    if chrome is not None:
        puppeteer["executablePath"] = str(chrome)
    config.write_text(json.dumps(puppeteer), encoding="utf-8")
    base = [mmdc] if mmdc else [npx, "-y", "@mermaid-js/mermaid-cli"]
    images: list[Path | None] = []
    for index, code in enumerate(blocks, 1):
        src = out_dir / f"diagram_{index}.mmd"
        dst = out_dir / f"diagram_{index}.png"
        src.write_text(code, encoding="utf-8")
        cmd = [*base, "-p", str(config), "-i", str(src), "-o", str(dst), "-b", "white", "-s", "2"]
        subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            timeout=300,
            env={**os.environ, "PUPPETEER_SKIP_DOWNLOAD": "1"},
        )
        images.append(dst)
    return images


# ---- Markdown reader -------------------------------------------------------------------------


def strip_inline(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    return text.replace("<br/>", " / ")


def parse_markdown(markdown: str) -> list[tuple[str, object]]:
    """A small reader for the subset used in the report: headings, paragraphs, bullets, tables,
    images, quotes and code blocks. Mermaid blocks are returned as ('mermaid', code)."""
    blocks: list[tuple[str, object]] = []
    lines = markdown.splitlines()
    i = 0
    paragraph: list[str] = []

    def flush() -> None:
        if paragraph:
            blocks.append(("p", " ".join(paragraph).strip()))
            paragraph.clear()

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            flush()
            kind = line[3:].strip()
            body = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                body.append(lines[i])
                i += 1
            blocks.append(("mermaid" if kind == "mermaid" else "code", "\n".join(body) + "\n"))
        elif line.startswith("#"):
            flush()
            level = len(line) - len(line.lstrip("#"))
            blocks.append((f"h{level}", line[level:].strip()))
        elif line.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            blocks.append(("table", rows))
            continue
        elif line.startswith(">"):
            flush()
            blocks.append(("quote", line.lstrip("> ").strip()))
        elif re.match(r"^!\[(.*?)\]\((.*?)\)", line):
            flush()
            match = re.match(r"^!\[(.*?)\]\((.*?)\)", line)
            blocks.append(("image", (match.group(1), match.group(2))))  # type: ignore[union-attr]
        elif line.startswith("- "):
            flush()
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(lines[i][2:].strip())
                i += 1
            blocks.append(("bullets", items))
            continue
        elif not line.strip():
            flush()
        else:
            paragraph.append(line.strip())
        i += 1
    flush()
    return blocks


# ---- DOCX ------------------------------------------------------------------------------------


def build_docx(blocks: list[tuple[str, object]], out: Path, images: dict[int, Path]) -> None:
    doc = Document()
    doc.core_properties.author = "Smart Home Future"
    doc.core_properties.title = "Báo cáo Quản trị Dữ liệu và AI — Smart Home Future"
    doc.core_properties.last_modified_by = "Smart Home Future"
    section = doc.sections[0]
    section.left_margin = section.right_margin = Cm(2)
    doc.styles["Normal"].font.name = "Arial"
    doc.styles["Normal"].font.size = Pt(10)
    mermaid_index = 0
    for kind, payload in blocks:
        if kind.startswith("h"):
            level = min(int(kind[1]), 3)
            doc.add_heading(strip_inline(str(payload)), level=level)
        elif kind == "p":
            doc.add_paragraph(strip_inline(str(payload)))
        elif kind == "quote":
            paragraph = doc.add_paragraph()
            run = paragraph.add_run(strip_inline(str(payload)))
            run.italic = True
        elif kind == "bullets":
            for item in payload:  # type: ignore[union-attr]
                doc.add_paragraph(strip_inline(item), style="List Bullet")
        elif kind == "table":
            rows = payload  # type: ignore[assignment]
            width = max(len(r) for r in rows)
            table = doc.add_table(rows=len(rows), cols=width)
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            for r, row in enumerate(rows):
                for c in range(width):
                    cell = table.cell(r, c)
                    cell.text = strip_inline(row[c]) if c < len(row) else ""
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            run.font.size = Pt(8)
                            if r == 0:
                                run.bold = True
                                run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                    if r == 0:
                        shade(cell, "1F4E79")
            doc.add_paragraph()
        elif kind == "image":
            alt, target = payload  # type: ignore[misc]
            path = (REPORT_DIR / target).resolve()
            doc.add_picture(str(path), width=Cm(15))
            caption = doc.add_paragraph(strip_inline(alt))
            caption.runs[0].italic = True
        elif kind == "mermaid":
            mermaid_index += 1
            path = images.get(mermaid_index)
            if path is not None:
                doc.add_picture(str(path), width=Cm(16))
            else:
                doc.add_paragraph(str(payload).strip())
        elif kind == "code":
            paragraph = doc.add_paragraph()
            run = paragraph.add_run(str(payload))
            run.font.name = "Consolas"
            run.font.size = Pt(8)
    doc.save(out)


def shade(cell, hex_fill: str) -> None:  # type: ignore[no-untyped-def]
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    props = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    props.append(shd)


# ---- PDF -------------------------------------------------------------------------------------


def build_pdf(blocks: list[tuple[str, object]], out: Path, images: dict[int, Path]) -> None:
    pdfmetrics.registerFont(TTFont("Arial", str(FONT_REGULAR)))
    pdfmetrics.registerFont(TTFont("Arial-Bold", str(FONT_BOLD)))
    from reportlab.lib.fonts import addMapping

    addMapping("Arial", 0, 0, "Arial")
    addMapping("Arial", 1, 0, "Arial-Bold")
    addMapping("Arial", 0, 1, "Arial")
    addMapping("Arial", 1, 1, "Arial-Bold")
    base = ParagraphStyle("base", fontName="Arial", fontSize=9.5, leading=13, spaceAfter=5)
    small = ParagraphStyle("small", parent=base, fontSize=7.4, leading=9.2, spaceAfter=0)
    head_styles = {
        1: ParagraphStyle(
            "h1",
            parent=base,
            fontName="Arial-Bold",
            fontSize=16,
            leading=20,
            spaceBefore=10,
            spaceAfter=8,
            textColor=colors.HexColor("#1F4E79"),
        ),
        2: ParagraphStyle(
            "h2",
            parent=base,
            fontName="Arial-Bold",
            fontSize=12.5,
            leading=16,
            spaceBefore=12,
            spaceAfter=6,
            textColor=colors.HexColor("#1F4E79"),
        ),
        3: ParagraphStyle(
            "h3",
            parent=base,
            fontName="Arial-Bold",
            fontSize=10.5,
            leading=14,
            spaceBefore=8,
            spaceAfter=4,
        ),
    }
    quote = ParagraphStyle(
        "quote",
        parent=base,
        leftIndent=10,
        textColor=colors.HexColor("#37474f"),
        backColor=colors.HexColor("#f1f5f9"),
        borderPadding=5,
    )
    story: list = []
    mermaid_index = 0
    width = A4[0] - 3.6 * cm
    for kind, payload in blocks:
        if kind.startswith("h"):
            level = min(int(kind[1]), 3)
            story.append(Paragraph(esc(strip_inline(str(payload))), head_styles[level]))
        elif kind == "p":
            story.append(Paragraph(esc(strip_inline(str(payload))), base))
        elif kind == "quote":
            story.append(Paragraph(esc(strip_inline(str(payload))), quote))
        elif kind == "bullets":
            items = [
                ListItem(Paragraph(esc(strip_inline(i)), base), leftIndent=12) for i in payload
            ]  # type: ignore[union-attr]
            story.append(ListFlowable(items, bulletType="bullet", leftIndent=12, start="•"))
        elif kind == "table":
            rows = payload  # type: ignore[assignment]
            ncol = max(len(r) for r in rows)
            data = []
            for r, row in enumerate(rows):
                style = (
                    ParagraphStyle(
                        "th", parent=small, fontName="Arial-Bold", textColor=colors.white
                    )
                    if r == 0
                    else small
                )
                data.append(
                    [
                        Paragraph(esc(strip_inline(row[c])) if c < len(row) else "", style)
                        for c in range(ncol)
                    ]
                )
            table = Table(data, colWidths=[width / ncol] * ncol, repeatRows=1)
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
                        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#90a4ae")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        (
                            "ROWBACKGROUNDS",
                            (0, 1),
                            (-1, -1),
                            [colors.white, colors.HexColor("#f5f8fb")],
                        ),
                        ("LEFTPADDING", (0, 0), (-1, -1), 3),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                    ]
                )
            )
            story.extend([table, Spacer(1, 8)])
        elif kind == "image":
            alt, target = payload  # type: ignore[misc]
            path = (REPORT_DIR / target).resolve()
            story.append(scaled_image(path, width))
            story.append(Paragraph(f"<i>{esc(strip_inline(alt))}</i>", small))
            story.append(Spacer(1, 8))
        elif kind == "mermaid":
            mermaid_index += 1
            path = images.get(mermaid_index)
            if path is not None:
                story.append(KeepTogether([scaled_image(path, width * 0.95)]))
            else:
                story.append(Preformatted(str(payload), small))
            story.append(Spacer(1, 6))
        elif kind == "code":
            story.append(Preformatted(str(payload), small))
    doc = SimpleDocTemplate(
        str(out),
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
        title="Báo cáo Quản trị Dữ liệu và AI — Smart Home Future",
        author="Smart Home Future",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def scaled_image(path: Path, max_width: float, max_height: float = 620) -> Image:
    from reportlab.lib.utils import ImageReader

    reader = ImageReader(str(path))
    w, h = reader.getSize()
    scale = min(1.0, max_width / w, max_height / h)
    return Image(str(path), width=w * scale, height=h * scale)


def footer(canvas, doc) -> None:  # type: ignore[no-untyped-def]
    canvas.saveState()
    canvas.setFont("Arial", 7.5)
    canvas.setFillColor(colors.HexColor("#607d8b"))
    canvas.drawString(
        1.8 * cm,
        0.9 * cm,
        "Smart Home Future — Báo cáo Quản trị Dữ liệu và AI · v1.0 · 2026-12-09 · nội bộ",
    )
    canvas.drawRightString(A4[0] - 1.8 * cm, 0.9 * cm, f"Trang {doc.page}")
    canvas.restoreState()


# ---- main ------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--chrome", type=Path, default=None, help="Path to a local Chromium-based browser"
    )
    parser.add_argument("--skip-mermaid", action="store_true")
    args = parser.parse_args(argv)

    ASSETS.mkdir(parents=True, exist_ok=True)
    markdown = REPORT_MD.read_text(encoding="utf-8")
    risks = read_risks()
    controls = read_controls()
    results = read_eval()
    maturity = read_maturity(markdown)

    chart_risk_heatmap(risks, ASSETS / "risk_heatmap.png")
    chart_eval(results, ASSETS / "eval_by_category.png")
    chart_control_status(controls, ASSETS / "control_status.png")
    chart_maturity(maturity, ASSETS / "maturity.png")

    blocks = parse_markdown(markdown)
    mermaid_codes = [str(p) for k, p in blocks if k == "mermaid"]
    images: dict[int, Path] = {}
    if not args.skip_mermaid:
        with tempfile.TemporaryDirectory(prefix="gov-mermaid-") as tmp:
            rendered = render_mermaid(mermaid_codes, Path(tmp), args.chrome)
            for index, path in enumerate(rendered, 1):
                if path is None:
                    continue
                kept = Path(tempfile.gettempdir()) / f"gov_diagram_{index}.png"
                shutil.copyfile(path, kept)
                images[index] = kept

    docx_path = REPORT_DIR / "DATA_AI_GOVERNANCE_REPORT.docx"
    pdf_path = REPORT_DIR / "DATA_AI_GOVERNANCE_REPORT.pdf"
    build_docx(blocks, docx_path, images)
    build_pdf(blocks, pdf_path, images)
    print(f"risks={len(risks)} controls={len(controls)} maturity_rows={len(maturity)}")
    print(f"wrote {docx_path.name}, {pdf_path.name}, {len(images)} diagrams")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
