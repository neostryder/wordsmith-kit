---
name: slopmonster
description: Check prose for signs of machine writing before it ships, using a regex linter plus a semantic pass. Use it proactively on anything written for someone else to read, such as a README, developer docs, a changelog entry, a commit message, a community post, a blog post, a release announcement, a message to a customer, or landing page copy, and whenever asked to humanize or de-slop copy or check whether it sounds machine-written. Skip it for conversational replies and scratch text. Also load it for batch checks over a glob or folder of drafts kept outside a repository, which rewrite failures and hold uncertain files for review.
---

# What this kit adds to SlopMonster

This skill is upstream SlopMonster by Jack Roberts (MIT), at the commit recorded in `UPSTREAM_COMMIT.txt`, plus a second scoring pass that upstream does not have. Run both passes in this order: deslop, then judgecheck, then rewrite, then both again.

```bash
python tools/deslop.py draft.md                       # regex, free, instant
python tools/judgecheck.py draft.md --kind repo --data-class public --audience player --surface README
```

`judgecheck.py` exits 0 when the text is clear, 1 for a prose hold, and 2 for an infrastructure problem (the judge is down, the answer is malformed or empty, or the tool crashed). `--json` prints the same decision and exits with the same code.

Three mechanical checks run on any text at any length: the character check (Unicode categories, with code removed and arrows allowed), the hard-wrap check, and the hard regex tier (the word "real", promised restraint, "not just X but Y", and attribution trailers). They live in `tools/mechanical.py`, which `check_passage.py` also uses. `--no-wrap-check` skips the hard-wrap check for legacy sweeps of wrapped Markdown, and `deslop.py --plain` prints the text the regexes see. Run the tests with `python -I tools/test_phase0.py`.

Pass `--kind`, `--data-class`, `--audience`, and `--surface` on every run. The kinds are `repo`, `issue`, `message`, `public`, and `marketing`. For a direct reply, pass the incoming message with `--replying-to <file>`.

With the default off adapter, `judgecheck.py` runs the mechanical checks only, lists the semantic checks as skipped, and reports a mechanical-only verdict. To run the semantic pass, configure a judge as described in docs/judge-and-models.md at the repository root. Private (non-public) data classes may use only the off adapter or a chat-completions server on a loopback address.

Documentation and messages get different question sets. The stock-phrase questions for messages apply only to `message` and `public`. `slop_severity` and the house `reads_as_ai` answer appear as notes.

**Why the second pass exists.** deslop matches strings, which leaves it two blind spots that matter more than anything in its catalogue.

- It scores generic, hollow, average prose 5/5 CLEAN, because none of the catalogue words appear in it. In a measured test, two drafts of the same paragraph, one specific and one bland, both scored 5/5 in deslop, while judgecheck scored them 0.07 and 2.38.
- Its rule-of-three check fires on any three-item list, so technical documentation trips it constantly. The semantic pass takes each flagged tricolon and rules on whether it is rhetorical.

Treat a deslop score below 5 as a list of candidates for judgecheck to rule on. Leave a tricolon that deslop flagged alone until judgecheck has called it rhetorical.

**House rules that judgecheck enforces and no off-the-shelf linter knows:**

- Code, without a model, checks for em dashes, en dashes, curly quotes, and ellipsis characters. The limit is zero anywhere in the text, where upstream allows one per 700 words. Reword an em dash away. Swapping in a comma keeps the sentence shape, and the shape is what gives the sentence away.
- Repo prose states facts and never narrates who decided what. This check runs on `--kind repo` only, because it fires on ordinary first-person writing to a person, and telling the model to skip non-documentation text does not reliably stop it: with an explicit escape clause in the question, it still scored 0.59 on a feedback sample. Code applies the scope, since code knows where the text is going.
- Feedback and replies answer the idea in the first person and do not review the reader's contribution as an object.
- The gate checks hard wraps for every kind. `message` and `public` allow a short sign-off. Use `--no-wrap-check` for legacy sweeps.

**Guard lessons:**

- A guard that matches literal word forms is easy to bypass. The kit's `deslop.py` carries local extensions: explicit inflections for its vocabulary, phrase, and proof-noun lists. When you update from upstream, re-apply them and run `python tools/test_deslop.py`, which covers four inflection cases. These words stay literal because wider stems collide with ordinary words: crafted, curated, harnessing, landscaped, landscaping. Apply the same check to `judgecheck.py` and to any hook regex that matches a word list.
- A broadened guard needs a before-and-after delta over the same fixed corpus, never a verdict alone. Print per-entry counts under "before" and "after" labels.
- Check the delta tool too. For a change that only adds word forms, the after count can never be lower than the before count. If it is, look for swapped labels or another bug in the tool first.
- Write the artifact before the risky work, so a failed run leaves the draft behind.
- The "level up" vocabulary rule can fire on the literal phrase "N levels up", for example when describing folder depth. Reword the sentence instead of arguing with the rule.

Always re-run both checks on the returned copy. Before editing, establish the reader, the format, and the purpose.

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

Repo docs and in-product text go through the `prose-pass` skill instead, where a person reviews each proposal before it is applied.

This procedure runs the same checks over many files, decides for each file whether the result is clean enough to land without review, and holds the uncertain files for a person.

The batch uses the shared `tools/deslop.py`, `tools/judgecheck.py`, and `prompts/cleanse.txt` through `tools/cleanse.py`. There is no separate copy of the checkers.

### The five stages, per file, in order

```
1. RESOLVE   expand the input to a concrete file list, never a guess
2. LINT      deslop.py + judgecheck.py with job metadata   -> CLEAN or NEEDS-FIX
3. REWRITE   touch only the flagged spans, in the working session
4. CLEANSE   second pass by another reader, then re-lint   -> CONFIDENT or STILL-FLAGGED
5. LAND      CONFIDENT writes to disk; STILL-FLAGGED goes to review as a diff
```

#### Stage 1: Resolve the file list

Expand the requested glob, directory, or file list, and list the resolved paths back to the user before Stage 2. Never assume the count or the set.

Pick `--kind` for each file from what the file is, instead of one default for the whole sweep:

| File is a... | `--kind` |
|---|---|
| README, dev doc, changelog entry, code comment, commit message | `repo` |
| Email, direct reply to a person, feedback | `message` |
| Reddit/Discord post, blog post, release announcement | `public` |
| Landing page copy, store listing | `marketing` |

If a batch mixes kinds and the path does not make the kind obvious, ask the user once instead of guessing for the whole set.

#### Stage 2: Lint every file

Run both checkers on each resolved path, where `<skill-folder>` is the skill's folder:

```bash
python <skill-folder>/tools/deslop.py <path>
python <skill-folder>/tools/judgecheck.py <path> --kind <kind> --data-class <class> --audience <audience> --surface <surface>
```

A file is CLEAN only when judgecheck completes, no house-style rule holds, the verdict line reads `clear to ship`, and one of these is true:

- deslop scores 5/5.
- deslop's only hits are `rule-of-three` flags, and judgecheck ruled every one of them a plain list (0 "as slop").

A mechanical-only result means the semantic checks were skipped. An unattended batch treats it as held for review and never as CLEAN: record the file, its scores, and the diff so a person can decide. A failed judge request also leaves the file held.

Every other file is NEEDS-FIX. That covers a literal vocabulary, phrase, or punctuation hit (a regex string match, which judgecheck does not rule on) and a house-style score over its hold threshold. Record each file's classification and its specific hits before moving on, because Stage 3 needs to know which spans to touch.

#### Stage 3: Rewrite the flagged spans

Do this in the working session. For each NEEDS-FIX file, find each span the tools flagged (grep the literal string deslop reported, and read the sentence around each judgecheck house-style hit) and rewrite only those spans. Follow SlopMonster's own rules in [Step 2: Review and rewrite](#step-2-review-and-rewrite): kill the vocabulary, kill the shape, and put a person back in. Leave the rest of the file as it was, so a file that scored 4/5 for one rule-of-three list keeps its shape everywhere else. Keep every fact, the register, and your project's house style: plain ASCII punctuation, no hard wraps, no em dashes swapped for commas, and no narrating who decided what in repo prose.

#### Stage 4: Cleanse and re-lint

The second pass is the `cleanse.py` prompt and reply flow from [Step 3](#step-3-request-a-second-editing-pass). Who supplies the second reader, a model from a different family or a person, is the user's choice. Read `notes.txt`, then run Stage 2 again on the cleansed text.

- CONFIDENT: the cleansed draft now passes Stage 2's test for CLEAN.
- STILL-FLAGGED: it does not pass after this one cleanse. The budget is one rewrite plus one cleanse, so skip a second or third pass and send the file to review.

#### Stage 5: Land it

- CONFIDENT files: write the cleansed text to disk. They need no approval, because Stage 4 already showed them clean.
- STILL-FLAGGED files: write nothing to disk. Show the reviewer the diff between the old text and the best draft reached, and say which check still flags it and with what score. The reviewer decides whether to accept it as-is, rework it, or leave the file alone.
- Never `git add`, `git commit`, or push anything this skill touches.

### Final report

Report one table with one row per file:

| Result | Meaning | Shown in the row |
|---|---|---|
| CLEAN | untouched | score line |
| FIXED | written to disk | before -> after scores |
| FLAGGED | awaiting review | diff and the check that still flags it |

Never paste a file's full content into the report. For CLEAN and FIXED rows the score line is the evidence. Show a diff only for FLAGGED rows, where the reviewer needs it to decide.
