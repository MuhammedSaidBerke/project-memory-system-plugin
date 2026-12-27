"""Memory layouts, one module per layout. A layout module never changes once a project uses it (D-055).

Layout ids (D-054): v3, v4-b2, v4-b3, ..., v4. A layout is numbered apart from the skill version:
a beta that changes the file layout brings a new layout module and a migration step; a beta that
does not change it brings neither. A v4+ root names its layout in _settings.md (`- layout: v4-b3`);
a v4 root without that line is v4-b2 (roots made by 4.0.0-beta.2).
"""
from ..engine import split
from . import v3, v4_b2

ALL = [v3, v4_b2]
CURRENT = v4_b2.ID   # the layout this skill version writes (setup, close, every save)
SETTINGS = "_settings.md"


def declared(tree):
    """The `- layout:` value in _settings.md, or None."""
    for l in split(tree.get(SETTINGS, b""))[1]:
        if l.startswith("- layout:"):
            return l.split(":", 1)[1].strip()
    return None


def too_new(tree):
    """What to say when the root names a layout no module here knows, or None (4.1.2).

    ``detect`` gives None for a root of a later major version: its own reader asks for version 4."""
    name = declared(tree)
    if name is None or name in {lay.ID for lay in ALL}:
        return None
    return f"layout {name} is newer than this skill (it writes {CURRENT}): update the plugin"


def detect(tree):
    """The layout id of a memory root, or None (v1/v2, moved-stub, or not a memory root).

    Several modules may accept a v4 root (an older one does not read the layout line); the
    declared layout decides between them. A declared layout no module accepts is an error.
    """
    found = [lay.ID for lay in ALL if lay.detect(tree)]
    name = declared(tree) if found and found != [v3.ID] else None
    if name is not None:
        if name not in found:
            raise ValueError(f"_settings.md declares layout {name}, which this skill does not know; "
                             "update the plugin")
        return name
    if len(found) > 1:
        raise ValueError(f"root matches several layouts: {found}")
    return found[0] if found else None
