"""The mechanical layer of the prose gate: everything a regex or a Unicode table can settle, in one place.

judgecheck.py and prose-pass's check_passage.py both import this module, so a character, a wrapped line, or a
banned word is judged the same way whichever entry point runs. No model is involved and no network is used.

    normalize(text)            meaning-free cleanup: curly quotes, NBSP and the ellipsis character
    strip_code(text)           the text without fenced blocks and inline code
    mask_code(text)            the same, with each span replaced by a neutral token so neighbors do not weld
    char_issues(text)          banned characters by Unicode category, on prose only (code is skipped)
    hardwrap(text, kind)       two consecutive plain prose lines, with structural exemptions
    hard_hits(text)            the hard regex tier: a hit holds at any length, with a fix hint

Exit-code contract for the gate scripts that use it: 0 pass, 1 prose hold, 2 infrastructure (judge timeout,
schema error, crash). InfraError is the exception that maps to 2.
"""
import re
import unicodedata


from judge.judge import InfraError


# ---------------------------------------------------------------- code spans

FENCE = re.compile(r"(?m)^[ \t]*(```|~~~).*?^[ \t]*\1[ \t]*$|```.*?```", re.S)
INLINE = re.compile(r"`[^`\n]+`")


def strip_code(text):
    """Remove fenced blocks and inline code; what is left is the prose a reader reads."""
    return INLINE.sub("", FENCE.sub("\n", text))


def mask_code(text, token=" CODE "):
    """Replace code with a neutral token so the words on either side do not weld into a false match."""
    return INLINE.sub(token, FENCE.sub("\n", text))


# ---------------------------------------------------------------- normalization

def normalize(text):
    """Deterministic, meaning-free cleanup: curly quotes to straight, NBSP to a space, the ellipsis character to
    three periods. Dashes, emoji and the other banned characters are never normalized: they fail and the writer
    rewrites the sentence."""
    return (text.replace("‘", "'").replace("’", "'").replace("“", '"').replace("”", '"')
            .replace(" ", " ").replace("…", "..."))


# ---------------------------------------------------------------- characters

# Emoji and pictograph blocks. Arrows (U+2190 to U+21FF) and box drawing are not named by the house rule and pass.
SYMBOL_RANGES = ((0x2600, 0x27BF), (0x2B00, 0x2BFF), (0x1F000, 0x1FAFF), (0x231A, 0x231B), (0x23E9, 0x23FA),
                 (0xFE0F, 0xFE0F), (0x20E3, 0x20E3))
DASH_EXTRA = {0x2212, 0x2E3A, 0x2E3B, 0xFE58, 0xFE63, 0xFF0D}


def _char_kind(ch):
    cp = ord(ch)
    if ch == "—":
        return "em dash (reword the sentence; do not swap in a comma)"
    if ch == "–":
        return "en dash (use a hyphen)"
    if cp == 0x2212:
        return "minus sign (use a hyphen)"
    if 0x2010 <= cp <= 0x2015 or cp in DASH_EXTRA:
        return "Unicode hyphen or dash (use a plain hyphen)"
    if ch in "‘’‚‛":
        return "curly apostrophe or single quote"
    if ch in "“”„‟":
        return "curly double quote"
    if ch == "…":
        return "ellipsis character (use three periods)"
    if ch == "×":
        return "multiplication sign (use x)"
    cat = unicodedata.category(ch)
    if cat == "Cf" or cp == 0xFEFF:
        return "invisible character"
    if cat in ("Zs", "Zl", "Zp") and ch != " ":
        return "odd space character"
    for lo, hi in SYMBOL_RANGES:
        if lo <= cp <= hi:
            return "symbol or emoji"
    return None


def char_issues(text):
    """[(description, count)] for banned characters in the prose; fenced blocks and inline code are skipped."""
    counts = {}
    for ch in strip_code(text):
        if ord(ch) < 0x80:
            continue
        why = _char_kind(ch)
        if why:
            counts[why] = counts.get(why, 0) + 1
    return sorted(counts.items())


# ---------------------------------------------------------------- hard wraps

COMMENT_PREFIX = ("//", "--", ";", "/*", "*/", "<!--")
LIST_OR_STRUCT = re.compile(r"^(?:[-*+•]\s|\d+[.)]\s|[|>#<]|\*(?=\s|$))")
SIGNOFF_FIRST = re.compile(r"^[A-Za-z' ]{2,24},$")


def _plain(line):
    if not line.strip() or line[0] in " \t":
        return False
    s = line.strip()
    low = s.lower()
    if LIST_OR_STRUCT.match(s) or low.startswith(COMMENT_PREFIX):
        return False
    return True


def _signoff(block):
    """A short closing block such as 'Thanks,' then a name: exempt in messages."""
    if not 2 <= len(block) <= 3:
        return False
    if not SIGNOFF_FIRST.match(block[0].strip()) or len(block[0].split()) > 3:
        return False
    return all(len(l.split()) <= 4 for l in block[1:])


def hardwrap(text, kind="repo"):
    """Snippets where two consecutive plain prose lines suggest a hard wrap. Exempt: fenced and indented code,
    comment-prefixed lines, lists, tables, quotes, headings and tags, and (messages only) a short sign-off."""
    lines = text.replace("\r\n", "\n").split("\n")
    flags, fenced = [], False
    for l in lines:
        if l.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            flags.append(False)
        else:
            flags.append(False if fenced else _plain(l))
    if kind in ("message", "public"):
        end = len(lines)
        while end and not lines[end - 1].strip():
            end -= 1
        start = end
        while start and lines[start - 1].strip():
            start -= 1
        if _signoff(lines[start:end]):
            for i in range(start, end):
                flags[i] = False
    hits = []
    for i in range(len(lines) - 1):
        if flags[i] and flags[i + 1]:
            hits.append(lines[i].strip()[-48:] + " / " + lines[i + 1].strip()[:32])
    return hits


# ---------------------------------------------------------------- hard regex tier

# A hit holds at any length: a five-word commit subject meets the same bans as a README. The registry of rules
# with a judge tier arrives later; these are the settled ones.
REAL = re.compile(r"\breal\b(?!-time\b|\s+time\b|\s+estate\b|[- ]numbers?\b)", re.I)
RESTRAINT = re.compile(r"\b(?:I|we)\s+(?:will\s+not|won't|will\s+refrain\s+from)\b[^.!?\n]{0,60}?"
                       r"\b(?:until|before|unless)\b", re.I)
NOT_JUST = re.compile(r"\bnot\s+just\b[^.!?\n]{1,80}?\bbut\b|\bnot\s+only\b[^.!?\n]{1,80}?\bbut\b", re.I)
TRAILER = re.compile(r"(?mi)^\s*co-authored-by:.*$|^.*\bgenerated with\b.*claude.*$")

HARD_RULES = (
    ("word_real", REAL, 'The word "real" reads as an AI giveaway: cut it or name the thing.'),
    ("promised_restraint", RESTRAINT, "Say only what was or was not done; drop the promise of restraint."),
    ("not_just_but", NOT_JUST, "Say what it is; drop the 'not just X, but Y' frame."),
    ("attribution_trailer", TRAILER, "Remove the attribution trailer; commits and PRs carry none."),
)


def hard_hits(text):
    """[{"rule", "snippet", "fix"}] from the hard regex tier, on prose with code removed."""
    prose = strip_code(text)
    out = []
    for rule, rx, fix in HARD_RULES:
        for m in rx.finditer(prose):
            out.append({"rule": rule, "snippet": m.group(0).strip()[:80], "fix": fix})
    return out
