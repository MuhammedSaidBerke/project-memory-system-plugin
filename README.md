# project-memory-system

Project memory for Claude. A long project runs over many chats and Claude Code sessions, and no session
remembers the one before. This plugin keeps what the project knows in plain Markdown files: what was decided
and why, what was tried and did not work, and what comes next. A new session reads a small core and goes on
from there.

*Türkçe kısa anlatım [aşağıda](#türkçe), ayrıntılı kullanım rehberi: [REHBER.md](REHBER.md).*

## What it does

- **Decisions keep their evidence.** Every decision has an id (`D-012`) and is stored with your own words.
  Nothing becomes a decision without your approval.
- **Failed attempts stay visible.** What was tried and rejected is read in every session, so it is not
  suggested again.
- **Nothing is overwritten silently.** A small Python program makes every write and checks the whole memory
  before and after. If something is unclear, it writes nothing.
- **It reads little.** Only the core files are read each time; details open when the work needs them.

## Requirements

- A Claude surface that can use plugins: a claude.ai chat or Claude Code.
- Python 3.9 or newer where Claude runs the program. No other package is needed.
- To use one memory from both chat and Claude Code: a git repository on your computer, and the Claude desktop
  app to link a chat to it.

## Install

**claude.ai:** Customize > Plugins > Add > Add marketplace > Add from a repository, then enter
`MuhammedSaidBerke/project-memory-system-plugin` and install `project-memory-system`.

**Claude Code:**

```
claude plugin marketplace add MuhammedSaidBerke/project-memory-system-plugin
claude plugin install project-memory-system@project-memory-system
```

## Use

| You type | What happens |
|---|---|
| `setup` | Creates the memory of a new project; asks for each setting and offers a default |
| `resume` | Reads the memory and continues with the next step |
| `checkpoint` | Saves; the session goes on |
| `close` | Saves everything; you go on in a new session |
| `emergency save` | A fast raw save when the session may end any moment |
| `report` | What happened lately |
| `settings` | Every setting and how it changes |

Commands work in any language (Turkish: `kurulum`, `devam`, `ara kayıt`, `kapanış`). Before a close is saved,
Claude shows you the list of changes and waits for your approval.

Try it in a small project first. **Close before the context is compacted:** after a compaction, early details of
the session may be gone. The full guide, with advice and common problems, is [REHBER.md](REHBER.md) (in Turkish);
give it to Claude and ask your questions in your own language.

## Good to know

- **Keep the memory private.** It holds your words verbatim. If its repository is or becomes public, they are
  public too, and deleted text stays in the git history.
- **What leaves your computer.** The plugin's programs send nothing to the author. The only network call they
  make is `git fetch` from your own repository. Claude itself reads the memory files, as it reads any file you
  work on with it.
- **It uses your Claude usage.** Each session reads the core files, and a close starts a second agent that
  checks the save.
- **No guarantee.** The checks catch many mistakes, not all. Keep a backup of important projects.

## Problems

Open an issue and paste the program's last lines, without private text. Pull requests are not accepted for
now.

## License

Copyright 2026 Muhammed Said Berke Darığa. [PolyForm Strict 1.0.0](LICENSE.md): the source is available, but
this is not open source. In short, you may use it for free for noncommercial purposes; you may not distribute
it or make changes to it. For commercial use, open an issue to ask for a license. The license text is what
counts, not this summary.

## Türkçe

Claude için proje hafızası. Uzun projelerde her yeni sohbet ya da Claude Code oturumu kaldığı yerden devam
eder: kararlar, denenip olmayanlar ve sıradaki adımlar proje klasöründe düz metin dosyalarında durur.

1. **Kur:** claude.ai'de Customize > Plugins > Add > Add marketplace > Add from a repository yolundan
   `MuhammedSaidBerke/project-memory-system-plugin` adresini ekle ve `project-memory-system` plugin'ini kur.
2. **Başlat:** projende `kurulum` yaz ve soruları cevapla.
3. **Kullan:** iş bitince `kapanış`, yeni sohbette `devam` yaz.

Python 3.9 ya da daha yenisi gerekir. Hafıza senin sözlerini aynen saklar; deposunu private tut. Ticari
olmayan kullanım ücretsizdir, dağıtmak ve değiştirmek serbest değildir ([lisans](LICENSE.md)). Önce küçük bir
projede dene.

Ayrıntılar, tavsiyeler ve sorun çözümleri [REHBER.md](REHBER.md) dosyasında. Onu Claude'a verip "bunu oku, bana
anlat" diyebilirsin.
