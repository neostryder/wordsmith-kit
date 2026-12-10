"""Run from the kit root with python -B -m unittest judge.test_judge."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from judge import judge

ROOT = Path(__file__).resolve().parents[1]
LOOPBACK = "127.0.0.1"
QUESTIONS = {
    "flag": {"type": "noul", "criteria": {"true": "Present", "false": "Absent"}},
    "category": {"type": "choice", "criteria": {"wording": "Unclear wording", "none": None}},
    "severity": {"type": "score", "criteria": ["Clean", "Light edit", "Rewrite"]},
}
ANSWERS = {"flag": {"noul": 0.25}, "category": {"choice": "none"},
           "severity": {"score": 1, "confidence": 0.9}}
PASSAGE = "The export button saves a copy of the settings before the app closes."


class Stub(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, request, bool(self.headers.get("Authorization"))))
        content = self.server.replies.pop(0) if self.server.replies else self.clean_reply(request)
        body = json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    @staticmethod
    def clean_reply(request):
        questions = json.loads(request["messages"][1]["content"])["questions"]
        answers = {}
        for name, question in questions.items():
            answer = {"noul": 0.02}
            if question["type"] == "score":
                answer = {"score": 0, "confidence": 0.95}
            elif question["type"] == "choice":
                answer = {"choice": next(iter(question["criteria"]))}
            answers[name] = answer
        return json.dumps({"answers": answers})

    def log_message(self, *args):
        pass


class JudgeTests(unittest.TestCase):
    def setUp(self):
        environment = {key: value for key, value in os.environ.items()
                       if not key.startswith("WORDSMITH_") and key != "TYPESAFE_API_KEY"}
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.config = self.directory / "judge.local.json"
        self.credential = mock.Mock(side_effect=AssertionError("unexpected key lookup"))
        for patch in (mock.patch.dict(os.environ, environment, clear=True),
                      mock.patch.object(judge, "CONFIG", self.config),
                      mock.patch.object(judge, "_credential", self.credential)):
            patch.start()
            self.addCleanup(patch.stop)

    def stub(self):
        server = ThreadingHTTPServer((LOOPBACK, 0), Stub)
        server.requests = []
        server.replies = []
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        os.environ.update(WORDSMITH_JUDGE="openai-compatible",
                          WORDSMITH_JUDGE_URL=f"http://{LOOPBACK}:{server.server_port}/v1/chat/completions",
                          WORDSMITH_JUDGE_MODEL="stub-model")
        return server

    def test_default_off_skips_every_data_class_with_no_io(self):
        with mock.patch.object(judge, "_post", side_effect=AssertionError("unexpected request")):
            for classification in ("public", "private", "internal"):
                self.assertEqual(judge.call({"draft": PASSAGE}, QUESTIONS, data_class=classification),
                                 {"answers": {}, "skipped": judge.OFF_NOTE})

    def test_selection_prefers_environment_to_local_config(self):
        self.config.write_text(json.dumps({"adapter": "openai-compatible",
                                           "url": "http://localhost:8000/v1/chat/completions",
                                           "model": "config-model"}), encoding="utf-8")
        configured = judge.select("private")
        self.assertEqual((configured.adapter, configured.model, configured.local),
                         ("openai-compatible", "config-model", True))
        os.environ["WORDSMITH_JUDGE_MODEL"] = "environment-model"
        self.assertEqual(judge.select().model, "environment-model")
        os.environ["WORDSMITH_JUDGE"] = "off"
        self.assertEqual(judge.select().adapter, "off")
        os.environ["WORDSMITH_JUDGE"] = "unknown"
        with self.assertRaisesRegex(judge.InfraError, "unknown"):
            judge.select()

    def test_hosted_adapters_refuse_non_public_data(self):
        for adapter in ("typesafe", "openai-compatible"):
            os.environ.update(WORDSMITH_JUDGE=adapter, WORDSMITH_JUDGE_MODEL="stub-model",
                              WORDSMITH_JUDGE_URL="https://example.com/v1/chat/completions")
            for classification in ("private", "internal"):
                with self.subTest(adapter=adapter, classification=classification):
                    with self.assertRaisesRegex(judge.InfraError, "loopback"):
                        judge.call({"draft": PASSAGE}, QUESTIONS, data_class=classification)

    def test_typesafe_sends_the_typed_request_with_the_snapshot_alias(self):
        os.environ["WORDSMITH_JUDGE"] = "typesafe"
        credential = object()
        self.credential.side_effect = None
        self.credential.return_value = credential
        with mock.patch.object(judge, "_post", return_value={"answers": ANSWERS}) as post:
            result = judge.call({"draft": PASSAGE}, QUESTIONS)
        self.assertEqual(result["answers"], ANSWERS)
        self.credential.assert_called_once_with("TYPESAFE_API_KEY")
        post.assert_called_once_with(judge.TYPESAFE_URL, {"state": {"draft": PASSAGE},
                                     "questions": QUESTIONS, "model": judge.model_for("judge")},
                                     credential, local=False, retry=True)

    def test_tolerant_parser_accepts_wrapped_and_unwrapped_json(self):
        body = json.dumps({"answers": {**ANSWERS, "flag": {"noul": "0.25"}}})
        reply = f"Here is the answer.\n```json\n{body}\n```"
        self.assertEqual(judge.parse_answers(reply, QUESTIONS), {"answers": ANSWERS})
        self.assertEqual(judge.parse_answers(json.dumps(ANSWERS), QUESTIONS), {"answers": ANSWERS})

    def test_parser_refuses_missing_and_invalid_answers(self):
        bad = [{}, {"flag": {}}, {"error": "failed", "answers": ANSWERS}, {**ANSWERS, "flag": {"noul": True}},
               {**ANSWERS, "flag": {"noul": float("nan")}},
               {**ANSWERS, "category": {"choice": "unknown"}},
               {**ANSWERS, "severity": {"score": 3, "confidence": 0.5}}]
        for reply in bad:
            with self.subTest(reply=reply), self.assertRaises(judge.InfraError):
                judge.parse_answers(json.dumps(reply), QUESTIONS)

    def test_chat_retries_bad_json_once_with_no_local_key(self):
        server = self.stub()
        self.credential.side_effect = None
        self.credential.return_value = None
        server.replies[:] = ["broken", json.dumps(ANSWERS)]
        result = judge.call({"draft": PASSAGE}, QUESTIONS, data_class="private")
        self.assertEqual(result["answers"], ANSWERS)
        self.assertEqual(len(server.requests), 2)
        path, request, keyed = server.requests[-1]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(request["model"], os.environ["WORDSMITH_JUDGE_MODEL"])
        self.assertEqual(json.loads(request["messages"][1]["content"])["questions"], QUESTIONS)
        self.assertIn("valid JSON", request["messages"][-1]["content"])
        self.assertFalse(keyed)
        server.replies[:] = ["bad", "still bad", "must not be requested"]
        with self.assertRaisesRegex(judge.InfraError, "no valid JSON"):
            judge.call({"draft": PASSAGE}, QUESTIONS)
        self.assertEqual(len(server.requests), 4)

    def test_checkers_end_to_end_with_off_and_chat(self):
        sample = self.directory / "prose sample \u00e9.txt"
        sample.write_text(PASSAGE, encoding="utf-8")
        common = ["--kind", "repo", "--data-class", "private", "--audience", "contributor", "--surface", "help page"]
        invocations = [
            ["skills/prose-pass/tools/check_passage.py", str(sample), *common],
            ["skills/slopmonster/tools/judgecheck.py", str(sample), *common, "--json"],
        ]
        server = self.stub()
        for adapter in ("off", "openai-compatible"):
            for invocation in invocations:
                env = {**os.environ, "WORDSMITH_JUDGE": adapter, "WORDSMITH_JUDGE_KEY": ""}
                result = subprocess.run([sys.executable, "-B", str(ROOT / invocation[0]), *invocation[1:]],
                                        cwd=self.directory, env=env, capture_output=True, text=True,
                                        encoding="utf-8", timeout=15,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                with self.subTest(adapter=adapter, script=invocation[0]):
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout)["mechanical_only"], adapter == "off")
                    if adapter == "off":
                        self.assertIn(judge.OFF_NOTE, result.stdout)
                        self.assertEqual(server.requests, [])
        self.assertEqual(len(server.requests), 2)
        self.assertIn("slop_severity", json.loads(server.requests[0][1]["messages"][1]["content"])["questions"])

    def test_off_still_holds_a_mechanical_failure(self):
        result = subprocess.run([sys.executable, "-B", str(ROOT / "skills/slopmonster/tools/judgecheck.py"),
                                 "--data-class", "public", "--kind", "repo", "--audience", "contributor",
                                 "--surface", "help page", "--json", "--text", "A real issue."],
                                env={**os.environ, "WORDSMITH_JUDGE": "off"}, capture_output=True,
                                text=True, encoding="utf-8", timeout=15,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertTrue(report["mechanical_only"])
        self.assertIn("hard:word_real", report["held"])


if __name__ == "__main__":
    unittest.main()
