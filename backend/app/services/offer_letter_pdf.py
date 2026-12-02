"""The offer letter as a PDF (19 Nov 2026; Director's digital signature added 2 Dec 2026).

YUVA's standard offer letter. HR uploads the Director's scanned signature image once in Onboarding settings;
it is printed on every offer letter PDF alongside the Director's name and designation. The candidate prints/signs
and uploads a signed scanned copy, which HR approves as before.

PLACEHOLDER: the body wording below is a stand-in until YUVA's sample offer letter arrives.
"""

import io
from datetime import date
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table

from app.core.config import get_settings
from app.services.payslip_pdf import ACCENT, BRAND, INK, MUTED, Mark, _band

IS_PLACEHOLDER = True  # set to False once the real letter's text is in BODY

BODY = [
    "Dear {name},",
    "We are pleased to offer you employment with {company}. This letter confirms our offer, subject to the "
    "terms and conditions of employment that will be shared with you.",
    "Please read this letter carefully. If you accept the offer, sign a copy and upload the signed scanned copy on the "
    "{app} portal. Your account becomes fully active once HR has received and approved your signed copy.",
    "We look forward to welcoming you to the team.",
]
ACCEPTANCE = "I have read and accept this offer of employment."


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


def render(
    *,
    name: str,
    released_on: date,
    joining_date: date | None = None,
    director_name: str | None = None,
    director_designation: str | None = None,
    signature_bytes: bytes | None = None,
) -> bytes:
    s = get_settings()
    company = s.organization_name
    fill = lambda t: escape(t.format(name=name, company=company, app=s.app_name))  # noqa: E731

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm, topMargin=22 * mm, bottomMargin=20 * mm,
                            title=f"Offer letter - {name}", author=company, pageCompression=0)
    h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=15, textColor=INK, leading=19)
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, textColor=INK, leading=15.5, spaceAfter=9)
    so = ParagraphStyle("so", parent=body, spaceAfter=2)
    so_bold = ParagraphStyle("so_bold", parent=so, fontName="Helvetica-Bold")
    small = ParagraphStyle("small", fontName="Helvetica", fontSize=9, textColor=MUTED, leading=12)
    title = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=13, textColor=BRAND, leading=17, spaceAfter=12)
    width = doc.width

    story = [
        Table([[Mark(), Paragraph(escape(company), h1)]], colWidths=[14 * mm, width - 14 * mm],
              style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                     ("LINEBELOW", (0, 0), (-1, 0), 1.5, BRAND), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]),
        Spacer(1, 14),
        Paragraph(f"Date: {released_on.strftime('%-d %B %Y')}", body),
        *([Paragraph(f"Joining date: {joining_date.strftime('%-d %B %Y')}", body)] if joining_date else []),
        Spacer(1, 4),
        Paragraph("Offer of employment", title),
    ]
    if IS_PLACEHOLDER:
        story.append(Paragraph('<font color="#b45309"><b>SAMPLE</b>: placeholder wording until YUVA’s standard offer letter is added.</font>', small))
        story.append(Spacer(1, 8))
    story += [Paragraph(fill(p), body) for p in BODY]
    story.append(Spacer(1, 10))
    story.append(Paragraph("Yours sincerely,", so))
    story.append(Paragraph(f"For {escape(company)}", so))
    story.append(Spacer(1, 6))
    if signature_bytes:
        story.append(SignatureImage(signature_bytes))
        story.append(Spacer(1, 4))
    else:
        story.append(Spacer(1, 14))
    if director_name:
        story.append(Paragraph(escape(director_name), so_bold))
        story.append(Paragraph(escape(director_designation or "Director"), so))
    else:
        story.append(Paragraph("Authorised Signatory", so))
    story.append(Spacer(1, 22))
    story.append(Table(
        [[Paragraph("<b>Candidate Acceptance</b>", body)],
         [Paragraph(escape(ACCEPTANCE), body)],
         [Table([[Paragraph(f"Name: {escape(name)}", body), Paragraph("Signature:", body), Paragraph("Date:", body)]],
                colWidths=[width * 0.44, width * 0.32, width * 0.24 - 12])]],
        colWidths=[width],
        style=[("BOX", (0, 0), (-1, -1), 0.8, ACCENT), ("LEFTPADDING", (0, 0), (-1, -1), 10),
               ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, -1), (-1, -1), 18)],
    ))
    doc.build(story, onFirstPage=_band, onLaterPages=_band)
    return buf.getvalue()
