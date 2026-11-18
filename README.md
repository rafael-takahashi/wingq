# wingq

Turn a Japanese YouTube video you've already watched into a short, curated study
lesson instead of a full transcript.

Working through a full transcript in LingQ takes several times longer than the video,
and much of it is either already familiar or too hard to be useful. wingq keeps only
the sentences worth your time: the ones with just one or two words you don't know yet
(*i+1* sentences), ranked by how common and reusable those words are.

```
captions → sentences → score against your LingQ vocabulary → i+1 candidates → rank → LingQ lesson
```

- **Your vocabulary comes from LingQ.** Your known words are downloaded and
  normalized with [Sudachi](https://github.com/WorksApplications/sudachi.rs), so
  conjugations (行きました → 行く) and spelling variants (ひとり / １人 → 一人) count
  as the same word.
- **Gemini picks the sentences.** It judges which i+1 sentences are most useful for you;
  that takes minutes. `--ranker scorer` ranks instantly by word frequency instead,
  preferring one common new word per sentence and covering different words, and leaving
  out proper nouns, fragments and very short or long sentences.
- **Manual or auto-generated captions.** Manual captions are used as they are. For
  videos with only YouTube's automatic captions, the chunks are joined into sentences
  and Gemini fixes misheard words (ブド畑 → ブドウ畑) before scoring. That takes one
  more Gemini call, so those lessons take longer.
- **Japanese only** for now.

## Example

```
$ wingq lesson https://www.youtube.com/watch?v=6URuecMTWxU
Fetching captions… manual (1s)
Splitting sentences… 217 sentences
Ranking 107 candidates… 30 picks

12:11  果物を育てるのは、本当に大変です

16:15  １箱を２人で分けることにしました
...

Exporting to LingQ… done (2s)
LingQ lesson: https://www.lingq.com/learn/ja/web/reader/...
```

In a terminal the new words are highlighted in each sentence, and the step being
worked on shows a running timer.

## Install

Requires Python 3.14 and [pipx](https://pipx.pypa.io).

```bash
pipx install git+https://github.com/rafael-takahashi/wingq
wingq setup
```

`wingq setup` asks for your two API keys and offers to download your vocabulary:

| Key | Where to get it |
|---|---|
| `LINGQ_API_KEY` | https://www.lingq.com/accounts/apikey/ |
| `GEMINI_API_KEY` | https://aistudio.google.com/apikey (free tier works). Used for ranking and for auto-generated captions (`--ranker scorer` with manual captions needs none) |

Update to the latest version with `pipx upgrade wingq`.

### Where wingq keeps things

- Keys and settings: `~/.config/wingq/.env` (readable only by you). Run `wingq setup`
  again to change a key. Optional: add `GEMINI_MODEL=<name>` to always use one model
  instead of the default list (see `wingq models`).
- Vocabulary: `~/.local/share/wingq/`. Before each lesson wingq asks LingQ how many
  known words you have, and downloads them again only if that number changed
  (`wingq vocab` always downloads).
- Checkpoints: `~/.cache/wingq/`, one file per video. The captions are saved as soon as
  they are fetched (or copied), so a rerun never asks YouTube again, even if cleanup
  failed. Once they are split and cleaned, those sentences are saved too, and a rerun
  (say, after a dropped connection or with another `--target`) skips straight to ranking. A checkpoint is deleted once its lesson is
  in LingQ, and any left over after 30 days is deleted too. Safe to delete by hand.
- Environment variables with the same names override the file.

(Paths are for Linux; macOS and Windows use their usual per-user folders.)

## Usage

### `wingq setup`

Save or change your API keys. Press Enter to keep a key that is already saved.

### `wingq vocab`

Download your known words from LingQ. `wingq lesson` already does this each time, so
you only need it to update the vocabulary without making a lesson.

```bash
wingq vocab              # Japanese
wingq vocab --lang ja    # same, explicit
```

### `wingq models`

List the Gemini models your key can use.

By default wingq tries `gemini-3.8-flash`, then `gemini-3.7-flash`, then
`gemini-3.5-flash`, moving on only when a model is overloaded, out of free quota or
gives no answer in 10 minutes.
The progress line says when a fallback answered, e.g. `30 picks via gemini-3.7-flash
(gemini-3.8-flash unavailable)`. To use one model only, pass `--model` or set
`GEMINI_MODEL`: a model you choose is never swapped for another.

```bash
wingq models
```

### `wingq bookmarklet`

Open a page to install the browser bookmark that copies a video's transcript, for when
YouTube blocks the fetch (see below).

```bash
wingq bookmarklet
```

### `wingq lesson [url]`

Update your known words from LingQ if they changed (if LingQ fails, the saved ones are
used), fetch
the video's captions, find the i+1 sentences for your vocabulary, and print the
best ones, in video order, with timestamps and the new words highlighted.
The picked sentences are then imported into LingQ as a private lesson titled
`<video title> | wingq`, in your `wingq` course (created on first use), and the
lesson's link is printed.

```bash
wingq lesson https://www.youtube.com/watch?v=6URuecMTWxU
wingq lesson https://youtu.be/6URuecMTWxU --target 15
wingq lesson <url> --model gemini-3.8-flash --level "Beginner 2" --notes "I like cooking videos"
wingq lesson <url> --ranker scorer
```

| Option | Default | |
|---|---|---|
| `--target N` | `30` | Maximum number of sentences to pick |
| `--model NAME` | `GEMINI_MODEL`, else the fallback list | Gemini model for cleanup and ranking |
| `--ranker NAME` | `gemini` | `gemini` or `scorer` (instant, by word frequency) |
| `--level LEVEL` | your known-word count | With `--ranker gemini`: your level |
| `--notes TEXT` | none | With `--ranker gemini`: anything else it should know about you |
| `--no-export` | off | Only print the picks; don't create a LingQ lesson |
| `--no-refresh` | off | Use the saved vocabulary instead of downloading it from LingQ first |

Accepts `watch?v=`, `youtu.be`, `/shorts/` and `/embed/` URLs, or a bare video id.

#### When YouTube blocks the fetch

YouTube sometimes refuses caption requests from scripts (`YouTube is blocking requests
from your IP`), though the same captions still show in your browser. A bookmark can copy
them from there:

1. Run `wingq bookmarklet` once. It opens a page in your browser; drag the `wingq` button
   from there onto your bookmarks bar.
2. On the video's page, click the bookmark. It opens the transcript, switches it to
   Japanese if needed and copies it.
3. Run `wingq lesson` with no URL. It reads the clipboard, using `wl-paste` (Wayland).

If the bookmark can't tell the caption type, the captions are treated as auto-generated
and cleaned up with Gemini.

## Development

The project is built test-first: every behavior gets a failing test before the code,
and every bug fix gets a regression test that reproduces the bug first (unless it can
only be reproduced end to end against live services). Tests never touch the network or
the LLM.

```bash
git clone https://github.com/rafael-takahashi/wingq.git
cd wingq
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
.venv/bin/ruff check && .venv/bin/ruff format --check && .venv/bin/mypy
```

`.venv/bin/wingq` runs your working copy; it uses the same keys and vocabulary as an
installed wingq.

CI runs the tests, lint, formatting and type checks on every push. Project conventions
for contributors (and for Claude Code) are in [`.claude/CLAUDE.md`](.claude/CLAUDE.md).

### Releasing

Bump `version` in `pyproject.toml`, commit, then tag and push the tag:

```bash
git tag -a v0.2.0 -m "wingq 0.2.0"
git push origin v0.2.0
```

The release workflow checks that the tag matches the version, runs CI, builds the
package and publishes a GitHub release with notes generated from the commits (marked
as a pre-release while the version is below 1.0). Install a specific version with
`pipx install git+https://github.com/rafael-takahashi/wingq@v0.2.0`.
