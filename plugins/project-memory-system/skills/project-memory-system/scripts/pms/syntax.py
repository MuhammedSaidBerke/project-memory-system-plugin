"""Line syntax shared by all layouts: protected text, path references."""
import re

PATH_RE = r"[A-Za-z0-9_.][A-Za-z0-9_./#-]*"
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# list-item / reference line prefixes in every language the layouts use
RELATED_PREFIXES = ("İlgili:", "Related:", "Üst konu:", "Parent topic:")


def protected_spans(line):
    """Quoted and backticked text: never changed by a substitution rule (except path-only backticks)."""
    return [(m.start(), m.end()) for m in re.finditer(r'"[^"]*"|“[^”]*”|`[^`]*`', line)]


def inside(pos, spans):
    return any(a <= pos < b for a, b in spans)


def path_candidates(line):
    """(start, token, kind) for path tokens used as references."""
    out = []
    for m in re.finditer(r"→\s*(" + PATH_RE + r")", line):
        out.append((m.start(1), m.group(1), "arrow"))
    for m in re.finditer(r"`(" + PATH_RE + r")`", line):
        out.append((m.start(1), m.group(1), "tick"))
    for m in re.finditer(r"\((" + PATH_RE + r")\)", line):
        out.append((m.start(1), m.group(1), "paren"))
    m = re.match(r"^- (" + PATH_RE + r") — ", line)
    if m:
        out.append((m.start(1), m.group(1), "item"))
    m = re.match(r"^(" + "|".join(re.escape(p) for p in RELATED_PREFIXES) + r")(.*)$", line)
    if m:
        for mm in re.finditer(PATH_RE, m.group(2)):
            out.append((m.start(2) + mm.start(), mm.group(0), "related"))
    return out


def references(line):
    """Path references that substitution rules may rewrite: (start, token)."""
    spans = protected_spans(line)
    out = []
    for start, tok, kind in path_candidates(line):
        tok = tok.rstrip(".,;:")
        if tok and (kind == "tick" or not inside(start, spans)):
            out.append((start, tok, kind))
    return out


def code_lines(lines):
    """Set of line indexes inside fenced code blocks (fence lines included)."""
    inside_code, out = False, set()
    for i, l in enumerate(lines):
        if l.startswith("```"):
            out.add(i)
            inside_code = not inside_code
        elif inside_code:
            out.add(i)
    return out
