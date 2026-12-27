"""Reads `_settings.md` as keys and values (4.1.2).

Before, the multi-account protection hung on one exact line: `- accounts: multi (A and B)` switched
it off without a word. Now a line that names the accounts but has no value this program knows keeps
the protection on. Values from a fixed list are checked (I12); an unknown key is only shown; what
stands under `- extra rules:` is free text.
"""
import re

from . import layouts

FILE = "_settings.md"
VALUES = {
    "accounts": ("single", "multi"),
    "store": ("project", "git"),
    "layout": tuple(lay.ID for lay in layouts.ALL),
    "project_copy": ("yes", "no"),
    "backup_reminder": ("yes", "no"),
    "confirm_list": ("brief", "full"),   # 4.2.0 (B08, Y6); no line: full
    "secret_scan": ("warn", "off"),      # 4.2.0 (B09); no line: off
    "ask_decisions": ("now", "at-save"),  # 4.2.0 (B15, K49); no line: now
}
# Settings a version brings, with the value a project that lacks one gets at its next close (K60,
# 4.2.0). confirm_list: full is what every close did before the setting existed (the long list);
# secret_scan: warn is a new protection, on from that close (D-169 of the development project);
# ask_decisions: now is what every session did before (an unclear decision is asked at once).
NEW = (("confirm_list", "full"), ("secret_scan", "warn"), ("ask_decisions", "now"))
LANGUAGE = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*")
KEYS = set(VALUES) | {
    "skill", "skill_version", "description", "language", "profiles", "root", "repo", "account_labels", "session_name",
    "time_zone", "remote", "health_command", "core_topics", "naming", "limits", "auditor", "bib", "results_log",
    "extra rules"}
LINE = re.compile(r"^- ([^:\n]+):[ \t]*(.*?)[ \t]*$")
# any spelling of the accounts line; an indented one is an extra rule
ACCOUNTS = re.compile(r"^[-*][ \t]*(?:accounts|hesaplar)[ \t]*:.*$", re.M | re.I)
KNOWN_ACCOUNTS = {"- accounts: multi": "multi", "- accounts: single": "single",
                  "- hesaplar: coklu": "multi", "- hesaplar: tek": "single"}


def entries(text):
    """[(key, value)] of the `- key: value` lines."""
    return [(m.group(1), m.group(2)) for m in map(LINE.match, text.split("\n")) if m]


def accounts(text):
    """One 'single', 'multi' or None (not understood) per accounts line."""
    return [KNOWN_ACCOUNTS.get(l.rstrip()) for l in ACCOUNTS.findall(text)]


def multi(text):
    """The multi-account rules apply: an accounts line says multi, or says something unknown."""
    return any(a != "single" for a in accounts(text))


def accounts_broken(text):
    return None in accounts(text)


def errors(text):
    """Values that are not one of the known ones: [detail]."""
    out = [f"{l.strip()!r}: not `- accounts: single` or `- accounts: multi`; the multi-account protection stays on"
           for l in ACCOUNTS.findall(text) if l.rstrip() not in KNOWN_ACCOUNTS]
    for key, value in entries(text):
        if key in VALUES and key != "accounts" and value not in VALUES[key]:
            out.append(f"{key}: {value!r} is not one of {', '.join(VALUES[key])}")
        elif key == "language" and not LANGUAGE.fullmatch(value):
            out.append(f"language: {value!r} is not a language code (en, tr, pt-BR)")
    return out


# ---------------------------------------------------------------- settings written as free text (4.1.3)
KB = 1024
# SKILL.md §3; a folder's limit is for each of its files
LIMITS = {"_settings.md": 3, "status.md": 6, "decisions.md": 12, "tried.md": 12, "_index.md": 3,
          "topics/": 25, "plans/": 30, "sources/": 6, "log": 40, "evidence": 40}
LOG_WORDS = {"log": "log", "logs": "log", "günlük": "log", "archive/log": "log", "evidence": "evidence", "kanıt": "evidence",
             "archive/evidence": "evidence"}
PAIR = re.compile(r"^\W*([\w./-]+)[^,;]*?(\d+(?:\.\d+)?)\s*KB\b", re.I)
DEFAULT = {"", "default", "varsayılan", "none", "yok"}


def value_of(text, key):
    return next((v for k, v in entries(text) if k == key), "")


def limits(text):
    """{file, folder/, "log" or "evidence": bytes} of the `limits` line: every name followed by a
    number and KB. The words around them are the project's own and are passed over."""
    out = {}
    for part in re.split(r"[,;]", value_of(text, "limits")):
        m = PAIR.match(part)
        name = m and LOG_WORDS.get(m.group(1).lower(), m.group(1))
        if m and (name in LIMITS or name.endswith(("/", ".md"))):
            out[name] = int(float(m.group(2)) * KB)
    return out


def limit_of(path, own):
    """The limit of a file in bytes, or None: its own, its folder's, or the default of either."""
    m = re.match(r"archive/(log|evidence)-\d{3,}\.md$", path)
    if path.startswith("archive/") and not m:
        return None
    names = [m.group(1)] if m else [path, path.split("/")[0] + "/"]
    return next((own[n] for n in names if n in own), None) or next((LIMITS[n] * KB for n in names if n in LIMITS), None)


def not_understood(text):
    """Values of the free-text settings that have no readable form: shown, never refused."""
    out = []
    for key, ok in (("limits", bool(limits(text))),
                    ("session_name", re.search(r"\d\.N+", value_of(text, "session_name"))),
                    ("auditor", re.fullmatch(r"[A-Za-z][\w.-]*(?:, *(?:low|medium|high|xhigh|max))?", value_of(text, "auditor")))):
        value = value_of(text, key)
        if value.lower() not in DEFAULT and not ok:
            out.append(f"{key}: {value!r}; the default is used")
    return out


def unknown_keys(text):
    out = []
    for line in text.split("\n"):
        m = LINE.match(line)
        if m and m.group(1) == "extra rules":
            break   # free text from here on
        if m and m.group(1) not in KEYS and not ACCOUNTS.match(line):
            out.append(m.group(1))
    return out
