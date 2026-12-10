---
name: prose-pass
description: 'Standard for all in-repo and in-app text: docs, READMEs, changelogs, commit messages, code comments, UI labels, help, errors, and manifests. Load BEFORE drafting any such text. Draft with WRITING.md, gate with check_passage.py (--batch for a screen). Also covers sweeps of older text with per-diff approval.'
---

# Prose pass

How every piece of text in a repo or a product gets written, so that it is clean the moment it lands. Sweeping old text is the exception; writing new text right is the job.

## Writing new text (the default, every time)

Use this for anything new or changed: a doc paragraph, a README section, a changelog line, a commit message, a code comment, a button label, a setting and its description, a tooltip, an error message, an empty state, a dialog, a manifest description.

1. **Before drafting, read `WRITING.md`** (in this skill folder). It turns the voice into writing rules: name the reader, the one thing they need first, and the room the surface allows; the table of patterns not to write and what to write instead; and per-surface rules (error messages say what happened and what to do; buttons are a verb and an object; settings say what changes and the default; and so on).
2. **Draft in that voice with the drafter listed in `models.json`.** Batch every string of the task into one dispatch. It is the voice of `BRIEF.md`'s "What a good rewrite does": a knowledgeable person who uses and hacks on the thing, telling another person plainly, facts first, concrete over abstract.
3. **Gate it before it is written to the file.**
   - For one passage, run `python tools/check_passage.py <file> --data-class public --kind repo --audience player --surface README`.
   - For a batch, run `python tools/check_passage.py --batch items.jsonl --data-class public`. Each JSONL row requires `id`, `text`, `kind`, `audience`, and `surface`. Rows sharing a `group` must share its kind and audience. Use `replying_to` for incoming message text in a batch, or `--replying-to <file>` for a single passage.
   - Choose the audience from `player`, `mod author`, `contributor`, `legal`, or `community`. The gate accepts plural and hyphenated forms of mod author, contributor, and developer. The aliases `developer`, `dev`, `api`, `maintainer`, and `integrator` resolve to `contributor`.
   - Set `audience` by who reads that string, not by the file it lives in. In a player README, a table of upstream commits or source files is `contributor` text, while the feature table beside it stays `player`. Put the two in separate groups.
   - The gate runs the character, wrap, and regex checks locally and sends one semantic request for each eligible unit when a judge is enabled. The request includes kind, surface, and register. Documentation and messages use different questions. For nontechnical documentation, the pattern checks skip citation parentheticals such as (`#296`). Grouped items reach the judge as a plain bulleted list without item IDs. Pattern severity uses a 0 to 4 scale. Under 40 words, a single pattern can hold at 0.75. For longer text, pattern severity can tip a verdict only when a named pattern already crosses its threshold. House severity uses a 0 to 3 scale and appears in the report.
4. **Do the rewrite from the facts, and check again.** A passage that fails the gate gets one full do-over, written by the drafter from a brief built with `build_brief.py --failures` (facts first, the gate's named failures next, the failed draft last or left out for short strings). If the rewrite still fails, `tools/landing.py` `choose()` decides: a version with a fact failure, a mechanical issue or a hard-rule hit never lands; above that floor the lower `rank()` lands (ties keep the first draft), and `alert_text()` formats the alert with the file, both rank tuples and the failures. When neither version clears the floor, nothing lands. Batch rows may carry `source` (the string being replaced) or `protected` (spans a new draft must contain); a changed number, version, path, URL, code span, placeholder or tag is a fact failure. Check each writer reply with `parse_writer_reply()`: the returned `<item key>` set must equal the sent set, a `max_tokens` stop splits the batch and does not count as the rewrite, and the model id must match the writer model in the brief.
   - **`reads_as_ai`, or an existing sentence being edited, means a complete rewrite, not a patch.** Swapping a few words or reshuffling the same sentence shape keeps whatever made it read as machine-written. Ask what the reader needs to know from the passage, and whether it's needed at all. Then say that plainly, or cut it.
5. Use the gate result and the landing decision before writing new text into the repo.

Exit codes (the same for `check_passage.py` and `judgecheck.py`): 0 passes, 1 is a prose hold (fix the text), 2 is infrastructure (the judge was down or answered badly, or the batch is malformed: empty, a duplicate id, or an id named in `--expect id1,id2` or `--expect @ids.txt` missing). A judge failure never reads as a pass or as a prose hold. Every item gets the character check, the hard-wrap check and the hard regex tier (banned words and frames) at any length; items under 8 words skip only the semantic judge, and new text under 40 words is judged on its pattern Noul, not on severity.

Pass `--data-class public` for public material. For private material, use `off` or an OpenAI-compatible endpoint on a loopback address. The default `off` adapter runs the mechanical checks and reports semantic checks as skipped. See the module docstring in [judge/judge.py](../../judge/judge.py) and the example in [judge.example.json](../../judge.example.json).

## Sweeping text written before this standard

Only for text that already exists and was not written this way. Work in a fresh folder and run every tool from there. Replace `<tools-path>` with the path to this skill's `tools` folder. Pass `--root <source-root>` to extraction and collection if your source files live outside the work folder.

1. **Extract.** Markdown: write `targets.json` (see the docstring of `"<tools-path>/extract_markdown.py"`: `data_class: public`, a project sentence, and `{repo, file|glob, audience}` entries) and run `python "<tools-path>/extract_markdown.py" targets.json`. It writes `sections.jsonl` and `states.jsonl`: heading-bounded sections of about 60 to 420 words, code blocks collapsed, identical text folded across repos, exact 1-based line ranges, changelogs limited to `[Unreleased]`.
   Text in code needs its own extractor, written for that codebase, that emits the same record shape: `{"id", "audience", "heading" (or the string key), "text", "prose_words", "locations": [{"repo", "file", "start", "end"}]}`, plus a matching `states.jsonl` line `{"id", "state": {"project", "repository", "file", "kind", "intended_reader", "surface", "register", "section_heading", "section_text"}}`. Group short strings that belong together (one settings screen, one error table) into one record so there is enough text to judge.
2. **Triage with the judge.** With a judge configured, run `python "<tools-path>/gate.py" --judge` to score `states.jsonl` and apply the gate. `questions.json` comes from `make_questions.py`, which holds every pattern's definition, what it is not, and examples in one reviewable file; edit there and regenerate, never hand-edit the JSON.
3. **Gate.** `python "<tools-path>/gate.py"` reads existing `answers.jsonl` and writes `flagged.jsonl`. It flags on the pattern Nouls (two strong patterns, or one strong plus moderate severity, or `reads_as_ai` >= 0.5), not on the severity Score alone, which barely moves after real fixes on technical text. `jargon_leak` is ignored for mod-author and contributor audiences.
4. **Rewrite with the drafter.** Split `flagged.jsonl` into `groups/g<N>.jsonl` batches of about 10,000 flagged words (keep legal and policy files in one batch for consistent wording). Fill the `{PLACEHOLDERS}` in `BRIEF.md` for each batch. Each batch writes `proposals/g<N>.md` in the brief's block format.
5. **Validate and review.** `python "<tools-path>/collect.py" --data-class public` parses the proposals, attaches the original lines, and flags non-ASCII punctuation, hard wraps, changed code blocks, dropped links, heading changes without anchor refs, and bad ranges, then runs deslop and judgecheck on each rewrite. Re-score the rewritten sections with the same `questions.json` to show before and after. Review the collected proposals in `review/proposals.json`.
6. **Apply accepted proposals.** Rework proposals that need changes and send them back for review. Record stale facts separately.

## Drafting and rewriting

Build briefs with `python tools/build_brief.py --kind repo|issue|message|public|marketing --data-class public|private --facts <file> [--audience ...] [--passages <file>] [--failures <file>] --out <brief>`. The script uses the prompts in `prompts/`, each held under 10 KB, then the writer model, your facts and, for a do-over, the gate's feedback. The script exits 2 if a prompt is missing or exceeds the limit. Send the brief to the selected writer and gate the returned text with `check_passage.py`.

## SEO pass for public blog posts and web copy (2026-11-04)

Only for a confirmed public blog post or public web page, never for internal, work, repo-doc, changelog, commit, or app-UI text. After the normal gate, run the flag-only pass in `SEO.md` (29 flags drawn from claude-seo, no rewrites). It shares one ruleset with the slop check: any edit an SEO flag leads to is a new draft that must pass `check_passage.py` again, the gate wins every conflict, and `deslop.py` and `judgecheck.py` run on the final text after the last SEO edit.

## Files

| File | Stage |
| --- | --- |
| `WRITING.md` | the writing guide: read before drafting anything |
| `SEO.md` | flag-only SEO and AI-search pass for public blog posts and web copy, run with the slop gate |
| `tools/seo_check.py` | one command: slop result first, then the mechanical SEO flags, for a public post or page |
| `BRIEF.md` | the editor brief for sweeps, and the source of the voice; placeholders filled per project |
| `tools/extract_markdown.py` | 1, markdown |
| `tools/make_questions.py`, `tools/questions.json` | 2, the 21-question typed set |
| `tools/gate.py` | 3, thresholds named in one place |
| `tools/collect.py` | 5, validation and `review/proposals.json` |
| `tools/check_passage.py` | the gate for new text: one passage or `--batch` |

## Lessons learned

- Send rewrites in small chunks of passages (a handful per call), not one large batch per document group. Check each reply for missing or cut-off passages before merging. Why: large batches hit the writer's output cap and dropped the last passages, forcing a rerun in ten small chunks.

- Gate coverage (2026-11-08): a rule in WRITING.md or a passage checker that has no matcher is "prompt-only", not enforced. Report check_passage.py, deslop.py and judgecheck.py coverage as measured counts with a control sentence per rule and a false-positive count on honest shipped prose, per slopmonster's "Guard coverage and changing a guard" section. Why: a guard measured only by the number of rules written overstates what it catches.
