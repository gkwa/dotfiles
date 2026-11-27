# /// script
# requires-python = ">=3.12"
# dependencies = ["pyyaml"]
# ///
"""PostToolUse hook: file each newly written vault note in today's daily note."""

import datetime
import json
import pathlib
import re
import subprocess
import sys

import yaml

import daily_note_grouping

VAULT = pathlib.Path("/Users/mtm/Documents/Obsidian Vault")
DATED_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}$")
WIKILINK = re.compile(r"\[\[([^\]|#]+)")
PARENT_PROPERTIES = ("creator", "part_of")
REMINDER = (
    "New vault note {stem}: it is filed in [[{day}]] and links back to it. "
    "Run the outline-headings skill on it before finishing."
)


def new_vault_note(payload: dict) -> pathlib.Path | None:
    if payload.get("tool_name") != "Write":
        return None
    if payload.get("tool_response", {}).get("type") != "create":
        return None
    path = pathlib.Path(payload.get("tool_input", {}).get("file_path", ""))
    if path.suffix != ".md" or path.parent != VAULT:
        return None
    if DATED_NAME.match(path.stem):
        return None
    return path


def front_matter(path: pathlib.Path) -> dict:
    if not path.exists():
        return {}
    text = path.read_text()
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    try:
        meta = yaml.safe_load(text[3:end])
    except yaml.YAMLError:
        return {}
    return meta if isinstance(meta, dict) else {}


def first_tag(meta: dict) -> str | None:
    tags = meta.get("tags")
    if isinstance(tags, str) and tags.strip():
        return tags.strip()
    if isinstance(tags, list) and tags:
        return str(tags[0])
    return None


def parent_link(meta: dict) -> str | None:
    for key in PARENT_PROPERTIES:
        value = meta.get(key)
        items = value if isinstance(value, list) else [value]
        for item in items:
            match = WIKILINK.search(str(item))
            if match:
                return match.group(1).strip()
    return None


def note_info(stem: str) -> daily_note_grouping.NoteInfo:
    meta = front_matter(VAULT / f"{stem}.md")
    return daily_note_grouping.NoteInfo(kind=first_tag(meta), parent=parent_link(meta))


def add_back_link(note: pathlib.Path, day: str) -> bool:
    day_link = f"[[{day}]]"
    existing = note.read_text()
    if day_link in existing:
        return False
    if existing and not existing.endswith("\n"):
        existing += "\n"
    separator = "\n" if existing.strip() else ""
    note.write_text(f"{existing}{separator}## daily note\n\n{day_link}\n")
    return True


def file_in_daily(note: pathlib.Path, daily: pathlib.Path) -> bool:
    lines = daily.read_text().splitlines() if daily.exists() else []
    placed = daily_note_grouping.place(lines, note.stem, note_info(note.stem), note_info)
    if placed == lines:
        return False
    daily.write_text("\n".join(placed) + "\n")
    return True


def commit(paths: list[pathlib.Path], day: str) -> None:
    names = [str(p) for p in paths if p.exists()]
    subprocess.run(["git", "add", "--", *names], cwd=VAULT, check=False)
    subprocess.run(
        ["git", "commit", "--quiet", "-m", f"Link new note to daily note {day}", "--", *names],
        cwd=VAULT,
        check=False,
    )


def main() -> None:
    note = new_vault_note(json.load(sys.stdin))
    if note is None:
        return
    day = datetime.date.today().isoformat()
    daily = VAULT / f"{day}.md"
    filed = file_in_daily(note, daily)
    linked = add_back_link(note, day)
    if filed or linked:
        commit([note, daily], day)
    context = REMINDER.format(stem=note.stem, day=day)
    output = {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}}
    print(json.dumps(output))


if __name__ == "__main__":
    main()
