"""Rules about the source itself, checked by reading it.

The network gate only means something if nothing else in the package can open a connection. These tests parse every
module and fail when one imports a library that could: so a future change that adds `import requests` to tools.py
breaks the build instead of quietly opening a second door.
"""

import ast
import os
import unittest

from .helpers import ROOT

PACKAGE = os.path.join(ROOT, "harness")
NETWORK = {"socket", "ssl", "http", "urllib", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "imaplib",
           "poplib", "telnetlib", "xmlrpc", "websocket", "websockets", "asyncio", "anthropic", "openai", "google"}
PROCESS = {"subprocess", "pty", "multiprocessing", "ctypes", "importlib", "runpy"}
NETWORK_ALLOWED = {"egress.py": {"urllib"}}
BANNED_CALLS = {"eval", "exec", "compile", "__import__"}
BANNED_ATTRS = {("os", "system"), ("os", "popen"), ("os", "execv"), ("os", "execve"), ("os", "spawnv"), ("os", "fork")}


def modules():
    for name in sorted(os.listdir(PACKAGE)):
        if name.endswith(".py"):
            with open(os.path.join(PACKAGE, name), encoding="utf-8") as fh:
                yield name, ast.parse(fh.read(), filename=name)


def imported_roots(tree):
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


class SourceRules(unittest.TestCase):
    def test_only_the_gate_imports_a_network_library(self):
        for name, tree in modules():
            with self.subTest(module=name):
                found = imported_roots(tree) & NETWORK
                self.assertEqual(found - NETWORK_ALLOWED.get(name, set()), set())

    def test_no_module_can_start_a_process_or_load_code(self):
        for name, tree in modules():
            with self.subTest(module=name):
                self.assertEqual(imported_roots(tree) & PROCESS, set())
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                        self.assertNotIn(node.func.id, BANNED_CALLS)
                    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                        self.assertNotIn((node.value.id, node.attr), BANNED_ATTRS)

    def test_the_package_uses_the_standard_library_only(self):
        import sys
        stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
        if stdlib is None:
            self.skipTest("needs Python 3.10+")
        for name, tree in modules():
            with self.subTest(module=name):
                self.assertEqual(imported_roots(tree) - stdlib - {"__future__"}, set())

    def test_only_egress_calls_the_gate_opener(self):
        for name, tree in modules():
            if name == "egress.py":
                continue
            with self.subTest(module=name):
                for node in ast.walk(tree):
                    if isinstance(node, ast.Attribute):
                        self.assertNotIn(node.attr, {"urlopen", "build_opener", "create_connection"})


if __name__ == "__main__":
    unittest.main()
