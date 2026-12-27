"""The save program: Claude decides WHAT to write, this code
does HOW, and refuses when it is not sure.

A *plan* is JSON:

    {
      "date": "2026-11-07",            stamp date (local)
      "stamp": "close-v4-beta-3",      stamp topic; line 2 of every changed file is renewed
      "session": "account: A · surface: chat · session: 0.004",   lock holder (multi-account)
      "removes": ["exact line", ...],  lines a free edit ("write") is allowed to drop
      "ops": [ {"op": ..., ...}, ... ] applied in order
    }

Operations (every text match must be exact and occur exactly once, or the save stops):

    append   file, text                       add at the end of the file
    insert   file, heading, text[, at]        add at the end (at: "end") or start ("start") of
                                              the section under that heading line
    replace  file, old, new                   replace a text that occurs exactly once
    move     from, text, to, heading[, leave] move whole lines to the section of another page;
                                              "leave" is put in their place (short X line, summary)
    split    from, heading, to, title, scope  move a "## " section to its own page; the heading
                                              and a "moved →" line stay, the parent's Subtopics
                                              list (a plan's Subpages list) gets a line, links to the section follow it
    create   file, text                       a new file (must not exist)
    write    file, text                       free edit: the whole new content; the checker
                                              decides whether anything was lost
    cell     file, key, column, value         one cell of a markdown table (row by first cell)
    setting  key, value[, quote]              a "- key: value" line of _settings.md; quote = the
                                              user's words, only for the repair of a broken accounts
                                              line to "single"
    delete   file, text, quote                permanent deletion; quote = the user's words, which
                                              must be in a message the user typed (not a
                                              question-box answer)

Nothing is written by this module. ``run`` returns the new files and a report; the command line
(scripts/memory.py) writes them and the read-back is checked with SHA-256.
"""
import hashlib
import re
import secrets
from collections import Counter

from . import CHANNEL_STEP_FROM, SKILL_NAME, TOOL_VERSION, checker, clock, layouts, paths, settings, version
from .engine import slug

MARKERS = {
    "en": {"moved": "moved →", "parent": "Parent topic: →"},
    "tr": {"moved": "taşındı →", "parent": "Üst konu: →"},
}
SETTINGS = settings.FILE
LOCK_FILES = (".lock", ".kilit")
FREE = re.compile(r"^(?:free|serbest)\b")
SKILL_LINE = re.compile(r"^- skill:[ \t]*(.*?)[ \t]*$", re.M)


class SaveError(Exception):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- tree <-> text
def decode_tree(raw):
    """{path: bytes} -> ({path: text}, notes). Text is LF without BOM; changes are reported."""
    out, notes = {}, {}
    for path, data in raw.items():
        if path not in LOCK_FILES and (paths.dotted(path) or not path.endswith(".md")):
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise SaveError(f"{path}: not UTF-8; fix the file before saving")
        n = []
        if text.startswith("﻿"):
            text = text[1:]
            n.append("BOM removed")
        if "\r\n" in text or "\r" in text:
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            n.append("line endings → LF")
        out[path] = text
        if n:
            notes[path] = n
    return out, notes


def language(tree):
    m = re.search(r"^- language:\s*(\S+)", tree.get(SETTINGS, ""), re.M)
    if m:
        return "tr" if m.group(1) == "tr" else "en"
    return "tr" if "<!-- surum:" in tree.get(SETTINGS, "") else "en"


# ---------------------------------------------------------------- helpers
def _need(tree, path):
    if path not in tree:
        raise SaveError(f"{path}: file does not exist")
    return tree[path]


def _once(text, part, what):
    n = text.count(part)
    if n != 1:
        raise SaveError(f"{what}: text occurs {n} times, must occur exactly once: {part[:80]!r}")
    return text.index(part)


def _as_lines(text):
    """Text block -> list of lines (a final newline does not make an extra empty line)."""
    if text == "":
        return []
    return text[:-1].split("\n") if text.endswith("\n") else text.split("\n")


def _level(line):
    m = re.match(r"^(#{1,6}) ", line)
    return len(m.group(1)) if m else 0


def _heading_index(lines, heading, path):
    code = checker.code_lines(lines)
    hits = [n for n, l in enumerate(lines) if l == heading and n not in code]
    if len(hits) != 1 or not _level(heading):
        raise SaveError(f"{path}: heading {heading!r} found {len(hits)} times, must be one heading line")
    return hits[0]


def _section_end(lines, start):
    """Index of the first line after the section that starts at heading index ``start``."""
    lvl = _level(lines[start])
    code = checker.code_lines(lines)
    for n in range(start + 1, len(lines)):
        if n not in code and 0 < _level(lines[n]) <= lvl:
            return n
    return len(lines)


def _insert(text, heading, block, path, at="end"):
    lines = text.split("\n")
    h = _heading_index(lines, heading, path)
    new = _as_lines(block)
    if at == "start":
        pos = h + 1
    elif at == "end":
        pos = _section_end(lines, h)
        while pos - 1 > h and lines[pos - 1].strip() == "":
            pos -= 1
    else:
        raise SaveError(f"insert: at must be 'start' or 'end', not {at!r}")
    return "\n".join(lines[:pos] + new + lines[pos:])


def _with_subpages(text):
    """A plan page with its `## Subpages` list (SKILL.md §4): added after the summary when missing."""
    lines = text.split("\n")
    if "## Subpages" in lines:
        return text
    first = next((n for n, l in enumerate(lines) if l.startswith("## ")), len(lines))
    at = _section_end(lines, lines.index("## Summary")) if "## Summary" in lines else first
    gap = [""] if at and lines[at - 1].strip() else []
    return "\n".join(lines[:at] + gap + ["## Subpages", ""] + lines[at:])


def _remove_lines(text, block, path):
    """Remove a block of whole lines that occurs exactly once; returns (text, index)."""
    lines = text.split("\n")
    want = _as_lines(block)
    if not want:
        raise SaveError(f"{path}: empty text")
    hits = [i for i in range(len(lines) - len(want) + 1) if lines[i:i + len(want)] == want]
    if len(hits) != 1:
        raise SaveError(f"{path}: these whole lines occur {len(hits)} times, must occur once: {want[0][:80]!r}")
    i = hits[0]
    return lines[:i] + lines[i + len(want):], i


def _cell(text, key, column, value, path):
    """One cell; the columns are those of the table the row stands in (4.1.2: on a page with two
    tables the first one's header was used for both). A table goes on until the next header: the
    ledger may have an empty line before a row."""
    lines = text.split("\n")
    code = checker.code_lines(lines)
    heads = [n for n, l in enumerate(lines[:-1]) if n not in code and l.startswith("|")
             and re.match(r"^\|(\s*:?-+:?\s*\|)+\s*$", lines[n + 1])]
    if not heads:
        raise SaveError(f"{path}: no markdown table")
    rows = [n for n in range(heads[0], len(lines)) if n not in code and n not in heads and n - 1 not in heads
            and lines[n].startswith("|") and lines[n].strip().strip("|").split("|")[0].strip() == key]
    if len(rows) != 1:
        raise SaveError(f"{path}: row {key!r} found {len(rows)} times, must be once")
    r = rows[0]
    cols = [c.strip() for c in lines[max(n for n in heads if n < r)].strip().strip("|").split("|")]
    if column not in cols:
        raise SaveError(f"{path}: no column {column!r} (columns: {cols})")
    ci = cols.index(column)
    cells = lines[r].strip().strip("|").split("|")
    if len(cells) != len(cols):
        raise SaveError(f"{path}: row {key!r} has {len(cells)} cells, header has {len(cols)}")
    old = lines[r]
    cells[ci] = f" {value} "
    lines[r] = "|" + "|".join(cells) + "|"
    return "\n".join(lines), old


def _rewrite_links(tree, old_target, new_target, skip):
    """`old_target` (path#anchor) -> `new_target` everywhere outside the archive; returns changed old lines."""
    changed = []
    pat = re.compile(r"(?<![A-Za-z0-9_./-])" + re.escape(old_target) + r"(?![A-Za-z0-9-])")
    for path in sorted(tree):
        if not checker.is_active(path) or path in skip or not path.endswith(".md"):
            continue
        lines = tree[path].split("\n")
        code = checker.code_lines(lines)
        for n, l in enumerate(lines):
            if n not in code and pat.search(l):
                changed.append(l)
                lines[n] = pat.sub(new_target, l)
        tree[path] = "\n".join(lines)
    return changed


def _stamp(old_line, date, topic):
    kw = "surum" if old_line.startswith("<!-- surum:") else "updated"
    base = f"{date} {topic}"
    m = re.match(r"^<!-- (?:updated|surum): (.*) -->$", old_line or "")
    prev = m.group(1) if m else ""
    if prev == base:
        base += "-2"
    else:
        mm = re.fullmatch(re.escape(base) + r"-(\d+)", prev)
        if mm:
            base += f"-{int(mm.group(1)) + 1}"
    return f"<!-- {kw}: {base} -->"


# ---------------------------------------------------------------- the plan's shape
TEXT_FIELDS = ("file", "heading", "text", "at", "old", "new", "from", "to", "title", "scope", "key", "column",
               "quote")


CONTROL = re.compile(r"[\x00-\x1f\x7f\x85\u2028\u2029]")


def check_shape(plan):
    """Every field of the plan is checked before anything is done with it (4.1.2): the wrong type used
    to end in a traceback, and a line break or a `|` in a value broke the file it went into."""
    if not isinstance(plan, dict):
        raise SaveError("the plan must be a JSON object")
    for key in ("date", "stamp", "session"):
        if plan.get(key) is not None and not isinstance(plan[key], str):
            raise SaveError(f"the plan's {key!r} must be text, not {plan[key]!r}")
    if plan.get("date") and not checker.valid_date(plan["date"]):
        raise SaveError(f"the plan's 'date' must be a day as YYYY-MM-DD, not {plan['date']!r}")
    for key in ("stamp", "session"):
        if CONTROL.search(plan.get(key) or "") or "-->" in (plan.get(key) or ""):
            raise SaveError(f"the plan's {key!r} must be one line of plain text: {plan[key]!r}")
    removes = plan.get("removes", [])
    if not isinstance(removes, list) or not all(isinstance(l, str) for l in removes):
        raise SaveError("the plan's 'removes' must be a list of lines (text)")
    ops = plan.get("ops", [])
    if not isinstance(ops, list):
        raise SaveError("the plan's 'ops' must be a list")
    for k, op in enumerate(ops, 1):
        if not isinstance(op, dict):
            raise SaveError(f"op {k}: every operation of the plan must be a JSON object")
        where = f"op {k} ({op.get('op')})"
        for field, value in op.items():
            if field == "new" and op.get("op") == "setting":
                continue   # true: add the line
            if field in TEXT_FIELDS + ("value",) and not isinstance(value, str):
                raise SaveError(f"{where}: {field!r} must be text, not {value!r}")
        if op.get("op") in ("setting", "cell"):
            for field in ("key", "value"):
                if CONTROL.search(op.get(field, "")):
                    raise SaveError(f"{where}: {field!r} must be one line: {op[field]!r}")
            if op["op"] == "cell" and "|" in op.get("value", ""):
                raise SaveError(f"{where}: 'value' must not contain '|', it ends a table cell: {op['value']!r}")


def typed_quote(op, transcript):
    """The operation carries words the user typed (a question-box answer is not enough)."""
    quote = op.get("quote", "")
    return transcript is not None and len(quote) >= 4 and transcript.typed_by_user(quote)


def check_target(tree, path, creates, names=()):
    """The place and name of a file an operation names (4.1.2). A file that exists keeps its name."""
    why = paths.unsafe(path) or (None if path.endswith(".md") else "memory files end with .md")
    if not why and creates and path not in tree:
        why = paths.bad_new_name(path)
        twin = paths.same_but_case(path, set(tree) | set(names))
        if not why and twin:
            why = f"differs from {twin} only in capitals; Windows and macOS take them for one"
    if why:
        raise SaveError(f"{path}: {why}")


# ---------------------------------------------------------------- apply a plan
def apply(tree, plan, transcript=None, names=()):
    """Return (new tree, planned removals, events). Raises SaveError on anything unclear.
    ``names``: every path of the root, files that are not memory included."""
    t = dict(tree)
    planned = Counter(plan.get("removes", []))
    deleted = {}   # path -> the lines deleted from that file
    events = []
    lang = language(tree)
    mk = MARKERS[lang]
    for k, op in enumerate(plan.get("ops", []), 1):
        kind = op.get("op")
        where = f"op {k} ({kind})"
        try:
            for field in ("file", "from", "to"):
                if field in op:
                    check_target(t, op[field], creates=kind in ("create", "write") or (kind, field) == ("split", "to"),
                                 names=names)
            if kind == "append":
                text = _need(t, op["file"])
                block = op["text"]
                if text and not text.endswith("\n"):
                    text += "\n"
                t[op["file"]] = text + (block if block.endswith("\n") else block + "\n")
            elif kind == "insert":
                t[op["file"]] = _insert(_need(t, op["file"]), op["heading"], op["text"], op["file"], op.get("at", "end"))
            elif kind == "replace":
                text = _need(t, op["file"])
                _once(text, op["old"], f"{op['file']}")
                t[op["file"]] = text.replace(op["old"], op["new"], 1)
                gone = Counter(text.split("\n")) - Counter(t[op["file"]].split("\n"))
                planned += gone
                events += [("replaced", op["file"], l) for l in gone if l.strip()]
            elif kind == "move":
                src, dst = op["from"], op["to"]
                lines, i = _remove_lines(_need(t, src), op["text"], src)
                if op.get("leave"):
                    lines[i:i] = _as_lines(op["leave"])
                t[src] = "\n".join(lines)
                t[dst] = _insert(_need(t, dst), op["heading"], op["text"], dst, op.get("at", "end"))
                events.append(("moved", f"{src} → {dst}", f"{len(_as_lines(op['text']))} lines"))
            elif kind == "split":
                src, dst, heading = op["from"], op["to"], op["heading"]
                if dst in t:
                    raise SaveError(f"{dst}: already exists")
                if not heading.startswith("## "):
                    raise SaveError("split: heading must be a '## ' heading")
                lines = _need(t, src).split("\n")
                h = _heading_index(lines, heading, src)
                end = _section_end(lines, h)
                body_end = end
                while body_end - 1 > h and lines[body_end - 1].strip() == "":
                    body_end -= 1
                body = lines[h + 1:body_end]
                if not any(l.strip() for l in body):
                    raise SaveError(f"{src}: section {heading!r} is empty")
                anchor = slug(heading[3:])
                lines[h + 1:body_end] = [f"{mk['moved']} {dst}#{anchor}"]
                t[src] = "\n".join(lines)
                t[dst] = "\n".join([f"# {op['title']}", f"{mk['parent']} {src}", "", heading] + body) + "\n"
                plan_page = src.startswith("plans/")   # 4.1.3: before, a plan page could not be split
                t[src] = _insert(_with_subpages(t[src]) if plan_page else t[src],
                                 "## Subpages" if plan_page else "## Subtopics", f"- {dst} — {op['scope']}", src)
                changed = _rewrite_links(t, f"{src}#{anchor}", f"{dst}#{anchor}", skip={dst})
                planned += Counter(changed)
                events.append(("split", f"{src} → {dst}", f"{len(body)} lines"))
                events += [("link rewritten", "", l) for l in changed]
            elif kind == "create":
                if op["file"] in t:
                    raise SaveError(f"{op['file']}: already exists; read it and merge instead")
                if not op["text"].startswith("# "):
                    raise SaveError(f"{op['file']}: a new file starts with its '# ' title line")
                t[op["file"]] = op["text"] if op["text"].endswith("\n") else op["text"] + "\n"
                events.append(("created", op["file"], ""))
            elif kind == "write":
                t[op["file"]] = op["text"] if op["text"].endswith("\n") else op["text"] + "\n"
                events.append(("free edit", op["file"], ""))
            elif kind == "cell":
                new, old = _cell(_need(t, op["file"]), op["key"], op["column"], op["value"], op["file"])
                t[op["file"]] = new
                planned[old] += 1
            elif kind == "setting":
                text = _need(t, SETTINGS)
                pat = re.compile(rf"^- {re.escape(op['key'])}:.*$", re.M)
                hits = pat.findall(text)
                if not hits and op["key"] == "accounts":   # `- Accounts: …`: the repair finds it too
                    pat = settings.ACCOUNTS
                    hits = pat.findall(text)
                if not hits and op.get("new") is True:
                    # 4.1.1: a setting an older setup did not write (time_zone …) is added as a new
                    # line, before "- extra rules:" when there is one; only when the plan says "new"
                    line = f"- {op['key']}: {op['value']}"
                    rows = text.split("\n")
                    at = next((k for k, l in enumerate(rows) if l.startswith("- extra rules:")), None)
                    if at is None:
                        at = len(rows) - 1 if rows and rows[-1] == "" else len(rows)
                    rows.insert(at, line)
                    t[SETTINGS] = "\n".join(rows)
                    events.append(("setting", op["key"], f"(new line) → {op['value']}"))
                    continue
                if len(hits) != 1:
                    raise SaveError(f"{SETTINGS}: setting {op['key']!r} found {len(hits)} times"
                                    + (' (a setting the file does not have yet: add "new": true)' if not hits else ""))
                t[SETTINGS] = pat.sub(lambda m: f"- {op['key']}: {op['value']}", text, count=1)
                planned[hits[0]] += 1
                events.append(("setting", op["key"], f"{hits[0]} → {op['value']}"))
            elif kind == "delete":
                if not typed_quote(op, transcript):
                    raise SaveError("delete: permanent deletion needs the user's words (quote) found in a "
                                    "message the user typed (a question-box answer is not enough)")
                lines, _ = _remove_lines(_need(t, op["file"]), op["text"], op["file"])
                t[op["file"]] = "\n".join(lines)
                planned += Counter(_as_lines(op["text"]))
                deleted.setdefault(op["file"], Counter()).update(_as_lines(op["text"]))
                events += [("permanently deleted", op["file"], l) for l in _as_lines(op["text"])]
                events.append(("deletion approved by", "user", f'"{op["quote"]}"'))
            elif kind == "baseline":
                if set(op) - {"op"}:
                    raise SaveError("baseline takes no field: the program lists the problems itself (B03)")
                events.append(("baseline", paths.BASELINE, ""))
            else:
                raise SaveError(f"unknown operation {kind!r}")
        except KeyError as e:
            raise SaveError(f"{where}: missing field {e}")
        except SaveError as e:
            raise SaveError(f"{where}: {e}")
    return t, planned, deleted, events


def restamp(before, after, date, topic):
    """Renew line 2 of every changed or new .md file (archive included: logs are dated too)."""
    out = dict(after)
    for path, text in after.items():
        if not path.endswith(".md") or before.get(path) == text:
            continue
        lines = text.split("\n")
        if len(lines) > 1 and checker.is_stamp(lines[1]):
            lines[1] = _stamp(lines[1], date, topic)
        elif path not in before:
            lines.insert(1, _stamp("", date, topic))
        else:
            raise SaveError(f"{path}: line 2 is not a stamp line; fix the file first")
        out[path] = "\n".join(lines)
    return out


# ---------------------------------------------------------------- lock
def lock_file(tree):
    for name in LOCK_FILES:
        if name in tree:
            return name
    v3 = "_ayarlar.md" in tree or "<!-- surum:" in tree.get(SETTINGS, "")
    return ".kilit" if v3 else ".lock"


STARTED = re.compile(r" · (?:started|başladı): ")
CLAUDE_CODE = re.compile(r"(?:surface|yüzey): Claude Code\b")


ACCOUNT = re.compile(r"^(?:account|hesap): [^·]*?(?= · )")
NO_TIME = re.compile(r"(?<= · )(?:(?:started|başladı): )?-$")


def claude_code_line(line):
    """Y9 (4.2.0): a Claude Code line has one form, `account: -`; Claude Code looks for no account
    label, and the surface stands beside it. Before, sessions wrote `account: Claude Code` or `-`."""
    return ACCOUNT.sub("account: -", line) if CLAUDE_CODE.search(line) else line


def with_time(line, tree):
    """B04 (4.2.0): `started: -` in a held line, or `· -` at the end of a free line, becomes the
    local time with its offset; a time that is given stays as it is. (the line, a note or None)"""
    if not NO_TIME.search(line):
        return line, None
    time, note = clock.now(settings.value_of(tree.get(SETTINGS, ""), "time_zone"))
    return NO_TIME.sub(lambda m: m.group(0)[:-1] + time, line), note


def with_session_id(line):
    """A Claude Code session has no number of its own: its lock line gets an id made here (4.1.3).
    Before, two sessions that started in the same minute had the same line, and each could save
    under the other's lock or release it."""
    if not CLAUDE_CODE.search(line):
        return line
    return re.sub(r"(?<=\bsession: )-(?= ·|$)", lambda m: "cc-" + secrets.token_hex(4), line)


# K65 (4.2.0): the fields of a lock line, in this order; a field a later version adds goes at the end, and
# a reader leaves out the fields at the end it does not know (4.1.3 does not: references/multi-account.md)
LOCK_FIELDS = {"account", "hesap", "surface", "yüzey", "session", "sohbet", "oturum", "started", "başladı"}
FIELD = re.compile(r"^([^:·]+): ")


def known_fields(line):
    """The lock line without the fields at its end that this version does not know (K65)."""
    parts = line.strip().split(" · ")
    while len(parts) > 1 and FIELD.match(parts[-1]) and FIELD.match(parts[-1]).group(1) not in LOCK_FIELDS:
        parts.pop()
    return " · ".join(parts)


def holds(line, session):
    """The lock line is this session's: the same text up to `· started:`, or the whole line (4.1.2).

    A line without the start time goes on working. One with another start time is another session's:
    two Claude Code sessions differ in nothing else. Before 4.1.2 any prefix was enough.
    K65 (4.2.0): fields at the end that this version does not know are left out on both sides."""
    if not line or FREE.match(line):
        return False
    line, session = known_fields(line), known_fields(session)
    return session in (line, STARTED.split(line, maxsplit=1)[0])


def check_lock(tree, holder):
    """Multi-account memory: the lock must hold this session's line."""
    if not settings.multi(tree.get(SETTINGS, "")):
        return
    if not holder:
        raise SaveError("multi-account memory: the plan needs \"session\" (this session's lock line)")
    line = tree.get(lock_file(tree), "").strip()
    if not holds(line, holder):
        raise SaveError(f"the lock is not this session's: {line or '(no lock)'} — nothing written")
    if not CLAUDE_CODE.search(line) and not SESSION_NO.search(line):
        raise SaveError(f"the lock line of a chat needs its session number (session: 0.NNN): {line}")


LEDGER = "archive/sessions.md"
SESSION_NO = re.compile(r"(?:session|sohbet): (\d+\.\d{3})\b")
OPEN = {"open", "açık"}
RETIRED = {"closed", "emergency", "abandoned", "kapandı", "acil", "bırakıldı"}


STATUS_HEAD = {"Status", "Durum"}


def ledger_rows(text):
    """[(session number, Status cell)] of the ledger's rows. K65 (4.2.0): the Status cell is found by
    its table's header, so a column a later version adds at the end is left out; without a header,
    the last cell (as before; 4.1.3 always reads the last cell: references/multi-account.md)."""
    out, at = [], -1
    for l in text.split("\n"):
        if not (l.startswith("|") and l.rstrip().endswith("|")):
            continue
        c = [x.strip() for x in l.strip()[1:-1].split("|")]
        heads = [k for k, x in enumerate(c) if x in STATUS_HEAD]
        if heads:
            at = heads[0]
        elif re.fullmatch(r"\d+\.\d{3}", c[0]):
            out.append((c[0], c[at] if 0 <= at < len(c) else c[-1]))
    return out


def ledger_status(text, no):
    """The Status cell of session `no` in the ledger, or None when it has no row."""
    return next((status for n, status in ledger_rows(text) if n == no), None)


def check_status_words(before, after):
    """A status this save writes is one of the known words, and a retired row is not opened again (4.1.2)."""
    old = ledger_rows(before)
    for no, status in ledger_rows(after):
        if (no, status) in old:
            continue
        if status not in OPEN | RETIRED:
            raise SaveError(f"{LEDGER}: session {no}: Status {status!r} is not one of open | closed | emergency | abandoned")
        was = next((s for n, s in old if n == no and s in RETIRED), None)
        if status in OPEN and was:
            raise SaveError(f"{LEDGER}: session {no} is {was}: a retired session is not opened again")


def check_ledger(before, after, holder, fresh, repair=False):
    """Multi-account chat sessions write only while their own ledger row is open (beta.3).

    The start of a session may write the ledger alone (mark an abandoned row, append its own row);
    any other write needs this session's row with status open. A retired session (closed,
    emergency, abandoned) writes nothing. Setup creates the ledger with its own row open.
    Claude Code (session: -) has no row. Whether the memory is multi-account is read from before the
    save (4.1.2): one plan cannot switch the protection off and write. ``repair``: see accounts_repair.
    """
    if not settings.multi((after if fresh else before).get(SETTINGS, "")) or repair:
        return
    check_status_words(before.get(LEDGER, ""), after.get(LEDGER, ""))
    m = SESSION_NO.search(holder or "")
    if not m:
        return
    no = m.group(1)
    if fresh:
        if ledger_status(after.get(LEDGER, ""), no) not in OPEN:
            raise SaveError(f"setup: the new ledger needs this session's row ({no}, open); "
                            "with an empty ledger ask the user for the first chat's topic")
        return
    status = ledger_status(before.get(LEDGER, ""), no)
    if status in RETIRED and checker.unfinished_entries(before):
        return   # its own close stopped after the ledger and before status.md: it may be completed (4.1.2)
    if status in RETIRED:
        raise SaveError(f"session {no} is {status} in the ledger: a retired session writes nothing; "
                        "open a new chat")
    if status is not None and status not in OPEN:
        raise SaveError(f"{LEDGER}: session {no}: Status {status!r} is not one of open | closed | emergency | "
                        "abandoned; another session corrects it")
    others = sorted(p for p in set(before) | set(after)
                    if p != LEDGER and p not in LOCK_FILES and before.get(p) != after.get(p))
    if others and status not in OPEN:
        raise SaveError(f"session {no} has no open row in {LEDGER}: open the row first (with the user's "
                        f"approval), then save; nothing written")


def accounts_repair(before, after, plan, transcript):
    """True when this save only repairs an accounts line nobody understands (4.1.2).

    Such a line keeps the protection on, so the repair itself may not need a ledger row. Back to
    "multi" is free; "single" switches the protection off and needs words the user typed."""
    old, new = before.get(SETTINGS, ""), after.get(SETTINGS, "")
    if not settings.accounts_broken(old):
        return False
    only = [op for op in plan.get("ops", []) if op.get("op") == "setting" and op.get("key") == "accounts"]
    if not settings.multi(new) and not any(typed_quote(op, transcript) for op in only):
        raise SaveError("accounts: single switches the multi-account protection off: it needs the user's words "
                        "(quote) found in a message the user typed")
    return len(only) == len(plan["ops"]) == 1


# ---------------------------------------------------------------- whose project (4.0.2)
def skill_of(tree):
    m = SKILL_LINE.search(tree.get(SETTINGS, ""))
    return m.group(1) if m else None


def writable(raw_tree, tree):
    """Raises unless this program may write a root that exists: its layout, then its version (4.1.2)."""
    why = layouts.too_new(raw_tree)
    if why:
        raise SaveError(why)
    ver = project_version(tree)
    if version.parse(ver) and version.compare(TOOL_VERSION, ver) < 0:
        raise SaveError(f"this skill is older (v{TOOL_VERSION}) than the project (v{ver}): update the plugin")
    try:
        layout = layouts.detect(raw_tree)
    except ValueError as e:
        raise SaveError(str(e))
    if layout != layouts.CURRENT:
        raise SaveError(f"this program writes layout {layouts.CURRENT} memories only "
                        f"(found: {layout or 'unknown'}); run upgrade first")


CLOSE_HEAD = re.compile(r"^## \[\d{4}-\d{2}-\d{2}\] close \|", re.M)
UNFINISHED_CLOSE = re.compile(r"^\[\d{4}-\d{2}-\d{2}\] close \|")


def is_close(plan, tree):
    """The plan adds a close entry to a log (§9; a checkpoint or an emergency save is not one), or
    completes a close that stopped before status.md (§7.3): its entry is in the log already, and
    the plan writes status.md, which a close writes last."""
    ops = plan.get("ops", [])
    if any(op.get("op") in ("append", "create") and checker.LOG_FILE.match(str(op.get("file", "")))
           and CLOSE_HEAD.search(str(op.get("text", ""))) for op in ops):
        return True
    return (any(op.get("file") == "status.md" for op in ops)
            and any(UNFINISHED_CLOSE.match(e) for e in checker.unfinished_entries(tree)))


EMERGENCY_HEAD = re.compile(r"^## \[\d{4}-\d{2}-\d{2}\] emergency save\b", re.M)


def is_emergency(plan):
    """The plan adds an emergency save's raw entry to a log (§10; pasted or not)."""
    ops = plan.get("ops") if isinstance(plan, dict) else None
    return isinstance(ops, list) and any(
        isinstance(op, dict) and op.get("op") in ("append", "create") and checker.LOG_FILE.match(str(op.get("file", "")))
        and EMERGENCY_HEAD.search(str(op.get("text", ""))) for op in ops)


def close_kind(plan, tree):
    """What the auditor's report is asked for (B11, 4.2.0): "new" when the plan adds a close entry
    to a log, or closes a ledger row without completing one; "completion" when it finishes a close
    that stopped before status.md (§7.3): that entry is in the log already, written by the close the
    auditor belonged to; None for every other save (a checkpoint, an emergency save, a start)."""
    ops = plan.get("ops") if isinstance(plan, dict) else None
    ops = [op for op in ops if isinstance(op, dict)] if isinstance(ops, list) else []
    if any(op.get("op") in ("append", "create") and checker.LOG_FILE.match(str(op.get("file", "")))
           and CLOSE_HEAD.search(str(op.get("text", ""))) for op in ops):
        return "new"
    closes_row = any(op.get("op") == "cell" and op.get("file") == LEDGER and op.get("column") == "Status"
                     and str(op.get("value", "")).strip() == "closed" for op in ops)
    if unfinished_close(tree) and (closes_row or any(op.get("file") == "status.md" for op in ops)):
        return "completion"
    return "new" if closes_row else None


def unfinished_close(tree):
    """The heading of a close that stopped before status.md (§7.3), or None."""
    return next((e.split("\n", 1)[0] for e in checker.unfinished_entries(tree) if UNFINISHED_CLOSE.match(e)), None)


def close_settings(tree, plan):
    """The setting ops a close adds by itself (4.2.0). They are in the plan the user approves, so
    approving writes them, and nothing is proposed again once written; what the plan sets itself
    is left to the plan.
    K60: every setting of this version the project has not got, with its ready value (a value the
    plan gives, a setting op with "new": true, is written instead).
    Y12: skill_version, when it is a version older than this program's of the same MAJOR (§13.2);
    before, Claude had to raise it and the program only printed a note."""
    if SETTINGS not in tree or not is_close(plan, tree):
        return []
    have = {k for k, _v in settings.entries(tree[SETTINGS])}
    planned = {op.get("key") for op in plan.get("ops", []) if op.get("op") == "setting"}
    ops = [{"op": "setting", "key": k, "value": v, "new": True} for k, v in settings.NEW
           if k not in have and k not in planned]
    ver, mine = project_version(tree), version.parse(TOOL_VERSION)
    old = version.parse(ver)
    if "skill_version" not in planned and old and old[0] == mine[0] and old < mine:
        ops.append({"op": "setting", "key": "skill_version", "value": TOOL_VERSION})
    return ops


def close_event(event):
    """How a setting the close added by itself stands in Watch out: a line of its own (K60, Y12)."""
    _kind, key, what = event
    old, new = what.split(" → ", 1)
    if key == "skill_version":
        return ("raised", key, f"{old.split(':', 1)[1].strip()} → {new} (this skill's version, written with this close)")
    return ("new setting", f"{key}: {new}", '(ready value, written with this close; another value: a setting op with "new": true)')


def project_version(tree):
    return next((v for k, v in settings.entries(tree.get(SETTINGS, "")) if k == "skill_version"), None)


def version_notes(tree):
    ver = project_version(tree)
    if ver is None or ver == TOOL_VERSION:
        return []
    if not version.parse(ver):
        return [("skill_version", f"{ver!r} is not a version; it counts as older than this skill (v{TOOL_VERSION})")]
    return [("skill_version", f"the project says v{ver}, this skill is v{TOOL_VERSION}: raise the line at the next close")]


def check_identity(before, after):
    """A save leaves the root what it was (4.1.2): `skill_version: 5.0.0` was accepted once, and no
    skill could open the root after it. The version line may only rise to this program's version;
    the layout line is written by upgrade.py alone."""
    def lines(tree, key):
        return [l for l in tree.get(SETTINGS, "").split("\n") if l.startswith(f"- {key}:")]
    if lines(before, "layout") != lines(after, "layout"):
        raise SaveError("the layout line is not changed by a save (only upgrade.py writes it) — nothing written")
    new = lines(after, "skill_version")
    if lines(before, "skill_version") != new and new != [f"- skill_version: {TOOL_VERSION}"]:
        raise SaveError(f"skill_version can only become {TOOL_VERSION}, the version of this program "
                        f"(found: {', '.join(new) or 'no line'}) — nothing written")
    found = layouts.detect({p: t.encode("utf-8") for p, t in after.items()})
    if found != layouts.CURRENT:
        raise SaveError(f"after this save the root would be {found or 'no v4 memory'} — nothing written")


def check_skill(before, after):
    """Rule 12: this program writes only projects whose skill line names this skill.

    The one exception is the channel step (references/upgrade.md 14.7): a project of
    CHANNEL_STEP_FROM may become this skill's project in a save that changes nothing but
    _settings.md and the log. Before 4.0.2 only the instructions kept this skill out of
    beta-channel projects, which have the same layout.
    """
    old, new = skill_of(before), skill_of(after)
    if old == SKILL_NAME and new == SKILL_NAME:
        return
    if old == CHANNEL_STEP_FROM and new == SKILL_NAME:
        other = sorted(p for p in set(before) | set(after)
                       if before.get(p) != after.get(p) and p != SETTINGS
                       and p not in LOCK_FILES and not checker.LOG_FILE.match(p))
        if other:
            raise SaveError("channel step: only _settings.md and the log change in this save; also changed: "
                            + ", ".join(other) + " — nothing written")
        return
    if old != SKILL_NAME:
        raise SaveError(f"this project uses {old or 'no skill line'}; {SKILL_NAME} writes nothing to it "
                        f"(rule 12). Use that skill, or upgrade (references/upgrade.md) — nothing written")
    raise SaveError(f"the skill line would change to {new or '(none)'}; {SKILL_NAME} does not move a project "
                    "to another skill — nothing written")


# ---------------------------------------------------------------- record numbers
def check_sizes(before, after):
    """A log or evidence file never grows past its limit (40 KB, or what `limits` says): the next entry
    starts the next numbered file."""
    errs, own = [], settings.limits(after.get(SETTINGS, ""))
    for path, text in after.items():
        if not (checker.LOG_FILE.match(path) or checker.EVIDENCE_FILE.match(path)):
            continue
        size = len(text.encode("utf-8"))
        if size > settings.limit_of(path, own) and size > len(before.get(path, "").encode("utf-8")) and path in before:
            n = int(re.search(r"(\d{3,})\.md$", path).group(1))
            nxt = re.sub(r"\d{3,}\.md$", f"{n + 1:03d}.md", path)
            errs.append(("S1-archive-file-over-40-kb", f"{path}: write the new entry to {nxt} (create it, list it in the index)"))
    return errs


def size_notes(tree):
    """Core, topic, plan and source files over their limit (4.1.3). Never a refusal: a close does not
    stop for a size (SKILL.md §3); the split of §4 is due."""
    own, out = settings.limits(tree.get(SETTINGS, "")), []
    for path, text in sorted(tree.items()):
        if not path.endswith(".md") or not checker.is_active(path):
            continue
        limit, size = settings.limit_of(path, own), len(text.encode("utf-8"))
        if limit and size > limit:
            out.append(f"{path}: {size / settings.KB:.1f} KB, limit {limit / settings.KB:g} KB")
    return out


def check_records(before, after):
    errs = []
    mx = checker.max_ids(before)["T"]
    old = Counter(r for p, t in before.items() if checker.LOG_FILE.match(p) for r in checker.RECORD.findall(t))
    new = Counter(r for p, t in after.items() if checker.LOG_FILE.match(p) for r in checker.RECORD.findall(t))
    for rec, n in (new - old).items():
        if int(rec[2:]) <= mx:
            errs.append(("T3-record-number-reused", rec))
        if new[rec] > 1:
            errs.append(("T3-record-number-twice", rec))
    for path, text in after.items():
        if checker.LOG_FILE.match(path):
            for head in checker.log_headings(text) - checker.log_headings(before.get(path, "")):
                if not checker.heading_ok(head):
                    errs.append(("T3-record-heading", f"{path}: {head} (## [YYYY-MM-DD] <kind> | <topic> · T-NNNN; "
                                 "a dated heading copied into an entry gets three hashes, ### …, also in a code block)"))
    return errs


# ---------------------------------------------------------------- the order of the files
# A save that stops halfway is completed from its log entry: the log goes first, what rests on it
# follows, and status.md (`Last close`) goes last and says that the save is whole (4.1.2).
ORDER = (checker.LOG_FILE, checker.EVIDENCE_FILE, re.compile(r"(?:topics|plans|sources)/|archive/(?!sessions\.md$)"),
         re.compile(r"decisions\.md$"), re.compile(r"tried\.md$"), re.compile(r"_index\.md$"),
         re.compile(r"_settings\.md$|_instructions\.md$"), re.compile(r"archive/sessions\.md$"))


def write_order(path):
    return (len(ORDER) if path == "status.md" else
            next((n for n, pat in enumerate(ORDER) if pat.match(path)), 2)), path


# ---------------------------------------------------------------- the whole save
class Result:
    def __init__(self):
        self.errors, self.notes, self.preexisting, self.events = [], [], [], []
        self.changed = {}        # path -> bytes of every changed or new file
        self.files = {}          # what may be written: the changed files in write order, only when ok
        self.before, self.after = {}, {}
        self.baseline_held = []    # problems the memory had that .check-baseline holds (B03)
        self.standing = set()      # notes that stood before this save, unchanged (Y5)
        self.baseline_new = None   # the problems an op baseline accepts, when the plan has one
        self.no_auditor = None     # the reason given with --no-auditor (B11)

    @property
    def ok(self):
        return not self.errors


def info_notes(tree):
    """Notes about the state of the memory, not about a save: they stand until the user acts."""
    return ([("unknown setting", k) for k in settings.unknown_keys(tree.get(SETTINGS, ""))]
            + [("setting not understood", x) for x in settings.not_understood(tree.get(SETTINGS, ""))]
            + [("over its limit", x) for x in size_notes(tree)]
            + [("not a memory file (ids counted, not read)", p) for p in checker.stray_files(tree)]
            + [("a number far above the last one given; not counted", i) for i in checker.far_ids(tree)])


def note_key(note):
    """A note without its numbers: a file over its limit that grew a little is the same note (Y5)."""
    return note[0], re.sub(r"\d+(?:\.\d+)?", "#", note[1])


def run(raw_tree, plan, transcript=None):
    """raw_tree: {path: bytes} of the whole memory root. Returns a Result (nothing is written)."""
    res = Result()
    try:
        check_shape(plan)
        before, enc_notes = decode_tree(raw_tree)
        fresh = not any(p.endswith(".md") for p in before)   # setup: an empty root
        if not fresh:
            writable(raw_tree, before)
        check_lock(before, plan.get("session"))
        for key in ("date", "stamp"):
            if not plan.get(key):
                raise SaveError(f"the plan needs {key!r}")
        extra = [] if fresh else close_settings(before, plan)
        after, planned, deleted, events = apply(before, dict(plan, ops=list(plan.get("ops", [])) + extra), transcript,
                                                names=raw_tree)
        added = {op["key"] for op in extra}
        events = [close_event(e) if e[0] == "setting" and e[1] in added else e for e in events]
        if not fresh:
            check_skill(before, after)
            check_identity(before, after)
        check_ledger(before, after, plan.get("session"), fresh, accounts_repair(before, after, plan, transcript))
        if fresh:
            if layouts.detect({k: v.encode("utf-8") for k, v in after.items()}) != layouts.CURRENT:
                raise SaveError(f"setup: the new root is not a {layouts.CURRENT} memory "
                                "(create _settings.md with skill_version 4.x and the layout line)")
            check_lock(after, plan.get("session"))   # a multi-account setup takes the lock first
            if skill_of(after) != SKILL_NAME:
                raise SaveError(f"setup: the skill line must be {SKILL_NAME} (found: {skill_of(after) or 'none'})")
        after = restamp(before, after, plan["date"], plan["stamp"])
    except SaveError as e:
        res.errors.append(("refused", str(e)))
        return res
    res.before, res.after, res.events = before, after, events
    errs, notes = checker.check_save(before, after, transcript, planned, deleted)
    res.errors += errs + check_records(before, after) + check_sizes(before, after)
    res.notes += notes
    res.notes += version_notes(after)
    res.notes += info_notes(after)
    res.standing = {note_key(n) for n in info_notes(before)}
    # by count and without line numbers (4.1.2): an old problem may move, a second one like it is new
    old_root = Counter(map(checker.same_problem, checker.check_root(before)))
    for e in checker.check_root(after):
        known = old_root[checker.same_problem(e)] > 0
        old_root[checker.same_problem(e)] -= 1
        (res.preexisting if known else res.errors).append(e)
    base_old = raw_tree.get(paths.BASELINE, b"").decode("utf-8", "replace")
    res.preexisting, res.baseline_held = checker.outside_baseline(res.preexisting, checker.baseline_keys(base_old))
    if any(e[0] == "baseline" for e in events) and not res.errors:
        res.baseline_new = checker.check_root(after)   # the save adds none: a new one is refused above
    for path, n in enc_notes.items():
        if before[path] != after.get(path):
            res.notes += [("encoding", f"{path}: {x}") for x in n]
    for path in sorted(after, key=write_order):
        if after[path] != before.get(path) and path.endswith(".md"):
            res.changed[path] = after[path].encode("utf-8")
    if res.baseline_new is not None and checker.render_baseline(res.baseline_new) != base_old:
        res.changed[paths.BASELINE] = checker.render_baseline(res.baseline_new).encode("utf-8")
        res.changed = {p: res.changed[p] for p in sorted(res.changed, key=write_order)}
    if res.ok:
        res.files = dict(res.changed)
    return res


# ---------------------------------------------------------------- the confirmation list
def summary(res, full=False, brief=False):
    """Changes first, then what to watch out for: in two tiers (Y5, 4.2.0). What this save brings is
    always in full; what stood before it, unchanged, is one line with the count, unless ``full``.
    ``brief`` (B08, Y6, 4.2.0): the changes one line a file with the number of lines, and under every
    new id the words its evidence record rests on; Watch out is the same as in the long list.
    With ``secret_scan: warn`` every secret form in the list is hidden, the rest of its line is not (B09)."""
    out = [f"Changes ({len(res.changed)} files):"]
    moved_lines = Counter()
    gone_all, new_all = Counter(), Counter()
    per = {}
    for path in res.changed:
        if path == paths.BASELINE:
            continue
        b = Counter(l for l in res.before.get(path, "").split("\n") if l.strip() and not checker.is_stamp(l))
        a = Counter(l for l in res.after[path].split("\n") if l.strip() and not checker.is_stamp(l))
        per[path] = (a - b, b - a)
        new_all += a - b
        gone_all += b - a
    moved_lines = gone_all & new_all
    if res.baseline_new is not None:
        n = len(res.baseline_new)
        out.append(f"• {paths.BASELINE}: {n} problem{'s' if n != 1 else ''} accepted"
                   + ("" if paths.BASELINE in res.changed else " (as it is already)"))
        if not brief:
            out += [f"    + {checker.baseline_line(e)}" for e in res.baseline_new]
    for path, (added, removed) in per.items():
        label = "(new)" if path not in res.before else ""
        if brief:
            counts = [f"+ {n} line{'s' if n != 1 else ''}" if sign == "+" else f"− {n} line{'s' if n != 1 else ''}"
                      for sign, n in (("+", sum(added.values())), ("−", sum(removed.values()))) if n]
            out.append(f"• {path}{' ' + label if label else ''}: {', '.join(counts) or 'no line changed'}")
            if checker.LOG_FILE.match(path) or checker.EVIDENCE_FILE.match(path):
                out += [f"    + {l}" for l in added if l.startswith("## ")]
            continue
        out.append(f"• {path} {label}".rstrip())
        if checker.LOG_FILE.match(path) or checker.EVIDENCE_FILE.match(path):
            heads = [l for l in added if l.startswith("## ")]
            for h in heads:
                out.append(f"    + {h}")
            out.append(f"    + {sum(added.values())} lines")
        else:
            for l in added:
                if moved_lines[l] == 0:
                    out.append(f"    + {l}")
            for l in removed:
                if moved_lines[l] == 0:
                    out.append(f"    − {l}")
    watch = [f"• no auditor: {res.no_auditor} (no independent agent checked this close)"] if res.no_auditor else []
    bix, aix = checker.Index(res.before), checker.Index(res.after)
    for i in sorted(aix.defs):
        line = aix.canonical(i)
        if line and not bix.canonical(i):
            watch.append(f"• new {i}: {line[0][2][len('- **' + i + '** '):][:160]}")
            if brief:
                watch += [f"    {l}" for l in grounds(aix, i)]
    for i in sorted(set(aix.replaced) - set(bix.replaced)):
        by = [j for j in aix.defs for p, k, l in aix.defs[j] if k == "def" and re.search(rf"\b{i}\b", l)
              and checker.REPLACES.search(l)]
        watch.append(f"• {i} replaced by {', '.join(sorted(set(by)))}")
    for kind, where, what in res.events:
        if kind in ("moved", "split", "permanently deleted", "deletion approved by", "free edit", "setting", "new setting", "raised",
                    "replaced", "link rewritten"):
            watch.append(f"• {kind}: {where} {what}".rstrip())
    gone = gone_all - new_all
    raised = {f"- {e[1]}: {e[2].split(' → ', 1)[0]}" for e in res.events if e[0] == "raised"}   # its own line says it
    for l in gone:
        if l not in raised and not any(l == e[2] for e in res.events):
            watch.append(f"• removed: {l}")
    older = []
    for code, detail in res.notes:
        if not full and note_key((code, detail)) in res.standing:
            older.append(code)
        else:
            watch.append(f"• {code}: {detail}")
    if res.baseline_new is None:
        for code, detail in res.preexisting:
            watch.append(f"• already in the memory before this save: {code} {detail}")
        if full:
            watch += [f"• already in the memory before this save (accepted in {paths.BASELINE}): {c} {d}"
                      for c, d in res.baseline_held]
    held = len(res.baseline_held) if res.baseline_new is None and not full else 0
    if older or held:
        parts = []
        if older:
            kinds = Counter(older)
            parts.append(f"{len(older)} note{'s' if len(older) != 1 else ''} ("
                         + ", ".join(f"{k} ×{n}" for k, n in kinds.items()) + ")")
        if held:
            parts.append(f"{held} accepted problem{'s' if held != 1 else ''} in {paths.BASELINE}")
        watch.append(f"• older, unchanged by this save: {'; '.join(parts)} — add --all to the same command to see them")
    if res.errors:
        watch += [f"✗ {c}: {d}" for c, d in res.errors]
    out += ["", "Watch out:"] + (watch or ["• nothing"])
    if brief:
        out += ["", "Short list: the changed lines are not shown; add --full to the same command to see every one."]
    if settings.value_of(res.after.get(settings.FILE, ""), "secret_scan") == "warn":
        out = [checker.hide_secrets(l) for l in out]   # B09: the list does not show it either
    return "\n".join(out)


def grounds(index, i):
    """The lines of i's evidence record that it rests on (B08): every **User:** line; without one,
    the **Result:** or **Source:** lines (§5)."""
    lines = [l for _p, body in index.evidence.get(i, []) for l in body.split("\n")]
    users = [l for l in lines if l.startswith(checker.USER_LINE)]
    return users or [l for l in lines if l.startswith((checker.RESULT_LINE, checker.SOURCE_LINE))]
