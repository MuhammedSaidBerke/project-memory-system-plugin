"""The single checker: rules over the WHOLE memory.

Every save runs the same two checks:

* ``check_root(tree)``  — invariants that must hold for the memory as a whole (I1–I13).
* ``check_save(before, after, transcript, planned)`` — what one write may do (T1–T9).

A tree is ``{relative path: text}``. Paths in ``archive/`` are history: they are searched, never
treated as live definitions. Structure is English in every project; the few markers inside
lines exist in an ``en`` and a ``tr`` form and both are accepted (they mean the same).

Rules
  I1  every id is defined at most once outside the archive (short X lines and summary lines are
      pointers, not definitions)
  I2  every valid D/X has exactly one evidence record, and some log entry mentions it
  I3  no evidence record for an id that is not valid (replaced or never defined)
  I4  evidence links to one existing log entry; that entry mentions the id (or lists it inside a
      range in its own field) and contains every quote of the evidence verbatim
  I5  a replaced id is no longer defined, was replaced once, and is in the log
  I6  every id on a summary line is defined on the target page; the count matches
  I7  a short X line has its full line, with the same mark (✗/⊘)
  I8  log headings are unique (record numbers T-NNNN make same-day entries distinct)
  I9  links outside the archive open (file and heading exist)
  I10 an evidence record opened by upgrade (**Source:** upgrade) has a level (quoted | listed)
      and its log entry lists the id in its own field: a decision under **Decisions:** /
      **Kararlar:**, a tried item under **Rejected and why:** / **Elenenler ve nedenleri:**;
      the entry is not dated before the decision.
      This reader is written apart from the upgrade step's matcher on purpose (beta.3, D-056 C).
  I11 no file holds the three marker lines of an unresolved git conflict
  I12 a setting with a fixed list of values has one of them (pms/settings.py)
  I13 every page under topics/ and plans/ stands in a list (4.2.0, B16): a top page in _index.md, a
      subpage in its parent page or in _index.md, a subpage whose parent page is missing in
      _index.md; a category index (topics/_<category>.md) counts as part of the index. A page that
      names another parent than its folder is no I13 problem (`audit` names it)
  T1  no line disappears from the memory unless it was planned (moves are not losses)
  T2  every quote on a new line has a source: a new log quote is in the transcript or in an
      earlier log entry (without a transcript only the latter: processing an emergency save);
      a new quote anywhere else is in the transcript or in the log; a quote the same file already
      had is not new when its line changes (4.1.2)
  T3  a new id number is larger than every number already used anywhere (archive included), unless
      the very same line stood in the memory before, or the id is in a log entry newer than
      status.md's "Last close" (that save stopped halfway and is being completed); a new log entry
      has a valid day and a record number at the end of its heading
  T4  a quote on an evidence "User:" line is in the user's own messages, not Claude's; every User
      line of a new or changed record is checked, also one that stood in an older record (4.1.2)
  T5  an id line (D/X/Q/E definition) never just disappears: it moves (a replaced decision's old
      line goes verbatim into the log) or is deleted permanently with the user's words
  T6  the archive is history: a log file only grows at its end (except lines the user deleted
      permanently); frozen archive files never change; only the evidence files and the session
      ledger are edited in place
  T7  with a reconstructed record (4.1.0, D-080) every new evidence record says so on a
      "**Level:**" line (reconstructed | reconstructed-self); a record whose user quote is only
      in the record's session-added "after_list" (4.1.0-beta.2) is reconstructed-self
  T8  a new or changed evidence record rests on words the program can check (4.1.1); only
      upgrade.py writes **Source:** upgrade (4.1.2)
  T9  a new line that opens with a bold id has the form of an id line: any other form is not read,
      so it needs no evidence and may vanish (4.1.2)

With a reconstructed record (the app keeps no session file; an agent that did not see the plan
wrote the user's messages) T4 is checked as always. That record holds the user's words only, so a
new log quote that is in neither it nor an earlier log entry (Claude's words, tool output) is not
refused but listed under "Watch out" as unverified.
"""
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime

from . import paths, settings
from .engine import slug

# ---------------------------------------------------------------- syntax
ID_KINDS = "DXQE"
DEF = re.compile(r"^- \*\*([DXQE]-\d{3,})\*\* (.*)$")
# a bullet that opens with a bold id; one that DEF does not match is malformed (T9)
ID_BULLET = re.compile(r"^\s*[-*+]\s+\*\*[DXQE]-\d{3,}[:.]?\*\*")
SHORT_MARK = re.compile(r"· (?:full|tam) →")
SUMMARY = re.compile(
    r"^- \*\*[^*]+:\*\* ((?:[DX]-\d{3,})(?:, [DX]-\d{3,})*) \((\d+)(?: [^)]*)?\) — (?:read|oku) → (\S+)")
REPLACES = re.compile(r"(?:replaces|yerini aldı): ((?:[DX]-\d{3,})(?:, [DX]-\d{3,})*)")
LOG_FILE = re.compile(r"^archive/log-\d{3,}\.md$")
EVIDENCE_FILE = re.compile(r"^archive/evidence-\d{3,}\.md$")
EVIDENCE_LINK = re.compile(r"\*\*Log:\*\* → (archive/log-\d{3,}\.md)#([a-z0-9-]+)")
USER_LINE, RESULT_LINE, SOURCE_LINE = "**User:**", "**Result:**", "**Source:**"
UPGRADE_LINE = re.compile(r"^\*\*Source:\*\*\s*upgrade\s*$", re.M | re.I)
ANY_ID = re.compile(r"\b([DKXQSET])-(\d{3,})\b")
# archive files written before v4 use K-/S-; they are the same counters as D-/Q-
ALIAS = {"K": "D", "S": "Q"}
STAMPS = ("<!-- updated:", "<!-- surum:")


def is_active(path):
    """A live memory file: in the memory (pms/paths.py) and not history."""
    return paths.is_memory(path) and not path.startswith("archive/")


def stray_files(tree):
    """`.md` files in the root that are not memory: not read as definitions, their ids count (4.1.2)."""
    return sorted(p for p in tree if p.endswith(".md") and not paths.dotted(p) and not paths.is_memory(p))


CLOSING = {'"': '"', "“": "”"}


def quote_spans(line):
    """[(start, end)] of what stands between quotation marks in one line. One pass, mark by mark
    (4.1.2): skipping a short quote first made its closing mark open the next one."""
    out, at = [], 0
    while at < len(line):
        end = line.find(CLOSING[line[at]], at + 1) if line[at] in CLOSING else -1
        if end > 0:
            out.append((at + 1, end))
            at = end
        at += 1
    return out


def quoted(text):
    """What stands between quotation marks, of any length, in order."""
    return [line[a:b] for line in text.split("\n") for a, b in quote_spans(line)]


def quotes(text):
    """The quotes long enough to look for in a text."""
    return [q for q in quoted(text) if len(q) >= 4]


def user_quotes(line):
    """Every quote of an evidence record's **User:** line, short ones included."""
    return [q for q in quoted(line) if q.strip()]


MARKS = re.compile(r'["“”]')


def words_to_check(line, transcript):
    """(quotes, gap) of a **User:** line (4.1.3). A message may hold double quotes itself: then the line
    reads as several quotes, and the words inside the user's own marks stand between two of them and
    were checked by nobody. When everything from the line's first mark to its last is in one message
    of the user's, that is the one quote. Otherwise every quote counts alone, and `gap` is what
    stands between them when it holds a word: several answers have only a comma between them."""
    marks = [m.start() for m in MARKS.finditer(line)]
    if len(marks) > 2 and transcript is not None and transcript.said_by_user(line[marks[0] + 1:marks[-1]]):
        return [line[marks[0] + 1:marks[-1]]], ""
    gap, at = [], marks[0] if marks else 0
    for a, b in quote_spans(line) + [(marks[-1], marks[-1])] if marks else []:
        gap.append(line[at:a])
        at = max(at, b)
    return user_quotes(line), " … ".join(g.strip(' "“”') for g in gap if re.search(r"\w", g))


def tools_only(transcript, q):
    """Why a text that does stand in the session record proves nothing (4.1.3), for the refusal."""
    if not getattr(transcript, "only_in_tools", lambda q: False)(q):
        return ""
    return (" (only in what Claude gave a tool, in output that came after Claude had written the same words, or "
            "in the output of this skill's programs: not a source)")


def evidence_form(rec):
    """What is wrong with the form of one evidence record (4.1.1, T8), or None. A record rests on
    the user's quoted words, or on a **Result:** (✗: what the run printed) or a **Source:**
    (outside the chat: an advisor's e-mail, a file, `upgrade`). A **User:** line without a quote
    proves nothing: the checker has nothing to look for in the user's messages."""
    lines = rec.split("\n")
    users = [l for l in lines if l.startswith(USER_LINE)]
    if any(not user_quotes(l) for l in users):
        return 'a **User:** line without a quote: write the user\'s words verbatim in "…"'
    if users or any(l.startswith((RESULT_LINE, SOURCE_LINE)) for l in lines):
        return None
    return 'no **User:** "…" line (nor **Result:** for ✗, nor **Source:** for words from outside the chat)'


def code_lines(lines):
    inside, out = False, set()
    for i, l in enumerate(lines):
        if l.startswith("```"):
            out.add(i)
            inside = not inside
        elif inside:
            out.add(i)
    return out


# What begins a log entry and an evidence record (4.1.3). Any other `## ` line is text of the entry it
# stands in; before, it ended the entry, and the quotes after it were not found (I4).
ENTRY_HEAD = re.compile(r"## \[\d{4}-\d{2}-\d{2}[^\]]*\]")
EVIDENCE_HEAD = re.compile(r"## [DX]-\d{3,}\s*$")


def sections(text, head):
    """[(heading or None, [lines])] split at the lines that match ``head``."""
    out, cur, buf = [], None, []
    for line in text.split("\n"):
        if head.match(line):
            out.append((cur, buf))
            cur, buf = line[3:], []
        else:
            buf.append(line)
    out.append((cur, buf))
    return out


def mentions_id(text, i):
    """True if text mentions id i (D-012 is also found as K-012 in pre-v4 archive text)."""
    kind, num = i[0], i[2:]
    kinds = kind + "".join(k for k, v in ALIAS.items() if v == kind)
    return re.search(rf"\b[{kinds}]-{num}\b", text) is not None


# letters that are not a base letter with a mark: NFKD leaves them as they are
LETTERS = str.maketrans({"ı": "i", "ß": "ss", "ł": "l", "ø": "o", "đ": "d", "ð": "d", "þ": "th", "æ": "ae", "œ": "oe"})


def anchor(heading):
    """The anchor SKILL.md §5 describes (é→e, ł→l). ``slug``, which frozen layouts and old links use,
    knows the Turkish letters only and drops the others: both forms are found (4.1.3)."""
    text = unicodedata.normalize("NFKD", heading.strip().lower().translate(LETTERS))
    return slug("".join(c for c in text if not unicodedata.combining(c)))


def ids_in(text):
    """Every D, X, Q and E id a text mentions, as ``mentions_id`` finds them, in one pass (4.1.3)."""
    return {f"{ALIAS.get(k, k)}-{n}" for k, n in re.findall(r"\b([DKXQSE])-(\d{3,})\b", text)}


def anchors(text):
    lines = text.split("\n")
    code = code_lines(lines)
    heads = [l for n, l in enumerate(lines) if l.startswith("#") and n not in code]
    # a heading's own anchor, and an explicit one written as `{#name}` at its end
    return ({form(l.lstrip("#")) for l in heads for form in (slug, anchor)}
            | {m.group(1) for l in heads for m in [re.search(r"\{#([A-Za-z0-9_-]+)\}\s*$", l)] if m})


def is_stamp(line):
    return line.startswith(STAMPS)


def evidence_records(text):
    """{id: body text} of one evidence file."""
    return {h.strip(): "\n".join(b) for h, b in sections(text, EVIDENCE_HEAD) if h}


# ---------------------------------------------------------------- index
class Index:
    def __init__(self, tree):
        self.tree = tree
        self.defs = defaultdict(list)       # id -> [(path, kind 'def'|'short', line)]
        self.summaries = []                 # (path, [ids], count, target)
        self.replaced = Counter()           # id -> how many valid lines say "replaces: id"
        self.evidence = defaultdict(list)   # id -> [(path, body text)]
        self.logs = {}                      # anchor -> (path, entry text)
        self.log_count = Counter()
        self._mentions, self._fields = {}, {}   # key in logs (None: all) -> ids; (key, kind) -> ids
        self.other_anchor = {}              # the other form of an anchor (``anchor``) -> the one in logs
        for path, text in sorted(tree.items()):
            if not path.endswith(".md"):
                continue
            if is_active(path):
                self._active(path, text)
            elif EVIDENCE_FILE.match(path):
                for head, body in sections(text, EVIDENCE_HEAD):
                    if head:
                        self.evidence[head.strip()].append((path, "\n".join(body)))
            elif LOG_FILE.match(path):
                for head, body in sections(text, ENTRY_HEAD):
                    if head:
                        a = slug(head)
                        self.log_count[a] += 1
                        self.logs[a] = (path, "## " + head + "\n" + "\n".join(body))
                        self.other_anchor.setdefault(anchor(head), a)

    def _active(self, path, text):
        lines = text.split("\n")
        code = code_lines(lines)
        for n, line in enumerate(lines):
            if n in code:
                continue
            m = DEF.match(line)
            if m:
                kind = "short" if SHORT_MARK.search(m.group(2)) else "def"
                self.defs[m.group(1)].append((path, kind, line))
                r = REPLACES.search(m.group(2))
                if r and kind == "def":
                    for old in r.group(1).split(", "):
                        self.replaced[old] += 1
                continue
            s = SUMMARY.match(line)
            if s:
                self.summaries.append((path, s.group(1).split(", "), int(s.group(2)), s.group(3)))

    def log_key(self, link):
        """The key in ``logs`` of the anchor a link gives, in either form."""
        return link if link in self.logs else self.other_anchor.get(link, link)

    def canonical(self, i):
        return [d for d in self.defs.get(i, []) if d[1] == "def"]

    def valid_ids(self):
        """D and X ids that are defined (a short X line counts; I7 checks its full line) and not replaced."""
        return {i for i in self.defs if i[0] in "DX" and self.replaced[i] == 0}

    def log_text(self):
        return "\n".join(t for _, t in self.logs.values())

    def mentioned(self, i, key=None):
        """The log, or one entry of it, mentions the id. The log is read once for all ids: before
        4.1.3 it was searched again for each of them, nine tenths of the time of a check."""
        if key not in self._mentions:
            self._mentions[key] = (ids_in(self.logs[key][1]) if key is not None
                                   else set().union(*(ids_in(t) for _, t in self.logs.values())))
        return i in self._mentions[key]

    def listed(self, i, key=None):
        """An entry (no key: any of them) lists the id in its decisions or rejected field."""
        kind = i[0]
        if (key, kind) not in self._fields:
            self._fields[key, kind] = (field_ids(self.logs[key][1], kind) if key is not None
                                       else set().union(*(field_ids(t, kind) for _, t in self.logs.values())))
        return i in self._fields[key, kind]


# ---------------------------------------------------------------- whole memory
def check_root(tree):
    """Invariants for the whole memory. Returns [(code, detail)], empty when everything holds."""
    ix, errs = Index(tree), []

    def err(code, detail):
        errs.append((code, detail))

    # I1
    for i in sorted(ix.defs):
        homes = ix.canonical(i)
        if len(homes) > 1:
            err("I1-defined-twice", f"{i}: {', '.join(d[0] for d in homes)}")
    # I7
    for i in sorted(ix.defs):
        for path, kind, line in ix.defs[i]:
            if kind != "short":
                continue
            full = ix.canonical(i)
            if not full:
                err("I7-short-x-without-full-line", f"{i} ({path})")
            elif full[0][2].split("** ", 1)[1][:1] != line.split("** ", 1)[1][:1]:
                err("I7-short-x-mark-differs", i)
    # I6
    for path, ids, count, target in ix.summaries:
        tpath = target.split("#")[0]
        if count != len(ids):
            err("I6-summary-count", f"{path}: {count} != {len(ids)} ids")
        for i in ids:
            if not any(d[0] == tpath for d in ix.canonical(i)):
                err("I6-summary-id-not-on-target", f"{path}: {i} → {tpath}")
    # I5
    for i, n in sorted(ix.replaced.items()):
        if ix.canonical(i):
            err("I5-replaced-id-still-defined", i)
        if n > 1:
            err("I5-replaced-twice", i)
        if not ix.mentioned(i):
            err("I5-replaced-id-not-in-log", i)
    # I2 / I3 / I4 (an id inside a listed range, "K-001 … K-009", counts as mentioned)
    valid = ix.valid_ids()
    for i in sorted(valid):
        ev = ix.evidence.get(i, [])
        if not ev:
            err("I2-no-evidence", i)
        elif len(ev) > 1:
            err("I2-evidence-twice", f"{i}: {', '.join(p for p, _ in ev)}")
        if not ix.mentioned(i) and not ix.listed(i):
            err("I2-not-in-log", i)
    for i, ev in sorted(ix.evidence.items()):
        if i not in valid:
            err("I3-evidence-for-invalid-id", i)
        for path, body in ev:
            m = EVIDENCE_LINK.search(body)
            if not m:
                err("I4-evidence-without-log-link", i)
                continue
            log_path, anc = m.group(1), ix.log_key(m.group(2))
            if anc not in ix.logs or ix.logs[anc][0] != log_path:
                err("I4-evidence-log-link-broken", f"{i}: {log_path}#{anc}")
                continue
            if ix.log_count[anc] > 1:
                err("I4-evidence-log-link-ambiguous", f"{i}: {anc}")
            entry = ix.logs[anc][1]
            if not ix.mentioned(i, anc) and not ix.listed(i, anc):
                err("I4-log-entry-does-not-mention-id", f"{i}: {anc}")
            # a "**Line:**" row is a copy of the definition (records opened by upgrade), not a claim
            claims = "\n".join(l for l in body.split("\n") if not l.startswith("**Line:**"))
            for q in quotes(claims):
                if q not in entry:
                    err("I4-evidence-quote-not-in-log", f"{i}: {q[:50]}")
    # I10
    for i, ev in sorted(ix.evidence.items()):
        for _path, body in ev:
            if "**Source:** upgrade" not in body.split("\n"):
                continue
            level = [l[len("**Level:** "):] for l in body.split("\n") if l.startswith("**Level:** ")]
            if level not in (["quoted"], ["listed"]):
                err("I10-upgrade-evidence-level", i)
            m = EVIDENCE_LINK.search(body)
            if not m or ix.log_key(m.group(2)) not in ix.logs:
                continue
            entry = ix.logs[ix.log_key(m.group(2))][1]
            if not ix.listed(i, ix.log_key(m.group(2))):
                err("I10-upgrade-evidence-not-in-field", f"{i}: {m.group(2)}")
            line = next((l for l in body.split("\n") if l.startswith("**Line:** ")), "")
            said = re.search(r"\((\d{4}-\d{2}-\d{2})", line)
            if said and entry[4:14] < said.group(1):
                err("I10-upgrade-evidence-before-decision", f"{i}: {m.group(2)}")
    # I8
    for a, n in sorted(ix.log_count.items()):
        if n > 1:
            err("I8-duplicate-log-heading", a)
    # I9
    for path, text in sorted(tree.items()):
        if not is_active(path) or not path.endswith(".md"):
            continue
        for e in link_errors(path, text, tree):
            err("I9-broken-link", e)
    # I11
    for path, text in sorted(tree.items()):
        if path.endswith(".md") and paths.is_memory(path):
            for n in conflicts(text):
                err("I11-conflict-markers", f"{path}:{n + 1}: an unresolved git conflict")
    # I12
    for e in settings.errors(tree.get(settings.FILE, "")):
        err("I12-setting-value", e)
    # I13
    for e in unlisted_pages(tree):
        err("I13-page-in-no-list", e)
    return errs


PAGE_FOLDERS = ("topics/", "plans/")
CATEGORY_INDEX = re.compile(r"topics/_[^/]+\.md")


def unlisted_pages(tree):
    """I13 (4.2.0, B16): pages that no list names, with the way to fix each. A page that no list
    names is found by no session (SKILL.md §7.4 goes down from the index), so its content is as good
    as lost. `path in text` as `audit` reads it: a list line, a link or a `moved →` line all name it."""
    index = tree.get("_index.md", "") + "".join(t for p, t in sorted(tree.items()) if CATEGORY_INDEX.fullmatch(p))
    out = []
    for path in sorted(tree):
        if not (path.endswith(".md") and path.startswith(PAGE_FOLDERS) and paths.is_memory(path)) or path in index:
            continue
        folder = path.rsplit("/", 1)[0]
        up = folder + ".md" if "/" in folder else None
        if up is None:
            out.append(f"{path}: not in _index.md: add a line for it to _index.md")
        elif up in tree:
            if path not in tree[up]:
                out.append(f"{path}: not in {up} nor in _index.md: add `- {path} — <scope>` to the list of {up} "
                           "(## Subtopics; ## Subpages in a plan page), or make the page with the split op")
        else:
            out.append(f"{path}: its parent page {up} does not exist and _index.md does not name it: "
                       "add a line for it to _index.md, or put the page under a page that exists")
    return out


CONFLICT = (re.compile(r"<{7}(?: |$)"), re.compile(r"={7}$"), re.compile(r">{7}(?: |$)"))


def conflicts(text):
    """Line indexes where the three markers of a git conflict begin; `=======` alone is plain text."""
    lines = text.split("\n")
    code, out, at, start = code_lines(lines), [], 0, 0
    for n, line in enumerate(lines):
        if n in code:
            continue
        if CONFLICT[0].match(line):
            at, start = 1, n
        elif at and CONFLICT[at].match(line):
            at += 1
            if at == len(CONFLICT):
                out.append(start)
                at = 0
    return out


LINE_NO = re.compile(r"^([^:]+\.md):\d+: ")


def same_problem(error):
    """A problem without its line number: the line it stands on moves, the problem stays the same."""
    return error[0], LINE_NO.sub(r"\1: ", error[1])


# ---------------------------------------------------------------- the baseline (4.2.0, B03)
BASELINE_HEAD = ("# .check-baseline: problems of `memory.py check` the user accepted (project-memory-system 4.2.0).\n"
                 "# Written by `memory.py save` only (op baseline); one problem a line, without line numbers.\n")


def baseline_line(error):
    code, detail = same_problem(error)
    return f"{code}: {' '.join(detail.split())}"


def render_baseline(errors):
    return BASELINE_HEAD + "".join(baseline_line(e) + "\n" for e in sorted(errors, key=baseline_line))


def baseline_keys(text):
    """Counter of the problem lines of a .check-baseline text."""
    return Counter(l.strip() for l in (text or "").split("\n") if l.strip() and not l.startswith("#"))


def outside_baseline(errors, keys):
    """(the problems the baseline does not hold, the ones it holds). By count: a second problem
    like an accepted one is new."""
    left, out, held = Counter(keys), [], []
    for e in errors:
        k = baseline_line(e)
        if left[k] > 0:
            left[k] -= 1
            held.append(e)
        else:
            out.append(e)
    return out, held


# I10: the log entry's own fields, read without the upgrade step's code.
FIELD_NAMES = {"D": {"decisions", "kararlar"}, "X": {"rejected and why", "elenenler ve nedenleri"}}
DASHES = ("…", "...", "–", "—")


def field_ids(entry, kind):
    """Ids of kind D or X that the entry lists in its decisions or rejected field.

    Ranges: "…"/"..." with or without spaces; "–"/"—" only touching both ids (" — " separates a
    decision from its reason); a bare end number only touching the dash. An id after
    "yerini aldı:"/"replaces:" and a bold id (a copied old line) are not listings."""
    keep, on = [], False
    for line in entry.split("\n")[1:]:
        if line.startswith("**") and ":**" in line:
            label = line[2:line.index(":**")]
            if "*" not in label:
                on = label.strip().lower() in FIELD_NAMES[kind]
        if on:
            keep.append(line)
    text = " ".join(keep)
    toks = [(m.group(0), m.start(), m.end()) for m in re.finditer(
        r"\*\*[KDX]-\d{3,}\*\*|[KDX]-\d{3,}|…|\.\.\.|–|—|yerini aldı:|replaces:|,|\d{3,}\b|\S+", text)]
    prefixes = ("K", "D") if kind == "D" else ("X",)
    is_id = re.compile(r"[KDX]-\d{3,}").fullmatch
    out, skip = set(), False
    for n, (w, a, b) in enumerate(toks):
        if w in ("yerini aldı:", "replaces:"):
            skip = True
            continue
        if is_id(w):
            if not skip and w[0] in prefixes:
                out.add(f"{kind}-{w[2:]}")
            continue
        if w == "," and skip:
            continue
        if w in DASHES:
            if n == 0 or n + 1 >= len(toks) or skip:
                continue
            (left, _la, lb), (right, ra, _rb) = toks[n - 1], toks[n + 1]
            touching = lb == a and b == ra
            if not is_id(left) or left[0] not in prefixes:
                continue
            if w in ("…", "...") and not touching:
                ok = is_id(right) and right[0] in prefixes
            else:
                ok = touching and (re.fullmatch(r"\d{3,}", right) or (is_id(right) and right[0] in prefixes))
            if ok:
                lo, hi = int(left[2:]), int(right[2:] if is_id(right) else right)
                if lo <= hi <= lo + 999:
                    out.update(f"{kind}-{k:03d}" for k in range(lo, hi + 1))
            continue
        skip = False
    return out


MEMORY_FOLDERS, MEMORY_CORE = paths.FOLDERS, paths.CORE
LINK = re.compile(r"→ ((?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.md)(?:#([A-Za-z0-9-]+))?")


def link_errors(path, text, tree):
    """Broken `→ file.md#heading` links in one active file (code blocks and quotes skipped)."""
    out = []
    lines = text.split("\n")
    code = code_lines(lines)
    heads = {}
    for n, line in enumerate(lines):
        if n in code:
            continue
        clean = re.sub(r'"[^"]*"|`[^`]*`', "", line)
        for m in LINK.finditer(clean):
            target, anchor = m.group(1), m.group(2)
            in_root = target.startswith("memory/")
            if in_root:
                target = target[len("memory/"):]
            if target not in tree:
                # a file outside the memory (the repository's own README, results …) is not checked
                if in_root or target.startswith(MEMORY_FOLDERS) or target in MEMORY_CORE:
                    out.append(f"{path}:{n + 1}: {target} does not exist")
                continue
            if anchor:
                if target not in heads:
                    heads[target] = anchors(tree[target])
                if anchor not in heads[target] and re.sub(r"-+", "-", anchor) not in heads[target]:
                    out.append(f"{path}:{n + 1}: {target} has no heading #{anchor}")
    return out


# ---------------------------------------------------------------- numbers
# the heading of a log entry: `## [2026-11-07] close | <topic> · T-0007`
RECORD = re.compile(r"^## \[\d{4}-\d{2}-\d{2}\] .*· (T-\d{4,})\s*$", re.M)
NO_NUMBER = re.compile(r"^## \[[^\]]*\] (?:upgrade|language)\b")   # these entries carry none on purpose
LAST_CLOSE = re.compile(r"^\*\*Last close:\*\*.*· (T-\d{4,})\s*$", re.M)


def valid_date(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").strftime("%Y-%m-%d") == text
    except ValueError:
        return False


def heading_ok(line):
    """A heading a save adds to a log (4.1.2): one without a proper number escaped T3."""
    return bool(NO_NUMBER.match(line) or RECORD.match(line) and valid_date(line[4:14]))


DATED_OR_BRACKET = re.compile(r"## (?:\[|\d{4}-\d{2}-\d{2})")


def log_headings(text):
    """The headings that mean to begin an entry; one without its brackets would not (4.1.3)."""
    lines = text.split("\n")
    code = code_lines(lines)
    return Counter(l for n, l in enumerate(lines) if DATED_OR_BRACKET.match(l) and n not in code)


def unfinished_entries(tree):
    """Log entries newer than status.md's "Last close": a save that stopped before its last file."""
    last = LAST_CLOSE.search(tree.get("status.md", ""))
    if not last:
        return []
    return [f"{head}\n{body}" for _path, head, rec, _date, body in log_entries(tree)
            if rec and int(rec[2:]) > int(last.group(1)[2:])]


# lines that give a number or list the ones in use: an id line, an evidence heading, the `Last ids`
# line of a log entry, a summary line; and the list after "replaces:"
GIVES = re.compile(r"^(?:\s*[-*+]\s+\*\*[DKXQSE]-\d{3,}[:.]?\*\*|## [DKXQSE]-\d{3,}\s*$)")
LISTS = re.compile(r"^\*\*(?:Last ids|Son kimlikler):\*\*")
REPLACED = re.compile(r"(?:replaces|yerini aldı): ((?:[DKX]-\d{3,})(?:, [DKX]-\d{3,})*)")
FAR = 50


def given_ids(line):
    """[(kind, number)] this line gives or lists as ids in use."""
    if LISTS.match(line) or SUMMARY.match(line):
        return ANY_ID.findall(line)
    out = ANY_ID.findall(line)[:1] if GIVES.match(line) else []
    return out + [i for m in REPLACED.finditer(line) for i in ANY_ID.findall(m.group(1))]


def count_ids(tree):
    """(largest number per id kind, the mentions that do not count: [(id, path)]).

    Every mention counts, archive included, K as D and S as Q: a number is never given twice. But a
    number more than ``FAR`` above the largest one that was really given is an example in a sentence
    (4.1.2): one note about D-900 moved the counter by hundreds. Every mention of an experiment (E)
    counts: it has no fixed line form, so a real one cannot be told from an example. Record numbers
    (T) count only where they are given: in log entry headings."""
    given, named, mx = Counter(), {}, Counter()
    for path, text in sorted(tree.items()):
        if paths.dotted(path):
            continue
        lines = text.split("\n")
        code = code_lines(lines)
        for n, line in enumerate(lines):
            for kind, num in ANY_ID.findall(line):
                if kind != "T":
                    named.setdefault((ALIAS.get(kind, kind), int(num)), (f"{kind}-{num}", path))
            for kind, num in given_ids(line) if n not in code else ():
                if kind != "T":
                    k = ALIAS.get(kind, kind)
                    given[k] = max(given[k], int(num))
        if LOG_FILE.match(path):
            for rec in RECORD.findall(text):
                mx["T"] = max(mx["T"], int(rec[2:]))
    far = []
    for (k, num), where in sorted(named.items()):
        if k != "E" and given[k] and num > given[k] + FAR:
            far.append(where)
        else:
            mx[k] = max(mx[k], num)
    return mx, far


def max_ids(tree):
    return count_ids(tree)[0]


def far_ids(tree):
    """["D-900 (archive/log-001.md)"]: mentions the counter leaves out; they are shown to the user."""
    return [f"{i} ({path})" for i, path in count_ids(tree)[1]]


def next_ids(tree):
    mx = max_ids(tree)
    out = {k: f"{k}-{mx[k] + 1:03d}" for k in ID_KINDS}
    out["T"] = f"T-{mx['T'] + 1:04d}"
    return out


# ---------------------------------------------------------------- one save
def content_lines(tree):
    return Counter(l for t in tree.values() for l in t.split("\n") if l.strip() and not is_stamp(l))


def id_lines(tree):
    """Every id line of the live files. One in a code block counts too (4.1.2): put between ``` it
    was no longer seen, and the next save could drop it."""
    out = Counter()
    for path, text in tree.items():
        if not is_active(path):
            continue
        out.update(l for l in text.split("\n") if DEF.match(l))
    return out


def malformed_ids(tree):
    """Lines that open with a bold id and are not an id line: an indent, another bullet, a colon."""
    out = Counter()
    for path, text in tree.items():
        if is_active(path):
            lines = text.split("\n")
            code = code_lines(lines)
            out.update(l for n, l in enumerate(lines) if n not in code and ID_BULLET.match(l) and not DEF.match(l))
    return out


def unlinked(line):
    """An id line with its link targets blanked: `→ a.md#x` and `→ b/c.md#x` compare equal. Only a
    link to a page: `84 → 56 KB` is the decision itself (4.1.2)."""
    return LINK.sub("→ ·", line)


ARCHIVE_EDITABLE = re.compile(r"^archive/(?:evidence-\d{3,}\.md|sessions\.md)$")


def body(text):
    """Lines without the stamp line (line 2)."""
    lines = text.split("\n")
    return lines[:1] + lines[2:] if len(lines) > 1 and is_stamp(lines[1]) else lines


def without(old, new, dropped):
    """``new`` begins with the lines ``old`` in their order, less the lines of ``dropped``."""
    at, dropped = 0, Counter(dropped)
    for line in old:
        if at < len(new) and new[at] == line:
            at += 1
        elif dropped[line] > 0:
            dropped[line] -= 1
        else:
            return False
    return True


def check_save(before, after, transcript=None, planned=(), deleted=None):
    """Rules for one write. ``transcript``: a Transcript or None (no session record available).
    ``planned``: lines this write may drop; ``deleted``: {path: lines the user deleted permanently}.

    Returns (errors, notes). Notes are not failures; they are shown under "Watch out".
    """
    errs, notes = [], []
    deleted = deleted or {}

    def err(code, detail):
        errs.append((code, detail))

    # T1
    allowed = Counter(planned)
    def memory_lines(tree):
        return content_lines({p: t for p, t in tree.items() if paths.is_memory(p)})

    # the second count: a line that leaves the memory for a stray file is lost too (4.1.2)
    now = memory_lines(after)
    for line, n in ((content_lines(before) - content_lines(after)) | (memory_lines(before) - now)).items():
        if n > allowed[line]:
            err("T1-unplanned-loss", line[:120])
    # T5 (a line whose only change is a link target, after a split or rename, has not vanished)
    gone = sum((Counter(lines) for lines in deleted.values()), Counter())
    relinked = Counter(unlinked(l) for l in id_lines(after).elements())
    for line, n in id_lines(before).items():
        missing = n - now[line] - gone[line]
        if missing > 0 and relinked[unlinked(line)] < n:
            err("T5-id-line-vanished", line[:120])
    # T6
    for path, text in before.items():
        if not path.startswith("archive/") or ARCHIVE_EDITABLE.match(path):
            continue
        if path not in after:
            err("T6-archive-file-removed", path)
        elif LOG_FILE.match(path):
            old, new = body(text), body(after[path])
            if old and old[-1] == "":
                old = old[:-1]
            # lines the user deleted permanently from this very log may leave it (asked once more)
            if not without(old, new, deleted.get(path, ())):
                err("T6-log-changed-not-appended", path)
        elif after[path] != text:
            err("T6-frozen-archive-file-changed", path)
    # T9
    odd_before, odd_after = malformed_ids(before), malformed_ids(after)
    for line in odd_after - odd_before:
        err("T9-id-line-form", f"{line.strip()[:120]} (an id line is `- **D-012** text`, not indented; a mention "
                               "of an id does not open with it in bold)")
    for line in odd_after & odd_before:
        notes.append(("not read as an id line (its form)", line.strip()[:120]))
    # the evidence records this save adds or changes; space at a record's end is not a change (4.1.2)
    had_text = {i: r for p, x in before.items() if EVIDENCE_FILE.match(p) for i, r in evidence_records(x).items()}
    judged = {(p, i) for p, x in after.items() if EVIDENCE_FILE.match(p) for i, r in evidence_records(x).items()
              if had_text.get(i, "").rstrip() != r.rstrip()}
    # T2 / T4
    source = getattr(transcript, "source", "session") if transcript is not None else None
    rebuilt = source not in (None, "session")
    is_log = LOG_FILE.match
    log_before = "\n".join(t for p, t in before.items() if is_log(p))
    log_after = "\n".join(t for p, t in after.items() if is_log(p))
    old = Counter(l for t in before.values() for l in t.split("\n"))
    for path in sorted(after):
        record = None
        # quotes of this file's old lines that are gone: on a changed line they are not new (4.1.2)
        was, now_here = (Counter(t.get(path, "").split("\n")) for t in (before, after))
        kept = Counter(q for l in (was - now_here).elements() for q in quotes(l))
        for line in after[path].split("\n"):
            if EVIDENCE_HEAD.match(line):
                record = line[3:].strip()
            user_line = EVIDENCE_FILE.match(path) and line.startswith(USER_LINE)
            if old[line] > 0:
                old[line] -= 1
                if not (user_line and (path, record) in judged):
                    continue
            qs = user_quotes(line) if user_line else quotes(line)
            if not qs:
                continue
            if user_line and transcript is not None:
                qs, gap = words_to_check(line, transcript)
                # an old record that keeps its User line is not judged by this rule (4.1.3)
                if gap and line not in had_text.get(record, "").split("\n"):
                    err("T4-user-quote-not-from-user", f"{path}: {gap[:60]} (stands between two quoted parts, so "
                        "nothing checks it: quote one unbroken part of one message exactly as it was typed, its "
                        "double quotes included; put each of several answers in its own quotes, with only a comma "
                        "between them)")
            for q in qs:
                if not user_line and kept[q] > 0:
                    kept[q] -= 1
                    continue
                if transcript is not None and user_line and not transcript.said_by_user(q):
                    short = len(q.strip()) < 4
                    beside = getattr(transcript, "beside_mark", lambda q: False)(q)
                    err("T4-user-quote-not-from-user", f"{path}: {q[:60]}" + (
                        " (in a message of the user's these words stand next to a double quote, which ends a quote "
                        "here: copy the message exactly, or quote a part of it without double quotes)" if beside else
                        " (a quote this short must be a whole message of the user's: quote more of it)"
                        if short else ""))
                if user_line and len(q.strip()) < 4:
                    # too short to look for inside a text. With a record, T4 above is its check;
                    # without one (processing an emergency save) it must stand quoted in the log
                    if transcript is None and not any(f"{a}{q}{b}" in log_after for a, b in (('"', '"'), ("“", "”"))):
                        err("T2-quote-without-source", f"{path}: {q[:60]}")
                    continue
                if is_log(path):
                    # the log cannot prove itself: a new log quote comes from the session record,
                    # or (no record: processing an emergency save) from an earlier raw entry
                    if (transcript is not None and transcript.contains(q)) or q in log_before:
                        continue
                    if rebuilt:
                        notes.append(("unverified quote (reconstructed record: user's words only)",
                                      f"{path}: {q[:60]}"))
                        continue
                    err("T2-quote-without-source", f"{path}: {q[:60]}{tools_only(transcript, q)}")
                else:
                    if (transcript is not None and transcript.contains(q)) or q in log_after:
                        continue
                    err("T2-quote-without-source", f"{path}: {q[:60]}{tools_only(transcript, q)}")
    # T8 / T7: the evidence records this save adds or changes (a record the memory already had and
    # this save leaves as it was is not judged: a project never stops saving because of an old
    # record; but an old record may not be edited into one without the user's words either)
    fresh = []   # the new records that have a sound form, for B10
    for path in sorted(after):
        if not EVIDENCE_FILE.match(path):
            continue
        for i, rec in evidence_records(after[path]).items():
            if (path, i) not in judged:
                continue
            problem = evidence_form(rec)
            if UPGRADE_LINE.search(rec):
                problem = "**Source:** upgrade is written by upgrade.py only: give the user's words"
            if i in had_text:
                if problem:
                    err("T8-evidence-without-user-words", f"{i} (changed by this save): {problem}")
                continue
            if not problem:
                fresh.append((i, rec))
            if problem:
                err("T8-evidence-without-user-words", f"{i}: {problem}")
            elif not any(l.startswith(USER_LINE) for l in rec.split("\n")):
                notes.append(("evidence without the user's words (rests on Result/Source)", i))
                # such a record proves itself with the text it rests on, verbatim and in quotes,
                # and that text is not Claude's own: the user pasted it or a tool printed it
                qs = [q for l in rec.split("\n") if not l.startswith(("**Claude:**", "**Log:**")) for q in quotes(l)]
                if not qs:
                    err("T8-evidence-without-user-words",
                        f'{i}: a record that rests on Result/Source needs that text verbatim in "…"')
                for q in qs:
                    if transcript is None or not hasattr(transcript, "from_outside") or transcript.from_outside(q):
                        continue   # no record: T2 above already wants it in the log
                    if rebuilt:
                        notes.append(("unverified Result/Source text (reconstructed record: user's words only)",
                                      f"{i}: {q[:60]}"))
                    else:
                        err("T8-evidence-without-user-words",
                            f"{i}: the Result/Source text is in no message of the user's and in no tool output: "
                            f"{q[:60]}{tools_only(transcript, q)}")
            if not rebuilt:
                continue
            level = source
            if hasattr(transcript, "level_of"):
                level = transcript.level_of([q for l in rec.split("\n") if l.startswith(USER_LINE)
                                             for q in words_to_check(l, transcript)[0]])
            if f"**Level:** {level}" not in rec.split("\n"):
                err("T7-reconstructed-evidence-level", f"{i}: add the line **Level:** {level}")
    # T3
    mx = max_ids(before)
    before_lines = {l for t in before.values() for l in t.split("\n")}
    unfinished = "\n".join(unfinished_entries(before))
    bix, aix = Index(before), Index(after)
    for i in sorted(aix.defs):
        if i in bix.defs or int(i[2:]) > mx[i[0]] or mentions_id(unfinished, i):
            continue
        if not all(line in before_lines for _path, _kind, line in aix.defs[i]):
            err("T3-number-reused", i)
    notes += answer_notes(fresh)
    notes += secret_notes(before, after)
    return errs, notes


# ---------------------------------------------------------------- answers to look at again (B10, 4.2.0)
# Only such words or phrases, alone, are no clear approval (rule 13): "olabilir", "maybe", "belki
# bakarız", "not sure". A phrase matches as a whole ("sure" alone is a yes, "not sure" is not). A
# sentence that says more ("olabilir değerlerde şu anki uzun mantıklı") is not judged: the program
# cannot weigh it, and a note on every "olabilir" would be noise.
VAGUE = frozenset(tuple(p.split()) for p in """
olabilir|bakarız|bakalım|belki|sanırım|galiba|herhalde|muhtemelen|düşünürüz|düşüneyim|düşünelim|
bilmiyorum|bilmem|bilemiyorum|emin değilim|emin olamadım|sonra|hmm|hm|
maybe|perhaps|probably|possibly|later|not sure|i'm not sure|i am not sure|i think|i think so|
i guess|i guess so|we'll see|let's see|could be|might be|i don't know|not yet sure|hmm
""".replace("\n", "").split("|") if p.strip())
LONGEST = max(len(p) for p in VAGUE)
WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*")


def vague(q):
    """True when a quote holds words and is nothing but VAGUE words and phrases, one after another."""
    words = WORD.findall(q.replace("’", "'").casefold())
    can = [False] * len(words) + [True]   # can[k]: words[k:] is made of VAGUE parts
    for k in range(len(words) - 1, -1, -1):
        can[k] = any(tuple(words[k:k + n]) in VAGUE and can[k + n] for n in range(1, min(LONGEST, len(words) - k) + 1))
    return bool(words) and can[0]


def answer_notes(fresh):
    """Watch out notes on the new evidence records (B10), never a refusal: a record whose every
    user quote is vague, and one question and answer that several new records rest on (it may
    approve all of them; the user is asked to look)."""
    out, pairs = [], {}
    for i, rec in fresh:
        lines = rec.split("\n")
        users = [l for l in lines if l.startswith(USER_LINE)]
        qs = [q for l in users for q in user_quotes(l)]
        if qs and all(vague(q) for q in qs):
            out.append(("vague answer", f'{i}: "{qs[0][:60]}" alone is no clear approval (rule 13); '
                        "ask once more, or record an open question"))
        claude = tuple(" ".join(l.split()) for l in lines if l.startswith("**Claude:**"))
        if claude and users:
            pairs.setdefault((claude, tuple(" ".join(l.split()) for l in users)), []).append(i)
    for ids in pairs.values():
        if len(ids) > 1:
            out.append(("same answer", f"{', '.join(sorted(ids, key=lambda j: (j[0], int(j[2:]))))} rest on the same question and answer; "
                        "check that the answer approves each of them"))
    return out


# ---------------------------------------------------------------- secret scan (B09, 4.2.0)
# Exact forms only (rule 9: a secret is never written): a private key header and the prefixes of
# well-known tokens. Personal data is not searched for. Order matters where one form contains
# another (an Anthropic key starts with sk- too).
SECRETS = (
    ("private key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")),
    ("AWS access key id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}")),
    ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{22,}")),
    ("GitLab token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}")),
    ("Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("OpenAI API key", re.compile(r"\bsk-(?!ant-)(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{32,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("Stripe secret key", re.compile(r"\b[sr]k_live_[0-9A-Za-z]{20,}")),
)


def secret_notes(before, after):
    """Watch out notes for the lines this save adds that hold a secret, with ``secret_scan: warn``
    (no line: off; the next close adds warn, K60). Only the kind and the file are named: the note
    must not copy the secret. A note blocks nothing; the plan is changed and run again."""
    if settings.value_of(after.get(settings.FILE, ""), "secret_scan") != "warn":
        return []
    out = []
    for path in sorted(after):
        if not path.endswith(".md") or after[path] == before.get(path):
            continue
        added = Counter(after[path].split("\n")) - Counter(before.get(path, "").split("\n"))
        kinds = sorted({kind for line in added for kind, pat in SECRETS if pat.search(line)})
        out += [("possible secret", f"{kind} in a line this save adds to {path} (not shown here); "
                 "rule 9: take it out of the plan and run it again") for kind in kinds]
    return out


def hide_secrets(text):
    """text with only the part each secret form matches replaced by ``[hidden: <kind>]``; the rest
    stays as it is. For what the program shows (the confirmation list), never for what it writes."""
    for kind, pat in SECRETS:
        text = pat.sub(f"[hidden: {kind}]", text)
    return text


# ---------------------------------------------------------------- questions
def ask_id(tree, i):
    """Everything the memory knows about one id: definition, pointers, replace chain, evidence, log."""
    i = i.upper()
    if i[0] in ALIAS:
        i = ALIAS[i[0]] + i[1:]
    ix, out = Index(tree), []
    for path, kind, line in ix.defs.get(i, []):
        out.append(f"{'defined' if kind == 'def' else 'short line'} in {path}: {line}")
    for path, ids, _n, target in ix.summaries:
        if i in ids:
            out.append(f"summary line in {path} → {target}")
    for j in sorted(ix.defs):
        for path, kind, line in ix.defs[j]:
            r = REPLACES.search(line)
            if kind == "def" and r and i in r.group(1).split(", "):
                out.append(f"replaced by {j} ({path}): {line}")
            if j == i and kind == "def" and r:
                out.append(f"replaces {r.group(1)}")
    for path, body in ix.evidence.get(i, []):
        out.append(f"evidence in {path}:")
        out += ["  " + l for l in body.strip("\n").split("\n") if l.strip()]
    hits = [(a, p) for a, (p, t) in ix.logs.items() if mentions_id(t, i)]
    for a, p in hits:
        out.append(f"log: {p}#{a}")
    if not out:
        out.append(f"{i}: not found anywhere in the memory")
    return out


def log_entries(tree):
    """[(path, heading, record number or None, date, text)] in order (file number, then position)."""
    out = []
    files = sorted((int(re.search(r"(\d{3,})", p).group(1)), p) for p in tree if LOG_FILE.match(p))
    for _n, path in files:
        for head, body in sections(tree[path], ENTRY_HEAD):
            if head:
                rec = re.search(r"· (T-\d{4,})\s*$", head)
                out.append((path, head, rec.group(1) if rec else None, head[1:11], "\n".join(body)))
    return out


def report(tree, since=None):
    """What happened since a record number (T-NNNN), a date (YYYY-MM-DD) or, by default, the last close."""
    entries = log_entries(tree)
    if since is None:
        closes = [k for k, e in enumerate(entries) if re.match(r"\[[\d-]+\] (?:close|kapanış) ", e[1])]
        start = closes[-2] + 1 if len(closes) > 1 else 0
    elif re.fullmatch(r"T-\d{4,}", since):
        start = next((k + 1 for k, e in enumerate(entries) if e[2] == since), None)
        if start is None:
            return [f"{since}: no log entry has this record number"]
    else:
        start = next((k for k, e in enumerate(entries) if e[3] >= since), len(entries))
    picked = entries[start:]
    ix = Index(tree)
    out = [f"{len(picked)} log entries"]
    seen = []
    for path, head, _rec, _date, body in picked:
        out.append(f"• {head}")
        for kind, num in re.findall(r"\b([DKXQS])-(\d{3,})\b", body):
            i = f"{ALIAS.get(kind, kind)}-{num}"
            if i not in seen:
                seen.append(i)
    if seen:
        out.append("ids in these entries, as they stand now:")
        for i in seen:
            d = ix.canonical(i) or ix.defs.get(i)
            if d:
                out.append(f"  {d[0][2]}")
            elif ix.replaced[i]:
                out.append(f"  {i}: replaced (see: memory.py id {i})")
            else:
                out.append(f"  {i}: no longer in the live memory (answered, moved or deleted; see the log)")
    return out

