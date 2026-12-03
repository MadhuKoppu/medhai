"""
Excel (.xlsx) export of discovered jobs, written with the standard library only.

The workbook has one sheet per way of applying, so jobs can be worked through later:
  * Email recruiters - jobs whose JD includes a recruiter address
  * Apply on site    - jobs you apply to through the posting link
  * All jobs
  * Search           - the criteria and when the search ran
Every sheet has clickable links, a frozen header row, filters on every column and a
Status drop-down to track progress.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from datetime import datetime
from xml.sax.saxutils import escape

from medhai_app.discovery.eligibility import PREFERRED_SUFFIX, SPONSOR_YES, blocks_visa_holders, visa_label
from medhai_app.discovery.models import Job
from medhai_app.discovery.quality import FLAG_LABELS

STATUS_CHOICES = ("To apply", "Emailed", "Applied", "Interview", "Offer", "Rejected", "Skip")
MAX_CELL = 32000  # Excel's limit is 32,767 characters per cell

# Style ids (index into cellXfs below)
ST_TEXT, ST_HEADER, ST_LINK, ST_WRAP, ST_BAD, ST_GOOD, ST_WARN, ST_MONEY, ST_BOLD = range(9)

_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<fonts count="4">
<font><sz val="11"/><name val="Calibri"/><family val="2"/></font>
<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/><family val="2"/></font>
<font><u/><sz val="11"/><color rgb="FF0563C1"/><name val="Calibri"/><family val="2"/></font>
<font><b/><sz val="11"/><name val="Calibri"/><family val="2"/></font>
</fonts>
<fills count="6">
<fill><patternFill patternType="none"/></fill>
<fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF4F46E5"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFFDE2E1"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFDDF5E3"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFFFF1CC"/><bgColor indexed="64"/></patternFill></fill>
</fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="9">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>
<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
<xf numFmtId="0" fontId="0" fillId="3" borderId="0" xfId="0" applyFill="1"/>
<xf numFmtId="0" fontId="0" fillId="4" borderId="0" xfId="0" applyFill="1"/>
<xf numFmtId="0" fontId="0" fillId="5" borderId="0" xfId="0" applyFill="1"/>
<xf numFmtId="3" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""

_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")


@dataclass
class Cell:
    value: object = ""
    style: int = ST_TEXT
    link: str = ""


@dataclass
class Sheet:
    name: str
    headers: list[str]
    widths: list[int]
    rows: list[list[Cell]]
    status_column: int | None = None  # 0-based column that gets the Status drop-down
    filters: bool = True


def _col(n: int) -> str:
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _text(value) -> str:
    s = _ILLEGAL.sub("", str(value))
    if len(s) > MAX_CELL:
        s = s[:MAX_CELL] + "…"
    return escape(s, {'"': "&quot;"})


def _sheet_xml(sheet: Sheet, selected: bool = False) -> tuple[str, list[str]]:
    links: list[tuple[str, str]] = []  # (cell ref, url)
    out = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
    ]
    ncols = len(sheet.headers)
    last = len(sheet.rows) + 1
    out.append(f'<dimension ref="A1:{_col(max(ncols, 1) - 1)}{last}"/>')
    out.append('<sheetViews><sheetView workbookViewId="0"'
               + (' tabSelected="1"' if selected else "") + '>')
    if sheet.filters:
        out.append('<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
                   '<selection pane="bottomLeft" activeCell="A2" sqref="A2"/>')
    out.append("</sheetView></sheetViews>")
    out.append('<sheetFormatPr defaultRowHeight="15"/>')
    out.append("<cols>" + "".join(
        f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(sheet.widths)
    ) + "</cols>")
    out.append("<sheetData>")
    all_rows = [[Cell(h, ST_HEADER if sheet.filters else ST_BOLD) for h in sheet.headers], *sheet.rows]
    for r, row in enumerate(all_rows, start=1):
        cells = []
        for c, cell in enumerate(row):
            if not isinstance(cell, Cell):
                cell = Cell(cell)
            ref = f"{_col(c)}{r}"
            v = cell.value
            if v is None or v == "":
                if cell.style != ST_TEXT:
                    cells.append(f'<c r="{ref}" s="{cell.style}"/>')
                continue
            if isinstance(v, bool):
                v = "Yes" if v else "No"
            if isinstance(v, (int, float)):
                cells.append(f'<c r="{ref}" s="{cell.style}"><v>{v}</v></c>')
            else:
                cells.append(f'<c r="{ref}" s="{cell.style}" t="inlineStr"><is><t xml:space="preserve">'
                             f"{_text(v)}</t></is></c>")
            if cell.link and r > 1:
                links.append((ref, cell.link))
        out.append(f'<row r="{r}">' + "".join(cells) + "</row>")
    out.append("</sheetData>")
    if sheet.filters and ncols:
        out.append(f'<autoFilter ref="A1:{_col(ncols - 1)}{last}"/>')
    if sheet.status_column is not None and sheet.rows:
        col = _col(sheet.status_column)
        choices = ",".join(STATUS_CHOICES)
        out.append(f'<dataValidations count="1"><dataValidation type="list" allowBlank="1" showErrorMessage="0" '
                   f'sqref="{col}2:{col}{max(last, 2)}"><formula1>"{choices}"</formula1></dataValidation>'
                   "</dataValidations>")
    rels = []
    if links:
        out.append("<hyperlinks>")
        for i, (ref, _url) in enumerate(links, start=1):
            out.append(f'<hyperlink ref="{ref}" r:id="rId{i}"/>')
        out.append("</hyperlinks>")
        rels = [url for _ref, url in links]
    out.append('<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/>')
    out.append("</worksheet>")
    return "".join(out), rels


def write_xlsx(path: str, sheets: list[Sheet]) -> None:
    ct = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]
    wb_sheets, wb_rels, names = [], [], []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for i, sheet in enumerate(sheets, start=1):
            xml, links = _sheet_xml(sheet, selected=i == 1)
            z.writestr(f"xl/worksheets/sheet{i}.xml", xml)
            if links:
                z.writestr(f"xl/worksheets/_rels/sheet{i}.xml.rels", "".join([
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
                    *(f'<Relationship Id="rId{n}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                      f'relationships/hyperlink" Target="{_text(url)}" TargetMode="External"/>'
                      for n, url in enumerate(links, start=1)),
                    "</Relationships>",
                ]))
            ct.append(f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
                      'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
            name = _text(re.sub(r"[\[\]:*?/\\]", " ", sheet.name)[:31])
            wb_sheets.append(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>')
            wb_rels.append(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                           f'relationships/worksheet" Target="worksheets/sheet{i}.xml"/>')
            if sheet.filters and sheet.headers:
                names.append(f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i - 1}" hidden="1">'
                             f"'{name}'!$A$1:${_col(len(sheet.headers) - 1)}${len(sheet.rows) + 1}</definedName>")
        n = len(sheets) + 1
        wb_rels.append(f'<Relationship Id="rId{n}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                       'relationships/styles" Target="styles.xml"/>')
        ct.append("</Types>")
        z.writestr("[Content_Types].xml", "".join(ct))
        z.writestr("_rels/.rels", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            'officeDocument" Target="xl/workbook.xml"/></Relationships>'))
        z.writestr("xl/workbook.xml", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            "<bookViews><workbookView/></bookViews>"
            "<sheets>" + "".join(wb_sheets) + "</sheets>"
            + ("<definedNames>" + "".join(names) + "</definedNames>" if names else "")
            + "</workbook>"))
        z.writestr("xl/_rels/workbook.xml.rels", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(wb_rels) + "</Relationships>"))
        z.writestr("xl/styles.xml", _STYLES)


# ---------------------------------------------------------------- jobs -> workbook


def pay_text(job: Job) -> str:
    if job.salary:
        return job.salary
    return f"${job.pay_min:,}+ / yr" if job.pay_min else ""


def _visa_cell(job: Job) -> Cell:
    label = visa_label(job)
    if job.citizenship or job.sponsorship == "No":
        return Cell(label, ST_BAD)
    if job.sponsorship == SPONSOR_YES:
        return Cell(label, ST_GOOD)
    return Cell(label)


def _clearance_cell(job: Job) -> Cell:
    if not job.clearance:
        return Cell("None mentioned")
    return Cell(job.clearance, ST_WARN if job.clearance.endswith(PREFERRED_SUFFIX) else ST_BAD)


_COLUMNS = [
    # (header, width, getter)
    ("Status", 12, lambda j: Cell("Applied" if j.applied else "To apply")),
    ("Title", 42, lambda j: Cell(j.title, ST_BOLD)),
    ("Company", 24, lambda j: Cell(j.company)),
    ("Recruiter email", 30, lambda j: Cell(j.contact, ST_LINK, f"mailto:{j.contact}") if j.contact else Cell("")),
    ("Posting link", 50, lambda j: Cell(j.url or j.apply_url, ST_LINK, j.url or j.apply_url) if (j.url or j.apply_url) else Cell("")),
    ("Apply link", 50, lambda j: Cell(j.apply_url, ST_LINK, j.apply_url) if j.apply_url and j.apply_url != j.url else Cell("")),
    ("Visa sponsorship", 20, _visa_cell),
    ("Clearance", 18, _clearance_cell),
    ("OK for visa holders", 12, lambda j: Cell("No", ST_BAD) if blocks_visa_holders(j) else Cell("Yes")),
    ("Rules out", 34, lambda j: Cell("; ".join(f"{k} ({v})" for k, v in (j.auth_blocked or {}).items()),
                                     ST_BAD if j.auth_blocked else ST_TEXT)),
    ("Welcomes", 22, lambda j: Cell(", ".join(j.auth_welcome or []), ST_GOOD if j.auth_welcome else ST_TEXT)),
    ("C2C", 10, lambda j: Cell({"No": "W2 only", "Yes": "C2C OK"}.get(j.c2c, ""),
                               ST_BAD if j.c2c == "No" else ST_GOOD if j.c2c == "Yes" else ST_TEXT)),
    ("E-Verify", 9, lambda j: Cell("Yes" if j.everify else "")),
    ("Spam / ghost flags", 30, lambda j: Cell("; ".join(f"{FLAG_LABELS.get(k, k)}: {v}"
                                                        for k, v in (j.quality_flags or {}).items()),
                                              ST_WARN if j.quality_flags else ST_TEXT)),
    ("Job type", 15, lambda j: Cell(j.job_type or j.employment or "")),
    ("Work mode", 11, lambda j: Cell(j.work_mode)),
    ("Location", 28, lambda j: Cell(j.location)),
    ("Posted", 12, lambda j: Cell(j.posted.strftime("%Y-%m-%d") if j.posted else "")),
    ("Pay", 22, lambda j: Cell(pay_text(j))),
    ("Min pay / yr", 13, lambda j: Cell(j.pay_min, ST_MONEY) if j.pay_min else Cell("")),
    ("Level", 16, lambda j: Cell(j.seniority)),
    ("Years asked", 8, lambda j: Cell(j.years_min) if j.years_min is not None else Cell("")),
    ("Resume match %", 9, lambda j: Cell(j.match) if j.match is not None else Cell("")),
    ("Skills you have", 30, lambda j: Cell(", ".join(j.matched_skills[:20]))),
    ("Skills missing", 30, lambda j: Cell(", ".join(j.missing_skills[:20]))),
    ("Source", 20, lambda j: Cell(j.source)),
    ("Job ID", 22, lambda j: Cell(j.external_id or j.uid)),
    ("Why flagged", 60, lambda j: Cell("\n".join(j.eligibility_notes))),
    ("Job description", 80, lambda j: Cell(j.description)),
]


def _sheet(name: str, jobs: list[Job], drop: tuple[str, ...] = ()) -> Sheet:
    cols = [c for c in _COLUMNS if c[0] not in drop]
    return Sheet(
        name=name,
        headers=[c[0] for c in cols],
        widths=[c[1] for c in cols],
        rows=[[c[2](j) for c in cols] for j in jobs],
        status_column=0,
    )


def export_jobs_xlsx(path: str, jobs: list[Job], criteria: list[tuple[str, str]] | None = None) -> dict[str, int]:
    """Write the workbook; returns the number of jobs on each sheet."""
    emailable = [j for j in jobs if j.contact]
    on_site = [j for j in jobs if not j.contact]
    sheets = [
        _sheet("Email recruiters", emailable, drop=("Apply link",)),
        _sheet("Apply on site", on_site, drop=("Recruiter email",)),
        _sheet("All jobs", jobs),
    ]
    info = [
        ("Exported", datetime.now().strftime("%Y-%m-%d %H:%M")),
        ("Jobs", str(len(jobs))),
        ("With recruiter email", str(len(emailable))),
        ("Apply on the employer's site", str(len(on_site))),
        ("Sponsorship not offered / citizens only", str(sum(1 for j in jobs if j.citizenship or j.sponsorship == "No"))),
        ("Say they sponsor", str(sum(1 for j in jobs if j.sponsorship == SPONSOR_YES))),
        ("Mention a security clearance", str(sum(1 for j in jobs if j.clearance))),
        ("", ""),
        *(criteria or []),
        ("", ""),
        ("How to use", "Use the Status drop-down to track each job. Filter any column with the arrows in the "
                       "header row. 'Why flagged' quotes the JD sentence behind each sponsorship, citizenship "
                       "or clearance flag."),
    ]
    sheets.append(Sheet(
        name="Search", headers=["Item", "Value"], widths=[36, 90],
        rows=[[Cell(k, ST_BOLD), Cell(v, ST_WRAP)] for k, v in info], filters=False,
    ))
    write_xlsx(path, sheets)
    return {"Email recruiters": len(emailable), "Apply on site": len(on_site), "All jobs": len(jobs)}
