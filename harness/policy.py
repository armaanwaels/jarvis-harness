"""The rules, as data.

A policy is a JSON file. Loading it checks it against a floor written here in code, so a policy file can make the
private lane stricter but never looser:

    - every host the private lane may reach must be this machine (egress.is_loopback_host)
    - only plain http to loopback, and redirects are never followed
    - only the tools this package ships may be allowed, and none of them reaches the network
    - there is exactly one place the agent may write, and it is inside the workspace

A policy that breaks the floor does not load. There is no flag that skips the check.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from .egress import is_loopback_host

KNOWN_TOOLS = frozenset({"read_file", "search_notes", "write_draft"})
HARD_MAX_TURNS = 50
HARD_MAX_TOOL_OUTPUT = 150_000


class PolicyError(Exception):
    """The policy file is missing something or asks for more than the floor allows."""


@dataclass(frozen=True)
class Policy:
    lane: str
    allow_hosts: tuple
    allow_schemes: tuple
    tools: frozenset
    read_roots: tuple
    draft_dir: str
    max_turns: int
    max_malformed: int
    max_tool_output_chars: int
    wall_clock_seconds: int

    def allows_tool(self, name: str) -> bool:
        return name in self.tools


def _relative_inside(path: str) -> bool:
    return bool(path) and not path.startswith(("/", "~")) and ".." not in path.replace("\\", "/").split("/")


def from_dict(raw: dict) -> Policy:
    try:
        lane = raw["lane"]
        egress = raw["egress"]
        limits = raw["limits"]
        policy = Policy(
            lane=lane,
            allow_hosts=tuple(egress["allow_hosts"]),
            allow_schemes=tuple(egress.get("allow_schemes", ["http"])),
            tools=frozenset(raw["tools"]["allow"]),
            read_roots=tuple(raw["read_roots"]),
            draft_dir=raw["draft_dir"],
            max_turns=int(limits["max_turns"]),
            max_malformed=int(limits["max_malformed"]),
            max_tool_output_chars=int(limits["max_tool_output_chars"]),
            wall_clock_seconds=int(limits["wall_clock_seconds"]),
        )
    except (KeyError, TypeError, ValueError) as err:
        raise PolicyError(f"policy is missing or mistypes a field: {err}") from None
    _check_floor(policy, egress)
    return policy


def _check_floor(p: Policy, egress: dict) -> None:
    if p.lane != "private":
        raise PolicyError("this version runs the private lane only")
    for host in p.allow_hosts:
        if not isinstance(host, str) or not is_loopback_host(host):
            raise PolicyError(f"the private lane may only reach this machine; {host!r} is not it")
    if set(p.allow_schemes) - {"http"}:
        raise PolicyError("the private lane speaks plain http to loopback only")
    if egress.get("follow_redirects", False):
        raise PolicyError("redirects are never followed")
    unknown = p.tools - KNOWN_TOOLS
    if unknown:
        raise PolicyError(f"unknown tools in the allow list: {sorted(unknown)}")
    for root in p.read_roots + (p.draft_dir,):
        if not isinstance(root, str) or not _relative_inside(root):
            raise PolicyError(f"{root!r} must be a relative path inside the workspace")
    if not 1 <= p.max_turns <= HARD_MAX_TURNS:
        raise PolicyError(f"max_turns must be between 1 and {HARD_MAX_TURNS}")
    if not 1 <= p.max_malformed <= 10:
        raise PolicyError("max_malformed must be between 1 and 10")
    if not 1000 <= p.max_tool_output_chars <= HARD_MAX_TOOL_OUTPUT:
        raise PolicyError(f"max_tool_output_chars must be between 1000 and {HARD_MAX_TOOL_OUTPUT}")
    if not 1 <= p.wall_clock_seconds <= 3600:
        raise PolicyError("wall_clock_seconds must be between 1 and 3600")


def load(path: str) -> Policy:
    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, json.JSONDecodeError) as err:
        raise PolicyError(f"cannot read policy {path}: {err}") from None
    if not isinstance(raw, dict):
        raise PolicyError("policy must be a JSON object")
    return from_dict(raw)
