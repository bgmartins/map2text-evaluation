"""Offline checks for examples, tool dispatch, and the five published rows."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

from check_audit import assess, rating, score_map_description
from judge import checklist, judge, NAME, PROMPT, ROOT, TOOL


EXAMPLES = ROOT / "examples"
ROWS = [json.loads(line) for line in
        (EXAMPLES / "cases.jsonl").read_text(encoding="utf-8").splitlines()]
CASES = {row["id"]: row for row in ROWS}


def audit(code):
    return json.loads((EXAMPLES / f"audit-{code}.json").read_text(encoding="utf-8"))


class ExampleTests(unittest.TestCase):
    def test_all_targets_and_assets(self):
        self.assertEqual(len(CASES), len(ROWS))
        self.assertEqual({row["image"] for row in ROWS},
                         {p.name for p in EXAMPLES.glob("*.png")})
        totals = {}
        for case in ROWS:
            with self.subTest(case=case["id"]):
                if case["direct_one"]:
                    self.assertEqual(case["expected"], 1)
                    self.assertTrue(all(case[k] is None for k in "ECF"))
                    continue
                total = totals.setdefault(case["image"], case["C"][1])
                self.assertEqual(case["C"][1], total)
                self.assertEqual(rating(case["E"], case["C"], case["F"], case["critical"]),
                                 case["expected"])

    def test_replay_tool_arguments_with_original_text(self):
        images = set()
        for path in EXAMPLES.glob("audit-*.json"):
            code = path.stem.split("-")[1]
            with self.subTest(case=code):
                row, record = CASES[code], audit(code)
                images.add(row["image"])
                details = assess(record, row["description"])
                self.assertEqual(score_map_description(row["description"], **record),
                                 row["expected"])
                if not row["direct_one"]:
                    for field in ("E", "C", "F", "critical"):
                        self.assertEqual(details[field], row[field])
        self.assertEqual(images, {r["image"] for r in ROWS})

    def test_standalone_descriptions_match_records_and_map_priorities(self):
        images = set()
        for path in (EXAMPLES / "descriptions").glob("*.txt"):
            code = path.stem
            with self.subTest(case=code):
                row = CASES[code]
                self.assertEqual(path.read_text(encoding="utf-8"), row["description"] + "\n")
                self.assertEqual(row["expected"], 5)
                images.add(row["image"])
                baseline = {"W16": "W11", "D12": "D02"}.get(code, code[0] + "03")
                self.assertEqual(checklist(audit(code)), checklist(audit(baseline)))
        self.assertEqual(images, {r["image"] for r in ROWS})

    def test_paper_table_and_long_example(self):
        tex = (ROOT / "icc-abstract/icc-abstract.tex").read_text(encoding="utf-8")
        for i, expected in enumerate([5, 4, 3, 2, 1], 11):
            row = CASES[f"W{i}"]
            self.assertIn(f"{row['description']} & {expected}", tex)
            self.assertEqual(row["expected"], expected)
        for code, errors, expected in [("D11", 6, 4), ("D12", 0, 5)]:
            claims = audit(code)["text"]
            self.assertEqual(len(claims), 34)
            self.assertEqual(sum(c["status"] in ("unsupported", "contradicted")
                                 for c in claims), errors)
            self.assertEqual(CASES[code]["expected"], expected)

    def test_cli_reads_stdin_and_returns_one_digit(self):
        result = subprocess.run([sys.executable, str(ROOT / "check_audit.py"), "-"],
                                input=json.dumps(audit("D02")), text=True,
                                capture_output=True, check=True)
        self.assertEqual(result.stdout, "3\n")


def reply(record, name=NAME, reason="tool_calls"):
    function = SimpleNamespace(name=name, arguments=json.dumps(record))
    call = SimpleNamespace(type="function", function=function)
    message = SimpleNamespace(tool_calls=[call], content="5")
    return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason=reason)])


class JudgeTests(unittest.TestCase):
    def test_one_call_and_no_model_override(self):
        row = CASES["W02"]
        requests = []

        def create(**payload):
            requests.append(payload)
            return reply(audit("W02"))

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "record.json"
            result = judge(create, "test-model", EXAMPLES / row["image"], row["description"], out)
            self.assertEqual(result, 2)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8")), audit("W02"))
        self.assertEqual(len(requests), 1)
        payload = requests[0]
        self.assertEqual(payload["messages"][0]["content"], PROMPT)
        self.assertEqual(payload["tools"], [TOOL])
        self.assertEqual(payload["tool_choice"]["function"]["name"], NAME)
        self.assertEqual(TOOL["function"]["name"], NAME)
        self.assertEqual(set(TOOL["function"]["parameters"]["required"]), set(audit("W02")))
        self.assertTrue(payload["messages"][1]["content"][1]["text"].endswith(row["description"]))

    def test_reuse_only_the_task_and_priority_map_facts(self):
        row, ref = CASES["W11"], audit("W02")

        def create(**payload):
            review = json.loads(payload["messages"][0]["content"].splitlines()[-1])
            self.assertEqual(set(review), {"purpose", "map"})
            self.assertEqual(review["map"], ref["map"][:4])
            return reply(audit("W11"))

        image = EXAMPLES / row["image"]
        self.assertEqual(judge(create, "test", image, row["description"], reference=ref), 5)
        changed = audit("W11")
        changed["map"][0]["importance"] = "secondary"
        with self.assertRaisesRegex(ValueError, "changed the reviewed checklist"):
            judge(lambda **kw: reply(changed), "test", image, row["description"], reference=ref)
        self.assertEqual(judge(lambda **kw: reply(audit("W15")), "test", image,
                               CASES["W15"]["description"], reference=ref), 1)

    def test_failures_never_become_ratings(self):
        row, record = CASES["W02"], audit("W02")
        for bad in [reply(record, reason="length"), reply(record, name="other"),
                    reply(dict(record, review=True)), reply(dict(record, score=5)),
                    reply(dict(record, fluency=[]))]:
            with self.assertRaises(ValueError):
                judge(lambda **kw: bad, "test", EXAMPLES / row["image"], row["description"])
        with self.assertRaises(ValueError):
            judge(lambda **kw: reply(record), "test", EXAMPLES / row["image"], "Other text")
