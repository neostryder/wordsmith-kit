"""Run with python -B -m unittest."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import seo_check as seo

SCHEMA = {"@context": "https://schema.org", "@type": "Article", "headline": "Repair a cedar gate", "datePublished": "2026-10-01", "dateModified": "2026-10-02"}
HTML = '''<!doctype html>
<html><head><title>Repair a cedar gate</title>
<meta name="description" content="The hinge screws fit a cedar gate with a split rail.">
<link rel="canonical" href="https://cedar.test/cedar-gate">
<script type="application/ld+json">SCHEMA</script>
</head><body><article><h1>Repair a cedar gate</h1>
<p>The hinge screws fit the rail.</p>
<h2>Fit the hinge</h2><p>The top screw sits above the crack.</p>
<img src="hinge.webp" alt="A hinge beside the split rail" width="640" height="480">
</article></body></html>
'''.replace("SCHEMA", json.dumps(SCHEMA))
MD = '''---
title: 'Repair a cedar gate'
description: "The hinge screws fit a cedar gate with a split rail."
slug: cedar-gate
date: 2026-10-01
updated: 2026-10-02
---
# Repair a cedar gate

The hinge screws fit the rail.

## Fit the hinge

The top screw sits above the crack.
'''


class SeoTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.real_run = subprocess.run
        self.ask = mock.patch.object(seo.judgecheck, "ask", side_effect=self.answer).start()
        self.addCleanup(mock.patch.stopall)

    def tearDown(self):
        self.directory.cleanup()
    @staticmethod
    def answer(payload, **kwargs):
        answers = {key: {"noul": 0.0} for key in payload["questions"]}
        answers["slop_severity"] = {"score": 0.0, "confidence": 1.0}
        return {"answers": answers, "usage": {"input_tokens": 1}}

    def tool_run(self, command, **kwargs):
        if Path(command[2]).name != "judgecheck.py":
            return self.real_run(command, **kwargs)
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["judgecheck.py", *command[3:]]), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            try:
                code = seo.judgecheck.main()
            except urllib.error.URLError:
                code = 1
                stderr.write("Network failed.")
        return subprocess.CompletedProcess(command, code, stdout.getvalue(), stderr.getvalue())

    def run_report(self, raw=HTML, name="cedar-gate.html", options=()):
        path = self.root / name
        path.write_bytes(raw.encode("utf-8"))
        output = io.StringIO()
        with mock.patch.object(seo.subprocess, "run", side_effect=self.tool_run), contextlib.redirect_stdout(output):
            code = seo.main([str(path), *options])
        return code, output.getvalue()

    def flags(self, raw=HTML, markdown=False, **options):
        return seo.seo_flags(seo.parse_page(raw, markdown), Path("cedar-gate.md" if markdown else "cedar-gate.html"), markdown, **options)

    def assert_rule(self, raw, rule, text=None, **options):
        findings = [item for item in self.flags(raw, **options) if item["rule"] == rule]
        self.assertTrue(findings, "Rule {} did not fire".format(rule))
        if text:
            self.assertTrue(any(text in item["reason"] for item in findings), findings)
        for item in findings:
            self.assertTrue(item["location"])
            self.assertNotIn("\n", item["reason"])

    def test_clean_html_has_no_seo_flags(self):
        self.assertEqual(self.flags(), [])

    def test_missing_title(self):
        self.assert_rule(HTML.replace("<title>Repair a cedar gate</title>", ""), 1)

    def test_empty_title(self):
        self.assert_rule(HTML.replace("<title>Repair a cedar gate</title>", "<title> </title>"), 1)

    def test_duplicate_title_fields(self):
        self.assert_rule(HTML.replace("</head>", "<title>Another gate</title></head>"), 1)

    def test_generic_title(self):
        self.assert_rule(HTML.replace("<title>Repair a cedar gate", "<title>Home"), 1, "generic")

    def test_title_keyword_repetition(self):
        self.assert_rule(HTML.replace("<title>Repair a cedar gate", "<title>Gate gate GATE"), 1, "three")

    def test_two_title_mentions_are_quiet(self):
        self.assertEqual(self.flags(HTML.replace("<title>Repair a cedar gate", "<title>Gate repair for a gate")), [])

    def test_title_length_is_warning(self):
        raw = HTML.replace("<title>Repair a cedar gate", "<title>" + "a" * 71)
        findings = self.flags(raw)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["severity"], "warning")

    def test_missing_description(self):
        self.assert_rule(HTML.replace('name="description"', 'name="other"'), 2)

    def test_stock_description_openers(self):
        for opener in ("Click here", "Learn more", "Read more", "Contact us today"):
            with self.subTest(opener=opener):
                self.assert_rule(HTML.replace("The hinge screws fit a cedar gate with a split rail.", opener + " for hinge details."), 2, "stock")

    def test_description_length_is_warning(self):
        findings = self.flags(HTML.replace("The hinge screws fit a cedar gate with a split rail.", "b" * 171))
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["severity"], "warning")

    def test_missing_h1(self):
        self.assert_rule(HTML.replace("<h1>Repair a cedar gate</h1>", ""), 3, "one H1")

    def test_multiple_h1(self):
        self.assert_rule(HTML.replace("<h2>Fit the hinge</h2>", "<h1>Fit the hinge</h1>"), 3, "one H1")

    def test_heading_skips(self):
        self.assert_rule(HTML.replace("h2>", "h3>"), 3, "skips")

    def test_first_heading_cannot_start_at_h2(self):
        self.assert_rule(HTML.replace("<h1>Repair a cedar gate</h1>", "<h2>Repair a cedar gate</h2>"), 3, "skips")

    def test_upward_heading_move_is_quiet(self):
        self.assertEqual(self.flags(HTML.replace("</article>", "<h3>Screws</h3><h2>Rails</h2></article>")), [])

    def test_slug_format_and_word_count(self):
        for slug in ("Cedar-gate", "cedar_gate", "cedar gate", "one-two-three-four-five-six", "", "-gate"):
            with self.subTest(slug=slug):
                self.assert_rule(HTML, 4, slug=slug)

    def test_slug_override(self):
        self.assertEqual(self.flags(HTML, slug="cedar-gate"), [])

    def test_five_word_slug_is_quiet(self):
        findings = self.flags(HTML, slug="one-two-three-four-five", canonical_expected="https://cedar.test/cedar-gate")
        self.assertFalse(any(f["rule"] == 4 for f in findings))

    def test_missing_canonical(self):
        self.assert_rule(HTML.replace('rel="canonical"', 'rel="alternate"'), 5)

    def test_canonical_points_elsewhere(self):
        self.assert_rule(HTML.replace("https://cedar.test/cedar-gate", "https://cedar.test/broken-rail"), 5, "slug")

    def test_malformed_canonical_is_a_flag(self):
        self.assert_rule(HTML.replace("https://cedar.test/cedar-gate", "http://[broken"), 5)

    def test_expected_canonical_mismatch_is_warning(self):
        findings = self.flags(canonical_expected="https://cedar.test/new-address")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["severity"], "warning")

    def test_expected_canonical_match(self):
        self.assertEqual(self.flags(canonical_expected="https://cedar.test/cedar-gate"), [])

    def test_image_missing_alt(self):
        self.assert_rule(HTML.replace(' alt="A hinge beside the split rail"', ""), 8)

    def test_image_empty_alt(self):
        self.assert_rule(HTML.replace('alt="A hinge beside the split rail"', 'alt=""'), 8)

    def test_decorative_empty_alt(self):
        for attribute in ('role="presentation"', 'aria-hidden="true"'):
            with self.subTest(attribute=attribute):
                raw = HTML.replace('alt="A hinge beside the split rail"', 'alt="" ' + attribute)
                self.assertEqual(self.flags(raw), [])

    def test_decorative_image_still_needs_alt_attribute(self):
        self.assert_rule(HTML.replace('alt="A hinge beside the split rail"', 'role="presentation"'), 8)

    def test_alt_keyword_repetition(self):
        self.assert_rule(HTML.replace("A hinge beside the split rail", "hinge hinge hinge"), 8, "three")

    def test_image_dimensions(self):
        for attribute in (' width="640"', ' height="480"'):
            with self.subTest(attribute=attribute):
                self.assert_rule(HTML.replace(attribute, ""), 9, "width or height")

    def test_image_extension(self):
        self.assert_rule(HTML.replace("hinge.webp", "hinge.bmp"), 9, "extension")

    def test_malformed_image_src_is_a_flag(self):
        self.assert_rule(HTML.replace("hinge.webp", "http://[broken"), 9)

    def test_allowed_image_formats_with_queries(self):
        for extension in ("png", "jpg", "jpeg", "webp", "avif", "svg", "gif"):
            with self.subTest(extension=extension):
                self.assertEqual(self.flags(HTML.replace("hinge.webp", "hinge." + extension + "?v=2")), [])

    def test_missing_schema(self):
        self.assert_rule(HTML.replace("application/ld+json", "application/json"), 10, "no JSON-LD")

    def test_malformed_json_ld(self):
        self.assert_rule(HTML.replace(json.dumps(SCHEMA), "{oops}"), 10, "does not parse")

    def test_unsupported_schema_type(self):
        self.assert_rule(HTML.replace('"@type": "Article"', '"@type": "Product"'), 10, "type")

    def test_schema_scalar_empty_list_and_bad_type(self):
        for value in ('"text"', "[]", "null", '{"@type": 42}', '{"@type": {"name": "Article"}}'):
            with self.subTest(value=value):
                self.assert_rule(HTML.replace(json.dumps(SCHEMA), value), 10)

    def test_schema_placeholders(self):
        for placeholder in ("TODO", "TBD", "lorem ipsum", "https://example.com/author", "[...]"):
            with self.subTest(placeholder=placeholder):
                value = {**SCHEMA, "author": {"name": placeholder}}
                self.assert_rule(HTML.replace(json.dumps(SCHEMA), json.dumps(value)), 10, "placeholder")

    def test_supported_schema_types(self):
        for kind in ("Article", "BlogPosting", "WebPage"):
            with self.subTest(kind=kind):
                self.assertEqual(self.flags(HTML.replace('"@type": "Article"', '"@type": "' + kind + '"')), [])

    def test_graph_and_list_schema(self):
        for schema in ([SCHEMA], {"@context": "https://schema.org", "@graph": [SCHEMA]}):
            with self.subTest(schema=schema):
                self.assertEqual(self.flags(HTML.replace(json.dumps(SCHEMA), json.dumps(schema))), [])

    def test_missing_article_dates(self):
        for key in ("datePublished", "dateModified"):
            with self.subTest(key=key):
                value = {k: v for k, v in SCHEMA.items() if k != key}
                self.assert_rule(HTML.replace(json.dumps(SCHEMA), json.dumps(value)), 22, "date")

    def test_modified_before_published(self):
        self.assert_rule(HTML.replace("2026-10-02", "2026-09-30"), 22, "earlier")

    def test_unparseable_date(self):
        self.assert_rule(HTML.replace("2026-10-02", "next Tuesday"), 22, "parseable")

    def test_page_article_dates_without_article_schema(self):
        raw = HTML.replace(json.dumps(SCHEMA), '{"@type":"WebPage"}')
        self.assert_rule(raw, 22)
        dates = '<meta property="article:published_time" content="2026-10-01"><meta property="article:modified_time" content="2026-10-02">'
        self.assertEqual(self.flags(raw.replace("</head>", dates + "</head>")), [])

    def test_nonarticle_page_does_not_need_dates(self):
        raw = HTML.replace(json.dumps(SCHEMA), '{"@type":"WebPage"}').replace("<article>", "<main>").replace("</article>", "</main>")
        self.assertEqual(self.flags(raw), [])

    def test_markdown_front_matter(self):
        self.assertEqual(self.flags(MD, markdown=True), [])

    def test_markdown_setext_headings(self):
        raw = MD.replace("# Repair a cedar gate", "Repair a cedar gate\n====================").replace("## Fit the hinge", "Fit the hinge\n-------------")
        self.assertEqual(self.flags(raw, markdown=True), [])

    def test_markdown_missing_front_matter(self):
        findings = self.flags("# Gate\n\nThe hinge screws fit the rail.\n", markdown=True)
        self.assertTrue({1, 2, 22}.issubset({f["rule"] for f in findings}))

    def test_markdown_slug_dates_and_heading_flags(self):
        raw = MD.replace("slug: cedar-gate", "slug: Cedar_Gate").replace("updated: 2026-10-02", "updated: 2026-09-01").replace("## Fit", "### Fit")
        self.assertTrue({3, 4, 22}.issubset({f["rule"] for f in self.flags(raw, markdown=True)}))

    def test_markdown_folded_description(self):
        raw = MD.replace('description: "The hinge screws fit a cedar gate with a split rail."', 'description: >\n  The hinge screws fit a cedar gate\n  with a split rail.')
        self.assertEqual(self.flags(raw, markdown=True), [])

    def test_markdown_images_and_code_fences(self):
        raw = MD + '\n![hinge hinge hinge](hinge.bmp)\n\n```html\n<h1>Ignore this heading</h1>\n```\n'
        findings = self.flags(raw, markdown=True)
        self.assertEqual({f["rule"] for f in findings}, {8, 9})

    def test_scope_refusal(self):
        for path in ("repos/site/post.html", "README.md", "CHANGELOG.md", "site/docs/post.md", "site\\docs\\post.md", "site/ReadMe-post.md"):
            with self.subTest(path=path), mock.patch.object(seo, "slop_checks") as slop, contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(seo.main([path]), 2)
                self.assertIn("only public blog posts", output.getvalue())
                slop.assert_not_called()

    def test_clean_report_exit_zero(self):
        code, output = self.run_report()
        self.assertEqual(code, 0)
        self.assertEqual(output.splitlines()[-1], "SLOP PASS")
        self.ask.assert_called_once()

    def test_seo_flags_do_not_fail_exit(self):
        code, output = self.run_report(HTML.replace('name="description"', 'name="other"'))
        self.assertEqual(code, 0)
        self.assertIn("Rule 2 | description", output)

    def test_slop_failure_order_and_exit(self):
        raw = HTML.replace("The hinge screws fit the rail.", "We leverage the hinge.").replace('name="description"', 'name="other"')
        code, output = self.run_report(raw)
        self.assertEqual(code, 1)
        self.assertLess(output.index("visible text deslop"), output.index("SEO flags"))
        self.assertLess(output.index("SEO flags"), output.index("Rule 2 |"))
        self.assertEqual(output.splitlines()[-1], seo.FAIL)

    def test_no_judge_still_checks_punctuation(self):
        code, output = self.run_report(HTML.replace("The hinge screws fit the rail.", "The hinge\u2019s screws fit the rail."), options=("--no-judge",))
        self.assertEqual(code, 1)
        self.assertIn("punctuation", output)
        self.assertIn("Semantic half skipped: --no-judge", output)
        self.ask.assert_not_called()

    def test_extra_house_punctuation_is_checked(self):
        code, output = self.run_report(HTML.replace("The hinge screws fit the rail.", "The hinge screws fit \u2705 the rail."), options=("--no-judge",))
        self.assertEqual(code, 1)
        self.assertIn("symbol or emoji", output)

    def test_arrows_are_allowed_house_punctuation(self):
        code, output = self.run_report(HTML.replace("The hinge screws fit the rail.", "The hinge screws fit \u2192 the rail."), options=("--no-judge",))
        self.assertEqual(code, 0)

    def test_no_judge_still_checks_hardwraps_for_both_kinds(self):
        for kind in ("public", "marketing"):
            with self.subTest(kind=kind):
                code, output = self.run_report(HTML.replace("The hinge screws fit the rail.", "The hinge screws\nfit the rail."), options=("--no-judge", "--kind", kind))
                self.assertEqual(code, 1)
                self.assertIn("Hard-wrapped", output)

    def test_network_failure_is_explicit_skip(self):
        self.ask.side_effect = urllib.error.URLError("offline")
        code, output = self.run_report()
        self.assertEqual(code, 0)
        self.assertIn("Semantic half skipped: network or service call failed", output)

    def test_semantic_hold_fails_gate(self):
        def held(payload, **kwargs):
            body = self.answer(payload)
            body["answers"]["claims_without_specifics"]["noul"] = 1.0
            return body
        self.ask.side_effect = held
        code, output = self.run_report()
        self.assertEqual(code, 1)
        self.assertIn("visible text semantic gate", output)
        self.assertIn("claims_without_specifics", output)

    def test_json_output_shape(self):
        code, output = self.run_report(options=("--json", "--no-judge"))
        report = json.loads(output)
        self.assertEqual(code, 0)
        self.assertEqual(list(report), ["slop", "seo", "status"])
        self.assertEqual(report["seo"]["flags"], [])
        self.assertTrue(report["slop"]["semantic"]["skipped"])
        self.assertIn("editorial review", report["seo"]["reminder"])
        self.assertEqual(report["status"], "SLOP PASS (mechanical-only)")

    def test_json_flags_have_rule_location_reason(self):
        code, output = self.run_report(HTML.replace("The hinge screws fit the rail.", "We leverage the hinge."), options=("--json",))
        report = json.loads(output)
        self.assertEqual(code, 1)
        self.assertTrue(report["slop"]["flags"])
        self.assertEqual(set(report["slop"]["flags"][0]), {"rule", "location", "reason", "severity"})

    def test_hidden_text_is_not_slop_checked(self):
        raw = HTML.replace("</head>", "<style>robust leverage</style></head>").replace("</article>", '<div hidden>robust leverage</div><script>robust leverage</script><!-- robust leverage --></article>')
        code, output = self.run_report(raw)
        self.assertEqual(code, 0, output)

    def test_metadata_does_not_trigger_prose_checks(self):
        raw = HTML.replace("Repair a cedar gate</title>", "Repair\u2019s robust gate</title>")
        code, output = self.run_report(raw, options=("--no-judge",))
        self.assertEqual(code, 0, output)

    def test_markdown_clean_report(self):
        code, output = self.run_report(MD, name="cedar-gate.md")
        self.assertEqual(code, 0, output)
        self.assertEqual(output.splitlines()[-1], "SLOP PASS")

    def test_empty_visible_page_fails_slop(self):
        code, output = self.run_report("<html><head><title>Gate</title></head><body></body></html>", options=("--no-judge",))
        self.assertEqual(code, 1)
        self.assertEqual(output.splitlines()[-1], seo.FAIL)

    def test_markdown_punctuation_survives_cleanup(self):
        code, output = self.run_report(MD.replace("The hinge screws fit the rail.", "The hinge\u2019s screws fit the rail."), name="cedar-gate.md", options=("--no-judge",))
        self.assertEqual(code, 1)
        self.assertIn("curly apostrophe", output)

    def test_no_count_floor_or_keyword_quota(self):
        code, output = self.run_report(HTML.replace("The hinge screws fit the rail.", "Screws fit."), options=("--no-judge",))
        self.assertEqual(code, 0)
        self.assertNotIn("quota", output)
        self.assertNotIn("word-count", output)

    def test_input_is_never_changed(self):
        self.run_report()
        self.assertEqual((self.root / "cedar-gate.html").read_bytes(), HTML.encode("utf-8"))

    def test_real_cli_no_judge(self):
        path = self.root / "cedar-gate.html"
        path.write_bytes(HTML.encode("utf-8"))
        result = self.real_run([sys.executable, "-B", str(seo.HERE / "seo_check.py"), str(path), "--json", "--no-judge"], capture_output=True, text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "SLOP PASS (mechanical-only)")

    def test_missing_file_exit_two(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(seo.main([str(self.root / "missing.html"), "--json"]), 2)
        self.assertIn("error", json.loads(output.getvalue()))


if __name__ == "__main__":
    unittest.main()
