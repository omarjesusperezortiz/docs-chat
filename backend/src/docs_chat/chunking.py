"""Split markdown files into chunks that remember which section they came from."""

import re
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

HEADING = re.compile(r"^(#{1,6})\s+(.+)$")

by_size = RecursiveCharacterTextSplitter.from_language(
    "markdown", chunk_size=1200, chunk_overlap=150
)


def split_by_heading(text: str, title: str) -> list[tuple[str, str]]:
    """Return (section path, body) pairs, e.g. ("Timeouts > Disabling", "Pass ...").

    LangChain's MarkdownHeaderTextSplitter does this too, but it removes the
    indentation inside code blocks, which breaks every Python example.
    """
    sections: list[tuple[str, str]] = []
    path = [title]  # used until (or unless) the file has its own "# Title"
    lines: list[str] = []
    in_code = False

    def close_section():
        body = "\n".join(lines).strip()
        if body:
            sections.append((" > ".join(path), body))
        lines.clear()

    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        heading = None if in_code else HEADING.match(line)
        if heading:
            close_section()
            level = len(heading[1])
            path = path[: level - 1] + [heading[2].strip()]
        else:
            lines.append(line)
    close_section()
    return sections


def chunk_markdown(text: str, file: str) -> list[Document]:
    """One chunk per section; sections over 1200 characters are split again."""
    title = Path(file).stem.replace("-", " ").replace("_", " ").title()
    return [
        Document(
            # The section title is searchable too: it often holds the key word.
            page_content=f"{section}\n\n{body}",
            metadata={"file": file, "section": section, "body": body},
        )
        for section, whole_body in split_by_heading(text, title)
        for body in by_size.split_text(whole_body)
    ]


def load_folder(folder: str | Path) -> list[Document]:
    folder = Path(folder)
    chunks = []
    for path in sorted(folder.rglob("*.md")):
        file = path.relative_to(folder).as_posix()
        chunks += chunk_markdown(path.read_text(encoding="utf-8"), file)
    return chunks
