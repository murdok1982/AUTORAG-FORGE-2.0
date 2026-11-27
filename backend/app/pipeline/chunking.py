"""Chunking semántico con procedencia completa y offsets deterministas."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

from app.contracts import Block, ChunkData, ParsedDocument
from app.core.utils import estimate_tokens

CHUNKING_VERSION = "semantic-v1"
MAX_CHARS = 2600
MIN_CHARS = 180
OVERLAP_CHARS = 400
VIRTUAL_PAGE_CHARS = 3000
SENTENCE_SPLIT = re.compile(r"(?<=[.!?;:])\s+")


@dataclass
class ChapterData:
    id: str
    doc_id: str
    idx: int
    title: str
    page_start: int | None
    page_end: int | None


@dataclass
class ChunkingResult:
    chunks: list[ChunkData] = field(default_factory=list)
    chapters: list[ChapterData] = field(default_factory=list)


def _split_long_text(text: str, max_chars: int, overlap: int) -> list[tuple[str, int, int]]:
    """Divide texto largo en ventanas con solape, respetando frases cuando es posible."""
    if len(text) <= max_chars:
        return [(text, 0, len(text))]
    pieces: list[tuple[str, int, int]] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(length, start + max_chars)
        if end < length:
            boundary = max(
                text.rfind("\n", start + max_chars // 2, end),
                text.rfind(". ", start + max_chars // 2, end),
                text.rfind("; ", start + max_chars // 2, end),
            )
            if boundary > start + MIN_CHARS:
                end = boundary + 1
        window = text[start:end].strip()
        if window:
            leading = len(text[start:end]) - len(text[start:end].lstrip())
            trailing = len(text[start:end]) - len(text[start:end].rstrip())
            pieces.append((window, start + leading, end - trailing))
        if end >= length:
            break
        start = max(end - overlap, start + 1)
    return pieces


class Chunker:
    def __init__(
        self,
        *,
        max_chars: int = MAX_CHARS,
        overlap: int = OVERLAP_CHARS,
        version: str = CHUNKING_VERSION,
    ) -> None:
        self.max_chars = max_chars
        self.overlap = overlap
        self.version = version

    def chunk(
        self, doc_id: str, parsed: ParsedDocument, *, doc_version: int = 1
    ) -> ChunkingResult:
        chunks: list[ChunkData] = []
        chapters: list[ChapterData] = []
        chapter_id: str | None = None
        chapter_title: str | None = None
        chapter_start_page: int | None = None
        section_path: list[str] = []
        buffer: list[tuple[str, int, int, int | None]] = []
        buffer_start = 0
        buffer_end = 0
        cursor = 0
        ordinal = 0
        heading_prefix: str = ""

        def virtual(page: int | None, offset: int) -> int:
            return page if page is not None else offset // VIRTUAL_PAGE_CHARS + 1

        def ensure_chapter(block: Block, offset: int) -> None:
            nonlocal chapter_id, chapter_title, chapter_start_page
            if chapter_title is None or (block.kind == "heading" and block.level <= 1):
                chapter_title = block.text
                chapter_start_page = virtual(block.page, offset)
                chapter_index = len(chapters)
                chapter_id = f"chap_{doc_id[-12:]}_{chapter_index + 1}"
                chapters.append(
                    ChapterData(
                        id=chapter_id,
                        doc_id=doc_id,
                        idx=chapter_index,
                        title=chapter_title[:300],
                        page_start=chapter_start_page,
                        page_end=chapter_start_page,
                    )
                )
            elif chapters:
                chapters[-1].page_end = max(
                    chapters[-1].page_end or 0, virtual(block.page, offset)
                )

        def flush() -> None:
            nonlocal buffer, ordinal, buffer_start, buffer_end, heading_prefix
            if not buffer:
                return
            content = "\n\n".join(item[0] for item in buffer).strip()
            if heading_prefix:
                content = f"{heading_prefix}\n\n{content}".strip()
            if len(content) < 12:
                buffer = []
                return
            page_start = virtual(buffer[0][3], buffer_start)
            page_end = virtual(buffer[-1][3], buffer_end)
            section = " › ".join(section_path) if section_path else chapter_title
            for window, start_offset, end_offset in _split_long_text(
                content, self.max_chars, self.overlap
            ):
                content_hash = hashlib.sha256(window.encode("utf-8")).hexdigest()
                chunk_id = (
                    "chk_"
                    + hashlib.sha256(
                        f"{doc_id}:{ordinal}:{content_hash}".encode()
                    ).hexdigest()[:24]
                )
                chunks.append(
                    ChunkData(
                        id=chunk_id,
                        doc_id=doc_id,
                        version=doc_version,
                        chapter_id=chapter_id,
                        section=section,
                        page_start=page_start,
                        page_end=page_end,
                        chunk_type="text",
                        char_start=buffer_start + start_offset,
                        char_end=buffer_start + end_offset,
                        token_count=estimate_tokens(window),
                        content_hash=content_hash,
                        parser_version=parsed.parser_version,
                        chunking_version=self.version,
                        ordinal=ordinal,
                        content=window,
                    )
                )
                ordinal += 1
            buffer = []
            buffer_start = 0
            buffer_end = 0
            heading_prefix = ""

        for block in parsed.blocks:
            text = block.text.strip()
            if not text:
                continue
            start = cursor
            end = cursor + len(text)
            cursor = end + 2
            if block.kind == "heading":
                flush()
                level = max(1, min(block.level or 1, 6))
                section_path = section_path[: level - 1]
                while len(section_path) < level - 1:
                    section_path.append("")
                section_path.append(text)
                ensure_chapter(block, start)
                heading_prefix = text
                buffer_start = start
                buffer_end = end
                continue
            ensure_chapter(block, start)
            if block.kind in {"table", "formula", "figure", "code"}:
                flush()
                content = text
                content_hash = hashlib.sha256(content.encode()).hexdigest()
                chunk_id = (
                    "chk_"
                    + hashlib.sha256(f"{doc_id}:{ordinal}:{content_hash}".encode()).hexdigest()[:24]
                )
                chunks.append(
                    ChunkData(
                        id=chunk_id,
                        doc_id=doc_id,
                        version=doc_version,
                        chapter_id=chapter_id,
                        section=" › ".join(section_path) if section_path else chapter_title,
                        page_start=virtual(block.page, start),
                        page_end=virtual(block.page, end),
                        chunk_type=block.kind,
                        char_start=start,
                        char_end=end,
                        token_count=estimate_tokens(content),
                        content_hash=content_hash,
                        parser_version=parsed.parser_version,
                        chunking_version=self.version,
                        ordinal=ordinal,
                        content=content,
                    )
                )
                ordinal += 1
                continue
            if not buffer:
                buffer_start = start
            buffer.append((text, start, end, block.page))
            buffer_end = end
            joined = sum(len(item[0]) for item in buffer)
            if joined >= self.max_chars:
                flush()
        flush()
        if chapters:
            last_page = max((chunk.page_end or 1) for chunk in chunks) if chunks else 1
            chapters[-1].page_end = max(chapters[-1].page_end or 1, last_page)
        return ChunkingResult(chunks=chunks, chapters=chapters)

    @staticmethod
    def chapters_to_rows(chapters: list[ChapterData]) -> list[dict[str, Any]]:
        return [
            {
                "id": chapter.id,
                "doc_id": chapter.doc_id,
                "idx": chapter.idx,
                "title": chapter.title,
                "page_start": chapter.page_start,
                "page_end": chapter.page_end,
            }
            for chapter in chapters
        ]
