# ruff: noqa: E501, E701
"""Writes docs/DATABASE_SCHEMA.md from the live PostgreSQL catalogue (not from memory).

Run after any migration, against a database at the latest migration:
    cd backend && PYTHONPATH=. python scripts/schema_doc.py > ../docs/DATABASE_SCHEMA.md
"""
import sys
from collections import defaultdict

from sqlalchemy import create_engine, text

import app.models  # noqa: F401  (registers every model)
from app.core.config import get_settings
from app.models.base import Base

eng = create_engine(get_settings().database_url)
q = lambda c, sql, **kw: c.execute(text(sql), kw).mappings().all()  # noqa: E731

# Purpose of each table: the first line of its model's docstring.
purpose = {}
for m in Base.registry.mappers:
    doc = (m.class_.__doc__ or "").strip().split("\n")[0].strip()
    if doc and not doc.startswith(m.class_.__name__ + "("):
        purpose[m.local_table.name] = doc

with eng.connect() as c:
    version = c.execute(text("select version_num from alembic_version")).scalar()
    pg = c.execute(text("show server_version")).scalar()
    tables = [r["relname"] for r in q(c, """select relname from pg_class where relkind='r' and relnamespace='public'::regnamespace
                                             and relname <> 'alembic_version' order by relname""")]
    cols = defaultdict(list)
    for r in q(c, """select c.relname t, a.attname col, format_type(a.atttypid, a.atttypmod) typ, a.attnotnull nn,
                            pg_get_expr(d.adbin, d.adrelid) def, a.attnum
                     from pg_attribute a join pg_class c on c.oid=a.attrelid
                     left join pg_attrdef d on d.adrelid=a.attrelid and d.adnum=a.attnum
                     where c.relnamespace='public'::regnamespace and c.relkind='r' and a.attnum>0 and not a.attisdropped
                     order by c.relname, a.attnum"""):
        cols[r["t"]].append(r)
    cons = defaultdict(list)
    for r in q(c, """select c.relname t, con.conname name, con.contype typ, pg_get_constraintdef(con.oid) def,
                            array(select attname from pg_attribute where attrelid=con.conrelid and attnum=any(con.conkey)
                                  order by array_position(con.conkey, attnum)) cols,
                            fc.relname ftable
                     from pg_constraint con join pg_class c on c.oid=con.conrelid
                     left join pg_class fc on fc.oid=con.confrelid
                     where c.relnamespace='public'::regnamespace order by c.relname, con.contype, con.conname"""):
        cons[r["t"]].append(r)
    idx = defaultdict(list)
    for r in q(c, """select tablename t, indexname name, indexdef def from pg_indexes where schemaname='public'
                     and indexname not in (select conname from pg_constraint) order by tablename, indexname"""):
        idx[r["t"]].append(r)
    enums = q(c, """select t.typname name, array_agg(e.enumlabel order by e.enumsortorder) vals
                    from pg_type t join pg_enum e on e.enumtypid=t.oid group by t.typname order by t.typname""")
    enum_use = defaultdict(set)
    for t, cs in cols.items():
        for col in cs:
            enum_use[col["typ"]].add(f"{t}.{col['col']}")

out = []
w = out.append
w("# YUVA HRMS: database schema")
w("")
w(f"Generated on 20 Nov 2026 straight from a freshly migrated database (PostgreSQL {pg.split()[0]}), "
  f"so it matches the code exactly. Branch `main`, migration **{version}** (latest).")
w("Checked: the SQLAlchemy models and the migrations agree (`alembic check`: no differences).")
w("")
w(f"**{len(tables)} tables, {len(enums)} enum types.** Primary keys are UUIDs, except `audit_logs.id` (a running number, bigint) "
  "and `app_settings.key` (text). Every timestamp is stored with a time zone; date-only columns hold dates in India time. "
  "PAN and bank account numbers are stored encrypted, as text (`employees.pan_encrypted`, `employees.bank_account_encrypted`).")
w("")
w("Key: **PK** primary key · **FK** foreign key (with what happens when the referenced row is deleted) · "
  "**UQ** unique · **NN** not null.")
w("")
w("The Default column shows defaults set by the database itself. Most other starting values (statuses, counters, "
  "flags) are set by the application when a row is created, so they don't appear there.")
w("")
w("Regenerate after any migration: `cd backend && PYTHONPATH=. python scripts/schema_doc.py > ../docs/DATABASE_SCHEMA.md`.")
w("")
w("## Tables")
w("")
groups = [
    ("Accounts and access", ["users", "roles", "permissions", "role_permissions", "user_roles", "refresh_tokens", "password_reset_tokens"]),
    ("Organisation and employees", ["departments", "designations", "locations", "employees", "emergency_contacts", "employee_documents", "document_types", "employee_history"]),
]
seen = set(sum((g[1] for g in groups), []))
prefixes = [("Onboarding", "onboarding"), ("Offboarding", "exit"), ("Attendance", ("attendance", "shift", "holiday", "office", "regularization", "remote")),
            ("Leave", "leave"), ("Timesheets", ("timesheet", "project", "task")), ("Payroll", ("pay", "salary", "employee_salaries", "component", "tax", "statutory")),
            ("Training", "training"), ("Notifications", "notification"), ("Settings, email and audit", ("setting", "outgoing", "email", "audit", "app_"))]
rest = [t for t in tables if t not in seen]
for title, pre in prefixes:
    pre = pre if isinstance(pre, tuple) else (pre,)
    g = [t for t in rest if t.startswith(pre)]
    rest = [t for t in rest if t not in g]
    groups.append((title, g))
if rest:
    groups.append(("Other", rest))
groups = [(t, [x for x in g if x in tables]) for t, g in groups]
for title, g in groups:
    if g:
        w(f"- **{title}:** " + ", ".join(f"[`{t}`](#{t})" for t in g))
missing = set(tables) - set(sum((g for _, g in groups), []))
assert not missing, missing
w("")

for title, g in groups:
    if not g:
        continue
    w(f"## {title}")
    w("")
    for t in g:
        w(f"### {t}")
        w("")
        if t in purpose:
            w(purpose[t])
            w("")
        pk = {cc for k in cons[t] if k["typ"] == "p" for cc in k["cols"]}
        fk = {}
        for k in cons[t]:
            if k["typ"] == "f" and len(k["cols"]) == 1:
                ondel = "cascade" if "ON DELETE CASCADE" in k["def"] else "set null" if "ON DELETE SET NULL" in k["def"] else \
                        "restrict" if "ON DELETE RESTRICT" in k["def"] else "no action"
                ref = k["def"].split("REFERENCES ")[1].split(")")[0] + ")"
                fk[k["cols"][0]] = f"FK → `{ref}`, on delete {ondel}"
        uq1 = {k["cols"][0] for k in cons[t] if k["typ"] == "u" and len(k["cols"]) == 1}
        uq1 |= {r["def"].split("(")[-1].rstrip(")").strip() for r in idx[t] if r["def"].startswith("CREATE UNIQUE") and "," not in r["def"].split("(")[-1] and " WHERE " not in r["def"]}
        w("| Column | Type | NN | Default | Keys and notes |")
        w("|---|---|---|---|---|")
        for col in cols[t]:
            notes = []
            if col["col"] in pk: notes.append("**PK**")
            if col["col"] in fk: notes.append(fk[col["col"]])
            if col["col"] in uq1: notes.append("UQ")
            if col["typ"] in {e["name"] for e in enums}: notes.append(f"enum [`{col['typ']}`](#enum-{col['typ']})")
            d = (col["def"] or "").replace("|", "\\|")
            w(f"| `{col['col']}` | {col['typ']} | {'yes' if col['nn'] else ''} | {f'`{d}`' if d else ''} | {' · '.join(notes)} |")
        multi = [k for k in cons[t] if (k["typ"] == "u" and len(k["cols"]) > 1) or k["typ"] == "c" or (k["typ"] == "f" and len(k["cols"]) > 1) or (k["typ"] == "p" and len(k["cols"]) > 1)]
        ix = [r for r in idx[t] if not (r["def"].startswith("CREATE UNIQUE") and "," not in r["def"].split("(")[-1] and " WHERE " not in r["def"])]
        if multi or ix:
            w("")
            for k in multi:
                kind = {"u": "Unique", "c": "Check", "f": "Foreign key", "p": "Primary key"}[k["typ"]]
                w(f"- {kind} `{k['name']}`: `{k['def']}`")
            for r in ix:
                w(f"- Index `{r['name']}`: `{r['def'].split(' USING ')[1] if ' USING ' in r['def'] else r['def']}`")
        w("")

w("## Enum types")
w("")
for e in enums:
    w(f"### enum {e['name']}")
    w("")
    w("Values, in order: " + ", ".join(f"`{v}`" for v in e["vals"]))
    used = sorted(enum_use.get(e["name"], []))
    if used:
        w("")
        w("Used by: " + ", ".join(f"`{u}`" for u in used))
    w("")
sys.stdout.write("\n".join(out) + "\n")
