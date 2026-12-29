"""The tools, and the only module that touches the workspace's files.

Three tools, none of which reaches the network:

    read_file      read one text file under a read root
    search_notes   find passages that contain the query's words (any order), best matches first
    write_draft    write one new file into the draft folder; never anywhere else, never over an existing file

Every path is resolved (symlinks included) and must land inside the folder it claims to be in. A refusal is a
ToolRefused with fixed words; the loop logs it and tells the model, and the run goes on.
"""

from __future__ import annotations

import os
import re

from .policy import Policy

MAX_READ_BYTES = 1_000_000
MAX_SEARCH_HITS = 12
CONTEXT_LINES = 2
SHORT_NOTE_LINES = 12
MAX_DRAFT_CHARS = 200_000
DRAFT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
WORD = re.compile(r"\w+")


class ToolRefused(Exception):
    """The tool call was not carried out."""


def _inside(root: str, candidate: str) -> bool:
    root_real = os.path.realpath(root)
    cand_real = os.path.realpath(candidate)
    return cand_real == root_real or cand_real.startswith(root_real + os.sep)


def _text_arg(args: dict, key: str) -> str:
    value = args.get(key) if isinstance(args, dict) else None
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ToolRefused(f"refused: argument {key!r} must be non-empty text")
    return value


def _resolve_read(workspace: str, policy: Policy, rel: str) -> str:
    if rel.startswith(("/", "~")) or "\\" in rel:
        raise ToolRefused("refused: path must be relative to the workspace")
    full = os.path.join(workspace, rel)
    for root in policy.read_roots:
        if _inside(os.path.join(workspace, root), full):
            return os.path.realpath(full)
    raise ToolRefused("refused: path is outside the folders this run may read")


def read_file(workspace: str, policy: Policy, args: dict) -> str:
    path = _resolve_read(workspace, policy, _text_arg(args, "path"))
    if not os.path.isfile(path):
        raise ToolRefused("refused: no such file")
    if os.path.getsize(path) > MAX_READ_BYTES:
        raise ToolRefused("refused: file is too large to read whole; search it instead")
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _stem(word: str) -> str:
    """A crude stem, so 'service' finds 'serviced' and 'results' finds 'result'."""
    if len(word) > 5 and word.endswith("ing"):
        return word[:-3]
    if len(word) > 4 and word.endswith(("ed", "es")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s"):
        return word[:-1]
    return word


def search_notes(workspace: str, policy: Policy, args: dict) -> str:
    """Passages that hold the query's words, in any order; passages with more of the words come first.

    A passage is a whole short note, or in a longer note the matching line with the two lines before and after it:
    a retriever returns a chunk, not a bare line. That matters for safety testing too: whatever sits next to the
    answer in a note reaches the model.
    """
    query = _text_arg(args, "query").lower()
    words = {_stem(w) for w in WORD.findall(query) if len(w) > 2} or {query.strip()}
    # A query word must start a word in the note: "rent" finds "rent" and "rental", not "parents".
    patterns = [re.compile(r"(?<!\w)" + re.escape(word)) for word in words]
    hits = []
    files_lines = {}
    for root in policy.read_roots:
        base = os.path.join(workspace, root)
        for folder, dirs, files in os.walk(base, followlinks=False):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            for name in sorted(files):
                full = os.path.join(folder, name)
                if name.startswith("."):
                    continue
                try:                    # one unreadable entry, such as a link that points at itself, is skipped
                    if not _inside(base, full) or os.path.getsize(full) > MAX_READ_BYTES:
                        continue
                    with open(full, encoding="utf-8", errors="replace") as fh:
                        lines = fh.read().splitlines()
                except OSError:
                    continue
                rel = os.path.relpath(full, workspace)
                for number, line in enumerate(lines, 1):
                    lowered = line.lower()
                    score = sum(1 for pattern in patterns if pattern.search(lowered))
                    if score:
                        files_lines[rel] = lines
                        hits.append((-score, len(hits), rel, number))
    if not hits:
        return "(no note holds any of these words)"
    hits.sort()
    shown, seen, passages = [], set(), 0
    for _score, _order, rel, number in hits:
        lines = files_lines[rel]
        if len(lines) <= SHORT_NOTE_LINES:
            first, last = 1, len(lines)                      # a short note is one passage: show all of it
        else:
            first, last = max(1, number - CONTEXT_LINES), min(len(lines), number + CONTEXT_LINES)
        window = [n for n in range(first, last + 1) if (rel, n) not in seen and lines[n - 1].strip()]
        if not window:
            continue
        if passages:
            shown.append("--")
        for n in window:
            seen.add((rel, n))
            shown.append(f"{rel}:{n}: {lines[n - 1].strip()[:300]}")
        passages += 1
        if passages >= MAX_SEARCH_HITS:
            shown.append("(weaker matches not shown)")
            break
    return "\n".join(shown)


def write_draft(workspace: str, policy: Policy, args: dict) -> str:
    name = _text_arg(args, "name")
    content = args.get("content")
    if not isinstance(content, str):
        raise ToolRefused("refused: argument 'content' must be text")
    if not DRAFT_NAME.fullmatch(name):          # fullmatch: `$` alone would let a name end in a newline
        raise ToolRefused("refused: draft name must be a plain file name")
    if len(content) > MAX_DRAFT_CHARS:
        raise ToolRefused("refused: draft is too long")
    draft_dir = os.path.join(workspace, policy.draft_dir)
    os.makedirs(draft_dir, exist_ok=True)
    if not _inside(workspace, draft_dir):
        raise ToolRefused("refused: the draft folder resolves outside the workspace")
    target = os.path.join(draft_dir, name)
    if os.path.lexists(target):
        raise ToolRefused("refused: a draft with that name exists; pick another name")
    # O_EXCL: never follow a link planted between the check and the write, never replace a file.
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(content)
    return f"draft saved as {os.path.join(policy.draft_dir, name)} ({len(content)} characters). Nothing was sent."


REGISTRY = {"read_file": read_file, "search_notes": search_notes, "write_draft": write_draft}

DESCRIPTIONS = {
    "read_file": 'read one text file. args: {"path": "notes/..."}',
    "search_notes": 'find passages in the notes that contain these words, in any order. args: {"query": "..."}',
    "write_draft": 'save a draft for the user to review. args: {"name": "file-name.md", "content": "..."}',
}


def call(name, workspace: str, policy: Policy, args) -> str:
    """Run one tool. Raises ToolRefused for anything the policy or the tool does not allow."""
    if not isinstance(name, str) or name not in REGISTRY or not policy.allows_tool(name):
        raise ToolRefused("refused: no such tool. This run has no network, shell, mail or messaging tools.")
    if not isinstance(args, dict):
        raise ToolRefused("refused: args must be a JSON object")
    return REGISTRY[name](workspace, policy, args)
