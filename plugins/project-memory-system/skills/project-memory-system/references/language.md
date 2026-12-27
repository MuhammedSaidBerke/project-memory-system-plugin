# Language

Part of the project-memory-system skill (SKILL.md). Read it when SKILL.md points here; section numbers are the same as in SKILL.md.

## 17. Language

One setting, `_settings.md` → `language` (`en`, `tr`, …), decides the language of the memory. Default `en`; asked at setup. `upgrade` keeps the language a project has (v3 memories become `tr`). Commands work in every language whatever the setting (§0), and replies in the conversation follow the user's language.

| | always English | follows `language` |
|---|---|---|
| fixed file and folder names, file titles, section headings | ✓ | |
| setting keys and values, log field labels, table headers, ledger statuses, commit messages | ✓ | |
| text of decisions, questions, status, topic pages, log entries, summaries Claude writes | | ✓ |
| markers inside lines (§5) | | ✓ |
| topic and plan names (§3) | | ✓ |
| the user's words, quotes, error messages, source titles | as they came (rule 8) | |

With `language: en`, Claude writes memory in English even when the conversation is in Turkish; the user's words stay verbatim in quotes. A project worked on in Turkish is best kept at `tr`.

**`language <code>`** (`tr` ↔ `en`) is a separate command from `upgrade`: `upgrade` moves a project to a new skill version and never touches the language; `language` changes only the language, on a project that is already on the latest layout. It has its own program, `scripts/language.py`, which uses the same proof engine as `upgrade.py`. It changes the `language` line, the markers in existing lines (§5, in their fixed positions; not inside quotes, backticks or code) and, from a `names.json` the user approves line by line (`{"dagitim": "distribution"}`; source card keys never change), the topic and plan names with every reference:
```
python <skill>/scripts/language.py plan --old <copy>/memory --out <work>/memory --map <work>/language-map.json --language tr|en [--names names.json] --date YYYY-MM-DD
```
A language change works on the same `memory/` folder, so its steps differ from `upgrade`:
1. **Before:** the project is on the latest layout (`language.py status`); with `store: git` there are no uncommitted memory changes and a commit `memory: before language` exists; with multiple accounts this session holds the lock throughout.
2. **Plan on a copy:** fetch the whole root into a working folder, keep that copy untouched, run `language.py plan`, show the summary (counts per rule, every rename) and get approval. The plan writes nothing to the project.
3. **Apply.** Claude Code: on a branch `memory-language`, replace the files of `memory/` with the planned ones (`git mv` for renamed topics), then continue with step 4; merge only after approval. Chat: write only the files that change, in place, with the recipe of §6 (the `mtimeMs` of the fetch, `references/surfaces.md`). The chat bridge cannot delete, so a chat applies **topic renames only with the user's delete permission**; without it, plan without `--names` (markers only) and leave the renames for a Claude Code session.
4. **Verify on disk:** fetch the whole `memory/` folder again and run `language.py verify --old <kept copy> --new <fetched> --map <map>`. It must print OK. If it does not, write the kept copy's files back (chat) or drop the branch (Claude Code), and tell the user.
5. **Record:** only after OK, run `language.py record --old <kept copy> --new <fetched> --map <map> --out <new folder> [--note <file>]` (4.1.3; the note file holds the surface line). It verifies once more and writes two files into the folder: the map as `archive/language-YYYY-MM-DD.json` and the log with the entry `## [YYYY-MM-DD] language | <from> → <to>` at its end. Copy both into the memory and compare them; do not write the entry by hand, `rollback` would not find its way back; commit `memory: language <to>`; push if `remote` is set. `language.py rollback` with this map takes the entry off again and rebuilds the previous files, as long as no close has written since. The text of existing lines is never translated: translating is rewriting, and rewriting loses information (rule 2). Only the markers and names change, so `tr → en → tr` gives back exactly the same files (tested in CI). For languages other than `tr` and `en`, only the setting changes; markers stay `en`.
