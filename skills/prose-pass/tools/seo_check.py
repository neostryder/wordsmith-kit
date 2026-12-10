"""Flag mechanical SEO issues after the public-copy gate; never rewrite input.

Usage: python seo_check.py page.html [--kind public|marketing] [--json] [--no-judge]
Markdown front matter supports flat scalar fields and folded or literal strings.
Cross-page uniqueness, image byte size, and editorial judgments need a reviewer.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1] / "slopmonster/tools"
sys.path.insert(0, str(TOOLS))
import deslop  # noqa: E402
import judgecheck  # noqa: E402
import mechanical  # noqa: E402

REMINDER = "Rules 12-23 (except mechanical date checks in 22) and 24-29 need editorial review; code does not judge their text."
MANUAL = "Rules 1-2 uniqueness/wording, 3 heading meaning, 4 descriptiveness, 5 publication intent, 6-7, 8 image meaning, 9 byte size, 10 truth/page fit, and 11 need editorial review."
FAIL = "SLOP FAIL: SEO edits must not ship until the gate passes"
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
BLOCK = {"article", "aside", "blockquote", "div", "footer", "header", "li", "main", "nav", "p", "section", "td", "tr"}
EXTRA_PUNCT = re.compile("[\u2012-\u2015\u2018-\u201f\u2026\u2212\u00d7\u2192\u2190\U0001F300-\U0001FAFF]")


def flag(rule, location, reason, severity="flag"):
    return {"rule": rule, "location": str(location), "reason": " ".join(str(reason).split()), "severity": severity}


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.titles = []
        self.descriptions = []
        self.canonicals = []
        self.headings = []
        self.images = []
        self.schemas = []
        self.dates = {}
        self.article = False
        self.parts = []
        self.stack = []
        self.capture = None
        self.heading = None
        self.time = None
        self.front = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        line = self.getpos()[0]
        parent_hidden = bool(self.stack and self.stack[-1][1])
        hidden = parent_hidden or tag in {"head", "script", "style", "template", "noscript", "title"} or "hidden" in a or a.get("aria-hidden", "").lower() == "true" or bool(re.search(r"(?:display\s*:\s*none|visibility\s*:\s*hidden)", a.get("style", ""), re.I))
        if tag not in VOID:
            self.stack.append((tag, hidden))
        if tag == "title":
            self.titles.append("")
            self.capture = ("title", len(self.titles) - 1)
        if tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self.schemas.append([line, ""])
            self.capture = ("schema", len(self.schemas) - 1)
        if tag == "meta":
            name = a.get("name", a.get("property", "")).lower()
            if name == "description":
                self.descriptions.append(a.get("content", ""))
            if name == "og:type" and a.get("content", "").lower() == "article":
                self.article = True
            keys = {"article:published_time": "datePublished", "date": "datePublished", "article:modified_time": "dateModified", "updated": "dateModified"}
            key = keys.get(name, a.get("itemprop"))
            if key in {"datePublished", "dateModified"}:
                self.dates[key] = a.get("content", "")
        if tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonicals.append(a.get("href", ""))
        if tag == "article" or re.search(r"(?:Article|BlogPosting)$", a.get("itemtype", "")):
            self.article = True
        if tag == "img":
            self.images.append((line, a))
        if not hidden:
            if tag in BLOCK or re.fullmatch(r"h[1-6]", tag):
                self.parts.append("\n\n")
            if tag == "br":
                self.parts.append("\n")
            if re.fullmatch(r"h[1-6]", tag):
                self.headings.append([int(tag[1]), line, ""])
                self.heading = len(self.headings) - 1
            if tag == "time" and a.get("itemprop") in {"datePublished", "dateModified"}:
                self.time = [a["itemprop"], a.get("datetime", ""), ""]

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.capture and ((tag == "title" and self.capture[0] == "title") or (tag == "script" and self.capture[0] == "schema")):
            self.capture = None
        if re.fullmatch(r"h[1-6]", tag):
            self.heading = None
        if tag == "time" and self.time:
            key, value, text = self.time
            self.dates[key] = value or text.strip()
            self.time = None
        if tag in BLOCK or re.fullmatch(r"h[1-6]", tag):
            self.parts.append("\n\n")
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.capture:
            kind, i = self.capture
            if kind == "title":
                self.titles[i] += data
            else:
                self.schemas[i][1] += data
        if not self.stack or not self.stack[-1][1]:
            self.parts.append(data)
            if self.heading is not None:
                self.headings[self.heading][2] += data
            if self.time:
                self.time[2] += data

    @property
    def visible(self):
        return "".join(self.parts).strip()


def scalar(value):
    value = value.strip()
    if value.startswith('"') and value.endswith('"'):
        try:
            return str(json.loads(value))
        except ValueError:
            return value[1:-1]
    if value.startswith("'") and value.endswith("'"):
        return value[1:-1].replace("''", "'")
    return re.split(r"\s+#", value, maxsplit=1)[0].strip()


def parse_page(raw, markdown=False):
    page = Page()
    if not markdown:
        page.feed(raw)
        page.close()
        return page
    lines = raw.splitlines(keepends=True)
    start = 0
    if lines and lines[0].strip() == "---":
        end = next((i for i in range(1, len(lines)) if lines[i].strip() in {"---", "..."}), None)
        if end is not None:
            key = None
            for line in lines[1:end]:
                match = re.match(r"^([\w-]+):\s*(.*)$", line.rstrip())
                if match:
                    key, value = match.groups()
                    page.front[key] = "" if value in {">", "|", ">-", "|-"} else scalar(value)
                elif key and line.startswith((" ", "\t")):
                    page.front[key] += " " + line.strip()
            start = end + 1
    body = "".join(lines[start:])
    # Keeping paragraph newlines lets the house gate see source hard wraps.
    unfenced = re.sub(r"(?ms)^\s*(```|~~~).*?^\s*\1[^\n]*$", "", body)
    page.feed(unfenced)
    page.article = True
    page.titles = [page.front.get("title", "")]
    page.descriptions = [page.front.get("description", "")]
    page.dates = {"datePublished": page.front.get("date", ""), "dateModified": page.front.get("updated", "")}
    body_lines = unfenced.splitlines()
    for i, line in enumerate(body_lines):
        match = re.match(r"^ {0,3}(#{1,6})\s+(.+?)(?:\s+#+)?\s*$", line)
        if match:
            page.headings.append([len(match[1]), start + i + 1, match[2]])
        elif i and re.fullmatch(r" {0,3}(?:=+|-+)\s*", line) and body_lines[i - 1].strip():
            page.headings.append([1 if line.strip()[0] == "=" else 2, start + i, body_lines[i - 1].strip()])
    page.headings.sort(key=lambda h: h[1])
    for match in re.finditer(r'!\[([^\]]*)\]\(\s*<?([^\s)>]+)>?(?:\s+"[^"]*")?\s*\)', unfenced):
        page.images.append((start + unfenced.count("\n", 0, match.start()) + 1, {"alt": match[1], "src": match[2]}))
    # Existing cleanup removes Markdown syntax; separate lines retain wrap evidence.
    page.house_text = page.visible
    page.parts = ["\n".join(deslop.markdown_prose(line) if line.strip() else "" for line in page.visible.splitlines())]
    return page


def repeated(text):
    return [word for word, count in Counter(re.findall(r"\b\w+\b", text.lower())).items() if count >= 3]


def url_parts(value):
    try:
        return urlsplit(value)
    except ValueError:
        return urlsplit("")


def schema_nodes(value):
    if isinstance(value, list):
        for item in value:
            yield from schema_nodes(item)
    elif isinstance(value, dict):
        if "@type" in value or "@graph" not in value:
            yield value
        if "@graph" in value:
            yield from schema_nodes(value["@graph"])
    else:
        yield value


def placeholder_paths(value, path="schema"):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from placeholder_paths(item, path + "." + key)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from placeholder_paths(item, "{}[{}]".format(path, i))
    elif isinstance(value, str) and re.search(r"\b(?:TODO|TBD|lorem)\b|example\.com|\[\.\.\.\]", value, re.I):
        yield path


def date_flags(values, location):
    flags, dates = [], {}
    for key in ("datePublished", "dateModified"):
        value = values.get(key)
        if not value:
            flags.append(flag(22, location + "." + key, "Article needs a published date and a modified date."))
            continue
        try:
            dates[key] = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if dates[key].tzinfo is None:
                dates[key] = dates[key].replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            flags.append(flag(22, location + "." + key, "Date is not a parseable ISO date or timestamp."))
    if len(dates) == 2 and dates["dateModified"] < dates["datePublished"]:
        flags.append(flag(22, location + ".dateModified", "Modified date is earlier than published date."))
    return flags


def seo_flags(page, path, markdown=False, slug=None, canonical_expected=None):
    flags = []
    title = " ".join(page.titles[0].split()) if page.titles else ""
    description = page.descriptions[0].strip() if page.descriptions else ""
    if not title or len(page.titles) != 1:
        flags.append(flag(1, "title", "Page needs exactly one nonempty title."))
    elif title.lower() in {"home", "welcome", "page", "new page", "untitled", "blog", "post", "index"} or title.lower() == description.lower():
        flags.append(flag(1, "title", "Title looks generic or duplicates the description; uniqueness needs review."))
    if repeated(title):
        flags.append(flag(1, "title", "A word repeats three or more times: " + ", ".join(repeated(title))))
    if len(title) > 70:
        flags.append(flag(1, "title", "Title exceeds 70 characters; length alone is advisory.", "warning"))
    if not description or len(page.descriptions) != 1:
        flags.append(flag(2, "description", "Page needs exactly one nonempty description."))
    elif re.match(r"^(?:click here|learn more|read more|contact us today)\b", description, re.I):
        flags.append(flag(2, "description", "Description opens with a stock call to action."))
    if len(description) > 170:
        flags.append(flag(2, "description", "Description exceeds 170 characters; length alone is advisory.", "warning"))
    if sum(h[0] == 1 for h in page.headings) != 1:
        flags.append(flag(3, "H1", "Page needs exactly one H1."))
    previous = 0
    for level, line, text in page.headings:
        if level > previous + 1:
            flags.append(flag(3, "line {} heading {}".format(line, text), "Heading skips down from H{} to H{}.".format(previous, level)))
        previous = level
    slug = slug if slug is not None else page.front.get("slug", path.stem)
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or len(slug.split("-")) >= 6:
        flags.append(flag(4, "slug", "Slug must use lowercase words separated by hyphens and contain fewer than six words."))
    if not markdown:
        if len(page.canonicals) != 1 or not page.canonicals[0].strip():
            flags.append(flag(5, "canonical", "HTML needs exactly one nonempty canonical link."))
        else:
            canonical = page.canonicals[0].strip()
            if canonical_expected is not None:
                if canonical != canonical_expected:
                    flags.append(flag(5, "canonical", "Canonical differs from --canonical-expected.", "warning"))
            else:
                target = url_parts(canonical)
                tail = unquote(target.path).rstrip("/").rsplit("/", 1)[-1]
                tail = re.sub(r"\.html?$", "", tail)
                if target.scheme not in {"http", "https"} or not target.netloc or tail != slug:
                    flags.append(flag(5, "canonical", "Canonical does not identify this page's slug; confirm intent with --canonical-expected."))
    for line, image in page.images:
        location = "line {} image {}".format(line, image.get("src", "(missing src)"))
        decorative = image.get("role", "").lower() == "presentation" or image.get("aria-hidden", "").lower() == "true"
        if "alt" not in image or (not image["alt"].strip() and not decorative):
            flags.append(flag(8, location, "Image needs alt text; empty alt requires role=presentation or aria-hidden=true."))
        elif repeated(image["alt"]):
            flags.append(flag(8, location, "Alt repeats a word three or more times."))
        if not image.get("width") or not image.get("height"):
            flags.append(flag(9, location, "Image lacks width or height; byte size needs separate review."))
        if Path(url_parts(image.get("src", "")).path).suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".avif", ".svg", ".gif"}:
            flags.append(flag(9, location, "Image src extension is outside png, jpg, jpeg, webp, avif, svg, gif."))
    articles = []
    page_schemas = []
    if not page.schemas and not markdown:
        flags.append(flag(10, "schema", "HTML has no JSON-LD page schema."))
    for line, source in page.schemas:
        location = "line {} JSON-LD".format(line)
        try:
            value = json.loads(source)
        except ValueError:
            flags.append(flag(10, location, "JSON-LD does not parse."))
            continue
        nodes = list(schema_nodes(value))
        if not nodes:
            flags.append(flag(10, location, "JSON-LD has no page schema object."))
        for node in nodes:
            types = node.get("@type", []) if isinstance(node, dict) else []
            types = [types] if isinstance(types, str) else types
            if not isinstance(types, list) or not any(t in {"Article", "BlogPosting", "WebPage"} for t in types if isinstance(t, str)):
                flags.append(flag(10, location + ".@type", "Schema type must include Article, BlogPosting or WebPage."))
            else:
                page_schemas.append((location, node))
                if any(t in {"Article", "BlogPosting"} for t in types if isinstance(t, str)):
                    articles.append((location, node))
        for field in placeholder_paths(value, location):
            flags.append(flag(10, field, "Schema contains a placeholder value."))
    if articles:
        for location, node in articles:
            flags.extend(date_flags({**page.dates, **node}, location))
    elif page.article:
        if page_schemas:
            for location, node in page_schemas:
                flags.extend(date_flags({**page.dates, **node}, location))
        else:
            flags.extend(date_flags(page.dates, "page"))
    return flags


def run_tool(name, path, kind):
    command = [sys.executable, "-B", str(TOOLS / name), str(path)]
    if name == "judgecheck.py":
        command += ["--kind", kind, "--data-class", "public", "--audience", "community", "--surface", "web page"]
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)


def slop_checks(text, kind, no_judge, house_text=None):
    flags = []
    house_text = text if house_text is None else house_text
    for reason, _ in mechanical.char_issues(house_text):
        flags.append(flag(23, "visible text punctuation", reason))
    for reason in mechanical.hardwrap(house_text, kind):
        flags.append(flag(23, "visible text paragraph", "Hard-wrapped prose: " + reason))
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "passage.txt"
        path.write_bytes(text.encode("utf-8"))
        d = run_tool("deslop.py", path, kind)
        if d.returncode:
            # Only stdout contains findings; stderr can contain private runtime data.
            reasons = [line.strip() for line in d.stdout.splitlines() if line.strip().startswith("\u00b7")]
            for reason in reasons or ["Deslop could not pass the visible text."]:
                flags.append(flag(23, "visible text deslop", reason.lstrip("\u00b7 ")))
        skipped = "--no-judge requested" if no_judge else None
        if not no_judge:
            try:
                j = run_tool("judgecheck.py", path, kind)
                held = [line.strip() for line in j.stdout.splitlines() if re.search(r"\b(?:HOLD|SLOP)\b", line)]
                if judgecheck.judge_adapter.OFF_NOTE in j.stdout:
                    skipped = "judge is off (mechanical-only)"
                if j.returncode and not held:
                    skipped = "network or service call failed"
                elif j.returncode:
                    for reason in held:
                        flags.append(flag(23, "visible text semantic gate", reason))
            except (OSError, subprocess.SubprocessError):
                skipped = "network or service call failed"
    return {"pass": not flags, "flags": flags, "semantic": {"skipped": skipped is not None, "reason": skipped}}


def in_scope(path):
    normalized = "/" + str(path).replace("\\", "/").lower().lstrip("/")
    resolved = "/" + path.resolve().as_posix().lower().lstrip("/")
    return not any("/repos/" in p or "/docs/" in p or "readme" in p or "changelog" in p for p in (normalized, resolved))


def ascii_text(value):
    return value.encode("ascii", errors="backslashreplace").decode("ascii")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", type=Path)
    ap.add_argument("--kind", choices=("public", "marketing"), default="public")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--slug")
    ap.add_argument("--canonical-expected")
    args = ap.parse_args(argv)
    if not in_scope(args.path):
        message = "Refused: only public blog posts and web copy are in scope; repos, README, CHANGELOG and docs paths are excluded."
        print(json.dumps({"error": message}) if args.json else message)
        return 2
    if args.path.suffix.lower() not in {".html", ".htm", ".md"}:
        print(json.dumps({"error": "Expected an HTML page or Markdown post."}) if args.json else "Expected an HTML page or Markdown post.")
        return 2
    try:
        raw = args.path.read_text(encoding="utf-8-sig")
        markdown = args.path.suffix.lower() == ".md"
        page = parse_page(raw, markdown)
        seo = seo_flags(page, args.path, markdown, args.slug, args.canonical_expected)
        slop = slop_checks(page.visible, args.kind, args.no_judge, getattr(page, "house_text", None))
    except (OSError, UnicodeError, ValueError):
        print(json.dumps({"error": "Could not read or parse the input page."}) if args.json else "Could not read or parse the input page.")
        return 2
    if slop["pass"]:
        status = "SLOP PASS (mechanical-only)" if slop["semantic"]["skipped"] else "SLOP PASS"
    else:
        status = FAIL
    report = {"slop": slop, "seo": {"flags": seo, "reminder": REMINDER, "manual_review": MANUAL}, "status": status}
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=True))
    else:
        print("SLOP")
        for item in slop["flags"]:
            print(ascii_text("Rule {rule} | {location} | {reason}".format(**item)))
        if slop["semantic"]["skipped"]:
            print("Semantic half skipped: " + slop["semantic"]["reason"])
        print("SEO flags")
        for item in seo:
            print(ascii_text("Rule {rule} | {location} | {severity}: {reason}".format(**item)))
        print(REMINDER)
        print(MANUAL)
        print(status)
    return 0 if slop["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
