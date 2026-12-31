"""What a companion program may know of a campaign, read from its save:  python -m sqe.companion_facts <save file>

Prints one JSON object. The save is only read: it is upgraded in memory where needed and never written. SQE does not have to run, and no window library is loaded.
A save this build cannot read (older, newer, damaged) gives exit code 1 and one line on stderr.

The rule is the one of `war_facts`: only what our own people may know. Nothing of the plan, the sortie that is built, the enemy, raids, posture, odds or the log, and nobody is
ever called dead. Every field is named here one by one, never a copy of something with parts taken out: a new field in the save or in the war block stays out until somebody
decides to add it (`check_companion_facts` in the smoke test holds the same list).
"""
from __future__ import annotations
import argparse
import json
import math
import sys

from . import clock, theatres, war_facts
from .models import BaseKind
from .state import CampaignState

VERSION = 1
TOWN_NEAR_KM = 30.0              # a town farther than this from the home base is not named (judgment call, as war_facts.PLACE_NEAR_KM)

FACT_KEYS = war_facts.EVENT_KEYS + ("runway_shut", "runway_open", "front_holding", "front_losing", "carrier_lost", "campaign_won", "campaign_lost")

# How the player's last sortie ended, as the campaign's history has it. A lost jet means he bailed out and was picked up.
PLAYER_RESULTS = {"recovered": "recovered", "ejected": "ejected", "lost": "ejected", "captured": "captured", "interned": "interned", "airborne": "airborne"}
KINDS = {BaseKind.AIRFIELD: "airfield", BaseKind.CARRIER: "carrier"}


def _name_of(state, base) -> str:
    """One name for one place, the one the war facts use. A field we took is in the save twice, as the front's field ("Sukhumi") and as a base of ours ("Sukhumi-Babushara")."""
    for field_id, record in ((state.ground or {}).get("taken_fields") or {}).items():
        if record["base"] == base.id:
            return war_facts.place_of(state, field_id)
    return war_facts.place_of(state, base.id)


def _bases(state) -> list:
    """Our airfields and our ship as they are now: without fallen fields and a sunk carrier, with the fields we took."""
    ground_war = state.ground or {}
    fallen = ground_war.get("fallen", [])
    is_carrier_sunk = bool((state.fleet or {}).get("sunk_day"))
    bases = []
    for base in state.bases.values():
        if base.id in fallen:
            continue
        if base.kind == BaseKind.CARRIER and is_carrier_sunk:
            continue
        bases.append({"name": _name_of(state, base), "kind": KINDS[base.kind]})
    # Taken a moment ago or in an older save: not one of the bases yet.
    taken_fields = ground_war.get("taken_fields") or {}
    for field_id in ground_war.get("taken", []):
        if field_id in taken_fields and taken_fields[field_id]["base"] in state.bases:
            continue
        bases.append({"name": war_facts.place_of(state, field_id), "kind": KINDS[BaseKind.AIRFIELD]})
    return bases


def _nearest_town(x: float, y: float):
    nearest = None
    nearest_km = TOWN_NEAR_KM
    for name, town_x, town_y in theatres.places():
        km = math.hypot(town_x - x, town_y - y) / 1000.0
        if km <= nearest_km:
            nearest = name
            nearest_km = km
    return nearest


def _home(state):
    """The base the player's squadron flies from now, or None."""
    if state.player is None:
        return None
    squadron = state.squadrons.get(state.player.squadron_id)
    if squadron is None:
        return None
    base = state.bases.get(squadron.base_id)
    if base is None:
        return None
    town = None
    if base.kind == BaseKind.AIRFIELD:
        town = _nearest_town(base.x, base.y)
    return {"name": _name_of(state, base), "kind": KINDS[base.kind], "town": town}


def _last_result(state):
    """How the player's last accepted sortie went, or None before the first one. Day, date and hour are those of the turn it was flown in."""
    if not state.history:
        return None
    entry = state.history[-1]
    return {"day": int(entry["day"]), "date": str(entry["date"]), "hour": clock.hour(entry["turn"]), "player": PLAYER_RESULTS.get(entry["player"]),
            "flight_min": int(entry["flight_min"]), "kills": int(entry["kills"])}


def _war(state) -> dict:
    block = war_facts.block(state)
    facts = []
    for fact in block["facts"]:
        if fact["key"] in FACT_KEYS:
            facts.append({"id": fact["id"], "key": fact["key"], "day": fact["day"], "place": fact["place"], "who": fact["who"], "result": fact["result"],
                          "slot": fact["slot"], "group": fact["group"]})
    return {"campaign": block["campaign"], "theatre": block["theatre"], "level": block["level"], "day": block["day"], "turn": block["turn"], "status": block["status"],
            "front": {"word": block["front"]["word"], "sector": block["front"]["sector"]}, "facts": facts}


def _built_at(state) -> str:
    """When the waiting sortie was built, with the very digits of the save, so it can be compared as text. "" when no sortie waits."""
    if state.pending is None:
        return ""
    return json.dumps(state.pending["built_at"])


def facts_of(state) -> dict:
    """Everything a companion program gets. Makes the campaign's theatre the active one."""
    theatres.use(state.theatre)
    clock.use(state.start_hour)
    return {"version": VERSION, "campaign": state.campaign_id, "sorties": int((state.pilot or {}).get("sorties", 0)), "built_at": _built_at(state),
            "map": theatres.active()["name"], "start_date": state.start_date, "date": state.campaign_date().isoformat(), "hour": clock.hour(state.turn), "day": state.day,
            "bases": _bases(state), "home": _home(state), "last_result": _last_result(state), "war": _war(state)}


def main(arguments=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sqe.companion_facts", description="Print what a companion program may know of a campaign, as JSON. The save is only read.")
    parser.add_argument("save", help="the campaign file (.sqe)")
    path = parser.parse_args(arguments).save
    try:
        text = json.dumps(facts_of(CampaignState.load(path)), indent=1)        # plain ASCII, whatever the console's code page is
    except Exception as error:                                                  # SaveIncompatible, or a save that is damaged deeper down
        reason = " ".join(f"{type(error).__name__}: {error}".split())
        print(f"cannot read {path}: {reason}".encode("ascii", "backslashreplace").decode("ascii"), file=sys.stderr)
        return 1
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
