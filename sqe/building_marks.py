"""Lettered buildings on a supply strike (XO 2026-12-03: "make individual targets for flight members (including me) on Strike missions with multiple buildings").

Each building of the target site gets a letter: A is the building the TGT point aims at (`MissionBuilder._aim_at_a_building`), B, C, D... follow by
farthest-point spread (each next letter is the building farthest from the ones already lettered), so the first letters of a 2- or 4-ship flight are spread
over the site. The letters go on the F10 map as read-only blue marks ("Building A") and on kneeboard page 2 with their positions.

DCS has no radio call "attack the mark named Building B": the player designates a building with the pod and sends a wingman with
Engage > My Target. The marks and the card tell everyone which building is which. TGTLETTERS (XO 2026-12-05): the person's own route also gets one
target waypoint per letter, TGT A (the TGT point) then TGT B, TGT C..., all at the same TOT (`MissionBuilder._add_target_letters`); AI routes and tasks are unchanged."""
from __future__ import annotations

from .routes import dist

# Marks need an id unique among the mission's marks; SQE's other scripts place none, so a fixed base is enough
MARK_ID_BASE = 4700
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def lettered(spots, first_x, first_y) -> list:
    """[(letter, x, y)] for the buildings at `spots` (x north, y east). A is the building nearest (first_x, first_y), the TGT point;
    the rest by farthest-point spread. [] when the site has fewer than two buildings (the TGT point already is the one building)."""
    if len(spots) < 2:
        return []
    first_spot = None
    first_gap = None
    for spot in spots:
        gap = dist(spot[0], spot[1], first_x, first_y)
        if first_gap is None or gap < first_gap:
            first_spot = spot
            first_gap = gap
    chosen = [first_spot]
    rest = []
    for spot in spots:
        if spot is not first_spot:
            rest.append(spot)
    while rest:
        # the building whose nearest lettered building is farthest away
        farthest_spot = None
        farthest_gap = None
        for rest_spot in rest:
            nearest_chosen = None
            for chosen_spot in chosen:
                chosen_gap = dist(rest_spot[0], rest_spot[1], chosen_spot[0], chosen_spot[1])
                if nearest_chosen is None or chosen_gap < nearest_chosen:
                    nearest_chosen = chosen_gap
            if farthest_gap is None or nearest_chosen > farthest_gap:
                farthest_spot = rest_spot
                farthest_gap = nearest_chosen
        chosen.append(farthest_spot)
        rest.remove(farthest_spot)
    out = []
    for index, spot in enumerate(chosen[:len(LETTERS)]):
        out.append((LETTERS[index], spot[0], spot[1]))
    return out


# TGTKIND (XO 2026-12-06): the kneeboard names each lettered building in plain words. DCS's static type id -> the word on the card (judgment call: "Tank 1/2/3"
# would read as armour, so they are storage tanks; the rest keep DCS's name without its letter). A type not listed shows its own id.
KIND_WORDS = {"Warehouse": "Warehouse", ".Ammunition depot": "Ammo bunker", "Tank": "Storage tank", "Tank 2": "Storage tank", "Tank 3": "Storage tank",
              "Chemical tank A": "Chemical tank", "Fuel tank": "Fuel tank", "Boiler-house A": "Boiler house", "Workshop A": "Workshop",
              "Tech combine": "Plant building", "Hangar A": "Hangar", "Repair workshop": "Repair workshop"}


def kind_word(type_id) -> str:
    """TGTKIND: what a building of this static type is, in plain words."""
    word = KIND_WORDS.get(type_id)
    if word is None:
        word = str(type_id).lstrip(".")
    return word


def label(letter) -> str:
    """The mark's text on the F10 map, also the kneeboard's name for it."""
    return "Building " + letter


def mission_script(buildings) -> str:
    """The mission-start script: one read-only blue F10 mark per lettered building, at the ground under it.
    DCS map points are x north, z east (pydcs's x, y); y is the height."""
    entries = []
    for index, (letter, x, y) in enumerate(buildings):
        entries.append((MARK_ID_BASE + index + 1, label(letter), x, y))
    return _marks_script(entries)


PAIR_MARK_FIRST = 60                 # TANKPAIR: the pair aims' marks are numbered after the buildings' (a site has 5 buildings at most)


def pair_marks_script(aims) -> str:
    """TANKPAIR: one read-only blue F10 mark per pair aim, "Aim A/B" at the midpoint: [(name "A/B", x, y)]."""
    entries = []
    for index, (name, x, y) in enumerate(aims):
        entries.append((MARK_ID_BASE + PAIR_MARK_FIRST + index + 1, "Aim " + name, x, y))
    return _marks_script(entries)


CBU_MARK_ID = MARK_ID_BASE + 80     # VEHCLUMP: the cluster-bomb aim's mark


def cbu_mark_script(x, y) -> str:
    """VEHCLUMP: one read-only blue F10 mark "CBU AIM" at (x, y)."""
    return _marks_script([(CBU_MARK_ID, "CBU AIM", x, y)])


def _marks_script(entries) -> str:
    """The Lua that places read-only blue F10 marks: [(mark id, text, x, y)]."""
    lines = ["do", "  local marks = {"]
    for mark_id, text, x, y in entries:
        lines.append('    {id = %d, text = "%s", x = %.1f, z = %.1f},' % (mark_id, text, x, y))
    lines.append("  }")
    lines.append("  for _, mark in ipairs(marks) do")
    lines.append("    local point = {x = mark.x, y = land.getHeight({x = mark.x, y = mark.z}), z = mark.z}")
    lines.append("    trigger.action.markToCoalition(mark.id, mark.text, point, coalition.side.BLUE, true)")
    lines.append("  end")
    lines.append("end")
    return "\n".join(lines) + "\n"
