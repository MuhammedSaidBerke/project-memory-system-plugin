"""Layout v4-b2 (skill 4.0.0-beta.2 and every later version that keeps it): memory/, English
structure, content and markers in `language`. A root with no `- layout:` line in _settings.md is
v4-b2. Frozen: a project uses it (pms-test, 2026-11-07); a fix is a new layout and step (D-055)."""
import re

from .. import syntax
from ..engine import slug, split

ID = "v4-b2"
SETTINGS = "_settings.md"
INDEX = "_index.md"
LEDGER = "archive/sessions.md"
ARCHIVE = "archive/"
LOCK = ".lock"
INSTRUCTIONS = "_instructions.md"
ROOT_NAME = "memory/"
CORE = ("_settings.md", "status.md", "decisions.md", "tried.md", "_index.md", "_instructions.md")
EVIDENCE = "archive/evidence-"  # archive/evidence-NNN.md (beta.2): one record per valid D/X
FOLDERS = ("topics/", "plans/", "sources/", "archive/")
FIXED_TOPICS = ("topics/general.md",)
HISTORY_HEADING = "## Old location → new location"
LANGUAGES_WITH_MARKERS = ("en", "tr")

# (tr, en, context regex with {m}); markers follow `language`
MARKERS = [
    ("taşındı →", "moved →", r"(?:^|(?<=^- )|(?<=^  - )){m}"),
    ("yerini aldı:", "replaces:", r"(?<=· ){m}"),
    ("yeniden bak:", "look again:", r"(?<=· ){m}"),
    ("aç:", "open:", r"(?<= · ){m}"),
    ("İlgili:", "Related:", r"^{m}"),
    ("Üst konu:", "Parent topic:", r"^{m}"),
    ("kanıt:", "proof:", r"(?:(?<=\()|(?<=; )){m}"),
    ("kaynak:", "source:", r"(?:(?<=\()|(?<=; )){m}"),
    ("[K: ", "[S: ", r"{m}"),
    ("[B]", "[U]", r"{m}"),
    ("[KAYNAK GEREKLİ]", "[SOURCE NEEDED]", r"{m}"),
    ("tam →", "full →", r"(?<=· ){m}"),       # short X line (beta.2)
    ("oku →", "read →", r"(?<= — ){m}"),      # summary line after a core overflow (beta.2)
]


def marker_pairs(src_lang, dst_lang):
    if (src_lang, dst_lang) == ("tr", "en"):
        return [(t, e, c) for t, e, c in MARKERS]
    if (src_lang, dst_lang) == ("en", "tr"):
        return [(e, t, c) for t, e, c in MARKERS]
    return []


def marker_subs(line, src_lang, dst_lang):
    spans = syntax.protected_spans(line)
    out = []
    for src, dst, ctx in marker_pairs(src_lang, dst_lang):
        for m in re.finditer(ctx.format(m=re.escape(src)), line):
            if not syntax.inside(m.start(), spans):
                out.append([m.start(), src, dst, "marker"])
    return out


def language(tree):
    for l in split(tree.get(SETTINGS, b""))[1]:
        if l.startswith("- language:"):
            return l.split(":", 1)[1].strip()
    return None


def skill_version(tree):
    for l in split(tree.get(SETTINGS, b""))[1]:
        if l.startswith("- skill_version:"):
            return l.split(":", 1)[1].strip()
    return None


def detect(tree):
    v = skill_version(tree)
    return SETTINGS in tree and v is not None and v.split(".")[0] == "4"


def identifiers(tree):
    found = {}
    for rel, d in tree.items():
        if (rel.startswith(ARCHIVE) and rel != LEDGER) or not rel.endswith(".md"):
            continue
        for m in re.finditer(r"\b([DQXE])-(\d{3,})\b", d.decode("utf-8", "replace")):
            found.setdefault(m.group(1), set()).add(int(m.group(2)))
    return {k: sorted(v) for k, v in found.items()}


def link_errors(tree, old_hints=()):
    """Broken references outside archive/ (history rows under HISTORY_HEADING are records, not links)."""
    errs = []
    heads = {rel: {slug(l.lstrip("#")) for l in split(d)[1] if l.startswith("#")}
             for rel, d in tree.items() if rel.endswith(".md")}
    memory_like = FOLDERS + CORE + tuple(old_hints)
    for rel, d in tree.items():
        if rel.startswith(ARCHIVE) or not rel.endswith(".md"):
            continue
        lines = split(d)[1]
        code = syntax.code_lines(lines)
        history = False
        for n, line in enumerate(lines):
            if n in code:
                continue
            if line.startswith("## "):
                history = line == HISTORY_HEADING
            for _start, tok, kind in syntax.references(line):
                if history and kind == "tick":
                    continue
                base, _, anchor = tok.partition("#")
                if base.startswith(ROOT_NAME):
                    base = base[len(ROOT_NAME):]
                if not base.endswith(".md") or not base.startswith(memory_like):
                    continue
                if base not in tree:
                    errs.append(f"{rel}:{n + 1}: broken link {tok}")
                elif anchor and anchor not in heads.get(base, set()):
                    errs.append(f"{rel}:{n + 1}: missing heading #{anchor} in {base}")
    return errs


def mentions(tree, hints, id_pattern=None):
    """Lines outside archive/ that still mention old names (content, left as it is)."""
    out = []
    for rel, d in sorted(tree.items()):
        if (rel.startswith(ARCHIVE) and rel != LEDGER) or not rel.endswith(".md"):
            continue
        history = False
        for n, line in enumerate(split(d)[1], 1):
            if line.startswith("## "):
                history = line == HISTORY_HEADING
            if history and re.match(r"^- `[^`]+` → ", line):
                continue
            hit = any(re.search(r"(?<![A-Za-z0-9_])" + re.escape(h), line) for h in hints)
            if hit or (id_pattern and re.search(id_pattern, line)):
                out.append(f"{rel}:{n}: {line}")
    return out
