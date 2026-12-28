"""The mutation check itself: its list matches the source, and it leaves the working tree alone, even when stopped."""

import importlib.util
import os
import signal
import subprocess
import sys
import time
import unittest
from unittest import mock

from .helpers import ROOT

SCRIPT = os.path.join(ROOT, "scripts", "mutation_check.py")
_spec = importlib.util.spec_from_file_location("mutation_check", SCRIPT)
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)


class MutationList(unittest.TestCase):
    def test_every_mutation_still_applies_and_still_parses(self):
        names = [m[0] for m in check.MUTATIONS]
        self.assertEqual(len(names), len(set(names)))
        for name, rel, old, new in check.MUTATIONS:
            with self.subTest(mutation=name):
                with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
                    source = fh.read()
                mutated = check.apply(source, name, old, new)
                self.assertNotEqual(mutated, source)
                compile(mutated, rel, "exec")

    def test_text_that_is_missing_or_repeated_is_an_error(self):
        for source in ("nothing", "x = 1; x = 1"):
            with self.subTest(source=source):
                with self.assertRaises(ValueError):
                    check.apply(source, "m", "x = 1", "x = 2")


class Outcome(unittest.TestCase):
    def test_a_suite_that_does_not_finish_is_not_counted_as_caught(self):
        with mock.patch.object(check.subprocess, "run", side_effect=subprocess.TimeoutExpired("x", 1)):
            self.assertEqual(check.run_suite(check.MUTATIONS[0]), (None, []))


class WorkingTree(unittest.TestCase):
    def test_a_run_that_is_stopped_part_way_leaves_the_tree_as_it_was(self):
        before = check.tree_hash(ROOT)
        run = subprocess.Popen([sys.executable, "-B", SCRIPT, "--jobs", "1"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
        self.assertIsNone(run.poll(), "it finished before it could be stopped")
        run.send_signal(signal.SIGTERM)
        self.assertNotEqual(run.wait(timeout=check.TIMEOUT), 0)
        self.assertEqual(check.tree_hash(ROOT), before)


if __name__ == "__main__":
    unittest.main()
