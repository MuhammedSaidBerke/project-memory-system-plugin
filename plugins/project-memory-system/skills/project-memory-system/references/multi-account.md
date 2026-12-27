# Multiple accounts

Part of the project-memory-system skill (SKILL.md). Read it when SKILL.md points here; section numbers are the same as in SKILL.md.

## 19. Multiple accounts (`accounts: multi`)

The same project's memory is used from more than one Claude account (e.g. A and B). Accounts are only doors: the Project instructions and chats stay in the account, and everything that belongs to the project lives in the `<root>` folder on the computer. This section applies only to projects with `_settings.md` → `accounts: multi`.

### 19.1 Account label

- The label is read from the `account: <X>` line in the Project instructions (v3 instructions say `hesap: <X>`; it means the same). X must be in `_settings.md` → `account_labels`; otherwise ask the user. A line pasted with the template's angle brackets still in it (`account: <A>`) is read as `A` (4.2.0); `account: <A | B>` names no account: ask.
- If the instructions have no account line, ask for the label once and suggest adding it to the instructions (Claude cannot change them). Nothing is written to memory while the label is unknown.
- In Claude Code no label is looked for; the surface is written as `Claude Code`.
- No e-mail address, account name or other personal data is written to any file; only the label.
- The master text of the Project instructions lives in `<root>_instructions.md`. A new account is set up from it: Claude gives the text with that account's label already on the `account:` line and says which account it is pasted into; the user changes nothing by hand (4.2.0: a copy with another account's label, pasted unchanged, would be caught by nothing). A master text of an older version keeps its `account: <A | B>` placeholder; it is filled in the same way.

### 19.2 Session lock (`<root>.lock`)

Only one session at a time may write a project's memory. The lock enforces this from the start of the session to its end.

- **Format:** one line. Held: `account: B · surface: chat · session: 0.012 · started: 2026-10-25T14:32+03:00`. Free: `free · released by: B · 2026-10-25T17:05+03:00`. The time is the local time with its offset (4.2.0): give `started: -` to `take` and end the free line with `· -` for `release`; the program writes the time from `_settings.md` → `time_zone` (`memory.py now <root>` prints it) and prints the line. If this computer has no data for that zone, the program uses the computer's own offset and says so in a `note:` line: tell the user once. A time that is given is kept, and a line without an offset (written before 4.2.0) is read the same way. The file is not in git (`.gitignore`: `<root>.lock*`) and, holding no memory content, is written without the recipe (§6); it is still read back after writing. A v3 `.kilit` line (`hesap: … · yüzey: … · sohbet: … · başladı: …`, `serbest · bıraktı: …`) is read the same way.
- **The file is not deleted.** Deleting through the computer bridge needs a separate permission; so the lock is released by writing a `free` line. If the file does not exist, the lock is free.
- **Take:** at start, before any memory write (§19.3), with `memory.py lock take <root> --line "<held line>" --out <new folder>` (Claude Code: `--in-place`); it refuses a lock held by another session unless the user approved a takeover (`--takeover`). If the lock is free (`free` or no file), write the held line and read it back immediately, in a call of its own, and wait for its result: nothing else is written, not even the ledger row, until the line read back is this session's; if it is not (another session took it at the same moment), the lock was not taken.
- **Claude Code lines have an id** (4.1.3): give the line with `session: -`; `take` writes `session: cc-<8 hex digits>` in its place and prints the line. **From then on use the printed line, whole,** in `session` of every plan and in `--holder`. Two sessions that start in the same minute are told apart by it. A lock line with `session: -` from an earlier version goes on working until it is released.
- **`--in-place` takes the lock for one process only** (4.1.3): it creates `<root>.lock.claim` for a moment. If `take` says that this file is left over, ask the user whether another session is just starting. Removing it and taking a lock over are **two approvals**: with the first one run `take … --clear-claim`, which removes the file only and takes the lock only if it is free; if it then says `HELD`, the lock is another session's, and the question above ("Shall I take over?") is asked separately before `--takeover`. `--takeover` does not remove the file, and the two options are not given together. Right before its first file, an `--in-place` save reads the lock from disk once more and writes nothing if it is no longer this session's.
- **Lock held by another session:** this session is read-only. No memory file is written and no session number is reserved.
  - If the lock is newer than 2 hours: "In this project, session <session> in account <account> is open (<started>). Close it there, or tell me if that session has ended."
  - If older than 2 hours: "Session <session> in account <account> has been open for more than 2 hours; it was probably abandoned. Shall I take over?"
  - In both cases the lock is taken over **only if the user explicitly approves**. Time never removes a lock by itself. On takeover: that session's ledger row becomes `abandoned`, the half-finished close check of §7.3 runs, and the lock is written for this session.
- **Whose lock** (4.1.2): a lock is this session's only when the line given (`session` in a plan, `--line` of `take`, `--holder` of `release`) is the lock line itself, whole or up to ` · started:`; a part of it (only the account label) is not enough, and a `free` line belongs to nobody. Give the **whole line with its start time**: without its id, the line of a Claude Code session is told apart only by the time.
- **Where a lock may be taken** (4.1.2): `take` refuses a root of another layout, of another skill and of a newer `skill_version`. An empty root is free (setup takes the lock first); the file is `.lock` there, `.kilit` only in a v3 root.
- **Release:** the last step of a close and of an emergency save; write the `free` line with `memory.py lock release <root> --holder "<this session's whole line>" --line "<free line>"`, which leaves a lock that is not this session's untouched. Right before releasing, read `.lock` from disk again; if the line is not this session's, **do not touch it** (another session's lock is never set free). A checkpoint does not release the lock. If a close stops halfway, the lock stays; the next start asks as above.
- **Own ledger row:** a chat writes the memory only while its own ledger row is `open`. The session start may write the ledger alone (mark an abandoned row, append its own row); every other save needs the open row, and `memory.py` refuses it otherwise (Claude Code has no row). A chat that finds it has no row (for example a setup chat of 4.0.0-beta.2) stops before writing, tells the user, and with their approval opens its row first.
- **Retired session:** a session whose ledger row is `abandoned`, `closed` or `emergency` is **permanently read-only** from then on: it cannot take the lock or write any memory file. If the user goes back to it and types "close" or "resume", say so and suggest opening a new chat.
- **Claude Code** also takes the lock (`account: - · surface: Claude Code · session: - · started: -`, which becomes `session: cc-…` with the time) but does not open a ledger row. Claude Code looks for no account label: `take` writes `account: -` on a Claude Code line whatever it was given (4.2.0). The lines of earlier versions (`account: Claude Code`, `session: -`) go on working until they are released.
- The lock protects the computer that holds the `<root>` folder. The GitHub mirror is read-only; it is never written directly.

### 19.3 Session start

After `_settings.md` is read in §7.2, in order:

1. **Account label** (§19.1).
2. **Version check** (§13.2). An account whose skill is older than the project's `skill_version` is read-only.
3. **Health check, then remote:** run `memory.py start <root>` (SKILL.md §7.3) now, before the lock: once this session holds the lock, `start` reports it as another session's. In Claude Code it runs `git fetch` and says whether the branch is behind. **Remote:** if `remote` is set and commands can run, `git fetch` and `git status -sb`. If the local repository is behind, suggest `git pull` before writing. No automatic merge. Without a shell, compare the refs as in §2. If `git fetch` asks for a login or cannot reach the remote (the chat's shell on the computer usually has no GitHub login), do not set one up: compare the local refs (`git rev-parse HEAD origin/<branch>`) and say that the remote itself was not checked.
4. **Session lock** (§19.2), after `start` (4.2.0: `memory.py open` prints the lock line and the plan of the ledger row). The lock comes first: no session number is reserved and no name is suggested or shown before the lock is held; a session that cannot take the lock gets no name.
5. **Ledger check:** if the lock is free and the ledger has an `open` row, that session was left without a close: "<name> (<account>) was left without a close." If the user approves, the row becomes `abandoned`. An `emergency` row with a mark in `status.md`: §10.
6. **Session name:** only now, with the lock held and read back (§19.2), suggest a name by §19.4 (`memory.py name <root>`) and open a row with status `open` in the ledger (an `append` save, §6; a save that only touches the ledger — this row, an abandoned row's cells — is run without `--transcript`, `--reconstructed` or `--no-transcript`: it holds no quote, on every surface). Then read the ledger again; if the same number appears twice, take the next number and correct the name.
7. **First answer:** the form of §7.5, with the account and this session's name.

**Computer not linked:** steps 1 and 2 are done. Reading uses the GitHub mirror if available (claude.ai GitHub integration), and its date is stated; otherwise the memory cannot be read. No lock, ledger or name; tell the user "I am in read-only mode and will not write to memory in this session." At the end of the session give the emergency save text of §10.

### 19.4 Session ledger and session name (`archive/sessions.md`)

Claude cannot see the sidebar or the names of other chats. The ledger is the only source of the session order; since both accounts read the same ledger, numbers advance without gaps.

- **Name format:** `_settings.md` → `session_name` (default `0.NNN (Topic N)`).
- **Number** (`0.NNN`): the largest number in the ledger + 0.001, three decimals (0.009 → 0.010, 0.999 → 1.000). It increases with every new chat, whatever the topic.
- **Topic and topic counter:** take the last row's topic verbatim and raise its trailing number by one ("Literature Search 8" → "Literature Search 9"). If the last topic has no trailing number, 2 is added ("Literature Search" → "Literature Search 2"). Claude does not invent topic names or change the topic by itself; the topic is written in the words the user gave.
- **A name the user gives:** if the first message has `name: <name>` (e.g. `resume, name: 0.012 (Project Test 1)`; v3 wrote `ad:`), use it verbatim; later suggestions continue from that topic. If the given number is not larger than the ledger's largest, warn and suggest the next number. If the user gives a new name after the row was opened, correct the row (recipe §6).
- **Rows** are never deleted or reordered; only the `Closed` and `Status` columns are updated (and the topic, when the user renames the chat). Status: `open | closed | emergency | abandoned`.
- If the user says they named the chat differently in the sidebar, the ledger row is corrected (recipe §6, note in the log).
- The ledger is for claude.ai chats only; Claude Code sessions do not open rows.
- At first setup, past chat names come from the user (or only the last name). Claude does not guess old names. The setup chat opens its own row (§15).

**Template:**
```
# <Project> — Session ledger
<!-- updated: YYYY-MM-DD setup -->
Rows are never deleted. Only the Closed and Status columns change (and Topic when the user renames a chat).
Status: open | closed | emergency | abandoned

| No | Topic | Account | Opened | Closed | Status |
|---|---|---|---|---|---|
| 0.011 | Literature Search 8 | A | 2026-10-24 | 2026-10-24 | closed |
```

### 19.5 Additions at close and emergency save

- **First (required, twice):** `.lock`, `archive/sessions.md` and the core files are **read from disk again**; versions read earlier in the chat are not trusted. The check is done twice: before preparing the confirmation list, and after the user approves, right before the first write. If the lock does not hold this session's line, or the ledger has no `open` row for this session or shows it as retired (§19.2): nothing is written, the confirmation list is void, the user is told what was seen on disk, and the session becomes read-only. The same applies to checkpoint and emergency save.
- **Confirmation list** gets these lines: `• sessions.md: <no> → closed`, if needed `• _settings.md: skill_version <old> → <new>`, and any `• extra rules: + …`.
- **Log heading** includes the account and session name (§15). `status.md` → Last close gets the account and session number.
- **git:** commit; push if `remote` is set. If the chat cannot run commands, give the ready commands of §9.8; no commit task is added to `status.md`.
- **Lock** is released last (§19.2).
- **End of the close message:**
  ```
  Next name (preview): <name>
  Resume: <topic>
  ```
  The preview reserves no number; the real number is reserved at the next start.

### 19.6 What stays per account

Claude's general memory, chat history, "search past chats" and the Project instructions are separate in every account. They are not synced and do not need to be: everything that belongs to the project is in `<root>`. General memory is carried to a new account once, only if the user asks.

### 19.7 The lock line and the ledger: a contract (4.2.0)

From 4.2.0 on the two forms do not change: every version reads what every other writes, so the accounts of one project may run different versions for a while.
- **Lock line:** held `account: <label> · surface: <surface> · session: <number or cc-id> · started: <time>`; free `free · released by: <label> · <time>`. A v3 `.kilit` line with its Turkish names is read the same way.
- **Ledger:** one table, `| No | Topic | Account | Opened | Closed | Status |`; a session start appends a row with these six cells; Status is `open`, `closed`, `emergency` or `abandoned`.
- **A new field or column goes only at the end:** a field after `started`, a column after `Status`. A reader leaves out the fields at the end of a lock line that it does not know, and finds Status by its header, so a column at the end is left out (4.2.0).
- **No new field and no new column in a `v4-b2` root, also after the next major version:** a new field or column goes only into the roots of a new layout, at the end, and a reader leaves out what it does not know. 4.1.3 does not do the above (tested): with a field at the end of the lock line it no longer knows its own lock when the whole line is given (the plan's `session`, `--holder`), so it neither saves nor releases; with a column at the end of the ledger it reads that column as Status and refuses every save that writes the ledger. While any account may still run 4.1.3, a new field or column would lock it out.
- The tests that hold both directions are in the skill repository's `tests/test_420.py` (K65).
