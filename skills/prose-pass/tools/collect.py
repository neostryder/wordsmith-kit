"""Stage 5: parse proposals/*.md, attach the original lines, validate mechanically, run the slop
gate on each rewrite, and write review/proposals.json for review.

    python collect.py --data-class public [--root .]

Reads flagged.jsonl and proposals/g*.md from the current directory; writes review/proposals.json
there."""
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if "--data-class" not in sys.argv or sys.argv[sys.argv.index("--data-class") + 1:][:1] != ["public"]:
    print("collect: this workflow requires --data-class public", file=sys.stderr)
    sys.exit(2)

HERE = Path.cwd()
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(".")
TOOLS = Path(__file__).resolve().parents[2] / "slopmonster/tools"
HEAD = re.compile(r"^=== PROPOSAL id=(?P<id>\S+) repo=(?P<repo>.+?) file=(?P<file>.+?) "
                  r"start=(?P<start>\d+) end=(?P<end>\d+) verdict=(?P<verdict>\S+)$")
FENCE = re.compile(r"^\s*(```|~~~)")
NON_ASCII_PUNCT = re.compile("[\u2012-\u2015\u2018-\u201f\u2026\u2212\u00d7\u2192\u2190\U0001F300-\U0001FAFF]")

flagged = {json.loads(l)["id"]: json.loads(l) for l in open(HERE / "flagged.jsonl", encoding="utf-8")}


def parse(path):
    blocks, cur, field = [], None, None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = HEAD.match(line)
        if m:
            cur = m.groupdict()
            cur["_fields"], field = {}, None
            continue
        if cur is None:
            continue
        if line.startswith("=== END"):
            cur.update({k: "\n".join(v).strip("\n") for k, v in cur.pop("_fields").items()})
            blocks.append(cur)
            cur = None
            continue
        fm = re.match(r"^--- (tells|note|proposed|anchor_refs|fact_concern)(?::\s?(.*))?$", line)
        if fm:
            field = fm.group(1)
            cur["_fields"][field] = [fm.group(2)] if fm.group(2) else []
            continue
        if field:
            cur["_fields"][field].append(line)
    return blocks


def prose_lines(text):
    out, fence = [], False
    for l in text.splitlines():
        if FENCE.match(l):
            fence = not fence
            continue
        if not fence:
            out.append(l)
    return out


def fences(text):
    out, cur, fence = [], [], False
    for l in text.splitlines():
        if FENCE.match(l):
            if fence:
                out.append("\n".join(cur))
                cur = []
            fence = not fence
            continue
        if fence:
            cur.append(l)
    return out


def hard_wrapped(lines):
    """Two consecutive plain-prose lines with no blank between them = a wrapped paragraph."""
    plain = lambda l: l.strip() and not re.match(r"^\s*([-*+>|]|#{1,6}\s|\d+[.)]\s|<|!\[|\[\^)", l)
    return any(plain(a) and plain(b) for a, b in zip(lines, lines[1:]))


def check(p):
    warn = []
    src = (ROOT / p["repo"] / p["file"]).read_text(encoding="utf-8").splitlines()
    s, e = int(p["start"]), int(p["end"])
    if not (1 <= s <= e <= len(src)):
        return ["range outside file"], ""
    orig = "\n".join(src[s - 1:e])
    if p["verdict"] != "rewrite":
        return warn, orig
    new = p.get("proposed", "")
    pl = prose_lines(new)
    if any(NON_ASCII_PUNCT.search(l) for l in pl):
        warn.append("non-ASCII punctuation in prose")
    if hard_wrapped(pl):
        warn.append("hard-wrapped paragraph")
    if fences(orig) != fences(new):
        warn.append("code block changed")
    links_o = set(re.findall(r"\]\(([^)]+)\)", orig))
    links_n = set(re.findall(r"\]\(([^)]+)\)", new))
    if links_o - links_n:
        warn.append("link dropped: " + ", ".join(sorted(links_o - links_n))[:200])
    heads_o = [l for l in src[s - 1:e] if re.match(r"#{1,6}\s", l)]
    heads_n = [l for l in new.splitlines() if re.match(r"#{1,6}\s", l)]
    if heads_o != heads_n and not p.get("anchor_refs"):
        warn.append("heading changed with no anchor_refs")
    return warn, orig


def slopgate(text, audience, surface):
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    options = {"capture_output": True, "text": True, "encoding": "utf-8", "env": env,
               "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "proposal.md"
        path.write_text("\n".join(prose_lines(text)), encoding="utf-8")
        d = subprocess.run([sys.executable, str(TOOLS / "deslop.py"), str(path)], **options)
        j = subprocess.run([sys.executable, str(TOOLS / "judgecheck.py"), str(path), "--kind", "repo",
                            "--no-wrap-check", "--json", "--data-class", "public",
                            "--audience", audience, "--surface", surface], **options)
    score = re.search(r"(\d)/5", d.stdout)
    try:
        semantic = json.loads(j.stdout)
    except Exception:
        semantic = {"error": (j.stderr or j.stdout)[-300:]}
    return {"deslop": score.group(0) if score else None, "semantic": semantic}


props = []
for path in sorted((HERE / "proposals").glob("g*.md")):
    for b in parse(path):
        b["group"] = path.stem
        props.append(b)

seen_ids = {p["id"] for p in props}
missing = [i for i in flagged if i not in seen_ids]
for i, p in enumerate(props):
    p["pid"] = f"{p['group']}-{i:03d}"
    p["warnings"], p["original"] = check(p)
    f = flagged.get(p["id"])
    p["copies"] = [l for l in f["locations"][1:]] if f else []
    p["tier"] = f["tier"] if f else "extra"
    p["judge_primary"] = f["primary"] if f else None
    p["heading"] = f["heading"] if f else None
    p["audience"] = f["audience"] if f else None
    p["surface"] = f.get("surface", "documentation section") if f else "documentation section"

rewrites = [p for p in props if p["verdict"] == "rewrite"]
with ThreadPoolExecutor(8) as ex:
    for p, g in zip(rewrites, ex.map(lambda p: slopgate(p["proposed"], p["audience"] or "",
                                                      p["surface"]), rewrites)):
        p["gate"] = g

(HERE / "review").mkdir(exist_ok=True)
(HERE / "review/proposals.json").write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
print(len(props), "blocks;", sum(p["verdict"] == "rewrite" for p in props), "rewrite,",
      sum(p["verdict"] == "keep" for p in props), "keep,", sum(p["id"] == "extra" for p in props), "extra")
print("flagged ids with no block:", len(missing), missing[:10])
print("with warnings:", sum(bool(p["warnings"]) for p in props))
for p in props:
    if p["warnings"]:
        print(" ", p["pid"], p["repo"], p["file"], p["start"], p["warnings"])
