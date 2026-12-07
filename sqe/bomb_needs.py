"""How many bombs each building of a supply site needs, and which buildings a flight's bombs cover (BOMBSPER, XO 2026-12-06: "indicate on the
kneeboard what would be optimal, 1 each tgt? Pairs?").

MEASURED on the server box, 2026-12-06 (probes CLUMP1 to CLUMP3, `.claude/test-runs/CLUMP1..3/REPORT.md`, AI JDAM releases, impacts 1 to 15 m from the aim):
* A direct hit takes a fixed amount of a building's life, the same on every building: about 294 for a 500 lb bomb (GBU-38) and about 1,447 for a
  2,000 lb bomb (GBU-31). Seen: Warehouse 400 -> 106, Workshop A 1600 -> 1306 (GBU-38); Workshop A 1600 -> 153, ammo bunker 1500 -> 53 (GBU-31).
* Hits add up: the predicted number destroyed 10 of 10 buildings (2 GBU-31 on workshops and ammo bunkers, 2 GBU-38 on warehouses and repair
  workshops, 4 GBU-38 on tech combines).
* A near miss does little to anything but the three soft tanks (life 5): a 2,000 lb bomb kills them out to about 45 m, a 500 lb one out to about 25 m.
So the bombs a building needs = its life / the damage of one hit, rounded up. These are direct hits: a dumb bomb that misses does not count.
"""
from __future__ import annotations

import re

# Each building's life at mission start, as DCS reports it (StaticObject:getLife(), CLUMP1 / CLUMP2 start lines). Keys are the pydcs static type ids
# SQE places on supply sites (raid_spawns.SUPPLY_BUILDINGS / SUPPLY_PLANTS).
STATIC_LIFE = {"Tank": 5, "Chemical tank A": 5, "Fuel tank": 5, "Hangar A": 50, "Boiler-house A": 150, "Tank 2": 200, "Tank 3": 200,
               "Warehouse": 400, "Repair workshop": 500, "Tech combine": 1000, ".Ammunition depot": 1500, "Workshop A": 1600}

# Life taken by one direct hit (CLUMP2, the same on every building; CLUMP3 confirmed they add up)
HIT_DAMAGE = {"MK82": 294, "MK84": 1447}

# Which warhead each bomb carries. Mk-82 class: 500 lb (GBU-38 JDAM, GBU-12 laser, Mk-82 dumb), measured with the GBU-38. Mk-84 class: 2,000 lb (GBU-31 JDAM,
# GBU-10 laser), measured with the GBU-31(V)1. GBU-27 (F-117A): a BLU-109 penetrator, NOT measured; counted as Mk-84 class (judgment call: the same 2,000 lb
# bomb body, less explosive). No probe needed: the F-117A only strikes SAM sites, EWRs and runways (`f117.objectives`), never a site with buildings.
BOMB_WARHEAD = {"GBU-38": "MK82", "GBU-12": "MK82", "GBU-54": "MK82", "Mk-82": "MK82",
                "GBU-31": "MK84", "GBU-10": "MK84", "GBU-24": "MK84", "Mk-84": "MK84", "GBU-27": "MK84"}


# TANKPAIR: one 2,000 lb bomb between two soft tanks (life 5) kills both when they stand up to this far apart. CLUMP2's soft-tank table, distances from the real
# impact: GBU-31 8 of 8 dead at 17-40 m, 7 of 9 at 43-49 m (the two left at life 0-1); GBU-38 1 of 8 at 30-40 m, so no pair for 500 lb bombs. JDAM impacts land 1 to 15 m
# off the aim (CLUMP1-3), so at the midpoint of tanks 70 m apart a bomb lands 20 to 50 m from each: about 9 kills in 10. 80 m (40 m each) is CLUMP2's limit.
PAIR_MAX_M = {"MK84": 80.0}
SOFT_LIFE_MAX = 5                    # the soft tanks' life (Tank, Chemical tank A, Fuel tank); everything else needs a direct hit (CLUMP1)


def pair_aims(spots, kinds, warhead) -> list:
    """TANKPAIR: the pair aims of a site for this warhead: [(i, j, x, y)], two soft tanks (indexes into `spots` / `kinds`) and the midpoint between them. Nearest pairs
    first (a tie keeps letter order), each tank in one pair at most. [] for a warhead with no pair distance (500 lb)."""
    limit = PAIR_MAX_M.get(warhead)
    if limit is None:
        return []
    soft = []
    for index, kind in enumerate(kinds):
        life = STATIC_LIFE.get(kind)
        if life is not None and life <= SOFT_LIFE_MAX:
            soft.append(index)
    candidates = []
    for position, first in enumerate(soft):
        for second in soft[position + 1:]:
            gap = ((spots[first][0] - spots[second][0]) ** 2 + (spots[first][1] - spots[second][1]) ** 2) ** 0.5
            if gap <= limit:
                candidates.append((gap, first, second))
    candidates.sort()
    used = set()
    pairs = []
    for _gap, first, second in candidates:
        if first in used or second in used:
            continue
        used.add(first)
        used.add(second)
        middle_x = (spots[first][0] + spots[second][0]) / 2.0
        middle_y = (spots[first][1] + spots[second][1]) / 2.0
        pairs.append((first, second, middle_x, middle_y))
    return pairs


def bomb_names(loadout) -> dict:
    """{bomb name: count} of a loadout ({pylon: {"CLSID": id}}), from pydcs's weapon names ("BRU-55 with 2 x GBU-38 ..." counts 2). Only the bombs in
    BOMB_WARHEAD; cluster bombs, missiles and pods are left out."""
    from dcs.weapons_data import weapon_ids
    counts = {}
    for value in (loadout or {}).values():
        clsid = value.get("CLSID", "")
        name = str((weapon_ids.get(clsid) or {}).get("name", ""))
        if not name:
            # the F-117A's bay stores have no pydcs table entry: their CLSID is the name ("GBU_27")
            name = str(clsid).replace("_", "-")
        found = re.search(r"(GBU-\d+|Mk-8\d)", name, re.I)
        if found is None:
            continue
        bomb = found.group(1).upper().replace("MK-", "Mk-")
        if bomb not in BOMB_WARHEAD:
            continue
        rack = re.search(r"(\d+)\s*x\s", name, re.I)
        count = 1
        if rack is not None:
            count = int(rack.group(1))
        counts[bomb] = counts.get(bomb, 0) + count
    return counts


def kit_bombs(loadout):
    """(warhead, bombs a jet carries of it, the card's name for them) of a loadout, e.g. ("MK82", 8, "GBU-38/12"); None when it has no bombs. A kit with
    both classes is counted by the class it carries more of (2,000 lb on a tie)."""
    counts = bomb_names(loadout)
    if not counts:
        return None
    by_warhead = {}
    for bomb, count in counts.items():
        warhead = BOMB_WARHEAD[bomb]
        by_warhead[warhead] = by_warhead.get(warhead, 0) + count
    warhead = "MK84"
    if by_warhead.get("MK82", 0) > by_warhead.get("MK84", 0):
        warhead = "MK82"
    # the bomb the jet carries most of first; on a tie the higher number first (the F/A-18C's 4 GBU-38 + 4 GBU-12 read "GBU-38/12")
    ranked = []
    for bomb, count in counts.items():
        if BOMB_WARHEAD[bomb] == warhead:
            ranked.append((count, int(bomb.split("-")[-1]), bomb))
    ranked.sort(reverse=True)
    names = []
    for _count, _number, bomb in ranked:
        names.append(bomb)
    label = names[0]
    # a second bomb of the same family is written by its number only: "GBU-38/12"
    for other in names[1:]:
        label = label + "/" + other.split("-")[-1]
    return warhead, by_warhead[warhead], label


def bombs_needed(type_id, warhead) -> int:
    """Direct hits that destroy a building of this static type with this warhead (at least 1). A type with no measured life counts 1."""
    life = STATIC_LIFE.get(type_id)
    damage = HIT_DAMAGE.get(warhead)
    if life is None or not damage:
        return 1
    hits = life // damage
    if life % damage:
        hits += 1
    return max(1, hits)


def plan(needs, attackers, per_jet, backups=()) -> list:
    """Which buildings a group's bombs go on, and how many each jet drops on each. `needs` = [(key, bombs needed)] in letter order; `attackers` = the jets
    that drop (group attack: every one of them drops the task's count on the same building); `per_jet` = the bombs each carries.
    The debrief counts buildings, so the cheapest buildings come first (a tie keeps letter order); each gets enough per jet for its need while the bombs
    last. What is left goes on the cheapest building still standing (partial damage), then on the `backups` ([(key, bombs needed)], BACKUPAIM: the
    person's own buildings, in case the person misses), each its need per jet while the bombs last; anything still left on the last one planned.
    -> [(key, bombs per jet)], the needs' rows in letter order, then the backup rows; every jet's bombs are planned (the counts add up to `per_jet`).
    [] when there is nothing to drop."""
    if attackers < 1 or per_jet < 1:
        return []
    if not needs and not backups:
        return []
    ranked = []
    for index, (_key, need) in enumerate(needs):
        ranked.append((need, index))
    ranked.sort()
    left = per_jet
    given = {}
    for need, index in ranked:
        each = need // attackers
        if need % attackers:
            each += 1
        if each <= left:
            given[index] = each
            left -= each
    if left > 0:
        for need, index in ranked:
            if index not in given:
                given[index] = left
                left = 0
                break
    # BACKUPAIM: the bombs no standing building needs go on the person's buildings, so a miss of the person's is covered
    backup_rows = []
    needed_keys = set()
    for key, _need in needs:
        needed_keys.add(key)
    for key, need in backups:
        if left <= 0:
            break
        if key in needed_keys:          # still standing after the person's bombs: already planned above
            continue
        each = need // attackers
        if need % attackers:
            each += 1
        if each > left:
            each = left
        backup_rows.append([key, each])
        left -= each
    if left > 0 and given:
        last_index = max(given)
        given[last_index] += left
        left = 0
    if left > 0 and backup_rows:
        backup_rows[-1][1] += left
    out = []
    for index in sorted(given):
        out.append((needs[index][0], given[index]))
    for key, each in backup_rows:
        out.append((key, each))
    return out


def site_lives(kinds) -> list:
    """FOURSHIP: each building's life at mission start, in the order given (a list of static type ids). A type with no measured life counts 1: any
    direct hit destroys it, as `bombs_needed` counts it."""
    lives = []
    for kind in kinds:
        life = STATIC_LIFE.get(kind)
        if life is None:
            life = 1
        lives.append(life)
    return lives


def needs_of_lives(lives, warhead) -> list:
    """FOURSHIP: [(index, direct hits still needed)] of each building still standing (life above 0), for this warhead."""
    damage = HIT_DAMAGE.get(warhead) or 1
    needs = []
    for index, life in enumerate(lives):
        if life <= 0:
            continue
        hits = life // damage
        if life % damage:
            hits += 1
        needs.append((index, max(1, hits)))
    return needs


def plan_needs(lives, warhead, pairs=()) -> list:
    """TANKPAIR: what a flight plans on: [(key, bombs needed)], the pair aims first (key len(lives) + the pair's number, need 1, while both its tanks stand), then
    every other building still standing (key = its index). `pairs` from `pair_aims`."""
    needs = []
    in_pair = set()
    for number, (first, second, _x, _y) in enumerate(pairs):
        if lives[first] > 0 and lives[second] > 0:
            needs.append((len(lives) + number, 1))
            in_pair.add(first)
            in_pair.add(second)
    for index, hits in needs_of_lives(lives, warhead):
        if index not in in_pair:
            needs.append((index, hits))
    return needs


def _after_drops(lives, rows, jets, warhead, pairs=()) -> list:
    """The lives left once `jets` jets each drop the planned bombs of `rows` ([(key, bombs per jet)]) as direct hits; a pair aim's key (len(lives) + number) kills both
    its tanks (TANKPAIR)."""
    damage = HIT_DAMAGE.get(warhead) or 1
    after = list(lives)
    for index, each in rows:
        if 0 <= index < len(after):
            after[index] -= each * jets * damage
            continue
        number = index - len(after)
        if 0 <= number < len(pairs) and each > 0:
            first, second, _x, _y = pairs[number]
            after[first] = min(after[first], 0)
            after[second] = min(after[second], 0)
    return after


def backup_needs(start_lives, indices, warhead) -> list:
    """BACKUPAIM: [(index, direct hits needed)] for the buildings `indices` (the person's own), from their life at mission start, in letter order."""
    damage = HIT_DAMAGE.get(warhead) or 1
    out = []
    for index in sorted(indices):
        life = start_lives[index]
        hits = life // damage
        if life % damage:
            hits += 1
        out.append((index, max(1, hits)))
    return out


def plan_element(lives, warhead, per_jet, attackers, person, spread=True, pairs=(), backups=()):
    """FOURSHIP (XO 2026-12-06: "For cases where there are too many targets to be destroyed by aiming at clumps make a four-ship"): one flight's share of a
    site, planned on what the flights before it leave standing. `lives` = each building's life still left (`site_lives`, less the earlier flights' hits);
    `attackers` = the jets that fly the group's bomb tasks (the person's AI wingmen in the person's own flight); `person` = the person drops his own bombs
    too, on what his wingmen leave; `spread` = False for a flight whose AI bombs all go on building A, the single task (not a JDAM jet).
    TANKPAIR: `pairs` (`pair_aims`, for this warhead) are planned as aims of their own: a row's key len(lives) + n is pair n.
    BACKUPAIM: `backups` (`backup_needs`) take the AI's bombs no standing building needs.
    -> (the AI's rows [(key, bombs per jet)], the person's rows [(key, bombs)], the lives left after both)."""
    ai_rows = []
    if attackers > 0 and spread:
        ai_rows = plan(plan_needs(lives, warhead, pairs), attackers, per_jet, backups)
    elif attackers > 0:
        ai_rows = [(0, per_jet)]
    after = _after_drops(lives, ai_rows, attackers, warhead, pairs)
    you_rows = []
    if person:
        you_rows = plan(plan_needs(after, warhead, pairs), 1, per_jet)
        after = _after_drops(after, you_rows, 1, warhead, pairs)
    return ai_rows, you_rows, after


def destroyed(lives) -> int:
    """FOURSHIP: how many buildings the plan destroys (life down to 0)."""
    count = 0
    for life in lives:
        if life <= 0:
            count += 1
    return count


def expend_steps(count) -> list:
    """A per-jet bomb count as DCS Expend quantities (DCS offers One, Two and Four, no Three): 3 = Two + One, 6 = Four + Two. Each step is its own
    Bombing task on the same building; DCS may fly a step as its own pass (not seen yet)."""
    steps = []
    while count >= 4:
        steps.append(4)
        count -= 4
    if count >= 2:
        steps.append(2)
        count -= 2
    if count == 1:
        steps.append(1)
    return steps
