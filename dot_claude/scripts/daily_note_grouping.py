"""Decide where a new note's link belongs in a daily note.

A note's kind is its first tag and its parent is the note it points at.
Links of one kind share a section, and siblings sit next to each other.
"""

import collections.abc
import dataclasses
import re

HEADING = re.compile(r"^## (.+?)\s*$")
MEMBER = re.compile(r"^(?:- )?\[\[([^\]|#]+)\]\]\s*$")


@dataclasses.dataclass(frozen=True)
class NoteInfo:
    kind: str | None = None
    parent: str | None = None


@dataclasses.dataclass
class Section:
    heading: str
    start: int
    end: int
    members: list[tuple[int, str]]


Lookup = collections.abc.Callable[[str], NoteInfo]
Listed = dict[str, NoteInfo]


def parse_sections(lines: list[str]) -> list[Section]:
    sections: list[Section] = []
    for index, line in enumerate(lines):
        heading = HEADING.match(line)
        if heading:
            sections.append(Section(heading.group(1), index, len(lines), []))
            if len(sections) > 1:
                sections[-2].end = index
            continue
        member = MEMBER.match(line)
        if member and sections:
            sections[-1].members.append((index, member.group(1).strip()))
    return sections


def shares_parent(section: Section, parent: str, listed: Listed) -> bool:
    return any(listed[stem].parent == parent for _, stem in section.members)


def named_for(section: Section, kind: str) -> bool:
    return section.heading.lower() in (kind.lower(), kind.lower() + "s")


def holds_kind(section: Section, kind: str, listed: Listed) -> bool:
    stems = [stem for _, stem in section.members if listed[stem].kind == kind]
    pointed_at = {listed[stem].parent for stem in stems}
    parents = {listed[stem].parent for stem in stems if stem not in pointed_at}
    if not parents:
        return False
    dedicated_to_one_parent = len(parents) == 1 and None not in parents
    return not dedicated_to_one_parent


def choose_section(sections: list[Section], info: NoteInfo, listed: Listed) -> Section | None:
    if info.parent is not None:
        for section in sections:
            if shares_parent(section, info.parent, listed):
                return section
    if info.kind is None:
        return None
    for section in sections:
        if named_for(section, info.kind):
            return section
    for section in sections:
        if holds_kind(section, info.kind, listed):
            return section
    return None


def insert_member(
    lines: list[str], section: Section, stem: str, info: NoteInfo, listed: Listed
) -> list[str]:
    bullet = f"- [[{stem}]]"
    siblings = [
        index
        for index, member in section.members
        if info.parent is not None and listed[member].parent == info.parent
    ]
    if siblings:
        at = siblings[-1] + 1
        return lines[:at] + [bullet] + lines[at:]
    if section.members:
        at = section.members[-1][0] + 1
        return lines[:at] + [bullet] + lines[at:]
    at = section.end
    while at > section.start + 1 and not lines[at - 1].strip():
        at -= 1
    return lines[:at] + ["", bullet] + lines[at:]


def strip_trailing_blanks(lines: list[str]) -> list[str]:
    end = len(lines)
    while end and not lines[end - 1].strip():
        end -= 1
    return lines[:end]


def append_section(lines: list[str], heading: str, stem: str) -> list[str]:
    body = strip_trailing_blanks(lines)
    gap = [""] if body else []
    return body + gap + [f"## {heading}", "", f"- [[{stem}]]"]


def drop_solo_section(lines: list[str], stem: str) -> list[str]:
    """Remove the section a parent note got while nothing pointed at it."""
    for section in parse_sections(lines):
        if section.heading != stem:
            continue
        if [member for _, member in section.members] != [stem]:
            continue
        body = lines[section.start : section.end]
        if sum(1 for line in body if line.strip()) != 2:
            continue
        before = strip_trailing_blanks(lines[: section.start])
        after = lines[section.end :]
        gap = [""] if before and after else []
        return before + gap + after
    return lines


def place(lines: list[str], stem: str, info: NoteInfo, lookup: Lookup) -> list[str]:
    """Return the daily note's lines with the new note filed, or unchanged."""
    sections = parse_sections(lines)
    listed = {member: lookup(member) for s in sections for _, member in s.members}
    if stem in listed:
        return lines
    is_untyped_parent = info.kind is None and any(i.parent == stem for i in listed.values())
    if is_untyped_parent:
        return lines
    target = choose_section(sections, info, listed)
    if target is None:
        result = append_section(lines, info.kind or stem, stem)
    else:
        result = insert_member(lines, target, stem, info, listed)
    if info.parent is None:
        return result
    return drop_solo_section(result, info.parent)
