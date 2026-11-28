"""S243 (XO 2026-11-28: "make the fuse setting dependent on what works best for the target according to doctrine"): each blue bomb's fuze function delay, set in the
mission's weapon settings by what the package attacks. AI and player alike (rules section 9: the kit is the same for both); the player's cockpit fuze switches are set to
match by Setup Bombs (S242, `rio_bombs.fuze_orders`).

DCS keeps a weapon's settings on its pylon ({"CLSID": ..., "settings": {...}}, written by pydcs as is). The list of settings a weapon has, their ids, allowed values and
defaults come from pydcs (`dcs.weapons_data.weapon_ids[clsid]["settings"]`): a GBU-10 has the tail fuze type (FMU-139 / FMU-152), an arm delay and a function delay per fuze,
the laser code and its appearance. This module writes every setting's default (as the Mission Editor does) and moves only the function delays of the fuzes fitted by default.

The rule (judgment calls, firmness low to medium: the official employment manuals are not public): no delay against vehicles, SAM / EWR sites, artillery and fuel (a burst on
the surface), a short delay against buildings (depots, command posts, the works' plants: the bomb goes off inside), the longest short delay against a runway (through the
slab). FMU-139 delays INST, 10, 25, 60 ms (Navy aviation ordnance manual https://tpub.com/aviord321/8.htm); target guidance
https://www.fighterpilotpodcast.com/post/understanding-the-fmu-139-and-its-employment-options. A weapon with no function delay setting is left as it is.
"""
from __future__ import annotations

DELAY_SOFT_S = 0.0
DELAY_BUILDING_S = 0.01
DELAY_RUNWAY_S = 0.06
BUILDING_KINDS = ("DEPOT", "C2")         # a works plant is a DEPOT
LONGEST_SHORT_S = 1.0                    # longer choices (15 min, 4 h ...) are timed delays, never picked
DELAY_WORD = "_function_delay_ctrl_"      # 00_prfx_... the nose fuze, 01_prfx_... the tail fuze


def wanted_delay(target_kind: str, runway: bool) -> float:
    """The function delay (seconds) the rule wants against a target of `target_kind` (AssetKind value)."""
    if runway:
        return DELAY_RUNWAY_S
    if str(target_kind) in BUILDING_KINDS:
        return DELAY_BUILDING_S
    return DELAY_SOFT_S


def _visible(control: dict, chosen: dict) -> bool:
    """A setting shows (applies) when every visibility condition it has holds for the values chosen so far."""
    for condition in control.get("VisibilityCondition") or []:
        if chosen.get(condition.get("id")) != condition.get("value"):
            return False
    return True


def weapon_settings(clsid: str, delay_s: float):
    """The settings dict for one weapon (every default, the default fuze's function delay set to the allowed value nearest `delay_s`), or None when the weapon has
    no function delay setting."""
    from dcs import weapons_data
    entry = weapons_data.weapon_ids.get(clsid) or {}
    controls = entry.get("settings") or []
    if not controls:
        return None
    chosen = {}
    for control in controls:
        if "VisibilityCondition" not in control and "defValue" in control:
            chosen[control["id"]] = control["defValue"]
    for control in controls:
        if "VisibilityCondition" in control and "defValue" in control and _visible(control, chosen):
            chosen[control["id"]] = control["defValue"]
    # every function delay that applies to the fuzes fitted by default: the tail fuze's (Paveways, JDAMs) and, on the Mk-80s, the nose fuze's too
    # (Heatblur: the F-14 drops Mk-80s on the nose fuze)
    moved = False
    for control in controls:
        if DELAY_WORD not in str(control.get("id", "")) or not _visible(control, chosen):
            continue
        best = None
        for option in control.get("values") or []:
            value = option.get("id")
            if not isinstance(value, (int, float)) or value > LONGEST_SHORT_S:
                continue
            if best is None or abs(value - delay_s) < abs(best - delay_s):
                best = value
        if best is not None:
            chosen[control["id"]] = best
            moved = True
    if not moved:
        return None
    return chosen


def apply(load: dict, target_kind: str, runway: bool) -> dict:
    """A copy of the loadout {pylon: {"CLSID": ...}} with every bomb that has a function delay setting given the rule's settings; other pylons as they are."""
    delay_s = wanted_delay(target_kind, runway)
    out = {}
    for pylon, value in load.items():
        item = dict(value)
        settings = weapon_settings(str(item.get("CLSID", "")), delay_s)
        if settings is not None:
            item["settings"] = settings
        out[pylon] = item
    return out
