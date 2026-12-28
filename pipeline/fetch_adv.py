"""Advanced season numbers of every player with his rank at the position -> data/adv.json.
Sources (nflverse): season player stats, play by play, Next Gen Stats, Pro Football Reference advanced stats, snap counts, roster ids.
    python3 pipeline/fetch_adv.py [folder with the files already downloaded]"""
import collections, csv, gzip, io, json, os, sys, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
B = "https://github.com/nflverse/nflverse-data/releases/download/"
C = collections.Counter


def n(x):
    try: return float(x)
    except (TypeError, ValueError): return 0.0


def main(folder=None):
    lab = json.load(open(os.path.join(ROOT, "data", "lab.json"))); Y, LAST = lab["season"], lab["last"]

    def load(f):
        p = folder and os.path.join(folder, os.path.basename(f))
        raw = open(p, "rb").read() if p and os.path.exists(p) else urllib.request.urlopen(urllib.request.Request(B + f, headers={"User-Agent": "nfl-hub"}), timeout=240).read()
        return csv.DictReader(io.StringIO((gzip.decompress(raw) if f.endswith(".gz") else raw).decode("utf-8")))
    wk = lambda r: r.get("season_type", r.get("game_type")) == "REG" and int(r["week"]) <= LAST
    S = collections.defaultdict(C); T = collections.defaultdict(C); TM = {}
    for r in load(f"stats_player/stats_player_week_{Y}.csv"):
        if not wk(r) or not r["team"]: continue
        s, t = S[r["player_id"]], T[r["team"]]; s["g"] += 1; TM.setdefault(r["player_id"], C())[r["team"]] += 1
        for k in ("attempts", "completions", "passing_yards", "passing_tds", "passing_interceptions", "sacks_suffered", "sack_yards_lost", "passing_epa", "passing_air_yards", "passing_yards_after_catch", "passing_first_downs", "passing_20",
                  "carries", "rushing_yards", "rushing_epa", "rushing_first_downs", "rushing_10", "rushing_20", "targets", "receptions", "receiving_yards", "receiving_tds", "receiving_epa", "receiving_air_yards", "receiving_yards_after_catch", "receiving_first_downs", "receiving_20",
                  "pt_att", "pt_yards", "pt_net_yards", "pt_inside_20", "pt_touchback", "pt_fair_caught", "pt_returned", "pt_return_yards", "fg_made", "fg_att", "def_tackles_solo", "def_tackles_with_assist", "def_tackle_assists"):
            v = n(r.get(k)); s[k] += v; t[k] += v
        s["cpoe"] += n(r["passing_cpoe"]) * n(r["attempts"])
    # shares: only the games he played for the team count
    share = collections.defaultdict(C)
    G = collections.defaultdict(C); rows = []
    for r in load(f"stats_player/stats_player_week_{Y}.csv"):
        if not wk(r) or not r["team"]: continue
        rows.append(r)
        for k in ("targets", "receiving_air_yards", "carries"): G[(r["team"], r["week"])][k] += n(r[k])
    for r in rows:
        for k in ("targets", "receiving_air_yards", "carries"): share[r["player_id"]][k] += G[(r["team"], r["week"])][k]
    # play by play: success rate, red zone work
    PB = collections.defaultdict(C)
    for r in load(f"pbp/play_by_play_{Y}.csv.gz"):
        if not wk(r) or r["two_point_attempt"] == "1" or not r["epa"]: continue
        ok, rz = n(r["epa"]) > 0, 0 < n(r["yardline_100"]) <= 20
        if r["qb_dropback"] == "1" and r["passer_player_id"]: p = PB[r["passer_player_id"]]; p["db"] += 1; p["dbs"] += ok
        if r["pass_attempt"] == "1" and r["receiver_player_id"]: p = PB[r["receiver_player_id"]]; p["tg"] += 1; p["tgs"] += ok; p["tgr"] += rz
        if r["rush_attempt"] == "1" and r["rusher_player_id"] and r["qb_kneel"] != "1": p = PB[r["rusher_player_id"]]; p["ru"] += 1; p["rus"] += ok; p["rur"] += rz
    NG = {k: {r["player_gsis_id"]: r for r in load(f"nextgen_stats/ngs_{f}.csv.gz") if r["season"] == str(Y) and r["season_type"] == "REG" and r["week"] == "0"} for k, f in (("p", "passing"), ("r", "rushing"), ("c", "receiving"))}
    ids = {r["pfr_id"]: r["gsis_id"] for r in load(f"rosters/roster_{Y}.csv") if r.get("pfr_id") and r.get("gsis_id")}
    PF = collections.defaultdict(C); miss = set()
    for f in ("pass", "rush", "rec", "def"):
        for r in load(f"pfr_advstats/advstats_week_{f}_{Y}.csv"):
            if not wk(r): continue
            i = ids.get(r["pfr_player_id"])
            if not i: miss.add(r["pfr_player_name"]); continue
            for k, v in r.items():
                if f == "def" or f == "rush" or f == "rec" and k.startswith("receiving") or f == "pass" and k in ("passing_drops", "passing_bad_throws", "times_sacked", "times_blitzed", "times_hurried", "times_hit", "times_pressured"):
                    if k not in ("game_id", "season", "week", "receiving_rat", "def_passer_rating_allowed", "def_adot") : PF[i][f + "." + k] += n(v)
            if f == "rec" and r["receiving_rat"]: PF[i]["rat"] += 0
            if f == "def": PF[i]["adot"] += n(r["def_adot"]) * n(r["def_targets"])
    for r in load(f"snap_counts/snap_counts_{Y}.csv"):
        if not wk(r): continue
        i = ids.get(r["pfr_player_id"])
        if not i: continue
        for k, c in (("offense", "o"), ("defense", "d")):
            v, p = n(r[k + "_snaps"]), n(r[k + "_pct"]); PF[i]["sn" + c] += v; PF[i]["st" + c] += v / p if p else 0
    print("adv: ids not found:", len(miss), sorted(miss)[:12])

    d = lambda a, b, m=1: m * a / b if b else None
    def rate(c, a, y, td, i):
        if not a: return None
        q = lambda v: max(0, min(2.375, v)); return (q((c / a - .3) * 5) + q((y / a - 3) * .25) + q(td / a * 20) + q(2.375 - i / a * 25)) / 6 * 100
    ng = lambda k, i, c, m=1: m * n(NG[k][i][c]) if i in NG[k] and NG[k][i].get(c) not in (None, "") else None
    # [name, format, better when high (1), low (-1) or neither (0), value(id)]
    s, p, b, sh = S, PF, PB, share
    CAT = {
      "pass": [("EPA per dropback", "2", 1, lambda i: d(s[i]["passing_epa"], s[i]["attempts"] + s[i]["sacks_suffered"])), ("Success rate", "%", 1, lambda i: d(b[i]["dbs"], b[i]["db"], 100)),
        ("Completion % over expected", "+1", 1, lambda i: ng("p", i, "completion_percentage_above_expectation") if i in NG["p"] else d(s[i]["cpoe"], s[i]["attempts"])),
        ("Adjusted net yards per attempt", "2", 1, lambda i: d(s[i]["passing_yards"] - abs(s[i]["sack_yards_lost"]) + 20 * s[i]["passing_tds"] - 45 * s[i]["passing_interceptions"], s[i]["attempts"] + s[i]["sacks_suffered"])),
        ("Passer rating", "1", 1, lambda i: rate(s[i]["completions"], s[i]["attempts"], s[i]["passing_yards"], s[i]["passing_tds"], s[i]["passing_interceptions"])),
        ("Average depth of target", "1", 0, lambda i: d(s[i]["passing_air_yards"], s[i]["attempts"])), ("Yards after catch per completion", "1", 0, lambda i: d(s[i]["passing_yards_after_catch"], s[i]["completions"])),
        ("Completions of 20+ yards", "0", 1, lambda i: s[i]["passing_20"]), ("First down %", "%", 1, lambda i: d(s[i]["passing_first_downs"], s[i]["attempts"], 100)),
        ("Touchdown %", "%", 1, lambda i: d(s[i]["passing_tds"], s[i]["attempts"], 100)), ("Interception %", "%", -1, lambda i: d(s[i]["passing_interceptions"], s[i]["attempts"], 100)),
        ("Bad throw %", "%", -1, lambda i: d(p[i]["pass.passing_bad_throws"], s[i]["attempts"], 100)), ("Dropped by receivers %", "%", 0, lambda i: d(p[i]["pass.passing_drops"], s[i]["attempts"], 100)),
        ("Throws into tight coverage %", "%", 0, lambda i: ng("p", i, "aggressiveness")), ("Time to throw, seconds", "2", 0, lambda i: ng("p", i, "avg_time_to_throw")),
        ("Under pressure %", "%", -1, lambda i: d(p[i]["pass.times_pressured"], b[i]["db"], 100)), ("Blitzed %", "%", 0, lambda i: d(p[i]["pass.times_blitzed"], b[i]["db"], 100)), ("Sack %", "%", -1, lambda i: d(s[i]["sacks_suffered"], s[i]["attempts"] + s[i]["sacks_suffered"], 100))],
      "rush": [("EPA per carry", "2", 1, lambda i: d(s[i]["rushing_epa"], s[i]["carries"])), ("Success rate", "%", 1, lambda i: d(b[i]["rus"], b[i]["ru"], 100)), ("Yards over expected per carry", "+2", 1, lambda i: ng("r", i, "rush_yards_over_expected_per_att")),
        ("Yards before contact per carry", "1", 1, lambda i: d(p[i]["rush.rushing_yards_before_contact"], p[i]["rush.carries"])), ("Yards after contact per carry", "1", 1, lambda i: d(p[i]["rush.rushing_yards_after_contact"], p[i]["rush.carries"])),
        ("Broken tackles", "0", 1, lambda i: p[i]["rush.rushing_broken_tackles"]), ("Runs of 10+ yards", "0", 1, lambda i: s[i]["rushing_10"]), ("Runs of 10+ yards, %", "%", 1, lambda i: d(s[i]["rushing_10"], s[i]["carries"], 100)),
        ("First down %", "%", 1, lambda i: d(s[i]["rushing_first_downs"], s[i]["carries"], 100)), ("Share of team carries", "%", 1, lambda i: d(s[i]["carries"], sh[i]["carries"], 100)), ("Carries in the red zone", "0", 1, lambda i: b[i]["rur"]),
        ("Against 8+ defenders in the box", "%", 0, lambda i: ng("r", i, "percent_attempts_gte_eight_defenders")), ("Time to the line, seconds", "2", 0, lambda i: ng("r", i, "avg_time_to_los")), ("Share of team snaps", "%", 1, lambda i: d(p[i]["sno"], p[i]["sto"], 100))],
      "rec": [("Target share", "%", 1, lambda i: d(s[i]["targets"], sh[i]["targets"], 100)), ("Air yards share", "%", 1, lambda i: d(s[i]["receiving_air_yards"], sh[i]["receiving_air_yards"], 100)),
        ("Weighted opportunity (WOPR)", "2", 1, lambda i: 1.5 * (d(s[i]["targets"], sh[i]["targets"]) or 0) + .7 * (d(s[i]["receiving_air_yards"], sh[i]["receiving_air_yards"]) or 0)), ("Average depth of target", "1", 0, lambda i: d(s[i]["receiving_air_yards"], s[i]["targets"])),
        ("EPA per target", "2", 1, lambda i: d(s[i]["receiving_epa"], s[i]["targets"])), ("Success rate", "%", 1, lambda i: d(b[i]["tgs"], b[i]["tg"], 100)), ("Yards per target", "1", 1, lambda i: d(s[i]["receiving_yards"], s[i]["targets"])),
        ("Yards after catch per catch", "1", 1, lambda i: d(s[i]["receiving_yards_after_catch"], s[i]["receptions"])), ("Yards after catch over expected", "+1", 1, lambda i: ng("c", i, "avg_yac_above_expectation")),
        ("Separation at the catch, yards", "1", 1, lambda i: ng("c", i, "avg_separation")), ("Cushion at the snap, yards", "1", 0, lambda i: ng("c", i, "avg_cushion")),
        ("Drop %", "%", -1, lambda i: d(p[i]["rec.receiving_drop"], s[i]["targets"], 100)), ("Broken tackles", "0", 1, lambda i: p[i]["rec.receiving_broken_tackles"]), ("Catches of 20+ yards", "0", 1, lambda i: s[i]["receiving_20"]),
        ("First down %", "%", 1, lambda i: d(s[i]["receiving_first_downs"], s[i]["targets"], 100)), ("Targets in the red zone", "0", 1, lambda i: b[i]["tgr"]), ("Air yards turned into yards (RACR)", "2", 1, lambda i: d(s[i]["receiving_yards"], s[i]["receiving_air_yards"]) if s[i]["receiving_air_yards"] > 0 else None), ("Share of team snaps", "%", 1, lambda i: d(p[i]["sno"], p[i]["sto"], 100))],
      "def": [("Snaps", "0", 1, lambda i: p[i]["snd"]), ("Share of team snaps", "%", 1, lambda i: d(p[i]["snd"], p[i]["std"], 100)), ("Tackles per 100 snaps", "1", 1, lambda i: d(s[i]["def_tackles_solo"] + s[i]["def_tackles_with_assist"] + s[i]["def_tackle_assists"], p[i]["snd"], 100)),
        ("Missed tackle %", "%", -1, lambda i: d(p[i]["def.def_missed_tackles"], p[i]["def.def_missed_tackles"] + p[i]["def.def_tackles_combined"], 100)), ("Pressures", "0", 1, lambda i: p[i]["def.def_pressures"]), ("Quarterback hurries", "0", 1, lambda i: p[i]["def.def_times_hurried"]),
        ("Blitzes", "0", 0, lambda i: p[i]["def.def_times_blitzed"]), ("Times targeted", "0", 0, lambda i: p[i]["def.def_targets"]), ("Completion % allowed", "%", -1, lambda i: d(p[i]["def.def_completions_allowed"], p[i]["def.def_targets"], 100)),
        ("Yards allowed", "0", 0, lambda i: p[i]["def.def_yards_allowed"]), ("Yards allowed per target", "1", -1, lambda i: d(p[i]["def.def_yards_allowed"], p[i]["def.def_targets"])), ("Touchdowns allowed", "0", -1, lambda i: p[i]["def.def_receiving_td_allowed"]),
        ("Passer rating allowed", "1", -1, lambda i: rate(p[i]["def.def_completions_allowed"], p[i]["def.def_targets"], p[i]["def.def_yards_allowed"], p[i]["def.def_receiving_td_allowed"], p[i]["def.def_ints"])), ("Average depth when targeted", "1", 0, lambda i: d(p[i]["adot"], p[i]["def.def_targets"]))],
      "punt": [("Inside the 20 %", "%", 1, lambda i: d(s[i]["pt_inside_20"], s[i]["pt_att"], 100)), ("Touchback %", "%", -1, lambda i: d(s[i]["pt_touchback"], s[i]["pt_att"], 100)), ("Fair catch %", "%", 1, lambda i: d(s[i]["pt_fair_caught"], s[i]["pt_att"], 100)),
        ("Returned %", "%", -1, lambda i: d(s[i]["pt_returned"], s[i]["pt_att"], 100)), ("Yards per return allowed", "1", -1, lambda i: d(s[i]["pt_return_yards"], s[i]["pt_returned"])), ("Net yards lost per punt", "1", -1, lambda i: d(s[i]["pt_yards"] - s[i]["pt_net_yards"], s[i]["pt_att"]))]}
    pos = {i: ({"FB": "RB"}.get(q["p"], q["p"]) if q["p"] in ("QB", "RB", "FB", "WR", "TE", "K", "P") else q["g"]) for i, q in lab["players"].items()}
    ngid = sum(i in lab["players"] for i in NG["p"])
    # who gets a rank (as a share of the team's games), and who has the category at all
    Q = {"pass": (lambda i: s[i]["attempts"], 14), "rush": (lambda i: s[i]["carries"], 5), "rec": (lambda i: s[i]["targets"], 2.5), "def": (lambda i: p[i]["snd"], 20), "punt": (lambda i: s[i]["pt_att"], 2)}
    cov = {"Completion % allowed", "Yards allowed per target", "Passer rating allowed", "Average depth when targeted"}
    out = {i: {} for i in lab["players"]}
    for c, L in CAT.items():
        q, need = Q[c]; have = [i for i in out if q(i) >= (1 if c != "rush" else 3)]
        val = {i: [None if (v := f(i)) is None else round(v, 3) for _, _, _, f in L] for i in have}
        grp = collections.defaultdict(list)
        for i in have:
            if q(i) >= need * LAST * (.85 if pos[i] != "QB" or c != "rush" else .5): grp[pos[i]].append(i)
        for i in have:
            R = []
            for k, (name, _, hi, _) in enumerate(L):
                v = val[i][k]; ok = i in grp[pos[i]] and v is not None and (name not in cov or p[i]["def.def_targets"] >= 15)
                R.append([v, 1 + sum(1 for j in grp[pos[i]] if val[j][k] is not None and (name not in cov or p[j]["def.def_targets"] >= 15) and (val[j][k] - v) * (hi or 1) > 1e-9) if ok else None, sum(1 for j in grp[pos[i]] if val[j][k] is not None) if ok else None])
            out[i][c] = R
    out = {i: v for i, v in out.items() if v}
    f = os.path.join(ROOT, "data", "adv.json"); json.dump({"last": LAST, "cats": {c: [[a, m, h] for a, m, h, _ in L] for c, L in CAT.items()}, "players": out}, open(f, "w"), separators=(",", ":"))
    print("adv:", len(out), "players", os.path.getsize(f) // 1024, "KB")
    return out


if __name__ == "__main__": main(sys.argv[1] if len(sys.argv) > 1 else None)
