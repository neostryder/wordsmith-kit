"""Prose kit 2.0 Phase 1 tests: the loop contract (landing, protected spans, writer reply checks).
Run: python tools/test_landing.py"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import landing  # noqa: E402


def counts(**kw):
    base = {f: 0 for f in landing.RANK_FIELDS}
    base.update(kw)
    return base


class ProtectedSpans(unittest.TestCase):
    def test_changed_placeholder_is_a_fact_failure(self):
        src = "Saved {count} files to %s in v1.2.3."
        self.assertEqual(landing.protected_diff(src, "Saved {count} files to %s in v1.2.3."), [])
        bad = landing.protected_diff(src, "Saved {total} files to %s in v1.2.3.")
        self.assertTrue(any("{count}" in b for b in bad) and any("{total}" in b for b in bad))

    def test_each_span_kind_is_protected(self):
        for span in ("`code span`", "https://example.com/a?b=1", "sample\\folder\\x.txt", "tools/skills/x",
                     "{{name}}", "%d", "%1$s", "<b>", "</b>", "\\n", "12", "3.5", "v4.0", "50%"):
            text = "Use " + span + " here."
            self.assertIn(span, landing.protected_spans(text), span)
            self.assertTrue(landing.protected_diff(text, "Use it here."), span)

    def test_numbers_inside_other_spans_are_not_double_counted(self):
        spans = landing.protected_spans("See v1.2.3 and `a 12 b` and work/app/v2/file and https://example.com/3.")
        self.assertEqual(sum(spans.values()), 4)

    def test_added_span_fails_too(self):
        self.assertTrue(landing.protected_diff("Done.", "Done in 3 steps."))

    def test_required_spans_for_a_new_draft(self):
        self.assertEqual(landing.protected_diff(None, "Set `autosave` to 5.", ["`autosave`", "5"]), [])
        self.assertTrue(landing.protected_diff(None, "Turn on autosave.", ["`autosave`"]))

    def test_check_unit_fails_on_a_changed_placeholder(self):
        import check_passage
        unit = {"key": "a", "text": "Saved {total} files", "audience": "player", "surface": "status",
                "items": [("a", "Saved {total} files")], "meta": {"a": {"source": "Saved {count} files"}}}
        out = check_passage.check_unit(unit, "a project", "repo", data_class="public")
        self.assertFalse(out["pass"])
        self.assertEqual(out["counts"]["facts"], 2)
        self.assertTrue(any(i.startswith("fact:") for i in out["items"]["a"]))


class Landing(unittest.TestCase):
    def test_rewrite_with_a_changed_placeholder_loses_to_the_first_draft(self):
        first = counts(held=1, strong=1, max_pattern=0.8)
        second = counts(facts=1)
        d = landing.choose(first, second, file="a.md")
        self.assertEqual(d["land"], "first")

    def test_double_failure_with_an_em_dash_never_lands(self):
        first = counts(mechanical=1)
        second = counts(mechanical=1, held=2)
        d = landing.choose(first, second, file="a.md")
        self.assertIsNone(d["land"])
        self.assertIsNotNone(d["alert"])

    def test_hard_rule_hit_never_lands_even_with_the_better_score(self):
        d = landing.choose(counts(hard=1), counts(held=3, strong=2, max_pattern=0.9), file="a.md")
        self.assertEqual(d["land"], "second")

    def test_lower_rank_lands_above_the_floor_and_ties_keep_the_first(self):
        d = landing.choose(counts(held=2), counts(held=1), file="a.md")
        self.assertEqual(d["land"], "second")
        d = landing.choose(counts(held=1, reads_as_ai=0.6), counts(held=1, reads_as_ai=0.6), file="a.md")
        self.assertEqual(d["land"], "first")

    def test_a_pass_lands_without_an_alert(self):
        d = landing.choose(counts(), counts(held=1), file="a.md", passed=(True, False))
        self.assertEqual((d["land"], d["alert"]), ("first", None))
        d = landing.choose(counts(held=1), counts(), file="a.md", passed=(False, True))
        self.assertEqual((d["land"], d["alert"]), ("second", None))

    def test_alert_carries_the_file_and_both_rank_tuples(self):
        d = landing.choose(counts(held=2, max_pattern=0.8), counts(mechanical=1), file="docs/a.md")
        a = d["alert"]
        self.assertEqual(a["file"], "docs/a.md")
        self.assertEqual(a["first_rank"], (0, 0, 0, 2, 0, 0.8, 0))
        self.assertEqual(a["second_rank"], (0, 1, 0, 0, 0, 0, 0))
        text = landing.alert_text(a)
        self.assertIn("docs/a.md", text)
        self.assertIn(str(a["first_rank"]), text)
        self.assertIn(str(a["second_rank"]), text)

    def test_rank_order_puts_facts_first(self):
        self.assertLess(landing.rank(counts(held=9)), landing.rank(counts(facts=1)))
        self.assertLess(landing.rank(counts(facts=1)), landing.rank(counts(facts=2)))


class WriterReply(unittest.TestCase):
    ITEMS = '<item key="a">One.</item>\n<item key="b">Two.\n\nThree.</item>'

    def test_whole_reply_is_ok(self):
        r = landing.parse_writer_reply(self.ITEMS, ["a", "b"], "end_turn", "expected-model", "expected-model")
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["items"]["b"], "Two.\n\nThree.")

    def test_missing_key_is_detected(self):
        r = landing.parse_writer_reply(self.ITEMS, ["a", "b", "c"], "end_turn")
        self.assertEqual((r["status"], r["missing"]), ("keys", ["c"]))

    def test_extra_key_is_detected(self):
        r = landing.parse_writer_reply(self.ITEMS, ["a"], "end_turn")
        self.assertEqual((r["status"], r["extra"]), ("keys", ["b"]))

    def test_max_tokens_is_truncation_not_a_rewrite(self):
        r = landing.parse_writer_reply('<item key="a">One.</item>\n<item key="b">Tw', ["a", "b"], "max_tokens")
        self.assertEqual((r["status"], r["split"]), ("truncated", True))
        self.assertEqual(landing.split_batch(["a", "b", "c"]), [["a"], ["b", "c"]])
        self.assertEqual(landing.split_batch(["a"]), [["a"]])

    def test_wrong_model_and_empty_reply(self):
        r = landing.parse_writer_reply(self.ITEMS, ["a", "b"], "end_turn", "other-model", "expected-model")
        self.assertEqual(r["status"], "model")
        self.assertEqual(landing.parse_writer_reply("sorry", ["a"], "end_turn")["status"], "empty")


class DoOverBrief(unittest.TestCase):
    def test_order_and_short_draft_omission(self):
        import build_brief as b
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "f.md").write_text("FACTS-HERE", encoding="utf-8")
            (d / "x.md").write_text("FAILURES-HERE", encoding="utf-8")
            (d / "long.md").write_text("word " * 20, encoding="utf-8")
            (d / "short.md").write_text("two words", encoding="utf-8")
            full = "\n".join(b.do_over_parts(d / "f.md", d / "x.md", d / "long.md"))
            self.assertLess(full.index("FACTS-HERE"), full.index("FAILURES-HERE"))
            self.assertLess(full.index("FAILURES-HERE"), full.index("machine-written"))
            self.assertIn("do-over", full)
            short = "\n".join(b.do_over_parts(d / "f.md", d / "x.md", d / "short.md"))
            self.assertNotIn("machine-written", short)
            self.assertNotIn("two words", short)


if __name__ == "__main__":
    unittest.main(verbosity=1)
