# afm-tests

afm-tests measures how the language model that ships with macOS uses
its storage while it answers a request. The model keeps a large file of
"experts" (blocks of weights) on the internal drive, selects a set of
them from the prompt, and reselects as it writes. Experts that are not
in memory are read from the drive during the request. These tests
record that behavior from the outside and turn each observation into a
pass or fail check, in the spirit of the Linux `xfstests` tree.

The questions are the ones a storage architect asks about a new
workload. What is the unit of I/O? Is it read-only? Is the access
random or sequential? How deep is the queue, and for how long? What
does a read cost the request? How large is the working set against the
file? The tests answer these with counts and times from the system's
own log and from a file-system trace, and `plot/render.py` draws the
answers.

The tests use only public interfaces: the `FoundationModels` API to
send a request, the unified log to see when the model selects experts,
and `fs_usage` to see the reads. They do not open the model files.

## Contents

- [Quick start](#quick-start)
- [How a test observes the model](#how-a-test-observes-the-model)
- [Test subjects](#test-subjects)
- [Results and graphs](#results-and-graphs)
- [Replay](#replay)
- [Privacy](#privacy)
- [Writing a test](#writing-a-test)
- [Limits](#limits)

## Quick start

You need a Mac with Apple silicon and Apple Intelligence enabled.
The tests were written on macOS 27. You also need the Xcode command
line tools (`swiftc`) and Python 3.9 or later. No Python packages are needed to run the tests.

```
./check                  # all tests in the "auto" group
./check io               # one subject
./check io/0001          # one test
./check -g quick         # one group
./check -l               # list tests, groups and descriptions
./check --no-sudo        # skip the tests that need the file trace
```

The first run builds `build/ask` from `src/ask.swift`. The tests in the
`trace` group read the file-system trace, which needs root. `./check`
asks for the sudo password once at the start and holds it for the run.
With `--no-sudo`, those tests report `notrun`.

The log-only tests (`./check --no-sudo -g log`) take about five
minutes. The file-trace tests add a few minutes more. Each test prints `pass`,
`fail` or `notrun`; the exit status is 0 only if no test fails.

## How a test observes the model

A test sends requests through `build/ask`, a small Swift program that
calls `LanguageModelSession`. While the requests run, `lib/afm/capture.py`
records two streams.

The first stream is the log of the process that runs the model. That
process writes one line when it selects experts ("pick"), with the
token position and whether the pick came from the prompt, and one line
when its cache work for that pick ends, with the count of experts found
in memory (hits), read from the drive (misses) and dropped (purges).
The log needs no special rights.

The second stream is `fs_usage` for the same process. It shows each
`pread` call on the expert file with its size, offset and duration, and
each command the file system sends to the drive below it. This stream
needs root.

The capture joins the two by time into a *session*: a JSON file with
the requests, the picks and the reads. Every check in a test is a
statement about a session.

## Test subjects

A subject is a directory under `tests/`. A test is an executable Python
file named by a four-digit number. `./check -l` prints the current
list with groups.

`selftest` checks the framework without a model: the parsers on sample
lines, and the joins and statistics on a made-up session with a known
answer. It runs on any system.

`model` checks that the model is available and that a request from the
public API reaches the expert selector.

`select` checks the selection schedule: one pick from the prompt, then
one pick every 32 tokens; a longer prompt moves the first pick; a
greedy request repeats exactly.

`cache` checks the memory tier: a repeated request finds all of its
experts in memory, the working set grows with new topics and levels
off, and experts stay in memory while the model is idle.

`io` is the storage subject. It checks that one cache miss is one read
of one fixed size, that the reads are aligned, distinct and scattered
over the file, that each read becomes one drive command of the same
size, that paging is read-only, how read latency changes with the
count of reads in flight, how much of the file a set of topics pages
in, and the I/O budget per token.

`decode` checks what the loads cost the request: the duration of a pick
with misses against a pick without, the decode rate after each, and
the total added time as a share of generation time.

`cold` holds tests that restart the model process to observe a start
from an empty cache. They are in the `dangerous` group, never run by
default, and need `AFM_ALLOW_RESTART=1`.

## Results and graphs

Results go to `results/<run-id>/`, with `results/latest` as a link to
the last run. The directory is in `.gitignore`: measurements are not
committed to this repository. Each test writes `out.log`, the session
it recorded, and `metrics.json`; the run writes `summary.json`.

`plot/render.py results/latest` draws the graphs as PNG files, in a
light and a dark variant, under `results/<run-id>/plots/`. It needs
matplotlib. If the Mac has none, copy the run directory to a system
that has it and render there.

| Graph | Question |
|---|---|
| `request-timeline` | What happens during one request, and what does one burst of reads look like? |
| `miss-is-read` | Is every cache miss one read, and is there any read without a miss? |
| `read-latency` | What is the latency distribution, and how does it change with reads in flight? |
| `read-offsets` | Where do the reads land in the file? Are any two adjacent? |
| `drive-load` | How long is a burst, and how far is the burst rate above the average rate? |
| `load-cost` | What does a pick with misses cost against a pick without? |
| `working-set` | How many experts does a new topic add, and what does a repeat add? |

A graph drawn from the made-up session of `selftest/0002` carries the
words "MADE-UP DATA" in its footer. It exists to check layout and must
not be read as a measurement.

## Replay

`./check --replay results/<run-id>` runs the checks again on the
sessions of an earlier run. No request is sent and no root is needed.
Use it to develop a check or a graph on any system, including Linux,
from one recorded run.

## Privacy

The raw log and trace can contain request text and file names from
other activity of the same process. The capture keeps them in a
temporary directory with mode 0700 and deletes them when the session
is built, unless `AFM_KEEP_RAW=1` is set. A session stores the prompts
the test sent, timing, counts, sizes and offsets. It stores a SHA-256
of the model's answer, not the answer. Review a results directory
before you share it.

## Writing a test

A test starts with two header comments and uses `afm.testlib`:

```python
#!/usr/bin/env python3
# desc: one cache miss is one 288 KiB read; no reads outside a pick
# groups: auto trace storage
from afm.testlib import Test
from afm import analyze

t = Test()
s = t.storage_session()
per, outside = analyze.join_reads(s.picks, s.reads)
t.check(all(p["misses"] == n for p, n in per), "reads equal misses")
t.check(outside == 0, "no read outside a pick")
t.metric("reads", len(s.reads))
t.done()
```

`t.record(steps, trace=True)` records a session of your own;
`t.storage_session()` and `t.decode_session()` return standard sessions
that several tests share, so a run sends them once. `t.notrun(why)`
ends a test that cannot run here. A check should state an observation
that a reader can dispute with data, and a metric should carry a unit
in its name.

## Limits

The tests observe one process from outside. They do not show whether
token generation waits for a read or continues on experts already in
memory; the cost figures are the time of the cache work, not a proven
stall. Offsets above 4 GiB are decoded from the trace's field layout
under an assumption that `selftest` and `io/0002` check against the
file size. Cache capacity, eviction and the count of experts per layer
are not measured. The log line formats belong to the operating system
and can change with an update; `model/0002` fails first when they do.
