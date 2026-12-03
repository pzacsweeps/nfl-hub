"""Head-to-head history for the Matchup page: every NFL game since 1999 (regular season and playoffs)
from nflverse (github.com/nflverse/nfldata), with closing spread and total where known.
Old franchise codes are mapped to today's teams. Seasons before the current one only; the current
season comes from the hub's own results.     python3 pipeline/build_h2h.py [current_season]"""
import csv, io, json, os, sys, urllib.request

CUR = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("NFL_SEASON", "2026"))
URL = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
FR = {"OAK": "LV", "SD": "LAC", "STL": "LAR", "LA": "LAR"}
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "h2h.json")

raw = urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "nfl-hub"}), timeout=60).read().decode()
games = []
for r in csv.DictReader(io.StringIO(raw)):
    s = int(r["season"])
    if s >= CUR or r["home_score"] == "" or r["away_score"] == "":
        continue
    num = lambda k: float(r[k]) if r.get(k) not in (None, "", "NA") else None
    games.append([s, r["game_type"], int(r["week"]), r["gameday"], FR.get(r["home_team"], r["home_team"]),
                  FR.get(r["away_team"], r["away_team"]), int(r["home_score"]), int(r["away_score"]),
                  1 if r.get("location") == "Neutral" else 0, num("spread_line"), num("total_line")])
json.dump({"through": CUR - 1, "from": min(g[0] for g in games), "source": "nflverse",
           "fields": ["season", "type", "week", "date", "home", "away", "hs", "as", "neutral", "spread", "total"],
           "games": games}, open(OUT, "w"), separators=(",", ":"))
print(f"{len(games)} games {games[0][0]}-{games[-1][0]} -> {OUT} ({os.path.getsize(OUT)//1024} KB)")
