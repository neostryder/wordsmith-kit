#!/usr/bin/env python3
"""Assemble a draft or rewrite brief using the prompts shipped with this kit.

    python build_brief.py --kind repo|issue|message|public|marketing \
        --data-class public|private --facts facts.md [--audience "..."] [--out brief.md]
        [--passages passages.md] [--failures failures.md]

--passages alone is the older do-over form. With --failures (the gate's named failures, mechanical lines
included) the brief becomes the do-over in the order the loop contract sets: facts and reader, then the named
failures, then the failed draft last, labelled as the version that read as machine-written. The failed draft is
left out when the passages total under DO_OVER_DRAFT_MIN words, since a short string anchors the writer to the
sentence that failed.

A missing source exits 2.
"""
import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tools.models import model_for  # noqa: E402

PROMPTS = pathlib.Path(__file__).resolve().parents[1] / "prompts"
CANNED_MAX = 10240
PROFILES = {"repo": "repo", "issue": "repo", "message": "message", "public": "message",
            "marketing": "message"}
# A caller can cache the prompt while sending a different job each time.
CACHE_BREAK = "<!-- wordsmith:cache-break -->"


def die(msg):
    sys.stderr.write("build_brief: " + msg + "\n")
    sys.exit(2)


def read(path):
    if not path.is_file():
        die("missing required source: %s" % path)
    return path.read_text(encoding="utf-8")


DO_OVER_DRAFT_MIN = 15
DO_OVER = (
    "This is a do-over. Write the item again from the facts, for the one thing this reader needs first. "
    "Do not keep the old sentence order, and do not swap a flagged word for a synonym. The notes name what "
    "failed; they are not a line-edit list. Leave a blank line between paragraphs. Return every key you were given, "
    'each as <item key="...">text</item>.'
)


def do_over_parts(facts_path, failures_path, passages_path):
    """The do-over brief tail, in contract order: facts, named failures, then the failed draft last."""
    parts = ["# Facts and surfaces\n\n" + read(facts_path)]
    parts.append("# What the gate named\n\n" + DO_OVER + "\n\n" + read(failures_path))
    if passages_path:
        draft = read(passages_path)
        if len(re.findall(r"[A-Za-z]{2,}", draft)) >= DO_OVER_DRAFT_MIN:
            parts.append("# The draft that read as machine-written (do not reuse its wording or sentence order)\n\n" + draft)
    return parts


def tail_parts(a):
    """The job half of a brief, after the cache break: facts, then (do-over) the failures and the failed draft."""
    if a.failures:
        return do_over_parts(pathlib.Path(a.facts), pathlib.Path(a.failures),
                             pathlib.Path(a.passages) if a.passages else None)
    parts = ["# Facts and surfaces\n\n" + read(pathlib.Path(a.facts))]
    if a.passages:
        parts.append(
            "# Passages to rewrite\n\nWrite each one again completely and naturally. "
            "Do not patch the old wording.\n\n" + read(pathlib.Path(a.passages))
        )
    return parts


def emit(brief, out):
    if out:
        pathlib.Path(out).write_text(brief, encoding="utf-8", newline="\n")
        print("wrote %s (%d bytes)" % (out, len(brief.encode("utf-8"))))
    else:
        sys.stdout.write(brief)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", required=True, choices=PROFILES)
    ap.add_argument("--data-class", required=True, choices=("public", "private"))
    ap.add_argument("--facts", required=True, help="file holding the facts and surfaces to write about")
    ap.add_argument("--audience", default="")
    ap.add_argument("--passages", help="file holding the draft passages to rewrite (do-over only)")
    ap.add_argument("--failures", help="file naming what the gate failed; turns the brief into the do-over form")
    ap.add_argument("--out")
    a = ap.parse_args()

    profile = PROFILES[a.kind]
    job = [CACHE_BREAK, "# Job\n\nProfile: " + profile + "\n\nData class: " + a.data_class]
    job.append("Writer model: " + model_for("drafter"))
    if a.audience:
        job.append("# Audience\n\n" + a.audience)
    base = read(PROMPTS / (profile + ".system.md"))
    if len(base.encode("utf-8")) > CANNED_MAX:
        die("canned prompt for %s is over %d bytes" % (profile, CANNED_MAX))
    emit("\n\n".join([base.strip(), *job, *tail_parts(a)]) + "\n", a.out)


if __name__ == "__main__":
    main()
