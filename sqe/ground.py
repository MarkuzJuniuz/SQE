"""The ground war: both sides hold strength in a row of sectors along the front, and the line between them moves.

The front axis (from the theatre pack: from_airport -> to_airport, optionally on to a second field) is cut into zones. Each zone holds a RED strength and a BLUE
strength (0-100 points). Where both are present the zone is contested and the fight happens there; where one side is alone, it holds the zone.
Everything is plain numbers in CampaignState.ground (JSON), so it saves with the campaign.

One rule set for both sides (only the numbers differ with difficulty):
  * each day, in every contested zone, strength x supply decides the fight. An attack (Red with a chance set by difficulty, Blue when it is clearly
    stronger) costs both sides more than a skirmish; a decisive win routs the loser, whose survivors fall back into the next zone behind;
  * reinforcements arrive at the zone in contact, scaled by that side's supply;
  * supply comes from the side's fuel and depot sites (Red: state.assets, Blue: state.blue_assets). A struck depot weakens every sector it feeds;
  * air power enters through the Red column of each zone, a real asset (armor_N): its health IS the zone's Red strength between days. A CAS flight
    that damages it takes strength off the zone; the daily fight then starts from the lower number;
  * if Red holds the zone next to one of our fields, that field falls (its defences go, its squadrons move to the nearest field with room, with losses). DEFEAT_BASES
    (three) fields fallen is a defeat.

v0.41.143 (Campaign Revamp Stage B1, "the push"): the line of sectors now runs from the red end of the campaign (Sochi on Levels 1 and 2, Krymsk on
Level 3) through every red base on the coast road to Senaki and Kutaisi. Each red base has a doorstep sector on our side of it; it FALLS when we hold
that sector and the enemy has nothing there, and can be retaken the same way. The next attack waits for a takeover clock (CLOCK_DAYS) after a fall.
Victory is by ground only: Sochi (Levels 1, 2) or Sochi AND Krymsk (Level 3), and on Levels 2 and 3 the enemy gets one last counter-force at the final
base. See `docs/CHANGES.md` v0.41.143 and the plan docs in the Project.

Pure planning and bookkeeping, no pydcs. Positions are DCS metres (x north, y east).
"""
from __future__ import annotations
import math
from .models import DOWN_HEALTH, AssetKind, EnemyAsset
from .words import strength_word
from . import fraction, story
from . import clock

NM = 1852.0
MIN_FORCE = 3.0               # below this a side has no organised force in the zone
MAX_FORCE = 100.0
SUPPLY_KINDS = (AssetKind.FUEL, AssetKind.DEPOT)


# S150: the sort keys this module uses (they were lambdas)
def _asset_id(asset):
    return asset.id


def fi_site(state, a) -> bool:
    """A site of red's Force Index stock: a supply site, plus (S131) the works of a campaign that counts them (`ground["sup_works"]`). Their nightly repair stays `is_supply` only."""
    if is_supply(a):
        return True
    return bool((getattr(state, "ground", None) or {}).get("sup_works")) and str(getattr(a, "id", "")).startswith("wks_")


def is_supply(a) -> bool:
    """A fuel farm or depot that counts for the Force Index. S111: the works of a theatre pack (`works.py`, `wks_` ids) are depot assets for the planner but not supply sites."""
    return a.kind in SUPPLY_KINDS and not a.id.startswith("wks_")
BREAK_RATIO = 0.30            # v0.41.145 (XO 2026-10-27, never hunt the last unit): a side whose force in a sector is under this share of the other's has lost the sector tonight (it withdraws); nobody has to be destroyed
AIR_EFFECT = 0.6              # share of a visible column's losses that its zone's strength takes (the column is only the lead element)
FRONT_CAP = 20.0               # S83: the most strength (points) a side loses in one sector from a scenery front battle in one mission, both sides alike (judgment call: tune after a flown test)
BLUE_LOSS = 40.0              # blue strength lost when the whole friendly task force at the JTAC is destroyed
SKIRMISH, ATTACK = 0.04, 0.14
DECISIVE, REPULSED = 1.8, 0.55
RETREAT_SHARE = 0.6           # what a routed force saves by falling back
FALL_LOSS = 0.3               # aircraft lost when a field falls and its squadrons leave
FALL_MOVE_NEAR_KM = 100       # v0.41.243: a squadron that changes field is out of the line for the time below (judgment call, XO: "1 to 2 days"; v0.41.337: 12 / 24 hours): the ground crews move too
FALL_MOVE_TURNS = (3, 6)      # S25: was (6, 12), the same 12 and 24 hours at 4-hour turns; v0.41.337 (XO 2026-11-09, plan OPEN 10): turns out of the line for a squadron that changes field: 12 hours to a near field, 24 hours to a far one (was FALL_MOVE_NIGHTS (1, 2))
TAKEN_STAGES = (("aaa", 1), ("hawk", 1), ("pat", 2))      # a field we take grows its air defence in this order, on these days after the fall: AAA and HAWK the first night, Patriot the second (XO 2026-12-05, judgment call). A game shortcut: a Patriot battery emplaces in about an hour once there, but the move takes days (from memory)
TAKEN_NEW_DAY = 3             # the day after the Patriots, a NEW squadron is formed at the taken field (`new_squadrons.py`; XO 2026-12-05, judgment call; Tallil 2003 took about two weeks to jets: from memory, unverified, so a game shortcut)
TAKEN_NEW_SQUADRONS = 1       # per taken field (judgment call: each is up to 18 more jets for blue; raise it if blue is thin at the front)
SHORT_DAYS = 7                # how long a day's unfilled-slot record is kept
SHORT_MAX = 600               # v0.41.338: at most this many entries are kept in all (6 turns a day each add their own, S25; judgment call, about a week of the old one-list-a-day)
def defeat_bases() -> int:
    """How many fallen airfields lose the campaign: the active pack's `front.defeat_bases` (S90 J5; Syria 1), else DEFEAT_BASES."""
    from . import theatres
    v = (theatres.active().get("front") or {}).get("defeat_bases")
    return DEFEAT_BASES if v is None else int(v)


DEFEAT_BASES = 3              # Phase 9a (XO 2026-11-10, campaign rules plan decision 25): the campaign is lost when this many of our airfields have fallen; a sunk carrier no longer counts
SUPPLY_FLOOR, SUPPLY_NONE = 0.35, 0.85
# v0.41.334 (XO 2026-11-06 / 11-09, campaign rules plan decision 18): ONE shared Force Index floor, 0.35, for both sides (it was 0.55 for red and BLUE_SUPPLY_FLOOR 0.35 for the coalition). History of the 0.35: v0.41.174 (XO 2026-10-28) 0.35 (was 0.30; with red CAS in, flying every 3rd day on L3 was a coin flip at 0.30; 6-seed L3 sims: 0.35 wins every 3rd day 6 of 6 and still loses idle 4 of 6; 0.40 barely punishes idle); v0.41.166 (XO 2026-10-27): the coalition's stock comes by sea, a long way, so once its depots and fuel are hit it recovers slowly. Judgment call, no public source. Level 1 red keeps L1_RED_SUPPLY_FLOOR.
RED_L1_FLOOR = 0.45        # v0.41.408 (S49, XO 2026-11-12): the absolute floor of red's Force Index on Level 1 of a new campaign (70% inner sites, 30% road sites; see supply; was 0.15 with 50 / 50 in the first S49 build, XO 2026-11-12: the insurgents are supplied by night, so red L1 is not trapped at the bottom). Judgment call. Blue is not resupplied across anything: its stock came by sea, and it has no road sites (road_sites_blue 0), only the fuel farms and depots it brought.
RED_L1_INNER_W = 0.70      # v0.41.408 (S49, XO 2026-11-12): weight of red L1's inner sites in its Force Index (judgment call)
SUPPLY_REPAIR_DAYS = 6.0     # v0.41.144 (XO 2026-10-24, judgment call): a supply site is fully repaired in this many days at 100% supply; slower when the owner's supply is low (35% = about 17 days); no repair on a day it is struck
SUPPLY_COLLAPSE_BANDS = (0.30, 0.12)   # S90: red's Force Index this far above a pack's `win_supply` line reads "distant", this far "approaching", less "close" (judgment calls, words only)
L1_RED_SUPPLY_FLOOR = 0.70    # v0.41.141 (XO 2026-10-27, Campaign Revamp): on Level 1 the insurgents are resupplied across the border by night, so their supply never drops below this however many depots die (judgment call; a toy-model run showed it does not change who wins). Levels 2 and 3 use the shared 0.35 floor (SUPPLY_FLOOR).


GROUND_V = 3                  # state.ground["v"]: 2 = the Campaign Revamp ground war (red bases fall); a campaign with v 1 cannot be loaded
CLOCK_DAYS = 3                # takeover clock: days after a base falls before our next attack: the push waits until the taken field is defended and its new squadron is in (TAKEN_NEW_DAY; XO 2026-12-05, judgment call)
REAR_FRAC = 0.7               # red strength in the sectors behind its first line, as a share of its first sector's start strength (judgment call)
BLUE_ATTACK_MIN = 30.0        # our force in a sector must be at least this before we attack (toy model "THR"; judgment call)
BLUE_ATTACK_RATIO = 0.9       # ...and not weaker than this share of the enemy's strength there (supply-weighted)
SURGE_GRACE_TURNS = 12        # S25: was 24 (the same 48 hours); v0.41.337 (XO 2026-11-09, plan OPEN 3; was SURGE_GRACE_DAYS 2): flyable turns your squadron can skip, with no sortie in between, before red's surge starts (judgment call). A stand-down turn (nothing flyable) does not count
TURNS_PER_DAY = clock.DAY_MIN // clock.TURN_MIN            # S25: derived (was a literal 12); the surge step (`red_surge`) is still per day: idle turns past the grace count 1/TURNS_PER_DAY of a day each
SURGE_CAP = 2.0               # ...and the most it adds (x2 at the top)
REAR_FLOOR = 15.0             # v0.41.155: a rear sector is not drained below this by the red feed (judgment call)
RED_CLOCK_DAYS = 3            # after we take a base the enemy's own attacks wait this long (its force needs 3 days to arrive; XO 2026-10-24 item 5)
AI_CAS = {1: 3, 2: 2, 3: 3}     # abstract daily blue air strikes on the sector facing us (judgment call: the toy model's AI CAS, 1-3 a day)
AI_CAS_P = 0.55
TEMPO_GROUND_GAIN = 2.0       # v0.41.147: the CAS tempo (up to +-0.20) counts this many times on the chance of one abstract AI strike (judgment call)
AI_CAS_CUT = 0.15
# v0.41.172 (XO 2026-10-28, "red needs CAS too, they have zerg numbers"): red's own abstract air strikes on the blue sector facing it. All judgment calls (no public
# source for Russian CAS-to-fighter ratios; mirrors blue's AI CAS above). Cover: a red wing with fighters within RED_CAS_COVER_KM counts as air cover; with none, the
# strike takes a fighter pair from the nearest wing (1 pair for the CAS pair, i.e. 1:2) if it has one; with neither it is "bare" and much likelier to fail.
RED_AI_CAS = {1: 0, 2: 1, 3: 1}          # strikes a day by level (L1: an old museum-piece air force, none)
RED_CAS_P = 0.30                         # base chance one succeeds (x red's surge); blue's own is 0.55
RED_CAS_CUT = 0.10                       # strength a sector loses to one successful red strike (blue's own AI_CAS_CUT is 0.15: red's air is the lesser arm; judgment call)
RED_CAS_BARE = 0.15                      # ...less this when there is no cover and no escort
RED_CAS_BLUE_SHARE = 0.5                 # half of blue's AIR tempo (up to +0.40) is taken off the chance (the player's air work protects the sector)
RED_CAS_COVER_KM = 150.0
RED_CAS_LOSS = 0.25                      # chance a strike costs red one attack jet
RED_CAS_ESCORT_LOSS = 0.15               # ...and an escorted strike one fighter (a fight with blue's patrols)
BLUE_CAS_LOSS = 0.10                     # S82: chance a blue air strike costs one jet of the squadron that flew it (judgment call: red's is 0.25, blue's cover is better)
RED_ATTACK_TYPES = ("Su_25", "Su_24M", "Su_17M4")      # v0.41.361 (Phase 10d) added the L3 Su-34; S106 (XO 2026-11-18) took it out again. S250: at Levels 1 and 2 the Su-24M; at Level 3 the strikers-first Su-30 squadrons fly it (`_red_attacker`)


def _red_attacker(squadron) -> bool:
    """S250: does this red squadron fly red's front-line strike? An attack type, or a strikers-first Su-30 squadron (the Level 3 jets that replaced the Su-24Ms)."""
    from .loadouts import STRIKE_FIRST
    return squadron.aircraft in RED_ATTACK_TYPES or squadron.role == STRIKE_FIRST


def _red_attack_jets(wing) -> int:
    """S250: the wing's serviceable jets that fly red's front-line strike (`_red_attacker`)."""
    total = 0
    for squadron in wing.sqns:
        if _red_attacker(squadron):
            total += squadron.available
    return total
COUNTER_DELAY_DAYS = 3        # the enemy's last counter-force arrives this many days after the final base falls
COUNTER_FORCED_DAYS = 6       # ...and attacks every day for this long
COUNTER_FRAC = {1: 0.0, 2: 0.35, 3: 0.60}      # counter-force strength as a share of a full 100-point sector (toy model; judgment call)


def active(state) -> bool:
    return bool(getattr(state, "ground", None))


# ---- layout ---------------------------------------------------------------------------------------------------------------------
def _lerp(a, b, f):
    return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f


def zone_centers(axis, leg_zones) -> list:
    """Evenly spaced zone centres: leg k of the axis is cut into leg_zones[k] equal zones."""
    out = []
    for k, n in enumerate(leg_zones):
        a, b = axis[k], axis[k + 1]
        for i in range(n):
            out.append(list(_lerp(a, b, (i + 0.5) / n)))
    return out


def _chain_for(th, level: int):
    """(nodes, legs, stage ids) for a level: the chain of the theatre pack cut at the level's last red target. Nodes run from the red end to the blue end;
    legs[k] is the number of sectors between node k and node k+1."""
    fr = th["front"]
    chain, legs = list(fr["chain"]), list(fr["leg_zones"])
    stages = list((fr.get("stages") or {}).get(str(level)) or [])
    k0 = 0
    if stages:
        k0 = next((k for k, n in enumerate(chain) if n.get("red") == stages[-1]), 0)
    return chain[k0:], legs[k0:], stages


def build(state, th, d, rng, ap) -> None:
    """New campaign: the sectors of the front, the Red column in each, and Blue's facilities. `ap(name)` -> a pydcs airport position."""
    from . import seacheck
    nodes, legs, stages = _chain_for(th, int(getattr(d, "level", 2)))
    pts = [ap(n["airport"]) for n in nodes]
    axis = [[p.x, p.y] for p in pts]
    centers = zone_centers(axis, legs)
    centers = [list(seacheck.snap_to_land(c[0], c[1])) for c in centers]
    n = len(centers)
    names = []
    for k, cnt in enumerate(legs):
        a_, b_ = nodes[k]["name"], nodes[k + 1]["name"]
        names += [f"{a_} - {b_}" if cnt == 1 else f"{a_} - {b_} {j + 1}/{cnt}" for j in range(cnt)]
    red0, blue0 = _initial(d, n, int(th["front"].get("rear_zones", 0) or 0))
    def off(k):
        return sum(legs[:k])
    rbases = [{"id": nd["red"], "name": nd["name"], "zone": off(k), "x": axis[k][0], "y": axis[k][1]} for k, nd in enumerate(nodes) if nd.get("red")]
    order = {sid: i for i, sid in enumerate(stages)}
    def take_order(r):
        return order.get(r["id"], 99)
    rbases.sort(key=take_order)                      # in the order we take them
    fall = {str(off(k) - 1): nd["blue"] for k, nd in enumerate(nodes) if nd.get("blue") and off(k) >= 1}
    fr = th["front"]
    state.ground = {"v": GROUND_V, "axis": axis, "legs": legs, "centers": centers, "names": names, "red": red0, "blue": blue0,
                    "fall": fall, "fallen": [], "line_km": 0.0,
                    "rbases": rbases, "stages": stages, "taken": [], "taken_day": {}, "clock": 0,
                    "victory_ids": list((fr.get("victory") or {}).get(str(d.level), [])), "counter_id": (fr.get("counter") or {}).get(str(d.level), ""),
                    "counter": None, "won": False}
    state.ground["line_km"] = line_km(state.ground)
    # the Red column of each sector
    for i, (cx, cy) in enumerate(centers):
        state.assets[f"armor_{i + 1}"] = EnemyAsset(f"armor_{i + 1}", f"Armor column {_col_letter(i)}", AssetKind.ARMOR, cx, cy, 1.0, 6 + min(i, 2), [], None, "ARMOR", 1)
    push(state)
    build_blue_assets(state, rng, ap)
    ensure_forward_garrisons(state)
    ensure_artillery(state)                              # S233d: red's guns behind each sector


def _col_letter(i: int) -> str:
    return chr(65 + i) if i < 26 else chr(65 + i // 26 - 1) + chr(65 + i % 26)


def _initial(d, n, tail: int = 0) -> tuple:
    """Strength per sector, red end first: the level's five start values sit at the blue end (the old front); the sectors behind them hold red's rear
    strength, REAR_FRAC of the first start value, and none of ours. `tail` (pack key `front.rear_zones`, Phase 9a: the Kutaisi - Kobuleti sector) is the number of
    sectors behind the old front: they start quiet, no red and the last blue value, so adding a base at the back does not move the front."""
    red_t = [float(x) for x in getattr(d, "ground_red", (70, 55, 15, 0, 0))]
    blue_t = [float(x) for x in getattr(d, "ground_blue", (0, 0, 60, 70, 50))]
    tail = max(0, min(tail, n - 1))
    m = n - tail
    rear = max(0, m - len(red_t))
    red = [REAR_FRAC * red_t[0]] * rear + red_t
    blue = [0.0] * rear + blue_t
    return red[-m:] + [0.0] * tail, blue[-m:] + [blue_t[-1]] * tail


def build_blue_assets(state, rng, ap=None) -> None:
    """Blue's supply sites: a fuel farm at every airfield and a forward depot behind the front. They can be struck (by Red raids, later) and repair daily."""
    from . import seacheck
    import hashlib
    ba = {}
    for b in state.bases.values():
        if b.kind.value != "AIRFIELD" or b.divert:                      # Phase 9a: a divert field has no supply sites or garrison
            continue
        ang = int(hashlib.md5(b.id.encode()).hexdigest()[:4], 16) % 360
        x, y = seacheck.snap_to_land(b.x + 2200 * math.cos(math.radians(ang)), b.y + 2200 * math.sin(math.radians(ang)))
        ba[f"bfuel_{b.id}"] = EnemyAsset(f"bfuel_{b.id}", f"{b.name.replace(' AB', '')} fuel farm", AssetKind.FUEL, x, y, 1.0, 5, [], None, "", 1)
        ba[f"bgar_{b.id}"] = _blue_garrison(b)
    g = state.ground
    if g:
        zi = min((int(k) for k in g.get("fall", {})), default=len(g["centers"]) - 1)         # the sector next to our first airfield (Senaki)
        c = g["centers"][zi]
        kn = next((k for k in range(len(g["legs"]) + 1) if sum(g["legs"][:k]) == zi + 1), min(1, len(g["axis"]) - 1))
        far = g["axis"][kn]
        x, y = seacheck.snap_to_land(*_lerp(c, far, 0.6))
        ba["bdepot_fwd"] = EnemyAsset("bdepot_fwd", "Forward supply depot", AssetKind.DEPOT, x, y, 1.0, 6, [], None, "", 1)
        x, y = seacheck.snap_to_land(*_lerp(g["centers"][-1], g["axis"][-1], 0.5))           # v0.41.144: a rear depot at the back of our line, well behind the forward one
        ba["bdepot_rear"] = EnemyAsset("bdepot_rear", "Rear supply depot", AssetKind.DEPOT, x, y, 1.0, 5, [], None, "", 1)
    state.blue_assets = ba
    if g is not None:
        set_supply_counts(state)
        g["sup_h"] = {a.id: 1.0 for a in list(state.assets.values()) + list(ba.values()) if a.kind in SUPPLY_KINDS}


def _blue_garrison(b) -> EnemyAsset:
    """A friendly dug-in garrison next to an airfield: the same record as the enemy's, so it follows the same rules (raids, repair, rebuild)."""
    from . import seacheck
    import hashlib
    ang = (int(hashlib.md5(b.id.encode()).hexdigest()[:4], 16) + 137) % 360
    x, y = seacheck.snap_to_land(b.x + 3200 * math.cos(math.radians(ang)), b.y + 3200 * math.sin(math.radians(ang)))
    return EnemyAsset(f"bgar_{b.id}", f"{b.name.replace(' AB', '')} garrison", AssetKind.ARMOR, x, y, 1.0, 5, [], None, "GARRISON", 1, b.id)


# v0.41.102: forward garrisons, one dug-in position per sector for each side (red `rfwd_N` in state.assets, blue `bfwd_N` in state.blue_assets), 
# a few km either side of the sector centre, red toward the enemy end of the axis (sector 1) and blue toward ours. Numbers are JUDGMENT CALLS inside the
# range open sources give (Dupuy Institute: a prepared defence is worth about x1.3 to over x3 depending on preparation and terrain; US planning ratios about
# 3:1 against a prepared defender, 2.5:1 against a hasty one; positional defence keeps at least two-thirds of the force forward in platoon / company
# strongpoints). Tune on XO's runs.
FWD_SPOT_REACH_M = 6000.0     # a forward garrison settles on a condensed ground spot at most this far from its planned position (judgment call)
FWD_OFFSET_M = 3000.0         # each garrison sits this far either side of the sector centre
FWD_EXTRA = 0.25              # defender factor added by a full-health garrison in the sector: DEFENDER 1.25 -> 1.5 (a standing garrison, still inside the sourced range)
FWD_SHARE = 0.15              # share of its side's sector strength lost when the garrison is destroyed (scaled by the health it lost)
FWD_REBUILD = 0.25            # daily chance (scaled by supply) that a lost forward garrison is re-established while its side still holds the sector


def fwd_id(side: str, i: int) -> str:
    return f"{'r' if side == 'red' else 'b'}fwd_{i + 1}"


def fwd_pos(g, i: int, side: str, state=None) -> tuple:
    from . import seacheck, sites
    c, n = g["centers"], len(g["centers"])
    cx, cy = c[i]
    a, b = c[max(i - 1, 0)], c[min(i + 1, n - 1)]
    vx, vy = a[0] - b[0], a[1] - b[1]                  # from the higher-numbered neighbour toward the lower one: toward the enemy
    L = math.hypot(vx, vy) or 1.0
    k = (1.0 if side == "red" else -1.0) * FWD_OFFSET_M / L
    x, y = seacheck.snap_to_land(cx + vx * k, cy + vy * k)
    sp = sites.free_spot(state, "ground", x, y, FWD_SPOT_REACH_M) if state is not None else None     # v0.41.199: a condensed site spot when there is one
    return sp if sp is not None else (x, y)


# S233d (XO 2026-11-27: "if there's constant artillery bombardment going on the opposing side will be pinned so a CAS job will be sent against those artillery units"):
# red's gun battery behind each sector is a real asset, `arty_N`, at ARTY_BACK_M behind the sector centre on red's side (the scenery battery's 10 km, `front_show.GUNS_BACK_M`).
# Its health is how much of red's fire the sector has: in the daily fight red's power there is multiplied by ARTY_FLOOR + (1 - ARTY_FLOOR) x health (judgment call: artillery causes
# most battlefield casualties, `queue/next.md` doctrine notes, medium firmness, but a sector's force is more than its guns: with its guns gone red fights at 80 %).
# A battery comes back by ARTY_REPAIR a day (judgment call: replaced in about four days). Only an engaged sector's guns are a job (war.py).
ARTY_BACK_M = 10000.0
ARTY_FLOOR = 0.8
ARTY_REPAIR = 0.25
ARTY_VALUE = 5


def arty_id(i: int) -> str:
    return f"arty_{i + 1}"


def ensure_artillery(state) -> bool:
    """S233d: every sector gets red's gun battery asset (new campaigns and older saves). Returns True when it added any."""
    from . import seacheck
    g = getattr(state, "ground", None)
    if not g or not g.get("centers"):
        return False
    added = False
    for i in range(n_zones(g)):
        aid = arty_id(i)
        if aid in state.assets:
            continue
        cx, cy = g["centers"][i]
        rx, ry = fwd_pos(g, i, "red", state)
        away = math.hypot(rx - cx, ry - cy)
        if away < 1.0:
            continue
        x = cx + (rx - cx) / away * ARTY_BACK_M
        y = cy + (ry - cy) / away * ARTY_BACK_M
        x, y = seacheck.snap_to_land(x, y)
        state.assets[aid] = EnemyAsset(aid, f"Artillery, {g['names'][i]}", AssetKind.ARTILLERY, x, y, 1.0, ARTY_VALUE, [], None, "ARTILLERY", 1)
        added = True
    return added


def artillery_factor(state, i: int) -> float:
    """S233d: the share of red's fighting power in sector i its guns leave it: 1.0 with the battery whole (or none known), ARTY_FLOOR with it gone."""
    a = state.assets.get(arty_id(i))
    if a is None:
        return 1.0
    health = max(0.0, min(1.0, a.health))
    return ARTY_FLOOR + (1.0 - ARTY_FLOOR) * health


def repair_artillery(state) -> None:
    """S233d: red's batteries come back ARTY_REPAIR a day."""
    g = getattr(state, "ground", None)
    if not g:
        return
    for i in range(n_zones(g)):
        a = state.assets.get(arty_id(i))
        if a is None:
            continue
        a.health = min(1.0, max(0.0, a.health) + ARTY_REPAIR)


def ensure_forward_garrisons(state) -> bool:
    """Every sector gets a dug-in garrison for each side (new campaigns and older saves). Returns True when it added any."""
    g = getattr(state, "ground", None)
    if not g or not g.get("centers") or not isinstance(getattr(state, "blue_assets", None), dict):
        return False
    added = False
    for i in range(n_zones(g)):
        for side, pool in (("red", state.assets), ("blue", state.blue_assets)):
            aid = fwd_id(side, i)
            if aid in pool:
                continue
            x, y = fwd_pos(g, i, side, state)
            nm = f"{'Enemy' if side == 'red' else 'Friendly'} forward position, {g['names'][i]}"
            pool[aid] = EnemyAsset(aid, nm, AssetKind.ARMOR, x, y, 1.0, 5, [], None, "GARRISON", 1)
            added = True
    if added:
        g.setdefault("fwd", {"r": [1.0] * n_zones(g), "b": [1.0] * n_zones(g)})
    return added


GARRISON_CAS_MAX_KM = 40     # v0.41.218 (XO 2026-10-30): a dug-in site garrison is a CAS job only this close to a sector centre (the coast road). Judgment call from a fresh L3 campaign: the coast garrisons sit 1 to 21 km from a centre, the ones north of the mountains (Maykop, Nalchik, Beslan, Mozdok) 91 to 259 km.


def near_front(state, x: float, y: float, km: float = GARRISON_CAS_MAX_KM) -> bool:
    """v0.41.218: is the point within `km` of one of the ground war's sector centres? True when the campaign has no sector chain (older saves)."""
    cs = (getattr(state, "ground", None) or {}).get("centers")
    if not cs:
        return True
    return min(math.hypot(x - c[0], y - c[1]) for c in cs) <= km * 1000


def sector_of(state, asset_id: str):
    """Sector index of a forward garrison ('rfwd_N' / 'bfwd_N'), or None."""
    if not active(state) or not (asset_id.startswith("rfwd_") or asset_id.startswith("bfwd_")):
        return None
    try:
        i = int(asset_id[5:]) - 1
    except ValueError:
        return None
    return i if 0 <= i < n_zones(state.ground) else None


def fwd_health(state, side: str, i: int) -> float:
    a = (state.assets if side == "red" else getattr(state, "blue_assets", {})).get(fwd_id(side, i))
    return 0.0 if a is None else max(0.0, a.health)


def ensure_blue_garrisons(state) -> bool:
    """An older campaign has no friendly garrisons: give every airfield one. Returns True when it added any."""
    if not isinstance(getattr(state, "blue_assets", None), dict):
        return False
    added = False
    for b in state.bases.values():
        if b.kind.value == "AIRFIELD" and not b.divert and f"bgar_{b.id}" not in state.blue_assets:
            state.blue_assets[f"bgar_{b.id}"] = _blue_garrison(b)
            added = True
    return added


def rebuild_blue(state, d, rng) -> list:
    """Overnight: a destroyed friendly supply site or garrison is replaced with a chance that follows friendly supply (the enemy's SAM sites rebuild the same way)."""
    out = []
    sup = supply(state, "blue")
    fallen = set((state.ground or {}).get("fallen", []))
    for a in sorted(state.blue_assets.values(), key=_asset_id):
        if a.health > 0.05 or (a.guards and a.guards in fallen):
            continue
        if rng.random() < d.blue_rebuild * sup:
            a.health = 0.4
            out.append(f"{a.name} was replaced")
    return out


def ensure(state) -> bool:
    """An old campaign (format 4) has no ground war: make one for its level without touching anything else. Returns True when it did."""
    if active(state):
        return False
    try:
        import random
        from . import theatres
        from .difficulty import get as get_difficulty
        th = theatres.use(state.theatre)
        clock.use(state.start_hour)
        if not th.get("front"):
            return False
        t = theatres.terrain()
        d = get_difficulty(state.level)
        def airport_position(n):
            return t.airports[n].position
        build(state, th, d, random.Random(state.campaign_id), airport_position)
        return True
    except Exception:
        state.ground = {}
        return False


# ---- reading the state ----------------------------------------------------------------------------------------------------------
def n_zones(g) -> int:
    return len(g["red"])


def zone_of(state, asset_id: str):
    """Zone index of a column asset 'armor_N', or None (no ground war, or a garrison / other asset)."""
    if not active(state) or not asset_id.startswith("armor_"):
        return None
    try:
        i = int(asset_id[6:]) - 1
    except ValueError:
        return None
    return i if 0 <= i < n_zones(state.ground) else None


def red_strength(state, i: int) -> float:
    a = state.assets.get(f"armor_{i + 1}")
    return a.health * MAX_FORCE if a is not None else state.ground["red"][i]


def blue_strength(state, i: int) -> float:
    return state.ground["blue"][i]


def info(state, i: int) -> dict:
    r, b = red_strength(state, i), blue_strength(state, i)
    n = n_zones(state.ground)
    contested = r >= MIN_FORCE and b >= MIN_FORCE
    broken = contested and r < BREAK_RATIO * b                                  # v0.41.145: red is already beaten here: it withdraws tonight, so no job is generated for it
    facing = r >= MIN_FORCE and b < MIN_FORCE and i + 1 < n and blue_strength(state, i + 1) >= MIN_FORCE and red_strength(state, i + 1) < MIN_FORCE and r >= BREAK_RATIO * blue_strength(state, i + 1)      # our force stands across the line from the enemy column
    return {"i": i, "name": state.ground["names"][i], "red": r, "blue": b, "contested": contested, "broken": broken, "engaged": (contested and not broken) or facing,
            "pressure": r / (r + b) if r + b > 0 else 0.0}


def blue_scale(state, asset_id: str) -> float:
    """How big the friendly task force at this column's JTAC is, against the 1.0 it always was: from the zone's Blue strength."""
    i = zone_of(state, asset_id)
    if i is None:
        i = sector_of(state, asset_id)                  # v0.41.102: a forward garrison is as big as its sector
    if i is None:
        return 1.0
    return max(0.5, min(1.5, blue_strength(state, i) / 50.0))


def pull(state) -> None:
    """Between days the Red column's health is the zone's Red strength (air power changes the column, the fight changes the zone)."""
    g = state.ground
    for i in range(n_zones(g)):
        a = state.assets.get(f"armor_{i + 1}")
        if a is not None:
            g["red"][i] = max(0.0, min(MAX_FORCE, a.health * MAX_FORCE))


def push(state) -> None:
    g = state.ground
    for i in range(n_zones(g)):
        a = state.assets.get(f"armor_{i + 1}")
        if a is not None:
            r = g["red"][i]
            a.health = 0.0 if r < MIN_FORCE else min(1.0, r / MAX_FORCE)


def set_supply_counts(state) -> None:
    """The Force Index bookkeeping of a NEW campaign: the supply sites each side starts with (sup_n), and, for red on Level 1, the split into inner sites (the fixed
    fuel / depot sites near the fields) and road sites (rsup_...) with the flag sup_grp. v0.41.408 (S49, XO 2026-11-12). Old saves have no flag: the old formula."""
    from .road_sites import ROAD_PREFIX
    g = state.ground
    if g is None:
        return
    ba = getattr(state, "blue_assets", None) or {}
    if g.get("works"):
        g["sup_works"] = True                                                   # S131 (XO 2026-11-20): the works are red supply sites of the Force Index (a campaign made before it has no flag: the old count)
    g["sup_n"] = {"red": sum(1 for a in state.assets.values() if fi_site(state, a)), "blue": sum(1 for a in ba.values() if is_supply(a))}
    if getattr(state, "level", 2) == 1:
        rs = [a for a in state.assets.values() if is_supply(a)]
        g["sup_n_road"] = sum(1 for a in rs if a.id.startswith(ROAD_PREFIX))
        g["sup_n_inner"] = len(rs) - g["sup_n_road"]
        g["sup_grp"] = True


def supply(state, side: str) -> float:
    """0.35 (no stock left, SUPPLY_FLOOR, the same for both sides) .. 1.0 (all of the side's sites at hand and intact). v0.41.144: the stock held (sum of the health of the supply sites a side holds)
    over the number it started with, so a captured site raises the captor's figure (up to 100%) and lowers the old owner's (to the floor at worst); a site's
    health is its stock and does not fade. A side that started with no sites runs at 0.85. Red on Level 1 of an old save never falls below L1_RED_SUPPLY_FLOOR (0.70).
    v0.41.408 (S49, XO 2026-11-12): red on Level 1 of a NEW campaign (ground["sup_grp"]) is RED_L1_INNER_W (70%) its inner sites' stock and the rest its road sites' stock (stock over the start count
    of each group; a captured site counts in the captor's group by its id), floor RED_L1_FLOOR (0.45), so hitting the inner depots really lowers it. Judgment call, XO."""
    pool = state.assets.values() if side == "red" else getattr(state, "blue_assets", {}).values()
    sites = [a for a in pool if (fi_site(state, a) if side == "red" else is_supply(a))]
    n = int(((state.ground or {}).get("sup_n") or {}).get(side, len(sites)))
    fl = SUPPLY_FLOOR
    g = state.ground or {}
    if side == "red" and g.get("sup_grp") and getattr(state, "level", 2) == 1:
        ni, nr = int(g.get("sup_n_inner") or 0), int(g.get("sup_n_road") or 0)
        from .road_sites import ROAD_PREFIX
        hi = sum(a.health for a in sites if not a.id.startswith(ROAD_PREFIX))
        hr = sum(a.health for a in sites if a.id.startswith(ROAD_PREFIX))
        parts = [(w, min(1.0, h / k)) for w, h, k in ((RED_L1_INNER_W, hi, ni), (1.0 - RED_L1_INNER_W, hr, nr)) if k > 0]
        v = max(RED_L1_FLOOR, sum(w * x for w, x in parts) / sum(w for w, _ in parts)) if parts else SUPPLY_NONE          # no road sites at all: the inner sites carry it whole
    else:
        v = SUPPLY_NONE if n <= 0 else fl + (1.0 - fl) * min(1.0, sum(a.health for a in sites) / n)
        v = max(v, L1_RED_SUPPLY_FLOOR) if (side == "red" and getattr(state, "level", 2) == 1 and not g.get("sup_grp")) else v
    from . import sams
    return v - sams.debt(state, side)               # v0.41.196: the cost of replacement SAM batteries lowers supply even below the floor


def supply_repair(state) -> list:
    """Overnight: each side's supply sites mend at supply / SUPPLY_REPAIR_DAYS of a full site a day (a destroyed one is back in 6 days at 100% supply,
    about 17 at the 35% floor), except a site that was struck since last night. Skip days count. The owner at the moment pays: a captured site mends at the
    captor's rate."""
    g = state.ground
    prev = g.setdefault("sup_h", {})
    out = []
    fell = set(g.get("road_fell") or [])                                      # S108: a depot the front's move destroyed for good is not rebuilt
    for side in ("red", "blue"):
        pool = state.assets if side == "red" else getattr(state, "blue_assets", {})
        rate = supply(state, side) / SUPPLY_REPAIR_DAYS
        for a in pool.values():
            if not is_supply(a) or a.id in fell:                      # S111: the works have their own rebuild (works.rebuild)
                continue
            before = prev.get(a.id, a.health)
            if a.health < before - 1e-6:                                    # struck today: no repair tonight
                pass
            elif a.health < 1.0:
                was_down = a.destroyed
                a.health = min(1.0, a.health + rate)
                if was_down and not a.destroyed and side == "blue":
                    out.append(f"{a.name} is working again")
            prev[a.id] = a.health
    return out


SUPPLY_ROUND_BLUE = 2         # v0.41.144 (XO 2026-10-24, "skip days run a supply-strike round"): background strikes a side tries on a day nobody flew (judgment call)
SUPPLY_ROUND_P = {"open": 0.50, "escorted": 0.20}      # chance one succeeds: site under no live SAM cover / only SA-2/3/6 (the escort has to deal with them); under an SA-11 / SA-10 belt none is tried
SUPPLY_ROUND_HIT = 0.35       # health a struck site loses


def supply_round(state, d, rng) -> list:
    """The background supply-strike round of a skip day: both sides' air still tries to bomb the other's depots and fuel. Blue picks among red's sites
    (not under a live SA-11 / SA-10), red among ours. A struck site is not repaired that night (supply_repair). Returns log lines."""
    from .war import covering_sams, ESCORTABLE
    lines = []
    g = state.ground
    if not g or not active(state):
        return lines

    def pick(pool, attempts, who, p_scale=1.0):
        sites = [a for a in pool if is_supply(a) and not a.destroyed]      # S111: the works are struck by planned packages only
        for _ in range(attempts):
            if not sites:
                return
            # S208: the best remaining target (value x health; equal ones: the seeded draw), not a lottery
            best = None
            for a in sites:
                cov = covering_sams(state, a) if who == "blue" else []
                if any(x.variant not in ESCORTABLE for x in cov):
                    continue
                score = (a.value * a.health, rng.random())
                if best is None or score > best[0]:
                    best = (score, a, SUPPLY_ROUND_P["escorted" if cov else "open"])
            if best is None:
                return
            _score, a, p = best
            if rng.random() < p * p_scale:
                a.health = max(0.0, a.health - SUPPLY_ROUND_HIT)
                lines.append(f"{'Our' if who == 'red' else 'Enemy'} {a.name} was hit in the background supply strikes ({strength_word(a.health)})")
    pick(list(state.assets.values()), SUPPLY_ROUND_BLUE, "blue")
    extra = fraction.whole_units(state, "red_supply_extra", state.turn, min(1.0, getattr(d, "raid_rate", 0.3)))      # S208: the extra strike comes round by the carried fraction
    pick(list(getattr(state, "blue_assets", {}).values()), int(getattr(d, "red_supply_strikes", 1)) + extra, "red")
    return lines


def _move_sites(state, ids, to_blue: bool) -> None:
    src, dst = (state.assets, state.blue_assets) if to_blue else (state.blue_assets, state.assets)
    for i in ids:
        a = src.pop(i, None)
        if a is not None:
            dst[i] = a


def capture_sites(state, base_id: str, ids) -> list:
    """The supply sites of a fallen base change sides with their stock (no fade). `ids` are the sites to move; remembered under the base so a retake moves them back."""
    g = state.ground
    red_base = base_id.startswith("ab_")
    ids = [i for i in ids if i in (state.assets if red_base else state.blue_assets)]
    if not ids:
        return []
    g.setdefault("capt", {})[base_id] = ids
    _move_sites(state, ids, to_blue=red_base)
    names = ", ".join((state.blue_assets if red_base else state.assets)[i].name for i in ids)
    return [f"   captured with their stock: {names}"]


def release_sites(state, base_id: str) -> list:
    g = state.ground
    ids = (g.get("capt") or {}).pop(base_id, [])
    red_base = base_id.startswith("ab_")
    ids = [i for i in ids if i in (state.blue_assets if red_base else state.assets)]
    if not ids:
        return []
    _move_sites(state, ids, to_blue=not red_base)
    return [f"   its supply sites are back under {'enemy' if red_base else 'friendly'} control"]


def _control(r: float, b: float) -> float:
    return (b - r) / (b + r) if b + r > 0 else 0.0


def _path(g) -> list:
    """Cumulative distance (m) along the line of zone centres."""
    c, out, t = g["centers"], [0.0], 0.0
    for i in range(1, len(c)):
        t += math.hypot(c[i][0] - c[i - 1][0], c[i][1] - c[i - 1][1])
        out.append(t)
    return out


def line_km(g, red=None, blue=None) -> float:
    """Where the line stands, in km along the line of zone centres (0 = at the first zone's centre; larger = Red has pushed further toward our side)."""
    red, blue = red or g["red"], blue or g["blue"]
    path, n = _path(g), len(red)
    ctl = [_control(red[i], blue[i]) for i in range(n)]
    for i in range(n):
        if ctl[i] > 0:
            if i == 0:
                return 0.0
            c0, c1 = ctl[i - 1], ctl[i]
            f = (-c0) / (c1 - c0) if c1 != c0 else 0.5
            return (path[i - 1] + (path[i] - path[i - 1]) * max(0.0, min(1.0, f))) / 1000.0
    return path[-1] / 1000.0


def line_xy(g) -> tuple:
    """DCS position of the line (on the line of zone centres)."""
    km, path, c = g.get("line_km", line_km(g)) * 1000.0, _path(g), g["centers"]
    for i in range(1, len(c)):
        if km <= path[i]:
            f = (km - path[i - 1]) / max(1.0, path[i] - path[i - 1])
            return tuple(_lerp(c[i - 1], c[i], max(0.0, min(1.0, f))))
    return tuple(c[-1])


def path_pos(g, x: float, y: float) -> tuple:
    """(km along the line of zone centres, km sideways from it) of a DCS point: the nearest point on the polyline. v0.41.258: road sites are judged by this."""
    c, path = g["centers"], _path(g)
    best = (1e18, 0.0)
    for i in range(1, len(c)):
        ax, ay = c[i - 1]; bx, by = c[i]
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / max(1.0, dx * dx + dy * dy)))
        d = math.hypot(x - (ax + t * dx), y - (ay + t * dy))
        if d < best[0]:
            best = (d, (path[i - 1] + t * (path[i] - path[i - 1])) / 1000.0)
    return best[1], best[0] / 1000.0


# ---- the daily fight ------------------------------------------------------------------------------------------------------------
def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def surge(state, d) -> float:
    """v0.41.155 (XO 2026-10-27, "red needs a chance to win if I do not fly"): 1.0 while your squadron flies; then it grows by the level's `red_surge` for every day beyond
    SURGE_GRACE_TURNS skipped flyable turns since the last flown sortie (`g["idle_turns"]`: Session.skip_turn adds one per flyable turn skipped, a flown sortie resets it; a turn with
    nothing for you to fly does not count), up to 1 + SURGE_CAP. It multiplies red's reinforcements, attack chance and raid rate."""
    from . import tempo
    step = float(getattr(d, "red_surge", 0.0))
    g = state.ground or {}
    if step <= 0 or not g or not tempo.edge_on(state):      # S144b: via tempo.edge_on (hidden and off); v0.41.160: Tactical Edge off: no surge, your flying makes no difference here
        return 1.0
    idle = (int(g.get("idle_turns", 0)) - SURGE_GRACE_TURNS) / TURNS_PER_DAY            # days' worth of idle past the grace
    return 1.0 + min(SURGE_CAP, max(0.0, idle) * step)


def _record_strike(state, rec: dict) -> None:
    """S82: remember a strike the day's fight sent, so the next mission over that sector shows the same jets (see MissionBuilder._spawn_front_air)."""
    state.ground.setdefault("air_today", []).append(rec)


def _blue_strike_squadron(state, i: int):
    """S82: the blue squadron that would fly a close-air-support pair on sector i: CAS-capable type, two or more serviceable jets, a field we still hold, not a
    guard squadron; the nearest to the sector. None when there is none (then blue has no strike that day)."""
    from .aircraft import AIRCRAFT
    from .models import Role
    cx, cy = state.ground["centers"][i]
    fallen = set(state.ground.get("fallen", []))
    best = None
    for q in state.squadrons.values():
        spec = AIRCRAFT.get(q.aircraft)
        if spec is None or Role.CAS not in spec.roles or getattr(q, "role", "") or q.available < 2 or q.base_id not in state.bases or q.base_id in fallen:
            continue
        b = state.bases[q.base_id]
        d_ = (b.x - cx) ** 2 + (b.y - cy) ** 2
        if best is None or d_ < best[0]:
            best = (d_, q)
    return best[1] if best else None


def _red_cas(state, d, rng, red, blue, n, sg) -> list:
    """v0.41.172: red's abstract close air support on the blue sector facing it (see RED_AI_CAS). Escort or cover as described there. -> log lines."""
    from . import redair, tempo
    from .loadouts import ENEMY_FIGHTERS, red_fighter
    out = []
    def face():
        return [i for i in range(n) if blue[i] >= MIN_FORCE and (red[i] >= MIN_FORCE or (i > 0 and red[i - 1] >= MIN_FORCE))]
    # blue sectors facing red
    if not face() or not getattr(state, "enemy_air", None):
        return out
    wings = [w for w in state.enemy_air if w.base_asset_id in state.assets]
    for _ in range(RED_AI_CAS.get(getattr(d, "level", 3), 0)):
        fc = face()
        if not fc:
            break
        i = min(fc)                                                     # the front-most blue sector facing red
        cx, cy = state.ground["centers"][i]
        def dist(w, cx=cx, cy=cy):
            return ((state.assets[w.base_asset_id].x - cx) ** 2 + (state.assets[w.base_asset_id].y - cy) ** 2) ** 0.5
        at = [w for w in sorted(wings, key=dist) if _red_attack_jets(w) >= 2 and redair.can(state, w.base_asset_id, 2)]
        if not at:
            continue
        w = at[0]
        redair.spend(state, w.base_asset_id, 2)
        cover = [x for x in wings if dist(x) <= RED_CAS_COVER_KM * 1000.0 and x.fighters_available() >= 2]
        esc = None
        if not cover:
            fw = [x for x in sorted(wings, key=dist) if x.fighters_available() >= 2 and redair.can(state, x.base_asset_id, 2, fighters=True)]      # v0.41.340: the escort must also be free of this turn's patrols and the reserve
            if fw:
                esc = fw[0]
                redair.spend(state, esc.base_asset_id, 2, fighters=True)
        p = RED_CAS_P * sg - RED_CAS_BLUE_SHARE * tempo.get(state, "AIR") - (RED_CAS_BARE if (not cover and esc is None) else 0.0)
        if rng.random() < min(0.95, max(0.05, p)):
            blue[i] = max(0.0, blue[i] * (1.0 - RED_CAS_CUT))
            out.append(f"   Red air strike on the friendly troops in {state.ground['names'][i]}" + (" (escorted)" if esc is not None else "") + f": friendly strength down to {blue[i]:.0f}")
        atype_ = next((q.aircraft for q in w.sqns if _red_attacker(q) and q.available > 0), None)
        efw_ = esc if esc is not None else (min(cover, key=dist) if cover else None)
        _record_strike(state, {"side": "red", "sector": i, "wing": w.base_asset_id, "type": atype_, "n": 2,
                               "esc": efw_.base_asset_id if efw_ is not None else None,
                               "esc_type": next((q.aircraft for q in efw_.sqns if red_fighter(q) and q.available > 0), None) if efw_ is not None else None})
        if rng.random() < RED_CAS_LOSS:
            w.lose(atype_, 1)
        if esc is not None and rng.random() < RED_CAS_ESCORT_LOSS:
            esc.lose(next((q.aircraft for q in esc.sqns if red_fighter(q) and q.available > 0), None), 1)
    return out


def push_factor(state, d) -> float:
    """Red's surge factor times the push the works add (S111, `works.edge`): what multiplies red's reinforcements, attack chance and raid rate."""
    from . import works
    return surge(state, d) * works.edge(state, d)


def red_attack_ratio(d, push: float) -> float:
    """S208 (XO 2026-11-25: no dice): red attacks a sector when its supplied strength is this many times blue's there. Derived from the old odds: red attacked with chance
    `red_attack` x push x (its strength / blue's), so the ratio at which that chance came to 0.5 is 0.5 / (`red_attack` x push). Levels 1, 2, 3 (red_attack 0.15, 0.45, 0.8, push 1):
    3.33, 1.11, 0.63; the works' push lowers it. Background, not the source of the figure: US Army planning ratios are about 3:1 for a deliberate attack and 2.5:1 for a hasty one
    (secondary sources: Dupuy Institute, https://dupuyinstitute.org/2018/05/30/dupuys-verities-the-power-of-defense/ ; current FM not checked). Judgment call."""
    return 0.5 / max(0.01, getattr(d, "red_attack", 0.3) * push)


def resolve_day(state, d, rng) -> list:
    """One day of ground fighting. Returns the overnight lines for the log."""
    g = state.ground
    pull(state)
    red, blue, n = g["red"], g["blue"], n_zones(g)
    sr, sb = supply(state, "red"), supply(state, "blue")
    sg = push_factor(state, d)
    g["air_today"] = []                                               # S82: the strikes of this day's fight, for the mission builder to show (see _record_strike)
    lines = _counter_arrives(state)
    forced = _forced_zone(state)
    fw = g.setdefault("fwd", {"r": [1.0] * n, "b": [1.0] * n})
    for key, side, force in (("r", "red", red), ("b", "blue", blue)):
        for i in range(n):
            h = fwd_health(state, side, i)
            drop = fw[key][i] - h
            if drop > 0.01 and force[i] > 0:                    # a garrison lost since yesterday takes its share of the sector's force with it
                force[i] = max(0.0, force[i] * (1.0 - FWD_SHARE * min(1.0, drop)))
            fw[key][i] = h
    for _ in range(AI_CAS.get(getattr(d, "level", 3), 2)):  # v0.41.143: blue's own air (the AI flights nobody flies) works the red sector that faces us
        facing = [i for i in range(n) if red[i] >= MIN_FORCE and (blue[i] >= MIN_FORCE or (i + 1 < n and blue[i + 1] >= MIN_FORCE))]
        from . import tempo
        if facing and rng.random() < min(0.95, max(0.05, AI_CAS_P + TEMPO_GROUND_GAIN * tempo.get(state, "CAS"))) * sb:         # v0.41.147: air tempo: the player's flown CAS results
            i = max(facing)
            sq_ = _blue_strike_squadron(state, i)                  # S82 (XO 2026-11-14): real numbers: a pair of serviceable CAS jets from a real squadron, or no strike
            if sq_ is None:
                continue
            red[i] = max(0.0, red[i] * (1.0 - AI_CAS_CUT))
            _record_strike(state, {"side": "blue", "sector": i, "sq": sq_.id, "type": sq_.aircraft, "n": 2})
            if rng.random() < BLUE_CAS_LOSS:
                sq_.available = max(0, sq_.available - 1)
    lines += _red_cas(state, d, rng, red, blue, n, sg)
    # who is in contact: a sector both sides hold, or (v0.41.143) two neighbouring sectors, red's on the enemy side, when neither is shared: an assault across the line
    pairs = [(i, i) for i in range(n) if red[i] >= MIN_FORCE and blue[i] >= MIN_FORCE]
    pairs += [(i, i + 1) for i in range(n - 1) if red[i] >= MIN_FORCE and blue[i + 1] >= MIN_FORCE and blue[i] < MIN_FORCE and red[i + 1] < MIN_FORCE]
    for ri, bi in pairs:
        R, B = red[ri], blue[bi]
        if R < MIN_FORCE or B < MIN_FORCE:                                              # an earlier fight today moved them
            continue
        quiet = ri != bi                                                                # across the line: nothing happens unless one side attacks
        guns = artillery_factor(state, ri)                                              # S233d: red's power here is what its guns leave it
        pR, pB = R * sr * guns, B * sb
        att = None
        if forced == ri and not quiet:                                                  # the enemy's last counter-force presses every day
            att = "red"
        elif state.day >= g.get("red_clock", 0) and pR >= red_attack_ratio(d, sg) * max(pB, 1.0):
            att = "red"
        elif state.day >= g.get("clock", 0) and B >= BLUE_ATTACK_MIN and pB >= BLUE_ATTACK_RATIO * pR:
            att = "blue"                                                                # v0.41.143: our force is ready (takeover clock over, enough strength)
        if quiet and not att:
            continue
        inten = ATTACK if att else SKIRMISH
        ur, ub = rng.uniform(0.8, 1.2), rng.uniform(0.8, 1.2)
        kr = 1.1 if att == "red" else 0.9 if att == "blue" else 1.0         # the attacker pays a little more
        kb = 1.1 if att == "blue" else 0.9 if att == "red" else 1.0
        red[ri] = max(0.0, R - min(R, inten * pB * kr * ur))
        blue[bi] = max(0.0, B - min(B, inten * pR * kb * ub))
        name = g["names"][ri]
        if att:
            a_is_red = att == "red"
            pa = (red[ri] * sr * guns) if a_is_red else (blue[bi] * sb)
            dh = fwd_health(state, "blue", bi) if a_is_red else fwd_health(state, "red", ri)       # a standing forward garrison strengthens the defence (v0.41.102)
            pd = (DEFENDER + FWD_EXTRA * dh) * ((blue[bi] * sb) if a_is_red else (red[ri] * sr * guns))
            if pa > DECISIVE * pd:
                if a_is_red:
                    _rout(g, bi, "blue"); _advance(g, ri, "red")
                else:
                    _rout(g, ri, "red"); _advance(g, bi, "blue")
                lines.append(f"{name}: {'Enemy' if a_is_red else 'Friendly'} forces attacked and broke the other side; the survivors fell back")
            elif pa < REPULSED * pd:
                if a_is_red:
                    red[ri] *= 0.85
                else:
                    blue[bi] *= 0.85
                lines.append(f"{name}: {'Enemy' if a_is_red else 'Friendly'} forces attacked and were thrown back")
            else:
                lines.append(f"{name}: {'Enemy' if a_is_red else 'Friendly'} forces attacked, heavy fighting (enemy {red[ri]:.0f}, friendly {blue[bi]:.0f})")
    for i in range(n):                                  # a remnant too small to hold ground withdraws: under MIN_FORCE, or (v0.41.145) under BREAK_RATIO of what faces it
        if red[i] > 0 and blue[i] >= MIN_FORCE and (red[i] < MIN_FORCE or red[i] < BREAK_RATIO * blue[i]):
            _fall_back(g, i, "red")
        if blue[i] > 0 and red[i] >= MIN_FORCE and (blue[i] < MIN_FORCE or blue[i] < BREAK_RATIO * red[i]):
            _fall_back(g, i, "blue")
    for i in range(n - 1):                              # across a quiet line: a red force under BREAK_RATIO of the Coalition force facing it gives up the sector
        if red[i] >= MIN_FORCE and blue[i] < MIN_FORCE and blue[i + 1] >= MIN_FORCE and red[i + 1] < MIN_FORCE and red[i] < BREAK_RATIO * blue[i + 1]:
            _fall_back(g, i, "red")
    for i in range(n):                                  # nobody holds this zone any more: whoever is next to it moves in (Red from the front side)
        if red[i] < MIN_FORCE and blue[i] < MIN_FORCE:
            if i > 0 and red[i - 1] >= MIN_FORCE and not (i + 1 < n and blue[i + 1] >= MIN_FORCE and rng.random() < 0.5):
                _advance(g, i - 1, "red")
            elif i + 1 < n and blue[i + 1] >= MIN_FORCE and state.day >= g.get("clock", 0):      # v0.41.143: not during the takeover clock
                _advance(g, i + 1, "blue")
    lines += _check_red_bases(state)                     # v0.41.143: a base is taken (or retaken) on the state of the sectors before the day's reinforcements arrive
    lines += taken_fields_step(state)                    # v0.41.244: the defences of the fields we hold go up stage by stage
    # reinforcements arrive at the zone in contact: Red's front-most zone, Blue's front-most (lowest-numbered) zone
    rz = max((i for i in range(n) if red[i] >= MIN_FORCE), default=None)
    bz = min((i for i in range(n) if blue[i] >= MIN_FORCE), default=n - 1)
    if rz is not None:                                   # red with no organised force anywhere gets none (its last counter-force is the only way back)
        red[rz] = min(MAX_FORCE, red[rz] + getattr(d, "red_reinf", 5.0) * sr * sg)
    blue[bz] = min(MAX_FORCE, blue[bz] + getattr(d, "blue_reinf", 5.0) * sb)
    feed = float(getattr(d, "red_rear_feed", 0.0))                       # v0.41.155 (red zerg): red's rear sectors move strength one sector toward the front each night
    if feed > 0 and rz is not None:
        for i in range(rz - 1, -1, -1):
            if red[i] >= REAR_FLOOR + 1.0:
                mv = min(red[i] - REAR_FLOOR, red[i] * feed * sr, MAX_FORCE - red[i + 1])
                if mv > 0:
                    red[i] -= mv
                    red[i + 1] += mv
    for i in range(n):                                   # a lost red forward garrison is re-established where red still holds the sector (blue's come back through rebuild_blue)
        a = state.assets.get(fwd_id("red", i))
        if a is not None and a.health <= 0.05 and red[i] >= MIN_FORCE and rng.random() < FWD_REBUILD * sr:
            a.health = 0.4
            fw["r"][i] = 0.4
            lines.append(f"{g['names'][i]}: Enemy forces dug in a new forward position")
    km0 = g.get("line_km", 0.0)
    g["line_km"] = line_km(g)
    if abs(g["line_km"] - km0) >= 1.0:
        from . import war_facts
        war_facts.front_moved(state, forward=g["line_km"] < km0)
        lines.append(f"The front line moved {abs(g['line_km'] - km0):.0f} km {'toward our airfields' if g['line_km'] > km0 else 'back toward the enemy'}")
    lines += check_falls(state)
    from . import road_sites
    lines += road_sites.flip(state)                      # v0.41.258: the road sites the front has passed change hands
    lines += _update_win(state)
    push(state)
    repair_artillery(state)                              # S233d: after tonight's fight, which the guns' health already shaped
    return lines


def _rout(g, i, loser: str) -> None:
    key, step = ("blue", 1) if loser == "blue" else ("red", -1)
    left = g[key][i]
    g[key][i] = 0.0
    j = i + step
    if 0 <= j < n_zones(g):
        g[key][j] = min(MAX_FORCE, g[key][j] + RETREAT_SHARE * left)


def _fall_back(g, i, side: str) -> None:
    _rout(g, i, side)


DEFENDER = 1.25              # ground and prepared positions favour whoever is attacked
ADVANCE_SHARE = 0.4           # the winner of a battle (or the side next to an empty zone) moves this share of its force forward


def _advance(g, i: int, winner: str) -> None:
    """The winning side pushes part of its force into the next zone toward the enemy, where the beaten force fell back to."""
    key, step = ("red", 1) if winner == "red" else ("blue", -1)
    j = i + step
    if 0 <= j < n_zones(g) and g[key][i] >= MIN_FORCE:
        move = ADVANCE_SHARE * g[key][i]
        g[key][i] -= move
        g[key][j] = min(MAX_FORCE, g[key][j] + move)


def check_falls(state) -> list:
    """A field falls while Red holds the zone next to it (and Blue has nothing there); it is retaken when Blue holds the zone again."""
    from . import war_facts
    g, lines = state.ground, []
    for k, bid in g.get("fall", {}).items():
        i = int(k)
        if i >= n_zones(g) or bid not in state.bases:
            continue
        held = g["red"][i] >= MIN_FORCE and (g["blue"][i] < MIN_FORCE or g["blue"][i] < BREAK_RATIO * g["red"][i])        # v0.41.155: a trickle of reinforcements under BREAK_RATIO of what faces it no longer saves a field
        if held and bid not in g["fallen"]:
            g["fallen"].append(bid)
            war_facts.field_changed(state, "base_lost", bid)
            lines += apply_fall(state, bid)
            lines += capture_sites(state, bid, [f"bfuel_{bid}"])
            lines += story.beat(state, "fallen_blue", base=state.bases[bid].name)
        elif not held and bid in g["fallen"] and g["blue"][i] >= MIN_FORCE:
            g["fallen"].remove(bid)
            war_facts.field_changed(state, "base_back", bid)
            release_sites(state, bid)
            home = return_squadrons(state, bid)
            lines.append(f"{state.bases[bid].name} is back in our hands, with its defences gone" + ("; its squadrons fly home" if home else "; the squadrons stay where they moved"))
            lines += home
            lines += story.beat(state, "back_blue", base=state.bases[bid].name)
    return lines


def _base_zone(g, rid: str):
    return next((rb["zone"] for rb in g.get("rbases", []) if rb["id"] == rid), None)


def _counter_arrives(state) -> list:
    """The enemy's last counter-force: it arrives COUNTER_DELAY_DAYS after the final base fell, in the sector in front of that base, and presses every
    day for COUNTER_FORCED_DAYS. If red has retaken the base by then, the try is spent."""
    g, c = state.ground, state.ground.get("counter")
    if not c or c.get("arrived"):
        return []
    if state.day < c["arrive"]:
        return []
    c["arrived"] = True
    cid = g.get("counter_id", "")
    i = _base_zone(g, cid)
    if cid not in g["taken"] or i is None:
        c["used"] = True
        return []
    g["red"][i] = min(MAX_FORCE, g["red"][i] + MAX_FORCE * c["frac"])
    c["until"] = state.day + COUNTER_FORCED_DAYS
    rb = next(r for r in g["rbases"] if r["id"] == cid)
    return [f"{rb['name']}: the enemy counter-force has arrived and is attacking"] + story.beat(state, "counter", base=rb["name"])


def _forced_zone(state):
    g, c = state.ground, state.ground.get("counter")
    if not c or not c.get("arrived") or c.get("resolved") or c.get("used") or state.day > c.get("until", -1):
        return None
    return _base_zone(g, g.get("counter_id", ""))


def taken_field_start(state, rid: str) -> list:
    """v0.41.244 (XO 2026-11-03, queue item h part 1, PR 1): a red field we take becomes a blue base with no defences yet (`taken_field_step` builds them) and no squadrons
    (a later PR). The base id is the field's id without the `ab_` (`sochi`); it is recorded in `ground["taken_fields"]`. Nothing happens for a field the level does not have."""
    from .models import Base, BaseKind
    from . import sams
    g = state.ground
    tf = g.setdefault("taken_fields", {})
    a = state.assets.get(rid)
    if a is None or rid in tf or not a.airport:
        return []
    bid = rid[3:] if rid.startswith("ab_") else rid
    if bid not in state.bases:
        state.bases[bid] = Base(bid, a.name, BaseKind.AIRFIELD, x=a.x, y=a.y, airport=a.airport, defense=0.0)
    tf[rid] = {"base": bid, "stage": 0}
    sams.ensure_blue_sams(state)                                       # three sites at health 0: nothing stands yet
    return [f"   {a.name} becomes one of our fields: its air defence goes up over the next days"]


def pending_fields(state) -> set:
    """Ids of the taken fields whose defences are still going up (stage below the last): the usual SAM orders and rebuilds leave them alone."""
    return {r["base"] for r in (state.ground or {}).get("taken_fields", {}).values() if r.get("stage", 0) < len(TAKEN_STAGES)}


def taken_fields_step(state) -> list:
    """Every night: a taken field gets its next defence stage when TAKEN_STAGES says so (low-level AAA, then HAWK, then Patriot, each to full health). A field
    we already hold with no record (a save from before v0.41.244) is registered here, and catches up on the stages its age allows."""
    from . import sams
    g = state.ground or {}
    lines = []
    for rid in list(g.get("taken", [])):
        if rid not in g.get("taken_fields", {}):
            lines += taken_field_start(state, rid)
    for rid, rec in sorted(g.get("taken_fields", {}).items()):
        b = state.bases.get(rec["base"])
        if b is None:
            continue
        age = state.day - g.get("taken_day", {}).get(rid, state.day)
        sites = sams.blue_sites(state, b)
        while rec["stage"] < len(TAKEN_STAGES) and age >= TAKEN_STAGES[rec["stage"]][1] and sites:
            key = TAKEN_STAGES[rec["stage"]][0]
            sites[key].health = 1.0
            if sites[key].lost_parts is not None:          # S216: the new battery goes up whole
                sites[key].lost_parts = {}
            sams._sync(state, b)
            lines.append(f"{b.name}: {sams.BLUE_SITES[key][0]} in place" + (" (the field's defences are complete)" if rec["stage"] == len(TAKEN_STAGES) - 1 else ""))
            rec["stage"] += 1
        if rec["stage"] >= len(TAKEN_STAGES) and age >= TAKEN_NEW_DAY and len(rec.get("new", [])) < TAKEN_NEW_SQUADRONS:
            from . import new_squadrons
            ln, sq = new_squadrons.form(state, b, _parking)
            if sq is not None:
                rec.setdefault("new", []).append(sq.id)
            lines += ln
    return lines


def _parking(airport: str, aircraft: str):
    """Free parking spots of the field for the jet's type, or None when it cannot be told (no terrain)."""
    try:
        from . import theatres
        from .aircraft import AIRCRAFT
        import dcs.planes as planes
        a = theatres.terrain().airports[airport]
        return len(a.free_parking_slots(getattr(planes, AIRCRAFT[aircraft].dcs_class)))
    except Exception:
        return None


def note_shortfall(state, short: list) -> None:
    """v0.41.247: the unfilled package slots of a plan, [(role, x, y)], kept for SHORT_DAYS days in `ground["short"]` as [day, role, x, y, turn]. Since v0.41.338 (Phase 4) every
    turn of the day plans on its own and keeps its own list (a replan of the SAME turn replaces that turn's entries, and only those); the list is capped at SHORT_MAX entries.
    `new_squadrons.need` reads them to pick the airframe of a taken field's new squadron. Nothing is recorded without a ground war."""
    g = state.ground
    if not g:
        return
    keep = [r for r in g.get("short", []) if state.day - r[0] < SHORT_DAYS and not (len(r) > 4 and r[4] == state.turn)]
    g["short"] = (keep + [[state.day, r, round(x), round(y), state.turn] for r, x, y in short][:300])[-SHORT_MAX:]


def taken_field_lose(state, rid: str) -> list:
    """The enemy retakes a field we had taken: its squadrons (a later PR will put some there) withdraw like any fallen base, then the base and its three sites
    are removed. It never entered `ground["fallen"]`, so it never counted toward the fallen-fields defeat rule (XO)."""
    g = state.ground
    rec = g.get("taken_fields", {}).pop(rid, None)
    if rec is None:
        return []
    bid = rec["base"]
    b = state.bases.get(bid)
    if b is None:
        return []
    lines = []
    here = [q for q in state.squadrons.values() if q.base_id == bid]
    if here:
        lines += apply_fall(state, bid)
        fallen = set(g.get("fallen", []))
        for q in here:                                                  # a squadron that came from a standing field of ours goes back there
            h = state.bases.get(q.home_id)
            if h is not None and h.id != bid and h.kind.value == "AIRFIELD" and h.id not in fallen and q.base_id != h.id:
                q.base_id = h.id
                lines.append(f"   {q.name} returns to {h.name}")
            if q.home_id and q.base_id == q.home_id:
                q.home_id = ""
    for k in ("pat", "hawk", "aaa"):
        state.blue_sams.pop(f"bsam_{bid}_{k}", None)
    state.bases.pop(bid, None)
    lines.append(f"{b.name} is lost to the enemy again; its defences are gone")
    return lines


def _takeover_days(state) -> int:
    """S172: the takeover clock after a base falls, for this campaign's level (`Difficulty.takeover_days`, default `CLOCK_DAYS` 3; a pack's `level_overrides` can shorten it for one level)."""
    from . import difficulty
    value = getattr(difficulty.get(int(getattr(state, "level", 2))), "takeover_days", CLOCK_DAYS)
    return max(1, int(value))


def _check_red_bases(state) -> list:
    """A red base falls while we hold the sector on our side of it and the enemy has nothing there; it is retaken when the enemy holds that sector again."""
    from . import war_facts
    g, lines = state.ground, []
    for rb in g.get("rbases", []):
        i, rid = rb["zone"], rb["id"]
        ours = g["blue"][i] >= MIN_FORCE and (g["red"][i] < MIN_FORCE or g["red"][i] < BREAK_RATIO * g["blue"][i])         # v0.41.155: the same no-hunt ratio on both sides
        theirs = g["red"][i] >= MIN_FORCE and (g["blue"][i] < MIN_FORCE or g["blue"][i] < BREAK_RATIO * g["red"][i])
        if rid not in g["taken"] and ours:
            g["taken"].append(rid)
            g["taken_day"][rid] = state.day
            war_facts.field_changed(state, "base_taken", rid)
            takeover_days = _takeover_days(state)
            g["clock"] = state.day + takeover_days
            g["red_clock"] = state.day + RED_CLOCK_DAYS
            lines.append(f"{rb['name'].upper()} HAS FALLEN: our forces hold it. The next push waits for the takeover ({takeover_days} day{'s' if takeover_days != 1 else ''})")
            lines += apply_red_fall(state, rb)
            lines += taken_field_start(state, rid)
            lines += story.beat(state, "fall_" + rid)
            c = g.get("counter")
            if rid == g.get("counter_id") and c is None:
                g["counter"] = {"arrive": state.day + COUNTER_DELAY_DAYS, "frac": COUNTER_FRAC.get(int(state.level), 0.0), "arrived": False}
            elif c is not None and c.get("used"):
                c["resolved"] = True                                        # the one try is spent: retaking the base ends it
        elif rid in g["taken"] and theirs:
            g["taken"].remove(rid)
            g["taken_day"].pop(rid, None)
            war_facts.field_changed(state, "base_retaken_by_enemy", rid)
            a = state.assets.get(rid)
            if a is not None:
                a.health = max(a.health, 0.5)
            release_sites(state, rid)
            lines += taken_field_lose(state, rid)
            c = g.get("counter")
            if c is not None and rid == g.get("counter_id"):
                c["used"] = True
            lines.append(f"{rb['name']} has been retaken by the enemy")
            lines += story.beat(state, "retake", base=rb["name"])
    return lines


def _update_win(state) -> list:
    """Victory is by ground only. A level with no counter-force wins when its victory bases are ours; with one, when the counter-force has been beaten."""
    g = state.ground
    if g.get("won") or not g.get("victory_ids"):
        return []
    if not all(x in g["taken"] for x in g["victory_ids"]):
        return []
    c = g.get("counter")
    if g.get("counter_id"):
        if c is None:
            return []
        if not c.get("resolved"):
            i = _base_zone(g, g["counter_id"])
            if c.get("arrived") and not c.get("used") and i is not None and g["red"][i] < MIN_FORCE and g["blue"][i] >= MIN_FORCE:
                c["resolved"] = True
            elif not c.get("resolved"):
                return []
    g["won"] = True
    return ["The last objective is ours and nothing is left to stop us"] + story.beat(state, "win")


def victory(state) -> bool:
    return bool(active(state) and state.ground.get("won"))


def supply_win_rule(state):
    """S90 (the Force Index win): the active pack's `win_supply` rule for this level, {"below": 0..1, "days": n}, or None (no such win: Level 1, or a pack without the rule; Syria and the Caucasus have it at Levels 2 and 3, S253)."""
    from . import theatres
    return (theatres.active().get("win_supply") or {}).get(str(getattr(state, "level", 2))) or None


def update_supply_win(state) -> list:
    """Nightly (`war.end_day`, AFTER the sites mended: the morning's Force Index is the one the Overview shows): where the pack has a `win_supply` rule for the level, red's Force Index at or below `below` on `days` consecutive day checks wins the war (`g["supply_won"]`, read by
    `war.update_status`); a day above it resets the count (`g["supply_low"]`, saved with the campaign). -> the war-log lines (the pack's `win` story beat comes with the win)."""
    g = state.ground
    r = supply_win_rule(state)
    if not g or not r or g.get("supply_won"):
        return []
    if supply(state, "red") <= float(r["below"]):
        g["supply_low"] = int(g.get("supply_low", 0)) + 1
    else:
        g["supply_low"] = 0
    if g["supply_low"] >= int(r["days"]):
        g["supply_won"] = True
        return ["The enemy's supply has collapsed: it cannot keep its forces in the field"] + story.beat(state, "win")
    return []


def supply_collapse_word(state):
    """How close red's supply is to the `win_supply` line, in a word (S80: no figures): distant / approaching / close / under way. None when the level has no such rule."""
    r = supply_win_rule(state)
    if r is None:
        return None
    if int((state.ground or {}).get("supply_low", 0)) > 0:
        return "under way"
    m = supply(state, "red") - float(r["below"])
    return "distant" if m >= SUPPLY_COLLAPSE_BANDS[0] else "approaching" if m >= SUPPLY_COLLAPSE_BANDS[1] else "close"


def supply_lose_rule(state):
    """S213 (XO 2026-11-26): the mirror of `supply_win_rule`: the active pack's `lose_supply` rule for this level, {"below": 0..1, "days": n}, or None (no such defeat)."""
    from . import theatres
    rules = theatres.active().get("lose_supply") or {}
    level = str(getattr(state, "level", 2))
    return rules.get(level) or None


def update_supply_loss(state) -> list:
    """Nightly (`war.end_day`, after the sites mended, like `update_supply_win`): the coalition's Force Index at or below `below` on `days` consecutive day checks loses the war
    (`g["supply_lost"]`, read by `war.update_status`); a day above it resets the count (`g["supply_low_blue"]`, saved with the campaign). -> the war-log lines."""
    g = state.ground
    rule = supply_lose_rule(state)
    if not g or not rule or g.get("supply_lost"):
        return []
    if supply(state, "blue") <= float(rule["below"]):
        g["supply_low_blue"] = int(g.get("supply_low_blue", 0)) + 1
    else:
        g["supply_low_blue"] = 0
    if g["supply_low_blue"] < int(rule["days"]):
        return []
    g["supply_lost"] = True
    lines = ["The coalition's supply has collapsed: Washington has lost its appetite for the war and the coalition is pulling out"]
    return lines + story.beat(state, "lose_supply")


def supply_loss_warning(state) -> str:
    """The Overview's line while the coalition's Force Index is at or below the `lose_supply` line, with the days counted. "" otherwise."""
    rule = supply_lose_rule(state)
    if rule is None or state.status != "ACTIVE":
        return ""
    if supply(state, "blue") > float(rule["below"]):
        return ""
    days = int(rule["days"])
    counted = int((state.ground or {}).get("supply_low_blue", 0))
    left = max(1, days - counted)
    line = round(100 * float(rule["below"]))
    if counted == 0:                                    # under the line today, no night counted yet
        return "Coalition Force Index at or under %d%%: %d days of it and the coalition pulls out" % (line, days)
    if left == 1:
        rest = "one more and the coalition pulls out"
    else:
        rest = "%d more and the coalition pulls out" % left
    return "Coalition Force Index at or under %d%% for %d of %d days: %s" % (line, counted, days, rest)


def apply_red_fall(state, rb) -> list:
    """A red base falls to us: the field and everything dug in round it go down for good, and its jets withdraw to the nearest standing red field
    (FALL_LOSS of them lost on the way), the way our own squadrons do when one of our fields falls. Its depots and fuel farms change sides with their
    stock (v0.41.144); command posts are left alone. Nothing happens to an asset the level does not have (Level 1 has no field at Gudauta)."""
    rid = rb["id"]
    key = rid[3:] if rid.startswith("ab_") else rid
    lines = []
    fa = state.assets.get(rid)
    if fa is not None:
        fa.health = 0.0
    for a in state.assets.values():
        if a.kind in (AssetKind.SAM, AssetKind.EWR) and (a.id.startswith(f"sam_{key}_") or a.id.startswith(f"ewr_{key}") or a.id.startswith(f"fsam_{key}")):
            a.health = 0.0
        elif a.kind == AssetKind.ARMOR and a.variant == "GARRISON" and a.id.startswith(f"gar_{key}_"):
            a.health = 0.0
    lines += capture_sites(state, rid, [a.id for a in state.assets.values() if a.kind in SUPPLY_KINDS and a.id.endswith("_" + key)])      # v0.41.144: depots and fuel change sides with their stock
    # S253: a works in the city we take is destroyed for good (measured from the field itself, or the base's point on the line where the level has no field there)
    from . import works
    if fa is not None:
        lines += works.take_near(state, fa.x, fa.y)
    else:
        lines += works.take_near(state, rb["x"], rb["y"])
    w = state.enemy_air_at(rid)
    if w is not None and w.sqns:
        dests = [x for x in state.enemy_air if x is not w and not state.assets[x.base_asset_id].destroyed]
        fx, fy = rb["x"], rb["y"]
        def wing_distance_squared(x):
            return (state.assets[x.base_asset_id].x - fx) ** 2 + (state.assets[x.base_asset_id].y - fy) ** 2
        dest = min(dests, key=wing_distance_squared) if dests else None
        total = sum(q.available + q.reserve for q in w.sqns)
        if dest is None:
            w.sqns.clear(); w.squadrons = 0
            lines.append(f"   the {total} enemy aircraft there are lost")
        else:
            lost = 0
            for q in list(w.sqns):
                k = int(round(q.available * FALL_LOSS))
                q.available = max(0, q.available - k); lost += k
                w.sqns.remove(q); dest.sqns.append(q)
                if q.available > 0 and q.reserve == 0 and q.aircraft != "Tu_22M3" and q.role != "escort":        # v0.41.243: red squadrons are out of the line while they move too (B1: not the bomber wing's own squadrons; per squadron, a bomber field is also a normal red wing in Syria)
                    q.reserve, q.available, q.rest_days = q.available, 0, 0
                    q.move_until = state.turn + (FALL_MOVE_TURNS[0] if math.hypot(state.assets[dest.base_asset_id].x - fx, state.assets[dest.base_asset_id].y - fy) / 1000.0 < FALL_MOVE_NEAR_KM else FALL_MOVE_TURNS[1])
            w.squadrons = len(w.sqns); dest.squadrons = len(dest.sqns)
            lines.append(f"   its squadrons withdraw to {state.assets[dest.base_asset_id].name}, {lost} aircraft lost")
    return lines


def apply_fall(state, bid: str) -> list:
    b = state.bases[bid]
    from . import sams
    sams.set_field(state, b, 0.0)
    others = [x for x in state.bases.values() if x.kind.value == "AIRFIELD" and not x.divert and x.id != bid and x.id not in state.ground["fallen"]]
    diverts = [x for x in state.bases.values() if x.kind.value == "AIRFIELD" and x.divert and x.id not in state.ground["fallen"]]
    lines = [f"{b.name} HAS FALLEN: the front reached it. Its defences are gone"]
    if not others and not diverts:
        return lines
    for sq in state.squadrons.values():
        if sq.base_id != bid:
            continue
        lost = int(round(sq.available * FALL_LOSS))
        sq.available = max(0, sq.available - lost)
        def field_distance_squared(x):
            return (x.x - b.x) ** 2 + (x.y - b.y) ** 2
        dest = (landing_field(state, b.x, b.y, sq, sq.available + sq.reserve, others, diverts)
                or min(others or diverts, key=field_distance_squared))       # the nearest standing field with room, a divert field only as the last resort (Phase 9b, XO 2026-11-10); none has room: the nearest (as before)
        sq.home_id = sq.home_id or bid                                      # v0.41.243: remembered, so it flies back when this field is retaken
        sq.base_id = dest.id
        lines.append(f"   {sq.name} withdraws to {dest.name}, {lost} aircraft lost" + _settle(state, sq, math.hypot(dest.x - b.x, dest.y - b.y)))
    return lines


def field_with_room(state, x: float, y: float, sq, jets: int, fields) -> object:
    """Phase 9a: the nearest of `fields` (airfield Bases; the caller leaves out fallen and divert fields) to (x, y) with parking for `jets` more jets of the squadron's type,
    counting every other squadron based there at its authorized strength (the rule `scenario._disperse_blue` uses), or None. A field whose parking cannot be told (no terrain)
    counts as having room."""
    held = {}
    for q in state.squadrons.values():
        if q is not sq:
            held[q.base_id] = held.get(q.base_id, 0) + q.authorized
    def distance_then_id(f):
        return (math.hypot(f.x - x, f.y - y), f.id)
    for f in sorted(fields, key=distance_then_id):
        cap = _parking(f.airport, sq.aircraft) if f.airport else None
        if cap is None or cap - held.get(f.id, 0) >= jets:
            return f
    return None


def landing_field(state, x: float, y: float, sq, jets: int, fields, diverts=()) -> object:
    """Phase 9b (XO 2026-11-10): where a displaced squadron lands: the nearest of `fields` (the standing non-divert fields) with room, and only when none has, the nearest standing DIVERT
    field with room ("last resort: they are tiny"; `diverts`), else None. `field_with_room` does the counting for each list."""
    return field_with_room(state, x, y, sq, jets, fields) or field_with_room(state, x, y, sq, jets, diverts)


def _settle(state, sq, dist_m: float) -> str:
    """v0.41.243: a squadron that has just changed field sits out FALL_MOVE_TURNS (12 or 24 hours by distance; v0.41.337, was 1 or 2 nights); its jets wait in `reserve` and
    `airwings.step_moves` brings them back at `move_until`. Not one already resting. Returns the log suffix."""
    if sq.available <= 0 or sq.reserve > 0:                              # (v0.41.246, XO: the player's squadron sits out its nights like any other)
        return ""
    n = FALL_MOVE_TURNS[0] if dist_m / 1000.0 < FALL_MOVE_NEAR_KM else FALL_MOVE_TURNS[1]
    sq.reserve, sq.available, sq.rest_days, sq.move_days, sq.move_until = sq.available, 0, 0, 0, state.turn + n
    hours = n * clock.TURN_MIN // 60
    return f"; back in the line in {hours} hours"


def return_squadrons(state, bid: str) -> list:
    """v0.41.243 (XO 2026-11-03): a retaken blue field gets its squadrons back (those first driven from it; `home_id`). They keep what they have after the
    withdrawal loss, and sit out the same move nights."""
    b, lines = state.bases[bid], []
    for sq in state.squadrons.values():
        if sq.home_id != bid:
            continue
        sq.home_id = ""
        if sq.base_id == bid:
            continue
        frm = state.bases[sq.base_id]
        sq.base_id = bid
        lines.append(f"   {sq.name} flies home to {b.name}" + _settle(state, sq, math.hypot(frm.x - b.x, frm.y - b.y)))
    return lines


def fallen_count(state) -> int:
    if not active(state):
        return 0
    return len(state.ground.get("fallen", []))          # Phase 9a (XO 2026-11-10): the sunk carrier no longer counts (it did from v0.41.257 to v0.41.351)


def repair_blue(state, d) -> None:
    for a in getattr(state, "blue_assets", {}).values():
        if a.kind in SUPPLY_KINDS:                                      # v0.41.144: supply sites mend on their own timer (supply_repair)
            continue
        if 0 < a.health < 1.0:
            a.health = min(1.0, a.health + d.asset_repair)


# ---- hooks from the debrief and the abstract resolution ----------------------------------------------------------------------
def column_health(state, a, before: float, frac: float) -> float:
    """New health of a Red column after a flown sortie. The visible column is the lead element: the zone takes AIR_EFFECT of its losses."""
    if zone_of(state, a.id) is None:
        return max(0.0, min(before, frac))
    return max(0.0, before - (before - min(before, frac)) * AIR_EFFECT)


def front_loss(state, i: int, dead: int, base_count: int):
    """S83 (XO 2026-11-14: it has to be fair): a blue company's losses in a front battle cost the sector's Blue strength the way a red column's cost its Red strength:
    AIR_EFFECT of the share lost, where base_count is the company's size at full strength (so each vehicle is worth 100 * AIR_EFFECT / base_count points), at most FRONT_CAP.
    Returns a log line, or None."""
    g = getattr(state, "ground", None)
    if not g or dead <= 0 or i is None or not 0 <= i < len(g.get("blue", [])):
        return None
    pts = min(FRONT_CAP, MAX_FORCE * AIR_EFFECT * dead / max(1, base_count), g["blue"][i])        # never more than the sector has
    g["blue"][i] = max(0.0, g["blue"][i] - pts)
    return f"{g['names'][i]}: friendly strength down {pts:.0f} to {g['blue'][i]:.0f}"


def front_loss_red(state, i: int, dead: int, base_count: int, already: float = 0.0):
    """S233b: red's second platoon in a front battle lost `dead` vehicles: the sector's Red strength (its column's health) drops by the rule of `front_loss`,
    and the column and the platoon share one FRONT_CAP for the sector (`already` = the points the column lost in passing this mission). Returns a log line, or None."""
    g = getattr(state, "ground", None)
    if not g or dead <= 0 or i is None or not 0 <= i < len(g.get("red", [])):
        return None
    a = state.assets.get(f"armor_{i + 1}")
    if a is None:
        return None
    room = max(0.0, FRONT_CAP - already)
    pts = min(room, MAX_FORCE * AIR_EFFECT * dead / max(1, base_count), a.health * MAX_FORCE)
    if pts <= 0:
        return None
    a.health = max(0.0, a.health - pts / MAX_FORCE)
    return f"{g['names'][i]}: enemy strength down {pts:.0f} to {a.health * MAX_FORCE:.0f}"


def blue_losses(state, asset_id: str, dead: int, total: int, base_count=None):
    """The friendly company at a column's JTAC took losses: the zone's Blue strength drops. Returns a log line or None (no ground war).
    S84: with `base_count` (the company's size at full strength) the loss is the same rule as a front battle's (front_loss: 100 * AIR_EFFECT of the share lost,
    never more than the sector has), with no FRONT_CAP because a CAS battle is the sector's decisive fight; without it (an older manifest) the flat BLUE_LOSS."""
    i = zone_of(state, asset_id)
    if i is None or total <= 0:
        return None
    g = state.ground
    if base_count:
        pts = min(MAX_FORCE * AIR_EFFECT * dead / max(1, int(base_count)), g["blue"][i])
    else:
        pts = BLUE_LOSS * dead / total
    g["blue"][i] = max(0.0, g["blue"][i] - pts)
    return f"{g['names'][i]}: friendly strength now {g['blue'][i]:.0f}"


def summary(state) -> list:
    """Lines for the GUI and the briefing: one per sector, then the line."""
    g = state.ground
    out = []
    for i in range(n_zones(g)):
        r, b = red_strength(state, i), blue_strength(state, i)
        tag = "contested" if (r >= MIN_FORCE and b >= MIN_FORCE) else ("enemy holds" if r >= MIN_FORCE else "friendly holds" if b >= MIN_FORCE else "empty")
        out.append(f"{g['names'][i]}: enemy {r:.0f} | friendly {b:.0f}  ({tag})")
    if g.get("fallen"):
        out.append("FALLEN: " + ", ".join(state.bases[x].name for x in g["fallen"] if x in state.bases))
    if g.get("rbases"):
        out.append("TAKEN: " + (", ".join(rb["name"] for rb in g["rbases"] if rb["id"] in g["taken"]) or "none yet"))
    return out
