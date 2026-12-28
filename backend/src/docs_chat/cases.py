"""Turn logged questions into test cases for prompt-gate, with a person in the middle.

python -m docs_chat.cases draft --out drafts.json
(a person opens drafts.json and fills in `answerable` and `facts`)
python -m docs_chat.cases export drafts.json --out cases.json
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from docs_chat.log import QuestionLog, group_rows, question_key
from docs_chat.setup import LOG_FILE

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
# 20 or more characters with a digit in them: API keys and ids, but not long class names.
TOKEN = re.compile(r"\b(?=[\w-]*\d)[\w-]{20,}")


def mask(text: str) -> str:
    """Hide the obvious personal data. Names and addresses stay, so a person must still look."""
    return TOKEN.sub("[token]", EMAIL.sub("[email]", text))


def reasons(group: list[dict]) -> list[str]:
    """Why a question is worth a test case. An empty list means it is not."""
    why = []
    if any(row["vote"] == -1 for row in group):
        why.append("voted down")
    if any(row["status"] == "uncited" for row in group):
        why.append("answered without a citation")
    if any(row["status"] == "refused" for row in group):
        why.append("refused")
    if len(group) > 1:
        why.append(f"asked {len(group)} times")
    return why


def draft(rows: list[dict]) -> list[dict]:
    """One entry per question, most asked first. `rows` come newest first."""
    # Mask before grouping, so the id does not depend on the hidden part.
    rows = [{**row, "question": mask(row["question"])} for row in rows]
    entries = []
    for group in group_rows(rows):
        why = reasons(group)
        if not why:
            continue
        # Show the reviewer the worst answer. On a tie, max() keeps the newest one.
        row = max(group, key=lambda r: (r["vote"] == -1, r["status"] != "answered"))
        key = question_key(row["question"])
        entries.append(
            {
                "id": "log-" + hashlib.sha256(key.encode()).hexdigest()[:8],
                "question": row["question"],
                "why": why,
                "status": row["status"],
                "answer_given": mask(row["answer"]),
                # For a person to fill in. The answer above may be wrong, so nothing is guessed.
                "answerable": None,
                "facts": [],
                "critical": False,
                "ci": False,
                "sources": json.loads(row["sources"]),
            }
        )
    return entries


def is_usable(row: dict) -> bool:
    """False for old rows without sources, unfinished answers and answers to another question.

    The cache can give the answer of a similar question. Its sources were found for that other
    question, so they would make a misleading test case.
    """
    if row["cached_from"] and question_key(row["cached_from"]) != question_key(row["question"]):
        return False
    has_sources = json.loads(row["sources"] or "[]") != []
    return has_sources and row["status"] in ("answered", "uncited", "refused")


def is_untouched(entry: dict) -> bool:
    return entry.get("answerable") is None and entry.get("facts") == []


def find_problem(entry: dict) -> str | None:
    """Say what is wrong with a reviewed entry, or None if it can be exported."""
    facts, sources = entry.get("facts"), entry.get("sources")
    if not all(isinstance(entry.get(name), str) and entry[name] for name in ("id", "question")):
        return "`id` and `question` must be text"
    if not all(isinstance(entry.get(name), bool) for name in ("answerable", "critical", "ci")):
        return "`answerable`, `critical` and `ci` must be true or false"
    if not isinstance(sources, list) or not sources:
        return "`sources` is missing"
    if not is_list_of_groups(facts):
        return '`facts` must be a list of lists of text, like [["5", "five"], ["seconds"]]'
    if not entry["answerable"]:
        return "`facts` must be empty when `answerable` is false" if facts else None
    if not facts:
        return "`answerable` is true, so `facts` needs at least one fact"
    # prompt-gate shows the model only these sources. A fact that is not in them would ask
    # the model to use outside knowledge, which is what the prompt forbids.
    text = one_line(" ".join(source["text"] for source in sources))
    for group in facts:
        if not any(one_line(spelling) in text for spelling in group):
            return f"no source contains {group}. If the sources lack the answer, use false"
    return None


def is_list_of_groups(facts) -> bool:
    """An empty spelling is refused too: it would match every answer."""
    return isinstance(facts, list) and all(
        isinstance(group, list)
        and group
        and all(isinstance(spelling, str) and spelling.strip() for spelling in group)
        for group in facts
    )


def one_line(text: str) -> str:
    """Lower case, and no line breaks: the docs wrap their lines in the middle of a phrase."""
    return " ".join(text.lower().split())


def export(entries: list[dict]) -> list[dict]:
    """Return the reviewed entries in the prompt-gate format, or stop and list every problem."""
    reviewed = [entry for entry in entries if not is_untouched(entry)]
    problems = [f"{e.get('id')}: {problem}" for e in reviewed if (problem := find_problem(e))]
    ids = [entry.get("id") for entry in reviewed]
    # prompt-gate finds cases by id, so a repeated id would silently hide a case.
    problems += [f"{id}: this id is repeated" for id in set(ids) if ids.count(id) > 1]
    if problems:
        sys.exit("Nothing was exported. Fix these entries first:\n- " + "\n- ".join(problems))
    if not reviewed:
        sys.exit("Nothing was exported: no entry has been reviewed yet.")
    fields = ("id", "question", "answerable", "facts", "critical", "ci", "sources")
    return [{field: entry[field] for field in fields} for entry in reviewed]


def save(path: Path, data: list[dict]) -> None:
    try:
        with path.open("x", encoding="utf-8") as file:  # "x" never replaces a file
            file.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    except FileExistsError:
        sys.exit(f"{path} already exists. It may contain a review, so it was not replaced.")


def main(argv: list[str] | None = None, log_file: Path = LOG_FILE) -> None:
    parser = argparse.ArgumentParser(prog="python -m docs_chat.cases")
    commands = parser.add_subparsers(dest="command", required=True)
    draft_command = commands.add_parser("draft", help="pick logged questions to review")
    export_command = commands.add_parser("export", help="write the reviewed ones for prompt-gate")
    export_command.add_argument("drafts", type=Path)
    for command in (draft_command, export_command):
        command.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.command == "draft":
        if not log_file.exists():
            sys.exit(f"There is no question log at {log_file}")
        rows = QuestionLog(log_file).rows()
        usable = [row for row in rows if is_usable(row)]
        skipped = len(rows) - len(usable)
        print(f"Rows skipped (no own sources or no finished answer): {skipped}")
        entries = draft(usable)
        if not entries:
            sys.exit("Nothing to review, so no file was written.")
        save(args.out, entries)
        print(f"Wrote {len(entries)} drafts. Fill in `answerable` and `facts`, and look for")
        print("personal data: only e-mail addresses and long tokens are hidden.")
    else:
        try:
            entries = json.loads(args.drafts.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:  # easy to cause when editing by hand
            sys.exit(f"{args.drafts} is not valid JSON: {error}")
        cases = export(entries)
        save(args.out, cases)
        print(f"Exported {len(cases)} cases, left out {len(entries) - len(cases)} not reviewed.")


if __name__ == "__main__":
    main()
