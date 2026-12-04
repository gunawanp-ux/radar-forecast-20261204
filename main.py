#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot JSON from /input/<id>.in and writes a ranked list of at
most 10 eligible game ids (visits < 25,000) to /output/<id>.out.

Method
------
For every eligible game we estimate its total visits 30 days after the
snapshot and rank games by that estimate, keeping only games whose estimate
clears 90,000 visits.  The estimate is built from the game's own 14-day
history:

* Jump cleaning: a day that is more than 4x the median of the previous three
  days is a one-day spike (it fades within days and never breaks out), so it
  is replaced by that local median before any fitting.
* Trend: a log-linear fit of the cleaned daily visits gives the daily growth
  slope and the fitted level at the last day (fit_end).
* Spike filter: a game whose biggest day is more than 2x its fitted level
  is a spike game and is skipped.  On the 12 public practice snapshots this
  keeps all 51 older breakouts while dropping 579 of 1,978 non-breakouts.
* Projection: the future daily growth rate is only a fraction of the past
  slope (fitted on the practice snapshots: future rate = 0.005 + 0.5 * slope,
  capped at 0.25/day), because growth decays.  The 30-day gain is the
  geometric sum of the fitted level growing at that rate, multiplied by a
  small staying-power factor from the favorites share and session length.
* Week gate: in a week where nothing breaks out the whole platform drifts
  down.  We measure it with the median week2/week1 ratio of the established
  games (25,000+ visits).  When that median is under 0.89 we only trust an
  overwhelming pick (estimate >= 250,000); otherwise we output the empty
  list, which is the only answer that scores on a no-breakout week.
* New launches (under 5 days of history) are skipped: their launch ramp
  says nothing about their future growth, and on the practice snapshots
  picking them only pushed real growers down the list.

The program is deterministic: no randomness, no dict-order dependence, and
ties in the ranking break on the game id.  It runs in milliseconds on a
340-game snapshot, far inside the 2-second cap.
"""

import json
import math
import os
import sys

ELIGIBLE_MAX = 25000          # a game is eligible below this many visits
TARGET = 100000               # a breakout reaches this many visits
DAYS_AHEAD = 30               # breakout window after the snapshot
MARGIN = 0.9                  # keep games whose estimate clears 90% of target
WEAK_WEEK_CUTOFF = 0.89       # established-game median ratio below this = dead week
WEAK_WEEK_BAR = 250000        # overwhelming estimate needed to pick in a dead week
SPIKE_CUTOFF = 2.0            # max day over fitted level: above this is a spike game
JUMP_CUTOFF = 4.0             # a day over 4x its local median is a spike day
ALPHA = 0.5                   # fraction of the past slope that survives
BASE_RATE = 0.005             # baseline future daily growth rate
RATE_CAP = 0.25               # fastest future daily growth rate we believe
FAV_WEIGHT = 2.0              # staying-power boost per unit favorites share
SESS_WEIGHT = 0.3             # staying-power boost per 25 min of session length
MAX_PICKS = 10


def median(values):
    ordered = sorted(values)
    n = len(ordered)
    if n == 0:
        return 0.0
    if n % 2:
        return float(ordered[n // 2])
    return (ordered[n // 2 - 1] + ordered[n // 2]) / 2.0


def analyse(game):
    """Estimate one game's trend from its daily visits."""
    daily = game["daily_visits"]
    n = len(daily)
    last3 = sum(daily[-3:]) / 3.0 if n >= 3 else (sum(daily) / float(n) if n else 0.0)

    # Replace spike days with the median of the previous three days, then
    # fit log(visits) against day index.  Spikes would otherwise drag the
    # slope up and the level with them.
    clean = []
    for i, value in enumerate(daily):
        if value <= 0:
            continue
        if i >= 3:
            prev = [v for v in daily[max(0, i - 3):i] if v > 0]
            if prev and value > JUMP_CUTOFF * max(median(prev), 1.0):
                clean.append((i, math.log(max(median(prev), 1.0))))
                continue
        clean.append((i, math.log(value)))

    if len(clean) >= 4:
        mean_i = sum(i for i, _ in clean) / len(clean)
        mean_y = sum(y for _, y in clean) / len(clean)
        denom = sum((i - mean_i) ** 2 for i, _ in clean)
        slope = (
            sum((i - mean_i) * (y - mean_y) for i, y in clean) / denom
            if denom
            else 0.0
        )
        fit_end = math.exp(mean_y + slope * ((n - 1) - mean_i))
    else:
        slope = 0.0
        fit_end = last3

    spike = max(daily) / fit_end if fit_end > 0 else 99.0
    return {
        "visits": game["visits"],
        "fav": game["favorites"] / game["visits"] if game["visits"] else 0.0,
        "sess": game["avg_session_min"],
        "days": game["days_since_release"],
        "nonzero": len([v for v in daily if v > 0]),
        "slope": slope,
        "fit_end": fit_end,
        "spike": spike,
    }


def predicted_total(a):
    """Predicted visits 30 days after the snapshot."""
    rate = BASE_RATE + ALPHA * max(a["slope"], 0.0)
    rate = min(rate, RATE_CAP)
    if rate > 0.003:
        growth_sum = (1.0 + rate) * ((1.0 + rate) ** DAYS_AHEAD - 1.0) / rate
    else:
        growth_sum = float(DAYS_AHEAD)
    stay = 1.0 + FAV_WEIGHT * (a["fav"] - 0.05) + SESS_WEIGHT * (a["sess"] - 15.0) / 25.0
    stay = max(stay, 0.5)
    return a["visits"] + a["fit_end"] * growth_sum * stay


def rank(snapshot):
    games = snapshot.get("games", [])

    # Platform drift from the established games: in a viral week the whole
    # platform drifts up, in a dead week it drifts down.
    ratios = []
    for game in games:
        if game["visits"] >= ELIGIBLE_MAX:
            daily = game["daily_visits"]
            half = len(daily) // 2
            ratios.append((sum(daily[half:]) + 1.0) / (sum(daily[:half]) + 1.0))
    weak_week = bool(ratios) and median(ratios) < WEAK_WEEK_CUTOFF

    ranked = []
    for game in games:
        if game["visits"] >= ELIGIBLE_MAX:
            continue
        a = analyse(game)
        # New launches have no usable trend, and spike games fade.
        if a["days"] < 5 or a["nonzero"] < 4 or a["spike"] >= SPIKE_CUTOFF:
            continue
        ranked.append((predicted_total(a), game["id"]))

    # Highest estimate first; game id breaks ties so the output is stable.
    ranked.sort(key=lambda item: (-item[0], item[1]))
    bar = WEAK_WEEK_BAR if weak_week else TARGET * MARGIN
    return [gid for estimate, gid in ranked if estimate >= bar][:MAX_PICKS]


def find_input():
    """Locate the snapshot: an explicit path, else the single file in /input."""
    if len(sys.argv) > 1:
        return sys.argv[1], None
    try:
        names = sorted(name for name in os.listdir("/input") if name.endswith(".in"))
    except OSError:
        return None, None
    if not names:
        return None, None
    return os.path.join("/input", names[0]), names[0][:-3]


def main():
    in_path, stem = find_input()
    if in_path is None:
        picks = []
    else:
        with open(in_path, "r", encoding="utf-8") as handle:
            snapshot = json.load(handle)
        picks = rank(snapshot)

    if len(sys.argv) > 2:
        out_path = sys.argv[2]
    elif stem is not None:
        out_path = os.path.join("/output", stem + ".out")
    else:
        out_path = "/output/answer.out"
    parent = os.path.dirname(out_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"ranked": picks}, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
