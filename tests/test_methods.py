import json
import tempfile
import unittest
from pathlib import Path

from racellm import methods, prompts
from racellm.experiment import RunConfig
from racellm.methods.context import Context
from racellm.runner import run
from racellm.tasks import Task
from tests.fakes import FakeClient

RACE = '{"verdict": "race", "confidence": 0.8, "races": [], "explanation": "g unprotected"}'
SAFE = '{"verdict": "no_race", "confidence": 0.6, "races": [], "explanation": "locked"}'


def ctx(client):
    cfg = RunConfig(model="fake")
    return Context(task=Task("a.yml", "a.c", "false", "", 3, "d"), program="1| int g;",
                   prompt=prompts.load("zero_shot"), client=client, sampling=cfg.sampling())


class Methods(unittest.TestCase):
    def test_direct_repairs_once(self):
        c = ctx(FakeClient(["sorry, here is my analysis", RACE]))
        result = methods.create("direct").analyze(c)
        self.assertEqual(result.answer.verdict, "race")
        self.assertEqual(result.notes["repairs"], 1)
        self.assertEqual(c.usage.calls, 2)

    def test_vote_majority_and_tie(self):
        c = ctx(FakeClient([RACE, SAFE, RACE]))
        r = methods.create("vote", {"samples": "3"}).analyze(c)
        self.assertEqual((r.answer.verdict, r.notes["votes"]), ("race", {"race": 2, "no_race": 1}))
        tie = methods.create("vote", {"samples": "2"}).analyze(ctx(FakeClient([RACE, SAFE])))
        self.assertEqual(tie.answer.verdict, "unknown")

    def test_unknown_option(self):
        with self.assertRaises(KeyError):
            methods.create("direct", {"samples": "3"})

    def test_program_reaches_prompt(self):
        msgs = prompts.load("step_by_step").messages("1| int main(){}")
        self.assertIn("1| int main(){}", msgs[-1]["content"])
        self.assertNotIn("$race_definition", msgs[0]["content"])


class Runner(unittest.TestCase):
    def test_writes_score_compatible_records_and_resumes(self):
        with tempfile.TemporaryDirectory() as d:
            bench = Path(d) / "bench"
            (bench / "c").mkdir(parents=True)
            (bench / "c" / "a.c").write_text("int g; // racy\nint main(){g++;}\n")
            tasks = [Task("x/a.yml", "a.c", "false", "32bit", 2, "x")]
            out = Path(d) / "out.jsonl"
            cfg = RunConfig(model="fake", bench=bench)
            client = FakeClient([RACE])
            run(cfg, tasks, out, jobs=1, client=client, progress=lambda s: None)
            row = json.loads(out.read_text())
            for key in ("yml", "subdir", "expected", "verdict", "bugfinder_verdict", "wall_s", "explanation"):
                self.assertIn(key, row)
            self.assertEqual(row["verdict"], "false")
            log = json.loads((out.parent / row["log"]).read_text())
            self.assertNotIn("racy", log["program"])
            run(cfg, tasks, out, jobs=1, client=client, progress=lambda s: None)
            self.assertEqual(len(client.requests), 1)       # resumed: nothing re-asked


if __name__ == "__main__":
    unittest.main()
