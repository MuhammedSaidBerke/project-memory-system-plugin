# Academic profile

Part of the project-memory-system skill (SKILL.md). Read it when SKILL.md points here; section numbers are the same as in SKILL.md.

**academic:** Three goals: no invented sources, no number without a source, no forgotten decision.

*Who said what.* In notes, synthesis pages and draft text every claim is marked: `[S: key, p. N]` the source says it (its card and page number exist), `[U]` the user said or decided it, `[C]` Claude's unverified inference. A source, result or number Claude remembers from its own knowledge is written as `[C] unverified`; it does not enter the text as a citation until its card is opened and verified. In a `tr` project the same marks are `[K: anahtar, s. N]`, `[B]`, `[C]` (§5).

*Sources.* The real home of the reference is the reference manager. Recommended: Zotero + Better BibTeX, with stable citation keys and a `.bib` file auto-exported into the repository (`_settings.md` → `bib: <path>`). Card `sources/<bibtex-key>.md`:
```
# <key> — <short title>
<!-- updated: YYYY-MM-DD topic -->
- doi/link: <DOI or permanent link>
- verification: verified (YYYY-MM-DD, <how>) | suspect (<why>)
- reading: full | abstract-only | unread
- type: article | conference | thesis | book | dataset | tool | report
- method / data / metric: <one line for the comparison table>
## What it found
## Verbatim quotes
## User's notes
## Where in the thesis
Related: …
```
1. When a card is opened, the DOI or the publisher page is opened. If title, authors, year and venue do not match, the card is `suspect` and the user is told.
2. A source without a card, or `suspect`, does not enter the text as a citation. The reference comes from the `.bib`; without a reference manager it is written inside the card.
3. An `abstract-only` card does not support a conclusion. A verbatim quote is taken only from a `full` reading and with a page number. The reading status is written honestly.
4. For a secondary citation both sources are named; the original is not cited directly without reading it.
5. `topics/literature.md` keeps three sections: the comparison table (key · method · dataset · metric · best result, with page number · note), the search log (date · database · query verbatim · result count · selected · reason for exclusion) and gaps (what is missing that justifies the thesis' contribution, with the cards they rest on).

*Experiments* (Sandve et al. 2013, "Ten Simple Rules for Reproducible Computational Research"):
1. Every run gets an `E-###` id; its name in code is `E-###_<short-name>`.
2. Code writes the results, not Claude. Code writes into `results/E-###_<short-name>/` the config, `metrics.json`, log, seed, commit hash, environment (`pip freeze` or `conda env export`) and data version (SHA-256 of the data list), and appends a row to the results log (`_settings.md` → `results_log`, default `results/runs.csv`: `E-id, date, commit, config, data_version, seed, main_metrics, note`). Projects upgraded from v3 keep their existing file (e.g. `results/kayit.csv`); upgrade never changes files outside the memory root except those listed in §14.4.
3. Every number that enters memory or the thesis text is copied from a results file and shows its source (`E-014 → results/E-014_…/metrics.json`). Claude does not estimate numbers or write them from memory; if it rounds, it says so. Raw data behind figures is kept.
4. The seed is recorded. Comparative results give mean ± standard deviation over several seeds.
5. No manual data step: preparation, splitting and transformation are done with committed scripts.
6. Samples derived from the same origin (variants of the same original image, different embedding rates, etc.) stay in the same split (train/val/test). The test set is not used for model selection or tuning.
7. `topics/experiments.md`: id · goal · the one thing that changed · result (from the file) · interpretation · related `D-`/`X-`. Failed results are written too; a failed approach becomes an `X-`.
8. "The model was trained" is not proof; "E-014 finished, `metrics.json` exists, test F1 = <value in the file>" is.

*Datasets.* For every dataset `sources/data-<name>.md`: source and licence, version or download date, SHA-256 (or a manifest digest), generating script + commit + parameters + seed, splits, known issues. **Dangerous data** (malware samples and the like) never enters git (`.gitignore`), is never uploaded to the Project or the chat, and stays only in the user's isolated environment in a password-protected archive. Claude does not read, copy or fetch these folders; memory gets only SHA-256, source and type.

*Advisor.* In `topics/advisor.md` every meeting is under `## [YYYY-MM-DD] <topic>`: participants, the advisor's words and decisions word for word, agreed tasks and dates, remaining questions. Decisions go into `decisions.md` as `D-` with `source: advisor, YYYY-MM-DD`; e-mail texts are kept verbatim. Questions for the advisor are collected as `Q-` lines marked `— advisor` and listed as the agenda before a meeting. On request, a progress report is produced: log entries since the last meeting, new `D-`, finished `E-`, rejected `X-` and open questions.

*Thesis writing.* Recommended `core_topics`: `problem, literature, data, method, experiments, advisor, writing`. Chapter mapping: Introduction ← `topics/problem.md`; Related work ← `topics/literature.md` + cards; Method ← `topics/data.md`, `topics/method.md` + `D-`; Results ← `topics/experiments.md` + `results/`; Discussion and limitations ← `X-` and open questions. Every claim in the text is tied to a card key or an `E-` id; an unsupported sentence gets `[SOURCE NEEDED]`, and these are listed as `Q-` at close. Draft file names and versions belong to the user; Claude does not invent new names or versions. The institute's style guide, template and citation style go into `_settings.md` → extra rules. The university's AI use policy is clarified with the advisor and recorded as a `D-`. Projects upgraded from v3 keep their topic names (`bilgi/literatur.md` → `topics/literatur.md`).

*At close* these lines are added to the confirmation list:
```
• sources/: + <key> (verified | suspect, reading: full | abstract-only)
• experiments: + E-### (<result file>) · failed: X-###
• advisor: <date> meeting — decisions verbatim: D-###
• [SOURCE NEEDED]: N → Q-###
```

*At setup* also ask or suggest: reference manager and `.bib` path; the `core_topics` list; the institute's style guide, template and citation style; with `store: git`, the `results/` folder, the results log header row, and adding dangerous data folders to `.gitignore`.
