"""SemVer precedence (4.1.2): is this program older than the project?

scripts/validate.py of the repository has the same rules; one test table runs both.
"""
import re

SEMVER = re.compile(
    r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?")


def parse(text):
    """A key that sorts by precedence, or None when the text is not a SemVer version."""
    m = SEMVER.fullmatch(text or "")
    if not m:
        return None
    pre = m.group(4)
    # no pre-release sorts after every pre-release; numbers sort before words
    parts = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split(".")) if pre else ()
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), pre is None, parts)


def compare(a, b):
    """-1 if a < b, 0 if equal, 1 if a > b. Both must be versions."""
    ka, kb = parse(a), parse(b)
    return (ka > kb) - (ka < kb)
