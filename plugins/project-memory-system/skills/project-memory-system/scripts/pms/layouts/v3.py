"""Layout v3 (skills v3.1, v3.2beta, 3.3MultiAccountBeta): hafiza/, Turkish names. Frozen."""
from ..engine import split

ID = "v3"
SETTINGS = "_ayarlar.md"
INDEX = "_fihrist.md"
DECISIONS = "kararlar.md"
LEDGER = "arsiv/sohbetler.md"
ARCHIVE = "arsiv/"
LOCK = ".kilit"
INSTRUCTIONS = "_talimat.md"
ROOT_NAME = "hafiza/"


def skill_line(tree):
    if SETTINGS not in tree:
        return None
    for l in split(tree[SETTINGS])[1]:
        if l.startswith("- skill:"):
            return l[len("- skill:"):].strip()
    return None


def is_stub(tree):
    return SETTINGS in tree and any("TAŞINDI" in l for l in split(tree[SETTINGS])[1])


def detect(tree):
    """True for a v3 root: _ayarlar.md with a skill line, not a moved-stub, no _settings.md."""
    return SETTINGS in tree and "_settings.md" not in tree and skill_line(tree) is not None and not is_stub(tree)
