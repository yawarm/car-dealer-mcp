"""
Car dealer MCP server.

Exposes the cleaned Automobile dataset as 8 MCP tools 
that can be used to answer customer questions: fuel economy, power,
origin statistics, search, comparisons and selling points.

Built on the MCP Python SDK v2.
"""

from __future__ import annotations

import difflib
import functools
import logging
import os
import sys
from typing import Any, Callable
import pandas as pd
from mcp.server.mcpserver import MCPServer

from cars_data import MPG_TO_L100KM, _pretty, load_cars

# Configuration (from environment variables, with safe defaults)

HOST = os.environ.get("MCP_HOST", "127.0.0.1")              # 0.0.0.0 inside Docker
PORT = int(os.environ.get("MCP_PORT", "8000"))
TRANSPORT = os.environ.get("MCP_TRANSPORT", "streamable-http")  # or "stdio"
MAX_X = 50   # Largest tool return list

# Use the same logger as cars_data.py.
log = logging.getLogger("car-dealer")


# Data: loaded and cleaned once, when the server starts

CARS = load_cars()
log.info("Loaded %d cars", len(CARS))

# For these statistics, a higher value is better for the customer
BETTER_HIGH = ["mpg", "horsepower", "displacement", "year"]
# For these statistics, a lower value is better (acceleration = seconds 0-60 mph)
BETTER_LOW = ["acceleration", "weight"]


# The MCP server object

mcp = MCPServer(
    "car-dealer",
    instructions=(
        "Tools for a used/classic car dealership built on the Automobile (Auto MPG) dataset "
        "of 1970-1982 cars. mpg is US miles per gallon; acceleration is seconds 0-60 mph."
    ),
)


# Helpers

def logged(func):
    """Log every tool call and turn errors into a friendly message."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        log.info("TOOL CALL %s %s %s", func.__name__, args, kwargs)
        try:
            result = func(*args, **kwargs)
        except Exception:
            log.exception("Tool %s failed", func.__name__)
            return f"Sorry, something went wrong while running {func.__name__}."
        log.info("TOOL DONE %s (%d chars)", func.__name__, len(result))
        return result

    return wrapper


def _check_x(x: int) -> str | None:
    """Return an error message if x is not a whole number from 1 to MAX_X, else None."""
    if not isinstance(x, int) or isinstance(x, bool) or x < 1 or x > MAX_X:
        return f"Please ask for between 1 and {MAX_X} cars (you asked for {x!r})."
    return None


def _find_car(name: str) -> tuple[pd.Series | None, str]:
    """Resolve a free-text car name to one row. Returns (row, note) or (None, error message)."""
    query = " ".join(str(name).strip().lower().split())   # lower-case, single spaces
    if not query:
        return None, "Please give a car name, e.g. 'Ford Pinto' or 'Datsun 280-ZX'."

    labels = CARS["label"].str.lower()   # "ford pinto (1975)"
    names = CARS["name"].str.lower()     # "ford pinto"

    # Try in order: exact label, exact name, then part of a name.
    hit = CARS[labels == query]
    if hit.empty:
        hit = CARS[names == query]
    if hit.empty:
        hit = CARS[names.str.contains(query, regex=False)]

    if not hit.empty:
        # Several matches, get newest and most economical.
        best = hit.sort_values(["year", "mpg"], ascending=False).iloc[0]
        note = ""
        if len(hit) > 1:
            others = [lbl for lbl in dict.fromkeys(hit["label"]) if lbl != best["label"]][:5]
            note = f"(Several cars match '{name}'; showing {best['label']}. Also: {', '.join(others)}.)"
        return best, note

    # Nothing matched: suggest similar names ("toyota corola" -> "Toyota Corolla").
    choices = list(dict.fromkeys(CARS["name"].str.lower()))
    close = difflib.get_close_matches(query, choices, n=5, cutoff=0.5)
    if close:
        suggestions = ", ".join(_pretty(c) for c in close)
        return None, f"No car called '{name}' found. Did you mean: {suggestions}?"
    return None, f"No car called '{name}' found. Try search_cars to browse the inventory."


def _row_line(i: int, r: pd.Series) -> str:
    """One aligned text line for a car in a numbered list."""
    return (
        f"{i:>2}. {r['label']:<40} {r['mpg']:>5.1f} mpg ({r['l_per_100km']:>4.1f} L/100 km) | "
        f"{r['horsepower']:>3} hp | {r['cylinders']} cyl | {r['origin']}"
    )


def _table(df: pd.DataFrame) -> str:
    """A numbered list of cars, one _row_line per car."""
    return "\n".join(_row_line(i, r) for i, (_, r) in enumerate(df.iterrows(), start=1))


def _percentile(col: str, value: float) -> int:
    """Share of cars (0-100) that this value beats."""
    series = CARS[col]
    if col in BETTER_LOW:
        share = (series > value).mean()
    else:
        share = (series < value).mean()
    return int(round(share * 100))


def _details(r: pd.Series) -> str:
    """A full spec sheet for one car."""
    return "\n".join(
        [
            f"{r['label']}",
            f"  Brand:         {r['brand']}",
            f"  Origin:        {r['origin']}",
            f"  Model year:    {r['year']}",
            f"  Fuel economy:  {r['mpg']:.1f} mpg ({r['l_per_100km']:.1f} L/100 km)",
            f"  Horsepower:    {r['horsepower']} hp",
            f"  Cylinders:     {r['cylinders']}",
            f"  Displacement:  {r['displacement']:.0f} cu in",
            f"  Weight:        {r['weight']} lbs",
            f"  0-60 mph:      {r['acceleration']:.1f} s",
        ]
    )



# Required tools

@mcp.tool()
@logged
def most_fuel_efficient(x: int = 5) -> str:
    """Return the x cars with the lowest fuel consumption."""
    if err := _check_x(x):
        return err
    # Ties on mpg are broken by horsepower.
    top = CARS.sort_values(["mpg", "horsepower"], ascending=[False, False]).head(x)
    return f"Top {len(top)} most fuel-efficient cars:\n" + _table(top)


@mcp.tool()
@logged
def most_powerful(x: int = 5) -> str:
    """Return the x cars with the most horsepower."""
    if err := _check_x(x):
        return err
    # Ties on horsepower are broken by mpg.
    top = CARS.sort_values(["horsepower", "mpg"], ascending=[False, False]).head(x)
    return f"Top {len(top)} most powerful cars:\n" + _table(top)


@mcp.tool()
@logged
def origin_statistics() -> str:
    """Return count, share and average mpg, horsepower and weight per country of origin."""
    total = len(CARS)
    stats = (
        CARS.groupby("origin")
        .agg(count=("name", "size"), mpg=("mpg", "mean"), hp=("horsepower", "mean"), weight=("weight", "mean"))
        .sort_values("count", ascending=False)
    )
    lines = [f"Cars by country of origin ({total} cars in total):", ""]
    lines.append(f"{'Origin':<8} {'Cars':>5} {'Share':>7} {'Avg mpg':>8} {'Avg L/100km':>12} {'Avg hp':>7} {'Avg lbs':>8}")
    for origin, s in stats.iterrows():
        lines.append(
            f"{origin:<8} {int(s['count']):>5} {s['count'] / total * 100:>6.1f}% {s['mpg']:>8.1f} "
            f"{MPG_TO_L100KM / s['mpg']:>12.1f} {s['hp']:>7.1f} {s['weight']:>8.0f}"
        )
    best_mpg = stats["mpg"].idxmax()
    best_hp = stats["hp"].idxmax()
    lines += ["", f"Most economical on average: {best_mpg}. Most powerful on average: {best_hp}."]
    return "\n".join(lines)



# Extra tools - help a salesperson make cars attractive

@mcp.tool()
@logged
def search_cars(
    origin: str = "",
    min_year: int = 1970,
    max_year: int = 1982,
    min_mpg: float = 0.0,
    min_horsepower: int = 0,
    cylinders: int = 0,
    name_contains: str = "",
    limit: int = 20,
) -> str:
    """Search cars by origin, year range, minimum mpg/horsepower, cylinders and name."""
    if err := _check_x(limit):
        return err
    df = CARS
    if origin.strip():
        wanted = origin.strip().lower()
        valid = {o.lower(): o for o in CARS["origin"].unique()}
        if wanted not in valid:
            return f"Unknown origin '{origin}'. Choose one of: {', '.join(sorted(valid.values()))}."
        df = df[df["origin"] == valid[wanted]]
    # Accept both 2-digit (70) and 4-digit (1970) years.
    min_year = min_year + 1900 if min_year < 100 else min_year
    max_year = max_year + 1900 if max_year < 100 else max_year
    if min_year > max_year:
        return f"min_year ({min_year}) is after max_year ({max_year})."
    df = df[(df["year"] >= min_year) & (df["year"] <= max_year)]
    df = df[(df["mpg"] >= min_mpg) & (df["horsepower"] >= min_horsepower)]
    if cylinders:  # 0 means "any"
        df = df[df["cylinders"] == cylinders]
    if name_contains.strip():
        df = df[df["name"].str.lower().str.contains(name_contains.strip().lower(), regex=False)]
    if df.empty:
        return "No cars match those filters. Try relaxing one of them."
    shown = df.sort_values(["mpg", "horsepower"], ascending=False).head(limit)
    return f"{len(df)} cars match; showing {len(shown)} (best mpg first):\n" + _table(shown)


@mcp.tool()
@logged
def car_details(name: str) -> str:
    """Return the full specification of one car, looked up by name or label."""
    row, note = _find_car(name)
    if row is None:
        return note
    return _details(row) + (f"\n{note}" if note else "")


@mcp.tool()
@logged
def compare_cars(name_a: str, name_b: str) -> str:
    """Compare two cars side by side and name the winner for each attribute."""
    a, note_a = _find_car(name_a)
    if a is None:
        return note_a
    b, note_b = _find_car(name_b)
    if b is None:
        return note_b
    if a["label"] == b["label"]:
        return f"Both names point to the same car: {a['label']}."

    # (title, column, higher is better? None = no winner, format string)
    rows = [
        ("Fuel economy (mpg)", "mpg", True, "{:.1f}"),
        ("L/100 km", "l_per_100km", False, "{:.1f}"),
        ("Horsepower", "horsepower", True, "{:.0f}"),
        ("0-60 mph (s)", "acceleration", False, "{:.1f}"),
        ("Weight (lbs)", "weight", False, "{:.0f}"),
        ("Cylinders", "cylinders", None, "{:.0f}"),
        ("Displacement (cu in)", "displacement", None, "{:.0f}"),
        ("Model year", "year", True, "{:.0f}"),
    ]
    la, lb = a["label"], b["label"]
    width = max(len(la), len(lb), 12)
    lines = [f"{'':<22} {la:>{width}} {lb:>{width}}  Winner", f"{'Origin':<22} {a['origin']:>{width}} {b['origin']:>{width}}"]
    wins = {la: 0, lb: 0}
    for title, col, higher, fmt in rows:
        va, vb = a[col], b[col]
        if higher is None or va == vb:
            winner = "-" if higher is None else "tie"
        else:
            winner = la if (va > vb) == higher else lb
            wins[winner] += 1
        lines.append(f"{title:<22} {fmt.format(va):>{width}} {fmt.format(vb):>{width}}  {winner}")
    lines.append("")
    if wins[la] == wins[lb]:
        lines.append(f"Overall: a draw ({wins[la]}-{wins[lb]}).")
    else:
        lead = max(wins, key=wins.get)
        lines.append(f"Overall: {lead} wins {max(wins.values())}-{min(wins.values())}.")
    for note in (note_a, note_b):
        if note:
            lines.append(note)
    return "\n".join(lines)


@mcp.tool()
@logged
def car_highlights(name: str) -> str:
    """Return the selling points of a car compared with the rest of the inventory (percentiles)."""
    row, note = _find_car(name)
    if row is None:
        return note
    points = []
    p_mpg = _percentile("mpg", row["mpg"])
    p_hp = _percentile("horsepower", row["horsepower"])
    p_acc = _percentile("acceleration", row["acceleration"])
    p_wt = _percentile("weight", row["weight"])
    p_year = _percentile("year", row["year"])
    same_origin = CARS[CARS["origin"] == row["origin"]]
    origin_rank = int((same_origin["mpg"] > row["mpg"]).sum()) + 1

    # Only mention strengths.
    if p_mpg >= 50:
        points.append(f"Thrifty: {row['mpg']:.1f} mpg ({row['l_per_100km']:.1f} L/100 km) beats {p_mpg}% of all cars.")
    if p_hp >= 50:
        points.append(f"Strong engine: {row['horsepower']} hp, more than {p_hp}% of the inventory.")
    if p_acc >= 50:
        points.append(f"Quick: 0-60 mph in {row['acceleration']:.1f} s, faster than {p_acc}% of cars.")
    if p_wt >= 50:
        points.append(f"Light and nimble: {row['weight']} lbs, lighter than {p_wt}% of cars.")
    elif row["weight"] >= CARS["weight"].quantile(0.75):
        points.append(f"Big and solid: {row['weight']} lbs, room for the whole family.")
    if row["cylinders"] >= 8:
        points.append("Smooth V8 power, a true American classic feel.")
    if p_year >= 70:
        points.append(f"One of the newer models ({row['year']}), newer than {p_year}% of the inventory.")
    elif row["year"] <= 1972:
        points.append(f"Early-70s classic ({row['year']}), a collector's piece.")
    if origin_rank <= 10:
        points.append(f"Top {origin_rank} for fuel economy among {len(same_origin)} {row['origin']} cars.")
    if not points:
        points.append("A well-balanced, honest everyday car with no weak spots that stand out.")

    out = [f"Why buy the {row['label']} ({row['origin']}, {row['cylinders']} cyl)?"]
    out += [f"  - {p}" for p in points]
    out.append(
        f"Percentiles vs. all {len(CARS)} cars: economy {p_mpg}, power {p_hp}, acceleration {p_acc}, lightness {p_wt}."
    )
    if note:
        out.append(note)
    return "\n".join(out)


# Each priority maps to (title, ranking rule). A new priority is one new line here.
RECOMMENDERS: dict[str, tuple[str, Callable[[pd.DataFrame], pd.DataFrame]]] = {
    "economy": ("Lowest fuel consumption", lambda d: d.sort_values(["mpg", "acceleration"], ascending=[False, True])),
    "power": ("Most power and quickest", lambda d: d.sort_values(["horsepower", "acceleration"], ascending=[False, True])),
    "family": (
        "Roomy 6-8 cylinder cars with the best economy for their size",
        lambda d: d[(d["weight"] >= 3000) & (d["cylinders"] >= 6)].sort_values("mpg", ascending=False),
    ),
    "classic": (
        "Early-70s V8 classics, most powerful first",
        lambda d: d[(d["year"] <= 1973) & (d["cylinders"] >= 8)].sort_values("horsepower", ascending=False),
    ),
}
PRIORITY_ALIASES = {"practical": "family", "fuel": "economy", "eco": "economy", "performance": "power", "sport": "power"}


@mcp.tool()
@logged
def recommend_cars(priority: str = "economy", x: int = 5) -> str:
    """Recommend x cars for a customer priority: economy, power, family (practical) or classic."""
    if err := _check_x(x):
        return err
    key = priority.strip().lower()
    key = PRIORITY_ALIASES.get(key, key)
    if key not in RECOMMENDERS:
        return f"Unknown priority '{priority}'. Choose one of: economy, power, family, classic."
    title, pick = RECOMMENDERS[key]
    picks = pick(CARS).drop_duplicates("name").head(x)   # one entry per model, not 3 years of the same car
    return f"Recommended for '{key}' ({title}):\n" + _table(picks)



# Start the server

def main() -> None:
    log.info("Starting car-dealer MCP server: transport=%s host=%s port=%s", TRANSPORT, HOST, PORT)
    if TRANSPORT == "stdio":
        mcp.run(transport="stdio")
    elif TRANSPORT == "streamable-http":
        mcp.run(transport="streamable-http", host=HOST, port=PORT)
    else:
        log.error("Unknown MCP_TRANSPORT %r (use 'streamable-http' or 'stdio')", TRANSPORT)
        sys.exit(1)


if __name__ == "__main__":
    main()
