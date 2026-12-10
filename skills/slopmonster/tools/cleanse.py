"""Build a review prompt or split a review reply into copy and notes.

    python tools/cleanse.py draft.md > review-prompt.txt
    python tools/cleanse.py --reply review-reply.txt > cleansed.md 2> notes.txt

Send the prompt to a reviewer from a different family than the writer. Run
tools/models.py from the kit root for the recommendation. A path of "-" reads
standard input. Both commands use UTF-8, including with redirected streams.
"""
import argparse
import sys
from pathlib import Path

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "cleanse.txt"
NOTES_SENTINEL = "<<<SLOPMONSTER-NOTES>>>"


def split_reply(reply):
    lines = reply.splitlines()
    if NOTES_SENTINEL not in lines:
        # Keeping the reply whole avoids silently dropping its last paragraph.
        return reply, "", "WARNING: missing notes marker. Check the end of the copy before use."
    marker = lines.index(NOTES_SENTINEL)
    copy = "\n".join(lines[:marker]).rstrip("\n")
    notes = "\n".join(lines[marker + 1:]).strip("\n")
    return copy + "\n", notes, ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", default="-")
    parser.add_argument("--reply", action="store_true", help="split a reply instead of preparing a prompt")
    args = parser.parse_args()
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stderr.reconfigure(encoding="utf-8", newline="\n")
    try:
        text = sys.stdin.read() if args.path == "-" else Path(args.path).read_text(encoding="utf-8-sig")
        if not text.strip():
            print("cleanse: input is empty", file=sys.stderr)
            return 66
        if not args.reply:
            print(PROMPT.read_text(encoding="utf-8").rstrip())
            print()
            print(text, end="" if text.endswith("\n") else "\n")
            return 0
    except (OSError, UnicodeError):
        print("cleanse: could not read the UTF-8 input or prompt", file=sys.stderr)
        return 66
    copy, notes, warning = split_reply(text)
    sys.stdout.write(copy)
    if notes or warning:
        print(warning or "cleanse: what changed\n" + notes, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
