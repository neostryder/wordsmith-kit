"""Stage 3: flag policy over Judge answers. Thresholds and the flag rule live here and nowhere else;
check_passage.py imports decide() so new text and sweeps share one rule, apart from short new text.

    python gate.py      (run from the work folder; reads answers.jsonl + sections.jsonl, writes flagged.jsonl)

A unit is flagged on the pattern probabilities or reads_as_ai. Severity
only decides a unit with one strong pattern, and the heavy/moderate tier.

With --judge, score states.jsonl using the kit's selected adapter and save
answers.jsonl before applying the policy. This sweep is for public text.
"""
import argparse
import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "slopmonster/tools"))
from judgecheck import MESSAGE_KINDS, TECH  # noqa: E402
from judge import judge  # noqa: E402
from mechanical import InfraError  # noqa: E402

AI_FLAG, CAT_STRONG, CAT_COUNT, PATTERN_SEV_WITH_ONE = 0.50, 0.70, 2, 1.2
PATTERN_SEV_HEAVY, CAT_HEAVY = 2.25, 3
# Two word thresholds, named by what they gate. Below JUDGE_MIN_WORDS a lone string skips the semantic judge (the
# mechanical check and the hard regex tier still run at any length); below SEV_MIN_WORDS new text skips the severity
# Score and flags on one strong pattern Noul reaching CAT_ALONE.
JUDGE_MIN_WORDS, SEV_MIN_WORDS, CAT_ALONE = 8, 40, 0.75
MESSAGE_EXCLUSIONS = {"deliberation_trace", "jargon_leak", "list_fragmentation"}


def excluded_patterns(audience, kind):
    if kind in MESSAGE_KINDS:
        return MESSAGE_EXCLUSIONS | {"register_mismatch_tech"}
    if audience in TECH:
        return {"jargon_leak", "register_mismatch"}
    return {"register_mismatch_tech"}


def pattern_questions(questions, audience, kind):
    excluded = {"primary_problem"} | {f"cat_{name}" for name in excluded_patterns(audience, kind)}
    return {k: v for k, v in questions.items() if k not in excluded}


def word_count(text):
    """The one word counter every threshold uses."""
    return len(re.findall(r"[A-Za-z]{2,}", text))


def decide(answers, audience, words=None, *, kind="repo"):
    """Judge answers for one unit -> (flag, strong patterns by strength, severity, reads_as_ai, cats).
    `words` is given only for new text; sweeps leave it out and keep the severity rule.
    Thresholds compare the unrounded probabilities (a 0.699 is not a 0.70); only the returned `cats` is rounded,
    for display. A missing answer raises InfraError."""
    excluded = excluded_patterns(audience, kind)
    raw = {k[4:]: v["noul"] for k, v in answers.items() if k.startswith("cat_") and k[4:] not in excluded}
    if kind not in MESSAGE_KINDS and audience in TECH:
        if "register_mismatch_tech" not in raw:
            raise InfraError("the judge gave no register_mismatch_tech answer for a technical audience")
        raw["register_mismatch"] = raw.pop("register_mismatch_tech")
    strong = sorted([c for c, p in raw.items() if p >= CAT_STRONG], key=lambda c: -raw[c])
    sev, ai = answers["severity"]["score"], answers["reads_as_ai"]["noul"]
    if words is not None and words < SEV_MIN_WORDS:
        one = bool(strong and raw[strong[0]] >= CAT_ALONE)
    else:
        one = bool(strong and sev >= PATTERN_SEV_WITH_ONE)
    flag = ai >= AI_FLAG or len(strong) >= CAT_COUNT or one
    return flag, strong, sev, ai, {c: round(p, 2) for c, p in raw.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--judge", action="store_true", help="score states.jsonl before flagging")
    args = parser.parse_args()
    if args.judge:
        questions = json.loads(Path(__file__).with_name("questions.json").read_text(encoding="utf-8"))
        with open("states.jsonl", encoding="utf-8") as source:
            states = [json.loads(line) for line in source if line.strip()]
        results = [{"id": row["id"], **judge.call(row["state"], questions)} for row in states]
        with open("answers.jsonl", "w", encoding="utf-8") as output:
            for result in results:
                output.write(json.dumps(result, ensure_ascii=False) + "\n")
    with open("answers.jsonl", encoding="utf-8") as source:
        results = [json.loads(line) for line in source if line.strip()]
    skipped = sum(bool(row.get("skipped")) for row in results)
    if skipped:
        print(f"Semantic triage skipped for {skipped} sections. " + judge.OFF_NOTE)
    A = {row["id"]: row["answers"] for row in results if not row.get("skipped")}
    S = {json.loads(l)["id"]: json.loads(l) for l in open("sections.jsonl", encoding="utf-8")}
    out = []
    for sid, a in A.items():
        s = S[sid]
        flag, strong, sev, ai, cats = decide(a, s["audience"], kind=s.get("kind", "repo"))
        if not flag:
            continue
        tier = "heavy" if (sev >= PATTERN_SEV_HEAVY or len(strong) >= CAT_HEAVY) else "moderate"
        prim = a["primary_problem"]["choice"].replace("register_mismatch_tech", "register_mismatch")
        if prim == "jargon_leak" and s["audience"] in TECH:
            prim = strong[0] if strong else "register_mismatch"
        out.append({**s, "severity": round(sev, 2), "reads_as_ai": round(ai, 2), "tier": tier,
                    "primary": prim, "strong": strong, "cats": {c: p for c, p in cats.items() if p >= 0.5}})
    out.sort(key=lambda r: (r["locations"][0]["repo"], r["locations"][0]["file"], r["locations"][0]["start"]))
    with open("flagged.jsonl", "w", encoding="utf-8") as f:
        for r in out: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(len(out), "flagged of", len(A), collections.Counter(r["tier"] for r in out))
    print(collections.Counter(r["primary"] for r in out).most_common())
    per = collections.Counter((r["locations"][0]["repo"], r["locations"][0]["file"]) for r in out)
    tot = collections.Counter((json.loads(l)["locations"][0]["repo"], json.loads(l)["locations"][0]["file"]) for l in open("sections.jsonl", encoding="utf-8"))
    for k in sorted(tot): print(f"{per.get(k,0):>3}/{tot[k]:<3} {k[0]} {k[1]}")
    print("words", sum(r["prose_words"] for r in out))


if __name__ == "__main__":
    try:
        main()
    except InfraError as exc:
        print(f"gate: infrastructure error: {exc}", file=sys.stderr)
        sys.exit(2)
