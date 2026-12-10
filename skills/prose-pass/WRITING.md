# Writing text that needs no rewrite

Read this before drafting any text that will live in a repo or a product: docs, README and changelog lines, commit messages, code comments, UI labels, settings, tooltips, help, errors, empty states, dialogs, manifest descriptions. The sweep pipeline exists for text written before this guide. New text should pass `check_passage.py` on the first try.

## Before the first word

1. **Name the reader.** Player, mod author, contributor, legal reader, community member. The same fact reads differently for each: a player needs what to press, a mod author needs the API name.
2. **Name the one thing they need first.** Usually what it does or what to do. Put it in the first sentence, or the whole string when space is tight.
3. **Name the surface and its size.** A button label has two or three words of room; a README paragraph has a few sentences. Write to the room, not past it.

## The voice

A knowledgeable person who uses and hacks on the thing, telling another person plainly. Facts first, in the order the reader needs them. Concrete nouns and verbs over abstractions. Sentences of varied length, the way people talk. If a sentence carries no fact the reader can use, leave it out.

## What not to write, and what to write instead

| Pattern | Instead |
| --- | --- |
| "X is not Y. It is Z." / "not A but B" | Say what X is. Mention what it is not only when a reader would really assume it. |
| A quotable moral closing the paragraph | End on the last useful fact or instruction. |
| Decided, ratified, design of record, per the plan, who asked | State the behavior as a property of the software, in the present tense. |
| Deliberately, by design, on purpose, pre-empting objections | Give the rule, plus a reason only when it helps the reader act. |
| ALL CAPS, bold everywhere, actually, exactly, genuinely | Plain words. Bold only a term the reader will look for. |
| "Two things:", "The short version:", a question then its answer | Start with the first thing. |
| "This page explains", "as noted above", "below you will find" | Just say it. |
| Powerful, seamless, robust, comprehensive | Say what it does and let the reader judge. |
| Ensure, leverage, surface (as a verb), load-bearing, honest API | Make sure, use, show, needed, a plain description. |
| Bold-label bullets standing in for sentences | A short paragraph, unless the items really are a list. |
| Reflexive groups of three, stacked same-shape sentences | As many items as there really are, in sentences of varied shape. |
| Hedges: may potentially, generally tends to | Say it, or say the condition ("if the mod is off"). |
| The word "real" (a real gap, the real dependency) | Cut it or name the thing. |
| A clause promising what you will not do ("I have not traced the rest, and I will not comment until I have") | State the plain fact only: "I have not traced the rest yet." |
| Abstractions: functionality, experience, capabilities | The specific thing: the save file, the map, the key. |
| Legal or design-review voice in a player doc; forced cheer | The register the reader expects on that page. |
| Source paths and function names in player text | Player terms; keep the API names for mod-author and contributor text. |
| Saying the same fact twice | Once, in the best place. |
| "Measured", "nothing here is rounded up", announcing care | Give the number and its source; skip the announcement. |

Also avoid: chains of semicolons and colons, every paragraph ending on a twist, telegraphic fragments, personified code ("the API refuses"), "a player who" and "the reader" phrasing, and clause-stacking with "which is".

## Surfaces

- **Docs and README paragraphs.** Lead with what it does or what to do; details after. One paragraph per idea, one line per paragraph (no hard wraps).
- **Changelog entries.** One line, what changed from the user's side, past tense or plain present.
- **Commit messages.** A subject naming the change; a body only for the why a future reader needs. No attribution trailers.
- **Code comments.** Why the code is this way when that is not obvious; never a restatement of the code or the history of how it was decided.
- **Buttons and menu items.** A verb and an object: "Export profile", "Reset keys". Keep it about as short as the label it replaces.
- **Settings.** The label names the thing; the description says what changes when it is on, and the default when that matters. "Show hit points above monsters. Off by default."
- **Tooltips.** One short sentence of what the control does, not a repeat of its label.
- **Error messages.** What happened, then what the reader can do, in that order. No apology, no blame, no "Oops", no stack-trace words in player text. "Could not save: the disk is full. Free some space and try again."
- **Empty states.** What would be here and how to get it. "No mods installed yet. Open the mod browser to add one."
- **Confirmation dialogs.** Name the action and its consequence, and label the buttons with the action ("Delete save", "Keep save"), not Yes and No.
- **Manifest descriptions.** One or two sentences a user scanning a list can act on: what the mod or app changes. No puffery.
- **Strings in code.** Keep placeholders, escapes, markup and keys exactly; change only the words.

## House rules

Plain ASCII punctuation: no em or en dashes, curly quotes, ellipsis character, emoji, Unicode minus or times sign in prose (an em dash gets reworded away, never swapped for a comma). No hard wraps. Repo text states facts impersonally and never shows who decided what. No mention of AI tools outside a project's AI usage disclosure file. Characters inside code, quoted source strings and glyph data stay untouched.

## The loop

1. Have the drafter listed in `models.json` draft with this guide open (see SKILL.md).
2. Check a passage with `check_passage.py <file> --data-class public --kind repo --audience player --surface README`. To check a screen or document in one batch, use `check_passage.py --batch items.jsonl --data-class public` and specify kind, audience, and surface on every row.
3. If something fails, the one rewrite is a do-over from the facts, not a line edit: the notes name what failed, and the failed draft is not the starting point. Check again.
4. A passage that fails the gate gets one full rewrite, by the same drafter. If the rewrite still fails, `tools/landing.py` decides: a version with a fact failure (a changed number, path, placeholder or code span), a mechanical issue or a hard-rule hit never lands, whatever its score; above that floor the lower rank lands (ties keep the first draft) and the alert names the file, both rank tuples and the failures. When neither version clears the floor, nothing lands and the alert says so.
