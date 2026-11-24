import unittest

from racellm.answer import AnswerParseError, parse_answer
from racellm.answer.verdicts import normalize, to_svcomp


class ParseAnswer(unittest.TestCase):
    def test_plain_json(self):
        a = parse_answer('{"verdict": "race", "confidence": 0.9, "races": [{"variable": "g", '
                         '"accesses": [{"line": 4, "function": "t", "kind": "write"}]}], "explanation": "x"}')
        self.assertEqual(a.verdict, "race")
        self.assertEqual(a.races[0].accesses[0].line, 4)

    def test_think_block_and_fence(self):
        text = '<think>{"verdict": "race"}</think>\n```json\n{"verdict": "no race", "explanation": "ok"}\n```'
        self.assertEqual(parse_answer(text).verdict, "no_race")

    def test_last_object_wins_and_trailing_comma(self):
        text = 'steps {"a": 1} ... {"verdict": "race",} then final {"verdict": "Race-free", "races": [],}'
        self.assertEqual(parse_answer(text).verdict, "no_race")

    def test_bare_verdict_fallback(self):
        self.assertEqual(parse_answer("Final answer -> verdict: race").verdict, "race")

    def test_unreadable(self):
        with self.assertRaises(AnswerParseError):
            parse_answer("I think it is fine.")
        with self.assertRaises(AnswerParseError):
            parse_answer("")

    def test_vocabulary(self):
        self.assertEqual(normalize("NO_DATA_RACE"), "no_race")
        self.assertEqual(normalize(True), "race")
        self.assertEqual(normalize("maybe"), "")
        self.assertEqual(to_svcomp("race"), "false")
        self.assertEqual(to_svcomp("no_race"), "true")
        self.assertEqual(to_svcomp("unknown"), "unknown")


if __name__ == "__main__":
    unittest.main()
