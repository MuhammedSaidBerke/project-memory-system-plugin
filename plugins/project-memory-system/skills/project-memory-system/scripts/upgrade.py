#!/usr/bin/env python3
"""Project Memory System: upgrade to a new skill version (standard library only).

This is the `upgrade` command: it only moves a project to a newer layout. Changing the
language is a separate command (language.py); both use the same proof engine.

  upgrade.py status   --old ROOT
  upgrade.py plan     --old ROOT --out NEW_ROOT --map MAP.json --date YYYY-MM-DD [--instructions FILE]
  upgrade.py verify   --old ROOT --new NEW_ROOT --map MAP.json
  upgrade.py record   --old ROOT --new NEW_ROOT --map MAP.json --out FOLDER [--note FILE] [--date YYYY-MM-DD]
  upgrade.py rollback --new NEW_ROOT --map MAP.json --out OLD_COPY

status    which layout ROOT has and which steps `plan` would run
plan      run every migration step from ROOT's layout to the latest layout (a chain);
          the language is never changed (v3 memories become language: tr)
verify    prove a written result against its map: per step reversal byte for byte,
          every change re-checked against its rule, forward result, ids, links, and
          rollback of the whole chain
record    at the switch: verify again, then write the map into the archive and append the
          upgrade entry to the latest log (its stamp line is not touched); --out gets the two files
rollback  rebuild the old root from the new root and the map, checked against SHA-256; the
          upgrade entry written by `record` is taken off the log first, so rollback works after
          the switch until a new entry is written

The engine (pms/engine.py) is generic; layouts are in pms/layouts/, steps in
pms/migrations/. Exit code 0 = OK, 1 = a check failed, 2 = bad input, 3 = the
program crashed (pms/cli.py).
"""
import argparse
import json
import os
import sys
from datetime import datetime

sys.dont_write_bytecode = True   # the skill folder is read-only: leave no __pycache__ in it

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # works under python -I too

from pms import TOOL_VERSION, cli, layouts, migrations  # noqa: E402
from pms.engine import (Fail, check_outside, counts, new_paths, old_paths, plan_chain, read_tree,  # noqa: E402
                        rollback_chain, verify_chain, visible, write_tree)
from pms.record import add_record, latest_log, map_line, map_name, strip_record  # noqa: E402,F401


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj):
    if os.path.exists(path):
        raise Fail(f"file already exists: {path}")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def valid_date(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").strftime("%Y-%m-%d") == text
    except ValueError:
        return False


def report(chain, new_tree):
    for step in chain["steps"]:
        print(f"step {step['id']}: {step['from']} -> {step['to']} · options {json.dumps(step['options'], ensure_ascii=False)}")
        for e in step["files"]:
            print(f"  {e['kind']:5} {e['old']} -> {e['new']}")
    print("changes per rule:", json.dumps(counts(chain), ensure_ascii=False, sort_keys=True))
    mig = migrations.by_id()[chain["steps"][-1]["id"]] if chain["steps"] else None
    left = []
    for step in chain["steps"]:
        left += migrations.by_id()[step["id"]].mentions(new_tree)
    left = sorted(set(left))
    print(f"lines that still mention old names ({len(left)}): content, left as it is; ask the user line by line")
    print("\n".join("  " + l for l in left) if left else "  none")
    gaps = []
    for step in chain["steps"]:
        m = migrations.by_id()[step["id"]]
        if hasattr(m, "review"):
            gaps += m.review(new_tree)
    if gaps:
        print(f"evidence to complete with the user ({len(gaps)}): the program found no log entry to back these")
        print("\n".join("  " + g for g in gaps))
    return mig


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["status", "plan", "verify", "record", "rollback"])
    for opt in ("--old", "--new", "--out", "--map", "--instructions", "--note"):
        ap.add_argument(opt)
    ap.add_argument("--date", default="")
    a = ap.parse_args(argv)
    try:
        if a.command == "status":
            tree = read_tree(a.old)
            lay = layouts.detect(tree)
            if layouts.too_new(tree):
                print(layouts.too_new(tree))
                return 1
            if lay is None:
                print("layout: unknown (v1/v2, a moved-stub, or not a memory root)")
                return 1
            chain = migrations.chain_from(lay)
            print(f"layout: {lay} · latest: {migrations.latest()}")
            print("steps for plan: " + (" -> ".join(m.ID for m in chain) if chain else "none (already latest)"))
            return 0
        if a.command == "plan":
            if not (a.old and a.out and a.map):
                raise Fail("plan needs --old, --out and --map")
            if not valid_date(a.date):   # `record` writes it into the log heading and the map's name
                raise Fail(f"plan needs --date YYYY-MM-DD (found: {a.date or 'none'})")
            check_outside(a.out, "--out", a.old)
            check_outside(a.map, "--map", a.old)
            tree = visible(read_tree(a.old))
            lay = layouts.detect(tree)
            if layouts.too_new(tree):
                raise Fail(layouts.too_new(tree))
            if lay is None:
                raise Fail("unknown layout: v1/v2 projects first run 'geçiş' with sohbet-kapanisi; "
                           "a moved-stub means the root was already upgraded")
            options = {}
            if a.instructions:
                with open(a.instructions, "rb") as f:
                    options["instructions"] = f.read()
            steps = migrations.chain_from(lay)
            if not steps:
                raise Fail(f"layout {lay} is already the latest; nothing to upgrade "
                           "(to change the language use language.py)")
            new_tree, chain = plan_chain(tree, steps, options, a.date, TOOL_VERSION)
            errors = verify_chain(tree, new_tree, chain, migrations.by_id())
            if errors:
                print("PLAN FAILED its checks; nothing written:")
                print("\n".join("  " + e for e in errors))
                return 1
            cli.WRITES.output(a.out)
            write_tree(a.out, new_tree)
            save_json(a.map, chain)
            report(chain, new_tree)
            print("OK: plan proved and written; copy it, fetch it back and run verify on the copy")
            return 0
        if a.command == "verify":
            if not (a.old and a.new and a.map):
                raise Fail("verify needs --old, --new and --map")
            chain = load_json(a.map)
            if any(s["id"] not in {m.ID for m in migrations.UPGRADE} for s in chain["steps"]):
                raise Fail("this map is not an upgrade map (use language.py for language maps)")
            errors = verify_chain(visible(read_tree(a.old), old_paths(chain)),
                                  visible(read_tree(a.new), new_paths(chain)), chain, migrations.by_id())
            if errors:
                print("VERIFY FAILED:")
                print("\n".join("  " + e for e in errors))
                return 1
            print("OK: every step reverses byte for byte, every change is allowed, the result matches, "
                  "ids and links are fine, and the whole chain rolls back")
            return 0
        if a.command == "record":
            if not (a.old and a.new and a.map and a.out):
                raise Fail("record needs --old, --new, --map and --out")
            check_outside(a.out, "--out", a.old, a.new)
            chain = load_json(a.map)
            if any(s["id"] not in {m.ID for m in migrations.UPGRADE} for s in chain["steps"]):
                raise Fail("this map is not an upgrade map")
            new_tree = visible(read_tree(a.new), new_paths(chain))   # the lock is written at the switch
            errors = verify_chain(visible(read_tree(a.old), old_paths(chain)), new_tree, chain, migrations.by_id())
            if errors:
                print("VERIFY FAILED; nothing recorded:")
                print("\n".join("  " + e for e in errors))
                return 1
            note = None
            if a.note:
                with open(a.note, "rb") as f:
                    note = f.read()
            files = add_record(new_tree, chain, a.date or chain["date"], note)
            check = rollback_chain(strip_record({**new_tree, **files}, chain), chain)
            if check != rollback_chain(new_tree, chain):
                raise Fail("the recorded root does not roll back; nothing recorded")
            cli.WRITES.output(a.out)
            write_tree(a.out, files)
            print(f"READY: {', '.join(sorted(files))} in {a.out}; write them, fetch them again and compare")
            return 0
        if not (a.new and a.map and a.out):
            raise Fail("rollback needs --new, --map and --out")
        check_outside(a.out, "--out", a.new)
        chain = load_json(a.map)
        old = rollback_chain(strip_record(read_tree(a.new), chain), chain)
        cli.WRITES.output(a.out)
        write_tree(a.out, old)
        from pms.engine import skipped
        sk = sorted(skipped(chain))
        print(f"OK: old root rebuilt in {a.out}" + (f"; not carried over, restore by hand if needed: {', '.join(sk)}" if sk else ""))
        return 0
    except (Fail, ValueError) as ex:   # ValueError: a layout this skill does not know
        if isinstance(ex, UnicodeDecodeError):
            ex = cli.unreadable(a.old, a.new) or ex
        print(f"ERROR: {ex}\n{cli.WRITES.result()}")
        return 2


if __name__ == "__main__":
    sys.exit(cli.run(main, refusals=(Fail,), refused=2))
