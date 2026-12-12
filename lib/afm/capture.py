# SPDX-License-Identifier: copyleft-next-0.3.1
"""Record one session: the provider log, an optional file trace, and
the requests sent between the start and the stop of the two captures.

The raw captures go to a private temporary directory. Only selection
lines, cache lines and model asset I/O reach the session record. The
raw files are deleted unless AFM_KEEP_RAW=1.
"""

import collections
import json
import os
import platform
import shutil
import subprocess
import tempfile
import time

from . import parse

PROVIDER = "TGOnDeviceInferenceProviderService"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ASK = os.path.join(ROOT, "build", "ask")
ASK_SRC = os.path.join(ROOT, "src", "ask.swift")
EXPERT_READ = 0x48000


def on_mac():
    return platform.system() == "Darwin"


def have_sudo():
    if not on_mac():
        return False
    r = subprocess.run(["sudo", "-n", "true"], capture_output=True)
    return r.returncode == 0


def build_ask():
    """Compile the request tool when it is missing or out of date."""
    if os.path.exists(ASK) and os.path.getmtime(ASK) >= os.path.getmtime(ASK_SRC):
        return
    os.makedirs(os.path.dirname(ASK), exist_ok=True)
    subprocess.run(
        ["swiftc", "-O", "-parse-as-library", "-o", ASK, ASK_SRC], check=True
    )


def run_ask(prompt, greedy=True, max_tokens=None, stream=False):
    cmd = [ASK]
    if greedy:
        cmd.append("--greedy")
    if stream:
        cmd.append("--stream")
    if max_tokens:
        cmd += ["--max-tokens", str(max_tokens)]
    cmd.append(prompt)
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    out = json.loads(r.stdout.strip().splitlines()[-1])
    out["prompt"] = prompt
    out["max_tokens"] = max_tokens
    return out


class Recorder:
    def __init__(self, trace=False):
        self.trace = trace
        self.asks = []
        self.tmp = tempfile.mkdtemp(prefix="afm-")
        os.chmod(self.tmp, 0o700)
        self.log_path = os.path.join(self.tmp, "log.txt")
        self.trace_path = os.path.join(self.tmp, "trace.txt")
        self.log_proc = None
        self.trace_proc = None

    def __enter__(self):
        build_ask()
        self.t0 = time.time()
        pred = 'process == "%s"' % PROVIDER
        self.log_fh = open(self.log_path, "w")
        self.log_proc = subprocess.Popen(
            ["log", "stream", "--style", "compact", "--predicate", pred],
            stdout=self.log_fh,
            stderr=subprocess.DEVNULL,
        )
        if self.trace:
            self.trace_fh = open(self.trace_path, "w")
            self.trace_proc = subprocess.Popen(
                ["sudo", "-n", "fs_usage", "-w", "-f", "filesys", "-f", "diskio"]
                + [PROVIDER],
                stdout=self.trace_fh,
                stderr=subprocess.DEVNULL,
            )
        deadline = time.time() + 8
        while time.time() < deadline and os.path.getsize(self.log_path) == 0:
            time.sleep(0.1)
        time.sleep(2.0 if self.trace else 0.5)
        return self

    def ask(self, prompt, tag=None, **kw):
        out = run_ask(prompt, **kw)
        out["tag"] = tag
        self.asks.append(out)
        return out

    def sleep(self, seconds):
        time.sleep(seconds)

    def __exit__(self, *exc):
        time.sleep(0.7)
        self.log_proc.terminate()
        self.log_proc.wait()
        self.log_fh.close()
        if self.trace_proc:
            pid = str(self.trace_proc.pid)
            subprocess.run(["sudo", "-n", "kill", "-INT", pid])
            try:
                self.trace_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                subprocess.run(["sudo", "-n", "kill", "-KILL", pid])
                self.trace_proc.wait()
            self.trace_fh.close()
        return False

    def session(self):
        """Parse and filter the captures, then delete the raw files."""
        s = {
            "version": 1,
            "trace": self.trace,
            "asks": self.asks,
            "os": platform.mac_ver()[0],
        }
        events = []
        with open(self.log_path, errors="replace") as f:
            for line in f:
                e = parse.parse_log_line(line)
                if e:
                    events.append(e)
        s["picks"], s["orphan_loops"] = parse.build_picks(events)
        if self.trace:
            s.update(filter_trace(self.trace_path, self.t0))
        keep = os.environ.get("AFM_KEEP_RAW") == "1"
        if not keep:
            shutil.rmtree(self.tmp, ignore_errors=True)
        else:
            s["raw_dir"] = self.tmp
        return s


def filter_trace(path, day_start):
    """Reduce a file trace to model asset I/O and operation counts."""
    ops = collections.Counter()
    reads, dev, writes, other = [], [], [], collections.Counter()
    expert_path, unparsed = None, 0
    with open(path, errors="replace") as f:
        for line in f:
            r = parse.parse_trace_line(line, day_start)
            if r is None:
                unparsed += 1 if line.strip() else 0
                continue
            op = r["op"]
            base = op.split("[")[0]
            ops[base] += 1
            asset = r.pop("asset")
            if parse.is_write(op):
                writes.append(
                    {
                        "t": r["t"],
                        "op": op,
                        "size": r.get("size", 0),
                        "asset": os.path.basename(asset) if asset else None,
                    }
                )
            elif base == "pread" and r.get("size") == EXPERT_READ:
                reads.append(r)
            elif base in ("RdData", "PgIn", "RdMeta") and asset:
                r["file"] = os.path.basename(asset)
                if r["file"] == parse.EXPERT_FILE:
                    expert_path = asset
                    dev.append(r)
                else:
                    other[r["file"]] += r.get("size", 0)
    out = {
        "ops": dict(ops),
        "reads": reads,
        "dev": dev,
        "writes": writes,
        "other_asset_bytes": dict(other),
        "unparsed_lines": unparsed,
    }
    if expert_path:
        full = expert_path
        if not full.startswith("/"):
            full = parse.ASSET_ROOT + full
        out["expert_file"] = full.split("AssetsV2/")[-1]
        try:
            out["expert_file_size"] = os.stat(full).st_size
        except OSError:
            out["expert_file_size"] = None
    return out
