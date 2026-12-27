#!/usr/bin/env python3
"""memory.py — the tested program every memory write goes through.

Claude decides what to write; this program applies it, checks the WHOLE memory, and refuses
when anything is unclear. The worst result is "not saved", never a silent loss.

  python memory.py start  ROOT                         session start in one output: writable or read-only (exit 1),
                                                       lock, ledger, records, check, sizes, git, warnings
  python memory.py check  ROOT                         layout (L1) and whole-memory rules (I1–I12); prints OK
  python memory.py audit  ROOT                         the audit's scan (sizes, stamps, pages, splits, same lines,
                                                       ledger, lock, depth) and the check: a report, writes nothing
  python memory.py ids    ROOT                         next free numbers (D X Q E T)
  python memory.py name   ROOT                         next session name from the ledger
  python memory.py now    ROOT                         the local time with its offset (time_zone of the settings)
  python memory.py manifest ROOT [--against LIST]     `sha256  path` of every file, as sha256sum prints it;
                                                       LIST: which files differ from a list of the computer
  python memory.py doctor [ROOT]                       the environment: Python, encoding, sqlite, zone data, git;
                                                       with ROOT also time_zone and the helper folder
  python memory.py open   ROOT (--account X | --claude-code) [--name NAME]
                                                       session start: time, name, lock line, ledger plan; writes nothing
  python memory.py save   ROOT PLAN.json (--transcript FILE | --reconstructed FILE | --no-transcript REASON)
                          [--auditor-report FILE | --no-auditor REASON]   (a close, B11)
                          (--out DIR | --in-place) [--dry-run]
                          (a plan that only adds to the session ledger, as at session start, needs none of the three)
  python memory.py verify ROOT MANIFEST                read-back: SHA-256 of every written file
  python memory.py lock   show|take|release ROOT ...   session lock (multi-account)
  python memory.py local  ROOT (--out DIR | --in-place)  the helper folder ROOT/.local/ (not memory,
                                                       not in git): notes, a reconstructed record
  python memory.py transcript FILE [--dump]            is the session record usable? (--dump: what kinds of
                                                       records it has; names and numbers, no content)
  python memory.py transcript --find [--mark WORD]     where is it? WORD: what `transcript --mark`, run
                                                       before, printed; then it is surely this session's
  python memory.py id     ROOT D-007                   everything about one id (definition, chain, evidence, log)
  python memory.py report ROOT [--since T-0005|DATE]   what happened since then (default: since the last close)
  python memory.py quotes TRANSCRIPT FILE              where each quote of FILE is in the session record
                                                       (the auditor's evidence is checked by code; FILE must
                                                       end with the line END OF REPORT, or it is not finished)

ROOT is the memory folder (memory/ or hafiza/), complete: every file of it, not only the core.
In a chat, stage the whole root first; --out DIR then holds the files to write back and
DIR/manifest.json, which `verify` checks after the files were written and fetched again.
Exit code 0 = done, 1 = refused or check failed, 2 = usage error, 3 = the program crashed. A refusal and
a crash end with a RESULT line: what happened to the memory files (pms/cli.py).
"""
import argparse
import contextlib
import json
import os
import re
import secrets
import shutil
import sys
import time

sys.dont_write_bytecode = True   # the skill folder is read-only: leave no __pycache__ in it
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pms import SKILL_NAME, audit, checker, cli, clock, layouts, paths, save, settings, transcript as tr  # noqa: E402
from pms.engine import Fail, check_outside, read_tree, sha  # noqa: E402

LEDGERS = ("archive/sessions.md", "arsiv/sohbetler.md")
REPORT_END = "END OF REPORT"   # the last line of a finished auditor report (SKILL.md 9.5)


def text_tree(root):
    t, _ = save.decode_tree(read_tree(root))
    return t


def full_path(root, rel):
    return os.path.join(root, *rel.split("/"))


def replace(temp, full):
    """os.replace; on Windows a file another program has open refuses it for a moment."""
    for wait in (0.05, 0.1, 0.2, 0.4, 0.8, None):
        try:
            return os.replace(temp, full)
        except PermissionError:
            if os.name != "nt" or wait is None:
                raise
            time.sleep(wait)


def put(full, data):
    """The whole new content in one step: a temporary file beside it takes its place."""
    if os.path.exists(full) and not os.access(full, os.W_OK):
        raise PermissionError(13, "the file is read-only", full)
    temp = os.path.join(os.path.dirname(full), f".{os.path.basename(full)}.{os.getpid()}.tmp")
    try:
        with open(temp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(full):
            shutil.copymode(full, temp)
        replace(temp, full)
    finally:
        if os.path.exists(temp):
            os.remove(temp)


def new_folders(folder):
    """The folders that do not exist yet, the innermost first."""
    out = []
    while not os.path.isdir(folder):
        out.append(folder)
        folder = os.path.dirname(folder)
    return out


def write_in_place(root, files, before_first=None):
    """Write into the memory in the given order and read back. Any error puts every file back as it
    was, byte for byte, and takes away what this write created (4.1.2). ``before_first`` is the last
    look before the first file; when it raises, nothing is written."""
    for rel in files:
        if paths.unsafe(rel) or not paths.inside(root, full_path(root, rel)):
            raise save.SaveError(f"{rel}: leads out of {root} (a link?); nothing written")
    if before_first:
        before_first()
    old, folders = {}, []
    try:
        for rel, data in files.items():
            full = full_path(root, rel)
            before = None
            if os.path.exists(full):
                with open(full, "rb") as f:
                    before = f.read()
            made = new_folders(os.path.dirname(full))
            folders = made + folders
            os.makedirs(os.path.dirname(full), exist_ok=True)
            put(full, data)
            old[rel] = before
            cli.WRITES.wrote(rel)
        bad = verify(root, {rel: sha(data) for rel, data in files.items()})
        if bad:
            raise OSError("read-back failed: " + "; ".join(bad))
    except BaseException:   # Ctrl-C too
        put_back(root, old, folders)
        raise


def put_back(root, old, folders):
    stays = []
    for rel, data in reversed(list(old.items())):
        full = full_path(root, rel)
        try:
            os.remove(full) if data is None else put(full, data)
        except OSError:
            stays.append(rel)
    for folder in folders:
        try:
            os.rmdir(folder)
        except OSError:   # not made yet, or it holds a file that stays
            pass
    if old:
        cli.WRITES.restored(but=reversed(stays))


def write_out(out, files):
    """The files and manifest.json, in the order they go into the memory."""
    cli.WRITES.output(out)
    if os.path.exists(out) and os.listdir(out):
        sys.exit(f"output folder is not empty: {out} (use a new folder for every write)")
    for rel, data in files.items():
        full = full_path(out, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)
    manifest = {rel: sha(data) for rel, data in files.items()}
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, indent=1, ensure_ascii=False)
    return manifest


def verify(root, manifest):
    bad = []
    for rel, digest in sorted(manifest.items()):
        full = os.path.join(root, *rel.split("/"))
        if not os.path.exists(full):
            bad.append(f"{rel}: missing")
            continue
        with open(full, "rb") as f:
            got = sha(f.read())
        if got != digest:
            bad.append(f"{rel}: differs from what was written")
    return bad


# ---------------------------------------------------------------- commands
def layout_error(root):
    """None when this skill writes the root's layout; otherwise what to do (beta.3, D-054)."""
    tree = read_tree(root)
    if layouts.too_new(tree):
        return f"L1-newer-layout: {layouts.too_new(tree)}"
    try:
        lay = layouts.detect(tree)
    except ValueError as e:
        return f"L1-unknown-layout: {e}"
    if lay != layouts.CURRENT:
        return (f"L1-layout: this root is {lay or 'not a v4 memory'}; this skill writes {layouts.CURRENT} "
                "(an older layout: run upgrade)")
    return None


def cmd_check(a):
    tree = text_tree(a.root)   # first: a file that is not UTF-8 is named here
    bad = layout_error(a.root)
    if bad:
        print(bad)
        return 1
    errs = checker.check_root(tree)
    base = read_baseline(a.root)
    held = []
    if base is not None:
        errs, held = checker.outside_baseline(errs, checker.baseline_keys(base))
    print("\n".join(f"{c}: {d}" for c, d in errs) or "OK")
    if base is not None:
        print(f"baseline: {len(held)} accepted problem{'s' if len(held) != 1 else ''} still there ({paths.BASELINE})")
    for k in settings.unknown_keys(tree.get(settings.FILE, "")):
        print(f"note: _settings.md: unknown setting {k!r}")
    for x in settings.not_understood(tree.get(settings.FILE, "")):
        print(f"note: setting not understood: {x}")
    for x in save.size_notes(tree):
        print(f"note: over its limit: {x}")
    for p in checker.stray_files(tree):
        print(f"note: {p}: not a memory file (its ids count, it is not read); move or remove it")
    if os.path.exists(os.path.join(a.root, CLAIM)):
        print(f"note: {CLAIM}: a session is taking the lock now, or one stopped halfway (lock take says what to do)")
    return 1 if errs else 0


def cmd_audit(a):
    """B02: the audit's scan (pms/audit.py) and the whole-memory check, as a report; writes nothing."""
    tree = text_tree(a.root)
    bad = layout_error(a.root)
    if bad:
        print(bad)
        return 1
    now, note = clock.now(settings.value_of(tree.get(settings.FILE, ""), "time_zone"))
    found = audit.findings(tree, now[:10], now)
    for kind, text in found:
        print(f"{kind}: {text}")
    if note:
        print(f"note: {note}")
    errs, held = checker.outside_baseline(checker.check_root(tree), checker.baseline_keys(read_baseline(a.root)))
    print("check: " + (f"{len(errs)} problems (memory.py check lists them)" if errs else "OK")
          + (f"; baseline: {len(held)} accepted" if held else ""))
    print(f"{len(found)} findings; nothing written (references/audit.md: the rest is asked and read)")
    return 0


def read_baseline(root):
    """The text of ROOT/.check-baseline, or None when there is none (B03)."""
    try:
        with open(full_path(root, paths.BASELINE), "rb") as f:
            return f.read().decode("utf-8", "replace")
    except FileNotFoundError:
        return None


def cmd_ids(a):
    tree = text_tree(a.root)
    n = checker.next_ids(tree)
    print("next: " + " ".join(n[k] for k in "DXQET"))
    for i in checker.far_ids(tree):
        print(f"note: {i}: far above the last number given; not counted")
    return 0


def next_name(text):
    rows = [l for l in text.split("\n") if re.match(r"^\| \d+\.\d{3} \|", l)]
    if not rows:
        return None, "the ledger has no rows; ask the user for the session name"
    nums = [l.split("|")[1].strip() for l in rows]
    top = max(nums, key=lambda s: (int(s.split(".")[0]), int(s.split(".")[1])))
    whole, frac = int(top.split(".")[0]), int(top.split(".")[1]) + 1
    if frac == 1000:
        whole, frac = whole + 1, 0
    number = f"{whole}.{frac:03d}"
    topic = rows[-1].split("|")[2].strip()
    m = re.match(r"^(.*\S)\s+(\d+)$", topic)
    if not m:   # 4.1.3: before, the user was asked for a topic
        return f"{number} ({topic} 2)", None
    return f"{number} ({m.group(1)} {int(m.group(2)) + 1})", None


def cmd_name(a):
    t = text_tree(a.root)
    led = next((p for p in LEDGERS if p in t), None)
    if not led:
        print("no session ledger in this memory")
        return 1
    name, problem = next_name(t[led])
    if problem:
        print(f"{name or ''} {problem}".strip())
        return 1
    print(name)
    return 0


def cmd_now(a):
    """B04: the local time with its offset, from `time_zone` (pms/clock.py). Writes nothing."""
    t = text_tree(a.root)
    zone = settings.value_of(t.get(save.SETTINGS, ""), "time_zone")
    time, note = clock.now(zone)
    print(time)
    print(f"note: {note}" if note else f"time_zone: {zone} ({clock.offset(time)})")
    return 0


def local_problem(root):
    """What is wrong with the helper folder (K62), or None: files in ROOT/.local/ while its
    .gitignore is missing or has no line `*`, so git would show them (and a push publish them)."""
    folder = full_path(root, paths.LOCAL)
    if not os.path.isdir(folder):
        return None
    files = [f for dp, _, fns in os.walk(folder) for f in fns if os.path.join(dp, f) != full_path(root, paths.LOCAL_IGNORE)]
    if not files:
        return None
    try:
        with open(full_path(root, paths.LOCAL_IGNORE), "rb") as f:
            lines = f.read().decode("utf-8", "replace").splitlines()
    except FileNotFoundError:
        return f"{paths.LOCAL}/ has files but no .gitignore: git sees them; run `memory.py local` to add it"
    if "*" not in (l.strip() for l in lines):
        return f"{paths.LOCAL}/.gitignore has no line `*`: git sees some of its files; add the line"
    return None


def git_line(*args, cwd=None):
    """The first line of a git command's output, or None (no git, an error, more than 10 seconds)."""
    import subprocess
    try:
        p = subprocess.run(["git", *args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never"))
    except (OSError, subprocess.SubprocessError):
        return None
    out = p.stdout.decode("utf-8", "replace").strip()
    return out.splitlines()[0] if p.returncode == 0 and out else None


def main_branch(root):
    """The repository's main branch: the one origin/HEAD names, else main or master, else None."""
    head = git_line("symbolic-ref", "--short", "refs/remotes/origin/HEAD", cwd=root)
    if head:
        return head.split("/", 1)[1] if "/" in head else head
    return next((b for b in ("main", "master") if git_line("rev-parse", "--verify", "--quiet", f"refs/heads/{b}", cwd=root)), None)


def branch_notes(root):
    """Y7 (4.2.0): where in git this memory is written, when it is not the main branch. A close on
    another branch or in a worktree is not seen by sessions on the main branch until it is merged.
    Watch out lines only; nothing is refused. [] outside git."""
    if not git_line("rev-parse", "--show-toplevel", cwd=root):
        return []
    notes = []
    if git_line("rev-parse", "-q", "--verify", "MERGE_HEAD", cwd=root):
        notes.append("a merge is not finished in this repository (MERGE_HEAD): finish or abort it before a close")
    branch = git_line("rev-parse", "--abbrev-ref", "HEAD", cwd=root)
    if branch == "HEAD":
        notes.append("HEAD is detached: what is written here is on no branch; check out a branch before a close")
        return notes
    git_dir = git_line("rev-parse", "--absolute-git-dir", cwd=root)
    common = git_line("rev-parse", "--git-common-dir", cwd=root)
    common = common and os.path.normcase(os.path.realpath(os.path.join(root, common) if not os.path.isabs(common) else common))
    worktree = bool(git_dir and common and os.path.normcase(os.path.realpath(git_dir)) != common)
    main = main_branch(root)
    if branch and main and branch != main:
        notes.append(f"the memory is on branch {branch}{' in a worktree' if worktree else ''}, not on {main}: "
                     f"sessions on {main} do not see what is written here until it is merged")
    elif worktree:
        notes.append("the memory is in a worktree: check that it is the folder the project's sessions use")
    return notes


EMERGENCY = re.compile(r"^⚠\s*(?:Unprocessed emergency save|İşlenmemiş acil kayıt)[^\n]*", re.M)
WATCH_LINE = re.compile(r"^\*\*(?:Watch out|Dikkat):\*\*\s*(.+)$", re.M)


def start_report(root):
    """B01 (4.2.0): the session start's checks (SKILL.md 7, 19.3) in one output. ([lines], writable).
    Whether the session may write is decided first, from the settings and the lock alone. Writes
    nothing; it fetches the branch's remote first (B12), so `behind` is not as of an old fetch."""
    raw = read_tree(root)
    t, _ = save.decode_tree(raw)
    st = t.get(save.SETTINGS, "")
    why = None
    try:
        may_write(raw, t, "writes nothing")
    except save.SaveError as e:
        why = str(e)
    lock = t.get(save.lock_file(t), "").strip()
    held = bool(lock) and not save.FREE.match(lock)
    if not why and held:
        why = f"the lock is held: {lock} (another session's; it is taken over only if the user approves)"
    out = ["start: " + (f"read-only: {why}" if why else "writable")]
    warn = []
    out.append(f"tool: {os.path.join(HERE, 'memory.py')} · {SKILL_NAME} {save.TOOL_VERSION}")
    layout = layout_error(root)
    out.append(f"skill: {save.skill_of(t) or 'none'} · skill_version {save.project_version(t) or 'none'} · "
               f"layout {settings.value_of(st, 'layout') or 'v4-b2 (no line)'}" + (f" · {layout}" if layout else ""))
    out += [f"note: {d}" for _, d in save.version_notes(t)]
    out.append(f"lock: {lock or 'free (no lock file)'}")
    if settings.multi(st):
        led = next((p for p in LEDGERS if p in t), None)
        rows = [n for n, status in save.ledger_rows(t.get(led, "")) if status in save.OPEN]
        out.append("ledger: " + (f"open: {', '.join(rows)}" + ("" if held else " (left without a close? ask the user)")
                                 if rows else "no open row"))
    last = checker.LAST_CLOSE.search(t.get("status.md", ""))
    entries = checker.log_entries(t)
    out.append(f"records: last close {last.group(1) if last else 'none'} · next {checker.next_ids(t)['T']}")
    for entry in checker.unfinished_entries(t):
        warn.append(f"the last save looks unfinished: {entry.splitlines()[0]} (status.md was not written; complete it "
                    "from its log entry)")
    for m in EMERGENCY.finditer(t.get("status.md", "")):
        warn.append(f"emergency save not processed: {m.group(0)}")
    if entries:
        w = WATCH_LINE.search(entries[-1][4])
        if w:
            out.append(f"last watch out ({entries[-1][1]}): {w.group(1)}")
    if not layout:
        errs, kept = checker.outside_baseline(checker.check_root(t), checker.baseline_keys(read_baseline(root)))
        out.append("check: " + ("OK" if not errs else f"{len(errs)} problem{'s' if len(errs) != 1 else ''}")
                   + (f"; baseline: {len(kept)} accepted" if read_baseline(root) is not None else ""))
        out += [f"  {c}: {d}" for c, d in errs]
        out += [f"size: {x}" for _, x in audit.sizes(t)]
    if git_line("rev-parse", "--show-toplevel", cwd=root):
        branch = git_line("rev-parse", "--abbrev-ref", "HEAD", cwd=root) or "?"
        changed = git_out("status", "--porcelain", "--", ".", cwd=root)
        out.append(f"git: branch {branch} · " + (f"{len(changed)} uncommitted memory change{'s' if len(changed) != 1 else ''}"
                                                  if changed else "memory committed"))
        warn += branch_notes(root)
        state, text = remote_state(root)   # B12: after a fetch
        if state in ("behind", "diverged"):
            warn.append(f"{text}: git pull before the session writes (a save in place is refused until then)")
        elif state:
            warn.append(text)
    problem = local_problem(root)
    if problem:
        warn.append(problem)
    return out + [f"warning: {w}" for w in warn], why is None


FETCH_SECONDS = 20
GIT_QUIET = {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}   # no prompt, no credential window


def git_fetch(remote, root):
    """(True, "") or (False, why). Never asks for a login (GIT_TERMINAL_PROMPT=0; Git Credential Manager:
    GCM_INTERACTIVE=never, tried on Windows: it fails at once instead of opening a window) and gives up
    after FETCH_SECONDS."""
    import subprocess
    try:
        p = subprocess.run(["git", "fetch", "--quiet", remote], cwd=root, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=FETCH_SECONDS,
                           env=dict(os.environ, **GIT_QUIET))
    except subprocess.TimeoutExpired:
        return False, f"no answer in {FETCH_SECONDS} s"
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    err = [l.strip() for l in p.stderr.decode("utf-8", "replace").splitlines() if l.strip()]
    fatal = [l for l in err if l.startswith("fatal:")]   # the last line can be a hint ("and the repository exists.")
    return (True, "") if p.returncode == 0 else (False, (fatal or err or [f"exit code {p.returncode}"])[0])


def remote_state(root):
    """B12 (4.2.0): the memory's branch against its upstream, after a fetch. (state, text): state is
    None when there is nothing to say (not a repository, no remote, no upstream, detached HEAD, up to
    date or only ahead), "behind", "diverged" (ahead and behind) or "unknown" (the fetch failed)."""
    if not git_line("rev-parse", "--show-toplevel", cwd=root) or not git_out("remote", cwd=root):
        return None, ""
    branch = git_line("rev-parse", "--abbrev-ref", "HEAD", cwd=root)
    upstream = git_line("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", cwd=root)
    if not branch or branch == "HEAD" or not upstream:
        return None, ""
    remote = git_line("config", f"branch.{branch}.remote", cwd=root) or upstream.split("/", 1)[0]
    ok, why = git_fetch(remote, root)
    if not ok:
        return "unknown", (f"could not fetch {remote} ({why}): whether {branch} is behind {upstream} is not known; "
                           "check with git status before the session writes more")
    counts = (git_line("rev-list", "--left-right", "--count", "HEAD...@{u}", cwd=root) or "0 0").split()
    ahead, behind = (int(n) for n in counts) if len(counts) == 2 and all(n.isdigit() for n in counts) else (0, 0)
    if behind and ahead:
        return "diverged", f"{branch} and {upstream} have diverged ({ahead} ahead, {behind} behind)"
    if behind:
        return "behind", f"{branch} is {behind} commit{'s' if behind != 1 else ''} behind {upstream}"
    return None, ""


def remote_check(a, plan, res):
    """B12: a save in place is refused while the branch is behind its upstream or has diverged from it:
    what another session wrote and pushed would be overwritten or met by a conflict. An emergency
    save is written anyway (it gives no ids and the session may end any moment): a note. A fetch
    that fails is a note."""
    state, text = remote_state(a.root)
    if state == "unknown":
        res.notes.append(("remote not checked", text))
    elif state and save.is_emergency(plan):
        res.notes.append(("behind the remote", f"{text}; an emergency save is written anyway: git pull after it"))
    elif state:
        res.errors.append(("behind the remote", f"{text}: run git pull first{' (merge or rebase)' if state == 'diverged' else ''}, "
                           "then the same save again"))


def git_out(*args, cwd=None):
    """Every line of a git command's output, or [] (no git, an error, more than 10 seconds)."""
    import subprocess
    try:
        p = subprocess.run(["git", *args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never"))
    except (OSError, subprocess.SubprocessError):
        return []
    return [l for l in p.stdout.decode("utf-8", "replace").splitlines() if l.strip()] if p.returncode == 0 else []


def cmd_start(a):
    lines, writable = start_report(a.root)
    print("\n".join(lines))
    return 0 if writable else 1


def doctor_report(root=None):
    """B05: the environment, one `name: value` line each, `warning:` lines for what is missing."""
    import locale
    import platform
    out, warn = [], []
    out.append(f"tool: {os.path.join(HERE, 'memory.py')} · {SKILL_NAME} {save.TOOL_VERSION}")
    out.append(f"python: {platform.python_version()} ({sys.executable})")
    if sys.version_info < (3, 9):
        warn.append("Python is older than 3.9: the programs need 3.9 or newer")
    env = ", ".join(f"{k}={os.environ[k]}" for k in ("PYTHONIOENCODING", "PYTHONUTF8") if k in os.environ)
    out.append(f"encoding: console {locale.getpreferredencoding(False)}{'; ' + env if env else ''}; "
               "the programs print UTF-8 (4.1.2)")
    try:
        import sqlite3
        out.append(f"sqlite: {sqlite3.sqlite_version}")
        try:
            sqlite3.connect(":memory:").execute("CREATE VIRTUAL TABLE t USING fts5(x)")
            out.append("fts5: yes")
        except sqlite3.Error:
            out.append("fts5: no")
            warn.append("sqlite has no FTS5: the search of a later version (4.3.0) will not work here")
    except ImportError:
        out.append("sqlite: no")
        out.append("fts5: no")
        warn.append("Python has no sqlite3: the search of a later version (4.3.0) will not work here")
    data = clock.zone("UTC") is not None
    out.append("time zone data: " + ("yes" if data else "missing (Windows: pip install tzdata)"))
    git = git_line("--version")
    out.append(f"git: {git or 'not found'}")
    if root is None:
        return out + [f"warning: {w}" for w in warn]
    t = text_tree(root)
    zone = settings.value_of(t.get(save.SETTINGS, ""), "time_zone")
    time, note = clock.now(zone)
    out.append(f"time_zone: {zone or 'none'} · now {time}")
    if note:
        warn.append(note)
    if git:
        top = git_line("rev-parse", "--show-toplevel", cwd=root)
        out.append(f"repository: {top or 'none: the memory is not in a git repository'}")
    problem = local_problem(root)
    out.append(f"{paths.LOCAL}: " + ("missing" if not os.path.isdir(full_path(root, paths.LOCAL)) else "there"))
    if problem:
        warn.append(problem)
    return out + [f"warning: {w}" for w in warn]


def cmd_doctor(a):
    lines = doctor_report(a.root)
    print("\n".join(lines))
    n = sum(l.startswith("warning:") for l in lines)
    print(f"{n} warning{'s' if n != 1 else ''}; nothing written")
    return 0


LIST_LINE = re.compile(r"^([0-9a-f]{64}) [ *](.+)$")   # `hash  path`; Git Bash on Windows prints `hash *path`
# The same list on the computer, run in the memory root (a Linux shell, or Git Bash):
# set -o pipefail: a stage that breaks (find, sort) makes the whole command fail, not only the last one
MANIFEST_COMMAND = ("set -o pipefail; find . -path ./.local -prune -o -type f -print | sed 's|^\\./||' | LC_ALL=C sort "
                    "| tr '\\n' '\\0' | xargs -0 sha256sum")


def cmd_manifest(a):
    """B07: every file the programs read (all but .local/), as `sha256  path` lines in path order:
    what `sha256sum` prints on the computer (MANIFEST_COMMAND). A chat compares the two and fetches
    only the files that differ, instead of the whole root before every save. Writes nothing."""
    if a.command:
        print(MANIFEST_COMMAND)
        return 0
    mine = {rel: sha(data) for rel, data in read_tree(a.root).items()}
    if not a.against:
        for rel in sorted(mine):
            print(f"{mine[rel]}  {rel}")
        return 0
    theirs = {}
    with open(a.against, encoding="utf-8") as f:
        for n, line in enumerate(f.read().splitlines(), 1):
            if not line.strip():
                continue
            m = LIST_LINE.match(line.strip())
            if not m:
                raise save.SaveError(f"{a.against}, line {n}: not a `sha256  path` line: {line[:80]}")
            rel = m.group(2).removeprefix("./")
            if rel.split("/")[0] != paths.LOCAL:
                theirs[rel] = m.group(1)
    diff = ([f"changed: {r}" for r in sorted(mine) if r in theirs and theirs[r] != mine[r]]
            + [f"new: {r}" for r in sorted(theirs) if r not in mine]
            + [f"gone: {r}" for r in sorted(mine) if r not in theirs])
    if not diff:
        print(f"same: {len(mine)} files")
        return 0
    print("\n".join(diff))
    if any(d.startswith("gone: ") for d in diff):   # nothing is taken out of a copy: a short list shows sound files as gone
        print(f"{len(diff)} files differ; a file is gone from the list: fetch the whole root (nothing is taken out of "
              "a copy: a list that came short shows sound files as gone)")
    else:
        print(f"{len(diff)} files differ: fetch the changed and new ones into a new folder")
    return 1


NAME = re.compile(r"^(\d+\.\d{3}) \((.*\S)\)$")


def cmd_open(a):
    """N21: the session start in one output, written nowhere. The time (B04), the name (`name`, or
    the one given), the lock line as `take` will write it (time and, in Claude Code, the id are in it
    already) and the plan of the ledger row with that line in `session`. Then: `lock take` with the
    line, and `save` with the plan."""
    raw = read_tree(a.root)
    t, _ = save.decode_tree(raw)
    may_write(raw, t, "opens no session")
    st = t.get(save.SETTINGS, "")
    time, note = clock.now(settings.value_of(st, "time_zone"))
    lock = t.get(save.lock_file(t), "").strip()
    if lock and not save.FREE.match(lock):
        print(f"HELD: {lock}\nThe lock is another session's: nothing prepared. It is taken over only if the "
              "user explicitly approves (lock take --takeover).")
        return 1
    print(f"time: {time}")
    if note:
        print(f"note: {note}")
    if not settings.multi(st):
        print("single account: no lock and no session ledger")
        return 0
    led = next((p for p in LEDGERS if p in t), None)
    left = [n for n, status in save.ledger_rows(t.get(led, "")) if status in save.OPEN]
    if left:
        print(f"note: open in the ledger, left without a close: {', '.join(left)} (ask the user; then abandoned)")
    if a.claude_code:
        line = save.with_session_id(f"account: - · surface: Claude Code · session: - · started: {time}")
        print(f"line: {line}\nnext: lock take {a.root} --line \"<line>\" --in-place (Claude Code opens no ledger row)")
        return 0
    labels = [l.strip() for l in settings.value_of(st, "account_labels").split(",") if l.strip()]
    if a.account not in labels:
        print(f"account {a.account} is not in account_labels ({', '.join(labels) or 'none'}): ask the user")
        return 1
    if not led:
        print("no session ledger in this memory")
        return 1
    suggested, problem = next_name(t[led])
    name = a.name or suggested
    if problem and not a.name:
        print(problem)
        return 1
    m = NAME.match(name.strip())
    if not m:
        print(f"{name!r} is not a session name like 0.012 (Topic 3); suggested: {suggested}")
        return 1
    number, topic = m.groups()
    if suggested and a.name and tuple(map(int, number.split("."))) < tuple(map(int, suggested.split()[0].split("."))):
        print(f"{number} is not larger than the largest number of the ledger; suggested: {suggested}")
        return 1
    line = f"account: {a.account} · surface: chat · session: {number} · started: {time}"
    plan = {"date": time[:10], "stamp": name.strip(), "session": line,
            "ops": [{"op": "append", "file": led, "text": f"| {number} | {topic} | {a.account} | {time[:10]} |  | open |\n"}]}
    print(f"name: {name.strip()}\nline: {line}\n"
          f"next: lock take {a.root} --line \"<line>\" (--out DIR | --in-place); then save the plan (no transcript needed)")
    print("plan:\n" + json.dumps(plan, ensure_ascii=False, indent=1))
    return 0


def ledger_only(plan):
    """A session start's save: nothing but the session ledger (this session's row appended, an
    abandoned row's cells marked). It holds no quote, so there is nothing a session record could
    prove and no record is asked for."""
    ops = plan.get("ops") if isinstance(plan, dict) else None

    def plain(o):
        text = str(o.get("text", "")) + str(o.get("value", ""))
        return (isinstance(o, dict) and o.get("op") in ("append", "cell") and o.get("file") in LEDGERS
                and '"' not in text and "“" not in text)
    return isinstance(ops, list) and bool(ops) and all(isinstance(o, dict) and plain(o) for o in ops)


def load_transcript(a, plan=None):
    if a.transcript:
        if a.transcript.endswith(".json"):
            sys.exit("a .json file is a reconstructed record: give it with --reconstructed")
        t = tr.load(a.transcript)
        if not t:
            sys.exit(f"the transcript has no messages: {a.transcript}")
        if a.transcript.endswith(".jsonl") and not t.count:
            sys.exit(f"the transcript has no message the user typed, so it is not this session's record: {a.transcript}\n"
                     "Find it with `transcript --mark`, then `transcript --find --mark WORD`. If that prints none, the "
                     "surface keeps no record: give a reconstructed one with --reconstructed.")
        return t
    if a.reconstructed:
        try:
            return tr.from_reconstructed(a.reconstructed)
        except (ValueError, json.JSONDecodeError) as e:
            sys.exit(f"not a reconstructed record: {a.reconstructed}: {e}")
    if not a.no_transcript and ledger_only(plan):
        return None
    if not a.no_transcript:
        sys.exit("give --transcript FILE, --reconstructed FILE (no session file on this surface), or "
                 "--no-transcript REASON (then every new log quote must already be in an earlier log "
                 "entry, as when processing an emergency save)")
    return None


def cmd_save(a):
    if a.out:
        check_outside(a.out, "--out", a.root)
    try:
        with open(a.plan, encoding="utf-8-sig") as f:
            plan = json.load(f)
    except (OSError, ValueError) as e:   # json.JSONDecodeError and UnicodeDecodeError are ValueErrors
        raise save.SaveError(f"cannot read the plan: {a.plan}: {e}")
    t = load_transcript(a, plan)
    raw = read_tree(a.root)
    res = save.run(raw, plan, t)
    if a.no_transcript:
        res.notes.insert(0, ("no transcript", a.no_transcript))
    elif t is None:
        pass   # session start: the ledger only
    elif a.reconstructed:
        extra = f", {t.after_count} added by the session after the list" if t.after_count else ""
        res.notes.insert(0, ("reconstructed record", f"{a.reconstructed}: {t.count} user messages "
                             f"({t.source}{extra}); Claude's words and tool output are not in it"))
        if t.turns is not None or save.close_kind(plan, res.before) == "new":   # Y8; a checkpoint without turns: quiet
            res.notes.insert(1, tr.count_note(t.turns, t.listed, t.fetched))
        if t.fetched:
            res.notes.insert(1, ("completed from the server", f"{t.fetched} of the record's {t.listed} messages were "
                                 "fetched from the server after the count (step 2); write this line into the log "
                                 "entry's Watch out"))
    for note in reversed(t.notes if t else []):
        res.notes.insert(0, ("session record", note))
    auditor_check(a, plan, res, t)
    if a.transcript and a.transcript.endswith(".jsonl") and t is not None:   # C06, C07: the app's session file only
        res.notes += order_notes(a, plan, res, t)
    if a.in_place:   # with --out the root is a copy: its git says nothing about the memory
        res.notes.extend(("memory branch", n) for n in branch_notes(a.root))
        remote_check(a, plan, res)
    if a.dry_run and needs_rules(a, plan, t):
        print(f"rules: {CLOSE_RULES} in this skill's folder (if it was not read in this session, read it now and "
              "check the plan against it before the save; SKILL.md §9)")
    print(save.summary(res, full=a.all, brief=brief_list(a, raw)))
    if not res.ok:
        print(f"\nNOT SAVED: nothing was written.\n{cli.NOTHING}")
        return 1
    if a.dry_run:
        print("\nDRY RUN: nothing was written.")
        return 0
    if a.in_place:
        write_in_place(a.root, res.files, before_first=lambda: lock_still_held(a.root, res, plan.get("session")))
        print(f"\nSAVED and read back: {len(res.files)} files.")
    else:
        write_out(a.out, res.files)
        print(f"\nREADY: {len(res.files)} files in {a.out}. Write them in this order"
              f"{' (status.md last, in a call of its own)' if 'status.md' in res.files else ''}:\n  "
              + "\n  ".join(res.files) + "\nThen fetch them again and run verify.")
    return 0


CLOSE_RULES = "references/close.md"   # relative to the skill's folder: two copies of the same code print the same line


def needs_rules(a, plan, t):
    """B13 (4.2.0): the dry run's first line names references/close.md, a reminder behind SKILL.md §9's
    rule that it is read before a save plan. Not for the two saves that need no other file: the session
    start's ledger row (no transcript; `memory.py open` gives its plan) and an emergency save (§10).
    Processing an emergency save (`--no-transcript`) needs the rules."""
    if a.no_transcript:
        return True
    return t is not None and not save.is_emergency(plan)


def auditor_check(a, plan, res, t):
    """B11 (4.2.0): a close shows that its auditor ran (SKILL.md 9.5). Before, only the text asked
    for it and the program could not tell. A new close needs --auditor-report FILE (the auditor's
    answer, finished: its last line is END OF REPORT; a session without decisions has an empty
    list) or --no-auditor REASON, which the list shows on a line of its own. A quote of the report
    that is not in the session record is a note, never a refusal: the auditor's mistake is dropped.
    Completing a close that stopped needs no new report: its auditor ran with that close. A
    checkpoint and an emergency save need none. --no-transcript only goes with what it is for."""
    status = res.before.get("status.md", "")
    if a.no_transcript and not EMERGENCY.search(status) and not checker.unfinished_entries(res.before):
        res.errors.append(("no-transcript", "--no-transcript is only for processing an emergency save (status.md "
                           "has its ⚠ mark) or completing a save that stopped (§7.3); give --transcript FILE "
                           "or --reconstructed FILE"))
    kind = save.close_kind(plan, res.before)
    if kind == "completion":
        res.notes.insert(0, ("completes a close that stopped", f"{save.unfinished_close(res.before)}: the close that "
                             "stopped wrote its log entry, and its auditor belonged to that close; no new report is asked"))
        return
    if kind != "new":
        return
    if a.no_auditor:
        res.no_auditor = " ".join(a.no_auditor.split())
        return
    if not a.auditor_report:
        res.errors.append(("auditor report", "a close needs its auditor: add --auditor-report FILE (the auditor's "
                           f"answer; its last line is {REPORT_END}) or --no-auditor REASON (why no auditor ran; the "
                           "list shows it on a line of its own)"))
        return
    try:
        with open(a.auditor_report, encoding="utf-8-sig") as f:
            text = f.read()
    except OSError as e:
        res.errors.append(("auditor report", f"cannot read {a.auditor_report}: {e}"))
        return
    if next((l.strip() for l in reversed(text.split("\n")) if l.strip()), "") != REPORT_END:
        res.errors.append(("auditor report", f"{a.auditor_report} is not finished: its last line is not {REPORT_END}; "
                           "wait for the auditor or run it again, then give the same --auditor-report FILE"))
        return
    res.notes += missed_by_auditor(res, text)
    if t is None:
        res.notes.append(("auditor report not checked", f"{a.auditor_report}: no session record to look in"))
        return
    for q in checker.quotes(text):
        if not t.contains(q):
            res.notes.append(("auditor quote not in the session record", f"{q[:60]} (dropped: the auditor's mistake)"))


SHORT_ANSWER = 30   # C06: an answer this short says nothing by itself about what it answers


def order_notes(a, plan, res, t):
    """Watch out notes from the order of the session file (4.2.0); never a refusal.
    C06: a new evidence record whose user words are a short answer that does not come right after
    Claude's words of the same record: it may answer another question.
    C07: the real save of a close, or of a checkpoint with a new id (its list must be shown, D-103),
    with no message of the user's (typed, or a question-box answer) after the last list shown: the
    plan may have changed after the user's last word (0.024, T-0041)."""
    out = []
    bix, aix = checker.Index(res.before), checker.Index(res.after)
    new = sorted(set(aix.defs) - set(bix.defs), key=lambda j: (j[0], int(j[2:])))
    for i in new:
        lines = [l for _p, body in aix.evidence.get(i, []) for l in body.split("\n")]
        users = [q for l in lines if l.startswith(checker.USER_LINE) for q in checker.user_quotes(l)]
        claude = [q for l in lines if l.startswith("**Claude:**") for q in checker.quoted(l) if q.strip()]
        short = [q for q in users if len(" ".join(q.split())) <= SHORT_ANSWER]
        if not short or not claude:
            continue
        seen = [t.answers(u, c) for u in short for c in claude]
        if False in seen and True not in seen:
            out.append(("answer to another question?", f'{i}: "{short[0][:30]}" does not come right after Claude\'s '
                        f'"{claude[0][:40]}" in the session record: check that it answers this question'))
    if a.dry_run or not (save.close_kind(plan, res.before) == "new" or any(i[0] in "DXQ" for i in new)):
        return out
    shown = t.after_last_list()
    if shown is None:
        out.append(("approval", "no confirmation list (a dry run's output) stands in the session record before this save"))
    elif not shown:
        out.append(("approval", "no message of the user's (typed, or a question-box answer) after the last confirmation "
                    "list: this save ran without an answer to the list shown last"))
    return out


def missed_by_auditor(res, report):
    """A new id of this close whose evidence rests on the user's words, none of which stands in the
    auditor's report: the auditor did not find that decision, or read it otherwise (B11, 4.2.0).
    A note, never a refusal; an empty report names every such id."""
    def norm(x):
        return " ".join(x.split()).casefold()
    seen = norm(report)
    bix, aix = checker.Index(res.before), checker.Index(res.after)
    out = []
    for i in sorted(set(aix.defs) - set(bix.defs), key=lambda j: (j[0], int(j[2:]))):
        qs = [q for _p, body in aix.evidence.get(i, []) for l in body.split("\n")
              if l.startswith(checker.USER_LINE) for q in checker.user_quotes(l)]
        if qs and not any(norm(q) in seen for q in qs):
            out.append(("not in the auditor's report", f"{i}: the user's words of its evidence (\"{qs[0][:50]}\") are not "
                        "in the report: the auditor may have missed this decision; compare before the list is shown"))
    return out


def brief_list(a, raw):
    """The short confirmation list or the long one (B08, Y6): --brief or --full for this run, else
    `_settings.md` → `confirm_list`; without that line the long one, as before 4.2.0."""
    if a.brief or a.full:
        return a.brief
    text = raw.get(settings.FILE, b"").decode("utf-8", "replace")
    return settings.value_of(text, "confirm_list") == "brief"


def cmd_verify(a):
    with open(a.manifest, encoding="utf-8") as f:
        manifest = json.load(f)
    bad = verify(a.root, manifest)
    if bad:
        print("\n".join(bad))
        return 1
    print(f"OK: {len(manifest)} files match")
    return 0


def check_take(raw, tree):
    """The lock is written only where this skill may write (4.1.2): before, `take` also wrote into an
    old layout and into another skill's project. An empty root is free: setup takes the lock first."""
    may_write(raw, tree, "takes no lock")


def may_write(raw, tree, what):
    """Raises unless this skill may write into this root: an empty one, or one of its own layout,
    skill and a version not newer than this program (rule 12)."""
    if "_settings.md" not in raw and not any(p in raw for p in ("_ayarlar.md", "durum.md")):
        return
    save.writable(raw, tree)
    skill = save.skill_of(tree)
    if skill != SKILL_NAME:
        raise save.SaveError(f"this project uses {skill or 'no skill line'}; {SKILL_NAME} {what} in it (rule 12)")


def cmd_local(a):
    """The helper folder (4.2.0): ``.local/`` with its own .gitignore, which keeps all of it out of
    git. That one file is all this writes; one already there is kept as it is (the user's)."""
    raw = read_tree(a.root)
    t, _ = save.decode_tree(raw)
    may_write(raw, t, "makes no helper folder")
    folder = full_path(a.root, paths.LOCAL)
    if os.path.lexists(folder) and not os.path.isdir(folder):
        raise save.SaveError(f"{folder} is a file, not a folder: move it away first; nothing written")
    if os.path.lexists(full_path(a.root, paths.LOCAL_IGNORE)):
        print(f"READY: {paths.LOCAL}/ is there; nothing written\n{paths.LOCAL}: {folder}")
        return 0
    files = {paths.LOCAL_IGNORE: paths.LOCAL_IGNORE_TEXT}
    if a.in_place:
        write_in_place(a.root, files)
        print(f"MADE: {paths.LOCAL_IGNORE}\n{paths.LOCAL}: {folder}")
        return 0
    write_out(a.out, files)
    print(f"READY: {paths.LOCAL_IGNORE} in {a.out}: write it into the memory root, then {paths.LOCAL}/ is there")
    return 0


def lock_still_held(root, res, session):
    """The lock as it is on disk now, not as it was when the save began (4.1.3): checking a large
    memory takes seconds, and the user may have let another session take over meanwhile."""
    now = {save.SETTINGS: res.before.get(save.SETTINGS) or res.after.get(save.SETTINGS, "")}
    for name in save.LOCK_FILES:
        if os.path.exists(full_path(root, name)):
            with open(full_path(root, name), encoding="utf-8", errors="replace") as f:
                now[name] = f.read()
    save.check_lock(now, session)


CLAIM = ".lock.claim"
CLAIM_WAIT = 2   # seconds; taking the lock needs a few milliseconds


@contextlib.contextmanager
def claimed(root, line, clear=False):
    """Only one process at a time takes the lock (4.1.3). The lock file itself cannot say so, since
    it is there when the lock is free too: so a second file is created, which the system does for one
    process only. One that stays was left by a take that stopped halfway; it is never removed without
    the user's approval (--clear-claim). That approval is about the file only: a lock another session
    holds stays held, and taking it over (--takeover) is asked for by itself."""
    if not os.path.isdir(root):
        raise Fail(f"not a folder: {root}")
    full, end = os.path.join(root, CLAIM), time.monotonic() + CLAIM_WAIT
    left = claim_text(full) if clear else None
    while True:
        try:
            fd = os.open(full, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except (FileExistsError, PermissionError) as e:   # Windows: a file being deleted gives PermissionError
            if time.monotonic() < end:
                time.sleep(0.05)
            elif left is not None and claim_text(full) == left:   # the same file all the time: left over
                remove_soon(full)
                left, end = None, time.monotonic() + CLAIM_WAIT
            elif isinstance(e, FileExistsError):
                raise save.SaveError(
                    f"another session is taking the lock, or one stopped halfway and left {full}. Try again in a "
                    "moment. If the file stays, ask the user whether a session is just starting in this project; only "
                    "if the user approves, run the command with --clear-claim, which removes this file and takes the "
                    "lock if it is free. It takes no lock over from another session")
            else:
                raise
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(f"{line} · {secrets.token_hex(8)}\n".encode("utf-8"))   # no two claims are the same
        yield
    finally:
        remove_soon(full)


def claim_text(full):
    """What the claim file holds, or None when it is not there (or is just being deleted)."""
    try:
        with open(full, "rb") as f:
            return f.read()
    except OSError:
        return None


def remove_soon(full):
    """Windows refuses for a moment when a virus scanner has just opened the new file."""
    for wait in (0.05, 0.1, 0.2, 0.4, None):
        try:
            return os.remove(full)
        except FileNotFoundError:
            return None
        except PermissionError:
            if wait is None:
                raise
            time.sleep(wait)


def cmd_lock(a):
    if a.out:
        check_outside(a.out, "--out", a.root)
    if a.action == "take" and a.in_place:
        with claimed(a.root, a.line, a.clear_claim):   # first this, then read the lock
            return lock(a)
    return lock(a)


def lock(a):
    raw = read_tree(a.root)
    t, _ = save.decode_tree(raw)
    name = save.lock_file(t)
    line = t.get(name, "").strip()
    free = not line or save.FREE.match(line)
    if a.action == "show":
        print(f"{name}: {line or '(no lock file: free)'}")
        return 0
    note = None
    if a.action == "take":
        check_take(raw, t)
        given = save.claude_code_line(a.line)
        mine = not free and any(save.holds(line, g) for g in (a.line, given))
        if not free and not mine and not a.takeover:
            print(f"HELD: {line}\nThe lock is taken over only if the user explicitly approves (--takeover).")
            return 1
        if mine:
            a.line = line
        else:
            given, note = save.with_time(given, t)
            a.line = save.with_session_id(given)
        files = {name: (a.line + "\n").encode("utf-8")}
    else:
        if not save.holds(line, a.holder):
            print(f"NOT THIS SESSION'S LOCK, left as it is: {line or '(none)'}")
            return 1
        a.line, note = save.with_time(a.line, t)
        files = {name: (a.line + "\n").encode("utf-8")}
    if note:
        print(f"note: {note}")
    if a.in_place:
        write_in_place(a.root, files)
        print(f"{name}: {a.line}")
        return 0
    write_out(a.out, files)
    print(f"READY: {name} in {a.out}\n{name}: {a.line}")
    return 0


def cmd_id(a):
    if not a.id.strip():
        raise save.SaveError("give an id, for example D-007")
    print("\n".join(checker.ask_id(text_tree(a.root), a.id)))
    return 0


def cmd_report(a):
    print("\n".join(checker.report(text_tree(a.root), a.since)))
    return 0


def load_record(path):
    """A session record for `quotes` and `transcript`; a message instead of a traceback when the
    file is missing or is not a record."""
    try:
        return tr.load(path)
    except (OSError, ValueError) as e:   # json.JSONDecodeError is a ValueError
        sys.exit(f"not a usable session record: {path}: {e}")


def cmd_quotes(a):
    t = load_record(a.transcript)
    try:
        with open(a.file, encoding="utf-8-sig") as f:
            text = f.read()
    except OSError as e:
        sys.exit(f"cannot read {a.file}: {e}")
    last = next((l.strip() for l in reversed(text.split("\n")) if l.strip()), "")
    if last != REPORT_END:
        print(f"INCOMPLETE: {a.file} does not end with the line {REPORT_END}. The auditor has not "
              "finished writing (or was cut off): wait for it or run it again. Do not compare a "
              "half report with the plan and do not show the confirmation list yet.")
        return 1
    bad = 0
    for q in checker.quotes(text):
        where = "user" if t.said_by_user(q) else ("session (Claude or a tool)" if t.contains(q) else "NOWHERE")
        bad += where == "NOWHERE"
        print(f"{where}: {q[:100]}")
    print(f"{bad} quotes not found" if bad else "OK: every quote is in the session record")
    return 1 if bad else 0


def cmd_transcript(a):
    if a.mark == "" and not a.find:
        print(tr.new_mark())
        return 0
    if a.mark is not None and not a.find:
        print("--mark WORD goes with --find; --mark alone prints a new word")
        return 2
    if a.find:
        try:
            path, note = tr.find_with_note(mark=a.mark)
        except ValueError as e:
            print(e)
            return 2
        print(path or "none: this surface keeps no session record; the close uses a reconstructed record")
        if note:
            print(f"note: {note}")
        return 0 if path else 1
    if not a.file:
        print("give FILE, --find or --mark")
        return 2
    if a.dump:
        if not a.file.endswith(".jsonl"):
            print("--dump reads a session file (.jsonl)")
            return 2
        try:
            print("\n".join(tr.dump(a.file)))
        except OSError as e:
            sys.exit(f"cannot read {a.file}: {e}")
        return 0
    t = load_record(a.file)
    print(f"user: {len(t.user)} chars · claude: {len(t.claude)} chars · tools: {len(t.tools)} chars")
    for note in t.notes:
        print(f"note: {note}")
    return 0 if t else 1


def main(argv=None):
    p = argparse.ArgumentParser(prog="memory.py", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "ids", "name", "now", "audit", "start"):
        s = sub.add_parser(name)
        s.add_argument("root")
    s = sub.add_parser("save")
    s.add_argument("root")
    s.add_argument("plan")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--transcript")
    g.add_argument("--reconstructed", metavar="FILE")
    g.add_argument("--no-transcript", metavar="REASON")
    w = s.add_mutually_exclusive_group(required=True)
    w.add_argument("--out")
    w.add_argument("--in-place", action="store_true")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--all", action="store_true", help="Watch out in full: also what stood before this save, unchanged")
    d = s.add_mutually_exclusive_group()
    d.add_argument("--auditor-report", metavar="FILE", help="a close: the auditor's answer, ending with END OF REPORT")
    d.add_argument("--no-auditor", metavar="REASON", help="a close without an auditor: why; the list shows it")
    c = s.add_mutually_exclusive_group()
    c.add_argument("--brief", action="store_true", help="the short confirmation list (default: _settings.md confirm_list)")
    c.add_argument("--full", action="store_true", help="the long confirmation list: every changed line")
    s = sub.add_parser("verify")
    s.add_argument("root")
    s.add_argument("manifest")
    s = sub.add_parser("lock")
    s.add_argument("action", choices=("show", "take", "release"))
    s.add_argument("root")
    s.add_argument("--line", help="take: this session's lock line; release: the free line")
    s.add_argument("--holder", help="release: this session's lock line (with or without its start time)")
    w = s.add_mutually_exclusive_group()   # two approvals: one command never acts on both
    w.add_argument("--takeover", action="store_true", help="take over a held lock (user approved)")
    w.add_argument("--clear-claim", action="store_true",
                   help="take --in-place: remove a left-over .lock.claim first (user approved); a held lock stays held")
    w = s.add_mutually_exclusive_group()
    w.add_argument("--out")
    w.add_argument("--in-place", action="store_true")
    s = sub.add_parser("manifest")
    s.add_argument("root")
    s.add_argument("--against", metavar="LIST", help="a list from the computer: print the files that differ")
    s.add_argument("--command", action="store_true", help="print the shell command that makes the list on the computer")
    s = sub.add_parser("doctor")
    s.add_argument("root", nargs="?")
    s = sub.add_parser("open")
    s.add_argument("root")
    w = s.add_mutually_exclusive_group(required=True)
    w.add_argument("--account", help="this chat's account label")
    w.add_argument("--claude-code", action="store_true", help="a Claude Code session (no account, no ledger row)")
    s.add_argument("--name", help="the session name the user gave, as 0.012 (Topic 3)")
    s = sub.add_parser("local")
    s.add_argument("root")
    w = s.add_mutually_exclusive_group(required=True)
    w.add_argument("--out")
    w.add_argument("--in-place", action="store_true")
    s = sub.add_parser("transcript")
    s.add_argument("file", nargs="?")
    s.add_argument("--find", action="store_true", help="print where this session's record is")
    s.add_argument("--mark", nargs="?", const="", metavar="WORD",
                   help="alone: print a new word; with --find: the record that holds this word")
    s.add_argument("--dump", action="store_true", help="with FILE: how many records, blocks and flags of each kind")
    s = sub.add_parser("quotes")
    s.add_argument("transcript")
    s.add_argument("file")
    s = sub.add_parser("id")
    s.add_argument("root")
    s.add_argument("id")
    s = sub.add_parser("report")
    s.add_argument("root")
    s.add_argument("--since")
    a = p.parse_args(argv)
    if a.cmd == "lock" and a.action != "show":
        if not a.line or (a.action == "release" and not a.holder) or not (a.out or a.in_place):
            p.error("lock take needs --line and --out/--in-place; release also needs --holder")
    if a.cmd == "lock" and a.clear_claim and not (a.action == "take" and a.in_place):
        p.error("--clear-claim goes with lock take --in-place")
    return {"check": cmd_check, "ids": cmd_ids, "name": cmd_name, "now": cmd_now, "audit": cmd_audit, "start": cmd_start, "save": cmd_save, "verify": cmd_verify,
            "lock": cmd_lock, "open": cmd_open, "doctor": cmd_doctor, "manifest": cmd_manifest, "local": cmd_local, "transcript": cmd_transcript, "id": cmd_id, "report": cmd_report,
            "quotes": cmd_quotes}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(cli.run(main, refusals=(Fail, save.SaveError)))
