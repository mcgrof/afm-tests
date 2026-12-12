# SPDX-License-Identifier: copyleft-next-0.3.1
"""Joins and statistics over one recorded session."""

SLACK = 0.003


def pct(values, q):
    """Percentile q (0 to 100) with linear interpolation."""
    v = sorted(values)
    if not v:
        return None
    k = (len(v) - 1) * q / 100.0
    lo = int(k)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def median(values):
    return pct(values, 50)


def join_reads(picks, reads, slack=SLACK):
    """Give each read the index of the pick whose window holds it.

    The window of a pick runs from its log line to the end of the cache
    work loop. A read belongs to a pick when its completion time is in
    the window. Returns (reads per pick, reads outside any window).
    """
    per = [[] for _ in picks]
    outside = []
    for r in reads:
        for i, p in enumerate(picks):
            end = p["t_end"] if p["t_end"] is not None else p["t"]
            if p["t"] - slack <= r["t"] <= end + slack:
                per[i].append(r)
                break
        else:
            outside.append(r)
    return per, outside


def in_flight(reads):
    """For each read, the number of reads in flight when it completes."""
    spans = [(r["t"] - r["dur"], r["t"]) for r in reads]
    out = []
    for s, e in spans:
        out.append(sum(1 for s2, e2 in spans if s2 < e and e2 > s))
    return out


def pair_device(reads, dev, slack=0.0005):
    """Pair each system-call read with the device read below it.

    A device read completes just before its system call returns and
    takes no longer than it. Returns a list of (read, device read).
    """
    pairs, used = [], set()
    for d in sorted(dev, key=lambda d: d["t"]):
        best, gap = None, None
        for i, r in enumerate(reads):
            if i in used or r.get("size") != d.get("size"):
                continue
            g = r["t"] - d["t"]
            if g < -slack or r["dur"] < d["dur"] - slack:
                continue
            if gap is None or g < gap:
                best, gap = i, g
        if best is not None and gap < 0.005:
            used.add(best)
            pairs.append((reads[best], d))
    return pairs


def intervals(picks):
    """Time between successive repicks that are 32 tokens apart."""
    out = []
    for a, b in zip(picks, picks[1:]):
        if a["prompt_pick"] or b["pos"] - a["pos"] != 32:
            continue
        out.append({"dt": b["t"] - a["t"], "misses": a["misses"] or 0})
    return out


def picks_of(asks, picks, i):
    """Picks that belong to request i, by time.

    A pick belongs to the request that is open when the log line is
    written. Requests can follow each other within 20 ms, so the
    window ends where the next request starts.
    """
    lo, hi = asks[i]["start"], asks[i]["end"] + 0.05
    if i + 1 < len(asks):
        hi = min(hi, asks[i + 1]["start"])
    return [p for p in picks if lo <= p["t"] < hi]
