"""Unit tests for the car dealer MCP tools (run with: pytest)."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))

import car_dealer_server as s  
from mcp import Client  

EXPECTED_TOOLS = {
    "most_fuel_efficient",
    "most_powerful",
    "origin_statistics",
    "search_cars",
    "car_details",
    "compare_cars",
    "car_highlights",
    "recommend_cars",
}


def numbered_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if re.match(r"^\s*\d+\. ", line)]


def column(text: str, pattern: str) -> list[float]:
    return [float(m) for m in re.findall(pattern, text)]


# data loading
def test_dataset_cleaned():
    df = s.CARS
    assert len(df) == 392  # 398 rows minus 6 with missing horsepower
    assert df["horsepower"].notna().all()
    assert set(df["origin"]) == {"USA", "Europe", "Japan"}
    assert df["year"].between(1970, 1982).all()


def test_brand_typos_fixed():
    brands = set(s.CARS["brand"].str.lower())
    for typo in ["chevroelt", "chevy", "toyouta", "maxda", "vokswagen", "vw"]:
        assert typo not in brands
    assert {"chevrolet", "toyota", "mazda", "volkswagen"} <= brands


# required tools
@pytest.mark.parametrize("x", [1, 5, 10, 50])
def test_most_fuel_efficient_count_and_order(x):
    out = s.most_fuel_efficient(x)
    assert len(numbered_lines(out)) == x
    mpg = column(out, r"(\d+\.\d) mpg")
    assert mpg == sorted(mpg, reverse=True)
    assert mpg[0] == s.CARS["mpg"].max()
    assert "L/100 km" in out


def test_l_per_100km_conversion():
    out = s.most_fuel_efficient(1)
    mpg = column(out, r"(\d+\.\d) mpg")[0]
    l100 = column(out, r"\(\s*(\d+\.\d) L/100 km\)")[0]
    assert l100 == pytest.approx(235.21 / mpg, abs=0.05)


@pytest.mark.parametrize("x", [1, 7, 50])
def test_most_powerful_count_and_order(x):
    out = s.most_powerful(x)
    assert len(numbered_lines(out)) == x
    hp = column(out, r"\|\s+(\d+) hp")
    assert hp == sorted(hp, reverse=True)
    assert hp[0] == s.CARS["horsepower"].max()


def test_origin_statistics_shares_sum_to_100():
    out = s.origin_statistics()
    shares = column(out, r"(\d+\.\d)%")
    assert len(shares) == 3
    assert sum(shares) == pytest.approx(100, abs=0.2)
    counts = [int(c) for c in re.findall(r"^(?:USA|Europe|Japan)\s+(\d+)", out, flags=re.M)]
    assert sum(counts) == len(s.CARS)


@pytest.mark.parametrize("bad", [0, -3, 51, 1000])
def test_bad_x_gives_friendly_error(bad):
    for tool in (s.most_fuel_efficient, s.most_powerful):
        out = tool(bad)
        assert "between 1 and 50" in out


# extra tools
def test_unknown_name_suggests_alternatives():
    out = s.car_details("toyota corola")
    assert "Did you mean" in out
    assert "Toyota Corolla" in out


def test_nonsense_name_is_handled():
    out = s.car_details("zzzzqqqq")
    assert "No car called" in out


def test_car_details_with_year():
    out = s.car_details("Ford Pinto (1975)")
    assert out.startswith("Ford Pinto (1975)")


def test_compare_cars_has_winners():
    out = s.compare_cars("Ford Pinto", "Datsun 280-ZX")
    assert "Winner" in out and "Overall" in out


def test_compare_unknown_car():
    assert "Did you mean" in s.compare_cars("Ford Pinto", "hondda civc")


def test_search_filters():
    out = s.search_cars(origin="japan", min_mpg=35, limit=50)
    lines = numbered_lines(out)
    assert lines and all("Japan" in line for line in lines)
    assert all(v >= 35 for v in column(out, r"(\d+\.\d) mpg"))
    assert "Unknown origin" in s.search_cars(origin="mars")
    assert "No cars match" in s.search_cars(min_mpg=99)


def test_highlights_and_recommendations():
    assert "Why buy" in s.car_highlights("datsun 280-zx")
    for priority in ["economy", "power", "family", "classic", "practical"]:
        assert len(numbered_lines(s.recommend_cars(priority, 3))) == 3
    assert "Unknown priority" in s.recommend_cars("flying", 3)


# through the MCP protocol (in-memory client)
@pytest.mark.anyio
async def test_tools_via_mcp_client():
    async with Client(s.mcp) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
        assert tools == EXPECTED_TOOLS
        result = await client.call_tool("most_powerful", {"x": 3})
        assert not result.is_error
        assert len(numbered_lines(result.content[0].text)) == 3


@pytest.fixture
def anyio_backend():
    return "asyncio"
