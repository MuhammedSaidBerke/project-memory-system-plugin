"""Migration v3 -> v4 (skill 4.0.0). Frozen once 4.0.0 ships: fixes go into a new migration.

Rules (the only changes this step makes):
  path        renamed files and folders, where a path is used as a reference
  id          K-NNN -> D-NNN, S-NNN -> Q-NNN (same number), not in quotes/backticks/code
  stamp       <!-- surum: -> <!-- updated:
  last-close  **Son kapanış:** -> **Last close:**
  title, heading                 fixed structural lines
  setting, setting-skill, setting-add   _settings.md keys and values, skill/skill_version/layout/language
              lines (the layout line names the target layout, D-054)
  ledger, ledger-status          archive/sessions.md structure and status values
  index-row   history rows under "## Old location → new location"
  regen       _instructions.md replaced by the given text (old bytes kept in the map)
  skip        .kilit (the upgrading session writes a fresh .lock)
  tried-split the "## Denendi, olmadı" section leaves kararlar.md (beta.2) ...
  create      ... and becomes tried.md, its lines changed only by the rules above
  create      archive/evidence-NNN.md: one record per valid D/X: the line itself, the first log
              entry that LISTS the id in its decisions/rejected field (beta.3, D-056 A), its level
              (quoted | listed, B) and the line's quotes found in that entry. An entry dated
              before the decision does not count. Nothing is interpreted; an id no entry lists
              gets no record and is listed by review() for the user (and the auditor) to complete.
              The checker re-reads every upgrade record with its own reader (I10, C).
"""
import re

from .. import checker, syntax
from .. import SKILL_NAME, TOOL_VERSION as TARGET_VERSION  # the skill's, so this file never changes with the version
from ..engine import Fail, apply_subs, join, map_entry, non_overlapping, sha, slug, split
from ..layouts import v3, v4_b2 as v4

ID = "v3-to-v4"
FROM, TO = v3.ID, v4.ID
KIND = "upgrade"
SKILL_LINES = [f"- skill: {SKILL_NAME}", f"- skill_version: {TARGET_VERSION}", f"- layout: {v4.ID}"]
OPTIONS = {"instructions": "bytes or None"}
LANGUAGE = "tr"  # v3 memories are Turkish; upgrade never changes the language (that is language.py)

FILES = {"_ayarlar.md": "_settings.md", "durum.md": "status.md", "kararlar.md": "decisions.md",
         "_fihrist.md": "_index.md", "_talimat.md": "_instructions.md",
         "arsiv/sohbetler.md": "archive/sessions.md", "bilgi/genel.md": "topics/general.md"}
DIRS = [("bilgi/", "topics/"), ("plan/", "plans/"), ("kaynaklar/", "sources/"), ("arsiv/", "archive/")]
SKIPPED = {v3.LOCK}
SPECIAL = {"hafiza/": "memory/", ".kilit": ".lock", "hafiza/.kilit": "memory/.lock"}
TITLES = {"Ayarlar": "Settings", "Durum": "Status", "Kararlar": "Decisions", "Fihrist": "Index",
          "Proje talimatı": "Project instructions", "Sohbet defteri": "Session ledger"}
HEADINGS = {
    "## Neredeyiz": "## Where we are", "## Yarım kalan iş": "## Unfinished work",
    "## Sıradaki adımlar": "## Next steps", "## Açık sorular": "## Open questions",
    "## ⚠ Dikkat": "## ⚠ Watch out", "## Kararlar": "## Decisions",
    "## Denendi, olmadı": "## Tried, did not work",
    "## Çalışma kuralları ve tuzaklar": "## Working rules and pitfalls",
    "## Konular": "## Topics", "## Plan ve arşiv": "## Plans and archive",
    "## Eski yer → yeni yer": v4.HISTORY_HEADING, "## Özet": "## Summary",
    "## Alt konular": "## Subtopics", "## Alt sayfalar": "## Subpages",
    "## Kararlar (ayrıntı)": "## Decisions (detail)",
    "## Denendi, olmadı (ayrıntı)": "## Tried, did not work (detail)",
    "## Açık sorular (ayrıntı)": "## Open questions (detail)",
    "## Ne buldu": "## What it found", "## Birebir alıntılar": "## Verbatim quotes",
    "## Kullanıcının yorumu": "## User's notes", "## Tezde nerede": "## Where in the thesis",
}
ANCHORS = {"kararlar-ayrinti": "decisions-detail", "denendi-olmadi-ayrinti": "tried-did-not-work-detail",
           "acik-sorular-ayrinti": "open-questions-detail", "alt-konular": "subtopics",
           "alt-sayfalar": "subpages", "ozet": "summary", "neredeyiz": "where-we-are",
           "siradaki-adimlar": "next-steps", "acik-sorular": "open-questions", "kararlar": "decisions",
           "denendi-olmadi": "tried-did-not-work", "calisma-kurallari-ve-tuzaklar": "working-rules-and-pitfalls",
           "yarim-kalan-is": "unfinished-work", "dikkat": "watch-out", "konular": "topics",
           "plan-ve-arsiv": "plans-and-archive"}
KEYS = {"tanim": "description", "profil": "profiles", "depo": "store", "kok": "root", "repo": "repo",
        "proje_kopyasi": "project_copy", "hesaplar": "accounts", "hesap_etiketleri": "account_labels",
        "sohbet_adi": "session_name", "uzak": "remote", "yedek_hatirlat": "backup_reminder",
        "saglik_komutu": "health_command", "cekirdek_konular": "core_topics", "dil/ad": "naming",
        "sinirlar": "limits", "bib": "bib"}
FREE_KEYS = {"description", "naming", "repo", "remote", "bib", "account_labels", "core_topics", "health_command"}
VALUES = {"evet": "yes", "hayir": "no", "yok": "none", "varsayilan": "default", "proje": "project",
          "tek": "single", "coklu": "multi", "genel": "general", "yazilim": "software",
          "akademik": "academic", "hafiza/": "memory/"}
LEDGER_STATUS = {"açık": "open", "kapandı": "closed", "acil": "emergency", "bırakıldı": "abandoned"}
LEDGER_LINES = {
    "rows": "Rows are never deleted. Only the Closed and Status columns change (and Topic when the user renames a chat).",
    "status": "Status: open | closed | emergency | abandoned",
    "header": "| No | Topic | Account | Opened | Closed | Status |",
}
OLD_HINTS = ["_ayarlar.md", "durum.md", "kararlar.md", "_fihrist.md", "_talimat.md", "bilgi/", "plan/",
             "kaynaklar/", "arsiv/", "hafiza/"]
ARCHIVE_NOTE = "- In archive files K-### = D-### and S-### = Q-### (same numbers)."


# ---------------------------------------------------------------- paths
class Paths:
    def __init__(self, files):
        self.files = {rel: self.map_file(rel) for rel in files if rel not in SKIPPED}
        self.dirs = {"/".join(rel.split("/")[:i]) + "/" for rel in files for i in range(1, rel.count("/") + 1)}
        targets = list(self.files.values())
        if len(targets) != len(set(targets)):
            raise Fail("two files would get the same new path")

    def map_file(self, rel):
        if rel in FILES:
            return FILES[rel]
        m = re.match(r"^arsiv/gunluk-(\d+)\.md$", rel)
        if m:
            return f"archive/log-{m.group(1)}.md"
        for a, b in DIRS:
            if rel.startswith(a):
                return b + rel[len(a):]
        return rel

    def token(self, tok):
        if tok in SPECIAL:
            return SPECIAL[tok]
        base, hash_, anchor = tok.partition("#")
        prefix = ""
        if base.startswith(v3.ROOT_NAME):
            prefix, base = v4.ROOT_NAME, base[len(v3.ROOT_NAME):]
        if base in self.files:
            nb = self.files[base]
        elif base in self.dirs:
            nb = self.map_file(base)
        else:
            return None
        return prefix + nb + (hash_ + anchor_to_v4(anchor) if hash_ else "")


def anchor_to_v4(anchor):
    """A link's anchor follows its heading: structural headings get their English anchor, and an id
    in a heading renamed by rule d (K-048 -> D-048) is renamed in the anchor too (`-k-048` -> `-d-048`)."""
    if anchor in ANCHORS:
        return ANCHORS[anchor]
    return re.sub(r"(?<![a-z0-9])([ks])-(\d{3,})(?![0-9])",
                  lambda m: {"k": "d", "s": "q"}[m.group(1)] + "-" + m.group(2), anchor)


# ---------------------------------------------------------------- line rules
def setting_line(line):
    if line.strip() == "- ek kurallar:":
        return ["- extra rules:"]
    m = re.match(r"^- ([a-z_/]+):(\s?)(.*)$", line)
    if not m or m.group(1) not in KEYS:
        return None
    key, sp, val = KEYS[m.group(1)], m.group(2), m.group(3)
    if key in FREE_KEYS:
        val = "none" if val.strip() == "yok" else val
    elif "," in val:
        val = ", ".join(VALUES.get(x.strip(), x.strip()) for x in val.split(","))
    else:
        val = VALUES.get(val.strip(), val)
    if key == "session_name":
        val = val.replace("(Konu N)", "(Topic N)")
    return [f"- {key}:{sp}{val}"]


def title_line(line):
    m = re.match(r"^# (.+) — (.+)$", line)
    return f"# {m.group(1)} — {TITLES[m.group(2)]}" if m and m.group(2) in TITLES else None


def ledger_line(line):
    if title_line(line):
        return title_line(line)
    for prefix, key in (("Satır silinmez", "rows"), ("Durum: ", "status"), ("| No |", "header")):
        if line.startswith(prefix):
            return LEDGER_LINES[key]
    return None


def ledger_status_sub(line):
    m = re.match(r"^(\|.*\| )([^|]+?)( \|\s*)$", line)
    if m and m.group(2) in LEDGER_STATUS:
        return [[len(m.group(1)), m.group(2), LEDGER_STATUS[m.group(2)], "ledger-status"]]
    return []


def line_subs(line, paths, first):
    found = []
    for start, tok, _kind in syntax.references(line):
        new = paths.token(tok)
        if new is not None and new != tok:
            found.append([start, tok, new, "path"])
    spans = syntax.protected_spans(line)
    for m in re.finditer(r"\b([KS])-(\d{3,})\b", line):
        if not syntax.inside(m.start(), spans):
            found.append([m.start(), m.group(0), ("D-" if m.group(1) == "K" else "Q-") + m.group(2), "id"])
    if first and line.startswith("<!-- surum:"):
        found.append([0, "<!-- surum:", "<!-- updated:", "stamp"])
    if line.startswith("**Son kapanış:**"):
        found.append([0, "**Son kapanış:**", "**Last close:**", "last-close"])
    return non_overlapping(found)


def index_rows(paths, old_tree):
    rows = [f"- `{rel}` → {paths.files[rel]}" for rel in sorted(paths.files) if paths.files[rel] != rel]
    if any(re.search(rb"\b[KS]-\d{3}", d) for d in old_tree.values()):
        rows.append(ARCHIVE_NOTE)
    return rows



# ---------------------------------------------------------------- beta.2: tried.md and evidence
TRIED_OLD, TRIED_NEW, TRIED = "## Denendi, olmadı", "## Tried, did not work", "tried.md"
EVIDENCE_LIMIT = 40 * 1024
DEF = re.compile(r"^- \*\*([DX]-\d{3,})\*\* (.*)$")
SHORT = re.compile(r"· (?:full|tam) →")
REPLACES = re.compile(r"(?:replaces|yerini aldı): ((?:[DX]-\d{3,})(?:, [DX]-\d{3,})*)")
QUOTE = re.compile(r'"([^"\n]{4,})"|“([^”\n]{4,})”')
LOG = re.compile(r"^archive/log-(\d{3,})\.md$")
EVIDENCE_INTRO = ("One record per valid decision (D) and tried item (X): the user's words and the log entry "
                  "they come from. Records opened by upgrade carry the line itself and the log entries that "
                  "mention it.")


def tried_range(lines):
    """(start, end) of the X section in kararlar.md: its heading up to the next '## ' heading."""
    code = syntax.code_lines(lines)
    starts = [i for i, l in enumerate(lines) if l == TRIED_OLD and i not in code]
    if len(starts) != 1:
        return None
    end = next((i for i in range(starts[0] + 1, len(lines)) if lines[i].startswith("## ") and i not in code),
               len(lines))
    return starts[0], end


def project_name(lines):
    m = re.match(r"^# (.+) — .+$", lines[0]) if lines else None
    return m.group(1) if m else "Project"


def make_tried(old_tree, paths):
    """tried.md bytes, derived only from kararlar.md and the substitution rules."""
    _bom, lines = split(old_tree[v3.DECISIONS])
    code = syntax.code_lines(lines)
    stamp = next((l for l in lines[1:3] if l.startswith("<!-- surum:")), None)
    body = []
    r = tried_range(lines)
    if r:
        for i in range(r[0] + 1, r[1]):
            line = lines[i]
            body.append(line if i in code else apply_subs(line, line_subs(line, paths, False)))
        while body and body[-1].strip() == "":
            body.pop()
    head = [f"# {project_name(lines)} — Tried"]
    if stamp:
        head.append(stamp.replace("<!-- surum:", "<!-- updated:", 1))
    return join(False, head + ["", TRIED_NEW] + body + [""])


def _text(data):
    return split(data)[1]


def _defs(tree):
    """{id: line} for valid D/X (full line preferred; a short X line counts), and the replaced set."""
    defs, short, replaced = {}, {}, set()
    for rel in sorted(tree):
        if rel.startswith(v4.ARCHIVE) or not rel.endswith(".md"):
            continue
        lines = _text(tree[rel])
        code = syntax.code_lines(lines)
        for i, line in enumerate(lines):
            m = DEF.match(line) if i not in code else None
            if not m:
                continue
            if SHORT.search(m.group(2)):
                short.setdefault(m.group(1), line)
                continue
            defs.setdefault(m.group(1), line)
            rr = REPLACES.search(m.group(2))
            if rr:
                replaced.update(rr.group(1).split(", "))
    out = {i: defs.get(i) or short[i] for i in set(defs) | set(short) if i not in replaced}
    return out


def _logs(tree):
    """[(path, anchor, text)] of every log entry, in order, and the anchor counts."""
    entries, count = [], {}
    files = sorted((int(LOG.match(r).group(1)), r) for r in tree if LOG.match(r))
    for _n, rel in files:
        cur, buf = None, []
        for line in _text(tree[rel]) + ["## "]:
            if line.startswith("## "):
                if cur is not None:
                    a = slug(cur[3:])
                    entries.append((rel, a, "\n".join([cur] + buf)))
                    count[a] = count.get(a, 0) + 1
                cur, buf = (line if line.startswith("## [") else None), []
            elif cur is not None:
                buf.append(line)
    return entries, count


# beta.3 (D-056, layer A): an id is backed only where a log entry LISTS it in its own field.
# Decisions in **Kararlar:** / **Decisions:**, tried items in **Elenenler ve nedenleri:** /
# **Rejected and why:**. A field runs from its label line to the next **Label:** line.
# Ranges are opened: "…" and "..." with or without spaces (K-001 … K-009, K-003…K-019, the skill's
# own range form); "–" and "—" only without spaces (K-005–K-006), because " — " separates a
# decision from its reason in this skill's lines. A bare end number only without spaces
# (K-005…007). An id after "yerini aldı:"/"replaces:" and a bold id (a copied old line) do not
# count; an entry dated before the decision cannot back it. Field labels match in any case. The first such entry is taken.
FIELDS = {"D": ("kararlar", "decisions"), "X": ("elenenler ve nedenleri", "rejected and why")}
LABEL = re.compile(r"^\*\*([^*\n]+?):\*\*")
ONE_ID = re.compile(r"\b([KDX])-(\d{3,})\b")
RANGE = re.compile(r"\b([KDX])-(\d{3,})(?:\s*(?:…|\.\.\.)\s*([KDX])-|(?:…|\.\.\.|–|—)(?:([KDX])-)?)(\d{3,})\b")
# not a listing: the id after "yerini aldı:"/"replaces:", and a bold id, which starts the verbatim
# old line of a replaced decision ("- **K-052** ...") copied into the field
NOT_COUNTED = re.compile(r"(?:yerini aldı|replaces):\s*[KDX]-\d{3,}(?:\s*(?:,|…|\.\.\.|–|—)\s*(?:[KDX]-)?\d{3,})*"
                         r"|\*\*[KDX]-\d{3,}\*\*")
DATE = re.compile(r"\((\d{4}-\d{2}-\d{2})")
ENTRY_DATE = re.compile(r"^## \[(\d{4}-\d{2}-\d{2})\]")
MARK = re.compile(r"^[✗⊘] ")


def field_text(text, names):
    """The text of the named fields of one log entry (label line included)."""
    out, inside = [], False
    for line in text.split("\n")[1:]:
        m = LABEL.match(line)
        if m:
            inside = m.group(1).strip().lower() in names
        if inside:
            out.append(line)
    return "\n".join(out)


def listed_ids(text, kind):
    """Ids of `kind` (D or X) listed in the entry's field for that kind; K counts as D."""
    field = NOT_COUNTED.sub(" ", field_text(text, FIELDS[kind]))
    want = "KD" if kind == "D" else "X"
    found = set()
    for m in RANGE.finditer(field):
        k1, a, k2, b = m.group(1), int(m.group(2)), m.group(3) or m.group(4) or m.group(1), int(m.group(5))
        if k1 in want and k2 in want and a <= b <= a + 999:
            found.update(f"{kind}-{n:03d}" for n in range(a, b + 1))
    for m in ONE_ID.finditer(field):
        if m.group(1) in want:
            found.add(f"{kind}-{m.group(2)}")
    return found


def line_core(line):
    """The definition text without id, mark, date and links: what a log entry may repeat."""
    body = DEF.match(line).group(2)
    d = DATE.search(body)
    core = body[:d.start()].rstrip() if d else body.split(" → ")[0].rstrip()
    return MARK.sub("", core)


def _backs(entry, i, line):
    m = ENTRY_DATE.match(entry)
    d = DATE.search(DEF.match(line).group(2))
    if m and d and m.group(1) < d.group(1):
        return False
    # both readers must agree: this step's and the checker's own (I10); when they differ the id gets
    # no record and goes to the user, so no record is written that the checker would refuse (4.0.1)
    return i in listed_ids(entry, i[0]) and i in checker.field_ids(entry, i[0])


def evidence_records(tree):
    """(records, unresolved): records as line lists, ids that no single log entry lists in its field."""
    defs = _defs(tree)
    entries, count = _logs(tree)
    records, unresolved = [], []
    for i in sorted(defs, key=lambda x: (x[0], int(x[2:]))):
        hits = [(rel, a, t) for rel, a, t in entries if count[a] == 1 and _backs(t, i, defs[i])]
        if not hits:
            unresolved.append(i)
            continue
        rel, a, text = hits[0]
        found = [q1 or q2 for q1, q2 in QUOTE.findall(defs[i]) if (q1 or q2) in text]
        core = line_core(defs[i])
        level = "quoted" if found or (len(core) >= 4 and core in text) else "listed"
        rec = [f"## {i}", f"**Line:** {defs[i]}", f"**Log:** → {rel}#{a}", f"**Level:** {level}"]
        rec += [f"**Also in:** → {r2}#{a2}" for r2, a2, _t in hits[1:]]
        rec += [f'**Quote:** "{q}"' for q in found]
        rec.append("**Source:** upgrade")
        records.append(rec)
    return records, unresolved


def make_evidence(tree, project, stamp):
    """{path: bytes} of archive/evidence-NNN.md, records kept whole, a new file at 40 KB."""
    records, _ = evidence_records(tree)
    files, cur, n = {}, None, 0

    def start(k):
        head = [f"# {project} — Evidence {k}"] + ([stamp] if stamp else []) + ["", EVIDENCE_INTRO]
        return head

    cur, n = start(1), 1
    for rec in records:
        if cur and len(join(False, cur + [""] + rec + [""])) > EVIDENCE_LIMIT and len(cur) > 4:
            files[f"archive/evidence-{n:03d}.md"] = join(False, cur + [""])
            n += 1
            cur = start(n)
        cur = cur + [""] + rec
    files[f"archive/evidence-{n:03d}.md"] = join(False, cur + [""])
    return files


def created(old_tree, base_tree, paths):
    """The files this step creates, derived from the old root and the mapped (non-created) files."""
    tried = make_tried(old_tree, paths)
    lines = _text(old_tree[v3.DECISIONS])
    stamp = next((l.replace("<!-- surum:", "<!-- updated:", 1) for l in lines[1:3] if l.startswith("<!-- surum:")),
                 None)
    full = dict(base_tree)
    full[TRIED] = tried
    out = {TRIED: tried}
    out.update(make_evidence(full, project_name(lines), stamp))
    return out


def review(new_tree):
    """Ids the program could not back with a log entry: complete them with the user."""
    _records, unresolved = evidence_records(new_tree)
    return [f"{i}: no log entry lists it in its decisions/rejected field; evidence needs the user's words "
            "(and the auditor)" for i in unresolved]

# ---------------------------------------------------------------- interface
def detect(tree):
    return v3.detect(tree)


def build(tree, options):
    language = LANGUAGE
    instructions = options.get("instructions")
    if not detect(tree):
        if v3.is_stub(tree):
            raise Fail("this root was already upgraded (moved-stub found)")
        raise Fail("not a v3 root: v1/v2 projects first run 'geçiş' with sohbet-kapanisi")
    paths = Paths(tree.keys())
    new_tree, files = {}, []
    for rel in sorted(tree):
        data = tree[rel]
        if rel in SKIPPED:
            files.append({"old": rel, "new": None, "kind": "skip", "sha": sha(data)})
            continue
        new_rel = paths.files[rel]
        if (rel.startswith(v3.ARCHIVE) and rel != v3.LEDGER) or not rel.endswith(".md"):
            new_tree[new_rel] = data
            files.append({"old": rel, "new": new_rel, "kind": "copy", "sha": sha(data)})
            continue
        if rel == v3.INSTRUCTIONS and instructions is not None:
            new_tree[new_rel] = instructions
            files.append({"old": rel, "new": new_rel, "kind": "regen", "rule": "instructions",
                          "old_hex": data.hex(), "new_hex": instructions.hex(), "sha": sha(data)})
            continue
        _bom, lines = split(data)
        code = syntax.code_lines(lines)
        segs, lang_added, rows_added = [], False, False
        tried = tried_range(lines) if rel == v3.DECISIONS else None
        for i, line in enumerate(lines):
            new_lines, rule, subs = None, None, []
            if tried and tried[0] <= i < tried[1]:
                segs.append({"o": i, "old": line, "new": [], "rule": "tried-split"})
                continue
            if i not in code:
                if rel == v3.SETTINGS:
                    if line.startswith("- skill:"):
                        new_lines, rule = list(SKILL_LINES), "setting-skill"
                    elif line.startswith("- skill_yapi:"):
                        new_lines, rule = [], "setting-skill"
                    elif setting_line(line) not in (None, [line]):
                        new_lines, rule = setting_line(line), "setting"
                if new_lines is None and rel == v3.LEDGER:
                    ll = ledger_line(line)
                    if ll is not None and ll != line:
                        new_lines, rule = [ll], "ledger"
                    else:
                        subs = ledger_status_sub(line)
                if new_lines is None and rel != v3.LEDGER:
                    if title_line(line):
                        new_lines, rule = [title_line(line)], "title"
                    elif line in HEADINGS:
                        new_lines, rule = [HEADINGS[line]], "heading"
                if new_lines is None:
                    subs = non_overlapping(subs + line_subs(line, paths, i < 3))
            if new_lines is not None:
                segs.append({"o": i, "old": line, "new": new_lines, "rule": rule})
            elif subs:
                segs.append({"o": i, "subs": subs})
            if rel == v3.SETTINGS and line.startswith("- tanim:") and not lang_added:
                segs.append({"o": None, "after": i, "new": [f"- language: {language}"], "rule": "setting-add"})
                lang_added = True
            if rel == v3.INDEX and line == "## Eski yer → yeni yer" and not rows_added:
                rows = index_rows(paths, tree)
                if rows:
                    segs.append({"o": None, "after": i, "new": rows, "rule": "index-row"})
                rows_added = True
        if rel == v3.SETTINGS and not lang_added:
            pos = next((k for k, s in enumerate(lines) if s.startswith("- skill:")), 0)
            segs.append({"o": None, "after": pos, "new": [f"- language: {language}"], "rule": "setting-add"})
        if rel == v3.INDEX and not rows_added:
            rows = index_rows(paths, tree)
            if rows:
                last = max(0, len(lines) - (2 if lines[-1] == "" else 1))
                segs.append({"o": None, "after": last, "new": ["", v4.HISTORY_HEADING] + rows, "rule": "index-row"})
        entry = map_entry(rel, new_rel, data, segs)
        from ..engine import forward_file
        new_tree[new_rel] = forward_file(data, entry)
        files.append(entry)
    if v3.DECISIONS in tree:
        for path, data in sorted(created(tree, new_tree, paths).items()):
            if path in new_tree:
                raise Fail(f"{path}: the old root already has a file that upgrade must create")
            new_tree[path] = data
            files.append({"old": None, "new": path, "kind": "create", "rule": "create", "new_hex": data.hex(),
                          "sha": sha(data)})
    step = {"id": ID, "from": FROM, "to": TO, "from_skill": v3.skill_line(tree),
            "options": {"language": language, "instructions": instructions is not None},
            "files": files}
    return new_tree, step


class Ctx:
    def __init__(self, old_tree, step):
        self.paths = Paths(old_tree.keys())
        self.language = LANGUAGE
        self.rows = set(index_rows(self.paths, old_tree))
        self.old_tree = old_tree
        lines = _text(old_tree[v3.DECISIONS]) if v3.DECISIONS in old_tree else []
        self.tried = tried_range(lines)
        # the mapped files are proved one by one; the created ones are derived again from them
        from ..engine import forward_step
        base = forward_step(old_tree, {"files": [e for e in step["files"] if e["kind"] != "create"]})
        self.created = created(old_tree, base, self.paths) if v3.DECISIONS in old_tree else {}


def context(old_tree, step):
    return Ctx(old_tree, step)


def check_file(ctx, e):
    if e["kind"] == "create":
        want = ctx.created.get(e["new"])
        if want is None:
            return "this step does not create such a file"
        return None if bytes.fromhex(e["new_hex"]) == want else "created file is not what the rules derive"
    if e["kind"] == "skip":
        return None if e["old"] in SKIPPED else "skipping this file is not allowed"
    if e["new"] != ctx.paths.files.get(e["old"]):
        return f"new path {e['new']} is not the mapped path"
    if e["kind"] == "regen" and e["old"] != v3.INSTRUCTIONS:
        return "only _talimat.md may be regenerated"
    if e["kind"] == "copy" and e["old"].endswith(".md") and not e["old"].startswith(v3.ARCHIVE):
        return "a memory file outside the archive must be mapped, not copied"
    return None


def check_segment(ctx, e, seg):
    if "subs" in seg:
        for start, old, new, r in seg["subs"]:
            if r == "path":
                if ctx.paths.token(old) != new:
                    return f"path {old} -> {new} is not the mapped path"
            elif r == "id":
                if not re.fullmatch(r"[KS]-\d{3,}", old) or new != ("D-" if old[0] == "K" else "Q-") + old[2:]:
                    return f"id {old} -> {new} not allowed"
            elif r == "stamp":
                if (old, new, start) != ("<!-- surum:", "<!-- updated:", 0):
                    return "bad stamp change"
            elif r == "last-close":
                if (old, new, start) != ("**Son kapanış:**", "**Last close:**", 0):
                    return "bad last-close change"
            elif r == "ledger-status":
                if e["old"] != v3.LEDGER or LEDGER_STATUS.get(old) != new:
                    return "bad ledger status"
            else:
                return f"unknown rule {r}"
        return None
    rule, old, new = seg.get("rule"), seg.get("old"), seg["new"]
    if rule == "tried-split":
        t = ctx.tried
        ok = e["old"] == v3.DECISIONS and t and t[0] <= seg["o"] < t[1] and new == []
        return None if ok else "only the X section of kararlar.md moves to tried.md"
    one_lang = len(new) == 1 and new[0] == f"- language: {ctx.language}"
    if rule == "setting":
        return None if e["old"] == v3.SETTINGS and setting_line(old) == new else "bad settings line"
    if rule == "setting-skill":
        if e["old"] == v3.SETTINGS and old.startswith("- skill:") and new == SKILL_LINES:
            return None
        if e["old"] == v3.SETTINGS and old.startswith("- skill_yapi:") and new == []:
            return None
        return "bad skill line"
    if rule == "setting-add":
        return None if e["old"] == v3.SETTINGS and one_lang else "bad added setting"
    if rule == "title":
        return None if [title_line(old)] == new else "bad title"
    if rule == "heading":
        return None if old in HEADINGS and [HEADINGS[old]] == new else "bad heading"
    if rule == "ledger":
        return None if e["old"] == v3.LEDGER and [ledger_line(old)] == new else "bad ledger line"
    if rule == "index-row":
        if e["old"] != v3.INDEX:
            return "history rows outside the index"
        bad = [l for l in new if l not in ("", v4.HISTORY_HEADING) and l not in ctx.rows]
        return f"bad index row: {bad[0]}" if bad else None
    return f"unknown rule {rule}"


def identifiers(tree, side):
    """Id numbers per kind, K=D and S=Q, outside the archive (ids left in quotes or code count as well)."""
    archive, ledger = (v3.ARCHIVE, v3.LEDGER) if side == "old" else (v4.ARCHIVE, v4.LEDGER)
    found = {}
    for rel, d in tree.items():
        if (rel.startswith(archive) and rel != ledger) or not rel.endswith(".md"):
            continue
        for m in re.finditer(r"\b([KDSQXE])-(\d{3,})\b", d.decode("utf-8", "replace")):
            kind = {"K": "D", "S": "Q"}.get(m.group(1), m.group(1))
            found.setdefault(kind, set()).add(int(m.group(2)))
    return {k: sorted(v) for k, v in found.items()}


def link_errors(new_tree):
    """The layout's link check, except that repeated "-" in an anchor count as one (`#faz-5--cila` is
    the heading "Faz 5 — Cila" by the anchor recipe; slug() writes it with one "-")."""
    out = []
    for e in v4.link_errors(new_tree, OLD_HINTS):
        m = re.match(r"^.+?:\d+: missing heading #(\S+) in (\S+)$", e)
        if m and m.group(2) in new_tree:
            heads = set()
            for line in split(new_tree[m.group(2)])[1]:
                if line.startswith("#"):
                    heads.add(slug(line.lstrip("#")))
                    explicit = re.search(r"\{#([A-Za-z0-9_-]+)\}\s*$", line)   # `{#name}` at the end
                    if explicit:
                        heads.add(explicit.group(1))
            if m.group(1) in heads or re.sub(r"-+", "-", m.group(1)) in heads:
                continue
        out.append(e)
    return out


def mentions(new_tree):
    return v4.mentions(new_tree, OLD_HINTS, r"\b[KS]-\d{3}")
