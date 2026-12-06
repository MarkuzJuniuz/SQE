"""The best aim point for a cluster bomb on a vehicle target (VEHCLUMP, XO 2026-12-06: "Clumped vehicles only for missions where vehicles are the point";
Q1/1: the card and an F10 mark for the person, the AI keeps its own zone attack).

MEASURED on the server box (probes CLUMP1 / CLUMP2, `.claude/test-runs/CLUMP1..2/REPORT.md`): a CBU-87 kills soft vehicles (trucks, BMP / BTR) within about 30 m of where
its bomblets fall, and never a T-72. The AI's CBU-87s opened 80 to 400 m off their aim, so an aim point does little for the AI; for a person it says where to put the
pipper. CBU-97 (sensor-fuzed, made for armour) was NOT measured.
"""
from __future__ import annotations

import math

CBU_KILL_M = 30.0            # CLUMP2: the best CBU-87 killed 6 of 12 trucks and 2 of 12 BMPs, all within about 30 m of the kills' centre

# Main battle tanks: the cluster bomb does not kill them (CLUMP1-2: no T-72 died). Matched on the start of the DCS type id. Judgment call from DCS's unit list
# (its MBT class); every other ground vehicle counts as soft.
TANK_PREFIXES = ("T-55", "T-62", "T-64", "T-72", "T-80", "T-90", "M-1 ", "M1A", "M-60", "Leopard", "Challenger", "Chieftain", "Merkava", "Leclerc", "ZTZ", "Type 59")

CLUSTER_BOMBS = ("CBU-87", "CBU-97", "CBU-103", "CBU-99", "MK-20", "Mk-20", "ROCKEYE", "Rockeye")


def is_tank(type_id) -> bool:
    """True for a main battle tank (no cluster-bomb kill)."""
    text = str(type_id)
    for prefix in TANK_PREFIXES:
        if text.startswith(prefix):
            return True
    return False


def carries_cluster(loadout) -> bool:
    """True when a loadout ({pylon: {"CLSID": id}}) carries a cluster bomb, by pydcs's weapon name."""
    from dcs.weapons_data import weapon_ids
    for value in (loadout or {}).values():
        name = str((weapon_ids.get(value.get("CLSID", "")) or {}).get("name", ""))
        for bomb in CLUSTER_BOMBS:
            if bomb in name:
                return True
    return False


def best_aim(vehicles):
    """The point that covers the most soft vehicles within CBU_KILL_M. `vehicles` = [(type id, x, y)]. Candidates: each soft vehicle and the midpoint of each
    pair of soft vehicles; a tie goes to the one nearest the soft vehicles' middle. -> {"x", "y", "covers", "soft", "all"}, or None without a soft vehicle."""
    soft = []
    for type_id, x, y in vehicles:
        if not is_tank(type_id):
            soft.append((x, y))
    if not soft:
        return None
    middle_x = 0.0
    middle_y = 0.0
    for x, y in soft:
        middle_x += x
        middle_y += y
    middle_x = middle_x / len(soft)
    middle_y = middle_y / len(soft)
    candidates = list(soft)
    for position, first in enumerate(soft):
        for second in soft[position + 1:]:
            candidates.append(((first[0] + second[0]) / 2.0, (first[1] + second[1]) / 2.0))
    best = None
    for cx, cy in candidates:
        covers = 0
        for x, y in soft:
            if math.hypot(x - cx, y - cy) <= CBU_KILL_M:
                covers += 1
        gap = math.hypot(cx - middle_x, cy - middle_y)
        key = (-covers, gap)
        if best is None or key < best[0]:
            best = (key, cx, cy, covers)
    _key, best_x, best_y, covers = best
    return {"x": best_x, "y": best_y, "covers": covers, "soft": len(soft), "all": len(vehicles)}
