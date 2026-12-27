"""Where memory lives, and which paths a program may write (4.1.2).

Memory is the core files and everything under ``FOLDERS``. A path with a part that starts with a dot
(`.lock`, `.inbox/x.md`, a tool's own file) is never memory. Any other `.md` file in the root is a
stray one: it defines nothing, but its ids still count, so that a number is never given twice.

A path that is written is relative, uses `/`, and stays inside the root. A file that a save creates
also has a place (``CORE``, ``FOLDERS``) and a name every system accepts; files that already exist
keep the name they have.
"""
import os
import re

CORE = ("_settings.md", "status.md", "decisions.md", "tried.md", "_index.md", "_instructions.md")
FOLDERS = ("topics/", "plans/", "sources/", "archive/")
# The helper folder (4.2.0): what one machine keeps for itself (notes, a reconstructed record,
# approvals; later a search index). Dotted, so it is not memory; no program reads what is in it, and
# its own .gitignore keeps all of it out of git without touching the repository's .gitignore.
LOCAL = ".local"
LOCAL_IGNORE = LOCAL + "/.gitignore"
LOCAL_IGNORE_TEXT = b"*\n"
# Problems of `check` the user accepted (4.2.0, B03): in git, written by `save` only (op baseline).
BASELINE = ".check-baseline"
NAME = re.compile(r"[a-z0-9_][a-z0-9_.-]*")
# Windows keeps these names for devices, with any extension: git there cannot add `con.md`
RESERVED = {"con", "prn", "aux", "nul"} | {f"{d}{n}" for d in ("com", "lpt") for n in range(1, 10)}


def dotted(path):
    return any(part.startswith(".") for part in path.split("/"))


def is_memory(path):
    return not dotted(path) and (path in CORE or path.startswith(FOLDERS))


def unsafe(path):
    """Why this is not a path inside the root, or None."""
    if not path:
        return "empty path"
    if "\\" in path:
        return "a path uses / and not \\"
    if path.startswith("/") or re.match(r"[A-Za-z]:", path):
        return "an absolute path"
    if any(part in ("", ".", "..") for part in path.split("/")):
        return "a path has no empty, '.' or '..' part"
    return None


def bad_new_name(path):
    """Why a save may not create this file, or None (``path`` is safe, see ``unsafe``)."""
    if not is_memory(path):
        return f"a new file is a core file or goes under {', '.join(FOLDERS)}"
    for part in path.split("/"):
        if not NAME.fullmatch(part.lower() if path.startswith("sources/") else part):
            return (f"{part!r}: names are ASCII, lowercase letters, digits, - _ . "
                    "(capitals only under sources/)")
        if part.split(".")[0].lower() in RESERVED:
            return f"{part!r}: a name Windows keeps for a device"
    return None


def same_but_case(path, others):
    """The file or folder among ``others`` whose name differs from this path's only in capitals, or None.

    Windows and macOS take the two for one file: a new `sources/smith2024.md` replaced the card
    `sources/Smith2024.md`. Refused on every system, the memory moves between them."""
    parts = path.split("/")
    for other in sorted(others):
        for n, (a, b) in enumerate(zip(parts, other.split("/")), 1):
            if a != b:
                if a.lower() == b.lower():
                    return "/".join(other.split("/")[:n])
                break
    return None


def inside(root, path):
    """True when ``path`` is ``root`` or lies in it, links resolved."""
    root, path = (os.path.normcase(os.path.realpath(p)) for p in (root, path))
    try:
        return os.path.commonpath([root, path]) == root
    except ValueError:   # different drives
        return False
