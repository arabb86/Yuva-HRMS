"""The relieving and experience letter as a PDF (19 Nov 2026).

One combined letter, as YUVA issues today. The details below are filled in from the employee's record;
everything else is fixed text.

PLACEHOLDER: the wording below stands in until YUVA's standard letter arrives. When it does, replace
BODY (and the signatory lines) with its text, keeping the {placeholders} where the details go.
"""

import io
from dataclasses import dataclass
from datetime import date
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

from app.core.config import get_settings
from app.services.payslip_pdf import BRAND, INK, MUTED, Mark, _band

IS_PLACEHOLDER = True  # set to False once the real letter's text is in BODY

TITLE = "Relieving and Experience Letter"
BODY = [
    "To whom it may concern,",
    "This is to certify that <b>{name}</b> (Employee ID {code}) was employed with {company} from "
    "<b>{joined}</b> to <b>{last_day}</b>. At the time of leaving, the designation held was <b>{designation}</b>"
    "{department_part}.",
    "{name} has been relieved of all duties and responsibilities with effect from the close of business on {last_day}.",
    "We thank {name} for the contributions made during this time and wish every success in the future.",
]
SIGN_OFF = ["For {company}", "", "", "Authorised signatory", "Human Resources"]


@dataclass
class LetterDetails:
    name: str
    employee_code: str
    designation: str | None
    department: str | None
    joined: date | None
    last_day: date
    issued_on: date


def render(d: LetterDetails) -> bytes:
    s = get_settings()
    company = s.organization_name
    day = lambda x: x.strftime("%-d %B %Y") if x else "—"  # noqa: E731
    values = {
        "name": escape(d.name), "code": escape(d.employee_code), "company": escape(company),
        "joined": day(d.joined), "last_day": day(d.last_day), "designation": escape(d.designation or "—"),
        "department_part": f" in the {escape(d.department)} department" if d.department else "",
    }

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm, topMargin=22 * mm, bottomMargin=20 * mm,
                            title=f"{TITLE} - {d.name}", author=company)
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
        Paragraph(f"Date: {day(d.issued_on)}", body),
        Spacer(1, 4),
        Paragraph(TITLE, title),
    ]
    if IS_PLACEHOLDER:
        story.append(Paragraph('<font color="#b45309"><b>SAMPLE</b>: placeholder wording until YUVA’s standard letter is added.</font>', small))
        story.append(Spacer(1, 8))
    story += [Paragraph(p.format(**values), body) for p in BODY]
    story.append(Spacer(1, 14))
    story += [Paragraph(p.format(**values) or "&nbsp;", ParagraphStyle("so", parent=body, spaceAfter=2)) for p in SIGN_OFF]
    doc.build(story, onFirstPage=_band, onLaterPages=_band)
    return buf.getvalue()
