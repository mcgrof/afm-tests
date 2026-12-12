# SPDX-License-Identifier: copyleft-next-0.3.1
"""Test harness. A test records a session, or loads a recorded one in
replay mode, then checks it and writes its numbers to metrics.json.

Exit status: 0 pass, 77 not run, any other value fail.
"""

from afm import analyze
import json
import os
import sys
import time

from . import capture

NOTRUN = 77


class Test:
    def __init__(self):
        self.dir = os.environ.get("AFM_RESULT_DIR") or os.getcwd()
        self.replay = os.environ.get("AFM_REPLAY_DIR")
        self.seed = int(os.environ.get("AFM_SEED", int(time.time())))
        self.failures = []
        self.metrics = {"seed": self.seed}
        os.makedirs(self.dir, exist_ok=True)

    def notrun(self, why):
        print("notrun: " + why)
        sys.exit(NOTRUN)

    def require_trace(self):
        if self.replay:
            return
        if not capture.on_mac():
            self.notrun("needs macOS with the on-device model")
        if not capture.have_sudo():
            self.notrun("file trace needs sudo; run ./check from a terminal")

    def record(self, steps, trace=False, share=None):
        """Run the steps under capture and return the session.

        A step is a dict with a prompt and options, or {"sleep": s}.
        Tests that name the same `share` use one recording per run,
        so that they check the same reads.
        """
        path = os.path.join(self.dir, "session.json")
        run_dir = os.path.dirname(os.path.dirname(self.dir))
        shared = None
        if share and not self.replay:
            os.makedirs(os.path.join(run_dir, ".shared"), exist_ok=True)
            shared = os.path.join(run_dir, ".shared", share + ".json")
            if os.path.exists(shared):
                s = json.load(open(shared))
                json.dump(s, open(path, "w"))
                return Session(s)
        if self.replay:
            src = os.path.join(self.replay, "session.json")
            if not os.path.exists(src):
                self.notrun("no recorded session to replay")
            s = json.load(open(src))
            if trace and not s.get("trace"):
                self.notrun("recorded session has no file trace")
            if os.path.abspath(src) != os.path.abspath(path):
                json.dump(s, open(path, "w"))
            return Session(s)
        if not capture.on_mac():
            self.notrun("needs macOS with the on-device model")
        if trace:
            self.require_trace()
        with capture.Recorder(trace=trace) as rec:
            for st in steps:
                if "sleep" in st:
                    rec.sleep(st["sleep"])
                    continue
                st = dict(st)
                out = rec.ask(st.pop("prompt"), **st)
                if out.get("error"):
                    print("request error: " + out["error"])
        s = rec.session()
        s["seed"] = self.seed
        json.dump(s, open(path, "w"))
        if shared:
            json.dump(s, open(shared, "w"))
        return Session(s)

    def storage_session(self):
        """Six new topics, then two of them again, under file trace."""
        from . import prompts

        self.require_trace()
        ps = prompts.fresh(6, self.seed, prompts.SLICE_STORAGE)
        steps = [{"prompt": p, "max_tokens": 250, "tag": "new"} for p in ps]
        steps.append({"sleep": 3})
        steps += [{"prompt": p, "max_tokens": 250, "tag": "repeat"} for p in ps[:2]]
        s = self.record(steps, trace=True, share="storage")
        if not s.reads:
            self.notrun("no expert reads: the cache is warm; use another --seed")
        return s

    def decode_session(self):
        """Six new topics, then all six again. Provider log only."""
        from . import prompts

        ps = prompts.fresh(6, self.seed, prompts.SLICE_DECODE)
        steps = [{"prompt": p, "max_tokens": 300, "tag": "new"} for p in ps]
        steps += [{"prompt": p, "max_tokens": 300, "tag": "repeat"} for p in ps]
        return self.record(steps, share="decode")

    def check(self, ok, text):
        print(("ok    " if ok else "FAIL  ") + text)
        if not ok:
            self.failures.append(text)
        return ok

    def metric(self, name, value):
        self.metrics[name] = value
        print("      %s = %s" % (name, json.dumps(value)))

    def done(self):
        self.metrics["failures"] = self.failures
        path = os.path.join(self.dir, "metrics.json")
        json.dump(self.metrics, open(path, "w"), indent=1)
        sys.exit(1 if self.failures else 0)


class Session:
    def __init__(self, data):
        self.d = data
        self.asks = data["asks"]
        self.picks = data["picks"]
        self.reads = data.get("reads", [])
        self.dev = data.get("dev", [])

    def picks_of(self, i):
        """Picks that belong to request i, by time."""
        return analyze.picks_of(self.asks, self.picks, i)

    def ask(self, tag):
        for i, a in enumerate(self.asks):
            if a.get("tag") == tag:
                return i
        raise KeyError(tag)

    def misses(self, i):
        return sum(p["misses"] or 0 for p in self.picks_of(i))

    def hits(self, i):
        return sum(p["hits"] or 0 for p in self.picks_of(i))

    def tokens(self, i):
        """Lower bound of the tokens generated by request i."""
        p = self.picks_of(i)
        return p[-1]["pos"] - p[0]["pos"] if len(p) > 1 else 0

    def complete(self):
        """True when every pick has its cache work loop line."""
        return all(p["hits"] is not None for p in self.picks)
