---
name: prose-pass
description: 'Standard for text that lives in a repository or product: docs, READMEs, changelogs, commit messages, code comments, UI labels, help, errors, and manifests. Load it before drafting any such text. Draft with WRITING.md and gate the draft with check_passage.py (--batch for a whole screen of strings). Also covers sweeps of older text, where a person reviews each proposal before it is applied.'
---

# Prose pass

Use this skill to write repository and product text that passes the gate before it goes into a file. Most of the work is new or changed text, covered first. Sweeping older text that predates this standard comes later and has its own procedure.

## Writing new text

Follow these steps for any new or changed doc paragraph, README section, changelog line, commit message, code comment, button label, setting and its description, tooltip, error message, empty state, dialog, or manifest description.

1. Read `WRITING.md` in this skill's folder before you draft. It shows how to name the reader, the one thing they need first, and the room the surface allows. It also has a table of patterns to avoid with what to write instead, and rules for each surface: an error says what happened and what to do, a button is a verb and an object, a setting says what changes and its default.

2. Build a brief and send it to your drafter. The kit does not call a writer model for you. Run `build_brief.py` (see "Drafting and rewriting" below) to write a brief file, send that file to the drafter you chose by whatever means you use, and save the reply. The recommended drafter is listed in `models.json` at the repository root, and you can swap it for another; run `python tools/models.py` from the repository root to see the current entry. Put every string the task needs into one brief. The voice is the one in "What a good rewrite does" in `BRIEF.md`: a knowledgeable person who uses and hacks on the thing, telling another person plainly, facts first, concrete nouns over abstract ones.

3. Gate the draft before you write it into the file.
   - For one passage, run `python tools/check_passage.py <file> --data-class public --kind repo --audience player --surface README`.
   - For a batch, run `python tools/check_passage.py --batch items.jsonl --data-class public`. Each JSONL row requires `id`, `text`, `kind`, `audience`, and `surface`. Rows that share a `group` must share its kind and audience. Put incoming message text in `replying_to` for a batch row, or pass `--replying-to <file>` for a single passage.
   - The audience is one of `player`, `mod author`, `contributor`, `legal`, or `community`. The gate also accepts plural and hyphenated forms of mod author, contributor, and developer, and resolves `developer`, `dev`, `api`, `maintainer`, and `integrator` to `contributor`.
   - Pick the audience from who reads the string, whatever file it sits in. In a player README, a table of upstream commits or source files is `contributor` text, and the feature table beside it is `player` text. Put them in separate groups.
   - The character, wrap, and regex checks run locally. When a judge is enabled, the gate also sends one semantic request per eligible unit, carrying its kind, surface, and register. Documentation and messages get different questions. For nontechnical documentation, the pattern checks skip citation parentheticals such as (`#296`). Grouped items reach the judge as a plain bulleted list with no item IDs. Pattern severity runs from 0 to 4. Under 40 words, a single pattern can hold at 0.75. For longer text, pattern severity tips a verdict only when a named pattern already crosses its threshold. House severity runs from 0 to 3 and appears in the report.
   - With no judge configured (the `off` adapter, the default), the gate runs only the character, hard-wrap, and hard regex checks, marks the result mechanical-only, and lists the semantic checks it skipped. A mechanical-only pass means nobody has judged the text for tone, specificity, or reading as machine-written. For public text, either configure a judge as described in docs/judge-and-models.md at the repository root, or have a person or a second model from a different family read the text before it lands. A mechanical failure holds the text whether or not a judge is configured.

4. If the draft fails, draft it once more from the facts and gate it again. Run `build_brief.py --failures` to write a new brief: facts first, then the gate's named failures, then the failed draft (or no draft, for short strings). Send that brief to the same drafter, save the reply, and check it with `parse_writer_reply()` in `tools/landing.py`. The checker requires the returned `<item key>` set to equal the set you sent, and it expects the model id you pass for the writer you used. A `max_tokens` stop splits the batch and does not count as the rewrite. If the second draft also fails, `choose()` in `tools/landing.py` picks between the two. A version with a fact failure, a mechanical issue, or a hard-rule hit never lands. Above that floor, the version with the lower `rank()` lands, and a tie keeps the first draft. When neither version clears the floor, nothing lands. `alert_text()` returns the alert (the file, both rank tuples, and the failures) as a string, and your caller decides how to show it: print it, post it, or file it. Batch rows can carry `source` (the string being replaced) or `protected` (spans the new draft must contain). A changed number, version, path, URL, code span, placeholder, or tag counts as a fact failure.
   - When the failure is `reads_as_ai`, or you are editing an existing sentence, write the passage again from the facts. Swapping a few words or reshuffling the same sentence shape keeps whatever made it read as machine-written. Work out what the reader needs from the passage and whether they need it at all, then say that plainly or cut it.

5. Write the text into the repository only after it passes the gate or `choose()` picks a version to land.

`check_passage.py` and `judgecheck.py` share exit codes. 0 is a pass. 1 is a prose hold, so fix the text. 2 is an infrastructure problem: the judge was down or answered badly, or the batch was malformed (empty, a duplicate id, or an id named in `--expect id1,id2` or `--expect @ids.txt` missing). A judge failure never counts as a pass or as a prose hold. Every item gets the character check, the hard-wrap check, and the hard regex tier (banned words and frames) at any length. Items under 8 words skip only the semantic judge, and new text under 40 words is judged on its pattern Noul instead of its severity.

Pass `--data-class public` for public material. Private material may use only the `off` adapter or an OpenAI-compatible endpoint on a loopback address. The module docstring in [judge/judge.py](../../judge/judge.py) and the example in [judge.example.json](../../judge.example.json) show how to configure the judge.

## Sweeping text written before this standard

Use this procedure only for existing text that was not written with the steps above. Create a fresh folder outside the source tree and run every tool from there. In the commands, `<tools-path>` is the path to this skill's `tools` folder, and `<source-root>` is the folder the source paths are relative to. Pass `--root <source-root>` to extraction and collection so they read the source folders.

1. Extract. For Markdown, write `targets.json` with `data_class: public`, one sentence about the project, and `{repo, file|glob, audience}` entries (the docstring of `"<tools-path>/extract_markdown.py"` has the format), then run `python "<tools-path>/extract_markdown.py" targets.json`. It writes `sections.jsonl` and `states.jsonl`: sections bounded by headings, about 60 to 420 words each, with code blocks collapsed, identical text folded across repos, exact 1-based line ranges, and changelogs limited to `[Unreleased]`.

   Text inside code needs its own extractor, written for that codebase, that emits the same record shape: `{"id", "audience", "heading" (or the string key), "text", "prose_words", "locations": [{"repo", "file", "start", "end"}]}`, plus a matching `states.jsonl` line `{"id", "state": {"project", "repository", "file", "kind", "intended_reader", "surface", "register", "section_heading", "section_text"}}`. Put short strings that belong together, such as one settings screen or one error table, into one record so the judge has enough text.

2. Triage with the judge. With a judge configured, run `python "<tools-path>/gate.py" --judge` to score `states.jsonl` and apply the gate. `questions.json` is generated by `make_questions.py`, which keeps each pattern's definition, what it excludes, and its examples in one file you can review. Edit `make_questions.py` and regenerate; never edit the JSON by hand.

3. Gate. `python "<tools-path>/gate.py"` reads the existing `answers.jsonl` and writes `flagged.jsonl`. It flags on the pattern Nouls (two strong patterns, one strong pattern plus moderate severity, or `reads_as_ai` >= 0.5). The severity Score alone barely moves after genuine fixes to technical text, so it does not decide a flag. `jargon_leak` is ignored for mod-author and contributor audiences.

4. Draft the rewrites. Split `flagged.jsonl` into `groups/g<N>.jsonl` batches of about 10,000 flagged words each, and keep legal and policy files in one batch so their wording stays consistent. Each batch needs its own facts-and-brief file built from `BRIEF.md` with the `{PLACEHOLDERS}` filled in. The project owner fills `PROJECT_RULES` with the project's own style rules and any trees to exclude. Send each brief to your drafter and save the reply as `proposals/g<N>.md` in the brief's block format.

5. Validate. `python "<tools-path>/collect.py" --data-class public` parses the proposals, attaches the original lines, and flags non-ASCII punctuation, hard wraps, changed code blocks, dropped links, heading changes without anchor refs, and bad ranges. It then runs deslop and judgecheck on each rewrite and writes `review/proposals.json`. To compare before and after, re-run `gate.py --judge` on the rewritten sections and compare the flag counts; this step needs a judge.

6. Review and apply. A person reads each proposal against its original lines and marks it in a copy of `review/proposals.json` by adding a `decision` field set to `accept`, `rework`, or `reject`, with an optional `note`. Apply only accepted proposals, by editing the source files at the recorded line ranges. Send rework proposals back to the drafter with the note. When drafters report stale facts, collect them in one list for the project owner instead of fixing them in place.

## Drafting and rewriting

Build a brief with `python tools/build_brief.py --kind repo|issue|message|public|marketing --data-class public|private --facts <file> [--audience ...] [--passages <file>] [--failures <file>] --out <brief>`. The brief combines the matching prompt from `prompts/` (each held under 10 KB), the writer model, your facts, and, for a do-over, the gate's failures. The script exits 2 if a prompt is missing or over the limit. Send the brief to your drafter, save the reply, check it with `parse_writer_reply()`, and gate the text with `check_passage.py`.

## SEO pass for public blog posts and web copy

Run this pass only on a confirmed public blog post or public web page. Internal, work, repo-doc, changelog, commit, and app-UI text never get it. After the text passes the normal gate, run the flag-only pass in `SEO.md`: 29 flags, and no rewrites. The writer or editor reads the flags and decides which ones to act on. Any edit made for an SEO flag is a new draft that must pass `check_passage.py` again, and the gate wins any conflict between the two. After the last SEO edit, run `deslop.py` and `judgecheck.py` on the final text.

## Files

| File | Stage |
| --- | --- |
| `WRITING.md` | the writing guide: read before drafting anything |
| `SEO.md` | flag-only SEO and AI-search pass for public blog posts and web copy, run with the slop gate |
| `tools/seo_check.py` | one command: slop result first, then the mechanical SEO flags, for a public post or page |
| `BRIEF.md` | the editor brief for sweeps, and the source of the voice; placeholders filled per project |
| `prompts/repo.system.md`, `prompts/message.system.md` | the canned writer prompts, each under 10 KB |
| `tools/build_brief.py` | writes the brief you send to the drafter, for new text and do-overs |
| `tools/landing.py` | `parse_writer_reply()`, `choose()`, `rank()`, and `alert_text()` |
| `tools/extract_markdown.py` | 1, markdown |
| `tools/make_questions.py`, `tools/questions.json` | 2, the 21-question typed set |
| `tools/gate.py` | 3, thresholds named in one place |
| `tools/collect.py` | 5, validation and `review/proposals.json` |
| `tools/check_passage.py` | the gate for new text: one passage or `--batch` |
| `tools/test_*.py` | tests |
| `models.json` (repository root) | the recommended drafter, which you can swap |
| `judge/` (repository root) | the judge adapters and their configuration |

## Lessons learned

- Send rewrites a handful of passages per call instead of one large batch per document group, and check each reply for missing or cut-off passages before you merge it. Why: large batches hit the writer's output cap and dropped the last passages.

- A rule in WRITING.md or a passage checker that has no matcher is prompt-only and enforces nothing. Report the coverage of check_passage.py, deslop.py, and judgecheck.py as measured counts, with a control sentence for each rule and a false-positive count on honest shipped prose, as the "Guard coverage and changing a guard" section of skills/slopmonster/SKILL.md describes. Why: a guard measured only by how many rules it has overstates what it catches.

- When you draft prose about a table that already carries a calendar date, point at the data and leave the date out of the sentence. Why: a dated claim in prose goes stale, and the judge's `deliberation_dated` rule holds it.

- The semantic judge can flip a verdict that sits close to a threshold. When the only failure is one house rule within about 0.1 of its threshold, re-run the gate once before spending a rewrite. A pass on the re-run lands, and a second failure goes to the one full do-over. Why: a rewrite spent on a borderline score can replace a good draft with a worse one.
