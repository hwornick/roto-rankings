#!/usr/bin/env python3
"""
Rotisserie Fantasy Rankings Calculator

Calculates would-be roto standings from a head-to-head category league.
Compares roto performance to actual H2H records to surface luck.

Data source: screenshots from Yahoo Fantasy Baseball (as of 2026-05-25).
"""

import csv
from pathlib import Path

INPUT_DIR  = Path(__file__).parent / "inputs"
OUTPUT_DIR = Path(__file__).parent / "outputs"

# Which stats are reverse (lower = better) — separate sets for batting vs pitching
BATTING_REVERSE  = set()                  # no batting stats are reverse
PITCHING_REVERSE = {"ERA", "WHIP", "HR"}  # HR = pitching HR allowed

# ---------------------------------------------------------------------------
# Load data from CSVs
# ---------------------------------------------------------------------------

def _load_stats(path: Path) -> tuple[list[str], dict[str, tuple]]:
    """Read a stats CSV → (ordered_cols, {team: (val, ...)})."""
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        cols = [c for c in reader.fieldnames if c != "Team"]
        data = {}
        for row in reader:
            data[row["Team"]] = tuple(float(row[c]) for c in cols)
    return cols, data


def _load_records(path: Path) -> tuple[list[str], dict[str, list]]:
    """Read a records CSV (W-L-T strings) → (ordered_cols, {team: [(w,l,t), ...]})."""
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        cols = [c for c in reader.fieldnames if c != "Team"]
        data = {}
        for row in reader:
            records = []
            for c in cols:
                w, l, t = (int(x) for x in row[c].split("-"))
                records.append((w, l, t))
            data[row["Team"]] = records
    return cols, data


BATTING_COLS,  BATTING_STATS    = _load_stats(INPUT_DIR   / "batting_stats.csv")
PITCHING_COLS, PITCHING_STATS   = _load_stats(INPUT_DIR   / "pitching_stats.csv")
_,             BATTING_RECORDS  = _load_records(INPUT_DIR / "batting_records.csv")
_,             PITCHING_RECORDS = _load_records(INPUT_DIR / "pitching_records.csv")

# Team order preserved from batting stats file
TEAMS = list(BATTING_STATS.keys())


# ---------------------------------------------------------------------------
# Roto scoring
# ---------------------------------------------------------------------------

def roto_points(values: dict[str, float], reverse: bool = False) -> dict[str, float]:
    """
    Given a {team: value} dict, return {team: roto_pts} with tie-splitting.
    Total points always sum to n*(n-1)/2.
    """
    n = len(values)
    sorted_teams = sorted(values, key=lambda t: values[t], reverse=not reverse)

    pts: dict[str, float] = {}
    i = 0
    while i < n:
        # find the run of tied teams starting at i
        j = i
        while j < n - 1 and values[sorted_teams[j]] == values[sorted_teams[j + 1]]:
            j += 1
        # slots i..j (0-indexed from the top) → points (n-1-i) down to (n-1-j)
        slot_pts = sum(n - 1 - k for k in range(i, j + 1)) / (j - i + 1)
        for k in range(i, j + 1):
            pts[sorted_teams[k]] = slot_pts
        i = j + 1
    return pts


def score_all(stat_data: dict, cols: list[str], reverse_set: set[str]) -> dict[str, dict]:
    """Return {team: {col: pts, ..., 'total': float}} for a stat block."""
    result = {t: {} for t in stat_data}

    for idx, col in enumerate(cols):
        col_values = {t: stat_data[t][idx] for t in stat_data}
        col_pts = roto_points(col_values, reverse=col in reverse_set)
        for t, p in col_pts.items():
            result[t][col] = p

    for t in result:
        result[t]["total"] = sum(result[t].values())

    return result


# ---------------------------------------------------------------------------
# Actual record calculation
# ---------------------------------------------------------------------------

def overall_record(team: str) -> tuple[int, int, int]:
    """Sum W/L/T across all batting and pitching categories."""
    w = l = t = 0
    for record in BATTING_RECORDS[team] + PITCHING_RECORDS[team]:
        w += record[0]
        l += record[1]
        t += record[2]
    return w, l, t


# ---------------------------------------------------------------------------
# CSV output
# ---------------------------------------------------------------------------

def write_category_points_csv(batting: dict, pitching: dict) -> Path:
    """
    One row per team, one column per category (batting then pitching), plus
    sub-totals and grand total.  Disambiguates the shared 'HR' column name.
    """
    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / "category_points.csv"

    bat_headers = [f"BAT_{c}" for c in BATTING_COLS]
    pit_headers = [f"PIT_{c}" for c in PITCHING_COLS]
    headers = ["Team"] + bat_headers + ["Batting Total"] + pit_headers + ["Pitching Total", "Grand Total"]

    rows = []
    for t in TEAMS:
        row = [t]
        row += [batting[t][c] for c in BATTING_COLS]
        row += [batting[t]["total"]]
        row += [pitching[t][c] for c in PITCHING_COLS]
        row += [pitching[t]["total"], batting[t]["total"] + pitching[t]["total"]]
        rows.append(row)

    # Sort by grand total descending
    rows.sort(key=lambda r: r[-1], reverse=True)

    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for row in rows:
            writer.writerow([v if isinstance(v, str) else f"{v:.1f}" for v in row])

    return path


def write_standings_csv(combined: dict, batting: dict, pitching: dict) -> Path:
    """
    Roto standings with luck analysis and a Notes column flagging:
    best/worst batting, best/worst pitching, luckiest/unluckiest.
    """
    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / "roto_standings.csv"

    # Identify label holders
    best_bat   = max(TEAMS, key=lambda t: batting[t]["total"])
    worst_bat  = min(TEAMS, key=lambda t: batting[t]["total"])
    best_pit   = max(TEAMS, key=lambda t: pitching[t]["total"])
    worst_pit  = min(TEAMS, key=lambda t: pitching[t]["total"])

    # Luck calculation (mirrors main())
    luck_raw = []
    all_actual = []
    for t in TEAMS:
        w, l, tie = overall_record(t)
        actual_wins = w + tie / 2
        all_actual.append(actual_wins)
        luck_raw.append((t, w, l, tie, actual_wins, combined[t]["total_pts"]))

    min_roto = min(x[5] for x in luck_raw)
    max_roto = max(x[5] for x in luck_raw)
    min_act  = min(all_actual)
    max_act  = max(all_actual)

    def scale(v):
        if max_roto == min_roto:
            return (min_act + max_act) / 2
        return min_act + (v - min_roto) / (max_roto - min_roto) * (max_act - min_act)

    luck_data = {}
    for t, w, l, tie, actual_wins, roto_total in luck_raw:
        expected = scale(roto_total)
        luck_data[t] = {
            "w": w, "l": l, "tie": tie,
            "actual_wins": actual_wins,
            "expected_wins": expected,
            "delta": actual_wins - expected,
        }

    luckiest   = max(TEAMS, key=lambda t: luck_data[t]["delta"])
    unluckiest = min(TEAMS, key=lambda t: luck_data[t]["delta"])

    ranked = sorted(TEAMS, key=lambda t: combined[t]["total_pts"], reverse=True)

    headers = [
        "Rank", "Team",
        "Batting Pts", "Pitching Pts", "Total Pts",
        "Record", "Actual W+T/2", "Expected Wins", "Luck Delta",
        "Notes",
    ]

    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for rank, t in enumerate(ranked, 1):
            d   = combined[t]
            ld  = luck_data[t]
            record_str = f"{ld['w']}-{ld['l']}-{ld['tie']}"

            notes = []
            if t == best_bat:   notes.append("Best batting")
            if t == worst_bat:  notes.append("Worst batting")
            if t == best_pit:   notes.append("Best pitching")
            if t == worst_pit:  notes.append("Worst pitching")
            if t == luckiest:   notes.append("Luckiest")
            if t == unluckiest: notes.append("Unluckiest")

            writer.writerow([
                rank, t,
                f"{d['bat_pts']:.1f}", f"{d['pit_pts']:.1f}", f"{d['total_pts']:.1f}",
                record_str,
                f"{ld['actual_wins']:.1f}",
                f"{ld['expected_wins']:.1f}",
                f"{ld['delta']:+.1f}",
                "; ".join(notes),
            ])

    return path


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    batting  = score_all(BATTING_STATS,  BATTING_COLS,  BATTING_REVERSE)
    pitching = score_all(PITCHING_STATS, PITCHING_COLS, PITCHING_REVERSE)

    combined = {}
    for t in TEAMS:
        combined[t] = {
            "bat_pts":   batting[t]["total"],
            "pit_pts":   pitching[t]["total"],
            "total_pts": batting[t]["total"] + pitching[t]["total"],
        }

    ranked = sorted(TEAMS, key=lambda t: combined[t]["total_pts"], reverse=True)

    # --- Roto Standings ---
    print("=" * 72)
    print("ROTISSERIE STANDINGS")
    print("=" * 72)
    header = f"{'Rank':<5} {'Team':<30} {'Batting':>8} {'Pitching':>9} {'Total':>7}"
    print(header)
    print("-" * 72)
    for rank, t in enumerate(ranked, 1):
        d = combined[t]
        print(f"{rank:<5} {t:<30} {d['bat_pts']:>8.1f} {d['pit_pts']:>9.1f} {d['total_pts']:>7.1f}")

    # --- Batting Detail ---
    print()
    print("=" * 72)
    print("BATTING BREAKDOWN")
    print("=" * 72)
    bat_header = f"{'Team':<30} " + " ".join(f"{c:>6}" for c in BATTING_COLS) + f"  {'Total':>6}"
    print(bat_header)
    print("-" * 72)
    bat_ranked = sorted(TEAMS, key=lambda t: batting[t]["total"], reverse=True)
    for t in bat_ranked:
        row = f"{t:<30} " + " ".join(f"{batting[t][c]:>6.1f}" for c in BATTING_COLS)
        row += f"  {batting[t]['total']:>6.1f}"
        print(row)

    # --- Pitching Detail ---
    print()
    print("=" * 72)
    print("PITCHING BREAKDOWN")
    print("=" * 72)
    pit_header = f"{'Team':<30} " + " ".join(f"{c:>6}" for c in PITCHING_COLS) + f"  {'Total':>6}"
    print(pit_header)
    print("-" * 72)
    pit_ranked = sorted(TEAMS, key=lambda t: pitching[t]["total"], reverse=True)
    for t in pit_ranked:
        row = f"{t:<30} " + " ".join(f"{pitching[t][c]:>6.1f}" for c in PITCHING_COLS)
        row += f"  {pitching[t]['total']:>6.1f}"
        print(row)

    # --- Best / Worst ---
    print()
    print("=" * 72)
    print("LEADERS & LAGGARDS")
    print("=" * 72)
    best_bat  = max(TEAMS, key=lambda t: batting[t]["total"])
    worst_bat = min(TEAMS, key=lambda t: batting[t]["total"])
    best_pit  = max(TEAMS, key=lambda t: pitching[t]["total"])
    worst_pit = min(TEAMS, key=lambda t: pitching[t]["total"])
    print(f"  Best batting:    {best_bat:<30}  {batting[best_bat]['total']:.1f} pts")
    print(f"  Worst batting:   {worst_bat:<30}  {batting[worst_bat]['total']:.1f} pts")
    print(f"  Best pitching:   {best_pit:<30}  {pitching[best_pit]['total']:.1f} pts")
    print(f"  Worst pitching:  {worst_pit:<30}  {pitching[worst_pit]['total']:.1f} pts")

    # --- Luck Analysis ---
    # "Wins" = total category W across all 14 cats; ties count as half.
    print()
    print("=" * 72)
    print("LUCK ANALYSIS  (actual W+T/2  vs  roto pts)")
    print("Roto pts scaled to same range as actual wins for comparison.")
    print("=" * 72)

    luck = []
    all_actual = []
    for t in TEAMS:
        w, l, tie = overall_record(t)
        actual_wins = w + tie / 2
        roto_total = combined[t]["total_pts"]
        all_actual.append(actual_wins)
        luck.append((t, w, l, tie, actual_wins, roto_total))

    # Scale roto points linearly to [min_actual, max_actual] so the comparison
    # is intuitive: positive delta = luckier than roto suggests.
    min_roto = min(x[5] for x in luck)
    max_roto = max(x[5] for x in luck)
    min_act  = min(all_actual)
    max_act  = max(all_actual)

    def scale(roto_val):
        if max_roto == min_roto:
            return (min_act + max_act) / 2
        return min_act + (roto_val - min_roto) / (max_roto - min_roto) * (max_act - min_act)

    luck_delta = []
    for t, w, l, tie, actual_wins, roto_total in luck:
        expected_wins = scale(roto_total)
        delta = actual_wins - expected_wins
        luck_delta.append((t, w, l, tie, actual_wins, roto_total, expected_wins, delta))

    # Sort by delta descending (luckiest first)
    luck_delta.sort(key=lambda x: x[7], reverse=True)

    hdr = f"{'Team':<30} {'Record':>12} {'Act W+T/2':>10} {'Roto Pts':>9} {'Exp Wins':>9} {'Delta':>7}"
    print(hdr)
    print("-" * 80)
    for t, w, l, tie, actual_wins, roto_total, expected_wins, delta in luck_delta:
        record_str = f"{w}-{l}-{tie}"
        marker = ""
        print(f"{t:<30} {record_str:>12} {actual_wins:>10.1f} {roto_total:>9.1f} {expected_wins:>9.1f} {delta:>+7.1f}  {marker}")

    luckiest   = luck_delta[0]
    unluckiest = luck_delta[-1]
    print()
    print(f"  Luckiest:    {luckiest[0]}  (delta {luckiest[7]:+.1f})")
    print(f"  Unluckiest:  {unluckiest[0]}  (delta {unluckiest[7]:+.1f})")

    # --- CSV output ---
    p1 = write_category_points_csv(batting, pitching)
    p2 = write_standings_csv(combined, batting, pitching)
    print()
    print("Output files written:")
    print(f"  {p1}")
    print(f"  {p2}")


if __name__ == "__main__":
    main()
