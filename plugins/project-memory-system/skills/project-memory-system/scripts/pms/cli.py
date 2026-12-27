"""The entry every program goes through: UTF-8 output, and a clear end for every error (4.1.2).

    if __name__ == "__main__":
        sys.exit(cli.run(main, refusals=(Fail,)))

Output. On Windows, output that goes to a file or a pipe takes the console's code page (cp1252,
cp1254): a sign outside it used to stop the program in the middle of its answer.

Errors. A refusal (an exception in ``refusals``: input the program can explain) prints its reason.
Any other exception is a crash: one line with the reason, exit code 3. Both say what happened to
the memory, one of three results:

    RESULT: NOTHING CHANGED   no memory file was written
    RESULT: ROLLED BACK       files were written and put back as they were
    RESULT: PARTIAL           these files could not be put back and stay written

The code that writes reports to ``WRITES``; this module only reads it. PMS_DEBUG=1 prints the
traceback as well.
"""
import os
import sys
import traceback

from . import paths
from .engine import read_tree

CRASHED = 3   # not a refusal (1) and not a usage error (2)
NOTHING = "RESULT: NOTHING CHANGED: no memory file was written."


class Writes:
    """What the running command has written so far."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.files, self.rolled_back, self.folder = [], False, None

    def wrote(self, rel):
        """A file of the memory has its new content."""
        self.files.append(rel)

    def restored(self, but=()):
        """Every file reported by ``wrote`` is back as it was, except the ones in ``but``."""
        self.files, self.rolled_back = list(but), True

    def output(self, folder):
        """Files go to an output folder: the memory itself is not touched."""
        self.folder = folder

    def result(self):
        if self.files:
            return ("RESULT: PARTIAL: these memory files were written and stay written: "
                    + ", ".join(self.files))
        line = "RESULT: ROLLED BACK: the memory is as it was before this command." if self.rolled_back else NOTHING
        if self.folder:
            line += f" The output folder may be incomplete, do not use it: {self.folder}"
        return line


WRITES = Writes()


def utf8_output():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def unreadable(*roots):
    """Which file is not UTF-8: the decoding error itself does not say (4.1.2)."""
    for root in filter(None, roots):
        for rel, data in read_tree(root).items():
            try:
                data.decode("utf-8") if rel.endswith(".md") and not paths.dotted(rel) else None
            except UnicodeDecodeError:
                return f"{rel}: not UTF-8; fix the file first"
    return None


def one_line(error):
    return " ".join(f"{type(error).__name__}: {error}".split())


def say(text):
    try:
        print(text, flush=True)
    except OSError:   # the reader of stdout is gone
        print(text, file=sys.stderr, flush=True)


def run(main, argv=None, refusals=(), refused=1):
    """main's exit code; ``refused`` for an exception in ``refusals``; CRASHED for any other."""
    utf8_output()
    WRITES.reset()
    try:
        return main(argv)
    except SystemExit:
        raise
    except refusals as e:
        say(f"ERROR: {e}\n{WRITES.result()}")
        return refused
    except BaseException as e:   # Ctrl-C too: what was written must be said
        if os.environ.get("PMS_DEBUG") == "1":
            traceback.print_exc()
        say(f"CRASHED: {one_line(e)}\n{WRITES.result()}\n"
            "This is an error of the program, not a refusal: do not write the files by hand (SKILL.md 6.5).")
        return CRASHED
