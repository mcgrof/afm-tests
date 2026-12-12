# SPDX-License-Identifier: copyleft-next-0.3.1
"""A made-up session with the same form as a recorded one.

It lets the joins and the graphs run on a machine that has no model.
Its numbers are not measurements.
"""

import random

READ = 0x48000
UNIT = 32 * 1024
FILE_SIZE = 151007 * UNIT


def session(seed=1, new=4, repeat=2, tokens=256):
    rng = random.Random(seed)
    asks, picks, reads, dev = [], [], [], []
    t, used = 100.0, set()
    for i in range(new + repeat):
        fresh = i < new
        start, pos = t, 40 + rng.randrange(30)
        n = tokens // 32 + 1
        for k in range(n):
            if not fresh:
                miss = 0
            elif k == 0:
                miss = rng.randrange(8, 30)
            else:
                miss = rng.choice([0, 0, 1, 2, 3, 5])
            dur = 0.008 + 0.0004 * miss + rng.random() * 0.002
            for _ in range(miss):
                while True:
                    off = rng.randrange(FILE_SIZE // UNIT - 9) * UNIT
                    if all(abs(off - o) >= READ for o in used):
                        break
                used.add(off)
                d = 0.0007 + 0.00005 * miss + rng.random() * 0.001
                end = t + 0.002 + rng.random() * (dur - 0.004) + d
                end = min(end, t + dur - 0.0005)
                reads.append(
                    {
                        "t": end,
                        "op": "pread",
                        "dur": d + 0.0002,
                        "size": READ,
                        "raw_off": off,
                        "off": off,
                        "fd": 3,
                    }
                )
                dev.append(
                    {
                        "t": end - 0.0001,
                        "op": "RdData[ANT1]",
                        "dur": d,
                        "size": READ,
                        "lba": off // 4096,
                        "file": "ifp_rasterized_weights.bin",
                    }
                )
            picks.append(
                {
                    "t": t,
                    "pos": pos,
                    "prompt_pick": k == 0,
                    "hits": 1012 - miss,
                    "misses": miss,
                    "purges": 0,
                    "t_end": t + dur,
                }
            )
            pos = (pos // 32 + 1) * 32
            t += 0.64 + rng.random() * 0.03
        asks.append(
            {
                "availability": "available",
                "start": start - 0.02,
                "end": t - 0.3,
                "seconds": t - 0.3 - start + 0.02,
                "chars": 900,
                "sha256": "0" * 64,
                "tag": "new" if fresh else "repeat",
                "prompt": "made-up %d" % i,
                "max_tokens": tokens,
            }
        )
        t += 1.0
    reads.sort(key=lambda r: r["t"])
    dev.sort(key=lambda r: r["t"])
    return {
        "version": 1,
        "synthetic": True,
        "trace": True,
        "asks": asks,
        "picks": picks,
        "orphan_loops": 0,
        "reads": reads,
        "dev": dev,
        "writes": [],
        "ops": {"pread": len(reads)},
        "other_asset_bytes": {},
        "unparsed_lines": 0,
        "expert_file": "made-up/ifp_rasterized_weights.bin",
        "expert_file_size": FILE_SIZE,
        "seed": seed,
    }
