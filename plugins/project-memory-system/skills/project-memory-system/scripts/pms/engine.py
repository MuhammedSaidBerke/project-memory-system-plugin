"""Generic engine: maps, forward/reverse application, verification, chains, rollback.

Nothing in this file knows about a particular memory layout. Layouts live in
pms/layouts/, the steps between them in pms/migrations/.

A *step map* records one migration step:
  {"id", "from", "to", "options", "files": [entry, ...]}
Each file entry has a kind:
  copy   bytes unchanged, path may change
  skip   the file is not carried into the new layout (only where the step allows it)
  regen  the file is replaced; old and new bytes are both stored (rollback restores the old)
  create a new file with no old file ("old": None); its bytes are stored, and the step's
         check_file must derive the same bytes again from the old root (rollback removes it)
  map    line-level changes, stored as segments:
           {"o": i, "subs": [[col, old, new, rule], ...]}   substitutions in old line i
           {"o": i, "old": text, "new": [lines], "rule": r}  old line i replaced by 0..n lines
           {"o": None, "after": i, "new": [lines], "rule": r} lines inserted after old line i
A *chain map* is {"tool", "tool_version", "date", "steps": [step map, ...]}.
"""
import hashlib
import os
import re

from . import paths

ENGINE_VERSION = "1"


class Fail(Exception):
    pass


# ---------------------------------------------------------------- bytes and text
def read_tree(root):
    if not os.path.isdir(root):
        raise Fail(f"not a folder: {root}")
    tree = {}
    for dp, dns, fns in os.walk(root):
        if dp == root and paths.LOCAL in dns:
            dns.remove(paths.LOCAL)   # the helper folder: a file there may be large or held open (4.2.0)
        dns.sort()
        for fn in sorted(fns):
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            try:
                with open(full, "rb") as f:
                    tree[rel] = f.read()
            except OSError:
                # another session taking or releasing the lock had a file of its own there for a moment
                if not fn.startswith(".") or os.path.exists(full):
                    raise
    return tree


def check_paths(rels):
    """Paths that come from a map: one that leaves the output folder stops everything (4.1.2)."""
    for rel in rels:
        why = paths.unsafe(rel)
        if why:
            raise Fail(f"{rel}: {why}; nothing written")


def write_tree(root, tree):
    if os.path.exists(root) and os.listdir(root):
        raise Fail(f"output folder is not empty: {root}")
    check_paths(tree)
    for rel, data in tree.items():
        full = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)


def split(data):
    bom = data.startswith(b"\xef\xbb\xbf")
    text = data[3:].decode("utf-8") if bom else data.decode("utf-8")
    return bom, text.split("\n")


def join(bom, lines):
    data = "\n".join(lines).encode("utf-8")
    return (b"\xef\xbb\xbf" + data) if bom else data


def sha(data):
    return hashlib.sha256(data).hexdigest()


def slug(h):
    h = h.strip().lower()
    for a, b in zip("çğıöşüâîûé", "cgiosuaiue"):
        h = h.replace(a, b)
    h = re.sub(r"[^a-z0-9 -]", "", h).strip().replace(" ", "-")
    return re.sub(r"-+", "-", h)


# ---------------------------------------------------------------- substitutions
def apply_subs(line, subs):
    res, pos = [], 0
    for start, old, new, _ in subs:
        if start < pos or line[start:start + len(old)] != old:
            raise Fail(f"substitution does not match the line: {old!r}")
        res.append(line[pos:start])
        res.append(new)
        pos = start + len(old)
    res.append(line[pos:])
    return "".join(res)


def reverse_subs(line, subs):
    res, pos, delta = [], 0, 0
    for start, old, new, _ in subs:
        ns = start + delta
        if ns < pos or line[ns:ns + len(new)] != new:
            raise Fail(f"reversal: expected {new!r} at column {ns + 1}")
        res.append(line[pos:ns])
        res.append(old)
        pos = ns + len(new)
        delta += len(new) - len(old)
    res.append(line[pos:])
    return "".join(res)


def non_overlapping(found):
    found = sorted(found, key=lambda s: s[0])
    out, end = [], -1
    for s in found:
        if s[0] >= end:
            out.append(s)
            end = s[0] + len(s[1])
    return out


# ---------------------------------------------------------------- one file
def map_entry(old_rel, new_rel, data, segs):
    bom, lines = split(data)
    return {"old": old_rel, "new": new_rel, "kind": "map", "bom": bom, "n": len(lines), "sha": sha(data),
            "segs": segs}


def _index_segs(entry):
    by_o = {s["o"]: s for s in entry["segs"] if s["o"] is not None}
    ins = {}
    for s in entry["segs"]:
        if s["o"] is None:
            ins.setdefault(s["after"], []).append(s)
    return by_o, ins


def forward_file(data, entry):
    bom, lines = split(data)
    if len(lines) != entry["n"]:
        raise Fail(f"{entry['old']}: line count differs from the map")
    by_o, ins = _index_segs(entry)
    out = []
    for i, line in enumerate(lines):
        s = by_o.get(i)
        if s is None:
            out.append(line)
        elif "subs" in s:
            out.append(apply_subs(line, s["subs"]))
        else:
            if s["old"] != line:
                raise Fail(f"{entry['old']}:{i + 1}: recorded old line differs from the file")
            out.extend(s["new"])
        for t in ins.get(i, []):
            out.extend(t["new"])
    return join(bom, out)


def reverse_file(new_data, entry):
    bom, lines = split(new_data)
    if bom != entry["bom"]:
        raise Fail(f"{entry['new']}: byte order mark differs from the map")
    by_o, ins = _index_segs(entry)
    old, k = [], 0
    for i in range(entry["n"]):
        s = by_o.get(i)
        if s is None or "subs" in s:
            if k >= len(lines):
                raise Fail(f"{entry['new']}: file is shorter than the map expects")
            old.append(lines[k] if s is None else reverse_subs(lines[k], s["subs"]))
            k += 1
        else:
            if lines[k:k + len(s["new"])] != s["new"]:
                raise Fail(f"{entry['new']}: replaced lines differ from the map near old line {i + 1}")
            old.append(s["old"])
            k += len(s["new"])
        for t in ins.get(i, []):
            if lines[k:k + len(t["new"])] != t["new"]:
                raise Fail(f"{entry['new']}: inserted lines differ from the map after old line {i + 1}")
            k += len(t["new"])
    if k != len(lines):
        raise Fail(f"{entry['new']}: {len(lines) - k} line(s) are not explained by the map")
    return join(bom, old)


# ---------------------------------------------------------------- one step
def forward_step(old_tree, step):
    new = {}
    for e in step["files"]:
        if e["kind"] == "skip":
            continue
        if e["kind"] == "create":
            new[e["new"]] = bytes.fromhex(e["new_hex"])
            continue
        o = old_tree[e["old"]]
        if e["kind"] == "copy":
            new[e["new"]] = o
        elif e["kind"] == "regen":
            new[e["new"]] = bytes.fromhex(e["new_hex"])
        elif e["kind"] == "map":
            new[e["new"]] = forward_file(o, e)
        else:
            raise Fail(f"{e['old']}: unknown kind {e['kind']}")
    return new


def reverse_step(new_tree, step):
    old = {}
    for e in step["files"]:
        if e["kind"] == "skip":
            continue
        n = new_tree[e["new"]]
        if e["kind"] == "create":
            if n != bytes.fromhex(e["new_hex"]):
                raise Fail(f"{e['new']}: created file changed since the upgrade; roll back by hand")
            continue
        if e["kind"] == "copy":
            old[e["old"]] = n
        elif e["kind"] == "regen":
            old[e["old"]] = bytes.fromhex(e["old_hex"])
        else:
            old[e["old"]] = reverse_file(n, e)
        if sha(old[e["old"]]) != e["sha"]:
            raise Fail(f"{e['old']}: rebuilt file does not match the recorded SHA-256")
    return old


def verify_step(old_tree, new_tree, step, mig):
    """All proofs for one step. Returns a list of errors (empty = OK)."""
    errors = []
    if step.get("id") != mig.ID:
        return [f"map step {step.get('id')} is not migration {mig.ID}"]
    try:
        ctx = mig.context(old_tree, step)
    except Fail as ex:
        return [str(ex)]
    listed_old = {e["old"] for e in step["files"] if e["kind"] != "create"}
    if listed_old != set(old_tree):
        errors.append(f"map does not list exactly the old files: not listed {sorted(set(old_tree) - listed_old)}, "
                      f"listed but missing {sorted(listed_old - set(old_tree))}")
    listed_new = [e["new"] for e in step["files"] if e["kind"] != "skip"]
    if len(listed_new) != len(set(listed_new)):
        errors.append("two old files map to the same new file")
    if set(listed_new) != set(new_tree):
        errors.append(f"new root: unexpected files {sorted(set(new_tree) - set(listed_new))}, "
                      f"missing files {sorted(set(listed_new) - set(new_tree))}")
    for e in step["files"]:
        if e["kind"] == "create":
            why = mig.check_file(ctx, e)
            if why:
                errors.append(f"{e['new']}: {why}")
            elif new_tree.get(e["new"]) != bytes.fromhex(e["new_hex"]):
                errors.append(f"{e['new']}: created file differs from the map")
            continue
        o = old_tree.get(e["old"])
        if o is None:
            continue
        if sha(o) != e["sha"]:
            errors.append(f"{e['old']}: old file changed after the plan was made")
            continue
        why = mig.check_file(ctx, e)
        if why:
            errors.append(f"{e['old']}: {why}")
        if e["kind"] == "skip":
            continue
        n = new_tree.get(e["new"])
        if n is None:
            continue
        try:
            if e["kind"] == "copy":
                if n != o:
                    errors.append(f"{e['new']}: copied file differs from {e['old']}")
            elif e["kind"] == "regen":
                if bytes.fromhex(e["old_hex"]) != o or bytes.fromhex(e["new_hex"]) != n:
                    errors.append(f"{e['new']}: regenerated file does not match the map")
            elif e["kind"] == "map":
                for seg in e["segs"]:
                    why = mig.check_segment(ctx, e, seg)
                    if why:
                        errors.append(f"{e['old']}: {why}")
                if reverse_file(n, e) != o:
                    errors.append(f"{e['new']}: reversal does not give {e['old']} back byte for byte")
                if forward_file(o, e) != n:
                    errors.append(f"{e['new']}: applying the map to {e['old']} does not give this file")
            else:
                errors.append(f"{e['old']}: unknown kind {e['kind']}")
        except Fail as ex:
            errors.append(str(ex))
        except Exception as ex:  # noqa: BLE001
            errors.append(f"{e['old']}: {type(ex).__name__}: {ex}")
    if mig.identifiers(old_tree, "old") != mig.identifiers(new_tree, "new"):
        errors.append("the set of identifier numbers changed")
    errors += mig.link_errors(new_tree)
    return errors


# ---------------------------------------------------------------- chains
def plan_chain(old_tree, steps, options, date, tool_version):
    """Build and verify every step in order. Returns (new_tree, chain_map)."""
    tree, maps = old_tree, []
    for mig in steps:
        new, step = mig.build(tree, options)
        step = _roundtrip_json(step)
        errors = verify_step(tree, new, step, mig)
        if errors:
            raise Fail(f"step {mig.ID} failed its own checks:\n  " + "\n  ".join(errors))
        maps.append(step)
        tree = new
    return tree, {"tool": "upgrade.py", "tool_version": tool_version, "engine": ENGINE_VERSION, "date": date,
                  "steps": maps}


def verify_chain(old_tree, new_tree, chain, registry):
    errors, tree = [], old_tree
    for step in chain["steps"]:
        mig = registry.get(step.get("id"))
        if mig is None:
            return errors + [f"unknown step in map: {step.get('id')}"]
        try:
            nxt = forward_step(tree, step)
        except (Fail, KeyError) as ex:
            return errors + [f"step {step['id']}: cannot apply the map: {ex}"]
        errors += [f"[{step['id']}] {e}" for e in verify_step(tree, nxt, step, mig)]
        tree = nxt
    if tree != new_tree:
        diff = sorted(set(tree) ^ set(new_tree)) or sorted(k for k in tree if tree[k] != new_tree.get(k))
        errors.append(f"the new root on disk differs from the map's result: {diff[:10]}")
    if not errors:
        try:
            back = rollback_chain(new_tree, chain)
            want = {k: v for k, v in old_tree.items() if k not in skipped(chain)}
            if back != want:
                errors.append("rollback of the whole chain does not give the old root back")
        except Fail as ex:
            errors.append(f"rollback: {ex}")
    return errors


def rollback_chain(new_tree, chain):
    check_paths(e[k] for step in chain["steps"] for e in step["files"] for k in ("old", "new") if e[k] is not None)
    tree = new_tree
    for step in reversed(chain["steps"]):
        tree = reverse_step(tree, step)
    return tree


def visible(tree, listed=()):
    """The tree without dotted files (the lock, a tool's own files): they are not memory (4.1.2).
    ``listed``: the paths of a map; maps made before 4.1.2 list dotted files, and those are read."""
    return {p: d for p, d in tree.items() if p in listed or not paths.dotted(p)}


def old_paths(chain):
    return {e["old"] for e in chain["steps"][0]["files"]} if chain["steps"] else set()


def new_paths(chain):
    return {e["new"] for e in chain["steps"][-1]["files"]} if chain["steps"] else set()


def check_outside(out, what, *roots):
    """An output path inside the memory would itself become memory (4.1.2)."""
    for root in filter(None, roots):
        if paths.inside(root, out):
            raise Fail(f"{what} is inside the memory ({out}): give a path outside {root}")


def skipped(chain):
    """Old files (of the first layout) that the chain does not carry over."""
    first = chain["steps"][0] if chain["steps"] else {"files": []}
    return {e["old"] for e in first["files"] if e["kind"] == "skip"}


def counts(chain):
    c = {}
    for step in chain["steps"]:
        for e in step["files"]:
            for s in e.get("segs", []):
                for sub in s.get("subs", []):
                    c[sub[3]] = c.get(sub[3], 0) + 1
                if "rule" in s:
                    c[s["rule"]] = c.get(s["rule"], 0) + 1
            if e["kind"] in ("regen", "skip", "create"):
                c[e["kind"]] = c.get(e["kind"], 0) + 1
    return c


def _roundtrip_json(obj):
    import json
    return json.loads(json.dumps(obj))
