"""The payroll calculation: pure functions, no database.

For one employee and one month:

  Monthly CTC = yearly CTC / 12
  1. Full-month structure: earnings (fixed, % of CTC, % of another earning), employer costs, and the
     "remainder" earning that takes whatever is left, so that  earnings + employer costs = CTC.
     Employer costs that are a % of gross (e.g. employer ESI) are solved for exactly; a cost with a
     gross limit drops out when gross is above it.
  2. This month: earnings marked "prorate" are multiplied by paid days / period days; manual amounts
     HR entered are added. Gross = the sum. Employer costs and deductions are worked out on these
     actual amounts (a capped base stays capped). Eligibility by gross limit uses the full-month gross,
     so unpaid days don't move someone in or out of a scheme.
  Net = gross - deductions. Every amount is rounded to whole rupees (half up).

Problems are returned as exceptions: "block" ones must be fixed before the month is finalised,
"warn" ones are for HR to check.
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal("0")
HUNDRED = Decimal("100")


def rupees(v: Decimal) -> Decimal:
    return Decimal(v).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


@dataclass
class Comp:
    id: str
    name: str
    code: str
    kind: str  # earning / employer / deduction
    method: str
    value: Decimal | None = None
    base_code: str | None = None
    base_cap: Decimal | None = None
    gross_limit: Decimal | None = None
    slabs: list | None = None
    prorate: bool = True
    position: int = 0


@dataclass
class Result:
    monthly_ctc: Decimal
    lines: list = field(default_factory=list)  # dicts, in payslip order
    gross: Decimal = ZERO
    employer_costs: Decimal = ZERO
    deductions: Decimal = ZERO
    net: Decimal = ZERO
    structure_gross: Decimal = ZERO  # full-month gross before unpaid days
    exceptions: list = field(default_factory=list)

    def block(self, msg: str) -> None:
        self.exceptions.append({"level": "block", "message": msg})

    def warn(self, msg: str) -> None:
        self.exceptions.append({"level": "warn", "message": msg})


def _pct(v: Decimal | None) -> Decimal:
    return (v or ZERO) / HUNDRED


def _fmt(v: Decimal | None) -> str:
    v = Decimal(v or 0)
    return f"{v.normalize():f}" if v != v.to_integral_value() else f"{int(v):,}"


def basis_text(c: Comp) -> str:
    cap = f", on up to ₹{_fmt(c.base_cap)}" if c.base_cap is not None else ""
    limit = f", while gross is up to ₹{_fmt(c.gross_limit)}" if c.gross_limit is not None else ""
    return {
        "fixed": f"₹{_fmt(c.value)} a month",
        "percent_ctc": f"{_fmt(c.value)}% of CTC",
        "percent_of": f"{_fmt(c.value)}% of {c.base_code}{cap}",
        "percent_gross": f"{_fmt(c.value)}% of gross{limit}",
        "remainder": "the rest of the CTC",
        "slab": "by gross salary",
        "manual": "entered each month",
    }.get(c.method, c.method)


def _slab(slabs: list | None, gross: Decimal) -> Decimal:
    for s in sorted(slabs or [], key=lambda s: (s.get("up_to") is None, Decimal(str(s.get("up_to") or 0)))):
        if s.get("up_to") is None or gross <= Decimal(str(s["up_to"])):
            return Decimal(str(s.get("amount") or 0))
    return ZERO


def calculate(comps: list[Comp], annual_ctc: Decimal, factor: Decimal = Decimal(1),
              manual: dict[str, Decimal] | None = None, adjustments: list[dict] | None = None) -> Result:
    manual = manual or {}
    comps = sorted(comps, key=lambda c: (c.position, c.name))
    ctc = Decimal(annual_ctc) / 12
    r = Result(monthly_ctc=rupees(ctc))
    earnings = [c for c in comps if c.kind == "earning"]
    employer = [c for c in comps if c.kind == "employer"]
    deductions = [c for c in comps if c.kind == "deduction"]

    def base_of(c: Comp, values: dict) -> Decimal:
        if c.base_code not in values:
            r.block(f"{c.name} is worked out from {c.base_code}, which isn’t set up for this person.")
            return ZERO
        base = values[c.base_code]
        return min(base, c.base_cap) if c.base_cap is not None else base

    # ---- 1. full-month structure
    full: dict[str, Decimal] = {}
    for c in earnings:
        if c.method == "fixed":
            full[c.code] = Decimal(c.value or 0)
        elif c.method == "percent_ctc":
            full[c.code] = ctc * _pct(c.value)
        elif c.method == "percent_of":
            full[c.code] = base_of(c, full) * _pct(c.value)
    fixed_employer = ZERO
    full_employer: dict[str, Decimal] = {}
    by_gross = []
    for c in employer:
        if c.method == "fixed":
            full_employer[c.code] = Decimal(c.value or 0)
        elif c.method == "percent_ctc":
            full_employer[c.code] = ctc * _pct(c.value)
        elif c.method == "percent_of":
            full_employer[c.code] = base_of(c, full) * _pct(c.value)
        elif c.method == "percent_gross":
            by_gross.append(c)
            continue
        else:
            continue
        fixed_employer += full_employer[c.code]
    applying = list(by_gross)
    while True:
        gross_full = (ctc - fixed_employer) / (1 + sum(_pct(c.value) for c in applying))
        still = [c for c in applying if c.gross_limit is None or gross_full <= c.gross_limit]
        if len(still) == len(applying):
            break
        applying = still
    for c in by_gross:
        full_employer[c.code] = gross_full * _pct(c.value) if c in applying else ZERO
    remainder = [c for c in earnings if c.method == "remainder"]
    others = sum(full.values(), ZERO)
    if remainder:
        rest = gross_full - others
        if rest < 0:
            r.block(f"The earnings add up to ₹{_fmt(rupees(others))} a month, more than the CTC leaves for gross pay "
                    f"(₹{_fmt(rupees(gross_full))}).")
            rest = ZERO
        full[remainder[0].code] = rest
        if len(remainder) > 1:
            r.warn(f"Only one earning can take “the rest of the CTC”; {remainder[1].name} is left at 0.")
            for extra in remainder[1:]:
                full[extra.code] = ZERO
    elif abs(others + sum(full_employer.values()) - ctc) >= 1:
        r.warn(f"Earnings and employer costs come to ₹{_fmt(rupees(others + sum(full_employer.values())))} a month, "
               f"not the CTC of ₹{_fmt(rupees(ctc))}. Add an earning that takes the rest of the CTC.")
    r.structure_gross = rupees(sum(full.values()))

    # ---- 2. this month
    actual: dict[str, Decimal] = {}
    for c in earnings:
        if c.method == "manual":
            amount = rupees(manual.get(c.id, ZERO))
        else:
            amount = rupees(full.get(c.code, ZERO) * (factor if c.prorate else 1))
        actual[c.code] = amount
        r.lines.append({"component_id": c.id, "code": c.code, "name": c.name, "kind": "earning", "basis": basis_text(c),
                        "full": str(rupees(full.get(c.code, ZERO))) if c.method != "manual" else None, "amount": str(amount)})
    gross = sum(actual.values(), ZERO)
    for adj in (adjustments or []):
        amt = rupees(Decimal(adj["amount"]))
        gross += amt
        entry = {"component_id": adj["code"], "code": adj["code"], "name": adj["name"], "kind": "earning",
                 "basis": "Prior-month adjustment", "full": None, "amount": str(amt)}
        if "id" in adj:
            entry["adjustment_id"] = str(adj["id"])
        r.lines.append(entry)

    def amount_for(c: Comp) -> Decimal:
        if c.method == "manual":
            return rupees(manual.get(c.id, ZERO))
        if c.method == "fixed":
            return rupees(Decimal(c.value or 0) * (factor if c.prorate else 1))
        if c.method == "percent_ctc":
            return rupees(ctc * _pct(c.value) * (factor if c.prorate else 1))
        if c.method == "percent_of":
            return rupees(base_of(c, actual) * _pct(c.value))
        if c.method == "percent_gross":
            if c.gross_limit is not None and r.structure_gross > c.gross_limit:
                return ZERO
            return rupees(gross * _pct(c.value))
        if c.method == "slab":
            return rupees(_slab(c.slabs, gross))
        return ZERO

    employer_total = ZERO
    for c in employer:
        amount = amount_for(c)
        employer_total += amount
        r.lines.append({"component_id": c.id, "code": c.code, "name": c.name, "kind": "employer", "basis": basis_text(c),
                        "full": str(rupees(full_employer.get(c.code, ZERO))), "amount": str(amount)})
    deduction_total = ZERO
    for c in deductions:
        amount = amount_for(c)
        deduction_total += amount
        r.lines.append({"component_id": c.id, "code": c.code, "name": c.name, "kind": "deduction", "basis": basis_text(c),
                        "full": None, "amount": str(amount)})

    r.gross = rupees(gross)
    r.employer_costs = rupees(employer_total)
    r.deductions = rupees(deduction_total)
    r.net = r.gross - r.deductions
    if r.net < 0:
        r.block(f"Deductions (₹{_fmt(r.deductions)}) are more than gross pay (₹{_fmt(r.gross)}).")
    if not earnings:
        r.block("No earnings are set up. Add salary components first.")
    return r
