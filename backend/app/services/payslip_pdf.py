"""A payslip as a PDF: CTC, then employer costs, gross, deductions and net pay."""

import io
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

from app.schemas.payroll import PayslipOut

INK = colors.HexColor("#111827")
MUTED = colors.HexColor("#6b7280")
LINE = colors.HexColor("#e5e7eb")
BRAND = colors.HexColor("#2563eb")
SOFT = colors.HexColor("#f3f4f6")


def rs(v) -> str:
    """Indian grouping: 12,34,567."""
    n = int(Decimal(str(v)).quantize(Decimal("1")))
    sign, s = ("-" if n < 0 else ""), str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return f"{sign}Rs. {s}"


def days(v) -> str:
    d = Decimal(str(v))
    return f"{d.normalize():f}" if d != d.to_integral_value() else str(int(d))


def _date(iso: str | None) -> str:
    from datetime import date

    return date.fromisoformat(iso).strftime("%d %b %Y") if iso else "-"


def render(p: PayslipOut) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"Payslip {p.month.strftime('%B %Y')}", author=p.company)
    h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=16, textColor=INK, leading=20)
    small = ParagraphStyle("small", fontName="Helvetica", fontSize=8.5, textColor=MUTED, leading=11)
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, textColor=INK, leading=13)
    bold = ParagraphStyle("bold", parent=body, fontName="Helvetica-Bold")
    e = p.employee
    width = doc.width

    story = [
        Table([[Paragraph(p.company, h1), Paragraph(f"<b>Payslip</b><br/>{p.month.strftime('%B %Y')}", ParagraphStyle(
            "r", parent=body, alignment=2, fontSize=11, leading=15))]], colWidths=[width * 0.6, width * 0.4],
            style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 1.5, BRAND),
                   ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]),
        Spacer(1, 8),
    ]
    info = [
        ("Employee", f"{e.get('full_name')} ({e.get('employee_id')})"), ("Designation", e.get("designation") or "-"),
        ("Department", e.get("department") or "-"), ("Joined", _date(e.get("date_of_joining"))),
        ("PAN", e.get("pan") or "-"), ("Bank", f"{e.get('bank_name') or '-'} {e.get('bank_account') or ''}".strip()),
        ("Days in period", days(p.period_days)), ("Paid days", days(p.paid_days)),
        ("Unpaid days", days(Decimal(str(p.leave_unpaid_days)) + Decimal(str(p.extra_unpaid_days)))),
        ("Annual CTC", rs(p.annual_ctc)),
    ]
    rows = [[Paragraph(info[i][0], small), Paragraph(info[i][1], body),
             Paragraph(info[i + 1][0], small) if i + 1 < len(info) else "", Paragraph(info[i + 1][1], body) if i + 1 < len(info) else ""]
            for i in range(0, len(info), 2)]
    story += [Table(rows, colWidths=[width * 0.16, width * 0.34, width * 0.16, width * 0.34],
                    style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]), Spacer(1, 10)]

    def section(title: str, kind: str, total_label: str, total, full_col: bool) -> list:
        items = [b for b in p.breakdown if b.kind == kind]
        head = [Paragraph(f"<b>{title}</b>", body), Paragraph("<b>Full month</b>", ParagraphStyle("h", parent=small, alignment=2))
                if full_col else "", Paragraph("<b>This month</b>", ParagraphStyle("h2", parent=small, alignment=2))]
        data = [head]
        for b in items:
            basis = b.basis.replace("₹", "Rs. ")  # the built-in PDF fonts have no rupee sign
            data.append([Paragraph(f"{b.name}<br/><font size=7.5 color='#6b7280'>{basis}</font>", body),
                         Paragraph(rs(b.full), ParagraphStyle("f", parent=body, alignment=2, textColor=MUTED)) if full_col and b.full else "",
                         Paragraph(rs(b.amount), ParagraphStyle("a", parent=body, alignment=2))])
        if not items:
            data.append([Paragraph("None", small), "", ""])
        data.append([Paragraph(total_label, bold), "", Paragraph(rs(total), ParagraphStyle("t", parent=bold, alignment=2))])
        return [Table(data, colWidths=[width * 0.6, width * 0.2, width * 0.2], style=[
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, LINE), ("LINEABOVE", (0, -1), (-1, -1), 0.8, INK),
            ("BACKGROUND", (0, -1), (-1, -1), SOFT), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]), Spacer(1, 10)]

    story += [Table([[Paragraph("<b>Monthly CTC</b>", body), Paragraph(f"<b>{rs(p.monthly_ctc)}</b>",
                                                                        ParagraphStyle("c", parent=body, alignment=2))]],
                    colWidths=[width * 0.8, width * 0.2], style=[("BACKGROUND", (0, 0), (-1, -1), SOFT),
                                                                 ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]),
              Spacer(1, 10)]
    story += section("Employer contributions (part of CTC, not paid to you)", "employer", "Total employer contributions",
                     p.employer_costs, True)
    story += section("Earnings", "earning", "Gross salary", p.gross, True)
    story += section("Deductions", "deduction", "Total deductions", p.deductions, False)
    story += [Table([[Paragraph("<b>Net pay</b>", ParagraphStyle("n", parent=body, fontSize=12, textColor=colors.white)),
                      Paragraph(f"<b>{rs(p.net)}</b>", ParagraphStyle("nv", parent=body, fontSize=12, alignment=2, textColor=colors.white))]],
                    colWidths=[width * 0.6, width * 0.4], style=[("BACKGROUND", (0, 0), (-1, -1), BRAND),
                                                                 ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]),
              Spacer(1, 14),
              Paragraph(f"Released {p.released_at.strftime('%d %b %Y')}{f' (corrected, version {p.version})' if p.version > 1 else ''}. "
                        "This is a computer-generated payslip and needs no signature.", small)]
    doc.build(story)
    return buf.getvalue()
