# wingq

Personal tool for studying Japanese YouTube videos with LingQ. Instead of importing
the full transcript, a pipeline turns captions into a short curated lesson, tuned to
the user's known vocabulary.

Pipeline: captions (fetched, or copied from the browser by a bookmark (`wingq bookmarklet`) when YouTube
blocks the fetch) → sentences (manual: `split_sentences`; auto-generated:
`segment_generated`, then `clean.clean` via LLM) → tokenize (Sudachi) → score vs known
words → select i+1 sentences (a `select.Ranker`: `gemini.GeminiRanker` by default (the user's
choice, 2026-11-06), `scorer.FrequencyRanker` with `--ranker scorer`) → export to LingQ. Per video, the
captions are checkpointed in `~/.cache/wingq/` (`checkpoint.py`) as soon as they are
fetched, then again with the cleaned sentences, so a rerun never refetches and skips
cleaning once it has succeeded. No report: the user
decided against one (2026-10-22).

## Development rules

### TDD is mandatory
1. **Red**: write a failing test for the next small behavior first. Run it and confirm
   it fails *for the right reason* (an assertion or `NotImplementedError`, not a typo
   or import error).
2. **Green**: write the minimum code that makes it pass. No speculative features.
3. **Refactor**: clean up with all tests green. Run the full suite after.
- No production code without a failing test that demands it.
- Never weaken, skip or delete a test to make it pass. If a test is wrong, say so and
  fix it as its own step.
- One behavior per test; test names describe the behavior
  (`test_conjugated_known_word_counts_as_its_dictionary_form`).
- **Every bug fix comes with a regression test**: first a test that reproduces the
  bug (the same input or error, through a fake if needed) and fails, then the fix.
  Mark it with a `# Regression: <what went wrong>` comment. The only exception is a
  bug that can only be reproduced end to end against live services, which the test
  suite can't run; then verify the fix by hand and say so in the commit message.

### Tests
- Run: `.venv/bin/pytest`
- Before committing, also run `.venv/bin/ruff check`, `.venv/bin/ruff format` and
  `.venv/bin/mypy`; CI fails on any of them. CI also runs `pip-audit` on the
  dependencies.
- Tests never hit the network or the LLM. Use fixtures/fakes for LingQ, YouTube and
  LLM calls. Sudachi is deterministic and local, so tests may use it directly.
- Never depend on the user's real vocabulary (`~/.local/share/wingq/`) in tests. Build
  small inline fixtures instead.

### Code
- Python 3.14, code in `src/wingq/`, tests in `tests/`. The `wingq` CLI (`cli.py`) is the
  entry point: keep its command handlers thin glue over tested functions.
- Type hints on public functions. Small, pure functions where possible; I/O at the edges.
- Comments only for what the code can't say: why it does something (a decision, a
  constraint, a workaround, a surprising fact about an API), never what it does. If a
  comment restates the code, delete it, or rename things until it isn't needed.
  Docstrings follow the same rule: state the contract, don't narrate the steps.
- Deterministic work (tokenizing, lemmatizing, counting unknowns) is plain code.
  The LLM only does judgment: cleanup and usefulness ranking (ids only, no
  explanations: the output is just the lesson's sentences). `--ranker scorer` is the
  plain-code alternative, for speed and reliability.
- Words are compared by Sudachi normalized form (`Token.norm`: ひとり/１人 → 一人),
  never surface form, and displayed by dictionary form (`Token.lemma`). LingQ stores
  surface forms, so normalize on the way in.
- Add dependencies to `pyproject.toml`, then install into `.venv`. Before adding one,
  check the exact name on PyPI (`https://pypi.org/pypi/<name>/json`): it must exist, be
  the project you meant (source repo, maintainer), and have a history (first release,
  number of releases). Show the user what you found. A suggested name that doesn't
  exist, or appeared recently, may be a slopsquat: never install it to find out.

### Domain notes
- LingQ API: `Authorization: Token <key>` plus a non-default User-Agent (the Python
  default gets a 403). Known words: `GET /api/v2/{lang}/known-words/`. LingQs:
  `GET /api/v3/{lang}/cards/`, deliberately unused: the user prefers plain i+1 against
  known words over weighting in-progress LingQs (2026-10-22).
- LingQ card status: 0 new, 1 recognized, 2 familiar, 3 learned. Status 3 counts as known.
  The known-words endpoint already includes status-3 LingQs (verified 2026-10-21), so
  wingq only downloads known words.
- The known-words list contains stray English words; ignore non-Japanese entries.

### LLM
- Judgment steps go through small interfaces (e.g. `select.Ranker`, which takes only
  the candidates) so the core stays provider-agnostic and testable with fakes. What an
  implementation needs beyond that goes in its constructor; only `cli.py` picks concrete
  ones. Adapters live in their own module (`gemini.py`).
- Provider is Gemini (free tier), not Claude: the user's Claude Pro plan has no API access.

### Secrets and data
- **Never read `.env` files** (the user's keys are in `~/.config/wingq/.env`): no Read
  tool, `cat`, `grep`, `head`, `source` or any other command that prints or inspects
  one, not even to check whether a key is set (or a throwaway one in tests). Scripts
  may load it at runtime. If a key seems missing, ask the user to check. Enforced by
  deny rules in `.claude/settings.json`; never loosen them.
- `.env.example` lists every variable the code needs, with empty values. When adding
  a new env var, add it there in the same commit.
- `LINGQ_API_KEY` and `GEMINI_API_KEY` live in `~/.config/wingq/.env` (written by
  `wingq setup`, mode 600), plus an optional `GEMINI_MODEL` override. Vocabulary lives in
  `~/.local/share/wingq/`. Paths come from `config.Paths` (platformdirs).
- Commands: `wingq setup` (save keys), `wingq vocab` (refresh vocabulary from LingQ),
  `wingq models`, `wingq bookmarklet`, `wingq lesson [url]` (no URL: reads the clipboard; downloads the vocabulary first
  if LingQ's known-word count differs from the saved list's, unless `--no-refresh`).
  Users install with `pipx install git+https://github.com/rafael-takahashi/wingq`; for
  development, `pip install -e ".[dev]"` in `.venv`.

### Git
- Only commit when the user asks. Keep commits small: one red→green→refactor
  cycle each is ideal.
- Use Conventional Commits: `<type>(<optional scope>): <description>`, with types
  like `feat`, `fix`, `test`, `refactor`, `docs`, `chore`, `build`
  (e.g. `feat(select): rank i+1 sentences with the LLM`).
