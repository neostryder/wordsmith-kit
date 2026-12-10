"""The typed question set for the AI-slop triage. One reviewable file: every category,
its definition, what it is not, and examples. Writes questions.json."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "slopmonster/tools"))
from judgecheck import JUDGE_DATA_INSTRUCTION  # noqa: E402

# Multi-label: one Noul per category, since a section can carry several at once.
CATEGORIES = {
    "negation_framing": {
        "what": "Defines something by first saying what it is NOT, then what it is: 'X is not Y. It is Z.', 'This is a decision, not an unfinished feature', 'not A but B', 'rather than' used as a reflex, 'It isn't just X, it's Y'.",
        "not_for": "A single plain negative fact the reader needs, such as 'Saves are not uploaded' or 'This mod does not change combat.'",
        "examples": ["It is not a debug hatch. Every read goes through a read-only API.",
                     "That is a decision rather than an unfinished feature."],
    },
    "aphoristic_closer": {
        "what": "A punchy, quotable sentence that states the moral or significance of the paragraph, usually at its end: 'That is the property worth protecting.', 'which is the whole point', 'and that is what makes it work', 'Nothing more, nothing less.'",
        "not_for": "An ordinary final sentence that adds a new concrete fact or instruction.",
        "examples": ["That is the property worth protecting."],
    },
    "deliberation_trace": {
        "what": "Text that reads like meeting minutes or governance records rather than a description of the software: 'ratified', 'decided', 'design of record', 'source of truth', 'decision 18', 'was chosen', 'the requirement', 'per the ruling', 'STATUS:' banners, citing internal planning documents as the authority for a fact, or mentioning who asked for something.",
        "not_for": "A plain statement of how the software behaves, or a changelog date on a release.",
        "examples": ["It is NOT part of the parity tag, so it exists ONLY as a mod (PORT_PLAN.md decisions 18 and 26).",
                     "STATUS: DESIGN OF RECORD + CHANGELOG. This page is the source of truth."],
    },
    "defensive_justification": {
        "what": "Pre-empting objections nobody raised, or over-insisting that a choice was intentional: 'deliberately', 'on purpose', 'by design', 'this is intentional', 'there is no X to get wrong', long justifications of why a rule exists when the reader only needs the rule.",
        "not_for": "A short, useful reason that helps the reader act, such as why a setting must be restarted.",
        "examples": ["Two things, and they are deliberately separate.",
                     "There is no server, no telemetry and no consent prompt to get wrong."],
    },
    "emphasis_inflation": {
        "what": "Shouting and intensifying: words in ALL CAPS for stress (NOT, ONLY, NEVER), heavy bold or italics across ordinary phrases, and intensifiers like 'exactly', 'actually', 'genuinely', 'truly', 'real', 'every single'.",
        "not_for": "Acronyms, file names, key names, or one bolded warning where missing it would cost the reader something.",
        "examples": ["It ships as a STANDALONE pack. The mod DECLARES its fixes.", "the copy that actually arrived"],
    },
    "setup_reveal": {
        "what": "Staged reveals that build suspense before a point: 'Two things:', 'Here is the catch:', 'The short version:', 'The result?', label-then-colon sentences ('The fix: ...'), a rhetorical question answered in the next sentence, or 'X. That is Y.' drumbeats.",
        "not_for": "A colon introducing an actual list or a code sample.",
        "examples": ["The short version: it installs itself.", "Why does this matter? Because saves are real files."],
    },
    "signposting_meta": {
        "what": "The text talks about itself instead of the subject: 'This page describes', 'This document is', 'Below you will find', 'See X at the bottom, which is short because...', 'In this section', 'As noted above', 'Why this page exists'.",
        "not_for": "A single link or cross-reference that sends the reader to the right place.",
        "examples": ["This page is the source of truth and public changelog for it.",
                     "See 'If an uploader is ever added' at the bottom, which is short because the bundle was built so it could be."],
    },
    "puffery": {
        "what": "Promotional or significance-inflating language: powerful, seamless, robust, comprehensive, rich, elegant, first-class, battle-tested, game-changing, 'a whole new way', claims of importance with nothing concrete behind them.",
        "not_for": "A measured claim backed by a number or a named feature.",
        "examples": ["a powerful, flexible modding system", "first-class support for every platform"],
    },
    "stock_ai_vocabulary": {
        "what": "Words and phrases that language models overuse: ensure, leverage, delve, crucial, streamline, robust, seamless, empower, navigate (figuratively), landscape, surface (as a verb), honest (applied to code or an API), load-bearing, footgun, 'whether you are X or Y', 'at its core', 'it's worth noting'.",
        "not_for": "Project terms of art used as names, such as 'seam' or 'hook' meaning a real code extension point.",
        "examples": ["would stop being a test of whether the modding API is honest", "to ensure a seamless experience"],
    },
    "list_fragmentation": {
        "what": "Structure standing in for prose: runs of bullets that each open with a bold label and a colon, headings over one or two sentences, a flowing explanation chopped into bullets, nested bullets for simple points, or tables used where a sentence would do.",
        "not_for": "Genuine reference lists: steps in order, option tables, file lists, or API members.",
        "examples": ["- **Fast:** loads quickly.\n- **Safe:** never touches saves.\n- **Simple:** one click."],
    },
    "rhythmic_parallelism": {
        "what": "Mechanical cadence: groups of exactly three (adjectives, clauses, examples), stacked sentences built on the same template, anaphora ('No server. No telemetry. No prompt.'), or every paragraph the same length and shape.",
        "not_for": "A list of three because there really are three things and they are named plainly once.",
        "examples": ["Faster, smarter, and better.", "No server. No telemetry. No prompt."],
    },
    "hedge_padding": {
        "what": "Filler caveats and qualifiers: 'Note that', 'It is important to note', 'Keep in mind', 'in practice', 'generally', 'for the most part', caveats stacked on caveats, or a warning repeated.",
        "not_for": "A real limitation stated once where the reader needs it.",
        "examples": ["Note that, in practice, this generally applies to most mods."],
    },
    "abstraction_over_specifics": {
        "what": "Talks in categories and abstract nouns where a concrete example, number, key, or menu name would serve the reader: 'various improvements', 'a range of features', 'the relevant settings', 'the surface', 'the property', 'the shape of the thing'.",
        "not_for": "An overview sentence immediately followed by the specifics.",
        "examples": ["The seam gives mods the reach they need across the relevant surfaces."],
    },
    "register_mismatch": {
        "what": "The tone departs from the expected register in `register` for the intended reader and surface. Look for legalese, forced cheer, marketing language, or an impersonal tone in a personal reply.",
        "not_for": "Plain formality in a legal document, or technical vocabulary the audience needs.",
        "examples": ["The reader shall effect installation prior to use."],
    },
    "register_mismatch_tech": {
        "what": "The tone departs from the expected register in `register` for the technical reader and surface. Look for legalese, forced cheer, or sales language that obscures an engineering fact.",
        "not_for": "Plain reference text with precise engineering terms, identifiers, and field names.",
        "examples": ["We are thrilled to bring preference prediction to every tool!"],
    },
    "jargon_leak": {
        "what": "Internal identifiers the intended reader does not need and cannot use: source file paths, function names, internal planning-document names, decision numbers, issue numbers, test names, or implementation mechanics, in text aimed at players.",
        "not_for": "Text for mod authors or contributors that names the API, file, or command they must actually use.",
        "examples": ["(see docs/packing.md and tools/build-packs.py; PORT_PLAN.md decisions 18 and 26)"],
    },
    "redundancy": {
        "what": "Says the same thing twice: a closing summary that repeats the paragraph, 'In short' or 'In other words' restatements, the same fact given in the intro and again in the body, or a heading followed by a sentence that restates it.",
        "not_for": "A deliberate one-line summary at the top of a long reference page.",
        "examples": ["Nothing is uploaded anywhere. ... A report is a file on the player's computer, and it is never uploaded."],
    },
    "performed_rigor": {
        "what": "Conspicuous announcements of honesty, precision, or thoroughness: 'measured', 'nothing here is rounded up', 'every claim is a grep count', 'not determined', 'to be precise', 'honestly', 'the truth is', 'verified', written to sound trustworthy rather than to inform.",
        "not_for": "A plain citation or a real measurement the reader can use.",
        "examples": ["Every claim below is a grep count or a file:line citation. Nothing here is rounded up."],
    },
}

questions = {}
for name, c in CATEGORIES.items():
    questions[f"cat_{name}"] = {
        "type": "noul",
        "instructions": ("Does `section_text` show this pattern of machine-written prose clearly and more than once, "
                         "or once in a way a careful human editor would cut? Pattern: " + c["what"]),
        "criteria": {
            "true": "The pattern is present and noticeable in `section_text`. Examples: " + " | ".join(c["examples"]),
            "false": "The pattern is absent or only incidental. " + c["not_for"],
        },
    }

questions["reads_as_ai"] = {
    "type": "noul",
    "instructions": ("Would `intended_reader`, reading this where it will appear, suspect the prose was "
                     "machine-written? Judge `section_text` itself, including tone, rhythm, word choice, and "
                     "structure. Exclude code, option tables, and plain factual lists."),
    "criteria": {
        "true": "The prose has the feel of language-model output: stagey, over-emphatic, over-explained, templated, or oddly formal for the context.",
        "false": "The prose reads like a person who knows the project wrote it plainly for this reader, or there is too little prose to tell.",
    },
}

questions["severity"] = {
    "type": "score",
    "instructions": "How much would a careful human editor have to rewrite `section_text` to remove the feel of machine-written prose, keeping every fact?",
    "criteria": [
        "Nothing to change: plain, natural prose, or almost no prose at all (code, tables, lists of names).",
        "Light touch: one or two phrases or a single tic to cut; the rest reads naturally.",
        "Moderate: several sentences need rewording; the machine voice is noticeable in places.",
        "Heavy: most sentences carry the machine voice; the section needs rewriting paragraph by paragraph.",
        "Total: the section is built around the machine voice and needs rewriting from scratch around its facts.",
    ],
}

primary = {name: c["what"] for name, c in CATEGORIES.items()}
primary["none_of_these"] = "The section has no noticeable machine-written prose pattern, or is mostly code, tables, or plain lists."
questions["primary_problem"] = {
    "type": "choice",
    "instructions": "Which single pattern contributes most to any machine-written feel in `section_text`? Pick none_of_these when the prose reads naturally.",
    "criteria": primary,
}

for question in questions.values():
    question["instructions"] = JUDGE_DATA_INSTRUCTION + question["instructions"]

Path(__file__).with_name("questions.json").write_text(
    json.dumps(questions, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
print(len(questions), "questions")
