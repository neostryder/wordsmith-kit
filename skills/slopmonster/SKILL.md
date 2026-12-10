---
name: slopmonster
description: Check prose for AI tells before it ships, with a regex linter plus a semantic pass. Use PROACTIVELY on anything written for someone else to read - a README, developer docs, a changelog entry, a commit message, a Reddit or Discord post, a blog post, a release announcement, a message to a customer, landing page copy - and whenever asked to humanize, de-slop, or check whether copy sounds like AI. Not for chat replies or scratch text. Also load for batch checks over a glob or folder of out-of-repo drafts, rewriting failures and holding uncertain files for approval.
---

# Local additions, read these first

This is upstream SlopMonster (commit pinned in `UPSTREAM_COMMIT.txt`) plus a second
scoring pass the upstream tool does not have. Run both. The order is deslop, then
judgecheck, then rewrite, then both again.

```bash
python tools/deslop.py draft.md                       # regex, free, instant
python tools/judgecheck.py draft.md --kind repo --data-class public --audience player --surface README
```

Phase 0 behavior (2026-12-04): `judgecheck.py` exits 0 clear, 1 prose hold, 2 infrastructure (judge down, malformed or empty answer, crash); `--json` prints the same decision and exits with the same code. The character check (Unicode categories, code removed; arrows allowed), the hard-wrap check and the hard regex tier (the word "real", promised restraint, "not just X but Y", attribution trailers) run on any text at any length, in `tools/mechanical.py`, shared with `check_passage.py`. `--no-wrap-check` skips the hard-wrap check for legacy sweeps of wrapped markdown, and `deslop.py --plain` prints the text the regexes see. Tests: `python -I tools/test_phase0.py`.

Specify `--kind`, `--data-class`, `--audience`, and `--surface`. The kinds are `repo`, `issue`, `message`, `public`, and `marketing`. Use `--replying-to <file>` to give a direct reply its incoming message. Private jobs use the off adapter or an OpenAI-compatible endpoint on a loopback address. With the default off adapter, the checker reports semantic checks as skipped and gives a mechanical-only verdict.

The documentation and message questions use different scopes. Message stock phrases apply only to `message` and `public`. `slop_severity` and the house `reads_as_ai` answer appear as notes.

**Why the second pass exists.** deslop matches strings, so it has two blind spots
that matter more than anything in its catalogue:

- It scores generic, hollow, perfectly average prose **5/5 CLEAN**, because none of
  the catalogue words appear in it. Measured: two drafts of the same paragraph, one
  specific and one bland, both 5/5. judgecheck scored them 0.07 and 2.38.
- Its rule-of-three check fires on any three-item list, so technical documentation
  trips it constantly. The semantic check hands each flagged tricolon back for adjudication.

So a deslop score below 5 is a set of candidates, not a verdict. Do not rewrite a
tricolon deslop flagged until judgecheck has said it is rhetorical.

**House rules judgecheck enforces that no off-the-shelf linter knows:**

- Em-dashes, en-dashes, curly quotes and ellipsis characters are checked in code,
  not by a model, and the rule is zero anywhere rather than upstream's "at most one
  per 700 words". An em-dash gets reworded away. Swapping in a comma is not a fix,
  because the sentence shape is the tell.
- Repo prose states facts and never narrates who decided what. That check runs on
  `--kind repo` only: it fires on ordinary first-person writing to a person, and
  telling the model to skip non-documentation does not reliably stop it (measured
  0.59 on a feedback sample with an explicit escape clause in the question). The
  scoping is done in code because code knows the destination exactly.
- Feedback and replies answer the idea in the first person rather than reviewing the
  reader's contribution as an object.
- The gate checks hard wraps for each kind. `message` and `public` exempt a short sign-off. Use `--no-wrap-check` for legacy sweeps.

**Guard lessons:**

- A guard that matches literal word forms is a bypass. `deslop.py` now carries explicit inflections for its vocabulary, phrase, and proof-noun lists (local extension, marked by comments; a re-pull of upstream must keep them, and `python tools/test_deslop.py` covers four inflection cases). Words left literal on purpose because wider stems collide with ordinary words: crafted, curated, harnessing, landscaped, landscaping. Apply the same check to `judgecheck.py` and any hook regex that matches a word list.
- A broadened guard needs a before-and-after delta over the same fixed corpus, never a verdict. Print per-entry counts under "before" and "after" labels.
- Check the delta tool itself: an overnight run's labels were inverted once. The after count must never be lower than the before count for a change that only adds forms; if it is, treat it as a bug in the tool first.
- Write the artifact before the risky work, so a failed run leaves the draft behind.

Always re-run both checks on the returned copy. Establish the reader, format, and purpose before editing.

----


# SlopMonster

Edit the supplied draft for its audience and purpose. The workflow supports
READMEs, landing pages, emails and scripts. Use the checker to locate known
patterns, then review the writing in context. A score of 5/5 means no scored
patterns matched; it does not establish that the copy is clear or accurate.

## Step 1: Establish the context and run the checker

Identify the reader, the format and what the reader needs from the text. Use the
user's brief and the draft itself. Ask a focused question only when missing context
would materially change the edit.

A README should explain what the project does, how to use it and its limitations.
A sales page may need an opening that establishes a problem. An email may need to
start with the request. Choose an approach that fits the document.

```bash
python3 tools/deslop.py draft.md
python3 tools/deslop.py page.html
python3 tools/deslop.py page.html --view view-site
python3 tools/deslop.py --text "paste a draft"
```

The checker scores five categories: vocabulary, sentence patterns, punctuation,
three-item lists and possible unsupported proof. Each category with a match costs
one point. Below 5/5 it exits with status 1. Empty input also fails.

For Markdown, use the file path so code and quoted specimens are handled as
Markdown. The rules are English only and do not detect the input language.

## Step 2: Review and rewrite

Read [references/principles.md](references/principles.md) for the editorial checks
and [references/signs-of-ai-writing.md](references/signs-of-ai-writing.md) for the
pattern catalogue.

Work through the draft in this order:

1. **Purpose and structure.** Answer the reader's first question early. Remove
   duplicate hooks and curiosity gaps that delay an explanation. Keep each
   paragraph focused on a useful point, with enough context to understand it.
2. **Meaning and evidence.** Check that each sentence adds information and follows
   from what came before. Explain conditions on claims. Remove empty contrasts,
   repeated metaphors and comparisons that do not help the reader. Preserve
   facts, technical behavior and the author's position.
3. **Wording and rhythm.** Review the checker findings and replace vague language
   with direct wording. Read adjacent sentences together for repetitive shapes.
   Let sentence length follow the thought. Keep useful lists and punctuation.

Do not manufacture personality by adding an opinion, a mistake, a fragment or a
fixed quota of short sentences. Do not add a number to every claim. Use only facts
supplied by the author or verified from an appropriate source.

The checker can flag valid language. Review the actual match before editing it.
Never hide ordinary prose in code formatting to raise the score. If a necessary
phrase still triggers a rule, explain the remaining finding to the user.

## Step 3: Request a second editing pass

Use a different model family from the one that wrote the draft. This provides a
second review with the same audience and purpose; inspect its suggestions before
accepting them.

Run `python tools/cleanse.py draft.md > review-prompt.txt`. Send the prompt to your second reviewer and save the response as `review-reply.txt`. Run `python tools/cleanse.py --reply review-reply.txt > cleansed.md 2> notes.txt`. If the second pass cannot be accessed, report that it was not completed and continue the editorial review and local checks.

Standard output contains the edited copy. Standard error contains change notes. Check the command's exit status before using its output.

The model separates its notes with `<<<SLOPMONSTER-NOTES>>>`. A warning about a
missing marker means notes may have been included in the copy. Inspect the result.

## Step 4: Compare the edit and check again

Compare the result with the source. Check facts and commands for changes, confirm
that links and placeholders survived, and read the opening in context. Review the
notes for deletions that may have removed necessary information.

```bash
python3 tools/deslop.py cleansed.md
python3 tools/judgecheck.py cleansed.md --kind <kind> --data-class public --audience <audience> --surface <surface>
```

Aim to resolve the checker findings while preserving the intended meaning. Report
any justified exceptions. The final editorial review is required even at 5/5.

If you change a regex, run `python3 tools/test_deslop.py`. If you change the cleanse
script, run `bash tools/test_cleanse.sh`.

## Factual claims

Never invent evidence. This includes customer counts, testimonials, ratings and
results. If the draft needs missing information, flag it for the author with a
placeholder such as `[needs number]`. Do not publish an unresolved placeholder as
a verified claim.

The proof rule only sees number-and-noun patterns. It cannot verify whether a claim
is true. Use `--allow-proof` only after checking the evidence; the option retains
the warning while removing its score penalty.

## Guard coverage and changing a guard

Applies to deslop.py, judgecheck.py, and any other rule set that claims to check generated text.

- One row per rule from the brief, each with a control: a sentence that must trip it and a clean sentence that must not.
- Three columns per rule: matcher implemented, UNADJUDICATED (a prompt instruction with no matcher), and over-firing (flags or deletes honest prose).
- Report coverage as a measured count ("3 of 7 rules have a matcher"), never as the number of rules written. A rule with no matcher is labelled "prompt-only" in the docs and is never called enforced.
- Lemmatize or stem before matching, since a literal "cause" misses "caused".
- Measure false positives on a corpus of honest, shipped prose and report how many sentences would have been lost. Re-measure in the running service against its own module, not a copy of the source.
- Changing a guard: run the old and new guard over one fixed corpus and report the delta per rule. When two measurements disagree, cross-swap the inputs in a 2x2 to isolate the cause, add a mechanism control (drop the known-good part into the failing case), pin both ends of any time window, and check that a trigger counts what it appears to count.
- Mutation-pair acceptance tests: a twin of a working task with exactly one requirement changed, scored on both versions, reported as the spread per route rather than the average.

## Output

Return the rewritten copy or save the edited artifact as requested. Then give up
to five short notes explaining substantive changes and the check results. State
whether the second model pass completed. Keep any unresolved claims or remaining
checker findings visible. Do not claim the edit proves human authorship.

## Batch sweep over a folder of drafts

**Repo docs and in-product text go through the `prose-pass` skill instead.** Its sweep sends each diff for approval.

This procedure runs the same checks over many files, decides per file whether the result is clean enough to trust unattended, and holds uncertain files for review.

The batch uses the shared `tools/deslop.py`, `tools/judgecheck.py`, and `prompts/cleanse.txt` through `tools/cleanse.py`. There is no separate checker copy.

### The five stages, per file, in order

```
1. RESOLVE   expand the input to a concrete file list, never a guess
2. LINT      deslop.py + judgecheck.py with job metadata   -> CLEAN or NEEDS-FIX
3. REWRITE   touch only the flagged spans, in-session
4. CLEANSE   rival-model pass, then re-lint              -> CONFIDENT or STILL-FLAGGED
5. LAND      CONFIDENT writes to disk; STILL-FLAGGED goes to review as a diff
```

#### Stage 1 - Resolve the file list

Expand the requested glob, directory, or file list before starting. List the resolved paths back before starting Stage 2 - never assume the count or the set silently.

Pick `--kind` per file from what it actually is, not one default for the whole sweep:

| File is a... | `--kind` |
|---|---|
| README, dev doc, changelog entry, code comment, commit message | `repo` |
| Email, direct reply to a person, feedback | `message` |
| Reddit/Discord post, blog post, release announcement | `public` |
| Landing page copy, store listing | `marketing` |

If a batch mixes kinds and it isn't obvious from the path, ask once rather than guessing wrong for the whole set.

#### Stage 2 - Lint every file

For each resolved path:

```bash
python <slopmonster>/tools/deslop.py <path>
python <slopmonster>/tools/judgecheck.py <path> --kind <kind> --data-class <class> --audience <audience> --surface <surface>
```

A file is **CLEAN** only when judgecheck completes, no house-style rule holds, and the verdict line reads `clear to ship`, AND one of these conditions holds:

- deslop scores 5/5.
- deslop's only hits are `rule-of-three` flags and judgecheck adjudicated every one of them as a real list (0 "as slop").

A mechanical-only pass means the semantic checks were skipped. Record that result for review. A failed judge request leaves the file held.

Everything else is **NEEDS-FIX**: a literal vocabulary/phrase/punctuation hit (these are regex string matches, not open to judgecheck adjudication), a house-style score over its hold threshold. Record each file's classification and its specific hits before moving on - Stage 3 needs to know exactly what to touch.

#### Stage 3 - Rewrite (in-session, targeted)

For each NEEDS-FIX file, read the exact span each tool flagged (grep the literal string deslop reported; read the surrounding sentence for judgecheck's house-style hits) and rewrite only those spans, following SlopMonster's own step 2 rules ([Step 2: Review and rewrite](#step-2-review-and-rewrite)): kill the vocabulary, kill the shape, put a person back in. This is not a wholesale rewrite - a file that scored 4/5 for one rule-of-three list some of which read wrong stays a 4/5-shaped file everywhere else. Keep every fact, keep the register, keep this repo family's own house style (plain ASCII punctuation, no hard wraps, no em-dashes reworded as commas, no narrating who decided what in repo prose).

#### Stage 4 - Cleanse and re-lint

Use the review prompt and reply commands from [Step 3](#step-3-request-a-second-editing-pass). Read `notes.txt`, then re-run Stage 2 on the cleansed text.

- **CONFIDENT**: the cleansed draft now scores CLEAN by Stage 2's own test.
- **STILL-FLAGGED**: it doesn't, after this one cleanse pass. Do not loop indefinitely chasing a second or third pass - one rewrite plus one rival-model cleanse is the budget. A file still flagged after that goes to review.

#### Stage 5 - Land it

- **CONFIDENT** files: write the cleansed text straight to disk. No approval needed for these - that was the point of proving them clean first.
- **STILL-FLAGGED** files: do **not** write anything to disk. Show the reviewer the diff (old vs. the best draft reached) and say plainly why it's still flagged (which check, what score), and let the reviewer decide: accept it as-is, take another pass at it himself, or leave the file alone.
- **Never `git add`, `git commit`, or push anything this skill touches.**

### Final report

One table, one row per file: CLEAN (untouched) / FIXED (written, with before -> after scores) / FLAGGED (diff shown, awaiting review). Never re-paste a file's full content in the report for the CLEAN or FIXED rows - the score line is the evidence; the diff is only shown for FLAGGED rows, where the reviewer needs it to decide.
