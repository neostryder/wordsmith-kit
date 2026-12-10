# Getting started

This guide takes one passage from an empty facts file to text that has passed the gate, running each step by hand. Later sections cover sweeping old Markdown, adding a second-reviewer pass, and installing the two skills where your assistant can read them. Run every command from the repository root unless a step says otherwise. Python 3 and the standard library are all you need.

> [!NOTE]
> The kit prepares prompts and checks text. Nothing in it calls a writer model for you. You send each brief to your writer however you normally do, then bring the reply back to the gate.

## 1. Write the facts file

Create `facts.md` and put in it everything the text must say: what the thing does, commands, paths, versions, URLs, and limits. The writer works only from this file, and it must keep every number, version, path, URL, and code span exactly as written here. If a fact is missing from the file, it will be missing from the text.

## 2. Build the brief

```sh
python skills/prose-pass/tools/build_brief.py --kind repo --data-class public --facts facts.md --audience player --out brief.md
```

`brief.md` contains the facts first, then the writing guide, then the rules for the kind of text you chose. Set `--kind` to one of `repo`, `issue`, `message`, `public`, or `marketing`, and set `--audience` to the person who will read the text.

## 3. Send the brief to your writer

Give `brief.md` to a strong writing model. The recommended drafter is listed in `models.json` (see [judge-and-models.md](judge-and-models.md)). Save the reply as `draft.md`.

Before you run the gate, read the reply yourself. Check that every fact from `facts.md` is present and that the text ends where it should.

## 4. Gate the draft

```sh
python skills/prose-pass/tools/check_passage.py draft.md --data-class public --kind repo --audience player --surface README
```

The gate runs mechanical checks on your machine: forbidden characters, hard line wraps, banned words and frames, and the 5-category pattern score from `deslop.py`. If a judge is configured, it then asks the judge typed questions about the draft, such as whether it reads as machine-written and whether it makes claims without specifics. With no judge configured, the result says "mechanical-only" and lists the semantic checks it skipped.

| Exit code | Meaning | What to do |
| --- | --- | --- |
| 0 | Pass | Use the text. |
| 1 | Prose hold | Do one rewrite (step 5). |
| 2 | Infrastructure | The judge was down or answered badly, or a batch is malformed. Fix that and run the gate again. The text has not been judged. |

`--audience` accepts `player`, `mod author`, `contributor`, `legal`, and `community`. The aliases `developer`, `dev`, `api`, `maintainer`, and `integrator` resolve to `contributor`. `--kind` takes the same values as `build_brief.py`.

<details>
<summary>Checking many passages at once</summary>

Pass `--batch items.jsonl` to gate several passages in one run. Each row of the JSONL file needs `id`, `text`, `kind`, `audience`, and `surface`. A malformed batch exits with status 2.

</details>

## 5. One rewrite if it fails

A failed draft gets exactly one complete rewrite from the facts, with no patching of the old text. Save what the gate flagged to a file, then build the rewrite brief with the failed draft and the failures added:

```sh
python skills/prose-pass/tools/build_brief.py --kind repo --data-class public --facts facts.md --audience player --passages draft.md --failures failures.txt --out rewrite-brief.md
```

Send `rewrite-brief.md` to the writer, save the reply as a new draft, and run the gate on it as in step 4.

## 6. Landing

If the rewrite passes, use it. If it still fails, keep the better of the two drafts and have a person read the failures before the text goes anywhere. `skills/prose-pass/tools/landing.py` picks the better of two failed drafts.

> [!TIP]
> A 5/5 from `deslop.py` means the checker found no scored matches. It does not tell you whether the text makes sense, supports its claims, or gives the reader what they came for, so read it before you use it.

## Sweeping old text

The sweep tools find the worst sections in existing Markdown and collect rewrite proposals for review.

1. **Extract.** Write a `targets.json` naming the files to sweep and run `python skills/prose-pass/tools/extract_markdown.py targets.json`. It writes `sections.jsonl` and `states.jsonl`: sections bounded by headings, about 60 to 420 words each, with code blocks collapsed, identical text folded, and exact line ranges recorded.
2. **Triage.** Run `python skills/prose-pass/tools/gate.py --judge`. It scores `states.jsonl` with the configured judge and applies the gate. A section is flagged when two strong patterns hit, when one strong pattern hits at moderate severity, or when `reads_as_ai` is 0.5 or higher. `jargon_leak` is ignored for contributor audiences.
3. **Rewrite.** Split `flagged.jsonl` into batches of about 10,000 words and fill in `skills/prose-pass/BRIEF.md` for each batch. Send the rewrites to the writer a handful of passages per call, and check every reply for passages that are missing or cut off.
4. **Collect.** Run `python skills/prose-pass/tools/collect.py --data-class public`. It parses the proposals, attaches the original lines, and flags non-ASCII punctuation, hard wraps, changed code blocks, dropped links, heading changes, and bad line ranges.

> [!IMPORTANT]
> Apply only the proposals a person has accepted.

## Second-reviewer pass

A reviewer from a different model family than the writer can give a draft another read.

```sh
python skills/slopmonster/tools/cleanse.py draft.md > review-prompt.txt
```

Send `review-prompt.txt` to the reviewer and save its reply as `review-reply.txt`. Then split the reply into edited copy and change notes:

```sh
python skills/slopmonster/tools/cleanse.py --reply review-reply.txt > cleansed.md 2> notes.txt
```

The edited copy goes to standard output and the notes to standard error. Run `deslop.py` and `judgecheck.py` on `cleansed.md` afterward:

```sh
python skills/slopmonster/tools/deslop.py cleansed.md
python skills/slopmonster/tools/judgecheck.py cleansed.md --kind public --data-class public --audience community --surface "blog post"
```

A second model gives you another pass, and the result is not always better writing. Compare `cleansed.md` with the draft for changed facts and lost context.

## Installing the skills

Each folder under `skills/` is a skill: `skills/prose-pass/` and `skills/slopmonster/`. Copy or link each folder into the folder your assistant reads skills from. That path differs from tool to tool, so check your tool's documentation for it. The assistant reads `SKILL.md` in each folder for its instructions, and the tools run from inside the folder.
