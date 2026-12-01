"""Build the project-report PDF, results figure, and eight-slide presentation."""

from __future__ import annotations

import html
import hashlib
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from demo.results_data import (  # noqa: E402
    CASES,
    CANDIDATE_CROSSING_SECONDS,
    RESULTS,
    WARNING_COUNTS,
)

REPORT_MD = ROOT / "report" / "final_report.md"
REPORT_PDF = ROOT / "report" / "final_report_revised.pdf"
ECE_STYLE_REPORT_PDF = ROOT / "report" / "LLM-Assisted Battery Cell Balancing Controllers.pdf"
FIGURE = ROOT / "report" / "figures" / "results_comparison.png"
ECE_COVER_LOGO = ROOT / "report" / "figures" / "oakland_logo.png"
PRESENTATION = ROOT / "presentation" / "battery_balancing_pilot.pptx"
THEME_SOURCE = ROOT / "presentation" / "oakland_theme_source.pptx"
THEMED_PRESENTATION = ROOT / "presentation" / "LLM-Assisted Battery Cell Balancing Controllers.pptx"

NAVY = RGBColor(8, 24, 39)
CARD = RGBColor(17, 40, 58)
CYAN = RGBColor(46, 209, 201)
ORANGE = RGBColor(246, 171, 90)
WHITE = RGBColor(245, 248, 250)
MUTED = RGBColor(177, 195, 207)
INK = colors.HexColor("#14283A")
REPORT_CYAN = colors.HexColor("#168F91")


def build_figure() -> None:
    FIGURE.parent.mkdir(parents=True, exist_ok=True)
    colors_by_name = {"candidate": "#168F91", "NNLS": "#F0A24D"}
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
    x = list(range(len(CASES)))
    width = 0.34
    for ax, (metric, series) in zip(axes, RESULTS.items()):
        for offset, (name, values) in enumerate(series.items()):
            positions = [item + (offset - 0.5) * width for item in x]
            bars = ax.bar(
                positions,
                values,
                width,
                label=name,
                color=colors_by_name[name],
                zorder=3,
            )
            ax.bar_label(bars, fmt="%.4g", padding=3, fontsize=8)
        ax.set_title(metric, fontsize=10, weight="bold", color="#14283A")
        ax.set_xticks(x, CASES)
        ax.grid(axis="y", alpha=0.25, zorder=0)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=8)
    axes[0].set_ylabel("Summary value (scaling unverified)", fontsize=8)
    axes[1].set_ylabel("Summary value (not energy loss)", fontsize=8)
    axes[1].legend(frameon=False, fontsize=8)
    fig.suptitle("Reported values from two held-out simulations", weight="bold")
    fig.text(
        0.5,
        -0.035,
        "Raw run records are absent; evaluator stores SOC differences as fractions.",
        ha="center",
        fontsize=8,
    )
    fig.savefig(FIGURE, dpi=190, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _markup(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`(.+?)`", r'<font name="Courier">\1</font>', text)
    text = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", text)
    text = re.sub(
        r"(https?://[^\s]+)",
        r'<link href="\1" color="#168F91">\1</link>',
        text,
    )
    return text


def _table_rows(lines: list[str]) -> list[list[str]]:
    rows = []
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            continue
        rows.append(cells)
    return rows


def build_pdf(*, ece_style: bool = False) -> None:
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            "ReportTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=27,
            textColor=INK,
            alignment=TA_LEFT,
            spaceAfter=8,
        )
    )
    styles.add(
        ParagraphStyle(
            "ReportH1",
            parent=styles["Heading1"],
            fontSize=15,
            leading=19,
            textColor=REPORT_CYAN,
            spaceBefore=13,
            spaceAfter=7,
            keepWithNext=True,
        )
    )
    styles.add(
        ParagraphStyle(
            "ReportH2",
            parent=styles["Heading2"],
            fontSize=11,
            leading=14,
            textColor=INK,
            spaceBefore=8,
            spaceAfter=4,
            keepWithNext=True,
        )
    )
    styles.add(
        ParagraphStyle(
            "ReportBody",
            parent=styles["BodyText"],
            fontSize=9.3,
            leading=13.2,
            textColor=INK,
            alignment=TA_LEFT,
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            "ReportBullet",
            parent=styles["ReportBody"],
            leftIndent=13,
            firstLineIndent=-9,
            bulletIndent=1,
        )
    )
    styles.add(
        ParagraphStyle(
            "TableCell",
            parent=styles["ReportBody"],
            fontSize=7.1,
            leading=9,
            spaceAfter=0,
        )
    )
    styles.add(
        ParagraphStyle(
            "TableHeader",
            parent=styles["TableCell"],
            fontName="Helvetica-Bold",
            textColor=colors.white,
        )
    )
    styles.add(
        ParagraphStyle(
            "Meta",
            parent=styles["ReportBody"],
            textColor=colors.HexColor("#526879"),
            fontSize=9,
            leading=12,
            spaceAfter=3,
        )
    )
    styles.add(
        ParagraphStyle(
            "Reference",
            parent=styles["ReportBody"],
            fontSize=8.3,
            leading=11,
            leftIndent=13,
            firstLineIndent=-13,
            spaceAfter=7,
        )
    )

    if ece_style:
        for name in ("ReportTitle", "ReportH1", "ReportH2", "ReportBody",
                     "ReportBullet", "TableCell", "TableHeader", "Meta", "Reference"):
            styles[name].textColor = colors.black
        styles["ReportBody"].fontSize = 10.5
        styles["ReportBody"].leading = 15
        styles["ReportH1"].fontSize = 14
        styles["ReportH1"].leading = 18
        styles.add(ParagraphStyle(
            "Cover", parent=styles["ReportBody"], alignment=TA_CENTER,
            fontName="Helvetica-Bold", fontSize=19, leading=25, spaceAfter=22,
        ))
        styles.add(ParagraphStyle(
            "CoverMeta", parent=styles["ReportBody"], alignment=TA_CENTER,
            fontSize=12, leading=20, spaceAfter=10,
        ))

    class ReportDocument(SimpleDocTemplate):
        def afterFlowable(self, flowable):
            if ece_style and isinstance(flowable, Paragraph):
                levels = {"ReportH1": 0, "ReportH2": 1}
                if flowable.style.name in levels:
                    title = flowable.getPlainText()
                    key = "section-" + hashlib.sha256(title.encode("utf-8")).hexdigest()
                    self.canv.bookmarkPage(key)
                    self.notify("TOCEntry", (levels[flowable.style.name], title, self.page, key))

    doc = ReportDocument(
        str(ECE_STYLE_REPORT_PDF if ece_style else REPORT_PDF),
        pagesize=A4 if ece_style else letter,
        rightMargin=(0.75 if ece_style else 0.68) * inch,
        leftMargin=(0.75 if ece_style else 0.68) * inch,
        topMargin=(0.75 if ece_style else 0.68) * inch,
        bottomMargin=(0.75 if ece_style else 0.67) * inch,
        title="LLM-Assisted Tuning of a Battery Cell-Balancing Controller",
        author="Gaurav Agalave",
    )
    story = []
    lines = REPORT_MD.read_text(encoding="utf-8").splitlines()
    i = 0
    if ece_style:
        if not ECE_COVER_LOGO.is_file():
            raise FileNotFoundError(f"Missing ECE report cover image: {ECE_COVER_LOGO}")
        story.extend([
            Spacer(1, 0.18 * inch),
            Image(str(ECE_COVER_LOGO), width=2.4 * inch, height=1.043 * inch),
            Spacer(1, 0.4 * inch),
            Paragraph("CSI-4130/5130 Artificial Intelligence<br/>Final Project Report", styles["Cover"]),
            Spacer(1, 0.4 * inch),
            Paragraph("LLM-Assisted Battery Cell-Balancing Controllers", styles["Cover"]),
            Spacer(1, 0.4 * inch),
            Paragraph("Submitted by: Gaurav Agalave<br/>Oakland University<br/>Fall 2026", styles["CoverMeta"]),
            PageBreak(),
        ])
        i = lines.index("## Abstract")
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        if line.startswith("![") and "](" in line:
            match = re.match(r"!\[[^\]]*\]\(([^)]+)\)", line)
            if match:
                image_path = (REPORT_MD.parent / match.group(1)).resolve()
                if image_path.is_file():
                    story.append(Image(str(image_path), width=(6.6 if ece_style else 6.8) * inch,
                                       height=2.85 * inch, kind="proportional"))
                    story.append(Spacer(1, 5))
            i += 1
            continue
        if re.match(r"^\d+\.\s", line):
            paragraph = [line]
            i += 1
            while i < len(lines):
                following = lines[i].strip()
                if (
                    not following
                    or re.match(r"^\d+\.\s", following)
                    or following.startswith(("#", "-", "|", "!["))
                ):
                    break
                paragraph.append(following)
                i += 1
            story.append(Paragraph(_markup(" ".join(paragraph)), styles["Reference"]))
            continue
        if line.startswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            rows = _table_rows(table_lines)
            data = []
            for row_index, row in enumerate(rows):
                style = styles["TableHeader"] if row_index == 0 else styles["TableCell"]
                data.append([Paragraph(_markup(cell), style) for cell in row])
            if len(rows[0]) == 4:
                widths = [1.3, 2.35, 1.55, 1.45]
            elif len(rows[0]) == 5:
                widths = [1.0, 2.1, 1.15, 1.2, 1.2]
            elif len(rows[0]) == 6:
                widths = [0.8, 1.0, 1.18, 1.15, 1.16, 1.15]
            else:
                widths = [0.78] + [0.83] * (len(rows[0]) - 1)
            table = Table(data, repeatRows=1, colWidths=[width * inch for width in widths])
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAEAEA") if ece_style else INK),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.black if ece_style else colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5DC")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
                         [colors.white] if ece_style else [colors.white, colors.HexColor("#F2F6F8")]),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 4),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.extend([Spacer(1, 4), table, Spacer(1, 8)])
            continue
        if line.startswith("# "):
            story.append(Paragraph(_markup(line[2:]), styles["ReportTitle"]))
        elif ece_style and line == "## 1. Introduction":
            toc = TableOfContents()
            toc.levelStyles = [
                ParagraphStyle(
                    "TOCLevel", parent=styles["ReportBody"], leftIndent=12,
                    firstLineIndent=-12, spaceAfter=4,
                ),
                ParagraphStyle(
                    "TOCSublevel", parent=styles["ReportBody"], leftIndent=30,
                    firstLineIndent=-12, fontSize=9.5, leading=12, spaceAfter=3,
                ),
            ]
            story.extend([
                PageBreak(),
                Paragraph("Table of Contents", styles["ReportTitle"]),
                Spacer(1, 0.2 * inch),
                toc,
                PageBreak(),
                Paragraph(_markup(line[3:]), styles["ReportH1"]),
            ])
        elif line.startswith("## "):
            story.append(Paragraph(_markup(line[3:]), styles["ReportH1"]))
        elif line.startswith("### "):
            story.append(Paragraph(_markup(line[4:]), styles["ReportH2"]))
        elif line.startswith("- "):
            story.append(Paragraph("• " + _markup(line[2:]), styles["ReportBullet"]))
        elif line.startswith("**") and line.endswith("**") and i < 8:
            story.append(Paragraph(_markup(line), styles["Meta"]))
        else:
            paragraph = [line]
            i += 1
            while i < len(lines):
                following = lines[i].strip()
                if (
                    not following
                    or following.startswith(("#", "-", "|", "!["))
                    or (following.startswith("**") and following.endswith("**") and i < 8)
                ):
                    break
                paragraph.append(following)
                i += 1
            story.append(Paragraph(_markup(" ".join(paragraph)), styles["ReportBody"]))
            continue
        i += 1

    def page_footer(canvas, document):
        canvas.saveState()
        if ece_style:
            if document.page > 1:
                canvas.setFont("Helvetica", 9)
                canvas.drawCentredString(A4[0] / 2, 0.4 * inch, str(document.page))
            canvas.restoreState()
            return
        canvas.setStrokeColor(colors.HexColor("#D5E0E6"))
        canvas.line(0.68 * inch, 0.51 * inch, 7.82 * inch, 0.51 * inch)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#526879"))
        canvas.drawString(0.68 * inch, 0.34 * inch, "CSI-4130/5130 • Fall 2026 • Simulation pilot")
        canvas.drawRightString(7.82 * inch, 0.34 * inch, f"{document.page}")
        canvas.restoreState()

    if ece_style:
        doc.multiBuild(story, onFirstPage=page_footer, onLaterPages=page_footer)
    else:
        doc.build(story, onFirstPage=page_footer, onLaterPages=page_footer)


def add_text(slide, text, x, y, w, h, size=18, color=WHITE, bold=False, align=None):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(0.03)
    frame.margin_right = Inches(0.03)
    frame.margin_top = Inches(0.02)
    frame.margin_bottom = Inches(0.02)
    paragraph = frame.paragraphs[0]
    paragraph.text = text
    paragraph.font.name = "Aptos"
    paragraph.font.size = Pt(size)
    paragraph.font.bold = bold
    paragraph.font.color.rgb = color
    if align is not None:
        paragraph.alignment = align
    return box


def add_base(prs, title, section, number):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = NAVY
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(0.09))
    bar.fill.solid()
    bar.fill.fore_color.rgb = CYAN
    bar.line.fill.background()
    add_text(slide, section.upper(), 0.58, 0.28, 4.5, 0.28, 10, CYAN, True)
    add_text(slide, title, 0.58, 0.63, 12.0, 0.72, 27, WHITE, True)
    add_text(slide, f"CSI-4130/5130 • Gaurav Agalave", 0.58, 7.12, 8.5, 0.2, 8, MUTED)
    add_text(slide, f"{number:02d}", 12.18, 7.10, 0.45, 0.22, 9, MUTED, align=PP_ALIGN.RIGHT)
    return slide


def add_card(slide, x, y, w, h, title, body, accent=CYAN, title_size=17, body_size=13):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(x),
        Inches(y),
        Inches(w),
        Inches(h),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = CARD
    shape.line.color.rgb = RGBColor(37, 70, 89)
    shape.line.width = Pt(1)
    strip = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(x + 0.02),
        Inches(y + 0.18),
        Inches(0.06),
        Inches(h - 0.36),
    )
    strip.fill.solid()
    strip.fill.fore_color.rgb = accent
    strip.line.fill.background()
    add_text(slide, title, x + 0.23, y + 0.22, w - 0.43, 0.48, title_size, accent, True)
    add_text(slide, body, x + 0.23, y + 0.81, w - 0.43, h - 0.95, body_size, WHITE)


def build_presentation() -> None:
    PRESENTATION.parent.mkdir(parents=True, exist_ok=True)
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # 1. Cover
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = NAVY
    accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.13), prs.slide_height)
    accent.fill.solid()
    accent.fill.fore_color.rgb = CYAN
    accent.line.fill.background()
    add_text(slide, "SIMULATION PILOT  /  FALL 2026", 0.78, 0.8, 5.2, 0.3, 11, CYAN, True)
    add_text(
        slide,
        "LLM-Assisted Tuning of a\nBattery Cell-Balancing Controller",
        0.78,
        1.55,
        8.7,
        1.55,
        32,
        WHITE,
        True,
    )
    add_text(slide, "A Simulink pilot study", 0.82, 3.34, 6.7, 0.48, 20, MUTED)
    add_text(slide, "Gaurav Agalave  •  CSI-4130/5130 Artificial Intelligence", 0.82, 6.48, 8.5, 0.3, 12, WHITE)
    for index in range(4):
        cell = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE,
            Inches(10.0),
            Inches(1.50 + index * 0.82),
            Inches(1.55),
            Inches(0.57),
        )
        cell.fill.solid()
        cell.fill.fore_color.rgb = CARD
        cell.line.color.rgb = CYAN if index < 3 else ORANGE
        add_text(slide, f"CELL 0{index + 1}", 10.12, 1.68 + index * 0.82, 1.25, 0.18, 9, WHITE, True)

    # 2. Motivation
    slide = add_base(prs, "Why tune a balancing controller?", "Problem", 2)
    add_card(slide, 0.7, 1.75, 3.8, 2.35, "Cell mismatch", "Series cells drift to different states of charge; the weakest cell can constrain the pack.", CYAN)
    add_card(slide, 4.78, 1.75, 3.8, 2.35, "Control trade-off", "Balancing speed, final spread, SOC change, and warnings all matter.", ORANGE)
    add_card(slide, 8.86, 1.75, 3.8, 2.35, "Research question", "Can LLM-assisted parameter proposals help tune a transparent controller in simulation?", CYAN)
    add_text(slide, "Scope: a four-cell Simulink pilot — not a hardware control system.", 0.82, 5.0, 11.6, 0.56, 20, WHITE, True)
    add_text(slide, "A measurable feedback loop is more useful than an unsupported claim of “AI-designed” control.", 0.82, 5.72, 11.3, 0.55, 14, MUTED)

    # 3. Method
    slide = add_base(prs, "The LLM tunes numbers—not the control law", "Method", 3)
    steps = [
        ("1  Propose", "Gain + requested-current cap", CYAN),
        ("2  Validate", "Bounded numeric settings", ORANGE),
        ("3  Simulate", "Four-cell MATLAB / Simulink", CYAN),
        ("4  Feedback", "SOC metrics + warnings", ORANGE),
    ]
    for index, (title, body, color) in enumerate(steps):
        x = 0.72 + index * 3.17
        add_card(slide, x, 2.0, 2.65, 2.25, title, body, color, 16, 13)
        if index < 3:
            add_text(slide, "→", x + 2.73, 2.83, 0.38, 0.35, 22, MUTED, True, PP_ALIGN.CENTER)
    add_text(slide, "Fixed proportional controller", 0.82, 5.0, 4.3, 0.35, 17, CYAN, True)
    add_text(slide, "Frozen candidate: gain 300 A / unit SOC  •  requested-current cap 3 A", 0.82, 5.49, 11.4, 0.4, 16, WHITE)
    add_text(slide, "Candidate structure was human/Copilot-proposed; LLM assistance is parameter tuning.", 0.82, 6.15, 11.4, 0.36, 12, MUTED)

    # 4. Experiment
    slide = add_base(prs, "A small held-out comparison", "Evaluation", 4)
    add_card(slide, 0.72, 1.7, 3.75, 2.2, "Plant model", "Detailed four-cell Simulink model; simulation only.", CYAN)
    add_card(slide, 4.78, 1.7, 3.75, 2.2, "Comparator", "Frozen proportional candidate vs. NNLS baseline.", ORANGE)
    add_card(slide, 8.84, 1.7, 3.75, 2.2, "Test set", "Two reported held-out initial-condition cases.", CYAN)
    add_text(slide, "Measured: final SOC spread • mean SOC drop • first 1% crossing • warnings", 0.82, 4.65, 11.6, 0.58, 17, WHITE, True)
    add_text(slide, "Not measured here: energy loss, heat, hardware safety, or broad generalization.", 0.82, 5.52, 11.5, 0.42, 13, MUTED)

    # 5. Results
    slide = add_base(prs, "The result is a trade-off—not a winner", "Results", 5)
    slide.shapes.add_picture(str(FIGURE), Inches(0.62), Inches(1.53), width=Inches(8.05))
    crossing_text = "Candidate: " + " / ".join(f"{time:.6f} s" for time in CANDIDATE_CROSSING_SECONDS)
    warning_text = (
        f"Candidate: {WARNING_COUNTS['candidate'][0]} / {WARNING_COUNTS['candidate'][1]}"
        f"  •  NNLS: {WARNING_COUNTS['NNLS'][0]} / {WARNING_COUNTS['NNLS'][1]}"
    )
    add_card(slide, 8.92, 1.78, 3.72, 1.65, "1% crossing", crossing_text, CYAN, 15, 12)
    add_card(slide, 8.92, 3.62, 3.72, 1.65, "Warnings", warning_text, ORANGE, 15, 12)
    add_text(slide, "Reported spread values are lower for the candidate in both cases; reported SOC-drop values are higher.", 0.82, 6.13, 11.9, 0.42, 12, WHITE, True)
    add_text(slide, "Units need verification: raw run records are absent and evaluator outputs fractional SOC differences.", 0.82, 6.61, 11.8, 0.28, 9, MUTED)

    # 6. Limits
    slide = add_base(prs, "What the evidence does—and does not—say", "Interpretation", 6)
    add_card(slide, 0.72, 1.75, 3.75, 3.55, "Observed", "Lower reported final-spread values in both cases.\n\nHigher reported mean-SOC-drop values in both.\n\nOne candidate warning in case 1.", CYAN, 16, 13)
    add_card(slide, 4.78, 1.75, 3.75, 3.55, "Not established", "No energy-savings or heat claim.\n\nNo physical-safety claim.\n\nTwo cases cannot establish generalization.", ORANGE, 16, 13)
    add_card(slide, 8.84, 1.75, 3.75, 3.55, "Next checks", "Restore raw logs and verify units.\n\nExpand held-out scenarios.\n\nMeasure energy, heat, and current.", CYAN, 16, 13)
    add_text(slide, "Mean SOC drop is not energy loss. Requested-current limits do not prove measured-current or hardware safety.", 0.82, 5.85, 11.7, 0.6, 13, MUTED)

    # 7. Demo
    slide = add_base(prs, "Demo: replay the reported comparisons", "Demonstration", 7)
    add_text(slide, "python demo\\show_results.py", 0.95, 1.9, 8.2, 0.52, 25, CYAN, True)
    add_text(slide, "1", 0.98, 3.0, 0.5, 0.5, 24, ORANGE, True)
    add_text(slide, "Run the local viewer", 1.55, 3.02, 4.2, 0.4, 17, WHITE, True)
    add_text(slide, "2", 0.98, 3.8, 0.5, 0.5, 24, ORANGE, True)
    add_text(slide, "Compare candidate and NNLS across two cases", 1.55, 3.82, 6.3, 0.4, 17, WHITE, True)
    add_text(slide, "3", 0.98, 4.6, 0.5, 0.5, 24, ORANGE, True)
    add_text(slide, "Call out the trade-off and the missing raw logs", 1.55, 4.62, 7.5, 0.4, 17, WHITE, True)
    add_card(slide, 9.2, 2.05, 3.25, 2.9, "Important", "Offline result replay only.\n\nNo API call.\nNo MATLAB run.\nNo new simulation data.", ORANGE, 16, 14)
    add_text(slide, "This demonstrates the reported outcome; it is not a live simulation.", 0.95, 6.0, 10.8, 0.42, 13, MUTED)

    # 8. Credits
    slide = add_base(prs, "Credits and selected references", "Acknowledgements", 8)
    add_text(slide, "Prior model and baselines", 0.78, 1.62, 4.1, 0.35, 16, CYAN, True)
    add_text(slide, "ECE 5640 Simulink model and earlier controllers: Gaurav Agalave, Martin Shoraji, and Zhuocheng Han, under Dr. Jun Chen (Oakland University, 2026). Permission to combine course work was received.", 0.78, 2.08, 5.25, 1.65, 12, WHITE)
    add_text(slide, "Selected literature", 6.55, 1.62, 4.2, 0.35, 16, CYAN, True)
    refs = (
        "[1] Yang et al., “Large Language Models as Optimizers,” ICLR 2024.\n"
        "[2] Bosio & Mueller, “Synthesizing Interpretable Control Policies…,” ACC 2025.\n"
        "[3] Turksoy & Teke, NNLS active battery balancing, Energy, 2023.\n"
        "Full references and limitations are in the project report."
    )
    add_text(slide, refs, 6.55, 2.08, 5.8, 2.5, 12, WHITE)
    add_text(slide, "Questions?", 0.78, 5.4, 4.0, 0.65, 30, ORANGE, True)

    prs.save(PRESENTATION)


def build_themed_presentation() -> None:
    """Create an Oakland-template deck without overwriting the original deck."""
    prs = Presentation(str(THEME_SOURCE))
    for slide_id in list(prs.slides._sldIdLst):
        prs.part.drop_rel(slide_id.rId)
        prs.slides._sldIdLst.remove(slide_id)

    def fill(shape, lines, size=25):
        frame = shape.text_frame
        frame.clear()
        frame.word_wrap = True
        for index, line in enumerate(lines):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.text = line
            paragraph.font.size = Pt(size)
            paragraph.space_after = Pt(16)

    def two_columns(title, left, right, size=25):
        slide = prs.slides.add_slide(prs.slide_layouts[4])
        slide.shapes.title.text = title
        fill(slide.placeholders[1], left, size)
        fill(slide.placeholders[2], right, size)

    def content(title, lines, size=27):
        slide = prs.slides.add_slide(prs.slide_layouts[3])
        slide.shapes.title.text = title
        fill(slide.placeholders[1], lines, size)

    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = "LLM-Assisted Battery\nCell Balancing"
    add_text(slide, "A Simulink pilot study", 0.94, 4.65, 7.6, 0.5, 25, RGBColor(40, 40, 40))
    add_text(slide, "Gaurav Agalave  |  CSI-4130/5130  |  Fall 2026",
             0.94, 5.55, 9.5, 0.4, 20, RGBColor(40, 40, 40))

    two_columns(
        "Cell balancing: what and why?",
        ["The problem", "Series cells can have different states of charge (SOC).",
         "The weakest or fullest cell can constrain the pack."],
        ["Active cell-to-pack balancing", "Flyback converters transfer energy from higher-SOC cells to the pack.",
         "The goal is to reduce the SOC spread."],
        25,
    )
    two_columns(
        "Prior ECE 5640 system and limits",
        ["How it works", "Four SOC values → high-level current commands → PWM → flyback converters.",
         "Original controllers: threshold rule and NNLS."],
        ["Limits reported in prior work", "Bang-bang switching can chatter; a reported run diverged numerically.",
         "Idealized components and scaled simulations limit real-world conclusions."],
        24,
    )
    two_columns(
        "Application development with LLM APIs",
        ["Application → LLM",
         "Python sends a controller prompt and JSON requirements via HTTPS.",
         "Google Gemini or NVIDIA Nemotron via OpenRouter returns a proposal."],
        ["LLM → Simulink",
         "Validate parameters or rule; render structured rules locally.",
         "Run the controller in Simulink and record SOC metrics.",
         "Uses existing models; no LLM training."],
        22,
    )
    two_columns(
        "Two different proposed rule structures",
        ["Gemini: mean reference", "Current request ∝ cell SOC − mean SOC.",
         "AI-proposed rule: gain 5; cap 2.5 A."],
        ["OpenRouter: minimum reference", "Current request ∝ cell SOC − minimum SOC.",
         "AI-proposed rule; minimum reference requested. Gain 10; cap 5 A."],
        25,
    )
    content(
        "Live proposals: generated-rule tests",
        ["Each generated rule completed a 0.002 s integration smoke test.",
         "Gemini’s 0.5 s replay: 0.784 percentage-point final spread.",
         "OpenRouter’s 0.5 s replay: 0.100 percentage-point final spread.",
         "The current expression language does not generate an iterative NNLS solver."],
        25,
    )
    two_columns(
        "Live proposals: 0.5 s parameter runs",
        ["Gemini", "Gain 50; cap 2.5 A.",
         "Final spread: 0.0613 percentage points.",
         "Sustained below 1% from 0.0386 s."],
        ["OpenRouter", "Gain 100; cap 1.5 A.",
         "Final spread: 0.0236 percentage points.",
         "Sustained below 1% from 0.0393 s."],
        24,
    )
    content(
        "Matched comparison: 0.5 s",
        ["Same initial SOC and solver settings. Spread in percentage points | sustained 1% time",
         "Original threshold: 3.4146 | not reached.  NNLS: 0.0113 | 0.04055 s.",
         "Gemini parameters: 0.0613 | 0.03857 s.  OpenRouter parameters: 0.0236 | 0.03928 s.",
         "Gemini rule: 0.7839 | 0.09443 s.  OpenRouter rule: 0.1000 | 0.03971 s.",
         "One scenario only; repeat with additional conditions and solver checks."],
        22,
    )
    two_columns(
        "Demo and next steps",
        ["Demo", "Show the LLM proposal and saved Simulink results.",
         "The local chart viewer replays historical summary values; it is not live."],
        ["Next", "Test additional matched scenarios and examine numerical reliability.",
         "Measure energy and current; do not infer hardware safety."],
        24,
    )
    content(
        "Credits and questions",
        ["Prior ECE 5640 model: Gaurav Agalave, Martin Shoraji, Zhuocheng Han; Dr. Jun Chen.",
         "Prior course work used with instructor permission.",
         "Methods: Yang et al., LLMs as Optimizers (ICLR 2024); Turksoy and Teke, NNLS balancing (Energy 2023).",
         "Full citations and experimental caveats are in the report."],
        24,
    )
    prs.save(THEMED_PRESENTATION)


def main() -> None:
    if not REPORT_MD.is_file():
        raise FileNotFoundError(f"Missing report source: {REPORT_MD}")
    build_figure()
    build_pdf(ece_style=True)
    build_themed_presentation()
    print(f"PDF: {ECE_STYLE_REPORT_PDF}")
    print(f"PowerPoint: {THEMED_PRESENTATION}")
    print(f"Figure: {FIGURE}")


if __name__ == "__main__":
    if sys.argv[1:] == ["--oakland-presentation"]:
        build_themed_presentation()
        print(f"PowerPoint: {THEMED_PRESENTATION}")
    elif sys.argv[1:] == ["--ece-report"]:
        build_pdf(ece_style=True)
        print(f"PDF: {ECE_STYLE_REPORT_PDF}")
    else:
        main()
