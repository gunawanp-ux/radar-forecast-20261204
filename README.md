[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/gunawanp-ux/radar-forecast-20261204/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/gunawanp-ux/radar-forecast-20261204/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

# Undervisited Radar

A forecaster for make.fun's
["Undervisited Radar: Rank the Next Roblox Breakout"](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
bounty. `main.py` reads one snapshot of Roblox game records from
`/input/<id>.in` and writes a ranked shortlist of at most 10 eligible game
ids (under 25,000 visits) to `/output/<id>.out` — the games most likely to
pass 100,000 visits within the 30 days after the snapshot.

## How it scores games

For every eligible game the program estimates its total visits 30 days after
the snapshot and keeps only games whose estimate clears 90,000 visits,
ranked highest first:

- **Jump cleaning.** A day more than 4x the median of the previous three
  days is a one-day spike (it fades within days and never breaks out), so it
  is replaced by that local median before any fitting.
- **Trend.** A log-linear fit of the cleaned 14-day history gives the daily
  growth slope and the fitted level at the last day.
- **Spike filter.** A game whose biggest day is more than 2x its fitted
  level is a spike game and is skipped. On the 12 public practice snapshots
  this keeps all 51 older breakouts while dropping 579 of 1,978
  non-breakouts.
- **Projection.** The future daily growth rate is only a fraction of the
  past slope (future rate = 0.005 + 0.5 × slope, capped at 0.25/day),
  because growth decays. The 30-day gain is the geometric sum of the fitted
  level growing at that rate, nudged up by staying power: the favorites
  share and the average session length.
- **Week gate.** In a week where nothing breaks out the whole platform
  drifts down. The program measures it with the median week2/week1 ratio
  of the established games (25,000+ visits). When that median is under
  0.89 it only trusts an overwhelming pick (estimate ≥ 250,000); otherwise
  it answers with the empty list, the only answer that scores on a
  no-breakout week.
- **New launches** (under 5 days of history) are skipped: their launch ramp
  says nothing about their future growth, and on the practice snapshots
  picking them only pushed real growers down the list.

The program is deterministic (no randomness, ties break on the game id) and
runs in about 0.05 seconds on a 340-game snapshot, far inside the 2-second
cap.

## Practice-snapshot results

Checked locally with the kit's checker (`node
examples/reference/checker/pack/main.ts`), bar 0.4 for the practice
snapshots and 1.0 for the example:

| Case | Kind | Score | Result |
| --- | --- | --- | --- |
| ex1 | example (Tiny Tycoon 2) | 1.0000 | pass |
| p01 | quiet | 0.6131 | pass |
| p02 | quiet | 0.6131 | pass |
| p03 | quiet | 0.7654 | pass |
| p04 | normal | 0.5531 | pass |
| p05 | normal | 0.6367 | pass |
| p06 | normal | 0.4483 | pass |
| p07 | viral | 0.6461 | pass |
| p08 | viral | 0.7850 | pass |
| p09 | viral | 0.7412 | pass |
| p10 | no breakout | 1.0000 | pass (empty list) |
| p11 | no breakout | 1.0000 | pass (empty list) |
| p12 | no breakout | 1.0000 | pass (empty list) |

13 of 13 public examples pass (practice total 8.80 of 12; 10 of 12 also clear
the 0.6 bar). Outputs are byte-identical across repeated runs.

## Run it

```sh
python3 main.py            # reads /input/<id>.in, writes /output/<id>.out
python3 main.py in.json out.json   # explicit paths, for local checks
```
