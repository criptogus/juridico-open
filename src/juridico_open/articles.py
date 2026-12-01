"""Conservative article segmentation; does not infer validity or consolidate text."""

import re

# Only headings at line start, never inline references such as "conforme Art. 1".
ARTICLE = re.compile(
    r"^\s*(?:#{1,6}\s+)?(?:\*\*)?Art(?:igo)?\.?\s+"
    r"(\d{1,3}(?:\.\d{3})+|\d+)(?!\.\d)(?:[º°o])?(?:[-–]([A-Za-z]{1,3}))?"
    r"(?=[\s.*:—–-]|$)",
    re.IGNORECASE,
)


def normalize_number(number: str) -> str:
    if not re.fullmatch(r"(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+)(?:-[A-Za-z]{1,3})?", number):
        raise ValueError("Use an article number such as 1 or 1-A")
    return number.replace(".", "").upper()


def body_start_line(text: str) -> int:
    """1-based line where the body starts, after any frontmatter."""
    lines = text.splitlines()
    if lines and lines[0] == "---":
        for index in range(1, len(lines)):
            if lines[index] == "---":
                return index + 2
    return 1


def extract_articles(text: str) -> list[dict]:
    lines = text.splitlines()
    body_start = body_start_line(text) - 1
    starts = []
    headings = []
    section = None
    for i, line in enumerate(lines):
        if i < body_start:
            continue
        heading = re.match(r"^#{1,6}\s+(.+)", line)
        match = ARTICLE.match(line)
        if heading and not match:
            section = heading.group(1).strip()
            headings.append(i)
        if match:
            number = match.group(1).replace(".", "") + (
                "-" + match.group(2).upper() if match.group(2) else ""
            )
            starts.append((i, number, section))
    result = []
    for pos, (start, number, section) in enumerate(starts):
        end = starts[pos + 1][0] if pos + 1 < len(starts) else len(lines)
        end = next((h for h in headings if start < h < end), end)
        while end > start and not lines[end - 1].strip():
            end -= 1
        result.append(
            dict(
                article_number=number,
                article_text="\n".join(lines[start:end]),
                line_start=start + 1,
                line_end=end,
                section=section,
            )
        )
    return result


def extract_chunks(text: str) -> list[dict]:
    """Articles plus a preamble chunk, so ementas and headings stay searchable."""
    lines = text.splitlines()
    start = body_start_line(text) - 1
    articles = extract_articles(text)
    first = articles[0]["line_start"] - 1 if articles else len(lines)
    preamble = "\n".join(lines[start:first]).strip()
    chunks = []
    if preamble:
        chunks.append(
            dict(
                article_number=None,
                article_text=preamble,
                line_start=start + 1,
                line_end=max(first, start + 1),
                section=None,
            )
        )
    chunks.extend(articles)
    return chunks
