"""Readable, paginated practice reports, generated in memory from completed sessions."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

INK = "#172D2D"
MUTED = "#4F6868"
TEAL = "#156952"
PALE = "#E6F3E9"


def paragraph(text, size=11, color=INK, bold=False):
    safe = escape("".join(c for c in text if c >= " " or c == "\n")).replace("\n", "<br/>")
    return Paragraph(
        safe,
        ParagraphStyle(
            "Body",
            fontName="Helvetica-Bold" if bold else "Helvetica",
            fontSize=size,
            leading=size * 1.36,
            textColor=colors.HexColor(color),
            spaceAfter=6,
        ),
    )


def decorate(canvas, doc):
    canvas.saveState()
    width, height = A4
    canvas.setFont("Helvetica-Bold", 11)
    canvas.setFillColor(colors.HexColor(TEAL))
    canvas.drawString(20 * mm, height - 16 * mm, "Cadence    /    Interview practice")
    canvas.setFont("Helvetica", 9)
    canvas.setFillColor(colors.HexColor(MUTED))
    canvas.drawRightString(width - 20 * mm, height - 16 * mm, "SESSION REPORT")
    canvas.setStrokeColor(colors.HexColor("#D4DFDB"))
    canvas.line(20 * mm, height - 20 * mm, width - 20 * mm, height - 20 * mm)
    canvas.drawString(20 * mm, 13 * mm, "For personal practice only")
    canvas.drawRightString(width - 20 * mm, 13 * mm, f"{doc.page}")
    canvas.restoreState()


def render(session):
    result = BytesIO()
    doc = SimpleDocTemplate(
        result,
        pagesize=A4,
        title="Interview practice report",
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=24 * mm,
        bottomMargin=21 * mm,
    )
    summary = session["summary"]
    count = len(session["turns"])
    story = [
        paragraph(session["role"], 25, INK, True),
        paragraph(
            f"{session['category']} practice   /   {count} {'question' if count == 1 else 'questions'}"
            f"   /   {session['created'][:10]}",
            11,
            MUTED,
        ),
        Spacer(1, 9),
    ]
    cells = [
        [
            paragraph(f"{summary['average']}% coverage", 16, TEAL, True),
            paragraph(f"{summary['covered']} of {summary['total']} concepts matched", 11, TEAL),
        ]
    ]
    block = Table(cells, colWidths=[70 * mm, 98 * mm], rowHeights=[18 * mm])
    block.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(PALE)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ]
        )
    )
    story.extend(
        [
            block,
            Spacer(1, 12),
            paragraph(
                "Coverage estimates how closely your answer matches the guide. "
                "It cannot verify factual accuracy or predict hiring outcomes.",
                10,
                MUTED,
            ),
        ]
    )
    if summary["review"]:
        story.append(paragraph("Revisit " + ", ".join(summary["review"]) + ".", 11, TEAL, True))
    for index, turn in enumerate(session["turns"], start=1):
        header = (
            f"{index:02}   /   {turn['topic']}   /   {turn['difficulty']}   /   {turn['score']}%"
        )
        # Keep a short answer and its review together. ReportLab can still
        # split answers longer than a page at ordinary line breaks.
        review = [
            Spacer(1, 12),
            paragraph(header, 11, TEAL, True),
            paragraph(turn["question"], 15, INK, True),
            paragraph("Your answer", 10, MUTED, True),
            paragraph(turn["answer"]),
        ]
        for key, label in [("covered", "Matched"), ("missed", "To revisit")]:
            if turn[key]:
                review.append(paragraph(label + "  /  " + ". ".join(turn[key]) + ".", 10, MUTED))
        review.extend(
            [
                paragraph(turn["tip"], 11, TEAL, True),
                paragraph(f"Practice guide {turn['id']}   /   {turn['source']}", 9, MUTED),
            ]
        )
        story.append(KeepTogether(review))
    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return result.getvalue()
