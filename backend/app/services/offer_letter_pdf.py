"""The offer letter as a PDF (19 Nov 2026).

YUVA's standard offer letter. Only two things change per letter: the new hire's name and the release date.
Everything else is fixed text.

PLACEHOLDER: the wording below is a stand-in until YUVA's real offer letter arrives. When it does, replace
BODY (and the signatory lines) with its text, keeping {name} where the name goes. The flow doesn't change.
"""

import io
from datetime import date
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

from app.core.config import get_settings
from app.services.payslip_pdf import ACCENT, BRAND, INK, MUTED, Mark, _band

IS_PLACEHOLDER = True  # set to False once the real letter's text is in BODY

BODY = [
    "Dear {name},",
    "We are pleased to offer you employment with {company}. This letter confirms our offer, subject to the "
    "terms and conditions of employment that will be shared with you.",
    "Please read this letter carefully. If you accept the offer, sign it digitally and upload the signed copy on the "
    "{app} portal. Your account becomes fully active once HR has received and approved your signed copy.",
    "We look forward to welcoming you to the team.",
]
SIGN_OFF = ["Yours sincerely,", "For {company}", "", "Human Resources"]
ACCEPTANCE = "I have read and accept this offer of employment."


def render(*, name: str, released_on: date) -> bytes:
    s = get_settings()
    company = s.organization_name
    fill = lambda t: escape(t.format(name=name, company=company, app=s.app_name))  # noqa: E731

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm, topMargin=22 * mm, bottomMargin=20 * mm,
                            title=f"Offer letter - {name}", author=company)
    h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=15, textColor=INK, leading=19)
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, textColor=INK, leading=15.5, spaceAfter=9)
    small = ParagraphStyle("small", fontName="Helvetica", fontSize=9, textColor=MUTED, leading=12)
    title = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=13, textColor=BRAND, leading=17, spaceAfter=12)
    width = doc.width

    story = [
        Table([[Mark(), Paragraph(escape(company), h1)]], colWidths=[14 * mm, width - 14 * mm],
              style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                     ("LINEBELOW", (0, 0), (-1, 0), 1.5, BRAND), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]),
        Spacer(1, 14),
        Paragraph(f"Date: {released_on.strftime('%-d %B %Y')}", body),
        Spacer(1, 4),
        Paragraph("Offer of employment", title),
    ]
    if IS_PLACEHOLDER:
        story.append(Paragraph('<font color="#b45309"><b>SAMPLE</b>: placeholder wording until YUVA’s standard offer letter is added.</font>', small))
        story.append(Spacer(1, 8))
    story += [Paragraph(fill(p), body) for p in BODY]
    story.append(Spacer(1, 10))
    story += [Paragraph(fill(p) or "&nbsp;", ParagraphStyle("so", parent=body, spaceAfter=2)) for p in SIGN_OFF]
    story.append(Spacer(1, 26))
    story.append(Table(
        [[Paragraph("<b>Acceptance</b>", body)],
         [Paragraph(escape(ACCEPTANCE), body)],
         [Table([[Paragraph(f"Name: {escape(name)}", body), Paragraph("Signature:", body), Paragraph("Date:", body)]],
                colWidths=[width * 0.44, width * 0.32, width * 0.24 - 12])]],
        colWidths=[width],
        style=[("BOX", (0, 0), (-1, -1), 0.8, ACCENT), ("LEFTPADDING", (0, 0), (-1, -1), 10),
               ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, -1), (-1, -1), 18)],
    ))
    doc.build(story, onFirstPage=_band, onLaterPages=_band)
    return buf.getvalue()
