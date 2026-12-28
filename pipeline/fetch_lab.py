"""Stats Lab data for the team pages and the defensive, punting and return numbers: ../data/lab.json
Source: nflverse (weekly player and team stats, play by play). Goes no further than the site's own last week.
    python3 pipeline/fetch_lab.py [folder with the three files already downloaded]"""
import collections, csv, gzip, io, json, os, sys, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
SEASON = int(os.environ.get("NFL_SEASON", "2026"))
B = "https://github.com/nflverse/nflverse-data/releases/download/"
FILES = {"pl": f"stats_player/stats_player_week_{SEASON}.csv", "tm": f"stats_team/stats_team_week_{SEASON}.csv", "pbp": f"pbp/play_by_play_{SEASON}.csv.gz"}
DIR = sys.argv[1] if len(sys.argv) > 1 else None


def load(k):
    f = FILES[k]
    raw = open(os.path.join(DIR, os.path.basename(f)), "rb").read() if DIR else urllib.request.urlopen(urllib.request.Request(B + f, headers={"User-Agent": "nfl-hub"}), timeout=180).read()
    if f.endswith(".gz"): raw = gzip.decompress(raw)
    return csv.DictReader(io.StringIO(raw.decode("utf-8")))


def n(x):
    try: v = float(x)
    except (TypeError, ValueError): return 0
    return int(v) if v == int(v) else round(v, 1)


D = json.load(open(os.path.join(HERE, "data.json"))); LAST = D["lastWeek"]
AB = {"ARI": "Arizona Cardinals", "ATL": "Atlanta Falcons", "BAL": "Baltimore Ravens", "BUF": "Buffalo Bills", "CAR": "Carolina Panthers", "CHI": "Chicago Bears", "CIN": "Cincinnati Bengals",
      "CLE": "Cleveland Browns", "DAL": "Dallas Cowboys", "DEN": "Denver Broncos", "DET": "Detroit Lions", "GB": "Green Bay Packers", "HOU": "Houston Texans", "IND": "Indianapolis Colts",
      "JAX": "Jacksonville Jaguars", "KC": "Kansas City Chiefs", "LA": "Los Angeles Rams", "LAR": "Los Angeles Rams", "LAC": "Los Angeles Chargers", "LV": "Las Vegas Raiders", "MIA": "Miami Dolphins",
      "MIN": "Minnesota Vikings", "NE": "New England Patriots", "NO": "New Orleans Saints", "NYG": "New York Giants", "NYJ": "New York Jets", "PHI": "Philadelphia Eagles", "PIT": "Pittsburgh Steelers",
      "SEA": "Seattle Seahawks", "SF": "San Francisco 49ers", "TB": "Tampa Bay Buccaneers", "TEN": "Tennessee Titans", "WAS": "Washington Commanders"}
assert set(AB.values()) == {t["name"] for t in D["teams"]}

# ---- play by play: conversions, red zone, drives, first downs, longest plays
G = {}; DR = {}; LONG = collections.defaultdict(int); two = collections.Counter()
def side(gid, t): return G.setdefault((gid, t), collections.Counter())
for r in load("pbp"):
    if r["season_type"] != "REG" or int(r["week"]) > LAST: continue
    gid, t = r["game_id"], r["posteam"]
    if not t: continue
    s = side(gid, t)
    s["d3c"] += n(r["third_down_converted"]); s["d3a"] += n(r["third_down_converted"]) + n(r["third_down_failed"])
    s["d4c"] += n(r["fourth_down_converted"]); s["d4a"] += n(r["fourth_down_converted"]) + n(r["fourth_down_failed"])
    s["fdr"] += n(r["first_down_rush"]); s["fdp"] += n(r["first_down_pass"]); s["fdx"] += n(r["first_down_penalty"])
    if r["play_type"] in ("run", "pass", "qb_kneel", "qb_spike") and r["two_point_attempt"] != "1": s["plays"] += 1
    y = n(r["yards_gained"])
    if r["complete_pass"] == "1":
        for k, i in (("p", "passer_player_id"), ("c", "receiver_player_id")): LONG[(k, r[i])] = max(LONG[(k, r[i])], y)
    if r["rush_attempt"] == "1" and r["rusher_player_id"]: LONG[("r", r["rusher_player_id"])] = max(LONG[("r", r["rusher_player_id"])], y)
    if r["fixed_drive"] and r["play_type"] not in ("kickoff", "extra_point", "") and r["two_point_attempt"] != "1":
        d = DR.setdefault((gid, r["fixed_drive"]), dict(t=t, a=n(r["posteam_score"]), yl=n(r["yardline_100"]), rz=0, res=r["fixed_drive_result"], pl=0, y=0, top=r["drive_time_of_possession"], real=0, gtg=0))
        if d["t"] == t:
            d["pl"] += r["play_type"] in ("run", "pass", "qb_kneel", "qb_spike"); d["y"] += y
            d["real"] |= r["play_type"] in ("run", "pass", "field_goal", "punt")
            if r["down"] and n(r["yardline_100"]) <= 20 and r["play_type"] in ("run", "pass", "field_goal", "qb_kneel"): d["rz"] = 1
            if r["goal_to_go"] == "1" and r["play_type"] in ("run", "pass", "field_goal"): d["gtg"] = 1
    if r["fixed_drive"] and (gid, r["fixed_drive"]) in DR and DR[(gid, r["fixed_drive"])]["t"] == t: DR[(gid, r["fixed_drive"])]["b"] = n(r["posteam_score_post"])
for (gid, _), d in DR.items():
    if not d["real"]: continue
    s = side(gid, d["t"]); m, _, sec = (d["top"] or "0:0").partition(":")
    s["dr"] += 1; s["drpl"] += d["pl"]; s["dry"] += d["y"]; s["drs"] += 100 - d["yl"]; s["drt"] += int(m) * 60 + int(sec or 0); s["drp"] += max(0, d.get("b", d["a"]) - d["a"])
    s["drsc"] += d["res"] in ("Touchdown", "Field goal"); s["drto"] += d["res"] in ("Turnover", "Opp touchdown")
    s["rza"] += d["rz"]; s["rzt"] += d["rz"] and d["res"] == "Touchdown"; s["gga"] += d["gtg"]; s["ggt"] += d["gtg"] and d["res"] == "Touchdown"

# ---- team box scores
TF = ["cmp", "att", "pyd", "ptd", "int", "sk", "sky", "ratt", "ryd", "rtd", "fl", "pen", "peny", "plays", "fdr", "fdp", "fdx", "d3c", "d3a", "d4c", "d4a", "rza", "rzt", "gga", "ggt", "dr", "drpl", "dry", "drs", "drt", "drp", "drsc", "drto"]
teams = {}
for r in load("tm"):
    if r["season_type"] != "REG" or int(r["week"]) > LAST: continue
    s = side(r["game_id"], r["team"])
    s.update(cmp=n(r["completions"]), att=n(r["attempts"]), pyd=n(r["passing_yards"]) - abs(n(r["sack_yards_lost"])), ptd=n(r["passing_tds"]), int=n(r["passing_interceptions"]), sk=n(r["sacks_suffered"]), sky=abs(n(r["sack_yards_lost"])),
             ratt=n(r["carries"]), ryd=n(r["rushing_yards"]), rtd=n(r["rushing_tds"]), fl=n(r["fumbles_lost_total"]), pen=n(r["penalties"]), peny=n(r["penalty_yards"]))
    teams.setdefault(AB[r["team"]], []).append((int(r["week"]), AB[r["opponent_team"]], [s[k] for k in TF]))
for v in teams.values(): v.sort()

# ---- players: every game line, only the groups he has numbers in
PF = {"pass": ["completions", "attempts", "passing_yards", "passing_tds", "passing_interceptions", "sacks_suffered", "sack_yards_lost", "passing_first_downs"],
      "rush": ["carries", "rushing_yards", "rushing_tds", "rushing_first_downs"], "rec": ["targets", "receptions", "receiving_yards", "receiving_tds", "receiving_first_downs"],
      "def": ["def_tackles_solo", "def_tackles_with_assist", "def_tackle_assists", "def_tackles_for_loss", "def_sacks", "def_qb_hits", "def_interceptions", "def_interception_yards", "def_pass_defended", "def_fumbles_forced", "fumble_recovery_opp", "def_tds", "def_safeties"],
      "fum": ["fumbles_total", "fumbles_lost_total", "fumble_recovery_own"],
      "kick": ["fg_made", "fg_att", "fg_long", "fg_made_0_19", "fg_missed_0_19", "fg_made_20_29", "fg_missed_20_29", "fg_made_30_39", "fg_missed_30_39", "fg_made_40_49", "fg_missed_40_49", "fg_made_50_59", "fg_missed_50_59", "fg_made_60_", "fg_missed_60_", "pat_made", "pat_att"],
      "punt": ["pt_att", "pt_yards", "pt_net_yards", "pt_long", "pt_inside_20", "pt_touchback", "pt_blocked"], "ret": ["punt_returns", "punt_return_yards", "kickoff_returns", "kickoff_return_yards", "special_teams_tds"]}
P = {}
for r in load("pl"):
    if r["season_type"] != "REG" or int(r["week"]) > LAST or not r["team"]: continue
    line = {}
    for g, F in PF.items():
        v = [n(r.get(k)) for k in F]
        if any(v): line[g] = v
    if not line: continue
    p = P.setdefault(r["player_id"], dict(n=r["player_display_name"], p=r["position"], g=r["position_group"], w=[]))
    p["t"] = AB[r["team"]]; p["w"].append([int(r["week"]), AB[r["team"]], AB[r["opponent_team"]], line])
names = sorted(teams); ti = {t: i for i, t in enumerate(names)}
out = {"season": SEASON, "week": max(w for v in teams.values() for w, _, _ in v), "last": LAST, "names": names, "tf": TF, "pf": PF,
       "teams": {t: [[w, ti[o], v] for w, o, v in rows] for t, rows in teams.items()},
       "players": {i: dict(n=p["n"], p=p["p"], g=p["g"], t=ti[p["t"]], l=[LONG.get((k, i), 0) for k in "prc"], w=[[w, ti[t], ti[o], x] for w, t, o, x in sorted(p["w"], key=lambda z: z[0])]) for i, p in P.items()}}
os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
json.dump(out, open(os.path.join(ROOT, "data", "lab.json"), "w"), separators=(",", ":"))
print("lab: week", out["week"], "of", LAST, "| teams", len(teams), "| players", len(P), "| KB", os.path.getsize(os.path.join(ROOT, "data", "lab.json")) // 1024)
try:                                                   # past seasons, only when somebody new has played
    sys.path.insert(0, HERE); import fetch_career; fetch_career.main()
except Exception as e: print("career not updated:", e)
