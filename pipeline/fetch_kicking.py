"""Box scores for every finished game: passing / rushing / receiving lines, kicking (field goals and extra
points) and points per quarter for every finished regular-season game, from ESPN.
Games already stored are not fetched again, so after the first run only new games are read.
Writes pipeline/kicking.json: {"games": {eventId: {"wk", "home", "away", "kickers": [...]}}}
each kicker: {"name", "id", "team", "fgm", "fga", "long", "xpm", "xpa", "pts"}.
    python3 pipeline/fetch_kicking.py"""
import json, os, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
SEASON = int(os.environ.get("NFL_SEASON", "2026"))
SB = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?seasontype=2&week={w}&dates={s}"
SUM = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/summary?event={e}"
OUT = os.path.join(HERE, "kicking.json")


def get(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (nfl-hub)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(3 * (i + 1))


def num(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return 0


def parse(ev_id, wk):
    s = get(SUM.format(e=ev_id))
    comp = s["header"]["competitions"][0]
    side = {c["homeAway"]: c["team"]["displayName"] for c in comp["competitors"]}
    q = {c["homeAway"]: [num(x.get("displayValue", x.get("value"))) for x in c.get("linescores", [])] for c in comp["competitors"]}
    kickers, pl = [], {}
    for blk in s["boxscore"].get("players", []):
        tm = blk["team"]["displayName"]
        for cat in blk["statistics"]:
            if cat["name"] in ("passing", "rushing", "receiving"):
                # full offensive box score lines, the morning after the game
                lab = cat.get("labels", [])
                for a in cat.get("athletes", []):
                    v = dict(zip(lab, a.get("stats", [])))
                    row = {"n": a["athlete"]["displayName"]}
                    if cat["name"] == "passing":
                        ca = (v.get("C/ATT") or "0/0").split("/")
                        row.update(cmp=num(ca[0]), att=num(ca[1]), yds=num(v.get("YDS")), td=num(v.get("TD")), int=num(v.get("INT")))
                    elif cat["name"] == "rushing":
                        row.update(car=num(v.get("CAR")), yds=num(v.get("YDS")), td=num(v.get("TD")), lng=num(v.get("LONG")))
                    else:
                        row.update(rec=num(v.get("REC")), tgt=num(v.get("TGTS", v.get("TGT"))), yds=num(v.get("YDS")), td=num(v.get("TD")), lng=num(v.get("LONG")))
                    pl.setdefault(tm, {}).setdefault(cat["name"], []).append(row)
                continue
            if cat["name"] != "kicking":
                continue
            lab = cat.get("labels", [])
            for a in cat.get("athletes", []):
                v = dict(zip(lab, a.get("stats", [])))
                fg = (v.get("FG") or "0/0").split("/"); xp = (v.get("XP") or "0/0").split("/")
                kickers.append({"name": a["athlete"]["displayName"], "id": a["athlete"]["id"], "team": tm,
                                "fgm": num(fg[0]), "fga": num(fg[1]), "long": num(v.get("LONG")),
                                "xpm": num(xp[0]), "xpa": num(xp[1]), "pts": num(v.get("PTS"))})
    return ev_id, {"wk": wk, "home": side.get("home"), "away": side.get("away"), "q": q, "kickers": kickers, "pl": pl, "v": 2}


data = json.load(open(OUT)) if os.path.exists(OUT) else {"games": {}}
todo = []
for w in range(1, 19):
    evs = get(SB.format(w=w, s=SEASON)).get("events", [])
    done = [e for e in evs if e["competitions"][0]["status"]["type"].get("completed")]
    todo += [(e["id"], w) for e in done if e["id"] not in data["games"] or data["games"][e["id"]].get("v", 0) < 2]
    if evs and not done:
        break
with ThreadPoolExecutor(6) as ex:
    for ev_id, g in ex.map(lambda a: parse(*a), todo):
        data["games"][ev_id] = g
json.dump(data, open(OUT, "w"), separators=(",", ":"))
print(f"kicking: {len(todo)} new games, {len(data['games'])} stored")
