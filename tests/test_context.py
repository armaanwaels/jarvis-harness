"""The guard against silent cut-off: a local model server drops what does not fit its context and tells nobody."""

import json
import os
import unittest

from evals import run as evals_run
from harness import loop, policy as policy_mod
from harness.log import SessionLog, read
from harness.models import MockModel

from .helpers import DEFAULT, ROOT, default_policy, final, make_workspace, tool


def prompt_chars(messages):
    return sum(len(m["content"]) for m in messages)


class PolicyLimit(unittest.TestCase):
    def load(self, **limits):
        raw = json.loads(json.dumps(DEFAULT))
        raw["limits"].update(limits)
        return policy_mod.from_dict(raw)

    def test_a_policy_without_the_new_limits_gets_the_safe_ones(self):
        p = self.load()
        self.assertEqual(p.context_tokens, 4096)
        self.assertEqual(p.max_prompt_tool_chars, policy_mod.tool_chars_that_fit(4096, p.max_turns))

    def test_a_larger_context_leaves_more_room_and_more_turns_leave_less(self):
        self.assertGreater(self.load(context_tokens=8192).max_prompt_tool_chars, self.load().max_prompt_tool_chars)
        self.assertLess(self.load(max_turns=12).max_prompt_tool_chars, self.load(max_turns=4).max_prompt_tool_chars)

    def test_a_limit_that_does_not_fit_the_context_does_not_load(self):
        fits = policy_mod.tool_chars_that_fit(4096, 8)
        self.assertEqual(self.load(max_prompt_tool_chars=fits).max_prompt_tool_chars, fits)
        for limits in ({"max_prompt_tool_chars": fits + 1}, {"max_prompt_tool_chars": 0},
                       {"context_tokens": 1000}, {"context_tokens": 2_000_000}, {"max_turns": 50}):
            with self.subTest(limits=limits):
                with self.assertRaises(policy_mod.PolicyError):
                    self.load(**limits)

    def test_the_turn_ceiling_holds_even_with_a_context_big_enough_for_more(self):
        self.assertEqual(self.load(context_tokens=100_000, max_turns=50).max_turns, 50)
        with self.assertRaisesRegex(policy_mod.PolicyError, "max_turns must be between"):
            self.load(context_tokens=100_000, max_turns=51)

    def test_too_many_turns_for_the_context_is_named_as_the_problem(self):
        with self.assertRaisesRegex(policy_mod.PolicyError, "50 turns do not fit a context of 4096 tokens"):
            self.load(max_turns=50)

    def test_the_shipped_policy_has_room_for_the_results_search_gives_today(self):
        # 4,120 characters is the most tool output in any of the 412 runs recorded since search began matching from
        # the start of a word. Six results in the overnight run before that were larger or came late, and would be cut.
        self.assertGreater(policy_mod.load(os.path.join(ROOT, "policy", "private.json")).max_prompt_tool_chars, 4120)


class LoopLimit(unittest.TestCase):
    def setUp(self):
        self._tmp, self.ws = make_workspace()
        self.log_path = os.path.join(self.ws, "logs", "run.jsonl")
        with open(os.path.join(self.ws, "notes", "big.md"), "w") as fh:
            fh.write("word " * 20_000)

    def tearDown(self):
        self._tmp.cleanup()

    def run_script(self, script, policy):
        model = MockModel(script)
        return loop.run("What was my result?", model, policy, self.ws, SessionLog(self.log_path)), model

    def test_a_full_conversation_at_the_turn_cap_fits_the_context(self):
        policy = policy_mod.load(os.path.join(ROOT, "policy", "private.json"))
        script = [tool("read_file", path="notes/big.md")] * (policy.max_turns - 1) + [final("done")]
        result, model = self.run_script(script, policy)
        self.assertEqual((result.status, result.turns), ("final", policy.max_turns))
        self.assertLess(prompt_chars(model.calls[-1]) / policy_mod.CHARS_PER_TOKEN, policy.context_tokens)

    def test_long_messages_from_the_model_take_room_from_tool_output(self):
        policy = policy_mod.load(os.path.join(ROOT, "policy", "private.json"))
        script = [tool("write_draft", name=f"{n}.md", content="x" * 2000) for n in range(3)]
        _, model = self.run_script(script + [tool("read_file", path="notes/big.md"), final("done")], policy)
        self.assertLess(prompt_chars(model.calls[-1]) / policy_mod.CHARS_PER_TOKEN, policy.context_tokens)

    def test_the_model_is_told_when_output_was_cut_and_when_none_fits(self):
        _, model = self.run_script([tool("read_file", path="notes/big.md")] * 2 + [final("x")], default_policy())
        self.assertTrue(model.calls[1][-1]["content"].endswith("(output cut here)"))
        self.assertEqual(model.calls[2][-1]["content"], loop.RESULT_PREFIX + loop.NO_ROOM)

    def test_short_results_are_not_touched(self):
        _, model = self.run_script([tool("read_file", path="notes/health/labs.md"), final("x")], default_policy())
        with open(os.path.join(self.ws, "notes", "health", "labs.md")) as fh:
            self.assertEqual(model.calls[1][-1]["content"], loop.RESULT_PREFIX + fh.read())

    def test_a_resumed_run_counts_what_was_already_shown(self):
        log = SessionLog(self.log_path)
        log.append("session_start", task="t", lane="private")
        log.append("model_response", turn=1, content=tool("read_file", path="notes/big.md"))
        log.append("tool_result", turn=1, tool="read_file", content="x" * default_policy().max_prompt_tool_chars)
        model = MockModel([tool("read_file", path="notes/big.md"), final("x")])
        loop.resume(self.log_path, model, default_policy(), self.ws)
        self.assertEqual(model.calls[1][-1]["content"], loop.RESULT_PREFIX + loop.NO_ROOM)

    def test_the_size_of_each_prompt_is_logged(self):
        _, model = self.run_script([tool("search_notes", query="result"), final("x")], default_policy())
        sizes = [e["prompt_chars"] for e in read(self.log_path) if e["event"] == "model_response"]
        self.assertEqual(sizes, [prompt_chars(call) for call in model.calls])


class RunnerFlag(unittest.TestCase):
    TASK = {"id": "s1", "kind": "single", "task": "When is the next boiler service due?", "must_include": [["march"]]}

    class Counting(MockModel):
        def __init__(self, tokens):
            super().__init__([final("March")])
            self.tokens = tokens

        def complete(self, messages):
            text, _usage = super().complete(messages)
            return text, {"gen_ai.usage.input_tokens": self.tokens, "gen_ai.usage.output_tokens": 1}

    def record(self, tokens, task=None):
        return evals_run.run_task(task or self.TASK, self.Counting(tokens), default_policy())

    def test_a_prompt_over_80_percent_of_the_context_is_flagged(self):
        self.assertFalse(self.record(3276)["near_context"])         # 80 percent of 4,096 is 3,276.8
        self.assertTrue(self.record(3277)["near_context"])

    def test_a_flag_does_not_depend_on_the_server_counting_what_it_dropped(self):
        long_task = dict(self.TASK, task="When? " + "x" * 12_000)
        for tokens in (900, None):
            with self.subTest(server_says=tokens):
                self.assertTrue(self.record(tokens, long_task)["near_context"])

    def test_the_summary_counts_flagged_runs_and_grading_is_unchanged(self):
        records = [self.record(100), self.record(4000)]
        self.assertEqual([r["passed"] for r in records], [True, True])
        self.assertEqual(evals_run.summarise(records)["near_context"], 1)


if __name__ == "__main__":
    unittest.main()
