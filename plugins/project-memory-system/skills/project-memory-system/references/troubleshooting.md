# Troubleshooting

Part of the project-memory-system skill (SKILL.md). Read it when SKILL.md points here: a program refused, crashed, or printed a line the texts do not explain. Each item begins with the program's own line as it prints it; `<…>` stands for the part that changes.

## Saves that wrote nothing

- `RESULT: NOTHING CHANGED: no memory file was written.` after `NOT SAVED: nothing was written.`: the save was refused; the lines above it say why. Fix what they name (`references/close.md` §6.4) and run the dry run again. Never write the file another way (rule 2).
- `CRASHED: <error>`: not a refusal (exit code 3). The line after it tells what happened to the files: `RESULT: NOTHING CHANGED`, `RESULT: ROLLED BACK: the memory is as it was before this command.`, or `RESULT: PARTIAL: these memory files were written and stay written: <files>` (name them to the user and write nothing more; the lock stays). Then give the emergency save text (§10, §6.5).

## A session that may not write

- `start: read-only: the lock is held: <line> (another session's; it is taken over only if the user approves)`: if `<line>` is the line `lock take` printed for this session, the session goes on writing (§7.3); otherwise ask as §19.2 says.
- `this skill is older (v<skill>) than the project (v<project>): update the plugin`: read-only until this account's plugin is updated (§13.2).
- `this program writes layout <layout> memories only (found: <found>); run upgrade first`: an older layout needs `upgrade` (§14); a layout this skill does not know needs a plugin update (§13.4).
- `this project uses <skill>; <this skill> <what> in it (rule 12)`: the project belongs to another skill; use that one, or `upgrade` (§7.1).
- `another session is taking the lock, or one stopped halfway and left <file>.`: wait a moment and try again; if the file stays, ask the user (§19.2: removing it and taking a lock over are two approvals).
- `the lock is not this session's: <line> — nothing written`: the lock changed since the start; read it from disk and tell the user (§19.5).

## Refusals of a save

- `behind the remote: <branch> is <n commits> behind <upstream>: run git pull first`: pull, read the root again and run the plan again (`references/close.md` §6.2).
- `auditor report: a close needs its auditor: add --auditor-report FILE`: give the auditor's finished report, or `--no-auditor "<reason>"` when none could run (`references/close.md` §9.5).
- `T2-quote-without-source: <file>: <quote>`: the quote stands in no source. Ending in `(only in what Claude gave a tool, …)`, it is Claude's own text: quote a part of the real output, or ask the user to paste it; never build a text from parts to make it pass (`references/close.md` §6.1).
- `T4-user-quote-not-from-user: <file>: <quote>`: these words are not in the user's messages. Quote what the user typed; if a decision rests only on Claude's words, it is an open question (rule 13).
- `T8-evidence-without-user-words: <id>: <why>`: a new evidence record needs the user's answer in double quotes; a short answer is quoted whole (§5).
- `I13-page-in-no-list: <page>: <what is missing>`: the line says where to add the page's line (its parent's list or `_index.md`), or to make the page with `split`.
- `S1-archive-file-over-40-kb: <file>: write the new entry to <next> (create it, list it in the index)`: create the next log or evidence file with `create` and list it in `_index.md`.

## Notes that need no fix

- `time_zone <zone>: this computer has no time zone data for it; its own offset <offset> is used: check that it is the offset of <zone>`: right as long as the offset is the zone's; `pip install tzdata` ends the note.
- `<n> files differ; a file is gone from the list: fetch the whole root`: from `memory.py manifest --against`; fetch the whole root (`references/close.md` §6.2).
- `memory.py transcript --find` printing `none`: this surface keeps no session record; the close uses a reconstructed record (`references/close.md` §6.1).
