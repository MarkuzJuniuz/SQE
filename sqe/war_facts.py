"""WARBLOCK: what blue's own people may know of the war, as plain facts for a companion app (the `war` block of `SQE/radio.json` in the .miz).

A fact is a key, a day, a place, a name and a result: never a sentence, never the enemy's losses or strength, never a raid blue did not see, and nobody is ever called dead.
A man of ours who ejected in a flown mission is always picked up. That one fact stands for him and his jet: no lost jet is told beside it.

Two sources. What the campaign still shows (fallen and taken fields, cut runways, a sunk carrier, the front) is read when the block is made. What it forgets (sorties, lost jets,
the day a field changed hands, a front that moved) is written down as it happens in `state.war_events`, for FACT_DAYS days. Nothing here draws a random number or changes the war.
"""
from __future__ import annotations

import math

from . import clock, runways, theatres
from .words import bda_outcome

FACT_DAYS = 3                    # today and the two days before
FACTS_MAX = 12                   # the reader takes no more
PER_KEY_MAX = 3                  # sorties and lost aircraft: the newest few of each kind, so that a busy turn does not push everything else out
PLACE_NEAR_KM = 30.0             # a target farther than this from every field and bigger town has no place name (judgment call)

# The facts written down as they happen. The others are read from the campaign in `block`.
EVENT_KEYS = ("strike_done", "sortie_other_won", "sortie_other_lost", "jet_lost", "base_lost", "base_back", "base_taken", "base_retaken_by_enemy",
              "front_moved_forward", "front_moved_back", "tanker_lost", "awacs_lost", "crew_picked_up")
SORTIE_KEYS = ("strike_done", "sortie_other_won", "sortie_other_lost", "jet_lost")
LIMITED_KEYS = SORTIE_KEYS + ("tanker_lost", "awacs_lost")
RESULTS = ("destroyed", "damaged", "missed")
FRONT_MOVES = ("front_moved_forward", "front_moved_back")
AWACS_CLASSES = ("E_3A", "E_2C")

# Jobs that go for something on the ground. A patrol, a sweep or an intercept is no strike, so it gives no fact of its own.
STRIKE_TYPES = ("STRIKE", "DEAD", "CAS", "COUNTER_AIR")
STRIKER_ROLES = ("STRIKE", "CAS", "SEAD")


# ---- the notebook ------------------------------------------------------------------------------------------------------------

def _is_number(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def clean(saved) -> list:
    """The events of a save. Anything that is not a whole event is left out: a damaged notebook must not stop a campaign from opening."""
    if not isinstance(saved, list):
        return []
    events = []
    for entry in saved:
        if not isinstance(entry, dict):
            continue
        if entry.get("key") not in EVENT_KEYS or not isinstance(entry.get("ref"), str):
            continue
        if not _is_number(entry.get("day")) or not _is_number(entry.get("turn")):
            continue
        if entry["turn"] < 0 or entry["day"] != clock.day_of(entry["turn"]):
            continue
        event = {"key": entry["key"], "ref": entry["ref"], "day": entry["day"], "turn": entry["turn"], "slot": 0}
        for name in ("place", "who", "result", "group"):
            event[name] = None
            if isinstance(entry.get(name), str) and entry[name]:
                event[name] = entry[name]
        if event["result"] not in RESULTS:
            event["result"] = None
        if _is_number(entry.get("slot")):
            event["slot"] = entry["slot"]
        events.append(event)
    return events


def record(state, key: str, ref: str, place=None, who=None, result=None, slot: int = 0, group=None) -> None:
    """Write one event down. `ref` tells it from the others of its kind (a field's id, a package and flight); it goes into the fact's id.
    The day is the clock's, as in the war log: what is decided at midnight belongs to the new day."""
    day = clock.day_of(state.turn)
    kept = []
    for event in state.war_events:
        if key.startswith("base_") and event["key"].startswith("base_") and event["ref"] == ref:
            continue                                         # only the last change of a field counts, also when both fall in one turn
        if day - event["day"] < FACT_DAYS or _is_lost_field(state, event):
            kept.append(event)
    kept.append({"key": key, "ref": ref, "day": day, "turn": state.turn, "place": place, "who": who, "result": result, "slot": slot, "group": group})
    state.war_events = kept


def _is_lost_field(state, event) -> bool:
    """A field that changed hands and still is in those hands: told however long ago it was."""
    ground_war = state.ground or {}
    if event["key"] == "base_lost":
        return event["ref"] in ground_war.get("fallen", [])
    if event["key"] == "base_taken":
        return event["ref"] in ground_war.get("taken", [])
    return False


# ---- place names -------------------------------------------------------------------------------------------------------------

def _field_name(state, field_id: str):
    """A field as people say it: the front's own short name ("Sukhumi", not "Sukhumi-Babushara"), else its name without "AB" or a ship's hull number."""
    from .radio_facts import clean_name
    for link in (theatres.active().get("front") or {}).get("chain") or []:
        if field_id in (link.get("red"), link.get("blue")):
            return link["name"]
    field = state.bases.get(field_id) or state.assets.get(field_id)
    if field is None:
        return None
    return clean_name(field.name)


def _near(state, x: float, y: float):
    """The nearest field or bigger town within PLACE_NEAR_KM, or None."""
    spots = []
    for base in state.bases.values():
        if base.kind.value == "AIRFIELD":
            spots.append((_field_name(state, base.id), base.x, base.y))
    for asset in state.assets.values():
        if asset.kind.value == "AIRFIELD":
            spots.append((_field_name(state, asset.id), asset.x, asset.y))
    spots += theatres.places()
    nearest = None
    nearest_km = PLACE_NEAR_KM
    for name, spot_x, spot_y in spots:
        km = math.hypot(spot_x - x, spot_y - y) / 1000.0
        if km <= nearest_km:
            nearest = name
            nearest_km = km
    return nearest


def place_of(state, target_id: str):
    """Where a target or field is, as one name, or None."""
    from .war import field_of
    if target_id in state.bases:
        return _field_name(state, target_id)
    asset = state.assets.get(target_id)
    if asset is None:
        return None
    if asset.kind.value == "AIRFIELD":
        return _field_name(state, target_id)
    own_field = field_of(asset)                              # a site that guards a field is named after it
    if own_field and "ab_" + own_field in state.assets:
        return _field_name(state, "ab_" + own_field)
    return _near(state, asset.x, asset.y)


def _package_place(state, package: dict):
    """The place of a package's job. None for a raid blue did not see: the place would give it away."""
    if (package.get("extra") or {}).get("unseen_raid"):
        return None
    return place_of(state, (package.get("objective") or {}).get("target_id", ""))


# ---- what happened -----------------------------------------------------------------------------------------------------------

def _is_strike(objective: dict) -> bool:
    return objective.get("type") in STRIKE_TYPES and objective.get("aim") != "SWEEP"


def _lead_striker(package: dict) -> str:
    """The callsign of the flight that does the package's job (its escorts and patrols do not)."""
    for flight in package.get("flights") or []:
        if flight.get("role") in STRIKER_ROLES and not flight.get("tag"):
            return flight["callsign"]
    return ""


def _is_loss_told(state, callsign: str) -> bool:
    """True when the mission flown this turn already told a loss of this flight. That happens when the player left before its time on target: the war sim then
    decides the package again."""
    for event in state.war_events:
        if event["turn"] == state.turn and event["group"] == callsign and event["key"] in ("jet_lost", "crew_picked_up"):
            return True
    return False


def sortie_by_dice(state, package, outcome: dict) -> None:
    """A package nobody flew. A strike that worked is a won sortie; one that failed and lost jets is a lost sortie. One that failed and brought everybody home is no fact:
    a reader takes a lost sortie for a lost jet. A flight that lost jets is told once, so its loss is not counted twice."""
    if outcome.get("scrubbed") or outcome.get("held"):
        return
    data = package.to_dict()
    place = _package_place(state, data)
    ref = f"{state.turn}:{package.number}"
    losers = []
    for flight in package.flights:
        if (outcome.get("lost_by") or {}).get(flight.id) and not _is_loss_told(state, flight.callsign):
            losers.append(flight)
    if _is_strike(data["objective"]):
        if outcome.get("success"):
            record(state, "sortie_other_won", ref, place=place, who=_lead_striker(data) or None)
        elif losers:
            record(state, "sortie_other_lost", ref, place=place, who=losers[0].callsign)
            losers = losers[1:]
    for flight in losers:
        record(state, "jet_lost", f"{ref}:{flight.callsign}", place=place, who=flight.callsign)


def _blinded_now(out: dict) -> set:
    """Names of the sites whose radars this mission put out."""
    names = set()
    for row in out.get("red_assets") or []:
        if row.get("suppressed"):
            names.add(row["name"])
    return names


def _strike_result(state, objective: dict, damage: float, runway_hits: int, blinded: set) -> str:
    """destroyed / damaged / missed, in step with the debrief's own three outcomes. A cut runway and a blinded site count as damaged: neither is gone."""
    if objective.get("aim") == "RUNWAY":
        if runway_hits > 0:
            return "damaged"
        return "missed"
    result = {"achieved": "destroyed", "partly achieved": "damaged", "not achieved": "missed"}[bda_outcome(damage)]
    target = state.assets.get(objective.get("target_id", ""))
    if target is not None and target.name in blinded and not target.destroyed:
        return "damaged"
    return result


def flown(state, pending: dict, manifest, data: dict, out: dict, flown_numbers: set) -> None:
    """The mission the player has just flown: his own strike, the other strikes in it, the men who ejected and the jets that went down with nobody seen to eject."""
    packages = {}
    for package in list(state.plan or []) + [pending.get("package_dict") or {}]:
        packages[package.get("id")] = package
    _flown_strike(state, pending, manifest, data, out)
    for row in out.get("packages") or []:
        for merged in manifest.merged:
            package = packages.get(merged["id"])
            if merged["number"] != row["number"] or package is None or row["number"] not in flown_numbers or row["damage"] is None:
                continue
            if not _is_strike(package["objective"]):
                continue
            hits = int((data.get("rwy") or {}).get(package["objective"].get("target_id", ""), 0) or 0)
            if package["objective"].get("aim") == "RUNWAY" and hits < runways.HITS_TO_CLOSE:
                continue                                     # a few holes do not shut a runway: that raid did not do its job
            if _strike_result(state, package["objective"], row["damage"], hits, _blinded_now(out)) != "missed":
                record(state, "sortie_other_won", f"{state.turn}:{row['number']}", place=_package_place(state, package), who=_lead_striker(package) or None)
    _flown_losses(state, manifest, data, packages)


def _is_in_mission(manifest, target_id: str) -> bool:
    for group in manifest.groups:
        if group["kind"] == "asset" and group["ref"] == target_id and group["units"]:
            return True
    return False


def _flown_strike(state, pending: dict, manifest, data: dict, out: dict) -> None:
    package = pending.get("package_dict") or {}
    objective = package.get("objective") or {}
    if not _is_strike(objective):
        return
    if objective.get("aim") != "RUNWAY" and not _is_in_mission(manifest, objective.get("target_id", "")):
        return                                               # the target was not on the map: nobody can say it was missed
    hits = int((data.get("rwy") or {}).get(objective.get("target_id", ""), 0) or 0)
    result = _strike_result(state, objective, float(out.get("target_damage") or 0.0), hits, _blinded_now(out))
    if result == "missed":
        # nothing hit: a miss only when the strike really went in, not when it was called off or the mission ended before
        scrubbed = []
        for entry in data.get("scrub") or []:
            scrubbed.append(entry.get("pkg"))
        time_on_target = (pending.get("timeline") or {}).get("tot_s")
        is_too_early = time_on_target is not None and float(data.get("time") or 0) < float(time_on_target)
        if is_too_early or objective.get("target_id") in (data.get("aborted") or []) or package.get("id") in scrubbed:
            return
        for site_id in (objective.get("after") or "").split(","):
            if site_id in (data.get("aborted") or []):
                return
    lead = _lead_striker(package)
    slot = 0
    group = None
    for entry in manifest.groups:
        if lead and entry["kind"] == "friendly" and entry.get("callsign") == lead:
            slot = 1
            group = lead
    record(state, "strike_done", f"{state.turn}:{pending.get('package')}", place=_package_place(state, package), who=lead or None, result=result, slot=slot, group=group)


def _flown_losses(state, manifest, data: dict, packages: dict) -> None:
    """One fact per blue jet that went down: its crew was picked up when somebody ejected, else the jet is lost. The hook names the jet, not the man, so two men of one jet
    are one fact. None for the player's own jet, and none for a jet that landed on a field that is not ours: the debrief calls that crew captured or interned.
    The place is the job's, as for every sortie: nobody notes where a man came down."""
    from .debrief import stranded_jets
    lost = set(data.get("dead") or [])
    ejected = set(data.get("ejected") or [])
    without_a_fact = set(stranded_jets(manifest, data))
    without_a_fact.add(manifest.player_unit)
    for group in manifest.groups:
        if group["kind"] == "support":
            for unit_name in group["units"]:
                if unit_name in ejected:                     # the lost tanker or AWACS has its own fact (`support_lost`); this one is about its crew
                    record(state, "crew_picked_up", f"{state.turn}:{unit_name}", who=group.get("label") or None)
            continue
        if group["kind"] != "friendly":
            continue
        callsign = group.get("callsign") or None
        place = _package_place(state, packages.get(group.get("pkg")) or {})
        for index, unit_name in enumerate(group["units"]):
            if unit_name in without_a_fact:
                continue
            if unit_name in ejected:
                key = "crew_picked_up"                       # also when the jet is reported dead: an empty jet still crashes
            elif unit_name in lost:
                key = "jet_lost"
            else:
                continue
            record(state, key, f"{state.turn}:{unit_name}", place=place, who=callsign, slot=index + 1, group=callsign)


def field_changed(state, key: str, field_id: str) -> None:
    """A field fell, came back, was taken or was retaken: `key` says which."""
    record(state, key, field_id, place=place_of(state, field_id))


def front_moved(state, forward: bool) -> None:
    from . import ground
    key = "front_moved_back"
    if forward:
        key = "front_moved_forward"
    x, y = ground.line_xy(state.ground)
    record(state, key, str(state.turn), place=_near(state, x, y))


def support_lost(state, aircraft: dict) -> None:
    """A blue tanker or AWACS was shot down (a record of `support_assets`)."""
    key = "tanker_lost"
    if aircraft["dcs_class"] in AWACS_CLASSES:
        key = "awacs_lost"
    record(state, key, f"{state.turn}:{aircraft['label']}", who=aircraft["label"])


# ---- the block ---------------------------------------------------------------------------------------------------------------

def _fact(key: str, ref: str, day=None, turn: int = -1, place=None, who=None, result=None, slot: int = 0, group=None) -> dict:
    """One fact; `turn` is for sorting only and is taken out again."""
    fact_id = key + ":" + ref
    if day is not None:
        fact_id += ":" + str(day)
    return {"id": fact_id, "key": key, "day": day, "place": place, "who": who, "result": result, "slot": slot, "group": group, "turn": turn}


def _is_still_true(state, event: dict) -> bool:
    ground_war = state.ground or {}
    if event["key"] in ("base_lost", "base_taken"):
        return _is_lost_field(state, event)
    if event["key"] == "base_back":
        return event["ref"] not in ground_war.get("fallen", [])
    if event["key"] == "base_retaken_by_enemy":
        return event["ref"] not in ground_war.get("taken", [])
    return True


def _written_facts(state) -> list:
    """The notebook's events that still hold, newest first. Of a field's changes and of the front's moves only the last one counts."""
    facts = []
    told = set()
    counts = {}

    # the newest turn first; in one turn the jets of the flown mission before the others
    def newest_first(event):
        return (-event["turn"], event["group"] is None)

    for event in sorted(state.war_events, key=newest_first):
        key = event["key"]
        subject = (key, event["ref"])
        if key in FRONT_MOVES:
            subject = "front"
        elif key.startswith("base_"):
            subject = event["ref"]
        if subject in told:
            continue
        told.add(subject)
        if event["day"] > state.day:
            continue                                         # a damaged save: nothing has happened tomorrow
        if state.day - event["day"] >= FACT_DAYS and not _is_lost_field(state, event):
            continue
        if not _is_still_true(state, event):
            continue
        kind = (key, event["group"] is None)                 # the flown mission's own are counted apart
        counts[kind] = counts.get(kind, 0) + 1
        if key in LIMITED_KEYS and counts[kind] > PER_KEY_MAX:
            continue
        facts.append(_fact(key, event["ref"], event["day"], event["turn"], event["place"], event["who"], event["result"], event["slot"], event["group"]))
    return facts


def _runway_facts(state) -> list:
    """Our own fields only: what the enemy's repair crews have done is not ours to know."""
    facts = []
    fallen = (state.ground or {}).get("fallen", [])
    for field_id, crater in ((state.ground or {}).get("craters") or {}).items():
        base = state.bases.get(field_id)
        if base is None or field_id in fallen:
            continue
        key = "runway_open"
        turn = int(crater["until"])
        if runways.is_closed(state, field_id):
            key = "runway_shut"
            turn = int(crater["turn"])
        day = clock.day_of(turn)
        if key == "runway_shut" or state.day - day < FACT_DAYS:
            facts.append(_fact(key, field_id, day, turn, _field_name(state, field_id)))
    return facts


def _standing_facts(state, front: dict, objective) -> list:
    """What holds now and has no day of its own: always told, whatever else happened."""
    facts = []
    if state.status == "VICTORY":
        facts.append(_fact("campaign_won", state.campaign_id, state.day, state.turn))
    elif state.status == "DEFEAT":
        facts.append(_fact("campaign_lost", state.campaign_id, state.day, state.turn))
    sunk_day = (state.fleet or {}).get("sunk_day")
    if sunk_day:
        from . import fleet
        carrier = fleet.carrier_base(state)
        if carrier is not None:
            facts.append(_fact("carrier_lost", carrier.id, int(sunk_day), clock.first_turn(int(sunk_day)), who=_field_name(state, carrier.id)))
    if state.status == "ACTIVE" and front:
        from . import ground
        x, y = ground.line_xy(state.ground)
        if front["word"] in ("holding", "losing"):
            facts.append(_fact("front_" + front["word"], front["sector"], place=_near(state, x, y)))
    if objective is not None:
        facts.append(_fact("next_objective", objective["id"], place=_field_name(state, objective["id"])))
    return facts


def _field_facts(state, written: list) -> list:
    """Fields lost or taken in a save from before the notebook: true, but nobody wrote down the day."""
    known = set()
    for fact in written:
        known.add(fact["id"].split(":")[0] + ":" + fact["id"].split(":")[1])
    facts = []
    for key, list_name in (("base_lost", "fallen"), ("base_taken", "taken")):
        for field_id in (state.ground or {}).get(list_name, []):
            if key + ":" + field_id not in known:
                facts.append(_fact(key, field_id, place=place_of(state, field_id)))
    return facts


def block(state) -> dict:
    """The whole `war` block."""
    from . import ground, posture
    is_ground_war = ground.active(state)
    front = {}
    objective = None
    if is_ground_war:
        front = posture.front_odds(state)
        if state.status == "ACTIVE":
            objective = posture.objective(state)
    written = _written_facts(state)
    fields = _field_facts(state, written)
    others = []
    rest = []                                                # the sorties nobody flew: there are many of them every turn
    for fact in written:
        if fact["key"].startswith("base_"):
            fields.append(fact)
        elif fact["key"] in SORTIE_KEYS and fact["group"] is None:
            rest.append(fact)
        else:
            others.append(fact)
    first = _standing_facts(state, front, objective) + fields + _runway_facts(state) + others

    # the newest first, what has no day last (a stable sort: equal ones keep their order)
    def newest_first(fact):
        return -fact["turn"]

    rest.sort(key=newest_first)
    facts = (first + rest)[:FACTS_MAX]                       # nothing else is pushed out by one more sortie
    facts.sort(key=newest_first)
    for fact in facts:
        del fact["turn"]
    word = None
    sector = None
    if front:
        word = front["word"]
        sector = front["sector"]
    next_name = None
    if objective is not None:
        next_name = _field_name(state, objective["id"])
    status = {"ACTIVE": "running", "VICTORY": "won", "DEFEAT": "lost"}[state.status]
    label, _text = posture.posture(state)
    return {"campaign": state.campaign_id, "theatre": theatres.load(state.theatre)["name"], "level": int(state.level), "day": state.day, "turn": state.turn,
            "status": status, "posture": label, "front": {"word": word, "sector": sector}, "next": next_name, "facts": facts}
