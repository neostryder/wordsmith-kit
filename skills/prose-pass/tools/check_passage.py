"""Check new prose before it is written into a repo or a product. The gate for text drafted with
WRITING.md, fast enough to run on every draft.

    python check_passage.py <file> --data-class public --kind repo --audience player --surface README
    python check_passage.py --batch items.jsonl --data-class public [--project "..."] [--workers 8]
                            [--expect id1,id2 | --expect @ids.txt]

items.jsonl: one {"id", "text", "kind", "audience", "surface"} per line. Rows can also carry "group",
"replying_to" (incoming message text), "source", or "protected". The source is the existing
string a rewrite replaces: the text must carry the same numbers, versions, paths, URLs, backticked spans,
placeholders ({name}, %s, {{x}}), tags and the characters backslash-n. `protected` lists spans a new draft must contain. A mismatch is a fact
failure (see landing.py) and fails the unit. Items sharing a "group" (one settings
screen, one error table, one dialog) are judged together as one judge state, since a two-word label
alone gives the judge too little context; each item still gets its own mechanical check. An ungrouped item
under gate.JUDGE_MIN_WORDS words skips the semantic judge; the mechanical check (characters, hard wraps)
and the hard regex tier (banned words and frames) run on every item at any length.

The semantic request combines the applicable pattern and house questions. The same request carries the
kind, surface, and register. Severity alone never fails a draft. Private jobs use a loopback judge or mechanical checks only.

Exit codes: 0 every unit passes; 1 prose hold (something to fix in the text); 2 infrastructure (the judge
was down or answered badly, or the batch itself is malformed: empty, a duplicate id, an expected id
missing, or missing profile metadata). A prose hold never hides an infrastructure failure.
"""
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent.parent / "slopmonster/tools"
sys.path.insert(0, str(HERE.parents[2]))
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(HERE))
from judge import judge  # noqa: E402
import gate  # noqa: E402
import judgecheck  # noqa: E402
import landing  # noqa: E402
import mechanical  # noqa: E402
from mechanical import InfraError  # noqa: E402

QUESTIONS = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
EXIT_PASS, EXIT_HOLD, EXIT_INFRA = 0, 1, 2

# For a non-technical reader, a parenthetical that only cites a source, like (`f1b1626f6`),
# (`catchup.text`), (#296, #297) or (upstream commit c8036c515, ...), is taken out of the text the
# pattern Nouls see, since jargon_leak otherwise fires on the citation rather than the prose around
# it. A player changelog line ending in (#296) scored jargon_leak 0.78 with it and 0.08 without; real
# leaks (a function name or source path in player text) stayed at 0.80 to 0.91. The slop and
# mechanical checks still get the full text.
CODE = r"`[^`\n]+`"
ISSUE = r"#\d+"
CITATION = re.compile(rf"\s*\(\s*(?:{CODE}(?:\s*(?:,|;|and)\s*{CODE})*|{ISSUE}(?:\s*(?:,|;|and)\s*{ISSUE})*"
                      rf"|upstream (?:commit|issue)s?\b[^)]*|upstream [0-9a-f]{{7,40}}\b[^)]*)\s*\)")

# Mirrors the "Instead" column of WRITING.md's table; keep the two in step.
FIX = {
    "negation_framing": "Say what it is; mention what it is not only when a reader would assume it.",
    "aphoristic_closer": "End on the last useful fact or instruction, not a moral.",
    "deliberation_trace": "State the behavior as a property of the software, present tense; drop who decided.",
    "defensive_justification": "Give the rule; add a reason only if it helps the reader act.",
    "emphasis_inflation": "Drop caps, extra bold and actually/exactly/genuinely.",
    "setup_reveal": "Start with the first thing; no 'Two things:' or question-then-answer.",
    "signposting_meta": "Cut the text talking about itself; just say it.",
    "puffery": "Say what it does; drop powerful/seamless/robust.",
    "stock_ai_vocabulary": "ensure->make sure, leverage->use, surface->show, load-bearing->needed.",
    "list_fragmentation": "Turn bold-label bullets into a short paragraph unless it is a genuine list.",
    "rhythmic_parallelism": "Use as many items as there are; vary sentence shape.",
    "hedge_padding": "Say it, or name the condition that applies.",
    "abstraction_over_specifics": "Name the specific thing: the file, the key, the screen.",
    "register_mismatch": "Use the register specified for this reader and surface.",
    "jargon_leak": "Use player terms; keep paths and function names for technical readers.",
    "redundancy": "Say each fact once, in the best place.",
    "performed_rigor": "Give the number and source; drop the announcement of care.",
}


def _opt(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def mechanical_issues(text, kind, meta=None):
    """Item-level checks that run at any length: banned characters, hard wraps, the hard regex tier, and (when the
    row carries `source` or `protected`) the protected-span compare. Returns (issues, mechanical, hard, facts):
    the issue lines plus the three counts that feed landing.rank."""
    issues, mech, hard, facts = [], 0, 0, 0
    for why, n in mechanical.char_issues(text):
        issues.append(f"{why} x{n}")
        mech += n
    for snippet in mechanical.hardwrap(text, kind):
        issues.append(f"hard-wrapped paragraph: one line per paragraph ({snippet})")
        mech += 1
    for h in mechanical.hard_hits(text):
        issues.append(f'{h["rule"]} "{h["snippet"]}": {h["fix"]}')
        hard += 1
    meta = meta or {}
    if text.strip() and ("source" in meta or meta.get("protected")):
        for line in landing.protected_diff(meta.get("source"), text, meta.get("protected")):
            issues.append("fact: " + line)
            facts += 1
    return issues, mech, hard, facts


def pattern_result(answers, audience, kind, words):
    flag, strong, sev, ai, cats = gate.decide(answers, audience, words, kind=kind)
    fix = {c: FIX.get(c, "") for c in strong}
    if ai >= gate.AI_FLAG:
        fix["reads_as_ai"] = "Reads as machine-written overall: name concrete things and vary sentence shape."
    return {"pass": not flag, "severity": round(sev, 2), "reads_as_ai": round(ai, 2), "fix": fix,
            "strong": len(strong), "max_pattern": max(cats.values(), default=0.0)}


def combined_check(unit, project, kind, data_class):
    audience = unit["audience"]
    questions = gate.pattern_questions(QUESTIONS, audience, kind)
    section = unit["text"]
    if kind not in judgecheck.MESSAGE_KINDS and audience not in gate.TECH:
        section = CITATION.sub("", section)

    d = judgecheck.check(unit["text"], kind, project=project, reader=audience, wrap=False,
                       data_class=data_class, surface=unit["surface"], replying_to=unit.get("replying_to"),
                       section_text=section, pattern_questions=questions)
    regex = d["regex"]
    summary = ", ".join(f"{g} {len(v)}" for g, v in regex.items()) or "clean"
    house = {"deslop": summary, "house_pass": not d["held"], "house_flags": list(d["held"]),
             "house": d["house"], "severity": d["severity"]}
    if d["judge_skipped"]:
        return {"pass": True, "skipped": d["judge_skipped"], "questions": d["skipped_questions"]}, house
    return pattern_result(d["answers"], audience, kind, gate.word_count(unit["text"])), house


def check_unit(unit, project, kind, *, data_class):
    """Return a unit verdict. Judge failures are recorded as infrastructure errors."""
    settings = judgecheck.check_data_class(data_class)
    context = judgecheck.judge_context(kind, unit.get("audience"), unit.get("surface"))
    unit = {**unit, "audience": context["intended_reader"]}
    out = {"unit": unit["key"], "items": {}}
    meta = unit.get("meta") or {}
    facts = mech = hard = 0
    for iid, t in unit["items"]:
        if not t.strip():
            out["items"][iid] = ["empty text: nothing to check"]
            mech += 1
            continue
        issues, m, h, f = mechanical_issues(t, kind, meta.get(iid))
        out["items"][iid] = issues
        mech, hard, facts = mech + m, hard + h, facts + f
    counts = {"facts": facts, "mechanical": mech, "hard": hard, "held": 0, "strong": 0, "max_pattern": 0.0,
              "reads_as_ai": 0.0}
    out["counts"] = counts
    mech_ok = not any(out["items"].values())
    words = gate.word_count(unit["text"])
    if words < gate.JUDGE_MIN_WORDS and len(unit["items"]) == 1:
        out["mechanical_only"] = True
        out["note"] = (f"under {gate.JUDGE_MIN_WORDS} words: semantic checks skipped (mechanical-only) "
                       "(group short strings to judge them together)")
        if settings.adapter == "off":
            out["judge_skipped"] = judge.OFF_NOTE
        stock = judgecheck.message_stock_hits(unit["text"], kind)
        if stock:
            out["slop"] = {"house_pass": False, "house_flags": ["message_stock: " + phrase for phrase in stock]}
            counts["held"] = len(stock)
        out["pass"] = mech_ok and not stock
        return out
    try:
        out["pattern"], out["slop"] = combined_check(unit, project, kind, data_class)
    except InfraError as exc:
        out["infra"] = str(exc)
        out["pass"] = False
        return out
    except Exception as exc:  # noqa: BLE001 - a crash is infrastructure, never a prose hold
        out["infra"] = f"{type(exc).__name__}: {exc}"
        out["pass"] = False
        return out
    # held candidates: what judgecheck held on beyond the mechanical lines already counted above
    own = ("punctuation", "hardwraps", "hard:", "empty")
    counts["held"] = sum(1 for f in out["slop"]["house_flags"] if not f.startswith(own))
    pattern = out["pattern"]
    out["mechanical_only"] = bool(pattern.get("skipped"))
    if not out["mechanical_only"]:
        counts.update(strong=pattern["strong"], max_pattern=pattern["max_pattern"],
                      reads_as_ai=pattern["reads_as_ai"])
    out["pass"] = out["pattern"]["pass"] and out["slop"]["house_pass"] and mech_ok
    return out


def read_rows(path):
    rows = []
    for n, line in enumerate(open(path, encoding="utf-8"), 1):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError as exc:
            raise InfraError(f"{path} line {n} is not JSON: {exc}") from None
        if not isinstance(r, dict) or "id" not in r or not isinstance(r.get("text"), str):
            raise InfraError(f'{path} line {n} needs an "id" and a string "text"')
        rows.append(r)
    return rows


def expected_ids(spec):
    if not spec:
        return []
    if spec.startswith("@"):
        return [l.strip() for l in open(spec[1:], encoding="utf-8") if l.strip()]
    return [i.strip() for i in spec.split(",") if i.strip()]


def build_units(rows, expect):
    if not rows:
        raise InfraError("the batch is empty: no items to check")
    seen = set()
    for r in rows:
        if r["id"] in seen:
            raise InfraError(f'duplicate id in the batch: {r["id"]}')
        seen.add(r["id"])
    missing = [i for i in expect if i not in seen]
    if missing:
        raise InfraError("expected ids missing from the batch: " + ", ".join(missing[:10]))
    units, groups = [], {}
    for r in rows:
        context = judgecheck.judge_context(r.get("kind"), r.get("audience"), r.get("surface"))
        reader, kind, surface = context["intended_reader"], context["kind"], context["surface"]
        reply = r.get("replying_to")
        if reply is not None and not isinstance(reply, str):
            raise InfraError("replying_to must be text")
        item = (r["id"], r["text"])
        meta = {k: r[k] for k in ("source", "protected") if k in r}
        unit = {"kind": kind, "audience": reader, "surface": surface, "replying_to": reply,
                "items": [item], "meta": {r["id"]: meta}}
        if not r.get("group"):
            units.append({**unit, "key": r["id"], "text": r["text"]})
            continue
        group = r["group"]
        if group not in groups:
            groups[group] = {**unit, "key": group, "surfaces": [surface]}
            continue
        g = groups[group]
        if (reader, kind) != (g["audience"], g["kind"]):
            raise InfraError("a group must have one audience and kind")
        if reply and g["replying_to"] and reply != g["replying_to"]:
            raise InfraError("a group must have one incoming message")
        g["replying_to"] = g["replying_to"] or reply
        if surface not in g["surfaces"]:
            g["surfaces"].append(surface)
        g["items"].append(item)
        g["meta"][r["id"]] = meta
    for g in groups.values():
        # Items go to the judge as a plain list. An "id: text" prefix put identifiers like "cl-296:"
        # into player text, and jargon_leak fired on them (0.83 with the ids, under 0.5 without).
        g["text"] = "\n".join(f"- {t}" for _, t in g["items"])
        g["surface"] = ", ".join(g.pop("surfaces"))
        units.append(g)
    return units


def main():
    project = _opt("--project", "an open-source project")
    data_class = _opt("--data-class", None)
    judgecheck.check_data_class(data_class)
    if "--batch" in sys.argv:
        units = build_units(read_rows(_opt("--batch", None)), expected_ids(_opt("--expect", "")))
        with ThreadPoolExecutor(int(_opt("--workers", "8"))) as ex:
            results = list(ex.map(lambda u: check_unit(u, project, u["kind"], data_class=data_class), units))
    elif len(sys.argv) > 1 and not sys.argv[1].startswith("--"):
        path = sys.argv[1]
        kind = _opt("--kind", None)
        text = judgecheck.deslop.read_utf8(path)
        reply_path = _opt("--replying-to", None)
        unit = {"key": path, "text": text, "audience": _opt("--audience", None),
                "surface": _opt("--surface", None), "items": [(path, text)],
                "replying_to": Path(reply_path).read_text(encoding="utf-8") if reply_path else None}
        results = [check_unit(unit, project, kind, data_class=data_class)]
    else:
        print(__doc__)
        return EXIT_INFRA
    infra = [r for r in results if r.get("infra")]
    ok = all(r["pass"] for r in results)
    code = EXIT_INFRA if infra else (EXIT_PASS if ok else EXIT_HOLD)
    mechanical_only = all(r.get("mechanical_only") for r in results)
    print(json.dumps({"pass": ok, "exit": code, "mechanical_only": mechanical_only,
                      "units": results}, indent=1, ensure_ascii=False))
    return code


def run():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        return main()
    except InfraError as exc:
        print(f"check_passage: infrastructure error, no verdict: {exc}", file=sys.stderr)
        return EXIT_INFRA
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"check_passage: crashed, no verdict: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_INFRA


if __name__ == "__main__":
    sys.exit(run())
