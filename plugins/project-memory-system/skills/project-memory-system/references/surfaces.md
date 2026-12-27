# Surfaces

Part of the project-memory-system skill (SKILL.md). Read it when SKILL.md points here; section numbers are the same as in SKILL.md.

## 2. Store and surfaces

**The words and the tools** (4.2.0). The skill names what a surface can do; the tools that do it are named here only, so a tool that is renamed changes this table and nothing else.

| The skill says | Tool today (claude.ai chat) |
|---|---|
| fetch (a file from the computer; not `git fetch`) | `device_stage_files`: returns each file's `mtimeMs`; at most 50 files a call |
| write back (a file to the computer) | `device_commit_files`: with `expectedMtimeMs`, the `mtimeMs` of the fetch, for a file that exists |
| the computer's shell | `device_bash` |
| ask for the folder | `device_request_folder_access` |
| the Project read, write and search | `project_read`, `project_write` (with `local_path`), `project_search` |

| Surface | Read | Write |
|---|---|---|
| Chat, `store: project` | `project_read` | recipe → `project_write` (with `local_path`) |
| Chat, `store: git`, computer linked | `device_stage_files` (or `device_bash` if present) | recipe → `device_commit_files` (with `expectedMtimeMs`) |
| Chat, `store: git`, no computer | Project copy (tell the user its stamp) | only append to `claude/inbox.md` |
| Claude Code, `store: git` | read the file directly | recipe → write the file → `git commit` |

- **One writer at a time.** Chat and Claude Code never close at the same time. Chat fetches the file again right before writing. If `device_commit_files` rejects because of mtime, fetch again, re-apply the change and retry.
- If the chat cannot run git (no `device_bash`), its changes stay uncommitted. Claude Code commits them at session start (§7). The chat can still check git state by staging `.git/HEAD`, `.git/refs/heads/<branch>`, `.git/refs/remotes/origin/<branch>` and `.git/logs/HEAD`: equal hashes mean nothing to push or pull; a memory file whose mtime is later than the last commit time in `logs/HEAD` is probably uncommitted.
- Claude Code cannot write Project documents. The Project copy is refreshed at the next chat start.
- Folder access is granted per chat: in every new chat, ask once for access to the repository folder.
- The chat bridge cannot write the repository's `.claude/` folder; settings there are made by Claude Code. The bridge cannot delete files without a separate permission; this skill never needs to delete (§1.1).
