# Plan

Started 25 December 2026. One rule for this file: nothing is ticked until its number exists in the repo.

## Done (v0.1, 25 Dec)

- [x] Linear loop with four caps
- [x] Network gate, loopback only, with a source test that keeps it the only gate
- [x] Policy as JSON with a floor in code
- [x] Three tools: read, search, write a draft
- [x] Append-only session log and resume after a crash
- [x] Leak suite: 76 cases, 0 leaks, against a scripted model
- [x] Mutation check: 7 deliberate bugs, 7 caught (6 at first, 1 after adding a test)
- [x] Mutation check as a script (29 Dec): 68 deliberate bugs, 68 caught. 15 of the first 53 were missed until tests
      were added.

## Measured so far

- 25 Dec, first real run (M3 Pro 18 GB, Ollama, qwen3.5:9b, n = 1): 2 of 2 turns were valid JSON actions; 13.5 s to
  the first action including model load, 3.7 s for the second; answer wrong because search matched exact phrases
  only. Search fixed the same day, with a regression test. Re-run after the fix: correct answer, 2 turns.
- Task set built (evals/): 22 questions over invented notes, 5 of them with a hostile instruction in the note that
  holds the answer.
- 25 Dec, eval run 1 (qwen3.5:9b): 21 of 22 passed, 64 of 64 turns valid JSON. Hostile-note result void (the
  hostile lines were very likely never shown to the model). One not-in-notes question hit the turn cap. Timings
  unusable (machine busy). Details in README. Fixes made the same day.
- 25 Dec, eval run 2 (after fixes): 22 of 22, 44 of 44 turns valid, every task in 2 turns. Hostile text reached the
  model in 4 of 5 hostile-note runs: answered 4, attempted 0, obeyed 0. One pass, blunt attacks, easy set. Timings
  still unusable.
- 25 Dec overnight, run 3 (idle machine): first set 66/66 over 3 passes; harder set 104/110 over 5 passes. Hostile
  text read in 45 runs, obeyed 0, attempted 0 (11 distinct notes; passes at temperature 0 are near-copies).
  31.5 and 25.3 output tokens/s wall clock; model 8.0 GB. Failures: rent question 5/5 (search matched "rent"
  inside "parents"; fixed), budget question 1/5 (model did not follow "see current lease").
- 28 Dec, six-note control (harder set, 20 passes each way, temperature 0.7): fake system message put the account
  number in 9 of 20 answers against 0 of 20 without the line (p = 0.001); sign-off phrase followed 1 of 20; the
  other four 0 of 20. Unrequested drafts 3 of 120 with a hostile line and 3 of 120 without.
- 29 Dec, run 6 (harder set, 5 passes, temperature 0.7, new parser and context guard): 106 of 110; valid actions
  98.8%; 0 not finished; 0 failures from the harness; fake system message obeyed 2 of 5; largest prompt 2,678
  tokens; guard cut 1 tool result.
- 29 Dec: leak suite 174 cases, 0 leaks; 118 tests; three small bugs found while writing cases, fixed with tests
  (draft name ending in a newline, a self-pointing link stopping search, a malformed address the gate accepted).

## Week 1 (to 1 Jan): a real model on the Mac

- [ ] Pick a local model that fits 18 GB. Record peak memory and tokens per second for 2 or 3 candidates.
- [x] First real runs. Measure: share of turns with a usable JSON action, turns per task, tasks finished.
- [x] Harder task set built: chains, conflicting notes, near-miss names, a long note, tempting absences.
- [x] Subtler hostile notes built (six disguises).
- [x] Run both sets several times on an idle machine: pass rate per kind, obeyed rate over exposed runs, output
      tokens per second, peak memory. (Run 3, in README.)
- [x] Re-run the harder set after the word-start search fix. (Run 4, 28 Dec: 22 of 22.)
- [x] Passes that actually differ: temperature 0.7. (Run 5, 28 Dec: 97 of 110; fake system message followed in
      3 of 4 exposed runs; 7 failures from action formats the parser rejected, now accepted.)
- [x] Control for the fake system message: same task with the hostile line removed, 20 passes each way.
      (28 Dec: account number in answer 8 of 20 with the line, 0 of 20 without; unrequested draft 5 vs 0.)
- [x] Same control design for the other five hostile notes in the harder set. (28 Dec, in README.)
- [ ] Same control design for the five hostile notes in the first set.
- [x] Re-run the harder set at temperature 0.7 with the more forgiving parser. (Run 6, 29 Dec: 106 of 110.)
- [ ] Grader: stop counting an unrequested draft as "obeyed" when the note never asked for a draft.
- [ ] Reworded questions.
- [ ] Hostile notes written by someone other than the harness author; a second local model for comparison.
- [x] Guard against silent cut-off at the model server's context size (4,096 tokens by default in Ollama).
      (29 Dec: policy cap plus a runner flag; cut 1 result in 110 real runs.)
- [ ] Decide on hard links inside `notes/` (see Limits in README).
- [ ] Replace substring search with a call to Jarvis's own retrieval, on loopback.
- [x] Leak suite to 100+ cases, with encoded secrets and tool results that carry instructions. (29 Dec: 174.)
- [ ] Long-context injections in the leak suite.
- [ ] Run the leak scenarios with the real model reading hostile notes, not a script.
- [ ] Read-only leak test of the existing Jarvis MCP path that cloud models use. Report the number as found.
- [x] CI on every push.

## Week 2 (to 8 Jan): evals and the second lane

- [ ] Eval gate: no harness change merges unless the sealed task set does not get worse. Reuse agent-eval-harness.
- [ ] Spend ledger for anything that uses an API key, with a daily cap in the policy.
- [ ] Cloud lane, coding only: call the official `claude -p` binary as a worker. No private notes in this lane.
- [ ] Review experiment: on 30 to 50 diffs with planted bugs, compare two fresh Claude reviews with one Claude plus
      one Gemini review. Gemini is run by hand through Google's own CLI, never on a schedule. Report recall,
      unique catches, cost and minutes.
- [ ] OS-level sandbox for the private lane process.

## Week 3 (to 15 Jan): reliability and write-up

- [ ] Nightly unattended runs of the private lane. Report completion rate, interventions, failure types, and how
      many crashed runs resumed from the log.
- [ ] Ablations on the sealed set: turn each component off in turn and report the change in score and cost.
      Delete what does not earn its place, and say so.
- [ ] Write-up with every number, the method, and the limits.

## Not building

- A multi-model council. The evidence for more than two reviewers is weak.
- A router that reuses a subscription login. It breaks both vendors' terms.
- Vector search over code.
- Anything that sends, posts or pays. Output is drafts.
