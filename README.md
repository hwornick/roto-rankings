# roto-rankings

Calculates would-be rotisserie standings for a head-to-head category fantasy baseball league. Useful for measuring each team's true performance and how much luck has influenced their actual H2H record.

## How it works

In a standard H2H category league, you can win or lose a week by a single category margin — or get a tough draw against the hottest team. Roto rankings strip that randomness out. Every team is ranked 1–10 in each scoring category and awarded points accordingly (9 down to 0, with ties split). The result is a standings table based purely on aggregate performance.

Comparing each team's roto points to their actual category win total surfaces luck: teams above the line have been winning more than their stats deserve; teams below it have been getting robbed.

## Scoring

- **14 categories** — 7 batting (R, HR, RBI, SB, AVG, OPS, CYC), 7 pitching (W, CG, HR, K, ERA, WHIP, SV+H)
- **Points per category** — 9 pts for 1st, 8 for 2nd, … 0 for last. Each category always sums to 45.
- **Ties** — points for tied slots are averaged and split equally among tied teams.
- **Reverse stats** — ERA, WHIP, and pitching HR are lower-is-better.
- **Luck delta** — actual category wins (W + T/2) vs. expected wins scaled linearly from roto points.

## Setup

No external dependencies — standard library only.

```bash
python3 roto_rankings.py
```

## Inputs

Place four CSVs in the `inputs/` directory. See the `*.example.csv` files for format reference.

| File | Contents |
|---|---|
| `batting_stats.csv` | Season batting totals per team (R, HR, RBI, SB, AVG, OPS, CYC) |
| `pitching_stats.csv` | Season pitching totals per team (W, CG, HR, K, ERA, WHIP, SV+H) |
| `batting_records.csv` | Per-category H2H records as `W-L-T` strings |
| `pitching_records.csv` | Per-category H2H records as `W-L-T` strings |

Team order in `batting_stats.csv` determines the order used throughout. All four files must contain the same set of team names.

> Real input files are gitignored. Copy an `.example.csv` to the plain filename and fill in your league's data.

## Outputs

Running the script writes two files to `outputs/`:

**`category_points.csv`** — roto points earned by each team in every category, with batting and pitching subtotals and a grand total. Columns are prefixed `BAT_` / `PIT_` to disambiguate the shared HR column name.

**`roto_standings.csv`** — full standings table with roto rank, batting/pitching/total points, actual H2H record, luck delta, and a Notes column flagging best/worst batting, best/worst pitching, luckiest, and unluckiest teams.
