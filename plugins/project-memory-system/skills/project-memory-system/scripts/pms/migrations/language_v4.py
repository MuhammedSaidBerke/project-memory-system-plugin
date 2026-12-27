"""Language change inside layout v4: tr <-> en markers, topic/plan renames, the language line.

Rules: marker, path (renamed topics), setting-language, index-row. Text is never translated.
"""

from .. import syntax
from ..engine import Fail, forward_file, map_entry, non_overlapping, sha, split
from ..layouts import v4_b2 as v4

ID = "language-v4"
FROM, TO = v4.ID, v4.ID
KIND = "language"
OPTIONS = {"language": "target language", "names": "topic/plan renames {old: new}"}


class Paths:
    def __init__(self, files, names):
        self.names = names
        self.files = {rel: self.map_file(rel) for rel in files}
        self.dirs = {"/".join(rel.split("/")[:i]) + "/" for rel in files for i in range(1, rel.count("/") + 1)}
        targets = list(self.files.values())
        if len(targets) != len(set(targets)):
            raise Fail("two files would get the same new path (check the names)")

    def map_file(self, rel):
        for b in ("topics/", "plans/"):
            if rel.startswith(b) and rel not in v4.FIXED_TOPICS and rel[len(b):]:
                parts = rel[len(b):].split("/")
                out = []
                for i, p in enumerate(parts):
                    stem, ext = (p[:-3], ".md") if (i == len(parts) - 1 and p.endswith(".md")) else (p, "")
                    out.append(self.names.get(stem, stem) + ext)
                return b + "/".join(out)
        return rel

    def token(self, tok):
        base, hash_, anchor = tok.partition("#")
        prefix = ""
        if base.startswith(v4.ROOT_NAME):
            prefix, base = v4.ROOT_NAME, base[len(v4.ROOT_NAME):]
        if base in self.files:
            nb = self.files[base]
        elif base in self.dirs:
            nb = self.map_file(base)
        else:
            return None
        return prefix + nb + (hash_ + anchor if hash_ else "")


def index_rows(paths):
    return [f"- `{rel}` → {paths.files[rel]}" for rel in sorted(paths.files) if paths.files[rel] != rel]


def detect(tree):
    return v4.detect(tree)


def build(tree, options):
    target, names = options.get("language"), options.get("names") or {}
    if not detect(tree):
        raise Fail("not a v4 root")
    source = v4.language(tree)
    if source is None:
        raise Fail("_settings.md has no language line")
    if source == target:
        raise Fail(f"the project is already language: {target}")
    for k, v in names.items():
        if not syntax.NAME_RE.match(k) or not syntax.NAME_RE.match(v):
            raise Fail(f"bad name: {k} -> {v}")
        if not any(("/" + k + "/") in ("/" + r) or r.endswith("/" + k + ".md") for r in tree
                   if r.startswith(("topics/", "plans/"))):
            raise Fail(f"name does not exist under topics/ or plans/: {k}")
    paths = Paths(tree.keys(), names)
    new_tree, files = {}, []
    for rel in sorted(tree):
        data, new_rel = tree[rel], paths.files[rel]
        if (rel.startswith(v4.ARCHIVE) and rel != v4.LEDGER) or not rel.endswith(".md"):
            new_tree[new_rel] = data
            files.append({"old": rel, "new": new_rel, "kind": "copy", "sha": sha(data)})
            continue
        _bom, lines = split(data)
        code = syntax.code_lines(lines)
        segs, rows_added = [], False
        for i, line in enumerate(lines):
            if i in code:
                continue
            if rel == v4.SETTINGS and line.startswith("- language:"):
                segs.append({"o": i, "old": line, "new": [f"- language: {target}"], "rule": "setting-language"})
                continue
            found = [[s, t, paths.token(t), "path"] for s, t, _k in syntax.references(line)
                     if paths.token(t) not in (None, t)]
            found += v4.marker_subs(line, source, target)
            subs = non_overlapping(found)
            if subs:
                segs.append({"o": i, "subs": subs})
            if rel == v4.INDEX and line == v4.HISTORY_HEADING and not rows_added:
                rows = index_rows(paths)
                if rows:
                    segs.append({"o": None, "after": i, "new": rows, "rule": "index-row"})
                rows_added = True
        if rel == v4.INDEX and not rows_added and index_rows(paths):
            last = max(0, len(lines) - (2 if lines[-1] == "" else 1))
            segs.append({"o": None, "after": last, "new": ["", v4.HISTORY_HEADING] + index_rows(paths), "rule": "index-row"})
        entry = map_entry(rel, new_rel, data, segs)
        new_tree[new_rel] = forward_file(data, entry)
        files.append(entry)
    return new_tree, {"id": ID, "from": FROM, "to": TO,
                      "options": {"from_language": source, "language": target, "names": names}, "files": files}


class Ctx:
    def __init__(self, old_tree, step):
        o = step["options"]
        self.paths = Paths(old_tree.keys(), o["names"])
        self.source, self.target = o["from_language"], o["language"]
        self.rows = set(index_rows(self.paths))


def context(old_tree, step):
    if v4.language(old_tree) != step["options"]["from_language"]:
        raise Fail("the map's source language is not the project's language")
    return Ctx(old_tree, step)


def check_file(ctx, e):
    if e["kind"] in ("skip", "regen"):
        return f"{e['kind']} is not allowed in a language change"
    if e["new"] != ctx.paths.files.get(e["old"]):
        return f"new path {e['new']} is not the mapped path"
    return None


def check_segment(ctx, e, seg):
    if "subs" in seg:
        pairs = {(s, d) for s, d, _ in v4.marker_pairs(ctx.source, ctx.target)}
        for _start, old, new, r in seg["subs"]:
            if r == "path" and ctx.paths.token(old) == new:
                continue
            if r == "marker" and (old, new) in pairs:
                continue
            return f"{r} {old} -> {new} not allowed"
        return None
    rule, old, new = seg.get("rule"), seg.get("old"), seg["new"]
    if rule == "setting-language":
        ok = e["old"] == v4.SETTINGS and old.startswith("- language:") and new == [f"- language: {ctx.target}"]
        return None if ok else "bad language line"
    if rule == "index-row":
        bad = [l for l in new if l not in ("", v4.HISTORY_HEADING) and l not in ctx.rows]
        return None if e["old"] == v4.INDEX and not bad else "bad index row"
    return f"unknown rule {rule}"


def identifiers(tree, side):
    return v4.identifiers(tree)


def link_errors(new_tree):
    return v4.link_errors(new_tree)


def mentions(new_tree):
    return []
