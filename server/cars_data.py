"""
Data loading and cleaning for the car dealer MCP server.

Turns data/Automobile.csv into aclean pandas DataFrame. 
Every cleaning step comes from a finding in eda/eda.ipynb.
"""

import logging
import sys
from pathlib import Path
import pandas as pd

# Configuration 
CARS_CSV = Path(__file__).resolve().parent.parent / "data" / "Automobile.csv"
MPG_TO_L100KM = 235.21  # L/100 km = 235.21 / US mpg

# Log to stderr:
logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("car-dealer")

# Cleaning rules from EDA
ORIGIN_MAP = {"usa": "USA", "europe": "Europe", "japan": "Japan"}

BRAND_FIXES = {
    "chevroelt": "chevrolet",
    "chevy": "chevrolet",
    "toyouta": "toyota",
    "maxda": "mazda",
    "vokswagen": "volkswagen",
    "vw": "volkswagen",
    "mercedes-benz": "mercedes",
    "hi": "international",  # "hi 1200d" is an International Harvester pickup
}

# Words that should stay upper-case
UPPER_WORDS = {"amc", "bmw", "gmc", "sw", "gl", "gt", "dl", "sl", "se", "le", "lx", "ls",
               "gs", "ii", "iii", "glc", "gtl", "rx", "sx", "gx", "mpg", "sst"}


def _pretty(text: str) -> str:
    """Capitalize a car name, keeping acronyms and model codes upper-case."""
    words = []
    for word in text.split():
        if word.strip("()") in UPPER_WORDS or any(ch.isdigit() for ch in word):
            words.append(word.upper())   # AMC, (SW), 280-ZX
        else:
            words.append(word.title())   # Chevrolet, Malibu
    return " ".join(words)


def load_cars(path: Path = CARS_CSV) -> pd.DataFrame:
    """Load the CSV and apply the cleaning steps."""
    df = pd.read_csv(path)
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

    # 1. Drop rows with missing horsepower and make it numeric.
    df["horsepower"] = pd.to_numeric(df["horsepower"], errors="coerce")
    missing_hp = int(df["horsepower"].isna().sum())
    df = df.dropna(subset=["horsepower"]).copy()

    # 2. Origin: usa -> USA
    df["origin"] = df["origin"].str.strip().str.lower().map(ORIGIN_MAP).fillna("Unknown")

    # 3. Brand typos: fix the first word of the name.
    clean_names = []
    for name in df["name"]:
        words = name.strip().lower().split()
        words[0] = BRAND_FIXES.get(words[0], words[0])
        clean_names.append(" ".join(words))
    df["name"] = clean_names
    df["brand"] = df["name"].str.split().str[0].apply(_pretty)
    df["name"] = df["name"].apply(_pretty)

    # 4. Repeated names: add a 4-digit year and a label.
    df["year"] = df["model_year"].astype(int) + 1900
    df["label"] = df["name"] + " (" + df["year"].astype(str) + ")"

    # L/100 km support, and whole number horsepower.
    df["l_per_100km"] = (MPG_TO_L100KM / df["mpg"]).round(1)
    df["horsepower"] = df["horsepower"].astype(int)
    df = df.reset_index(drop=True)

    log.info("Dropped %d rows with missing horsepower", missing_hp)
    return df
