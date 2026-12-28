"""Past regular seasons of every player in data/lab.json -> data/career.json (totals; the site shows them per game).
Source: nflverse season stats. Past seasons do not change: they are only read again when a player is not in the file yet.
    python3 pipeline/fetch_career.py [folder with the season files]"""
import csv, io, json, os, sys, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT = os.path.join(ROOT, "data", "career.json"); FIRST = 2003
B = "https://github.com/nflverse/nflverse-data/releases/download/stats_player/"
# p passing, r rushing, c receiving, d defence, k kicking, u punting
G = {"p": ["completions", "attempts", "passing_yards", "passing_tds", "passing_interceptions", "sacks_suffered"], "r": ["carries", "rushing_yards", "rushing_tds"], "c": ["targets", "receptions", "receiving_yards", "receiving_tds"],
     "d": [("def_tackles_solo", "def_tackles_with_assist"), "def_tackle_assists", "def_tackles_for_loss", "def_sacks", "def_qb_hits", "def_interceptions", "def_pass_defended", "def_fumbles_forced", "fumble_recovery_opp", "def_tds"],
     "k": ["fg_made", "fg_att", "pat_made", "pat_att"], "u": ["pt_att", "pt_yards", "pt_net_yards", "pt_inside_20", "pt_touchback"]}


def n(x):
    try: v = float(x)
    except (TypeError, ValueError): return 0
    return int(v) if v == int(v) else round(v, 1)


def main(folder=None):
    lab = json.load(open(os.path.join(ROOT, "data", "lab.json"))); now, ids = lab["season"], set(lab["players"])
    old = json.load(open(OUT)) if os.path.exists(OUT) else {}
    if old.get("before") == now and not ids - set(old["players"]): print("career: nobody new"); return
    P = {i: [] for i in sorted(ids | set(old.get("players", {}) if old.get("before") == now else {}))}
    for y in range(FIRST, now):
        f = f"stats_player_reg_{y}.csv"
        raw = open(os.path.join(folder, f), encoding="utf-8").read() if folder else urllib.request.urlopen(urllib.request.Request(B + f, headers={"User-Agent": "nfl-hub"}), timeout=120).read().decode("utf-8")
        for r in csv.DictReader(io.StringIO(raw)):
            if r["player_id"] not in P or not n(r["games"]): continue
            d = {}
            for k, F in G.items():
                v = [round(sum(n(r.get(c)) for c in x), 1) if isinstance(x, tuple) else n(r.get(x)) for x in F]
                if any(v): d[k] = v
            P[r["player_id"]].append([y, r["recent_team"], n(r["games"]), d])
    json.dump({"before": now, "players": P}, open(OUT, "w"), separators=(",", ":"))
    print("career:", len(P), "players", sum(map(len, P.values())), "seasons", os.path.getsize(OUT) // 1024, "KB")


if __name__ == "__main__": main(sys.argv[1] if len(sys.argv) > 1 else None)
