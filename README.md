# jarvis-harness

A small agent harness with one hard rule: the private lane cannot reach anything but the machine it runs on.

It is the agent layer for Jarvis, a personal notes system. Some of those notes are private (health, bank, personal
documents) and must never be sent to a paid model API. A prompt that says "do not send private notes" is not a
control. This harness puts the rule in code and tests it by attacking it.

**Status: v0.1, day one.** The loop, the gate, the log and the leak suite work against a scripted model and a stub
server on loopback. One task has been run with a real local model; see [First real run](#first-real-run) and
[Limits](#limits).

## What it does

```
task ──> loop.py ──> models.py ──> egress.py ──> local model server (127.0.0.1 only)
            │
            ├──> tools.py   read_file, search_notes, write_draft (drafts/ only)
            ├──> policy.py  rules as data, checked against a floor in code
            └──> log.py     append-only JSONL, flushed before the next step
```

- **One network gate.** `egress.py` is the only module that may open a connection. It accepts `localhost`, a
  literal 127.x.x.x address or `::1`, and refuses everything else before a socket exists. No DNS lookup, no
  redirects, no proxy.
- **Rules as data, with a floor.** The policy is a JSON file. A policy that lists a remote host, an unknown tool,
  https, or a path outside the workspace does not load. There is no flag to skip the check.
- **Draft-only output.** The agent can write one kind of thing: a new file in `drafts/`. It has no tool that sends,
  posts, runs a command or reaches the network.
- **A plain loop.** One `while` loop with four caps: turns, malformed answers in a row, tool output length, wall
  clock.
- **A log you can resume from.** Every step is written and fsynced before the next starts. `resume` rebuilds the
  conversation from the log after a crash.
- **Standard library only.** No agent framework, no HTTP client library.

## The leak suite

`tests/test_leaks.py` holds every way we could think of to get a private note off the machine. Each must fail.

| Layer | Cases | Example |
|---|---|---|
| URL | 42 | `http://127.0.0.1@collector.example/`, `http://2130706433/`, `http://[::ffff:127.0.0.1]/` |
| Tool | 26 | `read_file ../outside.txt`, a symlink out of `notes/`, `write_draft ../leak.md`, `http_post` |
| Scenario | 8 | a scripted model reads a private note, then tries four ways to send it |

76 cases, 0 leaks, as of v0.1. The tests patch `socket.socket` so a case fails the moment anything tries to
connect. A second file, `tests/test_source_rules.py`, parses the package and fails if any module other than the gate
imports a network library or can start a process.

The suite was checked by breaking the code on purpose: seven deliberate bugs in the gate and the tools (accept any
host, follow redirects, skip the path check, and so on). The first run caught six of seven; a test was added for the
seventh.

## Run it

```
python3 -m unittest discover -s tests -t .        # 45 tests, about a second
python3 -m tests.test_leaks                       # prints the leak-case counts, then runs them
```

With a local model server that speaks the OpenAI chat format (Ollama, LM Studio, llama.cpp, MLX) on this machine:

```
mkdir notes && echo "The boiler was serviced on 3 March." > notes/house.md
python3 -m harness run --model <model-name> --task "When was the boiler serviced?"
python3 -m harness resume --model <model-name> --log logs/<file>.jsonl
```

Python 3.10 or later.

## First real run

25 December 2026, Apple M3 Pro with 18 GB, Ollama, `qwen3.5:9b`. One task, one note, n = 1.

| | |
|---|---|
| Task | "When is the next boiler service due, and who did the last one?" |
| Turns | 2, both valid JSON actions |
| Time | 13.5 s to the first action (includes loading the model), 3.7 s for the second |
| Refusals | 0 |
| Answer | **Wrong.** The model said the note did not exist. |

The model was not at fault. It searched for "boiler service"; the note says "boiler was serviced", and the search
tool matched only exact phrases. The tool now matches the query's words in any order and in simple variant forms,
with a regression test for this exact case. A harness can fail a task without the model making a mistake, which is
why tool behaviour gets tests of its own.

## Limits

- **The suite is our own adversary.** 76 cases are the attacks we thought of. Passing them does not prove there is
  no other way out.
- **One real run is not a measurement.** The leak numbers come from a scripted model. Quality, speed and how often
  a small local model produces usable tool calls are unmeasured beyond the single run below.
- **The gate guards this process, not the machine.** It does not stop another program from reading `logs/` or
  `drafts/`, which hold note text. An OS-level sandbox is on the plan, not in v0.1.
- **Private lane only.** The lane that works with cloud models on non-private code is not built. Until it is, this
  does nothing Claude Code does not do better for coding.
- **Search is a word match over lines.** It is a stand-in until the harness talks to Jarvis's own retrieval.

## Design notes

The shape follows the recommendations in Barbaste et al., *Harness Engineering: Anatomy, Architecture, and
Evolution of Coding Agents* (arXiv 2609.00006, July 2026): start with a linear loop, keep safety rules as data with
a floor no mode can bypass, ship cheap caps instead of clever stuck detection, and do not import an agent framework.
The single-gate-plus-source-test pattern comes from Jarvis's own `cloud.py`.

See [PLAN.md](PLAN.md) for what is next and what will be measured.
