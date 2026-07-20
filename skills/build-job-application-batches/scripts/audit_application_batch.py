#!/usr/bin/env python3
"""Audit a role-based resume and cover-letter application batch."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass
import html
import json
from pathlib import Path
import re
import sys
from typing import Iterable
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover - exercised only in incomplete runtimes
    PdfReader = None


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
TEXT_TAG = f"{{{W_NS}}}t"
PARA_TAG = f"{{{W_NS}}}p"
BREAK_TAGS = {f"{{{W_NS}}}br", f"{{{W_NS}}}cr"}

PLACEHOLDER_PATTERNS = (
    re.compile(r"\b(?:TODO|TBD|FIXME|PLACEHOLDER)\b", re.IGNORECASE),
    re.compile(r"\b(?:Lorem\s+ipsum|example@example\.com)\b", re.IGNORECASE),
    re.compile(r"\{\{[^{}\n]{1,120}\}\}"),
    re.compile(r"\$\{[^{}\n]{1,120}\}"),
    re.compile(r"<<[^<>\n]{1,120}>>"),
    re.compile(
        r"\[(?:insert|enter|your|company|employer|hiring manager|recipient|"
        r"position|job title|role|date|address|phone|email)[^\]\n]{0,80}\]",
        re.IGNORECASE,
    ),
    re.compile(
        r"<(?:insert|enter|your|company|employer|position|job title|date|"
        r"address|phone|email)[^>\n]{0,80}>",
        re.IGNORECASE,
    ),
)

LOCAL_PATH_PATTERNS = (
    re.compile(r"file:/+(?:[A-Za-z]:|/Users/|/home/)", re.IGNORECASE),
    re.compile(r"[A-Za-z]:\\Users\\", re.IGNORECASE),
)

MAX_DOCX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
MAX_DOCX_ENTRIES = 1000


@dataclass(frozen=True)
class Finding:
    code: str
    path: str
    message: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Validate role folders containing matching resume and cover-letter "
            "DOCX/PDF pairs."
        )
    )
    parser.add_argument("batch_directory", type=Path)
    parser.add_argument("--expected-roles", type=int)
    parser.add_argument("--max-resume-pages", type=int, default=1)
    parser.add_argument("--max-cover-pages", type=int, default=1)
    parser.add_argument("--min-text-chars", type=int, default=500)
    parser.add_argument(
        "--min-pair-token-overlap",
        type=float,
        default=0.85,
        help="Minimum multiset Dice overlap between each DOCX and PDF pair.",
    )
    parser.add_argument(
        "--require-text",
        action="append",
        default=[],
        help="Case-insensitive text required in every DOCX and PDF; repeatable.",
    )
    parser.add_argument(
        "--forbid-term",
        action="append",
        default=[],
        help="Case-insensitive term forbidden in every DOCX and PDF; repeatable.",
    )
    parser.add_argument(
        "--ignore-directory",
        action="append",
        default=[],
        help="Immediate child directory to ignore; repeatable. Names starting _ or . are always ignored.",
    )
    parser.add_argument("--json-out", type=Path)
    return parser.parse_args()


def relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.name


def normalized_name(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold()


def classify_document(path: Path) -> str | None:
    name = normalized_name(path.stem)
    if "cover" in name or "letter" in name:
        return "cover"
    if "resume" in name or re.search(r"(?:^|[_ -])cv(?:$|[_ -])", name):
        return "resume"
    return None


def extract_docx_text(path: Path) -> tuple[str, list[Finding]]:
    findings: list[Finding] = []
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if "word/document.xml" not in names:
                raise ValueError("word/document.xml is missing")

            infos = archive.infolist()
            if len(infos) > MAX_DOCX_ENTRIES:
                raise ValueError(
                    f"DOCX contains {len(infos)} ZIP entries; limit is {MAX_DOCX_ENTRIES}"
                )
            declared_size = sum(info.file_size for info in infos)
            if declared_size > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise ValueError(
                    "DOCX declared uncompressed content exceeds the 50 MB safety limit"
                )

            raw_parts: dict[str, bytes] = {}
            for name in names:
                if not name.endswith((".xml", ".rels")):
                    continue
                raw = archive.read(name)
                if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
                    raise ValueError(f"unsafe XML declaration found in {name}")
                raw_parts[name] = raw

            revision_names = {
                "ins",
                "del",
                "moveFrom",
                "moveTo",
                "moveFromRangeStart",
                "moveFromRangeEnd",
                "moveToRangeStart",
                "moveToRangeEnd",
                "cellIns",
                "cellDel",
                "cellMerge",
            }
            revisions_found = False
            comments_found = False

            for name, raw in raw_parts.items():
                decoded = raw.decode("utf-8", errors="ignore")
                if any(pattern.search(decoded) for pattern in LOCAL_PATH_PATTERNS):
                    findings.append(
                        Finding(
                            "DOCX_LOCAL_PATH",
                            "",
                            f"Document package exposes a local file path in {name}.",
                        )
                    )

                if not name.endswith(".xml"):
                    continue
                try:
                    xml_root = ET.fromstring(raw)
                except ET.ParseError as exc:
                    raise ValueError(f"invalid XML in {name}: {exc}") from exc
                for element in xml_root.iter():
                    local_name = element.tag.rsplit("}", 1)[-1]
                    if (
                        local_name in revision_names
                        or local_name.endswith("PrChange")
                        or local_name == "sectPrChange"
                    ):
                        revisions_found = True
                    if name.startswith("word/comments") and local_name == "comment":
                        comments_found = True

            if comments_found:
                findings.append(
                    Finding("DOCX_COMMENTS", "", "Document contains comments.")
                )
            if revisions_found:
                findings.append(
                    Finding(
                        "DOCX_TRACKED_CHANGES",
                        "",
                        "Document contains tracked changes or move revisions.",
                    )
                )

            visible_parts = [
                name
                for name in names
                if name == "word/document.xml"
                or re.fullmatch(r"word/(?:header|footer)\d+\.xml", name)
                or name in {"word/footnotes.xml", "word/endnotes.xml"}
            ]
            text_parts: list[str] = []
            for name in sorted(visible_parts):
                xml_root = ET.fromstring(raw_parts[name])
                for element in xml_root.iter():
                    if element.tag == TEXT_TAG and element.text:
                        text_parts.append(element.text)
                    elif element.tag == PARA_TAG or element.tag in BREAK_TAGS:
                        text_parts.append("\n")
            return html.unescape("".join(text_parts)), findings
    except (OSError, ValueError, ET.ParseError, zipfile.BadZipFile) as exc:
        return "", [Finding("DOCX_READ_ERROR", "", str(exc))]


def extract_pdf(path: Path) -> tuple[str, int, list[Finding]]:
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            return "", 0, [
                Finding(
                    "PDF_ENCRYPTED",
                    "",
                    "PDF is encrypted and cannot be reliably audited.",
                )
            ]
        if not reader.pages:
            return "", 0, [Finding("PDF_ZERO_PAGES", "", "PDF contains no pages.")]
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        return text, len(reader.pages), []
    except Exception as exc:  # pypdf exposes several backend-specific errors
        return "", 0, [Finding("PDF_READ_ERROR", "", str(exc))]


def normalized_tokens(text: str) -> Counter[str]:
    return Counter(re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", text.lower()))


def token_dice(left: str, right: str) -> float:
    left_tokens = normalized_tokens(left)
    right_tokens = normalized_tokens(right)
    denominator = sum(left_tokens.values()) + sum(right_tokens.values())
    if denominator == 0:
        return 0.0
    overlap = sum((left_tokens & right_tokens).values())
    return 2.0 * overlap / denominator


def placeholder_hits(text: str) -> list[str]:
    hits: list[str] = []
    for pattern in PLACEHOLDER_PATTERNS:
        match = pattern.search(text)
        if match:
            hits.append(match.group(0))
    return hits


def check_text(
    *,
    text: str,
    path: Path,
    root: Path,
    min_chars: int,
    required: Iterable[str],
    forbidden: Iterable[str],
) -> list[Finding]:
    findings: list[Finding] = []
    rel = relative(path, root)
    collapsed = re.sub(r"\s+", " ", text).strip()
    lower = collapsed.casefold()

    if len(collapsed) < min_chars:
        findings.append(
            Finding(
                "TEXT_TOO_SHORT",
                rel,
                f"Only {len(collapsed)} extractable characters; expected at least {min_chars}.",
            )
        )

    for hit in placeholder_hits(collapsed):
        findings.append(
            Finding("PLACEHOLDER", rel, f"Found probable placeholder {hit!r}.")
        )

    for index, value in enumerate(required):
        if value.casefold() not in lower:
            findings.append(
                Finding(
                    "REQUIRED_TEXT_MISSING",
                    rel,
                    f"Missing required text item {index + 1}.",
                )
            )

    for index, value in enumerate(forbidden):
        if value.casefold() in lower:
            findings.append(
                Finding(
                    "FORBIDDEN_TERM",
                    rel,
                    f"Found forbidden term item {index + 1}.",
                )
            )
    return findings


def role_directories(root: Path, ignored: set[str]) -> list[Path]:
    roles: list[Path] = []
    for child in sorted(root.iterdir(), key=lambda item: item.name.casefold()):
        if child.is_symlink() or not child.is_dir():
            continue
        if child.name.startswith(("_", ".")) or child.name in ignored:
            continue
        if any(child.glob("*.docx")) or any(child.glob("*.pdf")):
            roles.append(child)
    return roles


def audit(args: argparse.Namespace) -> tuple[dict[str, object], list[Finding]]:
    root = args.batch_directory.resolve()
    findings: list[Finding] = []

    for child in sorted(root.iterdir(), key=lambda item: item.name.casefold()):
        child_rel = relative(child, root)
        if child.is_symlink():
            try:
                target = child.resolve()
                outside = not target.is_relative_to(root)
            except OSError:
                outside = True
            findings.append(
                Finding(
                    "SYMLINK_NOT_ALLOWED",
                    child_rel,
                    "Symlinks are not audited or packaged."
                    + (" Target resolves outside the batch." if outside else ""),
                )
            )
        if child.is_file() and child.suffix.lower() in {".docx", ".pdf"}:
            findings.append(
                Finding(
                    "ROOT_DOCUMENT",
                    child_rel,
                    "DOCX/PDF artifacts must be stored in a role folder.",
                )
            )

    roles = role_directories(root, set(args.ignore_directory))

    if not roles:
        findings.append(
            Finding("NO_ROLE_FOLDERS", ".", "No role folders containing DOCX/PDF files were found.")
        )

    if args.expected_roles is not None and len(roles) != args.expected_roles:
        findings.append(
            Finding(
                "ROLE_COUNT",
                ".",
                f"Found {len(roles)} role folders; expected {args.expected_roles}.",
            )
        )

    audited_files = 0
    page_total = 0

    for role in roles:
        role_rel = relative(role, root)
        files = sorted(
            list(role.glob("*.docx")) + list(role.glob("*.pdf")),
            key=lambda item: item.name.casefold(),
        )
        by_kind_ext: dict[tuple[str, str], list[Path]] = {}
        for path in files:
            path_rel = relative(path, root)
            if path.name.startswith("~$") or path.suffix.lower() in {".tmp", ".temp"}:
                findings.append(
                    Finding("TEMPORARY_FILE", path_rel, "Temporary document found.")
                )
            for hit in placeholder_hits(path.name):
                findings.append(
                    Finding(
                        "PLACEHOLDER_IN_PATH",
                        path_rel,
                        f"Filename contains probable placeholder {hit!r}.",
                    )
                )
            kind = classify_document(path)
            if kind is None:
                findings.append(
                    Finding(
                        "UNCLASSIFIED_FILE",
                        relative(path, root),
                        "Filename does not identify a resume or cover letter.",
                    )
                )
                continue
            by_kind_ext.setdefault((kind, path.suffix.lower()), []).append(path)

        for kind in ("resume", "cover"):
            for extension in (".docx", ".pdf"):
                matches = by_kind_ext.get((kind, extension), [])
                if len(matches) != 1:
                    findings.append(
                        Finding(
                            "ARTIFACT_COUNT",
                            role_rel,
                            f"Expected exactly one {kind} {extension}; found {len(matches)}.",
                        )
                    )

            docx_matches = by_kind_ext.get((kind, ".docx"), [])
            pdf_matches = by_kind_ext.get((kind, ".pdf"), [])
            if len(docx_matches) != 1 or len(pdf_matches) != 1:
                continue

            docx_path = docx_matches[0]
            pdf_path = pdf_matches[0]
            audited_files += 2

            if docx_path.stem.casefold() != pdf_path.stem.casefold():
                findings.append(
                    Finding(
                        "PAIR_STEM_MISMATCH",
                        role_rel,
                        f"{docx_path.name!r} does not match {pdf_path.name!r}.",
                    )
                )

            docx_text, docx_findings = extract_docx_text(docx_path)
            for finding in docx_findings:
                findings.append(
                    Finding(
                        finding.code,
                        relative(docx_path, root),
                        finding.message,
                    )
                )
            findings.extend(
                check_text(
                    text=docx_text,
                    path=docx_path,
                    root=root,
                    min_chars=args.min_text_chars,
                    required=args.require_text,
                    forbidden=args.forbid_term,
                )
            )

            pdf_text, pages, pdf_findings = extract_pdf(pdf_path)
            page_total += pages
            for finding in pdf_findings:
                findings.append(
                    Finding(
                        finding.code,
                        relative(pdf_path, root),
                        finding.message,
                    )
                )
            findings.extend(
                check_text(
                    text=pdf_text,
                    path=pdf_path,
                    root=root,
                    min_chars=args.min_text_chars,
                    required=args.require_text,
                    forbidden=args.forbid_term,
                )
            )

            max_pages = (
                args.max_resume_pages if kind == "resume" else args.max_cover_pages
            )
            if pages and pages > max_pages:
                findings.append(
                    Finding(
                        "PAGE_LIMIT",
                        relative(pdf_path, root),
                        f"PDF has {pages} pages; maximum is {max_pages}.",
                    )
                )

            if docx_text and pdf_text:
                overlap = token_dice(docx_text, pdf_text)
                if overlap < args.min_pair_token_overlap:
                    findings.append(
                        Finding(
                            "PAIR_TEXT_MISMATCH",
                            role_rel,
                            f"{kind} DOCX/PDF token overlap is {overlap:.3f}; "
                            f"minimum is {args.min_pair_token_overlap:.3f}.",
                        )
                    )

    report: dict[str, object] = {
        "schema_version": 1,
        "ok": not findings,
        "root": root.name,
        "summary": {
            "roles": len(roles),
            "audited_files": audited_files,
            "pdf_pages": page_total,
            "findings": len(findings),
        },
        "findings": [asdict(finding) for finding in findings],
    }
    return report, findings


def main() -> int:
    args = parse_args()
    root = args.batch_directory

    if not root.exists() or not root.is_dir():
        print(f"error: batch directory does not exist: {root}", file=sys.stderr)
        return 2
    if PdfReader is None:
        print(
            "error: pypdf is required; use a document-capable Codex runtime or "
            "install pypdf in the active environment",
            file=sys.stderr,
        )
        return 2
    if args.expected_roles is not None and args.expected_roles < 0:
        print("error: --expected-roles must be nonnegative", file=sys.stderr)
        return 2
    if args.max_resume_pages < 1 or args.max_cover_pages < 1:
        print("error: page limits must be at least 1", file=sys.stderr)
        return 2
    if args.min_text_chars < 0:
        print("error: --min-text-chars must be nonnegative", file=sys.stderr)
        return 2
    if not 0.0 <= args.min_pair_token_overlap <= 1.0:
        print("error: --min-pair-token-overlap must be between 0 and 1", file=sys.stderr)
        return 2

    report, findings = audit(args)

    summary = report["summary"]
    print(
        "roles={roles} files={audited_files} pdf_pages={pdf_pages} findings={findings}".format(
            **summary
        )
    )
    for finding in findings:
        print(f"{finding.code}\t{finding.path}\t{finding.message}")
    print("PASS" if not findings else "FAIL")

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
