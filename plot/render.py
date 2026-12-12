#!/usr/bin/env python3
# SPDX-License-Identifier: copyleft-next-0.3.1
"""Draw the graphs of one run.

Usage: plot/render.py results/<run> [--out DIR]

The graphs read the session files that the tests left in the run
directory. A graph is left out when its session is absent. Each graph
is written for a dark page and for a light page.
"""

import argparse
import collections
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from afm import analyze  # noqa: E402

READ = 0x48000
THEMES = {
    "light": {
        "bg": "#fcfcfb",
        "ink": "#1c1c1a",
        "soft": "#6b6b66",
        "grid": "#e4e4e0",
        "hit": "#2a78d6",
        "miss": "#eb6834",
        "dev": "#1baf7a",
    },
    "dark": {
        "bg": "#1a1a19",
        "ink": "#f0f0ec",
        "soft": "#a3a39c",
        "grid": "#33332f",
        "hit": "#3987e5",
        "miss": "#d95926",
        "dev": "#199e70",
    },
}


def load(run, subject, test):
    p = os.path.join(run, subject, test, "session.json")
    return json.load(open(p)) if os.path.exists(p) else None


def style(c):
    plt.rcParams.update(
        {
            "figure.facecolor": c["bg"],
            "axes.facecolor": c["bg"],
            "savefig.facecolor": c["bg"],
            "text.color": c["ink"],
            "axes.labelcolor": c["soft"],
            "axes.edgecolor": c["grid"],
            "xtick.color": c["soft"],
            "ytick.color": c["soft"],
            "grid.color": c["grid"],
            "axes.grid": True,
            "grid.linewidth": 0.6,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.axisbelow": True,
            "font.size": 10,
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "legend.frameon": False,
            "font.family": "DejaVu Sans",
        }
    )


def finish(fig, c, title, note, s):
    fig.suptitle(title, x=0.012, y=0.985, ha="left", fontsize=13, weight="bold")
    if s.get("synthetic"):
        note = "MADE-UP DATA for a layout check. Not a measurement. " + note
    fig.text(0.012, 0.012, note, ha="left", va="bottom", fontsize=8, color=c["soft"])


def picks_of(s, i):
    return analyze.picks_of(s["asks"], s["picks"], i)


def fig_timeline(s, c):
    """One new-topic request: picks, misses, and the reads below them."""
    new = [i for i, a in enumerate(s["asks"]) if a.get("tag") == "new"]
    if not new:
        new = list(range(len(s["asks"])))
    i = max(new, key=lambda i: sum(p["misses"] or 0 for p in picks_of(s, i)[1:]))
    ps = picks_of(s, i)
    t0 = ps[0]["t"]
    reads = [
        r
        for r in s.get("reads", [])
        if ps[0]["t"] - 0.01 <= r["t"] <= ps[-1]["t"] + 0.1
    ]
    if reads:
        fig, ax = plt.subplots(3, 1, figsize=(10, 7.6), height_ratios=[1, 1.2, 1.6])
    else:
        fig, ax = plt.subplots(2, 1, figsize=(10, 4.9), height_ratios=[1, 1.2])
        ax = list(ax) + [None]
    x = [p["t"] - t0 for p in ps]
    m = [p["misses"] or 0 for p in ps]
    ax[0].bar(x, [p["hits"] or 0 for p in ps], width=0.05, color=c["hit"])
    ax[0].set_ylabel("experts found\nin memory")
    ax[0].set_title(
        "Experts found in memory: %d at the prompt pick, median %d at a repick"
        % (ps[0]["hits"] or 0, analyze.median([p["hits"] or 0 for p in ps[1:]] or [0]))
    )
    ax[1].bar(x, m, width=0.05, color=c["miss"])
    for xi, mi in zip(x, m):
        ax[1].text(xi, mi, " %d" % mi, ha="center", va="bottom", fontsize=8)
    ax[1].set_ylabel("experts missing\n(cache misses)")
    ax[1].set_title(
        "Experts missing: %d at the prompt pick, %d at the repicks together"
        % (m[0], sum(m[1:]))
    )
    ax[1].set_ylim(0, max(m + [1]) * 1.45)
    if reads:
        per = collections.Counter()
        for r in reads:
            k = min(range(len(ps)), key=lambda k: abs(ps[k]["t"] - r["t"]))
            per[k] += 1
        for k, n in per.items():
            ax[1].text(
                x[k],
                m[k] + max(m) * 0.11,
                "%.1f MB" % (n * READ / 1e6),
                ha="center",
                va="bottom",
                fontsize=8,
                color=c["soft"],
            )
        k = max(per, key=per.get)
        p = ps[k]
        burst = sorted(
            (
                r
                for r in reads
                if p["t"] - 0.003 <= r["t"] <= (p["t_end"] or p["t"]) + 0.003
            ),
            key=lambda r: r["t"] - r["dur"],
        )
        for row, r in enumerate(burst):
            ax[2].plot(
                [(r["t"] - r["dur"] - p["t"]) * 1e3, (r["t"] - p["t"]) * 1e3],
                [row + 1, row + 1],
                color=c["miss"],
                lw=3,
                solid_capstyle="butt",
            )
        if p["t_end"]:
            ax[2].axvspan(
                0, (p["t_end"] - p["t"]) * 1e3, color=c["hit"], alpha=0.12, lw=0
            )
            ax[2].text(
                (p["t_end"] - p["t"]) * 1e3,
                len(burst) + 0.6,
                "cache work ends ",
                ha="right",
                va="bottom",
                fontsize=8,
                color=c["soft"],
            )
        ax[2].set_ylim(0, len(burst) + 2.5)
        ax[2].yaxis.get_major_locator().set_params(integer=True)
        ax[2].set_ylabel("read number")
        ax[2].set_xlabel(
            "milliseconds from the pick at %.1f s (a line is one 288 KiB read, from call to return)"
            % x[k]
        )
        ax[2].set_title(
            "Zoom on one pick: its %d reads overlap and end within milliseconds"
            % len(burst)
        )
    for a in ax[:2]:
        a.set_xlim(-0.15, x[-1] + 0.25)
    ax[1].set_xlabel(
        "seconds from the first pick of the request (one pick per 32 tokens)"
    )
    finish(
        fig,
        c,
        "One request: selection, cache and drive",
        "A bar is one pick. Bar widths are not to scale: a pick takes about 10 ms.",
        s,
    )
    return fig


def fig_miss_read(s, c):
    per, outside = analyze.join_reads(s["picks"], s["reads"])
    cnt = collections.Counter(
        (p["misses"] or 0, len(r)) for p, r in zip(s["picks"], per)
    )
    fig, ax = plt.subplots(figsize=(5.6, 5.4))
    hi = max(max(k) for k in cnt) + 2
    ax.plot([0, hi], [0, hi], color=c["soft"], lw=1, ls="--", label="reads = misses")
    xs, ys = zip(*cnt)
    ax.scatter(
        xs,
        ys,
        s=[30 + 14 * cnt[k] for k in cnt],
        color=c["miss"],
        edgecolor=c["bg"],
        linewidth=1.5,
        label="picks (larger = more picks)",
        zorder=3,
    )
    ax.set_xlabel("cache misses that the provider logs for a pick")
    ax.set_ylabel("288 KiB reads of the expert file in that pick")
    ax.set_aspect("equal")
    ax.legend(loc="upper left")
    n = sum(cnt.values())
    eq = sum(v for k, v in cnt.items() if k[0] == k[1])
    ax.set_title("%d of %d picks: reads equal misses" % (eq, n))
    finish(
        fig,
        c,
        "One miss is one read",
        "%d reads in total; %d outside a pick." % (len(s["reads"]), len(outside)),
        s,
    )
    return fig


def cdf(ax, v, color, label):
    v = sorted(v)
    ax.step(
        v,
        [(i + 1) / len(v) for i in range(len(v))],
        where="post",
        color=color,
        lw=2,
        label=label,
    )


def fig_latency(s, c):
    d = [r["dur"] * 1e3 for r in s["reads"]]
    q = analyze.in_flight(s["reads"])
    fig, ax = plt.subplots(1, 2, figsize=(10, 4.6))
    cdf(ax[0], d, c["miss"], "read call (pread)")
    if s.get("dev"):
        cdf(ax[0], [x["dur"] * 1e3 for x in s["dev"]], c["dev"], "device command")
        ax[0].legend(loc="upper left")
    ax[0].set_xlabel("milliseconds for one 288 KiB read")
    ax[0].set_ylabel("share of reads")
    ax[0].set_ylim(0, 1.02)
    ax[0].set_xlim(0, None)
    ax[0].set_title(
        "%d reads: p50 %.2f, p90 %.2f, p99 %.2f ms"
        % ((len(d),) + tuple(analyze.pct(d, p) for p in (50, 90, 99)))
    )
    by = collections.defaultdict(list)
    for dur, depth in zip(d, q):
        by[depth].append(dur)
    ax[1].scatter(
        q, d, s=14, color=c["miss"], alpha=0.45, linewidth=0, label="one read"
    )
    ks = sorted(by)
    ax[1].plot(
        ks,
        [analyze.median(by[k]) for k in ks],
        color=c["ink"],
        lw=2,
        marker="o",
        ms=4,
        label="median",
    )
    ax[1].set_xlabel("reads in flight at the same time")
    ax[1].set_ylabel("milliseconds")
    ax[1].set_ylim(0, None)
    ax[1].legend(loc="upper left")
    ax[1].set_title("Latency against load: up to %d at once" % max(q))
    finish(
        fig,
        c,
        "Read latency",
        "Times come from the system call trace. A device command is the read below the system call.",
        s,
    )
    return fig


def fig_offsets(s, c):
    size = s.get("expert_file_size") or max(r["off"] for r in s["reads"]) + READ
    reads = sorted(s["reads"], key=lambda r: r["t"])
    fig, ax = plt.subplots(1, 2, figsize=(10, 4.8), width_ratios=[1.5, 1])
    ax[0].scatter(
        range(len(reads)),
        [r["off"] / 2**30 for r in reads],
        s=12,
        color=c["miss"],
        linewidth=0,
    )
    ax[0].set_ylim(0, size / 2**30)
    ax[0].set_xlabel("reads in time order")
    ax[0].set_ylabel("offset in the expert file (GiB)")
    ax[0].set_title("Reads land all over the %.1f GiB file" % (size / 2**30))
    srt = sorted(r["off"] for r in reads)
    gaps = [(b - a - READ) / 2**20 for a, b in zip(srt, srt[1:])]
    if gaps:
        import math

        lo = math.floor(math.log10(max(min(gaps), 0.01)))
        hi = math.ceil(math.log10(max(gaps)))
        bins = [10 ** (lo + k * (hi - lo) / 24) for k in range(25)]
        ax[1].yaxis.get_major_locator().set_params(integer=True)
        ax[1].hist(
            [max(g, 0.011) for g in gaps],
            bins=bins,
            color=c["miss"],
            edgecolor=c["bg"],
            linewidth=1,
        )
        ax[1].set_xscale("log")
    ax[1].set_xlabel("gap to the nearest read, by offset (MiB)")
    ax[1].set_ylabel("reads")
    adj = sum(1 for g in gaps if g == 0)
    ax[1].set_title("%d of %d reads touch a neighbor" % (adj, len(reads)))
    share = len(set(srt)) * READ / size
    finish(
        fig,
        c,
        "Where the reads land",
        "This run paged in %.1f MB, which is %.2f%% of the file. Each offset is a multiple of 32 KiB."
        % (len(srt) * READ / 1e6, 100 * share),
        s,
    )
    return fig


def strip(ax, groups, c, unit):
    import random

    rng = random.Random(1)
    for k, (name, v, col) in enumerate(groups):
        ax.scatter(
            [k + (rng.random() - 0.5) * 0.5 for _ in v],
            v,
            s=16,
            color=col,
            alpha=0.5,
            linewidth=0,
        )
        m = analyze.median(v)
        ax.plot([k - 0.35, k + 0.35], [m, m], color=c["ink"], lw=2)
        ax.text(
            k,
            max(v) * 1.04,
            "median %.3g %s" % (m, unit),
            ha="center",
            va="bottom",
            fontsize=9,
            color=c["ink"],
        )
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(["%s\n(%d)" % (g[0], len(g[1])) for g in groups])
    ax.set_xlim(-0.6, len(groups) - 0.4)
    ax.set_ylim(0, max(max(g[1]) for g in groups) * 1.15)
    ax.grid(axis="x", visible=False)


def fig_decode(s, c):
    rp = [p for p in s["picks"] if not p["prompt_pick"] and p["t_end"]]
    miss = [(p["t_end"] - p["t"]) * 1e3 for p in rp if p["misses"]]
    hit = [(p["t_end"] - p["t"]) * 1e3 for p in rp if not p["misses"]]
    iv = []
    for i in range(len(s["asks"])):
        iv += analyze.intervals(picks_of(s, i))
    rm = [32 / x["dt"] for x in iv if x["misses"]]
    rh = [32 / x["dt"] for x in iv if not x["misses"]]
    if min(len(miss), len(hit), len(rm), len(rh)) < 2:
        return None
    fig, ax = plt.subplots(1, 2, figsize=(10, 4.8))
    strip(
        ax[0],
        [("pick with no miss", hit, c["hit"]), ("pick with misses", miss, c["miss"])],
        c,
        "ms",
    )
    ax[0].set_ylabel("milliseconds from the pick to the end of the cache work")
    gap = analyze.median([x["dt"] for x in iv]) * 1e3
    ax[0].set_title("Pick duration (picks are %.0f ms apart)" % gap)
    strip(
        ax[1],
        [
            ("after a pick\nwith no miss", rh, c["hit"]),
            ("after a pick\nwith misses", rm, c["miss"]),
        ],
        c,
        "tok/s",
    )
    ax[1].set_ylabel("tokens per second over the next 32 tokens")
    ax[1].set_title(
        "Decode rate after the pick: ratio %.3f"
        % (analyze.median(rm) / analyze.median(rh))
    )
    finish(
        fig,
        c,
        "What an expert load costs the request",
        "A dot is one pick after the first. Times come from the provider's log lines.",
        s,
    )
    return fig


def fig_working_set(s, c):
    n = len(s["asks"]) // 2
    mb = [
        sum(p["misses"] or 0 for p in picks_of(s, i)) * READ / 1e6 for i in range(2 * n)
    ]
    first = [(picks_of(s, i)[0]["misses"] or 0) * READ / 1e6 for i in range(2 * n)]
    fig, ax = plt.subplots(figsize=(10, 4.6))
    x = list(range(1, 2 * n + 1))
    ax.bar(
        x, first, width=0.7, color=c["miss"], label="at the pick made from the prompt"
    )
    ax.bar(
        x,
        [a - b for a, b in zip(mb, first)],
        width=0.7,
        bottom=first,
        color=c["hit"],
        edgecolor=c["bg"],
        linewidth=1,
        label="at later picks, during generation",
    )
    ax.axvline(n + 0.5, color=c["soft"], lw=1, ls="--")
    top = max(mb + [1])
    ax.text(
        n / 2 + 0.5,
        top * 1.08,
        "ten topics, first time",
        ha="center",
        fontsize=9,
        color=c["soft"],
    )
    ax.text(
        n * 1.5 + 0.5,
        top * 1.08,
        "the same ten topics again",
        ha="center",
        fontsize=9,
        color=c["soft"],
    )
    ax.set_ylim(0, top * 1.2)
    ax.set_xticks(x)
    ax.set_xlabel("request")
    ax.set_ylabel("megabytes of experts read from the drive")
    ax.legend(loc="upper right", bbox_to_anchor=(1, 0.9))
    ax.grid(axis="x", visible=False)
    ax.set_title("First pass %.1f MB, second pass %.1f MB" % (sum(mb[:n]), sum(mb[n:])))
    finish(
        fig,
        c,
        "Expert bytes loaded per request",
        "Megabytes are cache misses times 288 KiB. The size of one read comes from the file trace.",
        s,
    )
    return fig


def fig_budget(s, c):
    per, _ = analyze.join_reads(s["picks"], s["reads"])
    bursts = []
    for p, rs in zip(s["picks"], per):
        if rs:
            t0 = min(r["t"] - r["dur"] for r in rs)
            t1 = max(r["t"] for r in rs)
            bursts.append(
                (len(rs), (t1 - t0) * 1e3, len(rs) * READ / 1e6 / max(t1 - t0, 1e-6))
            )
    new = [i for i, a in enumerate(s["asks"]) if a.get("tag") in ("new", "cold")]
    secs = sum(s["asks"][i]["seconds"] for i in new)
    avg = sum(r["size"] for r in s["reads"]) / 1e6 / secs
    fig, ax = plt.subplots(1, 2, figsize=(10, 4.6))
    ax[0].scatter(
        [b[0] for b in bursts],
        [b[1] for b in bursts],
        s=26,
        color=c["miss"],
        edgecolor=c["bg"],
        linewidth=1,
    )
    ax[0].set_xlabel("reads in the burst of one pick")
    ax[0].set_ylabel("milliseconds from first submit to last completion")
    ax[0].set_ylim(0, None)
    ax[0].set_xlim(0, None)
    ax[0].set_title("A burst ends in milliseconds")
    rates = sorted(b[2] for b in bursts)
    names = ["average over\nrequests with reads", "median burst", "fastest burst"]
    vals = [avg, analyze.median(rates), rates[-1]]
    ax[1].barh(names, vals, color=[c["hit"], c["miss"], c["miss"]], height=0.55)
    for k, v in enumerate(vals):
        ax[1].text(v, k, "  %.3g MB/s" % v, va="center", fontsize=9)
    ax[1].set_xscale("log")
    ax[1].set_xlim(min(vals) / 3, max(vals) * 8)
    ax[1].invert_yaxis()
    ax[1].grid(axis="y", visible=False)
    ax[1].set_xlabel("megabytes per second (log scale)")
    ax[1].set_title(
        "Bursts are %.0f times the average rate" % (analyze.median(rates) / avg)
    )
    busy = sum(b[1] for b in bursts) / 1e3 / secs
    finish(
        fig,
        c,
        "The load on the drive",
        "Reads are in flight for %.2f%% of the generation time of the requests with reads."
        % (100 * busy),
        s,
    )
    return fig


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run")
    ap.add_argument("--out")
    ap.add_argument("--storage", help="session file to use for the storage graphs")
    args = ap.parse_args()
    out = args.out or os.path.join(args.run, "plots")
    os.makedirs(out, exist_ok=True)
    st = json.load(open(args.storage)) if args.storage else load(args.run, "io", "0001")
    dec = load(args.run, "decode", "0001")
    ws = load(args.run, "cache", "0002")
    jobs = []
    if st and st.get("reads"):
        jobs += [
            ("request-timeline", fig_timeline, st),
            ("miss-is-read", fig_miss_read, st),
            ("read-latency", fig_latency, st),
            ("read-offsets", fig_offsets, st),
            ("drive-load", fig_budget, st),
        ]
    elif dec:
        jobs.append(("request-timeline", fig_timeline, dec))
    if dec or st:
        jobs.append(("load-cost", fig_decode, dec or st))
    if ws:
        jobs.append(("working-set", fig_working_set, ws))
    for name, fn, s in jobs:
        for theme, c in THEMES.items():
            style(c)
            fig = fn(s, c)
            if fig is None:
                print("skip %s: too few samples" % name)
                break
            fig.set_layout_engine("constrained", rect=(0, 0.045, 1, 0.885))
            path = os.path.join(out, "%s-%s.png" % (name, theme))
            fig.savefig(path, dpi=170)
            plt.close(fig)
            print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
