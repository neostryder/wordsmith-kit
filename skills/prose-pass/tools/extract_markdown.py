"""Stage 1 (markdown): split documentation into heading-bounded sections for semantic triage.

    python extract_markdown.py targets.json [--root .]

targets.json:
    {"data_class": "public", "project": "<one sentence: what the project is and who reads it>",
     "targets": [{"repo": "sample-project", "file": "README.md", "audience": "player"},
                 {"repo": "sample-project", "glob": "docs/modding/*.md", "audience": "mod author"}]}

Audiences are player, mod author, contributor, legal, and community. A CHANGELOG.md contributes
only its [Unreleased] block. Writes sections.jsonl and states.jsonl into the CURRENT directory,
which is the pass's work folder.

Record shape (any other extractor, such as one for UI strings in code, must emit the same):
    {"id", "audience", "heading", "text", "prose_words", "locations": [{"repo", "file", "start", "end"}]}
start/end are 1-based inclusive line numbers; identical text in several places folds into one
record with several locations, the first canonical.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "slopmonster/tools"))
from judgecheck import judge_context, judge_text  # noqa: E402

args = sys.argv[1:]
if not args:
    sys.exit(__doc__)
CONFIG = json.load(open(args[0], encoding="utf-8"))
if CONFIG.get("data_class") != "public":
    print("extract_markdown: this workflow requires public data", file=sys.stderr)
    sys.exit(2)
ROOT = Path(args[args.index("--root") + 1]) if "--root" in args else Path(".")
OUT = Path.cwd()
PROJECT = CONFIG["project"]

HEADING = re.compile(r"^(#{1,3})\s+(.*)$")
FENCE = re.compile(r"^\s*(```|~~~)")


def targets():
    for t in CONFIG["targets"]:
        if "glob" in t:
            for p in sorted((ROOT / t["repo"]).glob(t["glob"])):
                yield t["repo"], p.relative_to(ROOT / t["repo"]).as_posix(), t["audience"]
        else:
            yield t["repo"], t["file"], t["audience"]


def unreleased_only(lines):
    """Keep only the [Unreleased] block of a changelog, as (lineno, text) pairs."""
    out, on = [], False
    for i, l in enumerate(lines):
        if l.startswith("## "):
            on = "unreleased" in l.lower()
        if on:
            out.append((i, l))
    return out


def sections(numbered):
    """Split into heading-bounded sections, tracking fences so a '#' in code is not a heading."""
    secs, path, cur, in_fence = [], [], {"path": [], "lines": []}, False
    for i, l in numbered:
        if FENCE.match(l):
            in_fence = not in_fence
        m = None if in_fence else HEADING.match(l)
        if m:
            if cur["lines"]:
                secs.append(cur)
            lvl = len(m.group(1))
            path = path[: lvl - 1] + [m.group(2).strip()]
            cur = {"path": list(path), "lines": [(i, l)]}
        else:
            cur["lines"].append((i, l))
    if cur["lines"]:
        secs.append(cur)
    return secs


def render(lines):
    """Text for the judge: code fences collapsed, everything else verbatim."""
    out, in_fence, n = [], False, 0
    prose_words = 0
    for _, l in lines:
        if FENCE.match(l):
            if in_fence:
                out.append(f"[code block, {n} lines]")
            in_fence, n = not in_fence, 0
            continue
        if in_fence:
            n += 1
            continue
        out.append(l)
        if not l.lstrip().startswith("|") and not HEADING.match(l):
            prose_words += len(re.findall(r"[A-Za-z]{2,}", re.sub(r"`[^`]*`", "", l)))
    return "\n".join(out).strip(), prose_words


def split_big(sec, limit=420):
    """Split a long section at paragraph breaks outside fences into ~limit-word chunks."""
    chunks, cur, words, in_fence = [], [], 0, False
    for i, l in sec["lines"]:
        if FENCE.match(l):
            in_fence = not in_fence
        cur.append((i, l))
        words += len(l.split())
        if not in_fence and l.strip() == "" and words >= limit:
            chunks.append(cur)
            cur, words = [], 0
    if cur:
        if chunks and sum(len(x[1].split()) for x in cur) < 80:
            chunks[-1].extend(cur)
        else:
            chunks.append(cur)
    return [{"path": sec["path"], "lines": c} for c in chunks]


def merge_small(secs, floor=60):
    out = []
    for s in secs:
        w = sum(len(l.split()) for _, l in s["lines"])
        if out and out[-1].get("_small"):
            out[-1]["lines"].extend(s["lines"])
            out[-1]["_small"] = sum(len(l.split()) for _, l in out[-1]["lines"]) < floor
            continue
        s = dict(s)
        s["_small"] = w < floor
        out.append(s)
    return out


records = {}
for repo, rel, aud in targets():
    p = ROOT / repo / rel
    if not p.exists():
        continue
    changelog = rel.endswith("CHANGELOG.md")
    surface = "changelog" if changelog else "documentation section"
    context = judge_context("repo", aud, surface)
    lines = p.read_text(encoding="utf-8").splitlines()
    numbered = unreleased_only(lines) if changelog else list(enumerate(lines))
    secs = merge_small(sections(numbered))
    for s in secs:
        for c in split_big(s):
            text, pw = render(c["lines"])
            if pw < 25:
                continue
            key = hashlib.sha1(re.sub(r"\s+", " ", text).encode()).hexdigest()[:12]
            loc = {"repo": repo, "file": rel, "start": c["lines"][0][0] + 1, "end": c["lines"][-1][0] + 1}
            if key in records:
                records[key]["locations"].append(loc)
                continue
            records[key] = {"id": key, "audience": context["intended_reader"], "kind": "repo",
                            "surface": surface, "heading": " > ".join(c["path"]) or "(top)",
                            "text": text, "prose_words": pw, "locations": [loc]}

with open(OUT / "sections.jsonl", "w", encoding="utf-8") as f, open(OUT / "states.jsonl", "w", encoding="utf-8") as g:
    for r in records.values():
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
        loc = r["locations"][0]
        context = judge_context(r["kind"], r["audience"], r["surface"])
        g.write(json.dumps({"id": r["id"], "state": {
            **context, "project": PROJECT,
            "repository": loc["repo"], "file": loc["file"],
            "section_heading": r["heading"], "section_text": judge_text("section_text", r["text"])}},
            ensure_ascii=False) + "\n")

words = sum(r["prose_words"] for r in records.values())
dupes = sum(len(r["locations"]) - 1 for r in records.values())
print(f"{len(records)} unique sections, {dupes} duplicate locations folded, ~{words} prose words")
