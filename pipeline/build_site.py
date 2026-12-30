"""Rebuild the site: data from base.json + weeks/, injuries.json and meta.json, injected into app_template.html.
Writes ../index.html (GitHub Pages) and nfl-hub.html (the same page without the document skeleton, for the Claude artifact).
    python3 pipeline/build_site.py"""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
subprocess.run([sys.executable, os.path.join(HERE, "build_data.py"), os.path.join(HERE, "data.json")], check=True)
dj = json.load(open(os.path.join(HERE, "data.json")))
dj.update(json.load(open(os.path.join(HERE, "meta.json"))))
inj = json.load(open(os.path.join(HERE, "injuries.json")))
for t in dj["teams"]:
    if t["name"] in inj:
        t["injTitle"] = inj[t["name"]]["title"]
        t["injuries"] = inj[t["name"]]["injuries"]
# kickoff times for every game, and results the morning after (until the Tuesday box scores land)
rp = os.path.join(HERE, "results.json")
if os.path.exists(rp):
    R = json.load(open(rp))["weeks"]
    for t in dj["teams"]:
        for g in t["schedule"]:
            r = next((x for x in R.get(str(g["wk"]), []) if {x["h"], x["a"]} == {t["name"], g.get("opp")}), None)
            if not r:
                continue
            g["kick"] = r["kick"]
            if not g.get("res") and r["final"]:
                own, opp = (r["hs"], r["as"]) if r["h"] == t["name"] else (r["as"], r["hs"])
                g["res"] = f'{"W" if own > opp else "L" if own < opp else "T"} {own}-{opp}'
                g["early"] = 1          # result in, box-score stats not yet
    # records straight from the results, so they move the morning after too
    for t in dj["teams"]:
        c = {"": [0, 0, 0], "Home": [0, 0, 0], "Away": [0, 0, 0]}
        for g in t["schedule"]:
            m = (g.get("res") or " ")[0]
            if m in "WLT":
                i = "WLT".index(m); c[""][i] += 1
                if g.get("ha") in c: c[g["ha"]][i] += 1
        f = lambda x: f"{x[0]}-{x[1]}" + (f"-{x[2]}" if x[2] else "")
        sm = dj["summary"].get(t["name"])
        if sm is not None:
            sm["record"], sm["home"], sm["away"] = f(c[""]), f(c["Home"]), f(c["Away"])
# kickers: per-game kicking lines (box scores, team field goals) and K players for the player card
kp = os.path.join(HERE, "kicking.json")
dj["kick"] = {}
if os.path.exists(kp):
    KG = sorted(json.load(open(kp))["games"].values(), key=lambda g: g["wk"])
    kplayers = {}
    dj["quarters"] = {f'{g["wk"]}|{g["home"]}|{g["away"]}': g["q"] for g in KG if g.get("q")}
    for g in KG:
        for k in g["kickers"]:
            opp = g["away"] if k["team"] == g["home"] else g["home"]
            dj["kick"].setdefault(str(g["wk"]), []).append({"t": k["team"], "o": opp, "n": k["name"], "fgm": k["fgm"], "fga": k["fga"],
                                                           "long": k["long"], "xpm": k["xpm"], "xpa": k["xpa"], "pts": k["pts"]})
            P = kplayers.setdefault(k["id"], {"name": k["name"], "pos": "K", "games": []})
            P["team"] = k["team"]
            P["games"].append({"wk": g["wk"], "opp": opp, "tm": k["team"], "fgm": k["fgm"], "fga": k["fga"], "long": k["long"],
                               "xpm": k["xpm"], "xpa": k["xpa"], "kpts": k["pts"]})
    for P in kplayers.values():
        for g in P["games"]:
            if g["tm"] == P["team"]:
                del g["tm"]
        dj["players"].append(P)
# the team of every player now (data/roster.json, every morning): found by ESPN id, then by name, then by surname in the same team (nicknames)
rp = os.path.join(ROOT, "data", "roster.json")
if os.path.exists(rp):
    import re, unicodedata
    nk = lambda s: re.sub(r"\s+", " ", re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", "", re.sub(r"[^a-z ]", "", unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()))).strip()
    RJ = json.load(open(rp)); R, gone = RJ["p"], RJ.get("left", {}); ids, by_id, by_nm = {}, {r[0]: r for r in R}, {}; names = {t["name"] for t in dj["teams"]}
    for i, e in json.load(open(os.path.join(HERE, "espn_players.json"))).items(): ids.setdefault(nk(e["name"]), []).append(i)
    for r in R: by_nm.setdefault(nk(r[1]), []).append(r)
    for p in dj["players"] if len(R) > 1500 else []:
        n = nk(p["name"]); c = [by_id[i] for i in ids.get(n, []) if i in by_id] + by_nm.get(n, []); c = [r for r in c if r[2] == p["pos"] or p["pos"] in ("K", "RB") and r[2] in ("PK", "FB", "K")] or c
        r = next((r for r in c if r[3] == p["team"]), None) or next((r for r in R if r[3] == p["team"] and r[2] == p["pos"] and nk(r[1]).split()[-1] == n.split()[-1]), None) or (c[0] if len({r[0] for r in c}) == 1 and c[0][3] in names else None)
        if not r:
            p["left"] = 1; q = [gone[i] for i in ids.get(n, []) if i in gone]
            if q: p["leftOn"] = q[0]
        elif r[3] != p["team"]:
            for g in p["games"]: g.setdefault("tm", p["team"])
            p["from"] = p["team"]; p["team"] = r[3]; p["since"] = r[5]; print("moved:", p["name"], p["from"], "->", p["team"])
        if r and r[4]: p["ps"] = 1
    print("left:", ", ".join(p["name"] for p in dj["players"] if p.get("left")))
sp = os.path.join(HERE, "snaps.json")
dj["snaps"] = json.load(open(sp)) if os.path.exists(sp) else {}
body = open(os.path.join(HERE, "app_template.html"), encoding="utf-8").read().replace("/*__DATA__*/null", json.dumps(dj, separators=(",", ":")))
# shared prop check pieces (same files as the basketball hubs)
body = body.replace("/*PK-JS*/", open(os.path.join(HERE, "propkit.js"), encoding="utf-8").read()).replace("/*PK-CSS*/", open(os.path.join(HERE, "propkit.css"), encoding="utf-8").read()).replace("/*THEME-CSS*/", open(os.path.join(HERE, "theme.css"), encoding="utf-8").read())
open(os.path.join(HERE, "nfl-hub.html"), "w", encoding="utf-8").write(body)
head = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="description" content="NFL 2026 schedule and results, injury report, matchup analyser, game and player prop checks, and player cards vs full opponent defence ranks.">
<meta property="og:title" content="NFL 2026 Hub">
<meta property="og:description" content="Schedule, injuries, matchups, prop checks and player cards vs defence-vs-position ranks.">
<style>:root{padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}</style>
"""
i = body.index("</style>") + len("</style>")
open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8").write(head + body[:i] + "\n</head>\n<body>\n" + body[i:] + "\n</body>\n</html>\n")
print("built: last week", dj["lastWeek"], "| injuries", dj.get("injUpdatedShort"))
