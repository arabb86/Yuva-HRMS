"""Letters written on the YUVA letterhead (3 Dec 2026).

The text is drawn on transparent pages sized to the letterhead, inside the clear area between its header and
footer bands, then each page is laid over a copy of the letterhead's page. An optional PDF of annexures, the same
for everyone, is added at the end.

The built-in PDF fonts have no rupee sign, so "₹" is printed as "Rs." (as on the payslips), and a character the
fonts can't print at all is refused up front instead of showing as an empty box.
"""

import io
import re
from xml.sax.saxutils import escape

from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Flowable, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.schemas.letters import LetterBlock, LetterContent

# Measured on Yuva_Letter_Head.pdf (3 Dec 2026), in points. If the letterhead is redesigned, check these.
HEADER_BOTTOM = 104.0  # the header band ends this far from the top
FOOTER_HEIGHT = 37.5  # the footer band is this tall
GAP = 24.0  # clear space left between the text and each band
SIDE = 50.0  # left and right margin

INK = colors.HexColor("#1f2937")
GRID = colors.HexColor("#9ca3af")
HEAD_FILL = colors.HexColor("#e8ecf6")


class LetterheadError(ValueError):
    """The letterhead file isn't a usable PDF."""


class UnprintableText(ValueError):
    """The letter has characters the PDF fonts can't print."""

    def __init__(self, chars: str):
        self.chars = chars
        super().__init__(chars)


_RUPEE_BEFORE_DIGIT = re.compile(r"₹\s*(?=\d)")


def printable(text: str) -> str:
    """The text as the PDF will print it (₹12,000 becomes "Rs. 12,000", a lone ₹ becomes "Rs."); UnprintableText if
    any character can't be printed."""
    text = _RUPEE_BEFORE_DIGIT.sub("Rs. ", text).replace("₹", "Rs.")
    bad = sorted({c for c in text if c not in "\n\t" and not _encodes(c)})
    if bad:
        raise UnprintableText("".join(bad))
    return text


def _encodes(c: str) -> bool:
    try:
        c.encode("cp1252")
        return True
    except UnicodeEncodeError:
        return False


def check_printable(content: LetterContent) -> None:
    bad: set[str] = set()
    for block in content.blocks:
        for s in block.strings():
            try:
                printable(s)
            except UnprintableText as exc:
                bad.update(exc.chars)
    if bad:
        raise UnprintableText("".join(sorted(bad)))


_BOLD = re.compile(r"\*\*(.+?)\*\*", re.S)


def _rich(text: str) -> str:
    """Safe text for a PDF paragraph: everything escaped first, then **bold** and line breaks turned into tags."""
    return _BOLD.sub(r"<b>\1</b>", escape(printable(text))).replace("\n", "<br/>")


def _styles() -> dict[str, ParagraphStyle]:
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, textColor=INK, leading=15, spaceAfter=8)
    return {
        "body": body,
        "heading": ParagraphStyle("heading", parent=body, fontName="Helvetica-Bold", fontSize=12.5, leading=16, spaceBefore=6, spaceAfter=6),
        "cell": ParagraphStyle("cell", parent=body, fontSize=9.5, leading=12.5, spaceAfter=0),
        "head_cell": ParagraphStyle("head_cell", parent=body, fontName="Helvetica-Bold", fontSize=9.5, leading=12.5, spaceAfter=0),
    }


def _flowables(block: LetterBlock, st: dict[str, ParagraphStyle], width: float) -> list:
    if block.type == "heading":
        return [Paragraph(_rich(block.text), st["heading"])] if block.text.strip() else []
    if block.type == "paragraph":
        return [Paragraph(_rich(block.text), st["body"])] if block.text.strip() else [Spacer(1, 8)]
    if block.type == "bullets":
        items = [i for i in block.items if i.strip()]
        if not items:
            return []
        return [ListFlowable([ListItem(Paragraph(_rich(i), st["body"]), leftIndent=16) for i in items], bulletType="bullet",
                             bulletFontSize=8, leftIndent=16, bulletOffsetY=-1), Spacer(1, 4)]
    rows = [r for r in block.rows if any(c.strip() for c in r)]
    if not rows:
        return []
    header = block.header
    data = [[Paragraph(_rich(c), st["head_cell"] if header and n == 0 else st["cell"]) for c in r] for n, r in enumerate(rows)]
    table = Table(data, colWidths=[width / len(rows[0])] * len(rows[0]), repeatRows=1 if header else 0, splitByRow=1)
    style = [("GRID", (0, 0), (-1, -1), 0.5, GRID), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), HEAD_FILL))
    table.setStyle(TableStyle(style))
    return [table, Spacer(1, 10)]


class SignatureImage(Flowable):
    """Renders the Director's scanned signature scaled proportionally inside a fixed bounding box."""

    def __init__(self, image_bytes: bytes, max_width: float = 48 * mm, max_height: float = 18 * mm):
        super().__init__()
        self.reader = ImageReader(io.BytesIO(image_bytes))
        iw, ih = self.reader.getSize()
        scale = min(max_width / max(iw, 1), max_height / max(ih, 1))
        self.width = iw * scale
        self.height = ih * scale

    def wrap(self, *_):
        return self.width, self.height

    def draw(self):
        self.canv.drawImage(self.reader, 0, 0, self.width, self.height, mask="auto")


def _body_pages(
    content: LetterContent,
    page: tuple[float, float],
    title: str,
    author: str,
    *,
    director_name: str | None = None,
    director_designation: str | None = None,
    signature_bytes: bytes | None = None,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=page, leftMargin=SIDE, rightMargin=SIDE, topMargin=HEADER_BOTTOM + GAP,
                            bottomMargin=FOOTER_HEIGHT + GAP, title=title, author=author)
    st = _styles()
    story: list = []
    for block in content.blocks:
        story += _flowables(block, st, doc.width)
    if signature_bytes or director_name:
        so = ParagraphStyle("so", parent=st["body"], spaceAfter=2)
        so_bold = ParagraphStyle("so_bold", parent=so, fontName="Helvetica-Bold")
        story.append(Spacer(1, 10))
        if signature_bytes:
            story.append(SignatureImage(signature_bytes))
            story.append(Spacer(1, 4))
        if director_name:
            story.append(Paragraph(escape(printable(director_name)), so_bold))
            story.append(Paragraph(escape(printable(director_designation or "Director")), so))
    if not story:
        story = [Spacer(1, 1)]
    doc.build(story)
    return buf.getvalue()


def render(
    content: LetterContent,
    *,
    letterhead: bytes,
    annexures: bytes | None = None,
    title: str = "Letter",
    author: str = "",
    director_name: str | None = None,
    director_designation: str | None = None,
    signature_bytes: bytes | None = None,
) -> bytes:
    """The letter as a PDF on the letterhead, with the annexures (if any) after it. `content` already has its markers
    filled in."""
    try:
        first = PdfReader(io.BytesIO(letterhead)).pages[0]
    except Exception as exc:  # a damaged or empty file, whatever the reader makes of it
        raise LetterheadError("The letterhead isn't a readable PDF.") from exc
    width, height = float(first.mediabox.width), float(first.mediabox.height)
    body = PdfReader(io.BytesIO(_body_pages(
        content,
        (width, height),
        title,
        author,
        director_name=director_name,
        director_designation=director_designation,
        signature_bytes=signature_bytes,
    )))
    out = PdfWriter()
    for page in body.pages:
        base = PdfReader(io.BytesIO(letterhead)).pages[0]  # a fresh copy of the letterhead for every page
        base.merge_page(page)
        out.add_page(base)
    if annexures:
        try:
            out.append(PdfReader(io.BytesIO(annexures)))
        except Exception as exc:
            raise LetterheadError("The annexures file isn't a readable PDF.") from exc
    out.add_metadata({"/Title": title, "/Author": author})
    buf = io.BytesIO()
    out.write(buf)
    return buf.getvalue()

