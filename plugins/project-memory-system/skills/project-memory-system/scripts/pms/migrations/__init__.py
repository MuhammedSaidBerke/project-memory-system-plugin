"""Registry of migration steps.

UPGRADE is the ordered chain of layout steps. `upgrade` starts at the step whose FROM is the
project's layout and runs every later step, each one built and proved separately.
To add a MAJOR version: add a layout module (pms/layouts/vN.py), a step module
(mNNN_vM_to_vN.py) and fixtures; append the step here. See pms/README.md.
"""
from . import language_v4, m004_v3_to_v4

UPGRADE = [m004_v3_to_v4]
LANGUAGE = {language_v4.FROM: language_v4}
REQUIRED = ("ID", "FROM", "TO", "KIND", "OPTIONS", "detect", "build", "context", "check_file",
            "check_segment", "identifiers", "link_errors", "mentions")


def by_id():
    return {m.ID: m for m in UPGRADE + list(LANGUAGE.values())}


def latest():
    return UPGRADE[-1].TO


def chain_from(layout, upgrade=None):
    """The steps that take `layout` to the latest layout."""
    steps = upgrade if upgrade is not None else UPGRADE
    start = next((i for i, m in enumerate(steps) if m.FROM == layout), None)
    if start is None:
        return []
    chain = steps[start:]
    for a, b in zip(chain, chain[1:]):
        if a.TO != b.FROM:
            raise ValueError(f"broken chain: {a.ID} ends at {a.TO}, {b.ID} starts at {b.FROM}")
    return chain
