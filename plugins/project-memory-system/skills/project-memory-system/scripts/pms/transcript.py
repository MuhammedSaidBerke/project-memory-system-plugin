"""Session record (transcript) reader: what the user said, what Claude said, tool output.

Sources:
* a Claude Code / Claude session file (``*.jsonl``): one JSON object per line; what is read from it
  is listed under "The app's file" below;
* a plain text file with lines starting ``User:`` / ``Claude:`` (a pasted conversation);
  text before the first label counts as Claude's;
* a reconstructed record (``*.json``, 4.1.0, D-080): where the app keeps no session file, an
  agent that has not seen the save plan (the close's auditor, a fork of the session) writes the
  user's typed messages verbatim, in order: ``{"by": "fork", "messages": ["…", …]}`` (a bare list
  is the same as "fork"); ``"by": "self"`` when the session wrote it itself because no fork could
  be started. It holds the user's words only: Claude's words and tool output are not in it; an
  entry with a ``role`` other than "user" is left out (4.1.3).
  ``"after_list": ["…"]`` (4.1.0-beta.2): the user's answers after the confirmation list was
  shown (a correction, an approval; typed, or an option chosen in a question box), added by the
  session itself; no second fork is started,
  because a fork started then would see the list. They are the user's words like the others,
  but a record that rests only on them is ``reconstructed-self`` (``level_of``).

Since 4.1.3 a record is a list of entries in the order of the session, and a quote is looked for
inside one entry: words stitched from the end of one message and the start of the next are nobody's.

The user's words are the messages they typed, also one typed while Claude was working (the app keeps
it as an attachment, ``queued_command``), and the answers they gave in an AskUserQuestion box. The
answers are taken only from the structured result (``toolUseResult``) of a tool_result whose
``tool_use_id`` is an AskUserQuestion call Claude made in this session: each answer (the option
chosen or the text typed) and each annotation's ``notes``. A result without that structure, or of
any other tool, is tool output only. Permanent deletion needs words the user typed
(``typed_by_user``); a question-box answer is not enough for it.

Not the user's, though it stands in a user record: text in <system-reminder …>…</system-reminder>;
messages the app wrote (``isMeta``, ``textNotTyped``); the summary written when a conversation is
compacted (``isCompactSummary``, ``isVisibleInTranscriptOnly``); a record whose ``origin`` is there
and is not "human" (a background task's notice); the note that the user interrupted Claude; the output
of a command; and a record with a true
``is…`` flag this reader does not know: it may be the next kind of text the app writes, so it is not
counted, and a note says so; the same for an ``origin`` that is null. A record without ``origin`` (older versions) counts as before.
Sub-agent messages (``isSidechain``) are not the session.

Text from outside (``from_outside``, for evidence that has none of the user's words; 4.1.3): in a
message of the user's, or in tool output that came before Claude wrote the same words itself, in a
message or in the input of a tool. Claude writes the save plan with a tool, so without the order
every quote of the plan would prove itself. The output of this skill's own programs repeats the plan
and never counts; nor does the input of a tool, except an AskUserQuestion box's questions, which the
user was shown: those are Claude's words. What is left open: text a command puts together from parts.

Comparisons ignore differences in whitespace, in quote characters and in Unicode composition
(NFC: "ş" typed as one character or as s + cedilla), nothing else.

A short quote (4.1.1: fewer than ``SHORT`` characters, for example "ok") is found inside almost
any text ("token", "çok"), so it counts as the user's only when it is a whole message or a whole
question-box answer of theirs; a longer quote may be any part of a message.
"""
import glob
import json
import os
import re
import secrets
import unicodedata
from collections import Counter, namedtuple

# ---------------------------------------------------------------- the app's file
# Every name this reader depends on. The format is not documented: names and forms were counted in
# real session files (2026-12-20; `memory.py transcript FILE --dump` prints the counts of a file).
USER_RECORD, CLAUDE_RECORD, ATTACHMENT = "user", "assistant", "attachment"
QUEUED = "queued_command"   # attachment: a message or notice that came while Claude was working
PROMPT = "prompt"           # its commandMode when it is a message
TEXT, TOOL_USE, TOOL_RESULT = "text", "tool_use", "tool_result"
SIDECHAIN, NOT_TYPED, ORIGIN, HUMAN = "isSidechain", "textNotTyped", "origin", "human"
NOT_USER = {"isMeta": "text of the app", "isCompactSummary": "summary of a compacted conversation",
            "isVisibleInTranscriptOnly": "shown in the transcript only"}
FLAG = re.compile(r"is[A-Z]\w*")
ASK_TOOL = "AskUserQuestion"
REMINDER = re.compile(r"<system-reminder(?:\s[^>]*)?>.*?</system-reminder>", re.S)
# the app's note in the user's place when they stop Claude; it has no flag and no origin, so it is known
# by its text: the whole record, letter for letter
INTERRUPTED = ("[Request interrupted by user]", "[Request interrupted by user for tool use]")
COMMAND_OUTPUT = re.compile(r"\s*<(?:bash|local-command)-(?:stdout|stderr)>")
# a shell command that runs one of this skill's programs, by its name or through a variable
OWN_PROGRAM = re.compile(r"\b(?:memory|upgrade|language)\.py[\"']?[ \t]+[^|;&\s]"
                         r"|=[\"']?[^\s\"';]*\b(?:memory|upgrade|language)\.py\b")
MARK = re.compile(r"pms-mark-[0-9a-f]{16}")


def norm(s):
    s = unicodedata.normalize("NFC", s)
    s = s.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    return re.sub(r"\s+", " ", s).strip()


SESSION, RECONSTRUCTED, RECONSTRUCTED_SELF = "session", "reconstructed", "reconstructed-self"
LIST_SHOWN = "DRY RUN: nothing was written."   # memory.py's last line of a confirmation list (C07)
SHORT = 4   # a quote shorter than this must be a whole message of the user's

# what an entry is; its place in the list is its place in the session
TYPED, ANSWER, AFTER = "typed", "answer", "after the list"   # the user's
CLAUDE, INPUT = "claude", "tool input"                       # Claude's
OUTPUT, OWN_OUTPUT = "tool output", "output of this skill's programs"
USERS = (TYPED, ANSWER, AFTER)
Entry = namedtuple("Entry", "kind text tool call", defaults=("", ""))


class Transcript:
    """``source``: "session" (the app's own record), "reconstructed" (written by a fork that did
    not see the plan) or "reconstructed-self" (written by the session itself; weakest).
    ``entries``: the session in order. Given as lists instead, the order between the lists is not
    known and tool output counts as coming first. ``skipped``: what was not read, and how often."""

    def __init__(self, user=(), claude=(), tools=(), answers=(), source=SESSION, after_list=(),
                 entries=None, skipped=None, notes=()):
        if entries is None:
            entries = [Entry(kind, text) for kind, texts in (
                (TYPED, user), (ANSWER, answers), (AFTER, after_list), (OUTPUT, tools), (CLAUDE, claude))
                for text in texts]
        self.entries = [e._replace(text=norm(e.text)) for e in entries]
        self.source = source
        self.skipped = Counter(skipped or ())
        self.notes = list(notes)
        self.count = sum(e.kind in (TYPED, AFTER) for e in self.entries)
        self.after_count = sum(e.kind == AFTER for e in self.entries)
        self.typed = self._join(TYPED, AFTER)
        self.user = self._join(*USERS)
        self.claude = self._join(CLAUDE)
        self.tools = self._join(INPUT, OUTPUT, OWN_OUTPUT)

    # ------------------------------------------------------------ order checks (4.2.0), notes only
    def after_last_list(self):
        """C07: None when no confirmation list (the output of a dry run) stands in the record; else
        whether the user said something after the last one: a typed message or a question-box answer."""
        shown = [k for k, e in enumerate(self.entries) if e.kind == OWN_OUTPUT and LIST_SHOWN in e.text]
        if not shown:
            return None
        return any(e.kind in (TYPED, ANSWER) for e in self.entries[shown[-1] + 1:])

    def answers(self, user_q, claude_q):
        """C06: True when an entry of the user's that holds ``user_q`` comes after Claude's words that
        hold ``claude_q``, with no other entry of the user's between them (Claude's messages and a
        question box's questions); False when no such entry does; None when no entry holds ``user_q``."""
        u, c = norm(user_q), norm(claude_q)
        found = False
        for k, e in enumerate(self.entries):
            if e.kind not in (TYPED, ANSWER) or not (e.text == u if len(u) < SHORT else u in e.text):
                continue
            found = True
            for before in reversed(self.entries[:k]):
                if before.kind in (TYPED, ANSWER):
                    break
                if before.kind == CLAUDE and c in before.text:
                    return True
        return False if found else None

    def _join(self, *kinds):
        return norm("\n".join(e.text for e in self.entries if e.kind in kinds))

    def _has(self, q, *kinds):
        """One entry of these kinds holds the quote; a short quote must be the whole entry."""
        q = norm(q)
        return bool(q) and any(q == e.text or (len(q) >= SHORT and q in e.text)
                               for e in self.entries if e.kind in kinds)

    def said_by_user(self, q):
        """Typed by the user or answered in an AskUserQuestion box."""
        return self._has(q, *USERS)

    def typed_by_user(self, q):
        """Typed by the user in a message (question-box answers do not count)."""
        return self._has(q, TYPED, AFTER)

    def beside_mark(self, q):
        """The words stand right next to a double quote in a message of the user's (4.1.3)."""
        q = re.escape(norm(q))
        return bool(q) and any(re.search(f'" ?{q}|{q} ?"', e.text) for e in self.entries if e.kind in USERS)

    def level_of(self, qs):
        """The level an evidence record with these user quotes gets: this record's source, or
        ``reconstructed-self`` when a quote is only in the session-added ``after_list``. A quote
        the user never said does not change the level: that is T4's error, not a level to add."""
        if self.source == RECONSTRUCTED and any(
                self.said_by_user(q) and not self._has(q, TYPED, ANSWER) for q in qs):
            return RECONSTRUCTED_SELF
        return self.source

    def _first_written(self, q):
        """Where Claude first wrote these words, in a message or in a tool's input (a plan is JSON:
        a quote stands there with its backslashes doubled, so they are left out of the comparison)."""
        bare = q.replace("\\", "")
        for at, e in enumerate(self.entries):
            if (e.kind == CLAUDE and q in e.text) or (e.kind == INPUT and bare in e.text.replace("\\", "")):
                return at
        return len(self.entries)

    def from_outside(self, q):
        """In one of the user's messages, or in tool output that came before Claude wrote the same
        words: not something only Claude wrote. For evidence without a **User:** line (4.1.1)."""
        q = norm(q)
        if not q:
            return False
        if any(q in e.text for e in self.entries if e.kind in USERS):
            return True
        return any(e.kind == OUTPUT and q in e.text for e in self.entries[:self._first_written(q)])

    def contains(self, q):
        """Said in the session: by the user, by Claude to the user, or by a tool (``from_outside``)."""
        return norm(q) in self.claude or self.from_outside(q)

    def only_in_tools(self, q):
        """It is in the file, but only where it proves nothing: a tool's input, or output after it."""
        return norm(q).replace("\\", "") in self.tools.replace("\\", "") and not self.contains(q)

    def __bool__(self):
        return bool(self.user or self.claude)


# ---------------------------------------------------------------- reading the app's file
def _strings(v):
    """Every string in a tool's input, as it is (not as JSON)."""
    if isinstance(v, str):
        return [v]
    return [s for x in (v.values() if isinstance(v, dict) else v if isinstance(v, list) else ()) for s in _strings(x)]


def _text(content):
    """The text of a message or of a tool's result: a string, or the text blocks of a list."""
    if isinstance(content, str):
        return content
    return "\n".join(b["text"] for b in content if isinstance(b, dict) and isinstance(b.get("text"), str)
                     ) if isinstance(content, list) else ""


def _ask_answers(result):
    """The user's own words in an AskUserQuestion result: answers and annotation notes."""
    if not isinstance(result, dict) or not isinstance(result.get("answers"), dict):
        return []
    out = [a for a in result["answers"].values() if isinstance(a, str) and a.strip()]
    notes = result.get("annotations")
    if isinstance(notes, dict):
        for n in notes.values():
            if isinstance(n, dict) and isinstance(n.get("notes"), str) and n["notes"].strip():
                out.append(n["notes"])
    return out


WORD = re.compile(r"[A-Za-z][A-Za-z_-]{0,40}")


def _name(v):
    """A kind's name as the app gives it; anything that does not look like one is not repeated."""
    return v if isinstance(v, str) and WORD.fullmatch(v) else "-" if v is None else f"({type(v).__name__})"


EMPTY_ORIGIN = "empty origin"


def _origin(d):
    """Who sent it: "human", another word, or None when the record does not say."""
    o = d.get(ORIGIN)
    return (o.get("kind") or "unknown") if isinstance(o, dict) else o


def _why_not_user(d):
    """Why a record in the user's place is not the user's words, or None. (reason, what to note)"""
    for flag, why in NOT_USER.items():
        if d.get(flag):
            return why, None
    if d.get(NOT_TYPED):
        return "not typed", None
    if ORIGIN in d and d[ORIGIN] is None:
        return EMPTY_ORIGIN, "an origin field with nothing in it (null)"
    if _origin(d) not in (None, HUMAN):
        return f"origin: {_name(_origin(d))}", None
    for key, value in d.items():
        if value and FLAG.fullmatch(key):
            return f"unknown flag: {_name(key)}", f"the flag {_name(key)}, which this reader does not know"
    return None, None


def _records(path):
    """The JSON objects of a session file; a line that is not one (a half-written last line) is left out."""
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            try:
                d = json.loads(raw) if raw.strip() else None
            except json.JSONDecodeError:
                continue
            if isinstance(d, dict):
                yield d


def from_jsonl(path):
    """Only the kinds of records and blocks known here are read; the others are counted in
    ``skipped`` and never stop the reading: the app adds new ones often."""
    entries, skipped, unknown = [], Counter(), Counter()
    asks, own = set(), set()   # ids of AskUserQuestion calls; of calls that ran this skill's programs

    def user_text(text, why):
        if why is None and text in INTERRUPTED:
            why = "note of an interruption"
        text = REMINDER.sub("", text)
        if not text.strip():
            return
        if why is None and COMMAND_OUTPUT.match(text):
            why = "output of a command"
        if why is None:
            entries.append(Entry(TYPED, text))
            return
        skipped[why] += 1
        if why.startswith("origin: ") or why == "output of a command":
            entries.append(Entry(OUTPUT, text))   # a tool's words, as far as anyone's

    for d in _records(path):
        kind = d.get("type")
        if d.get(SIDECHAIN):
            skipped["sub-agent"] += 1
            continue
        if kind == ATTACHMENT:
            a = d.get("attachment")
            # only what real files show: the user's message says origin human and commandMode prompt
            if (isinstance(a, dict) and a.get("type") == QUEUED and a.get("commandMode") == PROMPT
                    and _origin(a) == HUMAN):
                user_text(_text(a.get("prompt")), _why_not_user(a)[0])
            else:
                skipped["record: attachment"] += 1
            continue
        if kind not in (USER_RECORD, CLAUDE_RECORD):
            skipped[f"record: {_name(kind)}"] += 1
            continue
        why, note = _why_not_user(d) if kind == USER_RECORD else (None, None)
        if note:
            unknown[note] += 1
        content = (d.get("message") or {}).get("content")
        for b in [{"type": TEXT, "text": content}] if isinstance(content, str) else content or []:
            t = b.get("type") if isinstance(b, dict) else None
            if t == TEXT and kind == USER_RECORD:
                user_text(b.get("text") or "", why)
            elif t == TEXT:
                entries.append(Entry(CLAUDE, b.get("text") or ""))
            elif t == TOOL_USE:
                name, call, given = b.get("name") or "", b.get("id") or "", b.get("input")
                command = given.get("command") if isinstance(given, dict) else None
                if kind == CLAUDE_RECORD and name == ASK_TOOL and call:
                    asks.add(call)
                elif isinstance(command, str) and OWN_PROGRAM.search(command):
                    own.add(call)
                # a question box is shown to the user: its questions are Claude's words to them
                entries.append(Entry(CLAUDE if name == ASK_TOOL else INPUT, "\n".join(_strings(given)), name, call))
            elif t == TOOL_RESULT:
                call = b.get("tool_use_id")
                if kind == USER_RECORD and why is None and call in asks and not b.get("is_error"):
                    entries.extend(Entry(ANSWER, a, ASK_TOOL, call) for a in _ask_answers(d.get("toolUseResult")))
                entries.append(Entry(OWN_OUTPUT if call in own else OUTPUT, _text(b.get("content")), "", call or ""))
            else:
                skipped[f"block: {_name(t)}"] += 1
    notes = [f"{n} record(s) in the user's place have {what}: not counted as the user's words"
             for what, n in sorted(unknown.items())]
    return Transcript(entries=entries, skipped=skipped, notes=notes)


def dump(path):
    """Lines for `transcript FILE --dump`: how many records, blocks and flags of each kind the file
    has. Names the app gives and numbers only, never text from the conversation."""
    c = {k: Counter() for k in ("records", "blocks", "flags", "origin of user records", "queued while working",
                                "reminder tags in user records")}
    for d in _records(path):
        kind = d.get("type")
        c["records"][_name(kind)] += 1
        c["flags"].update(f"{_name(kind)} {_name(k)}" for k, v in d.items()
                          if v and (FLAG.fullmatch(k) or k == NOT_TYPED))
        a = d.get("attachment")
        if kind == ATTACHMENT and isinstance(a, dict) and a.get("type") == QUEUED:
            c["queued while working"][f"{_name(_origin(a))} {_name(a.get('commandMode'))}"] += 1
        if kind not in (USER_RECORD, CLAUDE_RECORD):
            continue
        content = (d.get("message") or {}).get("content")
        blocks = [{"type": TEXT}] if isinstance(content, str) else [b for b in content or [] if isinstance(b, dict)]
        c["blocks"].update(f"{kind} {_name(b.get('type'))}" for b in blocks)
        if kind == USER_RECORD and any(b.get("type") == TEXT for b in blocks):
            c["origin of user records"][_name(_origin(d)) if ORIGIN in d else "(no origin)"] += 1
            for tag in re.findall(r"<system-reminder(\s[^>]*)?>", _text(content)):
                c["reminder tags in user records"]["with attributes" if tag.strip() else "plain"] += 1
    t = from_jsonl(path)
    c["read as"] = Counter(e.kind for e in t.entries)
    c["not read"] = t.skipped
    return [line for title, counts in c.items() if counts
            for line in [f"{title}:"] + [f"  {n:6}  {k}" for k, n in sorted(counts.items(), key=lambda x: (-x[1], x[0]))]]


# ---------------------------------------------------------------- the other sources
def from_text(path):
    user, claude, cur = [], [], None
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            m = re.match(r"^(User|Kullanıcı|Claude):\s?(.*)$", line.rstrip("\n"))
            if m:
                cur = user if m.group(1) in ("User", "Kullanıcı") else claude
                cur.append(m.group(2))
            elif cur:
                cur[-1] += "\n" + line.rstrip("\n")   # the same message goes on
            else:
                claude.append(line.rstrip("\n"))
    return Transcript(user, claude)


def _messages(d, what):
    msgs = []
    for m in d:
        if isinstance(m, dict):
            if m.get("role", "user") != "user":
                continue   # 4.1.3: before, Claude's words given with their role counted as the user's
            m = m.get("text")
        if not isinstance(m, str):
            raise ValueError(f"every {what} is a string (or an object with a \"text\" string)")
        m = REMINDER.sub("", m)
        if m.strip():
            msgs.append(m)
    return msgs


def from_reconstructed(path):
    """A reconstructed record (D-080). Raises ValueError when it is not one."""
    with open(path, encoding="utf-8-sig") as f:
        d = json.load(f)
    by, after, turns, fetched = "fork", [], None, None
    if isinstance(d, dict):
        by, after, turns, fetched, d = (d.get("by", "fork"), d.get("after_list", []), d.get("turns"), d.get("fetched"),
                                        d.get("messages"))
    if turns is not None and turns != NO_TOOL and (isinstance(turns, bool) or not isinstance(turns, int) or turns < 0):
        raise ValueError(f'"turns" is the chat tool\'s turn count (a whole number) or "{NO_TOOL}", not {turns!r}')
    if by not in ("fork", "self"):
        raise ValueError(f'"by" is "fork" or "self", not {by!r}')
    if not isinstance(d, list) or not d:
        raise ValueError("no messages: a reconstructed record is a non-empty list of the user's messages")
    if not isinstance(after, list):
        raise ValueError('"after_list" is a list of messages the user typed after the confirmation list')
    msgs = _messages(d, "message")
    if not msgs:
        raise ValueError("every message is empty")
    t = Transcript(user=msgs, source=RECONSTRUCTED if by == "fork" else RECONSTRUCTED_SELF,
                   after_list=_messages(after, "after_list message"))
    t.turns, t.listed, t.fetched = turns, len(msgs), fetched_count(fetched, len(msgs))
    return t


def fetched_count(fetched, n):
    """How many of the record's ``n`` messages were completed from the server (Y8, step 2): "fetched"
    is that number, or the list of their places in "messages" (1 = the first). Raises ValueError."""
    if fetched is None:
        return 0
    if isinstance(fetched, list) and all(isinstance(k, int) and not isinstance(k, bool) for k in fetched):
        if len(set(fetched)) != len(fetched) or not all(1 <= k <= n for k in fetched):
            raise ValueError(f'"fetched" places must be different and between 1 and {n} (the record\'s messages)')
        return len(fetched)
    if isinstance(fetched, int) and not isinstance(fetched, bool) and 0 <= fetched <= n:
        return fetched
    raise ValueError(f'"fetched" is how many of the {n} messages were completed from the server (0…{n}), or the '
                     f"list of their places in \"messages\", not {fetched!r}")


# Y8 (4.2.0): is a reconstructed record whole? The tool that reads the chat on the server gives its
# turn count; Claude writes it into the record, as "turns", when the record is written ("none": the
# tool is not there). A turn is a message of the user's or of Claude's, so the server holds turns / 2
# of the user's messages; the message being answered at that moment is not among them yet. The
# program only counts and prints; Claude asks the user (step 2 or 3). A surface with a session file
# needs none of this. Measured (development project, 2026-12-21): 20 turns and 10 messages, 46 and
# 23, 56 and 28, 104 and 53 whole; 20 and 8, and 208 and 41 (compacted) not.
NO_TOOL = "none"


def count_note(turns, messages, fetched=0):
    """(code, detail) for the confirmation list. ``messages``: the record's messages, without
    after_list (those came after the count), the ones completed from the server included
    (``fetched``, said on the line). Whole: as many as the server holds, or one more."""
    if turns is None:
        return ("message count: not counted", f'the record has no "turns": the chat tool\'s turn count, written '
                f'with the record, or "{NO_TOOL}" when the tool is not there')
    if turns == NO_TOOL:
        return ("message count: not counted", "the tool that reads the chat is not there (turns: none): the full "
                "check's cost is shown to the user, who decides (step 3)")
    server = turns // 2
    head = (f"{messages} messages in the record ({fetched} of them completed from the server), " if fetched
            else f"{messages} messages in the record, ") + f"{server} on the server ({turns} turns / 2)"
    if messages < server:
        return ("message count: missing", f"{head}: {server - messages} missing (a compacted conversation?); "
                "the numbers are shown to the user, who decides (step 2)")
    if messages > server + 1:
        return ("message count", f"{head}: {messages - server} more than the server holds; check that the record "
                "holds only this session's typed messages")
    return ("message count", f"{head}: whole")


def load(path):
    if path.endswith(".jsonl"):
        return from_jsonl(path)
    if path.endswith(".json"):
        return from_reconstructed(path)
    return from_text(path)


def _slug(path):
    # lower case: Windows writes the same folder as C:\… and c:\…
    return re.sub(r"[^A-Za-z0-9]", "-", path).lower()


def find_with_note(home=None, cwd=None, mark=None):
    """(path or None, note or None). The app's session record for this session: the newest
    ``*.jsonl`` directly in the folder of ``~/.claude/projects`` that belongs to the working
    directory (sub-agent records live one level deeper and are not the session). The app names
    that folder after the directory the session started in, every character that is not a letter
    or a digit written as ``-``; the working directory or one of its parents is that directory.
    4.1.1: before, the newest record of *any* project was taken, so a session open in another
    project on the same computer gave the wrong record (and "quote not found" refusals).
    4.1.3: the working directory's real path is tried too (Windows gives some folders by a short
    name, RUNNER~1); the folder fewest steps above the working directory wins.
    When no folder matches: the only folder there is, or the newest record with a note.
    None when there is no record at all: the surface keeps none.

    ``mark`` (4.1.3): the word `transcript --mark` printed. Two sessions open in one folder have two
    records there, and the newest may be the other's; only this session's record holds the word. The
    record that holds it is returned, or None when none does or when the user typed nothing in it."""
    base = os.path.join(home or os.path.expanduser("~"), ".claude", "projects")
    folders = {}
    for p in glob.glob(os.path.join(base, "*", "*.jsonl")):
        if os.path.isfile(p):
            folders.setdefault(os.path.basename(os.path.dirname(p)), []).append(p)
    if not folders:
        return None, None
    newest = lambda files: max(files, key=os.path.getmtime)  # noqa: E731
    by_slug = {_slug(name): files for name, files in folders.items()}
    start = os.path.abspath(cwd or os.getcwd())
    found = [x for x in (_folder_of(d, by_slug) for d in (start, os.path.realpath(start))) if x]
    here = min(found, key=lambda x: x[0])[1] if found else []   # a tie: the path as it was given
    everything = [p for files in folders.values() for p in files]
    if mark is not None:
        return _with_mark(mark, here, everything)
    if here:
        return newest(here), None
    if len(folders) == 1:
        return newest(everything), None
    return newest(everything), (
        f"{len(folders)} project folders have session records and none belongs to the working "
        "directory; this is the newest of all of them. If quotes are not found, run the command "
        "from the project's folder or give the record's path with --transcript.")


def _folder_of(d, by_slug):
    """(steps up, files) of the nearest of the directory and its parents that has records, or None."""
    steps = 0
    while _slug(d) not in by_slug:
        d, below, steps = os.path.dirname(d), d, steps + 1
        if d == below:
            return None
    return steps, by_slug[_slug(d)]


def new_mark():
    """A word no other session has: the command's output puts it into this session's record."""
    return "pms-mark-" + secrets.token_hex(8)


def _with_mark(mark, here, everything):
    if not MARK.fullmatch(mark):
        raise ValueError("--mark takes the word `memory.py transcript --mark` printed (pms-mark-…)")
    by_age = lambda files: sorted(files, key=os.path.getmtime, reverse=True)  # noqa: E731
    for p in by_age(here) + by_age(set(everything) - set(here)):
        with open(p, "rb") as f:
            if not any(mark.encode() in line for line in f):
                continue
        if from_jsonl(p).count:
            return p, None
        return None, f"the record that holds the mark has no message the user typed: {p}"
    return None, "no session record holds the mark: this session's record is not on this computer"


def find(home=None, cwd=None, mark=None):
    return find_with_note(home, cwd, mark)[0]
