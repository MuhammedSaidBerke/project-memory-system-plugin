# Older layouts

Part of the project-memory-system skill (SKILL.md). Read it when SKILL.md points here; section numbers are the same as in SKILL.md.

### 13.3 Older layouts

| Found | Layout | What this skill does |
|---|---|---|
| `_settings.md`, `skill:` = this skill | v4 | works normally |
| `_settings.md`, `skill: project-memory-system-beta`, a layout this skill writes | v4, beta channel | read only; "this project uses project-memory-system-beta"; if the user wants this skill, `upgrade` = the channel step (`references/upgrade.md` 14.7) |
| `_settings.md`, `skill:` = another skill | v4, other channel | read only; "this project uses <skill>" |
| `_settings.md` with version 4.0.0-beta.1 in `skill_version` | v4 without `tried.md` and evidence | works; `memory.py check` lists every id without evidence; complete them with the user (§14) and move the X section to `tried.md` with `create` + `move` |
| `_ayarlar.md` with `skill: sohbet-kapanisi-3-3-multiaccountbeta` (`skill_yapi`) | 3.3 | read only; offer `upgrade` |
| `_ayarlar.md` with `skill: sohbet-kapanisi-betav3-2` | v3.2beta | read only; offer `upgrade` |
| `_ayarlar.md` with `skill: sohbet-kapanisi v3` | v3.1 | read only; offer `upgrade` |
| `_ayarlar.md` without a `skill:` line | v2 | read only; first `geçiş` with `sohbet-kapanisi`, then `upgrade` |
| `durum.md` without `_ayarlar.md` | v1 | read only; first `geçiş` with `sohbet-kapanisi`, then `upgrade` |
| `_ayarlar.md` with a `TAŞINDI → memory/_settings.md` line | upgraded project | follow it to the new root |

In an older layout the work does not stop: the files are read and the conversation goes on, but nothing is written to memory. When the session would close, the user chooses: run `upgrade` now, or continue with the project's own skill (the v3 skills stay installed and unchanged until every project is upgraded). Claude never moves files by itself.

Old files use Turkish names: `hafiza/` = `memory/`, `_ayarlar.md` = `_settings.md`, `durum.md` = `status.md`, `kararlar.md` = `decisions.md`, `_fihrist.md` = `_index.md`, `bilgi/` = `topics/`, `plan/` = `plans/`, `kaynaklar/` = `sources/`, `arsiv/gunluk-00N.md` = `archive/log-00N.md`, `arsiv/sohbetler.md` = `archive/sessions.md`. When reading, treat them as the same files.
