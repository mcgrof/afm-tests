# SPDX-License-Identifier: copyleft-next-0.3.1
"""Parsers for the provider log and for the fs_usage file trace.

Both sources are text. The parsers keep numbers and asset paths only.
"""

import datetime
import re

EXPERT_FILE = "ifp_rasterized_weights.bin"
ASSET_MARK = "_UAF_FM_GenerativeModels/"
ASSET_ROOT = "/System/Library/AssetsV2/com_apple_MobileAsset"

LOG_TS = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+)")
PICK = re.compile(r"Picking IFP experts at position=(\d+) isPromptPick=(\w+)")
REPICK = re.compile(r"Repicking experts at position (\d+)")
LOOP = re.compile(
    r"Work loop execution ended \(hits: (\d+), misses: (\d+), purges: (\d+)\)"
)

TRACE = re.compile(
    r"^(\d\d:\d\d:\d\d\.\d+)\s+(\S+)\s+(.*?)\s+(\d+\.\d{6})"
    r"(?:\s+W)?(?:\s+(\S+))?\s*$"
)
FIELD = re.compile(r"\b([A-Z])=0x([0-9a-fA-F]+)")
WRITE_OPS = ("write", "pwrite", "writev", "pwritev", "WrData", "WrMeta")


def decode_offset(raw, size):
    """File offset of a pread line.

    fs_usage prints the byte count in the high 32 bits of the O field
    on the system under test (B=0x10 gives O=0x10004fffc0). Remove it
    when it is there; else the field is the plain offset.
    """
    if size and raw >> 32 == size:
        return raw - (size << 32)
    if size and raw >= size << 32:
        return raw - (size << 32)
    return raw


def log_time(text):
    """Epoch seconds of a compact log timestamp in local time."""
    fmt = "%Y-%m-%d %H:%M:%S.%f"
    return datetime.datetime.strptime(text, fmt).timestamp()


def parse_log_line(line):
    """Return an event dict for a selection or cache line, else None."""
    m = LOG_TS.match(line)
    if not m:
        return None
    t = log_time(m.group(1))
    p = PICK.search(line)
    if p:
        return {
            "kind": "pick",
            "t": t,
            "pos": int(p.group(1)),
            "prompt_pick": p.group(2) == "true",
        }
    p = REPICK.search(line)
    if p:
        return {"kind": "repick", "t": t, "pos": int(p.group(1))}
    p = LOOP.search(line)
    if p:
        return {
            "kind": "loop",
            "t": t,
            "hits": int(p.group(1)),
            "misses": int(p.group(2)),
            "purges": int(p.group(3)),
        }
    return None


def build_picks(events):
    """Join each pick line with the cache work loop that follows it."""
    picks, orphans, cur = [], 0, None
    for e in sorted(events, key=lambda e: e["t"]):
        if e["kind"] == "pick":
            if cur:
                picks.append(cur)
            cur = dict(e, hits=None, misses=None, purges=None, t_end=None)
            del cur["kind"]
        elif e["kind"] == "loop":
            if cur is None:
                orphans += 1
                continue
            cur.update(
                hits=e["hits"],
                misses=e["misses"],
                purges=e["purges"],
                t_end=e["t"],
            )
            picks.append(cur)
            cur = None
    if cur:
        picks.append(cur)
    return picks, orphans


def trace_time(text, day_start):
    """Epoch seconds of a time-of-day stamp on or after day_start."""
    h, m, s = text.split(":")
    sec = int(h) * 3600 + int(m) * 60 + float(s)
    base = datetime.datetime.fromtimestamp(day_start).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    t = base.timestamp() + sec
    if t < day_start - 43200:
        t += 86400
    return t


def parse_trace_line(line, day_start):
    """Return a dict for one fs_usage line, else None.

    The time stamp is the completion time. `dur` is the elapsed time.
    """
    m = TRACE.match(line.rstrip("\n"))
    if not m:
        return None
    stamp, op, rest, dur, _proc = m.groups()
    fields = {k: int(v, 16) for k, v in FIELD.findall(rest)}
    out = {
        "t": trace_time(stamp, day_start),
        "op": op,
        "dur": float(dur),
        "asset": None,
    }
    if ASSET_MARK in rest or ASSET_ROOT in rest:
        mark = ASSET_MARK if ASSET_MARK in rest else ASSET_ROOT
        out["asset"] = rest[rest.index(mark) :].split()[0]
    if "B" in fields:
        out["size"] = fields["B"]
    if "O" in fields:
        out["raw_off"] = fields["O"]
        out["off"] = decode_offset(fields["O"], fields.get("B", 0))
    if "D" in fields:
        out["lba"] = fields["D"]
    if "F" in fields:
        out["fd"] = fields["F"]
    return out


def is_write(op):
    return op.split("[")[0] in WRITE_OPS
