"""Offensive snap shares for QB/RB/WR/TE from nflverse (Pro Football Reference snap counts), for the
depth chart on the Matchup > Lineups page. Writes pipeline/snaps.json:
  {"TEAM": {"weeks": [1, 2, ...], "players": {"Name": {"pos": "WR", "w": {"1": 0.82, ...}}}}}
    python3 pipeline/fetch_snaps.py [season]"""
import csv, io, json, os, sys, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
SEASON = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("NFL_SEASON", "2026"))
URL = f"https://github.com/nflverse/nflverse-data/releases/download/snap_counts/snap_counts_{SEASON}.csv"
FIX = {"LA": "LAR", "OAK": "LV", "SD": "LAC", "STL": "LAR"}
raw = urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "nfl-hub"}), timeout=60).read().decode()
out = {}
for r in csv.DictReader(io.StringIO(raw)):
    if r["game_type"] != "REG":
        continue
    t, wk = FIX.get(r["team"], r["team"]), int(r["week"])
    T = out.setdefault(t, {"weeks": set(), "players": {}})
    T["weeks"].add(wk)
    pos = r["position"]
    pos = {"HB": "RB"}.get(pos, pos)          # some teams list their backs as HB
    if pos not in ("QB", "RB", "FB", "WR", "TE"):
        continue
    pct = float(r["offense_pct"] or 0)
    if pct <= 0:
        continue
    p = T["players"].setdefault(r["player"], {"pos": "RB" if pos == "FB" else pos, "w": {}})
    p["w"][str(wk)] = round(pct, 2)
for T in out.values():
    T["weeks"] = sorted(T["weeks"])
json.dump(out, open(os.path.join(HERE, "snaps.json"), "w"), separators=(",", ":"))
print(f"snaps: {len(out)} teams, through week {max(max(T['weeks']) for T in out.values())}")
