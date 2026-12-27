#!/usr/bin/env python3
"""Project Memory System: change the language of a memory (standard library only).

This is the `language` command. It is separate from `upgrade` (which only moves a
project to a new skill version); both use the same proof engine (pms/engine.py).

  language.py status   --old ROOT
  language.py plan     --old ROOT --out NEW_ROOT --map MAP.json --language tr|en
                       [--names NAMES.json] [--date YYYY-MM-DD]
  language.py verify   --old ROOT --new NEW_ROOT --map MAP.json
  language.py record   --old ROOT --new NEW_ROOT --map MAP.json --out FOLDER [--note FILE] [--date YYYY-MM-DD]
  language.py rollback --new NEW_ROOT --map MAP.json --out OLD_COPY

What changes: the `language` line, the markers inside lines (kaynak: <-> source: …),
and, from an approved NAMES.json, topic and plan file names with every reference.
record: after the switch, verify again, then write the map for the archive and the log with its
entry into FOLDER (4.1.3); rollback takes that entry off the log first.
The text of lines is never translated. tr -> en -> tr gives the same files back.
Exit code 0 = OK, 1 = a check failed, 2 = bad input, 3 = the program crashed (pms/cli.py).
"""
import argparse
import json
import os
import sys

sys.dont_write_bytecode = True   # the skill folder is read-only: leave no __pycache__ in it

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # works under python -I too

from pms import TOOL_VERSION, cli, layouts, migrations  # noqa: E402
from pms.engine import (Fail, check_outside, counts, new_paths, old_paths, plan_chain, read_tree,  # noqa: E402
                        rollback_chain, verify_chain, visible, write_tree)
from pms.layouts import v4_b2 as v4  # noqa: E402
from pms.record import add_record, strip_record  # noqa: E402


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj):
    if os.path.exists(path):
        raise Fail(f"file already exists: {path}")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def tool_for(tree):
    if layouts.too_new(tree):
        raise Fail(layouts.too_new(tree))
    lay = layouts.detect(tree)
    if lay is None or lay not in migrations.LANGUAGE:
        raise Fail(f"language works on the latest layout ({migrations.latest()}); "
                   f"this root is {lay or 'unknown'} — run upgrade first")
    return migrations.LANGUAGE[lay]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["status", "plan", "verify", "record", "rollback"])
    for opt in ("--old", "--new", "--out", "--map", "--names", "--note"):
        ap.add_argument(opt)
    ap.add_argument("--language", choices=list(v4.LANGUAGES_WITH_MARKERS))
    ap.add_argument("--date", default="")
    a = ap.parse_args(argv)
    try:
        if a.command == "status":
            tree = read_tree(a.old)
            tool_for(tree)
            print(f"layout: {layouts.detect(tree)} · language: {v4.language(tree)}")
            return 0
        if a.command == "plan":
            if not (a.old and a.out and a.map and a.language):
                raise Fail("plan needs --old, --out, --map and --language")
            check_outside(a.out, "--out", a.old)
            check_outside(a.map, "--map", a.old)
            tree = visible(read_tree(a.old))
            tool = tool_for(tree)
            options = {"language": a.language, "names": load_json(a.names) if a.names else {}}
            new_tree, chain = plan_chain(tree, [tool], options, a.date, TOOL_VERSION)
            errors = verify_chain(tree, new_tree, chain, migrations.by_id())
            if errors:
                print("PLAN FAILED its checks; nothing written:")
                print("\n".join("  " + e for e in errors))
                return 1
            cli.WRITES.output(a.out)
            write_tree(a.out, new_tree)
            save_json(a.map, chain)
            o = chain["steps"][0]["options"]
            print(f"language {o['from_language']} -> {o['language']} · names {json.dumps(o['names'], ensure_ascii=False)}")
            for e in chain["steps"][0]["files"]:
                if e["old"] != e["new"]:
                    print(f"  rename {e['old']} -> {e['new']}")
            print("changes per rule:", json.dumps(counts(chain), ensure_ascii=False, sort_keys=True))
            print("OK: plan proved and written; copy it, fetch it back and run verify on the copy")
            return 0
        if a.command in ("verify", "record"):
            if not (a.old and a.new and a.map) or (a.command == "record" and not a.out):
                raise Fail(f"{a.command} needs --old, --new and --map" + (" and --out" if a.command == "record" else ""))
            if a.command == "record":
                check_outside(a.out, "--out", a.old, a.new)
            chain = load_json(a.map)
            if any(s["id"] not in {m.ID for m in migrations.LANGUAGE.values()} for s in chain["steps"]):
                raise Fail("this map is not a language map (use upgrade.py for version maps)")
            new_tree = visible(read_tree(a.new), new_paths(chain))
            errors = verify_chain(visible(read_tree(a.old), old_paths(chain)), new_tree, chain, migrations.by_id())
            if errors:
                print("VERIFY FAILED" + ("; nothing recorded:" if a.command == "record" else ":"))
                print("\n".join("  " + e for e in errors))
                return 1
            if a.command == "record":
                note = None
                if a.note:
                    with open(a.note, "rb") as f:
                        note = f.read()
                files = add_record(new_tree, chain, a.date or chain["date"], note)
                if rollback_chain(strip_record({**new_tree, **files}, chain), chain) != rollback_chain(new_tree, chain):
                    raise Fail("the recorded root does not roll back; nothing recorded")
                cli.WRITES.output(a.out)
                write_tree(a.out, files)
                print(f"READY: {', '.join(sorted(files))} in {a.out}; write them, fetch them again and compare")
                return 0
            print("OK: reverses byte for byte, every change is allowed, the result matches, ids and links are fine")
            return 0
        if not (a.new and a.map and a.out):
            raise Fail("rollback needs --new, --map and --out")
        check_outside(a.out, "--out", a.new)
        chain = load_json(a.map)
        old = rollback_chain(strip_record(read_tree(a.new), chain), chain)
        cli.WRITES.output(a.out)
        write_tree(a.out, old)
        print(f"OK: old root rebuilt in {a.out}")
        return 0
    except (Fail, ValueError) as ex:   # ValueError: a layout this skill does not know
        if isinstance(ex, UnicodeDecodeError):
            ex = cli.unreadable(a.old, a.new) or ex
        print(f"ERROR: {ex}\n{cli.WRITES.result()}")
        return 2


if __name__ == "__main__":
    sys.exit(cli.run(main, refusals=(Fail,), refused=2))
