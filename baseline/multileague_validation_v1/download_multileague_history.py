#!/usr/bin/env python3
"""Download and archive historical OpenFootball seasons for new leagues (pt.1, it.1).

Saves files under data/ in the same style as existing EPL/Bundesliga archives.
Run once to populate training data for strict time-split models.
"""

import json
from pathlib import Path
from urllib.request import urlopen

BASE = "https://raw.githubusercontent.com/openfootball/football.json/master"
LEAGUES = {"primeiraliga": "pt.1", "seriea": "it.1"}
SEASONS = ["2020-21", "2021-22", "2022-23", "2023-24", "2024-25"]

def download(season: str, code: str, out_dir: Path):
    url = f"{BASE}/{season}/{code}.json"
    print(f"Fetching {url}")
    try:
        with urlopen(url, timeout=60) as resp:
            data = json.load(resp)
        key = [k for k, v in LEAGUES.items() if v == code][0]
        path = out_dir / f"{key}_{season}.json"
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  Saved {path} ({len(data.get('matches', []))} matches)")
    except Exception as e:
        print(f"  Failed {url}: {e}")

def main():
    out = Path(__file__).resolve().parent / "data"
    out.mkdir(parents=True, exist_ok=True)
    for key, code in LEAGUES.items():
        for season in SEASONS:
            download(season, code, out)

if __name__ == "__main__":
    main()
