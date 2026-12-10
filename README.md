# wordsmith-kit

wordsmith-kit is a process for writing text that does not read like it was machine-written, packaged as two Claude Code style skills plus the Python tools they call.

A skill is a folder with a `SKILL.md` file that an AI coding assistant reads for instructions. The instructions, prompts, rules, and tools are all in this repository, and you adapt them to your own setup. Everything runs on Python 3 with the standard library only, so there are no packages to install.

## What it does

```mermaid
flowchart TD
    F["Facts file"] --> B["build_brief.py builds the brief"]
    B --> W["Writing model drafts the text"]
    W --> G{"Gate: mechanical checks, plus the judge if configured"}
    G -- pass --> L["Text lands"]
    G -- fail --> R["One complete rewrite from the facts, brief built with build_brief.py --failures"]
    R --> G2{"Gate again"}
    G2 -- pass --> L
    G2 -- fail --> K["Keep the better of the two drafts, and a person looks at the failures"]
```

- A strong writing model drafts from a facts file, using a brief that puts the facts first, then the writing guide, then the rules for the surface (README, changelog, error message, and so on).
- A gate checks the draft. Mechanical checks run locally: forbidden characters, hard line wraps, banned words and frames, and a 5-category pattern score from `deslop.py`. If a judge is configured, it answers typed questions such as whether the draft reads as machine-written or makes claims without specifics. A failed draft gets one complete rewrite from the facts, never a patch.
- For text you already have, a sweep tool set extracts sections from Markdown files, scores them, flags the worst, and collects rewrite proposals for a person to review.

## Try it in five minutes

None of these commands needs a key. Run them from the repository root.

Score a sentence with the pattern checker:

```sh
python skills/slopmonster/tools/deslop.py --text "It's not just a tool, it's a game-changing journey."
```

That sentence scores 3/5 and the command exits with status 1. A score of 5/5 means the checker found no scored matches. The exit status is 0 at 5/5 and 1 below it, and empty input also fails.

> [!IMPORTANT]
> 5/5 does not mean the text is good. Read it yourself and check whether it makes sense, supports its claims, and gives the reader what they came for.

Check a whole Markdown file:

```sh
python skills/slopmonster/tools/deslop.py README.md
```

The checker skips fenced code, inline code, images, and struck-through examples. For HTML files it removes tags and the contents of script and style elements.

Run the full gate on a draft of your own:

```sh
python skills/prose-pass/tools/check_passage.py draft.md --data-class public --kind repo --audience player --surface README
```

With no judge configured, the gate runs the mechanical checks only, reports the result as "mechanical-only", and lists the semantic checks it skipped.

| Exit code | Meaning |
| --- | --- |
| 0 | Pass |
| 1 | Prose hold: fix the text |
| 2 | Infrastructure: the judge was down or answered badly, or a batch is malformed |

Audiences are `player`, `mod author`, `contributor`, `legal`, and `community`. The aliases `developer`, `dev`, `api`, `maintainer`, and `integrator` resolve to `contributor`. Kinds are `repo`, `issue`, `message`, `public`, and `marketing`. To check many passages at once, pass `--batch items.jsonl`, where each row has `id`, `text`, `kind`, `audience`, and `surface`.

Once a judge is set up, this runs the linter and the judge together:

```sh
python skills/slopmonster/tools/judgecheck.py draft.md --kind public --data-class public --audience community --surface "blog post"
```

> [!NOTE]
> `build_brief.py` prepares a prompt file. You send it to your chosen writer model by whatever means you use, save the reply, and run the gate on it. Nothing in the kit calls a writer for you. [docs/getting-started.md](docs/getting-started.md) walks through the whole loop.

## What is in the box

| Path | What it is |
| --- | --- |
| `skills/prose-pass/` | The writing standard and gate for repo docs, READMEs, changelogs, commit messages, UI text, and messages. |
| `skills/prose-pass/WRITING.md` | The writing guide: name the reader, put the one thing they need first, a table of patterns to avoid and what to write instead, and rules per surface such as error messages and buttons. |
| `skills/prose-pass/BRIEF.md` | The editor brief for sweeps of old text. |
| `skills/prose-pass/SEO.md` | A flag-only SEO pass for public blog posts. |
| `skills/prose-pass/prompts/` | The canned writer prompts, `message.system.md` and `repo.system.md`. |
| `skills/prose-pass/tools/` | `build_brief.py`, `check_passage.py` (the gate for one passage or a batch), `extract_markdown.py`, `make_questions.py` with `questions.json` (the 21 typed judge questions), `gate.py`, `collect.py`, `landing.py` (picks the better of two failed drafts), `seo_check.py`, and tests. |
| `skills/slopmonster/` | A checker for common AI writing patterns and an editing workflow, derived from SlopMonster. |
| `skills/slopmonster/tools/` | `deslop.py` (the regex linter, no key needed, scores out of 5), `judgecheck.py` (linter plus judge), `mechanical.py`, and `cleanse.py` with `cleanse.sh` (build a second-reviewer prompt and split the reply into edited copy and notes). |
| `skills/slopmonster/references/` | Principles, signs of AI writing, and sources. `prompts/cleanse.txt` and `examples/` sit alongside. |
| `judge/judge.py` | The judge adapter. |
| `judge.example.json` | A config template for the judge. |
| `models.json` | The recommended models. |
| `tools/models.py` | Prints the recommendation table and warns when it is old. |
| `docs/` | The guides. |

## Using a judge

The semantic checks need a judge. Pick an adapter with the environment variable `WORDSMITH_JUDGE` or the `adapter` field of `judge.local.json`, a gitignored copy of `judge.example.json`.

| Adapter | What it uses | Key |
| --- | --- | --- |
| `off` | No judge and no network. The default when nothing is configured. Mechanical checks still run, skipped semantic checks are listed, and nothing fails because a judge is missing. | None |
| `typesafe` | The hosted TypeSafe judge at https://api.typesafe.ai/v1/systemone | `TYPESAFE_API_KEY` |
| `openai-compatible` | Any chat-completions endpoint, hosted or local | `WORDSMITH_JUDGE_KEY`, optional for local servers |

Keys come from environment variables or the platform credential store and never go in JSON files. Text with a `--data-class` other than `public` can only go to `off` or a server on localhost or 127.0.0.1. Setup examples are in [docs/judge-and-models.md](docs/judge-and-models.md).

## Recommended models

Reviewed 2026-12-09, from `models.json`:

| Role | Job | Recommended | Alternatives |
| --- | --- | --- | --- |
| `drafter` | Writes first drafts and complete rewrites | claude-opus-5-5 on the Anthropic API | |
| `judge` | Gives typed answers for the semantic gate | The hosted TypeSafe alias jev-preview | A small fast model that returns reliable JSON through the openai-compatible adapter, or a local model for private text |
| `second_reviewer` | Gives a fresh read from a different model family than the drafter | gpt-6.2-astra on the OpenAI API | Any strong model from another family |

These are snapshots and recommendations, and a more capable or cheaper model can replace any of them. The swap rules and the staleness check are in [docs/judge-and-models.md](docs/judge-and-models.md).

<details>
<summary>Adapting it: adding an adapter and running the tests</summary>

### Adding a judge adapter

Scripts reach the judge through one call, `judge.call(state, questions, data_class="public")`. To add a fourth adapter, call `register_adapter(name, callable)` from your own entry point. The callable takes `(state, questions, settings)` and returns `{"answers": {name: answer}}`, with optional usage. Custom adapters run on public data only.

`register_credential_provider(callable)` replaces the key lookup: the callable takes the variable name and returns a key or `None`. `register_public_transport(callable)` replaces the hosted HTTP transport: the callable takes `(url, payload, key, *, local, retry)` and returns a decoded JSON object.

From a script in either skill's `tools` folder, add the repository root with `Path(__file__).resolve().parents[3]` and import with `from judge import judge`. Failures raise `InfraError`, and the entry points exit with status 2.

### Running the tests

| Where | Command | Count |
| --- | --- | --- |
| `skills/slopmonster` | `python -I tools/test_phase0.py` | 25 tests |
| `skills/slopmonster` | `python tools/test_deslop.py` | 330 checks |
| `skills/slopmonster` | `bash tools/test_cleanse.sh` | 11 |
| `skills/prose-pass/tools` | `python -B -m unittest test_landing test_phase2 test_seo_check` | 102 tests |
| Repository root | `python -B -m unittest judge.test_judge` | 9 tests |

</details>

## Credits and license

wordsmith-kit is licensed under Apache-2.0; see `LICENSE` and `NOTICE`. `skills/slopmonster/` is derived from SlopMonster by Jack Roberts under the MIT License. His license is kept in `skills/slopmonster/LICENSE`, and `NOTICE` credits it.
