"""The record of an upgrade or a language change: the map in the archive and the log entry, written by
`record` after the switch, and taken off again before a rollback (4.1.3: one code for both programs).
"""
import json
import re

from . import layouts, migrations
from .engine import Fail, counts


LOG = re.compile(r"^archive/log-(\d{3,})\.md$")
HEADING = re.compile(rb"^## \[", re.M)


def layout(lay_id):
    return {lay.ID: lay for lay in layouts.ALL}.get(lay_id)


def kind(chain):
    """"upgrade" or "language": what the map did, and the kind of its log entry."""
    language = {m.ID for m in migrations.LANGUAGE.values()}
    return "language" if all(s["id"] in language for s in chain["steps"]) else "upgrade"


def map_name(chain):
    return f"archive/{kind(chain)}-{chain['date']}.json"


def map_line(chain):
    return f"**Map:** {map_name(chain)}"


def record_entry(chain, new_tree, date, note):
    first, last = chain["steps"][0], chain["steps"][-1]
    lay = layout(last["to"])
    ver = lay.skill_version(new_tree) if lay is not None and hasattr(lay, "skill_version") else None
    title = f"upgrade | {first['from']} → {last['to']}" + (f" · skill_version {ver}" if ver else "")
    if kind(chain) == "language":
        title = f"language | {first['options']['from_language']} → {last['options']['language']}"
    lines = [f"## [{date}] {title}",
             map_line(chain) + f" · tool {chain.get('tool_version', '')}",
             "**Files:**"]
    for step in chain["steps"]:
        for e in step["files"]:
            lines.append(f"- {step['id']} {e['kind']} {e['old']} → {e['new']}")
    lines.append("**Changes per rule:** " + json.dumps(counts(chain), ensure_ascii=False, sort_keys=True))
    lines.append("**Verify:** OK: every step reverses byte for byte, every change is allowed, the result "
                 "matches, ids and links are fine, and the whole chain rolls back")
    text = "\n".join(lines) + "\n"
    if note:
        if HEADING.search(note):
            raise Fail("the note must not contain a log heading line (## [ ...)")
        text += note.decode("utf-8") if note.endswith(b"\n") else note.decode("utf-8") + "\n"
    return text.encode("utf-8")


def latest_log(tree):
    logs = sorted((int(m.group(1)), rel) for rel in tree for m in [LOG.match(rel)] if m)
    if not logs:
        raise Fail("the new root has no archive/log-NNN.md to write the record in")
    return logs[-1][1]


def add_record(new_tree, chain, date, note):
    """Files written at the switch: the map in the archive and the log with its entry."""
    name = map_name(chain)
    if name in new_tree:
        raise Fail(f"{name} already exists: the {kind(chain)} was already recorded")
    log = latest_log(new_tree)
    data = new_tree[log]
    if not data.endswith(b"\n"):
        raise Fail(f"{log} does not end with a newline; record it by hand")
    body = json.dumps(chain, ensure_ascii=False, indent=1).encode("utf-8")
    return {name: body, log: data + b"\n" + record_entry(chain, new_tree, date, note)}


def strip_record(new_tree, chain):
    """Take the entry written by `record` off the log, so the map can roll back.

    The entry must be the last one in its log; an entry written after it is a newer save,
    and rolling back would lose it."""
    tree = dict(new_tree)
    tree.pop(map_name(chain), None)
    mark = ("\n" + map_line(chain) + " ").encode("utf-8")
    for rel in sorted(tree):
        if not LOG.match(rel):
            continue
        data = tree[rel]
        if mark not in data:
            continue
        at = data.rfind(b"\n\n## [", 0, data.find(mark))
        if at < 0 or not re.match(rb"## \[\d{4}-\d{2}-\d{2}\] %s \| " % kind(chain).encode(), data[at + 2:]):
            raise Fail(f"{rel}: the {kind(chain)} entry is not where record writes it; roll back by hand")
        if HEADING.search(data, at + 3):
            raise Fail(f"{rel}: entries were written after the {kind(chain)}; rolling back would lose them. "
                       "Decide with the user (references/upgrade.md 14.6)")
        tree[rel] = data[:at + 1]
    return tree
