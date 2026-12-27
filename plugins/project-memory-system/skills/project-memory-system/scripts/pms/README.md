# pms — save program, checker, upgrade engine, layouts and migration steps

`upgrade.py` is the only way a project's memory changes layout, and `language.py` the only way it changes language. The two commands are separate; they share the proof engine. This folder is
built so that every future MAJOR version (5.0.0, 6.0.0, …) is one more small step, while the
part that guarantees "nothing is lost" is written once and tested on every change.

```
scripts/
  memory.py                   every memory write: check, ids, name, save, verify, lock
  upgrade.py                  `upgrade` command: new skill version only (status, plan, verify, rollback)
  language.py                 `language` command: tr <-> en only (status, plan, verify, record, rollback)
  pms/cli.py                  the entry of the three programs: UTF-8 output, refusal or crash with a RESULT line
  pms/checker.py              the single checker: rules over the whole memory (I1–I12, T1–T9)
  pms/paths.py                what is memory, and which paths and names may be written
  pms/settings.py             reads _settings.md: values, unknown keys, the multi-account switch
  pms/version.py              SemVer order (the same table as scripts/validate.py)
  pms/save.py                 save operations, stamps, lock check, the confirmation list
  pms/transcript.py           session record reader (what the user said, verbatim; what counts as a source)
  pms/engine.py               generic: maps, forward/reverse, proofs, chains, rollback
  pms/record.py               the map in the archive and the log entry of an upgrade or a language change
  pms/syntax.py               line syntax shared by all layouts (quotes, code, path references)
  pms/layouts/v3.py           what a v3 root looks like (hafiza/, Turkish names)
  pms/layouts/v4_b2.py        what a v4-b2 root looks like (memory/, markers per language); frozen
  pms/migrations/__init__.py  the registry: UPGRADE chain, LANGUAGE tool per layout
  pms/migrations/m004_v3_to_v4.py   step v3 -> v4-b2
  pms/migrations/language_v4.py     tr <-> en inside v4
```

## What the engine proves for every step

1. **Reversal:** the map applied backwards to the new files gives the old files byte for byte.
2. **Allowed rules:** every recorded change is re-checked by the step's own `check_segment` /
   `check_file`; a change that is not exactly what its rule produces fails, even if the file and
   the map agree.
3. **Forward:** the map applied to the old files gives the new files exactly; no extra or missing files.
4. **Ids and links:** the set of identifier numbers is unchanged, no link outside the archive is broken.

For a chain, every step is proved on its own, the final result must equal the files on disk,
and the whole chain must roll back to the starting root.

## Layout ids (D-054)

A layout is numbered apart from the skill version: `v3`, `v4-b2`, `v4-b3`, …, `v4`, `v5`. A beta
that changes the memory files brings a new layout (`pms/layouts/v4_b3.py`, `ID = "v4-b3"`) and a
step to it (`v4-b2` → `v4-b3`); a beta that does not change them brings neither. A v4+ root names
its layout in `_settings.md` → `layout`; a v4 root without the line is `v4-b2`. When several layout
modules accept a root (an older module does not read the line), `layouts.detect` takes the declared
one; a declared layout no module knows is an error. `layouts.CURRENT` is the layout this skill
writes and must equal `migrations.latest()` (tested). Beta → stable with the same layout: no file
step, only the channel (`skill` line).

## Adding a new layout (a beta that changes the files, or a MAJOR version; example: 5.0.0)

1. **Layout.** Add `pms/layouts/v5.py` with its fixed names and a `detect(tree)` that is true only
   for v5 roots (normally `skill_version` major 5, or its `layout` line). Register it in
   `pms/layouts/__init__.py` and point `CURRENT` at it.
   `layouts.detect` must keep matching exactly one layout per root (tested).
2. **Step.** Add `pms/migrations/m005_v4_to_v5.py` with the interface listed in
   `migrations.REQUIRED`: `ID, FROM="v4-b2", TO="v5", KIND, OPTIONS, detect, build, context,
   check_file, check_segment, identifiers, link_errors, mentions`. `build` returns the new tree
   and a step map; `check_segment` must re-derive every change from its rule, never trust the map.
   Use only rules that can be reversed exactly; content is never translated or reworded.
3. **Registry.** Append the step to `migrations.UPGRADE`. A v3 project then runs v3 → v4 → v5.
   If v5 keeps the language feature, add `migrations.LANGUAGE["v5"]`.
4. **Fixtures.** Add at least one v4 fixture project to `tests/fixtures/` with hard cases (quotes,
   code blocks, tables, BOM, CRLF, every marker in both languages). The contract test fails if a
   step's starting layout has no fixture.
5. **Tests.** Add round-trip tests for the new step (`tests/fake_v5.py` shows the shape) and
   tampering tests. CI runs everything on every push and pull request.
6. **Skill text.** Describe the new layout and rules in the skill's `SKILL.md` §14.

## Frozen once used (D-055)

A layout module and a step module describe files that exist in projects. From the moment **any**
project (test projects included) uses a layout or runs a step, it **never changes**: a bug is fixed
with a new layout and step (for example `m006_fix_v5.py`), so every map ever written can still be
verified and rolled back. A layout or step no project has used may still be fixed in its beta.
In the pull request after the first use, add the file to `frozen_paths` in
`.github/release-config.json`; CI reads the frozen list from the base branch, so that pull request
passes and every later change to the file fails. Nothing is ever removed from the list.
Frozen now: `layouts/v3.py`, `layouts/v4_b2.py` (pms-test). `m004_v3_to_v4.py` freezes when the
first project is upgraded with it. The engine may change only if all tests,
including every old fixture, still pass.

## The save program (`memory.py`)

Claude decides **what** to write; `memory.py save` does **how**, for every write of a v4 memory
(close, checkpoint, emergency save, ledger, settings). A plan is a list of exact operations
(`append`, `insert`, `replace`, `move`, `split`, `create`, `write`, `cell`, `setting`, `delete`);
every matched text must occur exactly once. The program then runs the single checker on the
**whole** memory before and after:

- whole-memory rules I1–I12 (ids, evidence ↔ log ↔ decision, summaries, short X lines, links,
  upgrade evidence re-read with its own reader, git conflict markers, setting values);
- rules for one write T1–T9 (no unplanned loss, every new quote has a source in the session
  record, the user's words really are the user's, new numbers never reuse old ones, id lines
  never just vanish and keep their form, the archive is append-only, evidence rests on words the
  program can check);
- multi-account: a chat writes only while its own ledger row is open (setup opens it).

A problem the memory already had is shown but does not block; a problem this write would cause
does, and then nothing is written. The output folder holds only the changed files and
`manifest.json`; after they are written back and fetched again, `memory.py verify` compares
SHA-256 byte for byte. Tests: `tests/test_checker.py` (the 29 prototype scenarios) and
`tests/test_memory.py` (every operation, refusals, command line).
