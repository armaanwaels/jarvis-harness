"""jarvis-harness: a small agent harness whose private lane cannot reach anything but this machine.

Modules, in the order a request passes through them:

    policy.py   the rules, loaded from a JSON file (data, not code) and checked against a floor that no file can lower
    loop.py     the agent loop: a plain while loop with caps
    models.py   model adapters (a scripted mock, and a local OpenAI-compatible server)
    egress.py   the only module allowed to open a network connection
    tools.py    the only module allowed to read or write the workspace
    log.py      the append-only session log
"""

__version__ = "0.1.0"
