"""The loop contract: which version of a passage may land, what the writer must keep, and whether the writer's reply is whole.

Three pieces, all deterministic, shared by every caller of the gate:

    protected_diff(source, candidate)   C12: numbers, versions, paths, URLs, backticked spans, placeholders, tags
                                        and \\n must survive a rewrite unchanged; a mismatch is a fact failure.
    rank(counts) / choose(first, second)  C9: one total order for "better", with a floor.
    parse_writer_reply(...)             C11: the key set sent is the key set returned, a max_tokens stop is a split
                                        and not a rewrite, and the model id is the one the route promises.

The rule, in one place (WRITING.md and SKILL.md point here): only passing text lands. When the original draft and
its one rewrite both fail, a version with a fact failure, a mechanical issue or a hard-rule hit never lands, whatever
its score. Above that floor the lower rank lands (ties keep the first draft) and the alert names the file, both rank
tuples and the failures. When neither version clears the floor, nothing lands and the alert says so.

`counts` is the dict check_passage emits per unit under "counts": facts, mechanical, hard, held, strong, max_pattern,
reads_as_ai. Lower is better in every field.
"""
import json
import re
from collections import Counter

RANK_FIELDS = ("facts", "mechanical", "hard", "held", "strong", "max_pattern", "reads_as_ai")
FLOOR_FIELDS = ("facts", "mechanical", "hard")  # a nonzero value in any of these keeps a version out of the file

# ---------------------------------------------------------------- C12 protected spans

# One alternation so spans never overlap: a number inside a path, URL, version or backticked span belongs to that span.
_SPAN = re.compile("|".join((
    r"(?P<code>`[^`\n]+`)",
    r"(?P<url>https?://[^\s<>)\]\"']+)",
    r"(?P<tag></?[A-Za-z][A-Za-z0-9:-]*(?:\s[^<>]*)?/?>)",
    r"(?P<braces>\{\{[^{}\n]+\}\}|\{[A-Za-z0-9_.:-]+\})",
    r"(?P<printf>%(?:\d+\$)?[-+ 0#]*\d*(?:\.\d+)?[sdifxXcu%])",
    r"(?P<newline>\\n)",
    r"(?P<path>[A-Za-z]:[\\/](?:[\w.~-]+[\\/])*[\w.~-]+/?|[\w.~-]+(?:[\\/][\w.~-]+)+/?)",
    r"(?P<version>\bv?\d+\.\d+(?:\.\d+){0,2}(?:-[\w.]+)?\b)",
    r"(?P<number>(?<![\w.])\d[\d,]*(?:\.\d+)?%?)",
)))


def protected_spans(text):
    """Multiset of the spans a rewrite may not change: numbers, versions, paths, URLs, backticked code, {name},
    {{x}}, %s and friends, HTML or XML tags, and the two characters backslash-n."""
    return Counter(m.group(0) for m in _SPAN.finditer(text or ""))


def protected_diff(source=None, candidate="", protected=None):
    """Fact failures for one item, as readable lines (empty list = fine).
    `source` is the existing string being replaced: the candidate must carry the same multiset of spans.
    `protected` is a list of spans a new draft must contain (taken from the brief's facts): each must appear."""
    problems = []
    got = protected_spans(candidate)
    if source is not None:
        want = protected_spans(source)
        for span, n in sorted((want - got).items()):
            problems.append(f"protected span dropped: {span}" + (f" (x{n})" if n > 1 else ""))
        for span, n in sorted((got - want).items()):
            problems.append(f"protected span added: {span}" + (f" (x{n})" if n > 1 else ""))
    for span, n in sorted((Counter(protected or []) - got).items()):
        problems.append(f"required span missing: {span}")
    return problems


# ---------------------------------------------------------------- C9 landing

def rank(counts):
    """The total order for 'better' (lower is better): fact or token failures, mechanical issues, hard-rule hits,
    held candidate rules, strong patterns, max pattern probability, reads_as_ai."""
    return tuple(counts.get(f, 0) for f in RANK_FIELDS)


def above_floor(counts):
    return all(counts.get(f, 0) == 0 for f in FLOOR_FIELDS)


def _failures(counts):
    return {f: counts.get(f, 0) for f in RANK_FIELDS if counts.get(f, 0)}


def choose(first, second, file=None, passed=(False, False)):
    """Landing decision for the original draft and its one rewrite.
    `first` and `second` are `counts` dicts; `passed` says whether each cleared the whole gate.
    Returns {"land": "first" | "second" | None, "reason", "alert": None | {...}}.
      - a version that passed lands (the rewrite only exists because the first failed, so second wins when both pass);
      - both failed: each version above the floor competes on rank, ties keep the first; a version below the floor
        never lands; when neither is above the floor nothing lands.
    Every double failure alerts with the file, both rank tuples and the named failures."""
    r1, r2 = rank(first), rank(second)
    if passed[0]:
        return {"land": "first", "reason": "first draft passed", "alert": None}
    if passed[1]:
        return {"land": "second", "reason": "rewrite passed", "alert": None}
    eligible = [(r, w) for r, w, c in ((r1, "first", first), (r2, "second", second)) if above_floor(c)]
    if eligible:
        land = min(eligible, key=lambda e: (e[0], e[1] != "first"))[1]
        reason = "both failed the gate; the lower-ranked version above the floor lands"
    else:
        land = None
        reason = "both failed and neither clears the floor (a fact, mechanical or hard-rule failure); nothing lands"
    alert = {"file": file, "first_rank": r1, "second_rank": r2, "fields": RANK_FIELDS,
             "first_failures": _failures(first), "second_failures": _failures(second),
             "landed": land, "reason": reason}
    return {"land": land, "reason": reason, "alert": alert}


# ---------------------------------------------------------------- C11 writer reply

_ITEM = re.compile(r'<item\s+key="([^"]+)"\s*>\n?(.*?)\n?</item>', re.S)


def parse_writer_reply(text, sent_keys, stop_reason=None, model=None, expected_model=None):
    """Split a writer reply into items and decide whether it is whole.
    Returns {"status", "items", "missing", "extra", "split"}.
    status: "ok"; "truncated" (stop_reason max_tokens: split the batch and retry, not a rewrite);
    "keys" (the returned key set differs from the sent set); "model" (wrong model id); "empty".
    Truncation is checked first because a cut-off reply is expected to be missing its tail."""
    sent = list(sent_keys)
    items = {k: v for k, v in _ITEM.findall(text or "")}
    got = set(items)
    out = {"status": "ok", "items": items, "missing": [k for k in sent if k not in got],
           "extra": sorted(got - set(sent)), "split": False}
    if stop_reason == "max_tokens":
        out["status"], out["split"] = "truncated", True
        out["items"] = {k: v for k, v in items.items() if k in set(sent)}
        return out
    if expected_model and model and model != expected_model:
        out["status"] = "model"
        return out
    if not items:
        out["status"] = "empty"
        return out
    if out["missing"] or out["extra"]:
        out["status"] = "keys"
    return out


def split_batch(keys):
    """Halves for a retry after a truncated reply; a single key cannot be split further."""
    keys = list(keys)
    if len(keys) < 2:
        return [keys]
    mid = len(keys) // 2
    return [keys[:mid], keys[mid:]]


def alert_text(alert):
    """One alert body with the file, both rank tuples with their field names, and the named failures."""
    names = ", ".join(alert["fields"])
    return ("prose gate double failure: {file}\n  rank fields: {names}\n  first draft: {a} failures {fa}\n  rewrite: {b} "
            "failures {fb}\n  landed: {land}. {reason}").format(
                file=alert.get("file"), names=names, a=alert["first_rank"], fa=json.dumps(alert["first_failures"]),
                b=alert["second_rank"], fb=json.dumps(alert["second_failures"]),
                land=alert["landed"] or "nothing", reason=alert["reason"])
