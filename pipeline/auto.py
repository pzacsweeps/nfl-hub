"""Decides what the scheduled GitHub Actions runs should do. All times are UK time (Europe/London).

    python3 pipeline/auto.py stats      -> is a finished week waiting to be added? (Tuesday mornings)
    python3 pipeline/auto.py injuries   -> which injury slot is due now, if any:
                                            thu      Thursday 22:00
                                            sunam    Sunday 09:00 (also saves the first Sunday kickoff)
                                            pregame  Sunday, 30 minutes before the first kickoff
    python3 pipeline/auto.py mark <slot> -> record that a slot ran today

Decisions go to $GITHUB_OUTPUT. AUTO_NOW=2026-11-22T08:55:00Z overrides the clock for testing.
"""
import json, os, sys, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "auto_state.json")
LON = ZoneInfo("Europe/London")
SEASON = int(os.environ.get("NFL_SEASON", "2026"))
SB = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"


def now():
    o = os.environ.get("AUTO_NOW")
    return datetime.strptime(o, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if o else datetime.now(timezone.utc)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (nfl-hub)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def emit(**kv):
    print(" ".join(f"{k}={v}" for k, v in kv.items()))
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            for k, v in kv.items():
                f.write(f"{k}={str(v).lower() if isinstance(v, bool) else v}\n")


def state():
    return json.load(open(STATE)) if os.path.exists(STATE) else {}


def save(st):
    json.dump(st, open(STATE, "w"), indent=1, sort_keys=True)


def saved_week():
    return max(int(f[7:-5]) for f in os.listdir(os.path.join(HERE, "weeks")) if f.startswith("supp_wk"))


def first_sunday_kickoff(t):
    """Earliest kickoff today (UK date) from ESPN's current-week scoreboard."""
    sb = get(SB)
    today = t.astimezone(LON).date()
    ks = sorted(datetime.strptime(e["date"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
                for e in sb.get("events", []))
    ks = [k for k in ks if k.astimezone(LON).date() == today]
    return ks[0] if ks else None


def main():
    cmd = sys.argv[1]
    t = now(); lt = t.astimezone(LON); st = state()
    if cmd == "mark":
        for sl in sys.argv[2].split(","):     # one pull can cover two slots, e.g. "pregame,eve"
            st.setdefault("done", {})[sl] = lt.date().isoformat()
            st.setdefault("lastRun", {})[sl] = t.strftime("%Y-%m-%dT%H:%M:%SZ")
        save(st); print("marked", sys.argv[2]); return

    if cmd == "stats":
        nxt = saved_week() + 1
        if nxt > 18:
            emit(due=False, week=0); return
        sb = get(f"{SB}?seasontype=2&week={nxt}&dates={SEASON}")
        evs = sb.get("events", [])
        done = [e for e in evs if e["status"]["type"].get("completed")]
        due = bool(evs) and len(done) == len(evs)
        print(f"week {nxt}: {len(done)}/{len(evs)} games final")
        emit(due=due, week=nxt); return

    if cmd == "injuries":
        done = st.get("done", {})
        today = lt.date().isoformat()
        wd, hm = lt.weekday(), lt.hour * 60 + lt.minute      # Mon=0 ... Sun=6
        slot, label = None, ""
        if wd == 3 and 21 * 60 + 45 <= hm < 23 * 60 + 30 and done.get("thu") != today:
            slot, label = "thu", "Thursday evening report"
        elif wd == 6:
            # GitHub runs scheduled checks late and sometimes skips them, so the windows are wide:
            # Sunday morning = any check from 08:30 UK until the pre-game window opens;
            # pre-game = any check in the 100 min before the first kickoff, again if the last pull is 30+ min old.
            sd = st.get("sunday", {})
            if sd.get("date") != today:
                try:
                    k = first_sunday_kickoff(t)
                    sd = {"date": today, "firstKick": k.strftime("%Y-%m-%dT%H:%M:%SZ") if k else None}
                    st["sunday"] = sd; save(st)
                except Exception as e:
                    print("could not read kickoff times:", e)
            k = datetime.strptime(sd["firstKick"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if sd.get("firstKick") else None
            pre_open = k - timedelta(minutes=100) if k else None
            last = st.get("lastRun", {}).get("pregame")
            last = datetime.strptime(last, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if last else None
            if k and pre_open <= t < k:
                if last and last.astimezone(LON).date().isoformat() == today and t - last < timedelta(minutes=30):
                    print(f"pre-game pulled at {last.astimezone(LON):%H:%M} UK, recent enough")
                else:
                    slot, label = "pregame", f"pre-game, first kickoff {k.astimezone(LON):%H:%M}"
            elif hm >= 8 * 60 + 30 and (not k or t < pre_open) and done.get("sunam") != today:
                slot, label = "sunam", "Sunday morning"
            elif k and t < pre_open:
                print(f"pre-game not due yet (first kickoff {k.astimezone(LON):%H:%M} UK)")
            elif k:
                print(f"first kickoff {k.astimezone(LON):%H:%M} UK has passed")
        emit(due=bool(slot), slot=slot or "none", label=label.replace(" ", "_")); return

    if cmd == "tick":
        # Called every 15 min by an outside scheduler (cron-job.org). Decides everything (UK time):
        #   stats    Tue/Wed from 07:00, once the next week's games are all final
        #   thu      Thursday 21:45-23:30
        #   sunam    Sunday morning from 08:30, before the first pre-game window
        #   pregame  5-40 min before EVERY distinct kickoff time (TNF, Sunday slates, SNF, MNF, Saturdays)
        #   eve      20:00-21:30 on game days
        done = st.get("done", {})
        today = lt.date().isoformat()
        wd, hm = lt.weekday(), lt.hour * 60 + lt.minute
        why = []
        stats, week = False, 0
        if wd in (1, 2) and hm >= 7 * 60 and done.get("stats") not in (today, (lt.date() - timedelta(days=1)).isoformat()):
            try:
                nxt = saved_week() + 1
                if nxt <= 18:
                    evs = get(f"{SB}?seasontype=2&week={nxt}&dates={SEASON}").get("events", [])
                    fin = sum(1 for e in evs if e["status"]["type"].get("completed"))
                    stats, week = bool(evs) and fin == len(evs), nxt
                    why.append(f"week {nxt}: {fin}/{len(evs)} final")
            except Exception as e:
                print("stats check failed:", e)
        try:
            kicks = sorted({datetime.strptime(e["date"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
                            for e in get(SB).get("events", [])})
        except Exception as e:
            print("could not read kickoff times:", e); kicks = []
        kicks = [k for k in kicks if k > t - timedelta(hours=1)]
        last = st.get("lastRun", {}).get("pregame")
        last = datetime.strptime(last, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if last else None
        slot, label = None, ""
        for k in kicks:
            if k - timedelta(minutes=40) <= t < k - timedelta(minutes=5):
                if not last or last < k - timedelta(minutes=45):
                    slot, label = "pregame", f"pre-game, {k.astimezone(LON):%a %H:%M} kickoff"
                else:
                    why.append(f"{k.astimezone(LON):%H:%M} kickoff already covered")
                break
        if not slot and wd == 3 and 21 * 60 + 45 <= hm < 23 * 60 + 30 and done.get("thu") != today:
            slot, label = "thu", "Thursday evening report"
        if not slot and wd == 6 and hm >= 8 * 60 + 30 and done.get("sunam") != today:
            first = next((k for k in kicks if k.astimezone(LON).date() == lt.date()), None)
            if not first or t < first - timedelta(minutes=40):
                slot, label = "sunam", "Sunday morning"
        # evening pull on game days (a kickoff today, or overnight before 06:00): 20:00-21:30 UK, once
        eve_end = datetime.combine(lt.date() + timedelta(days=1), datetime.min.time(), LON) + timedelta(hours=6)
        gameday = any(k.astimezone(LON).date() == lt.date() or t <= k < eve_end for k in kicks)
        if gameday and 20 * 60 <= hm < 21 * 60 + 30 and done.get("eve") != today:
            slot = "eve" if not slot else slot + ",eve"
            label = (label + " + " if label else "") + "evening report (20:00)"
        if slot:
            why.append(label)
        # results: from 07:00 UK, when a game that kicked off 4+ hours ago has no final score yet
        # (retry at most every 3 h), and at least every 3 days to pick up kickoff-time changes
        results = False
        if hm >= 7 * 60:
            try:
                R = json.load(open(os.path.join(HERE, "results.json")))["weeks"]
                pending = [r for v in R.values() for r in v if not r["final"]
                           and datetime.strptime(r["kick"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc) < t - timedelta(hours=4)]
            except Exception:
                pending = [None]
            lr = st.get("lastRun", {}).get("results")
            lr = datetime.strptime(lr, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if lr else None
            if pending and (not lr or t - lr > timedelta(hours=3)):
                results = True; why.append(f"results: {len(pending)} game(s) waiting for a final score")
            elif not lr or t - lr > timedelta(days=3):
                results = True; why.append("results: refresh kickoff times")
        emit(results=results)
        nxt = next((k for k in kicks if k > t), None)
        print(" | ".join(why) or "nothing due", f"(next kickoff {nxt.astimezone(LON):%a %H:%M} UK)" if nxt else "")
        emit(stats=stats, week=week, injuries=bool(slot), slot=slot or "none", label=label.replace(" ", "_")); return

    sys.exit(f"unknown command {cmd}")


if __name__ == "__main__":
    main()
