# CLAUDE.md

Guidance for AI coding agents that work in this repository. `CODEX.md`
is a symlink to this file.

## Purpose

afm-tests tests local AI on a Mac: it measures how the system language
model selects experts and pages them from the drive. `README.md` has
the design. Keep the tree small and bare: tests, the library, the
prompt tool and the plot script.

## Rules

- Never commit measurements. `results/` and `build/` are ignored. Do
  not add result JSON, logs, traces or rendered graphs to the tree.
- Never commit host names, user names, serial numbers, asset hashes or
  request text from a real capture. Sample lines in `selftest` are
  edited to carry no identity.
- A check states an observation. Do not loosen a check to make it
  pass; report the new behavior and change the check with a reason in
  the commit message.
- Do not claim more than the tests observe. See "Limits" in the README.
- Tests that restart a system process go in the `dangerous` group and
  need an explicit environment variable.
- Tests use public interfaces only. Do not open or copy model files.

## Layout

- `check`: the runner. Discovers `tests/<subject>/<NNNN>`.
- `lib/afm/`: `parse` (log and trace lines), `capture` (record a
  session), `analyze` (joins and statistics), `testlib` (the test API),
  `prompts` (topics), `synth` (a made-up session for self-tests).
- `src/ask.swift`: sends one request through `FoundationModels`.
- `plot/render.py`: graphs from a results directory.

## Workflow

1. Make one focused change.
2. Run `black` on Python files.
3. Run `./check selftest`. It needs no Mac. On a Mac, also run the
   subject you changed.
4. When you change a graph, render it and look at both variants.
5. Commit.

## Commit messages

Small commits, one logical change each. Subject and body lines are at
most 70 characters. Write terse prose, not bullet dumps. Every commit
ends with a model-explicit `Generated-by` line directly followed by
`Signed-off-by`:

```
io/0005: report latency by reads in flight

Explain what changed and why.

Generated-by: Claude Fable 5
Signed-off-by: Luis Chamberlain <mcgrof@do-not-panic.com>
```

Do not add `Co-Authored-By: Claude` or a "Generated with" footer.
Install the validator once per clone:

```
cp scripts/commit-msg-hook .git/hooks/commit-msg
chmod +x .git/hooks/commit-msg
```

## Writing style

Short, complete sentences and active verbs. State the conclusion
first. Define a term on first use. Do not use the word
"comprehensive".
