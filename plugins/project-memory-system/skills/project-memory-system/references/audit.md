# Audit

Part of the project-memory-system skill (SKILL.md). Read it when SKILL.md points here; section numbers are the same as in SKILL.md.

## 11. Audit (report only; changes nothing by itself)

Offered once every 10 closes, or once when a core file passes its limit. The whole root is brought into the working directory; `memory.py audit <root>` (4.2.0) runs `check` and scans with code what code can find: files past 80% of their limit and the core total, files without a stamp, pages missing from the index or their parent page, a subpage that names another parent, headings past the split threshold (5 items or 3 KB, per page), `general.md` headings, the same line in two live files, `open` ledger rows older than 7 days, a lock held for more than 2 hours, pages deeper than 4 levels. It writes nothing. The rest of the list below is read and asked by Claude:
- file sizes and the core total; files without a stamp line;
- broken `→` links and heading anchors; pages not listed in the index or their parent page;
- ids defined twice, broken `replaces` chains, identical lines in more than one file;
- headings that passed the threshold and should split, headings piling up in `general.md`, pages far below the threshold;
- conflicting decisions, changeable facts older than 60 days (versions, prices, links, rules), open questions in `status.md` that look answered;
- with `store: git`: uncommitted memory changes and commits not pushed (`git push`).
- **A public repository** (4.2.0): if the memory is in a repository that is public, or `remote` names one, one sentence: the memory holds the user's words verbatim, the repository publishes them, and a permanent deletion stays in its git history. Claude cannot always see whether it is public: ask the user.
- **Memory backup:** if `remote: none` (or no line) and `backup_reminder` is not `no`, a one-sentence reminder: "This project's memory has no GitHub backup; do you want one?" Not insisted on; if the user says "do not remind me again", `backup_reminder: no` is written.
- With `accounts: multi`: a lock left behind, `open` ledger rows older than 7 days, `skill_version` against this skill's version, whether `_instructions.md` matches the Project instructions in each account (Claude cannot see the instructions; ask the user).
- Legacy leftovers after an upgrade (§14.4): old files still present next to the new root.

The report is shown; corrections the user approves are applied with the close rules.
