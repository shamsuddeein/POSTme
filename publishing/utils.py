"""Utilities for rendering markdown, TOC extraction, and document parsing."""

from __future__ import annotations

import re
import subprocess
import zipfile
from html import unescape
from io import BytesIO
from typing import Any
from xml.etree import ElementTree

import bleach
import markdown
from django.conf import settings

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover - dependency can be absent in minimal setups.
    PdfReader = None


HEADING_RE = re.compile(r"<h([1-6])[^>]*id=\"([^\"]+)\"[^>]*>(.*?)</h[1-6]>", re.IGNORECASE)
CHAPTER_RE = re.compile(r"^chapter\s+\d+[:\s].+", re.IGNORECASE)
LIST_RE = re.compile(r"^(\d+[\.\)]\s+|[-*]\s+)")
UNICODE_BULLET_RE = re.compile(r"^[•‣◦▪●]\s*")
TOC_ENTRY_RE = re.compile(r"^(.+?)\s+(\d+)$")
MARKDOWN_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*$")
SHELL_PROMPT_RE = re.compile(r"^((windows|macos)\s+)?\$\s+", re.IGNORECASE)
DANGLING_MARKER_RE = re.compile(r"^[-–—*•·]+$")
ORPHAN_LIST_MARKER_RE = re.compile(r"^(\d+[\.\)]?|[ivxlcdm]+[\.\)])$", re.IGNORECASE)
PAGE_COUNTER_RE = re.compile(r"^page\s+\d+\s+of\s+\d+$", re.IGNORECASE)
RUNNING_HEADER_RE = re.compile(r"^[A-Z0-9&(),.\- ]{18,}$")

DOCUMENT_READER_TARGET_WORDS = 650
DOCUMENT_READER_MIN_WORDS = 320


def render_markdown_to_safe_html(markdown_text: str) -> str:
    """Convert markdown into sanitized HTML to prevent XSS on article pages."""
    rendered = markdown.markdown(
        markdown_text,
        extensions=["extra", "codehilite", "toc", "sane_lists"],
    )
    cleaned = bleach.clean(
        rendered,
        tags=settings.MARKDOWN_BLEACH_ALLOWED_TAGS,
        attributes=settings.MARKDOWN_BLEACH_ALLOWED_ATTRIBUTES,
        protocols=settings.MARKDOWN_BLEACH_ALLOWED_PROTOCOLS,
        strip=True,
    )
    return bleach.linkify(cleaned)


def build_table_of_contents(html: str) -> list[dict[str, Any]]:
    """Extract heading anchors from rendered HTML for post detail navigation."""
    items: list[dict[str, Any]] = []
    for level, anchor, label in HEADING_RE.findall(html):
        text = re.sub(r"<[^>]+>", "", label)
        items.append({"level": int(level), "anchor": anchor, "label": unescape(text).strip()})
    return items


def extract_docx_text(file_bytes: bytes) -> str:
    """Read plain text from a DOCX archive safely using stdlib only."""
    try:
        with zipfile.ZipFile(BytesIO(file_bytes)) as archive:
            with archive.open("word/document.xml") as document_xml:
                tree = ElementTree.parse(document_xml)
    except (KeyError, zipfile.BadZipFile, ElementTree.ParseError):
        return ""

    namespaces = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paragraphs: list[str] = []
    for paragraph in tree.findall(".//w:p", namespaces):
        texts = [node.text for node in paragraph.findall(".//w:t", namespaces) if node.text]
        if texts:
            paragraphs.append("".join(texts).strip())
    return "\n".join(p for p in paragraphs if p)


def extract_pdf_text(file_bytes: bytes) -> str:
    """Extract readable text from text-based PDFs.

    Uses `pypdf` when available and falls back to local `pdftotext`.
    """
    if PdfReader is not None:
        try:
            reader = PdfReader(BytesIO(file_bytes))
        except Exception:  # pragma: no cover - pypdf parsing errors are file-dependent.
            reader = None

        if reader is not None:
            pages: list[str] = []
            max_pages = getattr(settings, "DOCUMENT_PDF_MAX_PAGES", 0)
            iterable_pages = reader.pages if max_pages <= 0 else reader.pages[:max_pages]
            for page in iterable_pages:
                text = (page.extract_text() or "").strip()
                if text:
                    pages.append(text)
            if pages:
                return "\n\n".join(pages)

    # Fallback to system pdftotext when pypdf is unavailable or extraction failed.
    return _extract_pdf_with_pdftotext(file_bytes)


def _extract_pdf_with_pdftotext(file_bytes: bytes) -> str:
    """Extract text from PDF bytes using local pdftotext binary."""
    try:
        result = subprocess.run(
            ["pdftotext", "-enc", "UTF-8", "-", "-"],
            input=file_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return ""
    return result.stdout.decode("utf-8", errors="ignore").strip()


def cap_document_text(text: str) -> str:
    """Apply optional extraction length cap from settings.

    Returns full text when `DOCUMENT_TEXT_MAX_CHARS=0`.
    """
    max_chars = getattr(settings, "DOCUMENT_TEXT_MAX_CHARS", 0)
    if max_chars > 0:
        return text[:max_chars]
    return text


def plain_text_to_markdown(text: str) -> str:
    """Convert extracted plain text into readable markdown-like structure.

    The goal is human-readable article flow, not a perfect PDF reconstruction.
    """

    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    output: list[str] = []
    paragraph = ""
    in_toc = False
    code_lines: list[str] = []
    marker_code_mode = False
    pending_bullet_markers = 0
    has_chapters = any(CHAPTER_RE.match(line) for line in lines if line)
    chapter_started = not has_chapters

    def flush_paragraph() -> None:
        nonlocal paragraph
        if paragraph.strip():
            output.append(paragraph.strip())
        paragraph = ""

    def flush_code_block() -> None:
        nonlocal code_lines
        if not code_lines:
            return
        language = _guess_code_fence(code_lines)
        code_block = "\n".join(code_lines)
        output.append(f"```{language}\n{code_block}\n```")
        code_lines = []

    for line in lines:
        if not chapter_started:
            if CHAPTER_RE.match(line) and not TOC_ENTRY_RE.match(line):
                chapter_started = True
            else:
                continue

        if UNICODE_BULLET_RE.match(line):
            flush_paragraph()
            normalized_line = _normalize_list_line(line)
            if normalized_line:
                output.append(normalized_line)
            else:
                pending_bullet_markers += 1
            continue

        if _is_noise_line(line):
            continue

        if not line:
            if pending_bullet_markers:
                # OCR/PDF extracts often put a blank line between bullet symbol and item text.
                # Keep the pending marker so the next text line becomes a list item.
                continue
            if in_toc:
                in_toc = False
            if marker_code_mode:
                marker_code_mode = False
            pending_bullet_markers = 0
            flush_code_block()
            flush_paragraph()
            continue

        if line.lower() == "contents":
            flush_code_block()
            flush_paragraph()
            in_toc = True
            continue

        if in_toc:
            toc_match = TOC_ENTRY_RE.match(line)
            if toc_match:
                continue
            if _looks_like_heading(line):
                continue
            # First non-TOC-looking prose means TOC ended.
            in_toc = False

        if line.lower() in {"code", "shell"}:
            flush_paragraph()
            flush_code_block()
            marker_code_mode = True
            continue

        if marker_code_mode:
            if _looks_like_heading(line) and not _looks_like_code_line(line):
                marker_code_mode = False
                flush_code_block()
            else:
                code_lines.append(line)
                continue

        if pending_bullet_markers:
            if not _is_noise_line(line):
                flush_paragraph()
                output.append(f"- {line}")
                pending_bullet_markers = max(0, pending_bullet_markers - 1)
                continue

        if _looks_like_code_line(line):
            flush_paragraph()
            code_lines.append(line)
            continue

        if code_lines:
            flush_code_block()

        if _looks_like_heading(line):
            flush_paragraph()
            output.append(f"## {line}")
            continue

        if LIST_RE.match(line):
            flush_paragraph()
            normalized_line = _normalize_list_line(line)
            if normalized_line:
                output.append(normalized_line)
            continue

        if not paragraph:
            paragraph = line
            continue

        if _should_join_line(paragraph, line):
            if paragraph.endswith("-") and line[:1].islower():
                paragraph = paragraph[:-1] + line
            else:
                paragraph = f"{paragraph} {line}"
        else:
            flush_paragraph()
            paragraph = line

    flush_code_block()
    flush_paragraph()
    cleaned = _dedupe_adjacent_lines(output)
    cleaned = _trim_leading_outline(cleaned)
    cleaned = _normalize_summary_level_table(cleaned)
    return "\n\n".join(cleaned)


def _is_noise_line(line: str) -> bool:
    """Identify low-value artifacts from PDF extraction."""
    if not line:
        return False
    if PAGE_COUNTER_RE.fullmatch(line):
        return True
    if re.fullmatch(r"\d+", line):
        return True
    if DANGLING_MARKER_RE.fullmatch(line):
        return True
    if ORPHAN_LIST_MARKER_RE.fullmatch(line):
        return True
    if line.upper() == "CONTENTS":
        return False
    marketing_snippets = (
        "this book is for sale at",
        "this version was published on",
        "this is a leanpub book",
        "all rights reserved",
    )
    lowered = line.lower()
    if any(snippet in lowered for snippet in marketing_snippets):
        return True
    # Repeated running footer/header tokens are usually all caps, short, and multi-word.
    if line.isupper() and 2 <= len(line.split()) <= 3 and len(line) <= 20:
        return True
    if RUNNING_HEADER_RE.fullmatch(line):
        words = line.split()
        if len(words) <= 9 and any(char.isdigit() for char in line):
            return True
    return False


def _looks_like_heading(line: str) -> bool:
    """Heuristic heading detector for document extraction output."""
    if not line or len(line) > 100:
        return False
    if "http://" in line or "https://" in line:
        return False
    if CHAPTER_RE.match(line):
        return True
    known_section_headings = {
        "introduction",
        "conclusion",
        "prerequisites",
        "book structure",
        "book layout",
        "community",
        "learning resources",
        "feedback",
    }
    if line.lower() in known_section_headings:
        return True
    if TOC_ENTRY_RE.match(line):
        return False
    if line.endswith((".", "?", "!")):
        return False
    words = line.split()
    if len(words) > 8:
        return False
    if any(token in line for token in ("$", "/", "\\", "==", "{", "}")):
        return False
    if words:
        title_case_words = sum(
            1
            for word in words
            if word[:1].isupper() or word.lower() in {"and", "of", "for", "to", "vs", "a", "an", "the", "in", "on"}
        )
        if title_case_words / len(words) >= 0.7:
            return True
    return False


def _should_join_line(current_paragraph: str, next_line: str) -> bool:
    """Decide whether next line is continuation of same paragraph."""
    if current_paragraph.endswith((".", "?", "!", ":", ";")):
        return False
    if next_line[:1].islower():
        return True
    if len(current_paragraph.split()) >= 10 and len(next_line.split()) >= 4:
        return True
    return False


def _dedupe_adjacent_lines(lines: list[str]) -> list[str]:
    """Remove accidental duplicate adjacent markdown lines."""
    cleaned: list[str] = []
    previous = None
    for line in lines:
        if previous is not None and previous == line:
            continue
        cleaned.append(line)
        previous = line
    return cleaned


def _trim_leading_outline(blocks: list[str]) -> list[str]:
    """Drop heading-only TOC-like lead-in before first narrative paragraph.

    PDF extraction often starts with a long outline of chapter/section titles.
    Keep the first nearby heading for context, then begin at actual prose.
    """
    if not blocks:
        return blocks

    first_narrative_idx = None
    for index, block in enumerate(blocks):
        if _is_narrative_block(block):
            first_narrative_idx = index
            break

    if first_narrative_idx in {None, 0}:
        return blocks

    start_index = first_narrative_idx
    for index in range(first_narrative_idx - 1, -1, -1):
        block = blocks[index]
        if _is_markdown_heading_block(block):
            start_index = index
            break
        if _is_narrative_block(block) or _is_markdown_code_block(block):
            break

    return blocks[start_index:]


def _normalize_summary_level_table(blocks: list[str]) -> list[str]:
    """Convert extracted 'Summary of Levels' heading grids into markdown tables."""
    if not blocks:
        return blocks

    normalized: list[str] = []
    index = 0

    while index < len(blocks):
        block = blocks[index]
        heading_text = _heading_text(block)
        if heading_text and heading_text.lower() == "summary of levels":
            normalized.append(block)
            index += 1

            heading_run: list[str] = []
            while index < len(blocks):
                candidate_heading = _heading_text(blocks[index])
                if not candidate_heading:
                    break
                heading_run.append(candidate_heading)
                index += 1

            level_header_idx = next((i for i, value in enumerate(heading_run) if value.lower() == "level"), -1)
            description_header_idx = next((i for i, value in enumerate(heading_run) if value.lower() == "description"), -1)
            labels: list[str] = []
            if (
                level_header_idx >= 0
                and description_header_idx > level_header_idx
                and description_header_idx - level_header_idx > 1
            ):
                labels = heading_run[level_header_idx + 1:description_header_idx]

            descriptions: list[str] = []
            if labels:
                while index < len(blocks) and len(descriptions) < len(labels):
                    if _heading_text(blocks[index]):
                        break
                    descriptions.append(blocks[index].strip())
                    index += 1

                table_lines = [
                    "| Level | Description |",
                    "| --- | --- |",
                ]
                for row_index, label in enumerate(labels):
                    description = descriptions[row_index] if row_index < len(descriptions) else ""
                    table_lines.append(f"| {label} | {description} |")
                normalized.append("\n".join(table_lines))
                continue

            # Fallback when pattern is not complete: keep original heading run.
            for heading in heading_run:
                normalized.append(f"## {heading}")
            continue

        normalized.append(block)
        index += 1

    return normalized


def _looks_like_code_line(line: str) -> bool:
    """Detect whether a single extracted line is likely code/shell text."""
    if not line:
        return False
    stripped = line.strip()
    if SHELL_PROMPT_RE.match(line):
        return True
    if stripped.startswith(("PS ", ">>>", "...", "Traceback", "File ")):
        return True
    if re.match(r"^(from\s+[A-Za-z0-9_.]+\s+import\s+.+|import\s+[A-Za-z0-9_.]+)$", stripped):
        return True
    if re.match(r"^(def|class)\s+[A-Za-z_][A-Za-z0-9_]*", stripped):
        return True
    if re.match(r"^(return|assert)\b", stripped):
        return True
    # Avoid false positives for narrative lines like:
    # "the print() statement has been added".
    if re.match(r"^print\s*\(", stripped):
        return True
    if re.match(r"^self\.[A-Za-z_][A-Za-z0-9_]*", stripped):
        return True
    if any(token in line for token in ("{", "}", "[]", "::", "==", "=>")):
        return True
    if stripped.endswith((".py", ".html", ".yml", ".yaml", ".js", ".ts")):
        return True
    return False


def _normalize_list_line(line: str) -> str:
    """Normalize extracted list markers into valid markdown list syntax."""
    stripped = line.strip()
    if not stripped:
        return ""
    if DANGLING_MARKER_RE.fullmatch(stripped):
        return ""
    if ORPHAN_LIST_MARKER_RE.fullmatch(stripped):
        return ""

    # Convert unicode bullet styles into markdown unordered lists.
    if UNICODE_BULLET_RE.match(stripped):
        item_text = UNICODE_BULLET_RE.sub("", stripped).strip()
        return f"- {item_text}" if item_text else ""

    # Convert "- item" / "* item" into markdown "- item".
    unordered = re.match(r"^[-*]\s*(.+)$", stripped)
    if unordered:
        item_text = unordered.group(1).strip()
        return f"- {item_text}" if item_text else ""

    # Convert "1) Item" into markdown "1. Item".
    ordered = re.match(r"^(\d+)[\.\)]\s*(.+)$", stripped)
    if ordered:
        item_text = ordered.group(2).strip()
        return f"{ordered.group(1)}. {item_text}" if item_text else ""

    return stripped


def _guess_code_fence(lines: list[str]) -> str:
    """Infer a reasonable markdown code fence language for code-like lines."""
    joined = "\n".join(lines).lower()
    if "django" in joined or "python" in joined or "def " in joined or "class " in joined:
        return "python"
    if "$ " in joined or "docker" in joined or "pip " in joined or "git " in joined:
        return "bash"
    return "text"


def _is_markdown_heading_block(block: str) -> bool:
    return bool(re.match(r"^\s{0,3}#{1,6}\s+", block))


def _heading_text(block: str) -> str | None:
    match = MARKDOWN_HEADING_RE.match(block)
    if not match:
        return None
    return match.group(1).strip()


def _is_markdown_code_block(block: str) -> bool:
    return block.strip().startswith("```")


def _is_narrative_block(block: str) -> bool:
    if not block or _is_markdown_heading_block(block) or _is_markdown_code_block(block):
        return False
    if LIST_RE.match(block):
        return False
    word_count = len(re.findall(r"\b\w+\b", block))
    has_sentence_punctuation = any(symbol in block for symbol in (". ", "? ", "! ", "; "))
    return word_count >= 10 and has_sentence_punctuation


def split_markdown_for_reader(
    markdown_text: str,
    *,
    target_words: int = DOCUMENT_READER_TARGET_WORDS,
    min_words: int = DOCUMENT_READER_MIN_WORDS,
) -> list[str]:
    """Split markdown into reader-friendly pages.

    Document extracts can be very long. This keeps public detail pages readable
    by chunking content into smaller sections while preferring heading
    boundaries.
    """
    if not markdown_text or not markdown_text.strip():
        return []

    blocks = _markdown_blocks(markdown_text)
    if not blocks:
        return []

    pages: list[str] = []
    current_blocks: list[str] = []
    current_words = 0

    for block in blocks:
        is_heading = bool(MARKDOWN_HEADING_RE.match(block))
        block_words = _markdown_word_count(block)

        if current_blocks:
            would_exceed_target = current_words + block_words > target_words
            is_clean_break = is_heading and current_words >= min_words
            is_size_break = would_exceed_target and current_words >= min_words
            if is_clean_break or is_size_break:
                pages.append("\n\n".join(current_blocks).strip())
                current_blocks = []
                current_words = 0

        current_blocks.append(block)
        if not is_heading:
            current_words += block_words

    if current_blocks:
        pages.append("\n\n".join(current_blocks).strip())

    return pages


def build_reader_page_labels(markdown_pages: list[str]) -> list[str]:
    """Build concise sidebar labels for paged document content."""
    labels: list[str] = []
    for index, page in enumerate(markdown_pages, start=1):
        label = _first_markdown_heading(page)
        if label:
            labels.append(label[:80])
        else:
            labels.append(f"Page {index}")
    return labels


def _markdown_blocks(markdown_text: str) -> list[str]:
    """Return markdown blocks split by blank lines."""
    blocks: list[str] = []
    current: list[str] = []
    for line in markdown_text.splitlines():
        normalized = line.rstrip()
        if not normalized.strip():
            if current:
                blocks.append("\n".join(current).strip())
                current = []
            continue
        current.append(normalized)
    if current:
        blocks.append("\n".join(current).strip())
    return [block for block in blocks if block]


def _markdown_word_count(markdown_block: str) -> int:
    """Estimate readable word count for markdown block."""
    cleaned = re.sub(r"[#*_`>\[\]\(\)-]", " ", markdown_block)
    return len(re.findall(r"\b\w+\b", cleaned))


def _first_markdown_heading(markdown_text: str) -> str:
    """Return first markdown heading text from the given chunk."""
    for line in markdown_text.splitlines():
        match = MARKDOWN_HEADING_RE.match(line)
        if match:
            return match.group(1).strip()
    return ""
