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
# bomb body, less explosive; queue item for a probe).
BOMB_WARHEAD = {"GBU-38": "MK82", "GBU-12": "MK82", "GBU-54": "MK82", "Mk-82": "MK82",
                "GBU-31": "MK84", "GBU-10": "MK84", "GBU-24": "MK84", "Mk-84": "MK84", "GBU-27": "MK84"}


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


def plan(needs, attackers, per_jet) -> list:
    """Which buildings a group's bombs go on, and how many each jet drops on each. `needs` = [(key, bombs needed)] in letter order; `attackers` = the jets
    that drop (group attack: every one of them drops the task's count on the same building); `per_jet` = the bombs each carries.
    The debrief counts buildings, so the cheapest buildings come first (a tie keeps letter order); each gets enough per jet for its need while the bombs
    last. What is left goes on the cheapest building still standing (partial damage), else on the last one planned.
    -> [(key, bombs per jet)] in letter order; every jet's bombs are planned (the counts add up to `per_jet`). [] when there is nothing to drop."""
    if attackers < 1 or per_jet < 1 or not needs:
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
    if left > 0 and given:
        last_index = max(given)
        given[last_index] += left
    out = []
    for index in sorted(given):
        out.append((needs[index][0], given[index]))
    return out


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
