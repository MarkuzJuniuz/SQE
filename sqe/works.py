"""Lutorin Works (S111, XO 2026-11-19): the special blue targets of a pack with a `works` block (Syria and the Caucasus, Levels 2 and 3), and another way the war ends there.

The story: a handful of plants make Lutorin's wares, the stabilizer that gives old Soviet arsenals new life. In Syria it is made from a crystal that only forms there and cannot be
shipped, and Damascus hosts the plants in return for his money and his arms; on the Black Sea (S253) it needs the sea's deep oxygen-free water, so the plants stand on the shore
with deep intakes, guarded by Moscow. The coalition's way to win without conquering everything is to destroy every works; red's is the one it already has (a blue defeat,
`ground.defeat_bases`).

How it works (everything numeric lives in the pack's `works` block, so a theatre tunes it with no code):
* The works are `DEPOT` assets with the id prefix `wks_` and the variant FACTORY (the road-net plants' look and double guard), registered at campaign start for the levels the pack names. The planner,
  the SEAD gating and the abstract resolution treat them as supply strikes with a priority bonus (`PLAN_BONUS`); a strike removes only `damage` of what it removes from a depot, so a works takes
  several good strikes. They count in red's Force Index (S131, XO 2026-11-20: a works is a depot red needs, the level's `supply_total` holds the whole count, works included) but not in the nightly supply repair (`ground.supply_repair`): a works is hunted until it is destroyed (no "down for planning" at 0.3 health) and mends only by its own rebuild.
* Rebuild teams (S144a): a level's `teams` (default 1; Syria L2 and L3: 2) destroyed works are rebuilt at the same time, each taking about `rebuild_days` (a level's value; the draw is 60 to 140 percent of it), back at full health;
  a team that finishes takes the next destroyed works in the pack's order. A damaged works does not mend. State: `ground["works"]["teams"]` = [{id, left}] (an older save's single `team` / `left` is read as one entry).
* Red's push: the works feed the war on the Hatay front. `edge` = 1 + the level's `push` x (works standing / works built) multiplies red's surge factor in `ground.resolve_day` (reinforcements, attack
  chance) and the raid rate (`raids`), so every works lost takes strength from the push, and none left leaves red at its plain strength.
* Win: every works destroyed at once is a VICTORY (`war.update_status`); a level's `hold_days` (S172, default 0) makes it every works destroyed and STAYING destroyed that many days (Lutorin's stockpile has to run out); the pack's `works_win` story beat tells it. Judgment calls, no public figure: every number in the block (tuned on the
  real sim, tools probe `works_probe.py`).
* Taken (S253, XO 2026-12-05): a works within WORKS_CITY_KM of a red field we take is destroyed for good (`take_near`, called by `ground.apply_red_fall`): its id goes into
  `ground["works"]["taken"]`, no team ever rebuilds it, even if red retakes the field, and it counts as down for the win.
"""
from __future__ import annotations
import math
import random
from .models import AssetKind, EnemyAsset

PREFIX = "wks_"
PLAN_BONUS = 30.0          # added to a works' strike score (war.ObjectivePlanner) on top of SUPPLY_FIRST_BONUS: the works come before ordinary supply strikes (judgment call; tuned by the probe)
STANDOFF_SAM = 0.3          # a Standoff Strike on a works counts only this share of the SAM sites around it in its odds (`war.WarSimulator.odds`): the weapon is released outside their rings (judgment call; tuned by the probe)
DEFAULT_DAMAGE = 0.67      # the share of a depot's damage a strike does to a works (the pack's `damage` overrides)
WORKS_CITY_KM = 10.0       # S253: a works this close to a red field we take is in our hands and is destroyed for good (judgment call: Adler is about 3 km from Sochi-Adler, Gelendzhik about 6 km from its field; Syria's works are all further from its march)


def is_works(a) -> bool:
    return str(getattr(a, "id", "")).startswith(PREFIX)


def _block():
    from . import theatres
    return theatres.active().get("works") or None


def params(state):
    """The pack's `works` block merged with this level's values, or None (no works here: Level 1, a pack without the block, a campaign made before the pack had it)."""
    b = _block()
    g = getattr(state, "ground", None) or {}
    if not b or not g.get("works"):
        return None
    lv = (b.get("levels") or {}).get(str(int(getattr(state, "level", 2))))
    if not lv:
        return None
    return {"label": b.get("label", "The Works"), "damage": float(lv.get("damage", b.get("damage", DEFAULT_DAMAGE))), "push": float(lv.get("push", 0.0)),
            "rebuild_days": float(lv.get("rebuild_days", 60.0)), "teams": max(1, int(lv.get("teams", 1))),
            "hold_days": max(0, int(lv.get("hold_days", 0)))}


def ids(state) -> list:
    return [i for i in ((getattr(state, "ground", None) or {}).get("works") or {}).get("ids", []) if i in state.assets]


def standing(state) -> int:
    return sum(1 for i in ids(state) if not state.assets[i].destroyed)


def build(st, th: dict, d, ap=None) -> list:
    """Register the pack's works for this level (scenario.new_campaign, after the sites are placed and the sea check ran; own sites, no random draw). -> the asset ids."""
    b = th.get("works")
    g = getattr(st, "ground", None)
    if not b or g is None or str((d.level)) not in (b.get("levels") or {}):
        return []
    from . import seacheck
    out = []
    for s in b["sites"]:
        x, y = float(s["x"]), float(s["y"])
        if not seacheck.site_ok(x, y):
            x, y = seacheck.snap_to_land(x, y)
        a = EnemyAsset(s["id"], s["name"], AssetKind.DEPOT, x, y, 1.0, int(s.get("value", 10)), [], None, "FACTORY", int(s.get("tier", 4)), "")
        st.assets[a.id] = a
        out.append(a.id)
    g["works"] = {"ids": out, "teams": [], "built": 0}
    return out


def edge(state, d=None) -> float:
    """Red's push multiplier from the works (1.0 with none standing, or where the pack has none)."""
    p = params(state)
    n = len(ids(state))
    if not p or not n:
        return 1.0
    return 1.0 + p["push"] * standing(state) / n


def damage_factor(state, a) -> float:
    """What a strike on this asset does compared with the same strike on a depot (1.0 for everything but a works)."""
    if not is_works(a):
        return 1.0
    p = params(state)
    return p["damage"] if p else DEFAULT_DAMAGE


def gone(state) -> bool:
    """Every works the campaign started with is destroyed (the coalition's win where the pack has them). S172: and, where the level has `hold_days`, they have STAYED destroyed that many days
    (Lutorin's stockpile has to run out: `rebuild` notes the day the last one fell in `ground["works"]["gone_since"]` and forgets it if one is rebuilt). 0 (the default) = at once, as before."""
    n = ids(state)
    p = params(state)
    if not n or p is None or standing(state) != 0:
        return False
    if p["hold_days"] <= 0:
        return True
    gone_since = ((getattr(state, "ground", None) or {}).get("works") or {}).get("gone_since")
    if gone_since is None:
        return False
    return int(state.day) - int(gone_since) >= p["hold_days"]


def _teams(w: dict) -> list:
    """The rebuild teams as [{id, left}] (S144a). A save from before it holds one team as `team` / `left`: read it as a one-entry list (and store it in the new form)."""
    if "teams" not in w:
        t, left = w.pop("team", None), w.pop("left", 0.0)
        w["teams"] = [{"id": t, "left": float(left or 0.0)}] if t else []
    return w["teams"]


def rebuild(state, rng: random.Random) -> list:
    """Overnight: up to `teams` rebuild teams each work on one destroyed works. -> war-log lines."""
    from . import story
    p = params(state)
    if not p:
        return []
    w = state.ground["works"]
    dead = [i for i in ids(state) if state.assets[i].destroyed]
    out = []
    for i in dead:                                                           # a works that fell since last night: one log line (the story beat tells the first)
        if i not in (w.get("seen") or []):
            out.append(f"{state.assets[i].name} is destroyed")
            if not w.get("lost"):
                out += story.beat(state, "works_down")
            w["lost"] = int(w.get("lost", 0)) + 1
    w["seen"] = list(dead)
    held = taken(state)                                                      # S253: a works in our hands is never rebuilt; a team on one is dropped
    teams = [t for t in _teams(w) if t["id"] in dead and t["id"] not in held][:p["teams"]]
    for i in dead:                                                           # a free team takes the first destroyed works nobody is on (pack order)
        if len(teams) >= p["teams"]:
            break
        if i in held:
            continue
        if i not in {t["id"] for t in teams}:
            teams.append({"id": i, "left": max(3.0, p["rebuild_days"] * rng.uniform(0.6, 1.4))})
    done = []
    for t in teams:
        t["left"] = float(t["left"]) - 1.0
        if t["left"] <= 0:
            done.append(t)
    w["teams"] = [t for t in teams if t not in done]
    for t in done:
        a = state.assets[t["id"]]
        a.health = 1.0
        w["built"] = int(w.get("built", 0)) + 1
        w["seen"] = [i for i in w["seen"] if i != a.id]
        out += [f"{a.name} is operational again"] + story.beat(state, "works_back")
    if standing(state) == 0:                                                 # S172: the night the last works is down starts the stockpile clock
        w.setdefault("gone_since", int(state.day))
    else:
        w.pop("gone_since", None)
    return out


def taken(state) -> list:
    """Ids of the works in our hands (S253): destroyed for good. A save without the key reads as an empty list."""
    w = (getattr(state, "ground", None) or {}).get("works") or {}
    return list(w.get("taken") or [])


def take_near(state, x: float, y: float) -> list:
    """S253 (XO 2026-12-05): a red field at (x, y) has fallen to us: every works within WORKS_CITY_KM is in our hands and destroyed for good. -> war-log lines."""
    if not params(state):
        return []
    w = state.ground["works"]
    held = w.setdefault("taken", [])
    lines = []
    for works_id in ids(state):
        asset = state.assets[works_id]
        distance_km = math.hypot(asset.x - x, asset.y - y) / 1000.0
        if distance_km > WORKS_CITY_KM or works_id in held:
            continue
        asset.health = 0.0
        held.append(works_id)
        # counted as lost now, so the overnight log does not report it again as a works destroyed
        seen = w.setdefault("seen", [])
        if works_id not in seen:
            seen.append(works_id)
            w["lost"] = int(w.get("lost", 0)) + 1
        lines.append(f"   {asset.name} is in our hands and will not work again")
    return lines


def summary(state):
    """(label, '3 of 5 Operational') for the Overview and the red assets list, or None where there are no works (S131)."""
    p = params(state)
    n = len(ids(state))
    if not p or not n:
        return None
    return p["label"], f"{standing(state)} of {n} Operational"


def rows(state) -> list:
    """(asset, health %, state word) per works in the pack's order, for the Overview and the red assets list; the word is blank for a works at full health (S131), "Taken" for one in our hands (S253)."""
    out = []
    w = (getattr(state, "ground", None) or {}).get("works") or {}
    on = {t["id"] for t in (_teams(w) if w else [])}
    held = taken(state)
    for i in ids(state):
        a = state.assets[i]
        word = ("Rebuilding" if i in on else "Destroyed") if a.destroyed else ("Damaged" if a.health < 1.0 - 1e-6 else "")
        if i in held:                                                        # S253: in our hands, never rebuilt
            word = "Taken"
        out.append((a, round(100 * a.health), word))
    return out


def line(state):
    """The Overview line in words (S80: no figures), or None where there are no works."""
    p = params(state)
    n = len(ids(state))
    if not p or not n:
        return None
    s = standing(state)
    word = ("all operational" if s == n else "most of them still operational" if s * 2 > n else "only a few still operational" if s > 0 else "all destroyed")
    if s == 0 and p["hold_days"] > 0:
        word += ", Lutorin's stockpile is running out"
    w = state.ground.get("works") or {}
    k = len(_teams(w)) if w and s < n else 0
    return f"{p['label']}: {word}" + (f", {'one' if k == 1 else 'two' if k == 2 else k} being rebuilt" if k else "")
