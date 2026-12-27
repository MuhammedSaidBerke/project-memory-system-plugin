"""The audit's scan (SKILL.md §11, references/audit.md; 4.2.0): what code can find, as a report.

Before, Claude scanned these by hand at every audit. Nothing here changes a file or refuses
anything: the findings are shown, and what the user approves is done with the close rules.
`memory.py check` keeps the rules a save must keep; this module only looks for what is due.
"""
import re
from collections import defaultdict
from datetime import datetime, timedelta

from . import checker, paths, settings

KB = settings.KB
CORE = ("_settings.md", "status.md", "decisions.md", "tried.md", "_index.md")
CORE_TARGET = 30 * KB   # SKILL.md §3
DUE = 0.8               # a page past 80% of its limit splits at the next close (§4)
SPLIT_BYTES, SPLIT_ITEMS = 3 * KB, 5
MAX_DEPTH = 4           # B16: deeper pages are named, not refused
LEDGER_DAYS, LOCK_HOURS = 7, 2
# the standard sections of a page (§5): they never split off
STANDARD = re.compile(r"^(?:summary|özet|ozet|subtopics|subpages|alt konular|alt sayfalar|decisions \(detail\)|"
                      r"tried, did not work \(detail\)|open questions \(detail\))\s*$", re.I)
PARENT = re.compile(r"^(?:Parent topic|Üst konu):\s*→\s*([^\s#]+\.md)")
MOVED = re.compile(r"(?:moved|taşındı) →")
PAGE_FOLDERS = ("topics/", "plans/")
LEDGER = "archive/sessions.md"
UNSTAMPED = {"_instructions.md"}   # the text pasted into the Project instructions: its template has no stamp


def findings(tree, today, now):
    """[(kind, text)] for a text tree. ``today``: YYYY-MM-DD; ``now``: YYYY-MM-DDTHH:MM[+HH:MM]."""
    out = []
    out += sizes(tree)
    out += [("stamp", p) for p, t in sorted(tree.items()) if memory_md(p) and p not in UNSTAMPED and not stamped(t)]
    out += listing(tree)
    out += split_candidates(tree)
    out += general(tree)
    out += same_lines(tree)
    out += ledger(tree, today)
    out += lock(tree, now)
    out += [("depth", f"{p}: {depth(p)} levels (more than {MAX_DEPTH})") for p in sorted(pages(tree)) if depth(p) > MAX_DEPTH]
    return out


def memory_md(path):
    return path.endswith(".md") and paths.is_memory(path)


def stamped(text):
    lines = text.split("\n")
    return len(lines) > 1 and checker.is_stamp(lines[1])


def pages(tree):
    return [p for p in tree if p.endswith(".md") and p.startswith(PAGE_FOLDERS) and paths.is_memory(p)]


def depth(path):
    """topics/a.md is 1, topics/a/b.md 2."""
    return path.count("/")


def parent_of(path):
    """The page a subpage hangs under: topics/a/b.md -> topics/a.md; a top page has none."""
    folder = path.rsplit("/", 1)[0]
    return folder + ".md" if "/" in folder else None


# ---------------------------------------------------------------- sizes
def sizes(tree):
    own, out = settings.limits(tree.get(settings.FILE, "")), []
    for path, text in sorted(tree.items()):
        if not path.endswith(".md") or not checker.is_active(path):
            continue
        limit, size = settings.limit_of(path, own), len(text.encode("utf-8"))
        if limit and size >= DUE * limit:
            out.append(("size", f"{path}: {size / KB:.1f} KB of {limit / KB:g} KB ({100 * size // limit}%)"))
    core = sum(len(tree.get(p, "").encode("utf-8")) for p in CORE)
    if core > CORE_TARGET:
        out.append(("size", f"core: {core / KB:.1f} KB, target {CORE_TARGET / KB:g} KB"))
    return out


# ---------------------------------------------------------------- the tree of pages
def listing(tree):
    out, index = [], tree.get("_index.md", "")
    for path in sorted(pages(tree)):
        up = parent_of(path)
        if up is None:
            if path not in index:
                out.append(("unlisted", f"{path}: not in _index.md"))
            continue
        if up in tree and path not in tree[up] and path not in index:
            out.append(("unlisted", f"{path}: not in {up}"))
        named = next((m.group(1) for m in map(PARENT.match, tree[path].split("\n")) if m), None)
        if named and up in tree and named != up:
            out.append(("parent", f"{path}: names {named}, its parent is {up}"))
    return out


def page_sections(text):
    """[(heading, [lines])] of the `## ` sections of a page."""
    out, head, buf, code = [], None, [], False
    for line in text.split("\n"):
        if line.startswith("```"):
            code = not code
        if line.startswith("## ") and not code:
            if head is not None:
                out.append((head, buf))
            head, buf = line[3:].strip(), []
        elif head is not None:
            buf.append(line)
    if head is not None:
        out.append((head, buf))
    return out


def split_candidates(tree):
    """Per page, the headings with at least 5 items or about 3 KB (§4: enough content; whether one
    is asked about on its own and will continue is the user's to say): one line, the largest first."""
    out = []
    for path in sorted(pages(tree)):
        due = []
        for head, lines in page_sections(tree[path]):
            if STANDARD.match(head) or any(MOVED.search(l) for l in lines):
                continue
            items = sum(1 for l in lines if re.match(r"^[-*+] ", l))
            size = len("\n".join(lines).encode("utf-8"))
            if items >= SPLIT_ITEMS or size >= SPLIT_BYTES:
                due.append((size, f"#{checker.anchor(head)} ({items} items, {size / KB:.1f} KB)"))
        if due:
            due.sort(key=lambda d: -d[0])
            more = f" and {len(due) - 3} more" if len(due) > 3 else ""
            out.append(("split", f"{path}: {len(due)} heading{'s' if len(due) > 1 else ''} past the threshold: "
                                 + ", ".join(d for _, d in due[:3]) + more))
    return out


def general(tree):
    path = next((p for p in tree if re.match(r"topics/(?:general|genel)\.md$", p)), None)
    if not path:
        return []
    heads = [h for h, _ in page_sections(tree[path]) if not STANDARD.match(h)]
    return [("general", f"{path}: {len(heads)} headings wait for a topic")] if heads else []


# ---------------------------------------------------------------- the same line twice
def same_lines(tree):
    """A line of 40 characters or more that stands in two live files: a fact copied, not linked
    (rule 4). Headings, stamps, table rules and lines in code blocks are not counted."""
    where = defaultdict(set)
    for path, text in tree.items():
        if not (path.endswith(".md") and checker.is_active(path)):
            continue
        lines = text.split("\n")
        code = checker.code_lines(lines)
        for n, line in enumerate(lines):
            s = line.strip()
            if n in code or len(s) < 40 or s.startswith(("#", "<!--", "|---")) or MOVED.search(s):
                continue
            where[s].add(path)
    return [("same line", f"{', '.join(sorted(ps))}: {s[:80]}") for s, ps in sorted(where.items()) if len(ps) > 1]


# ---------------------------------------------------------------- the ledger and the lock
def ledger(tree, today):
    out, day = [], datetime.strptime(today, "%Y-%m-%d")
    for line in tree.get(LEDGER, "").split("\n"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 6 or not re.fullmatch(r"\d+\.\d{3}", cells[0]) or cells[-1] not in ("open", "açık"):
            continue
        try:
            opened = datetime.strptime(cells[3], "%Y-%m-%d")
        except ValueError:
            continue
        if day - opened > timedelta(days=LEDGER_DAYS):
            out.append(("ledger", f"{cells[0]} ({cells[2]}) open since {cells[3]}"))
    return out


def when(text):
    """A naive local datetime of `YYYY-MM-DDTHH:MM[+HH:MM|Z]`, or None."""
    m = re.search(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})(Z|[+-]\d{2}:\d{2})?\s*$", text)
    if not m:
        return None
    at = datetime.fromisoformat(m.group(1) + ("+00:00" if m.group(2) == "Z" else m.group(2) or ""))
    return at.astimezone().replace(tzinfo=None) if at.tzinfo else at


def lock(tree, now):
    line = next((tree[n] for n in (".lock", ".kilit") if n in tree), "").strip()
    if not line or re.match(r"^(?:free|serbest)\b", line):
        return []
    start, at = when(line), when(now)
    if start is None or at is None or at - start > timedelta(hours=LOCK_HOURS):
        return [("lock", f"held for more than {LOCK_HOURS} hours, maybe left behind: {line}")]
    return []
