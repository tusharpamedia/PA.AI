import re
from dataclasses import dataclass

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")


@dataclass
class ChunkDraft:
    index: int
    heading: str
    text: str
    start_line: int
    end_line: int


def split_markdown(markdown: str, max_chars: int = 3500) -> list[ChunkDraft]:
    """Split Markdown into passage chunks without dropping text.

    Chunks cover the original lines in order. Headings stay with the section
    they introduce. A single oversized block is split by line, which keeps the
    characters instead of truncating them.
    """
    if markdown == "":
        return []
    lines = markdown.split("\n")
    sections = _sections(lines)
    drafts: list[ChunkDraft] = []
    for heading, start, end in sections:
        pieces = _pack_section(lines[start:end], max_chars)
        for piece_start, piece_end in pieces:
            absolute_start = start + piece_start
            absolute_end = start + piece_end
            text = "\n".join(lines[absolute_start:absolute_end])
            drafts.append(
                ChunkDraft(
                    index=len(drafts),
                    heading=heading,
                    text=text,
                    start_line=absolute_start + 1,
                    end_line=absolute_end,
                )
            )
    return drafts


def _sections(lines: list[str]) -> list[tuple[str, int, int]]:
    boundaries: list[tuple[int, str]] = []
    in_fence = False
    for index, line in enumerate(lines):
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = HEADING_RE.match(line)
        if match:
            boundaries.append((index, match.group(2).strip()))
    if not boundaries:
        return [("", 0, len(lines))]
    sections: list[tuple[str, int, int]] = []
    if boundaries[0][0] > 0:
        sections.append(("", 0, boundaries[0][0]))
    for position, (start, heading) in enumerate(boundaries):
        end = boundaries[position + 1][0] if position + 1 < len(boundaries) else len(lines)
        sections.append((heading, start, end))
    return sections


def _pack_section(section_lines: list[str], max_chars: int) -> list[tuple[int, int]]:
    if not section_lines:
        return []
    blocks = _blocks(section_lines)
    packed: list[tuple[int, int]] = []
    current_start: int | None = None
    current_end: int | None = None
    current_len = 0

    def flush() -> None:
        nonlocal current_start, current_end, current_len
        if current_start is not None and current_end is not None:
            packed.append((current_start, current_end))
        current_start = None
        current_end = None
        current_len = 0

    for block_start, block_end in blocks:
        block_len = len("\n".join(section_lines[block_start:block_end]))
        if block_len > max_chars:
            flush()
            packed.extend(_split_long_block(section_lines, block_start, block_end, max_chars))
            continue
        if current_start is not None and current_len + block_len + 1 > max_chars:
            flush()
        if current_start is None:
            current_start = block_start
            current_len = block_len
        else:
            current_len += block_len + 1
        current_end = block_end
    flush()
    return packed


def _blocks(section_lines: list[str]) -> list[tuple[int, int]]:
    blocks: list[tuple[int, int]] = []
    index = 0
    total = len(section_lines)
    while index < total:
        line = section_lines[index]
        if line.startswith("```"):
            end = index + 1
            while end < total and not section_lines[end].startswith("```"):
                end += 1
            if end < total:
                end += 1
            blocks.append((index, end))
            index = end
            continue
        if line.strip() == "":
            end = index + 1
            while end < total and section_lines[end].strip() == "":
                end += 1
            blocks.append((index, end))
            index = end
            continue
        end = index + 1
        while (
            end < total
            and section_lines[end].strip() != ""
            and not section_lines[end].startswith("```")
        ):
            end += 1
        blocks.append((index, end))
        index = end
    return blocks


def _split_long_block(
    section_lines: list[str],
    block_start: int,
    block_end: int,
    max_chars: int,
) -> list[tuple[int, int]]:
    pieces: list[tuple[int, int]] = []
    cursor = block_start
    while cursor < block_end:
        size = 0
        end = cursor
        while end < block_end:
            addition = len(section_lines[end]) + (1 if end > cursor else 0)
            if end > cursor and size + addition > max_chars:
                break
            size += addition
            end += 1
        if end == cursor:
            end = cursor + 1
        pieces.append((cursor, end))
        cursor = end
    return pieces
