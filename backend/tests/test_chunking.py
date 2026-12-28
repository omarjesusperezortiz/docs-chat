from docs_chat.chunking import chunk_markdown, load_folder

DOC = """# Timeouts

Defaults to 5 seconds.

## Disabling

Pass `timeout=None`.

```python
# this is a comment, not a heading
def f():
    return 1
```
"""


def test_each_heading_becomes_a_chunk_with_its_path():
    sections = [d.metadata["section"] for d in chunk_markdown(DOC, "timeouts.md")]
    assert sections == ["Timeouts", "Timeouts > Disabling"]


def test_comments_and_indentation_in_code_blocks_survive():
    body = chunk_markdown(DOC, "timeouts.md")[1].metadata["body"]
    assert "# this is a comment, not a heading" in body
    assert "    return 1" in body


def test_file_name_is_the_title_when_there_is_no_h1():
    chunk = chunk_markdown("Some text.", "advanced/event-hooks.md")[0]
    assert chunk.metadata["section"] == "Event Hooks"


def test_long_sections_are_split():
    text = "# Big\n\n" + "\n\n".join(["word " * 60] * 20)
    chunks = chunk_markdown(text, "big.md")
    assert len(chunks) > 1
    assert {c.metadata["section"] for c in chunks} == {"Big"}


def test_section_title_is_part_of_the_searchable_text():
    chunk = chunk_markdown(DOC, "timeouts.md")[1]
    assert chunk.page_content.startswith("Timeouts > Disabling")


def test_load_folder_uses_relative_paths(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "a.md").write_text("# A\n\nhello")
    assert load_folder(tmp_path)[0].metadata["file"] == "sub/a.md"
