"""Kickoff times and final scores for every regular-season game, from ESPN's scoreboard (one call per week).
Writes pipeline/results.json; build_site.py adds the times to the schedule and fills in results the
morning after a game, before the weekly box-score stats arrive on Tuesday.
    python3 pipeline/fetch_results.py"""
import json, os, sys, time, urllib.request
from datetime import datetime, timezone
HERE = os.path.dirname(os.path.abspath(__file__))
SEASON = int(os.environ.get("NFL_SEASON", "2026"))
SB = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?seasontype=2&week={w}&dates={s}"
names = {t["name"] for t in json.load(open(os.path.join(HERE, "base.json")))["teams"]}


def get(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (nfl-hub)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if i == tries - 1:
                raise
            time.sleep(3 * (i + 1))


weeks, bad = {}, set()
for w in range(1, 19):
    rows = []
    for ev in get(SB.format(w=w, s=SEASON)).get("events", []):
        c = ev["competitions"][0]
        side = {x["homeAway"]: x for x in c["competitors"]}
        h, a = side["home"]["team"]["displayName"], side["away"]["team"]["displayName"]
        for n in (h, a):
            if n not in names:
                bad.add(n)
        fin = bool(c["status"]["type"].get("completed"))
        sc = lambda x: int(float(x.get("score") or 0)) if fin else None
        rows.append({"h": h, "a": a, "kick": ev["date"], "hs": sc(side["home"]), "as": sc(side["away"]), "final": fin,
                     "neutral": bool(c.get("neutralSite"))})
    weeks[str(w)] = rows
if bad:
    print("WARNING: team names not in the hub:", sorted(bad))
json.dump({"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "weeks": weeks},
          open(os.path.join(HERE, "results.json"), "w"), indent=0)
print(sum(len(v) for v in weeks.values()), "games,", sum(r["final"] for v in weeks.values() for r in v), "final")
