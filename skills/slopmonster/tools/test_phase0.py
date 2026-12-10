"""Prose kit 2.0 Phase 0 tests: the truthful gate. Run: python -I tools/test_phase0.py
The judge is stubbed, so nothing here touches the network."""
import json
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "prose-pass/tools"))
import judgecheck  # noqa: E402
import mechanical  # noqa: E402
from mechanical import InfraError  # noqa: E402


def clean_judge(payload):
    """A well-formed judge response in which nothing is wrong."""
    answers = {}
    for key, q in payload["questions"].items():
        t = q.get("type")
        if t == "noul":
            answers[key] = {"noul": 0.02}
        elif t == "score":
            answers[key] = {"score": 0.3, "confidence": 0.9}
        else:
            answers[key] = {"choice": next(iter(q["criteria"]))}
    return {"answers": answers, "usage": {"input_tokens": 10}}


def run_check(text, kind="repo", judge=clean_judge, **kw):
    return judgecheck.check(text, kind, judge=judge, data_class="public", reader="player", surface="draft", **kw)


class FailClosed(unittest.TestCase):
    def test_empty_judge_object_is_infrastructure(self):
        with self.assertRaises(InfraError):
            run_check("A short paragraph that reads fine and has plenty of words in it.", judge=lambda p: {})

    def test_judge_error_and_garbage_are_infrastructure(self):
        for body in ({"error": "boom"}, {"answers": {}}, "nope", None, {"answers": {"x": 1}}):
            with self.assertRaises(InfraError, msg=repr(body)):
                run_check("Plain words in a plain sentence, long enough to be judged.", judge=lambda p, b=body: b)

    def test_out_of_range_and_missing_answers(self):
        def bad(payload):
            body = clean_judge(payload)
            first = next(k for k, q in payload["questions"].items() if q["type"] == "noul")
            body["answers"][first] = {"noul": 7}
            return body
        with self.assertRaises(InfraError):
            run_check("Plain words in a plain sentence, long enough to be judged.", judge=bad)

        def missing(payload):
            body = clean_judge(payload)
            body["answers"].pop(next(iter(body["answers"])))
            return body
        with self.assertRaises(InfraError):
            run_check("Plain words in a plain sentence, long enough to be judged.", judge=missing)

    def test_run_returns_two_on_infrastructure(self):
        saved = judgecheck.ask
        judgecheck.ask = lambda payload, **kwargs: {}
        saved_argv = sys.argv
        sys.argv = ["judgecheck.py", "--text", "Plain words in a plain sentence, long enough to be judged.", "--kind", "repo",
                    "--data-class", "public", "--audience", "player", "--surface", "draft"]
        try:
            self.assertEqual(judgecheck.run(), 2)
        finally:
            judgecheck.ask, sys.argv = saved, saved_argv


class OneDecision(unittest.TestCase):
    def test_text_and_json_share_the_exit_code(self):
        bad = "Plain words here. I really want a real fix for this thing today."
        d = run_check(bad)
        self.assertTrue(d["held"])
        self.assertEqual(judgecheck.exit_code(d), 1)
        good = run_check("Plain words in a plain sentence, long enough to be judged by the stub.")
        self.assertEqual(judgecheck.exit_code(good), 0)
        self.assertIn("clear to ship", judgecheck.render(good))
        self.assertIn("HOLD", judgecheck.render(d))


class ShortText(unittest.TestCase):
    def test_five_word_subject_opening_with_real_holds(self):
        d = run_check("Real fix for the parser", kind="repo")
        self.assertIn("hard:word_real", d["held"])
        self.assertEqual(judgecheck.exit_code(d), 1)

    def test_real_time_is_not_the_banned_word(self):
        self.assertEqual(mechanical.hard_hits("Updates stream in real-time and in real time."), [])

    def test_empty_text_holds(self):
        d = run_check("   \n ")
        self.assertIn("empty", d["held"])
        self.assertEqual(judgecheck.exit_code(d), 1)


class Characters(unittest.TestCase):
    def test_checkmark_fails_outside_code_and_passes_inside(self):
        self.assertTrue(mechanical.char_issues("It works ✅ for everyone."))
        self.assertEqual(mechanical.char_issues("The marker is `✅` in the table."), [])
        self.assertEqual(mechanical.char_issues("```\n✅\n```\nDone."), [])

    def test_dashes_fail_and_are_never_normalized(self):
        self.assertTrue(mechanical.char_issues("A pause — here."))
        self.assertTrue(mechanical.char_issues("Range 1–2."))
        self.assertIn("—", mechanical.normalize("a — b"))

    def test_arrows_pass(self):
        self.assertEqual(mechanical.char_issues("Install → run → done."), [])

    def test_normalize_is_meaning_free(self):
        self.assertEqual(mechanical.normalize("“it’s” ok…"), "\"it's\" ok...")


class HardWrap(unittest.TestCase):
    def test_signoff_passes_in_a_message(self):
        self.assertEqual(mechanical.hardwrap("The build finished and the tests pass.\n\nThanks,\n[name]", "message"), [])

    def test_comma_continued_wrap_fails(self):
        wrapped = "The build finished and the tests pass on every machine we tried,\nso the change is ready for review."
        self.assertTrue(mechanical.hardwrap(wrapped, "message"))

    def test_signoff_is_not_exempt_in_repo_text(self):
        self.assertTrue(mechanical.hardwrap("Thanks,\n[name]", "repo"))

    def test_lists_code_and_comments_are_exempt(self):
        text = "- one\n- two\n\n```\nline\nline\n```\n\n// a comment\n// another\n\n> quote\n> quote"
        self.assertEqual(mechanical.hardwrap(text, "repo"), [])


class BatchChecks(unittest.TestCase):
    def setUp(self):
        import check_passage
        self.cp = check_passage

    def test_empty_batch_is_infrastructure(self):
        with self.assertRaises(InfraError):
            self.cp.build_units([], [])

    def test_duplicate_id_is_infrastructure(self):
        rows = [{"id": "a", "text": "One."}, {"id": "a", "text": "Two."}]
        with self.assertRaises(InfraError):
            self.cp.build_units(rows, [])

    def test_missing_expected_id_is_infrastructure(self):
        with self.assertRaises(InfraError):
            self.cp.build_units([{"id": "a", "text": "One."}], ["a", "b"])

    def test_short_item_still_gets_mechanical_and_hard_checks(self):
        unit = {"key": "a", "text": "Real fix", "audience": "player", "surface": "draft", "items": [("a", "Real fix")]}
        out = self.cp.check_unit(unit, "a project", "repo", data_class="public")
        self.assertFalse(out["pass"])
        self.assertTrue(any("word_real" in i for i in out["items"]["a"]))

    def test_short_clean_item_passes_without_a_judge(self):
        unit = {"key": "a", "text": "Fix the parser", "audience": "player", "surface": "draft", "items": [("a", "Fix the parser")]}
        self.assertTrue(self.cp.check_unit(unit, "a project", "repo", data_class="public")["pass"])

    def test_empty_item_fails(self):
        unit = {"key": "a", "text": "", "audience": "player", "surface": "draft", "items": [("a", "")]}
        self.assertFalse(self.cp.check_unit(unit, "a project", "repo", data_class="public")["pass"])

    def test_judge_failure_is_unit_infra_not_prose(self):
        saved = self.cp.judge.call
        self.cp.judge.call = lambda state, questions, **kw: {}
        try:
            text = "A plain paragraph of ordinary words that is certainly long enough to need the judge."
            unit = {"key": "a", "text": text, "audience": "player", "surface": "draft", "items": [("a", text)]}
            out = self.cp.check_unit(unit, "a project", "repo", data_class="public")
        finally:
            self.cp.judge.call = saved
        self.assertIn("infra", out)
        self.assertFalse(out["pass"])

    def test_missing_tech_register_answer_is_infrastructure(self):
        import gate
        answers = {"severity": {"score": 0.1}, "reads_as_ai": {"noul": 0.0}, "cat_puffery": {"noul": 0.0}}
        with self.assertRaises(InfraError):
            gate.decide(answers, "contributor")

    def test_word_thresholds_share_one_counter(self):
        import gate
        self.assertEqual(gate.word_count("a bb ccc 12"), 2)
        self.assertEqual((gate.JUDGE_MIN_WORDS, gate.SEV_MIN_WORDS), (8, 40))


if __name__ == "__main__":
    unittest.main(verbosity=1)
