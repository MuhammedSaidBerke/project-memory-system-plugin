# Setup and templates

Part of the project-memory-system skill (SKILL.md). Read it when SKILL.md points here; section numbers are the same as in SKILL.md.

## 15. Setup and templates

**setup:**
1. Ask every setting of the `_settings.md` template, each with its default, in the user's language; nothing is filled in silently. Ask at least: project name and a one-sentence `description`; content `language` (default `en`; suggest the user's language); `profiles` (`general` always, plus `software`, `academic`); `time_zone` (suggest the one the user is in); `confirm_list` (4.2.0: `full`, every changed line, or `brief`, one line a file and the words under every new decision; default `full`); `secret_scan` (4.2.0: `warn`, the program names exact key forms in what a save adds, or `off`; default `warn`); `ask_decisions` (4.2.0: `now`, Claude asks at once when it is unclear whether something is a decision, or `at-save`, it asks in the next save's confirmation list; default `now`; SKILL.md §8); store (`project` or `git`). For `git`: the full path of the repository folder on the computer, the root folder name (default `memory/`), whether a Project copy is wanted (default yes), `health_command`. The topic list is not asked; a profile may suggest `core_topics`. Ask the "at setup" items of the chosen profiles in §16.
   - **Multiple accounts:** "Will you use this project with more than one Claude account?" If yes: `accounts: multi`, `store: git` is required (`project` is not offered), account labels are asked (default `A, B`), `project_copy: no`.
   - **The setup chat is the first chat** (multiple accounts): the ledger is empty, so ask this chat's topic (§19.4) and give its name `0.001 (<topic> 1)` unless the user gives one. Take the lock first, then create `archive/sessions.md` with this chat's row `open` in the setup save itself; `memory.py` refuses a multi-account setup without it.
   - **Setup from Claude Code** (multiple accounts): Claude Code opens no ledger row, so `archive/sessions.md` is created with its empty table and the program accepts it; the first chat opens the first row and asks its topic. The lock is taken first here too.
   - **Before the first save** show every setting in one list (the user's answers and the defaults they accepted) and get a yes.
   - **Memory backup:** "Shall we back up the memory to a private GitHub repository?" (only `store: git`). If yes, ask the repository name and write it to `remote`; if no, `remote: none`. Say it in one sentence (4.2.0): the memory holds the user's words verbatim, so a repository that is or becomes public publishes them, and a permanent deletion (§1.1) leaves the words in the git history and on the remote. Not forced; audit reminds occasionally (§11).
2. Never overwrite existing files. Create from the templates: `_settings.md`, `status.md`, `decisions.md`, `tried.md`, `_index.md`, `archive/log-001.md`, `archive/evidence-001.md`. All are stamped; the setup itself is the first save (`memory.py save` with `create` operations, record `T-0001`).
3. With `store: git` also:
   - if the repository folder does not exist, create it (with a linked computer the first file write creates it; otherwise ask the user). If it is not a git repository and setup runs from chat, make `git init` + the first commit the first item of `status.md` → Next steps; Claude Code does it at its first start (chat cannot run git);
   - add the block below to `CLAUDE.md` at the repository root (merge if the file exists);
   - add `<root>** text eol=lf` to `.gitattributes`;
   - turn off Claude Code auto memory for this repository (`.claude/settings.json` → `{"autoMemoryEnabled": false}`); from chat make this a step for the first Claude Code session (the bridge cannot write `.claude/`). If it is not turned off, the CLAUDE.md rule "durable facts go to memory/" is enough;
   - with `project_copy: yes`, write the core copy and an empty `claude/inbox.md` to the Project;
   - with `accounts: multi`, create `archive/sessions.md` (§19.4) and `_instructions.md`, and add `<root>.lock*` to `.gitignore` (the lock of a new root is always `.lock`);
   - make the helper folder (4.2.0): `memory.py local <root> --in-place` (chat: `--out <new folder>`, then write `.local/.gitignore` back like any file). What one machine keeps for itself goes there (notes, a reconstructed record); it is not memory and is never read as memory, and its own `.gitignore` keeps it out of git, so the repository's `.gitignore` gets no line for it;
   - suggest the first commit: `memory: setup`.
4. Give the user the **text to paste into the Project instructions** (Claude cannot change Project instructions). With multiple accounts, one ready text for every label in `_settings.md` → `account_labels`, each with its own label already on the `account:` line (`account: A`, `account: B`), and say which account each one is pasted into; the user changes nothing by hand. A text pasted unchanged into the wrong account would be caught by nothing.

Templates are written with English structure; text the user reads (instructions, the explanatory lines) is given in the project's `language`, with paths, keys and commands verbatim.

**_settings.md**
```
# <Project> — Settings
<!-- updated: YYYY-MM-DD setup -->
- skill: project-memory-system
- skill_version: 4.2.0
- layout: v4-b2
- description: <one sentence>
- language: en
- profiles: general[, software][, academic]
- store: git | project
- root: memory/                        (store: git)
- repo: <full path on the computer>    (store: git)
- project_copy: yes | no               (store: git; no with multiple accounts)
- accounts: single | multi
- account_labels: A, B                 (accounts: multi)
- session_name: 0.NNN (Topic N)        (accounts: multi)
- time_zone: <IANA name, e.g. Europe/Istanbul | none>
- remote: <github-user/repo> | none    (store: git)
- backup_reminder: yes | no
- health_command: <short command | none>
- core_topics: <topic, topic | none>
- naming: <e.g. code and file names English, memory in Turkish>
- limits: default
- auditor: opus, high               (model and effort of the close auditor, §9)
- confirm_list: full | brief
- secret_scan: warn | off
- ask_decisions: now | at-save
- extra rules:
  - <one-line rules for this project>
```

**Settings: what each one is and how it changes** (4.2.0, Y4). The `settings` command reads `_settings.md` and shows this table with the project's own values, in the user's language. A change the user asks for goes into the next save as a `setting` op and stands in its confirmation list; nothing is written at the moment it is asked.

| Setting | Values | How it changes |
|---|---|---|
| `description`, `naming`, `core_topics` | free text; topics or `none` | free: a `setting` op |
| `profiles` | `general`, plus `software`, `academic` | free; `academic` adds its rules (§16) |
| `time_zone` | IANA name, or `none` | free |
| `backup_reminder` | `yes`, `no` | free |
| `limits` | `<file or folder> <n> KB, …`, or `default` | free (§3) |
| `auditor` | `<model>, <effort>` | free (`references/close.md` §9.5) |
| `confirm_list` | `full`, `brief` | free |
| `secret_scan` | `warn`, `off` | free (rule 9) |
| `ask_decisions` | `now`, `at-save` | free (SKILL.md §8); for one session only, the user says so in that session and nothing is written |
| `session_name` | a form like `0.NNN (Topic N)` | free (multiple accounts) |
| `bib`, `results_log` | a path | free (`academic`) |
| extra rules | one line each | free; a new one is asked in the confirmation list (rule 11) |
| `remote` | `<github-user/repo>`, `none` | the line, and the repository's git remote on the computer (`git remote set-url`) |
| `health_command` | a short command, `none` | the line; the new command is approved again in each clone before it runs (§7.3) |
| `account_labels` | `A, B` … | the line, and each account's Project instructions with its label (setup step 4) |
| `project_copy` | `yes`, `no` | the line; then the Project copy is written, or no longer refreshed |
| `language` | a language code | its own command: `language <code>` (§17) |
| `accounts` | `single`, `multi` | no command in 4.2.0: not changed. An `accounts` line the program cannot read is repaired by a save of its own (`references/close.md` §6.4) |
| `store`, `root`, `repo` | `project`, `git`; a folder; a path | no command in 4.2.0: not changed (the memory would have to move) |
| `layout` | the layout's id | never by hand: only `upgrade` writes it (§14) |
| `skill_version` | a version | never by hand: a close raises it (§13.2) |
| `skill` | the skill's name | never by hand: the channel step or `upgrade` (§14) |

**status.md:** `# <Project> — Status` · stamp · `**Last close:** YYYY-MM-DD — <topic> (<surface>[, account <X>, <session no>]) · T-NNNN` · `## Where we are` (3–6 lines: the state of the work; decisions only by id, no session ledger state, rule 4) · `## Unfinished work` (file/system, how much is done, last error message verbatim) · `## Next steps` (3–5, `- [ ]`) · `## Open questions` (`### <topic>` groups, `Q-`) · `## ⚠ Watch out` (at most ~8, details `→ decisions.md`)

**decisions.md:** `# <Project> — Decisions` · stamp · `## Decisions` (`### <topic>` groups) · `## Working rules and pitfalls`

**tried.md:** `# <Project> — Tried` · stamp · `## Tried, did not work` (one line per `X-`, §5)

**archive/evidence-00N.md:** `# <Project> — Evidence N` · stamp · one explanatory line · records `## <id>` (§5), appended; at 40 KB the next number.

**_index.md:** `# <Project> — Index` · stamp · `## Topics` (`- topics/<topic>.md — <scope> · open: <when>`; subtopics are listed in the top page, not here) · `## Plans and archive` · `## Old location → new location`

**topics/<topic>.md:** `# <Topic>` · stamp · (in a subpage `Parent topic: → <its parent page>`, `topics/<topic>.md` for a page one level down) · `## Summary` · `## Subtopics` (if any) · topic headings · `## Decisions (detail)` · `## Tried, did not work (detail)` · `## Open questions (detail)` · `Related: …`

**archive/log-00N.md:** title `# <Project> — Log N (archive)` · stamp · one explanatory line. Entries are appended and can be listed with `grep "^## \["`:
```
## [YYYY-MM-DD] close | <topic> #tag · T-NNNN
**Surface:** chat | Claude Code · **Account:** <X> · **Session:** <name> · **Commit:** <short hash | ->   (Account and Session only with accounts: multi)
**Summary:** 1–2 sentences
**Done:**
**Decisions:** (new ids; replaced decisions' old text verbatim and why)
**Rejected and why:**
**Trials and results:** (measured values verbatim)
**Topic tree:** (topics opened, splits)
**Changed files:** (code: path + commit)
**Previous status:** (the earlier text of the changed parts of status.md; with store: git, "in git history" is enough)
**Last ids:** D-### X-### Q-### (E-### if any)
**Watch out:** (what the checker or the auditor raised and was not settled; shown at the next start)
```

**claude/inbox.md** (`store: git`): `# Inbox` · stamp · `Notes written while the computer was not linked; processed in the next linked session.` · `<!-- new notes below this line -->` · entries `## [YYYY-MM-DD] <topic>` + items.

**CLAUDE.md block** (`store: git`, repository root):
```
## Project memory (project-memory-system)
The `memory/` folder in this repository is the project's shared memory; claude.ai chats use the same files. The rules are in the skill named in `memory/_settings.md` → `skill`; load that skill. These instructions apply to this repository only. (Template 4.2.0.)
- At session start, check that the working directory is this repository's root; if not, warn the user.
- Run the skill's `scripts/memory.py start memory` before the lock is taken (its first line says whether this session may write), and `git log --oneline -8`. If `memory/` has uncommitted changes, show the diff; if approved, commit them separately from code with the message "memory: update from chat". If behind the remote, suggest `git pull` first.
- Find the work's topic in `memory/_index.md` and open the relevant page.
- Before suggesting a method, check the "Tried, did not work" (X-###) list in `memory/tried.md`.
- Every memory write goes through the skill's `scripts/memory.py save` with `--in-place`, which reads every file back (no separate `verify`). Write durable project facts to `memory/`, not to auto memory. Apply the skill on "resume", "close", "checkpoint" and "emergency save". With `accounts: multi`, take the session lock after `start` (surface `Claude Code`; `memory.py open memory --claude-code` prints the line, and its `cc-` id is used from then on) and write `free` at close; do not open a session ledger row. If the context is compacted, suggest a checkpoint. Put the relevant ids in commit messages.
- The `@` lines below load the core: do not read it again at session start; a save still reads every file from disk.
- Before the first save plan of a session and before every close, read the skill's `references/close.md` (4.2.0; a skill without that file, older than 4.2.0, skips this line); an emergency save needs no other file.

@memory/_settings.md
@memory/status.md
@memory/decisions.md
@memory/tried.md
@memory/_index.md
```

**Project instructions — `store: project`:**
```
PROJECT MEMORY (store: project; template 4.2.0): The skill for this Project is named in claude/_settings.md → skill line; read that line first and load that skill.
- At the start of every chat, apply the skill's "Session start": claude/_settings.md → status.md → decisions.md → tried.md → _index.md.
- Priority: decisions.md > other memory files > your own memory. Say so if you see a conflict.
- Before suggesting a method, check tried.md → "Tried, did not work" (X-###).
- Every memory write goes through the skill's programs (`memory.py save`; `upgrade.py` and `language.py` for their own steps): no memory file is written by hand, no refusal is worked around.
- A suggestion becomes a decision only when the user clearly approves it; anything unclear is an open question.
- At every close, and at a checkpoint that brings a new or changed decision, the confirmation list is shown whole and the save waits for the user's approval: nothing new is saved unseen.
- If the conversation was compacted, suggest a checkpoint at once.
- Commands: setup, resume, read mode, close, checkpoint, emergency save, report, audit, upgrade, language.
- Before the first save plan of a session and before every close, read the skill's `references/close.md` (4.2.0; a skill without that file, older than 4.2.0, skips this line); an emergency save needs no other file.
- Without the skill: delete nothing, read before writing, read back after writing.
```

**Project instructions — `store: git`:**
```
PROJECT MEMORY (store: git; template 4.2.0): The skill for this Project is named in <repo path>/memory/_settings.md → skill line (claude/_settings.md if the computer is not linked); read that line first and load that skill.
- The real memory is in the repository on the computer: <repo path>/memory/. The claude/ files in the Project are its read-only copy.
- At the start of every chat, apply the skill's "Session start". With a linked computer read the core from the repository; otherwise read the claude/ copy and say its date.
- While the computer is not linked, do not write to memory; append durable notes to claude/inbox.md.
- Priority: decisions.md > other memory files > your own memory. Before suggesting, check tried.md (X-###).
- Every memory write goes through the skill's programs (`memory.py save`; `upgrade.py` and `language.py` for their own steps): no memory file is written by hand, no refusal is worked around.
- A suggestion becomes a decision only when the user clearly approves it; anything unclear is an open question.
- At every close, and at a checkpoint that brings a new or changed decision, the confirmation list is shown whole and the save waits for the user's approval: nothing new is saved unseen.
- If the conversation was compacted, suggest a checkpoint at once.
- Commands: setup, resume, read mode, close, checkpoint, emergency save, report, audit, upgrade, language.
- Before the first save plan of a session and before every close, read the skill's `references/close.md` (4.2.0; a skill without that file, older than 4.2.0, skips this line); an emergency save needs no other file.
- Without the skill: delete nothing, read before writing, read back after writing.
```

**Project instructions — multiple accounts (`store: git`, `accounts: multi`):** Claude gives one copy per account with that account's label filled in (`A` in the example; setup step 4); the master text lives in `<root>_instructions.md`.
```
PROJECT MEMORY (store: git, multiple accounts; template 4.2.0)
account: A
- The skill for this Project is named in <repo path>/memory/_settings.md → skill line; read that line first and load that skill.
- The real memory is in the repository on the computer: <repo path>/memory/. This chat works with the account label above.
- At the start of every chat, apply the skill's "Session start" and "Multiple accounts" steps: account label, version check, session lock, session ledger, session name.
- If the computer is not linked, do not write to memory, only read; instead of a close, give the emergency save text in a code block.
- Priority: decisions.md > other memory files > your own memory. Before suggesting, check tried.md (X-###).
- Every memory write goes through the skill's programs (`memory.py save`; `upgrade.py` and `language.py` for their own steps): no memory file is written by hand, no refusal is worked around.
- A suggestion becomes a decision only when the user clearly approves it; anything unclear is an open question.
- At every close, and at a checkpoint that brings a new or changed decision, the confirmation list is shown whole and the save waits for the user's approval: nothing new is saved unseen.
- If the conversation was compacted, suggest a checkpoint at once.
- Commands: setup, resume, read mode, close, checkpoint, emergency save, report, audit, upgrade, language.
- Before the first save plan of a session and before every close, read the skill's `references/close.md` (4.2.0; a skill without that file, older than 4.2.0, skips this line); an emergency save needs no other file.
- Without the skill: delete nothing, read before writing, read back after writing.
```
