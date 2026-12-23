"""Resume reading, experience guardrails, format-preserving edits and PDF export."""

from __future__ import annotations

import copy
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime

from medhai_app.config import SCRIPT_DIR

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

try:
    import docx
    from docx.oxml.ns import qn
    from docx.text.paragraph import Paragraph
except ImportError:
    docx = None
    qn = None
    Paragraph = None

try:
    import docx2pdf
except ImportError:
    docx2pdf = None

# Parsed resumes cached by (path, mtime)
_RESUME_CACHE: dict[tuple[str, float], tuple[str, str]] = {}


# ================= Hard Guardrails: Never Alter Years of Experience or Job Roles =================

# "9+ years", "4.5 years", "10 yrs" (a decimal is read whole: "4.5" is not "5").
_YEARS_PATTERN = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d{1,2})?)\s*(\+?)\s*(years?|yrs?)\b", re.IGNORECASE)

_PROTECTED_ROLE_HEADER_PATTERNS = [
    re.compile(
        r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)?\.?\s*20\d{2}\s*(?:-|–|—|to)\s*"
        r"(?:present|current|till\s*date|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)?\.?\s*20\d{2})\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"^\s*(?:client|company|employer|role|title|designation|position|project|education|university)\s*:",
        re.IGNORECASE,
    ),
]


def detect_resume_true_years(resume_plain_text: str) -> str | None:
    """Find the candidate's true stated years of experience from the top of their resume."""
    top_chunk = resume_plain_text[:2500]
    m = _YEARS_PATTERN.search(top_chunk)
    if m:
        return f"{m.group(1)}{m.group(2)}"
    return None


def is_protected_role_or_header_line(line_text: str) -> bool:
    """Return True if `line_text` is a job role/title header, client/date line, or section heading."""
    s = line_text.strip()
    if not s:
        return True
    if len(s) < 55 and s.isupper():
        return True
    for pat in _PROTECTED_ROLE_HEADER_PATTERNS:
        if pat.search(s) and len(s) < 160:
            return True
    return False


def enforce_years_of_experience_lock(
    original_line_text: str,
    candidate_text: str,
    true_resume_years: str | None,
) -> str:
    """
    Hard Python guardrail that prevents any AI model from inflating years of experience.
    """
    orig_match = _YEARS_PATTERN.search(original_line_text or "")
    if orig_match:
        orig_num_plus = f"{orig_match.group(1)}{orig_match.group(2)}"

        def _restore_orig(m):
            return f"{orig_num_plus} {m.group(3)}"

        return _YEARS_PATTERN.sub(_restore_orig, candidate_text)

    if true_resume_years:
        true_digits = float(re.sub(r"[^\d.]", "", true_resume_years) or "0")

        def _cap_to_true(m):
            found_digits = float(m.group(1))
            if found_digits > true_digits and true_digits > 0:
                return f"{true_resume_years} {m.group(3)}"
            return m.group(0)

        return _YEARS_PATTERN.sub(_cap_to_true, candidate_text)

    return candidate_text


def iter_all_docx_paragraphs_fast(document):
    """O(N) native lxml traversal of all `<w:p>` elements in the document body and tables."""
    for p_elem in document.element.body.iter(qn("w:p")):
        yield Paragraph(p_elem, document)


def get_cached_resume_data(file_path: str) -> tuple[str, str]:
    """Return `(plain_text, numbered_lines)` for a resume file, cached by `(path, mtime)`."""
    if not file_path or not os.path.isfile(file_path):
        raise FileNotFoundError(f"Resume file not found: {file_path}")

    mtime = os.path.getmtime(file_path)
    cache_key = (os.path.abspath(file_path), mtime)
    if cache_key in _RESUME_CACHE:
        return _RESUME_CACHE[cache_key]

    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        if PdfReader is None:
            raise ImportError("Please install pypdf: pip install pypdf")
        reader = PdfReader(file_path)
        pages = [page.extract_text() or "" for page in reader.pages]
        plain = "\n".join(pages).strip()
        lines = [line.strip() for line in plain.splitlines() if line.strip()]
    elif ext == ".docx":
        if docx is None:
            raise ImportError("Please install python-docx: pip install python-docx")
        document = docx.Document(file_path)
        lines = [
            p.text.strip()
            for p in iter_all_docx_paragraphs_fast(document)
            if p.text.strip()
        ]
        plain = "\n".join(lines)
    else:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            plain = f.read().strip()
        lines = [line.strip() for line in plain.splitlines() if line.strip()]

    numbered = "\n".join(f"[Line {i+1}] {line}" for i, line in enumerate(lines))
    _RESUME_CACHE[cache_key] = (plain, numbered)
    return plain, numbered


def _normalize_ws(s: str) -> str:
    """Normalize non-breaking spaces, tabs, and smart quotes for resilient matching."""
    return (
        s.replace("\xa0", " ")
        .replace("’", "'")
        .replace("“", '"')
        .replace("”", '"')
        .replace("–", "-")
        .replace("—", "-")
        .strip()
    )


def replace_text_in_paragraph_strictly_preserving_runs(
    paragraph, target: str, replacement: str
) -> bool:
    """
    Surgically replace `target` with `replacement` inside a `python-docx` Paragraph
    WITHOUT touching paragraph styles, bullets, indentation, fonts, sizes, colors,
    or bold lead-in runs.
    """
    target = target.strip()
    replacement = replacement.strip()
    if not target or target == replacement:
        return False

    for run in paragraph.runs:
        if target in run.text:
            run.text = run.text.replace(target, replacement, 1)
            return True

    runs = paragraph.runs
    if not runs:
        return False

    full_text = "".join(r.text for r in runs)
    start_char = full_text.find(target)

    if start_char == -1:
        norm_full = _normalize_ws(full_text)
        norm_target = _normalize_ws(target)
        if norm_target and norm_target in norm_full and len(norm_full) == len(full_text):
            start_char = norm_full.find(norm_target)
            end_char = start_char + len(norm_target)
        else:
            return False
    else:
        end_char = start_char + len(target)

    run_spans = []
    curr = 0
    for idx, r in enumerate(runs):
        r_len = len(r.text)
        run_spans.append((idx, curr, curr + r_len))
        curr += r_len

    overlapping = [
        (idx, r_start, r_end)
        for idx, r_start, r_end in run_spans
        if r_end > start_char and r_start < end_char
    ]
    if not overlapping:
        return False

    first_idx, first_start, _ = overlapping[0]
    last_idx, last_start, _ = overlapping[-1]

    prefix = runs[first_idx].text[: start_char - first_start]
    suffix = runs[last_idx].text[end_char - last_start :]

    if first_idx == last_idx:
        runs[first_idx].text = prefix + replacement + suffix
    else:
        if runs[first_idx].bold and not runs[last_idx].bold:
            runs[first_idx].text = prefix
            for mid_idx in range(first_idx + 1, last_idx):
                runs[mid_idx].text = ""
            runs[last_idx].text = replacement + suffix
        else:
            runs[first_idx].text = prefix + replacement + suffix
            for clear_idx in range(first_idx + 1, last_idx + 1):
                runs[clear_idx].text = ""

    return True


def replace_line_by_index_preserving_format(paragraph, replacement: str) -> bool:
    """
    Fallback when `line_number` is known and AI provided an updated version of the line:
    preserves bold lead-in labels (`Cloud & DevOps: `) and bullet symbols (`• `).
    """
    runs = paragraph.runs
    if not runs:
        return False

    clean_repl = replacement.strip()
    if not clean_repl:
        return False

    bold_prefix_runs = []
    body_runs = []
    in_prefix = True
    for r in runs:
        if in_prefix and r.bold:
            bold_prefix_runs.append(r)
        else:
            in_prefix = False
            body_runs.append(r)

    if bold_prefix_runs and body_runs:
        prefix_str = "".join(r.text for r in bold_prefix_runs)
        if ":" in prefix_str and ":" in clean_repl:
            prefix_label = prefix_str.split(":", 1)[0].strip().lower()
            repl_label = clean_repl.split(":", 1)[0].strip().lower()
            if prefix_label == repl_label:
                clean_repl = clean_repl.split(":", 1)[1].strip()
                if not prefix_str.endswith(" "):
                    clean_repl = " " + clean_repl
        elif not prefix_str.endswith(" ") and not clean_repl.startswith(" "):
            clean_repl = " " + clean_repl

        body_runs[0].text = clean_repl
        for r in body_runs[1:]:
            r.text = ""
        return True

    orig_str = paragraph.text
    for sym in ("•\t", "• ", "● ", "▪ ", "❖ ", "➢ ", "- "):
        if orig_str.startswith(sym):
            clean_repl = sym + clean_repl.lstrip("•●▪❖➢-* \t")
            break
    else:
        clean_repl = clean_repl.lstrip("•●▪❖➢-* \t")

    runs[0].text = clean_repl
    for r in runs[1:]:
        r.text = ""
    return True


def insert_cloned_bullet_after(anchor_paragraph, new_bullet_text: str) -> bool:
    """
    Deep-clone `anchor_paragraph`'s exact OpenXML `<w:p>` element (preserving bullet
    list `<w:numPr>`, indentation `<w:ind>`, spacing `<w:spacing>`, paragraph style,
    and run font/size/color `<w:rPr>`) and insert the new bullet point immediately
    after `anchor_paragraph`.
    """
    new_text = new_bullet_text.strip()
    if not new_text:
        return False

    anchor_str = anchor_paragraph.text
    for sym in ("•\t", "• ", "● ", "▪ ", "❖ ", "➢ ", "- "):
        if anchor_str.startswith(sym):
            new_text = sym + new_text.lstrip("•●▪❖➢-* \t")
            break
    else:
        new_text = new_text.lstrip("•●▪❖➢-* \t")

    new_p_elem = copy.deepcopy(anchor_paragraph._p)
    anchor_paragraph._p.addnext(new_p_elem)
    new_para = Paragraph(new_p_elem, anchor_paragraph._parent)

    if new_para.runs:
        target_run = new_para.runs[-1]
        for r in new_para.runs:
            if not r.bold:
                target_run = r
                break
        target_run.text = new_text
        for r in list(new_para.runs):
            if r._r is not target_run._r:
                new_p_elem.remove(r._r)
    else:
        new_para.add_run(new_text)

    return True


def emp_slug(emp_type: str) -> str:
    return "C2C" if "C2C" in emp_type.upper() else "W2_FT"


def apply_surgical_edits_to_resume_copy(
    source_resume_path: str,
    employment_type: str,
    edits: list[dict],
) -> tuple[str, list[dict]]:
    """
    Copy `source_resume_path` to a clean temporary directory (keeping the exact
    original filename) and apply both `"replace"` and `"add_bullet_after"` edits,
    enforcing hard Python guardrails so years of experience, job roles/titles,
    client headers, and dates are NEVER altered!
    """
    ext = os.path.splitext(source_resume_path)[1].lower()
    if ext == ".pdf":
        raise ValueError(
            "Strict format-preserving resume updates require a Word (.docx) default resume. "
            "Please select a .docx resume or uncheck 'Update Resume'."
        )

    plain_resume, _ = get_cached_resume_data(source_resume_path)
    true_resume_years = detect_resume_true_years(plain_resume)

    temp_dir = tempfile.mkdtemp(prefix="tailored_resume_")
    tailored_path = os.path.join(temp_dir, os.path.basename(source_resume_path))
    shutil.copy2(source_resume_path, tailored_path)

    applied_edits = []

    if ext == ".docx":
        tailored_doc = docx.Document(tailored_path)
        snapshot_paras = [
            p for p in iter_all_docx_paragraphs_fast(tailored_doc) if p.text.strip()
        ]
        anchor_last_node = {}

        for item in edits:
            action = (item.get("action") or "replace").strip().lower()
            orig = (item.get("original_text") or "").strip()
            repl = (item.get("replacement_text") or "").strip()
            reason = (item.get("reason") or "").strip()
            line_num = item.get("line_number")
            try:
                line_idx = int(line_num) - 1 if line_num is not None else -1
            except (ValueError, TypeError):
                line_idx = -1

            if not repl:
                continue

            target_p = None
            if 0 <= line_idx < len(snapshot_paras):
                cand_p = snapshot_paras[line_idx]
                if not orig or orig in cand_p.text or _normalize_ws(orig) in _normalize_ws(cand_p.text):
                    target_p = cand_p

            if target_p is None and orig:
                for p in snapshot_paras:
                    if orig in p.text or _normalize_ws(orig) in _normalize_ws(p.text):
                        target_p = p
                        break

            if target_p is None and 0 <= line_idx < len(snapshot_paras):
                target_p = snapshot_paras[line_idx]

            if target_p is None:
                continue

            repl = enforce_years_of_experience_lock(
                original_line_text=target_p.text,
                candidate_text=repl,
                true_resume_years=true_resume_years,
            )

            if "add" in action or "insert" in action:
                insert_anchor = anchor_last_node.get(target_p._p, target_p)
                if insert_cloned_bullet_after(insert_anchor, repl):
                    nxt = insert_anchor._p.getnext()
                    if nxt is not None:
                        anchor_last_node[target_p._p] = Paragraph(nxt, insert_anchor._parent)
                    applied_edits.append(
                        {
                            "action": "ADDED POINT",
                            "original_text": f"After: {target_p.text[:65]}...",
                            "replacement_text": repl,
                            "reason": reason or "Added JD technical point",
                        }
                    )
            else:
                if is_protected_role_or_header_line(target_p.text):
                    continue

                replaced_ok = False
                if orig and replace_text_in_paragraph_strictly_preserving_runs(target_p, orig, repl):
                    replaced_ok = True
                elif replace_line_by_index_preserving_format(target_p, repl):
                    replaced_ok = True

                if replaced_ok:
                    applied_edits.append(
                        {
                            "action": "UPDATED SKILL/POINT",
                            "original_text": orig or target_p.text[:65],
                            "replacement_text": repl,
                            "reason": reason or "Aligned technical skill with JD",
                        }
                    )

        tailored_doc.save(tailored_path)
    else:
        with open(tailored_path, "r", encoding="utf-8", errors="ignore") as f:
            text_data = f.read()
        for item in edits:
            action = (item.get("action") or "replace").strip().lower()
            orig = (item.get("original_text") or "").strip()
            repl = (item.get("replacement_text") or "").strip()
            reason = (item.get("reason") or "").strip()
            if not orig or not repl:
                continue
            repl = enforce_years_of_experience_lock(orig, repl, true_resume_years)
            if ("add" in action or "insert" in action) and orig in text_data:
                text_data = text_data.replace(orig, f"{orig}\n• {repl.lstrip('•-* ')}", 1)
                applied_edits.append(
                    {
                        "action": "ADDED POINT",
                        "original_text": f"After: {orig[:65]}...",
                        "replacement_text": repl,
                        "reason": reason,
                    }
                )
            elif orig in text_data and orig != repl and not is_protected_role_or_header_line(orig):
                text_data = text_data.replace(orig, repl, 1)
                applied_edits.append(
                    {
                        "action": "UPDATED SKILL/POINT",
                        "original_text": orig,
                        "replacement_text": repl,
                        "reason": reason,
                    }
                )
        with open(tailored_path, "w", encoding="utf-8") as f:
            f.write(text_data)

    archive_dir = SCRIPT_DIR / "tailored_resumes"
    archive_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive_copy = (
        archive_dir / f"{emp_slug(employment_type)}_{ts}_{os.path.basename(source_resume_path)}"
    )
    n = 2
    while archive_copy.exists():  # JDs prepared in parallel can finish within the same second
        archive_copy = (
            archive_dir / f"{emp_slug(employment_type)}_{ts}_{n}_{os.path.basename(source_resume_path)}"
        )
        n += 1
    shutil.copy2(tailored_path, archive_copy)

    return tailored_path, applied_edits


def convert_docx_to_pdf_fast(docx_path: str) -> str:
    """Convert `.docx` to `.pdf` using docx2pdf, Windows Word COM, or LibreOffice."""
    if docx_path.lower().endswith(".pdf"):
        return docx_path

    pdf_path = os.path.splitext(docx_path)[0] + ".pdf"

    if docx2pdf is not None:
        try:
            docx2pdf.convert(docx_path, pdf_path)
            if os.path.isfile(pdf_path):
                return pdf_path
        except Exception:
            pass

    if os.name == "nt":
        abs_docx = os.path.abspath(docx_path).replace("'", "''")
        abs_pdf = os.path.abspath(pdf_path).replace("'", "''")
        ps_cmd = (
            "$word = New-Object -ComObject Word.Application; "
            "$word.Visible = $false; "
            f"$doc = $word.Documents.Open('{abs_docx}', $false, $true); "
            f"$doc.SaveAs([ref]'{abs_pdf}', [ref]17); "
            "$doc.Close($false); "
            "$word.Quit()"
        )
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                check=True,
                timeout=25,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if os.path.isfile(pdf_path):
                return pdf_path
        except Exception:
            pass

    try:
        subprocess.run(
            [
                "libreoffice",
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                os.path.dirname(os.path.abspath(docx_path)),
                os.path.abspath(docx_path),
            ],
            check=True,
            timeout=25,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if os.path.isfile(pdf_path):
            return pdf_path
    except Exception as exc:
        raise RuntimeError(
            f"Could not convert .docx to .pdf automatically ({exc}). "
            "Install `pip install docx2pdf` (with Microsoft Word) or uncheck 'Attach as .PDF'."
        ) from exc

    raise RuntimeError("PDF conversion did not produce an output file.")
