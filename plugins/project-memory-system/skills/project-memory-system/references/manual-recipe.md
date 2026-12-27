# Manual recipe

Part of the project-memory-system skill (SKILL.md). Read it when SKILL.md points here; section numbers are the same as in SKILL.md.

### 6.5 Manual recipe (only without the program or without Python)

Only when `memory.py` is not in the skill's folder or no Python 3 can be started: tell the user, then use this recipe. **Not after a crash** (`CRASHED:`, exit code 3, a traceback) and not after a refusal: then no file is written by hand (SKILL.md §6.5). Without Python, step 3 is done with the Edit tool and the loss check of step 4 by comparing `before/` and `after/` line by line. The program's checks do not run then, so read the result back with special care.

1. **Fetch:** bring the current file into the working directory. `store: project`: the Project read (if the content came back inline, write it to a file verbatim; in this store the strongest guarantee is the read-back in step 7, which is why `store: git` is recommended for long and critical projects). Chat + `store: git`: fetch it (note the returned `mtimeMs`). Claude Code: the file is already local.
2. **Keep:** save an untouched copy as `before/<file>`.
3. **Apply:** make the change with Python: append, insert under a marker line, replace text that occurs exactly once, or move a section to another file. If the text to replace does not occur exactly once, stop and look again. Files are always written with `encoding="utf-8"` and `newline="\n"` and read with `utf-8-sig`. A Python script is not passed on the command line as a heredoc; it is written to a file first and then run. On Windows, memory files are never written with PowerShell `Set-Content`/`Out-File`. In Claude Code the Edit tool may also be used (it replaces text that occurs exactly once); steps 2 and 4 still apply. The `before/` and `after/` folders are created outside the repository, in a temporary folder.
4. **Loss check:** run the check below. Every line it prints must be one of the lines deliberately changed in this close (including rewritten link lines, §4). If there is an unplanned missing line, do not write; show it to the user. For a move target, only the lines **added** in this operation count, not the whole target; that is why the target's before and after are both given.
   ```python
   # usage: python loss_check.py before/X.md after/X.md [--target before/T.md after/T.md ...]
   # If the target was created in this operation, write - instead of its before file.
   import sys
   from collections import Counter
   STAMPS = ("<!-- updated:", "<!-- surum:")
   def lines(p):
       if p == "-":
           return []
       with open(p, encoding="utf-8-sig") as f:
           return [s.rstrip("\r\n") for s in f if s.strip() and not any(m in s for m in STAMPS)]
   before, after, *targets = sys.argv[1:]
   if targets and targets[0] == "--target":
       targets = targets[1:]
   if len(targets) % 2:
       sys.exit("--target takes pairs: before/T.md after/T.md")
   have = Counter(lines(after))
   for i in range(0, len(targets), 2):
       have += Counter(lines(targets[i + 1])) - Counter(lines(targets[i]))
   missing = [s for s, n in Counter(lines(before)).items() for _ in range(n - have[s]) if n > have[s]]
   print("\n".join(missing) if missing else "NOTHING MISSING")
   ```
   With `store: git`, additionally the deleted-line counts in `git diff --numstat -- <root>` must match the planned changes (the stamp line counts as 1 deleted line per file).
5. **Stamp:** replace line 2 with the new stamp.
6. **Write:** `store: project`: the Project write (`references/surfaces.md`). Chat + `store: git`: copy the file into a **new folder** for every write (`/mnt/user-data/outputs/<YYYYMMDD-HHMMSS>/<root>/…`) and write it back (for an existing file, with the `mtimeMs` from step 1). Overwriting the same output path and sending it again can send the file's old state. Claude Code: write the file directly.
7. **Read back:** fetch what was written and compare it byte for byte with the local `after/` file (line-ending differences ignored). Do not trust size or modification time; compare content. If it does not match, repeat step 6 once with a new output folder; if it still does not match, say plainly that it failed and do not say "done".

Before creating a new file, check whether a file with that name exists; if it does, read it and merge, never overwrite.
