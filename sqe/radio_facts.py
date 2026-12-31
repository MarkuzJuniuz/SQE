"""RADIOFACTS: what the radio stations of a mission can tell the player, as plain lines for a companion app (`SQE/radio.json` in the .miz).

DCS ignores the file and nothing in the mission depends on it. Every line can be spoken as it stands: one fact, one short sentence, no "nm" or "ft".
The `war` block is the exception: keys and names only, no sentences (`war_facts`).
A fact SQE does not know, or only the running game knows (traffic, clearances, the runway in use), is left out; it is never written as "not known".
Nothing here may say what blue failed to see: the sources are the briefing's own (`briefing.threat_sites`, the builder's intelligence lines).

The functions only read what they are given: no random draws, no change to the mission. `make` puts the file together.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field

from . import kneeboard, runways, war_facts, weather
from .aircraft import AIRCRAFT
from .models import BaseKind, Role
from .reactive import compass
from .routes import NM, bearing, dist
from .words import bda_text, strength_word

VERSION = 1
MAX_SORTIE_LINES = 6
MAX_LAST_TURN_LINES = 4
CALM_KT = 1.0                    # a wind below this is said as calm
CLOUD_COVER_MIN = 0.2            # below this share of sky `weather.describe` says "few clouds"
INCHES_PER_MMHG = 1 / 25.4
HPA_PER_MMHG = 1.33322

# what a voice should say for the short words of the briefing and the card
SPOKEN_WORDS = (
    (r"\bnm\b", "nautical miles"),
    (r"\bft\b", "feet"),
    (r"\bkts?\b", "knots"),
    (r"\bkm\b", "kilometres"),
    (r"\bOCA\b", "Offensive counter air"),
    (r"\bEWR\b", "Early-warning radar"),
    (r"\bAAA\b", "anti-aircraft guns"),
    (r"\bMANPADS\b", "shoulder-fired missiles"),
)

COMPASS_WORDS = {"N": "north", "NE": "north-east", "E": "east", "SE": "south-east", "S": "south", "SW": "south-west", "W": "west", "NW": "north-west"}

# the flights' short role labels (`models.task_label`) in words
ROLE_WORDS = {
    "CAS": "close air support",
    "STRIKE": "strike",
    "SO STRIKE": "standoff strike",
    "SO RWY STRIKE": "standoff runway strike",
    "SO DEAD": "standoff DEAD",
    "JSOW": "JSOW strike",
    "ESCORT": "escort",
    "SWEEP": "fighter sweep",
    "CAP": "combat air patrol",
}

# the support patrols by their tag: the card calls the first two both HVAACAP
TAG_WORDS = {"HVAACAP": "AWACS cover", "TKR_HVAACAP": "tanker cover"}

# a past sortie of these kinds has no ground target, so its damage figure says nothing
AIR_JOBS = ("Fighter Sweep", "Intercept", "Combat air patrol")


@dataclass
class Sources:
    """Everything the facts are made from, collected by the mission builder."""
    version: str
    state: object
    package: object
    player: object                       # the person's flight
    plan: object                         # radio.RadioPlan
    wx: object                           # weather.Wx
    terrain: object
    home: object                         # models.Base
    divert: object                       # models.Base or None
    bullseye: tuple                      # (x, y)
    target: tuple                        # (x, y)
    times: dict                          # the player's timeline: "push" and "tot" as clock texts
    flight_rows: list                    # the briefing's package table
    bingo: str
    joker: str
    intel: list                          # the briefing's intelligence lines about enemy aircraft
    threats: list                        # briefing.threat_sites
    carrier_tacan: str = ""
    carrier_icls: object = ""
    carrier_link4_mhz: float = 0.0
    awacs_reach: tuple | None = None     # (reach nm, nm the picture ends short of the target or 0, target nm) or None
    tanker_tracks: dict = field(default_factory=dict)      # support slot -> (x, y), the middle of its track
    late_tankers: dict = field(default_factory=dict)       # support slot -> on-station clock text, or "" when it does not fly
    friendlies: dict | None = None       # where the ground troops really are: {"start", "stop"}


# ---- wording -----------------------------------------------------------------------------------------------------------------

def spoken(text) -> str:
    """One sentence a voice can read: short words written out, no brackets, no "~", a capital first and a full stop last."""
    text = str(text)
    for pattern, words in SPOKEN_WORDS:
        text = re.sub(pattern, words, text)
    for letters, words in COMPASS_WORDS.items():              # "25 nm NE of the target"
        text = re.sub(r"\b" + letters + r"\b(?= of\b)", words, text)
    text = re.sub(r"\s*\(CVN-\d+\)", "", text)               # a ship's hull number
    text = re.sub(r"\s+AB\b", "", text)                       # "Batumi AB Patriot Battery"
    text = re.sub(r"\bon station (\d\d)(\d\d)\b", r"on station at \1:\2", text)
    text = text.replace("~", "about ")
    text = re.sub(r"\b(\d\d)(\d\d)-(\d\d)(\d\d)\b", r"from \1:\2 to \3:\4", text)      # a patrol's hours, "1800-2000"
    text = re.sub(r"\b(\d)/(\d)\b", r"\1 of \2", text)                                # a front sector, "Sukhumi - Senaki 3/4"
    text = text.replace(" - ", " to ")
    text = re.sub(r"\s*\(", ", ", text)
    text = text.replace(")", "")
    text = re.sub(r"\s+", " ", text).strip()
    text = text.rstrip(".") + "."
    return text[0].upper() + text[1:]


def clean_name(name) -> str:
    """A name as it is said: "USS Stennis (CVN-74)" -> "USS Stennis", "Kobuleti AB" -> "Kobuleti"."""
    name = re.sub(r"\s*\([^)]*\)", "", str(name)).strip()
    return re.sub(r"\s+AB$", "", name)


def miles_words(distance_nm) -> str:
    """"45 nautical miles", "1 nautical mile"."""
    if round(distance_nm) == 1:
        return "1 nautical mile"
    return f"{distance_nm:.0f} nautical miles"


def mhz_words(mhz) -> str:
    """251.5 -> "251.5", 362.0 -> "362.0", 127.525 -> "127.525"."""
    text = f"{mhz:.3f}".rstrip("0")
    if text.endswith("."):
        text += "0"
    return text


def clock_words(clock_text) -> str:
    """"08:20:00" -> "08:20"; seconds stay when there are any."""
    if clock_text.endswith(":00") and clock_text.count(":") == 2:
        return clock_text[:-3]
    return clock_text


def magnetic(true_bearing) -> str:
    """A true bearing as three magnetic digits, north as 360."""
    degrees = int(round(true_bearing - runways.mag_var_deg())) % 360
    if degrees == 0:
        degrees = 360
    return f"{degrees:03d}"


def place_from(origin_name, origin, point) -> str:
    """"45 nautical miles from Kutaisi, bearing 050 degrees magnetic": the bearing is measured from the named place."""
    miles = dist(origin[0], origin[1], point[0], point[1]) / NM
    degrees = magnetic(bearing(origin[0], origin[1], point[0], point[1]))
    return f"{miles_words(miles)} from {origin_name}, bearing {degrees} degrees magnetic"


def add_fact(facts, request, lines) -> None:
    """Keep a request only when there is something to say."""
    if lines:
        facts[request] = lines


# ---- radios ------------------------------------------------------------------------------------------------------------------

def radio_entry(plan, label):
    """The plan's entry for a label, or None."""
    for table in (plan.comm1, plan.comm2):
        for entry in table.values():
            if entry.label == label:
                return entry
    return None


def station(sources, kind, label, call_sign, facts):
    """One station's table, or None when the radio plan holds no frequency for it."""
    entry = radio_entry(sources.plan, label)
    if entry is None:
        return None
    table = {"kind": kind, "call_sign": call_sign, "mhz": round(float(entry.mhz), 3)}
    # an FC3 jet's radio has no channels, so its card gives frequencies only
    if not AIRCRAFT[sources.player.aircraft].fc3:
        table["preset"] = sources.plan.where(label)
    table["facts"] = facts
    return table


# ---- tower -------------------------------------------------------------------------------------------------------------------

def wind_line(wx) -> str:
    if wx.wind_kt < CALM_KT:
        return "The wind is calm."
    from_true = wx.wind_from
    if wx.ground_from >= 0:                  # the wind at the ground when it differs from the wind above
        from_true = wx.ground_from
    tens = int(round((from_true - runways.mag_var_deg()) / 10.0)) * 10 % 360      # a tower gives the wind to the nearest 10 degrees, magnetic
    if tens == 0:
        tens = 360
    return f"The wind is from {tens:03d} degrees at {wx.wind_kt:.0f} knots."


def cloud_line(wx) -> str:
    if wx.mode == "clear" or wx.state == "CLEAR":
        return "The sky is clear."
    if wx.cover < CLOUD_COVER_MIN:
        return "There are few clouds."
    base = f"{int(round(wx.base_ft, -2)):,} feet"
    # "Rain" and "Heavy rain and storms" name the weather, not the cloud: the rain has its own line
    if wx.rain:
        return f"The sky is overcast, cloud base {base}."
    return f"{weather.LABEL[wx.state]}, cloud base {base}."


def visibility_line(wx) -> str:
    if wx.mode == "clear":
        return "Visibility is unrestricted."
    if wx.vis_km >= 10:
        return f"Visibility is {wx.vis_km:.0f} kilometres."
    return f"Visibility is {wx.vis_km:.1f} kilometres."


def altimeter_line(wx) -> str:
    inches = wx.qnh_mmhg * INCHES_PER_MMHG
    hectopascals = wx.qnh_mmhg * HPA_PER_MMHG
    return f"The altimeter is {inches:.2f} inches, {hectopascals:.0f} hectopascals."


def falling_lines(wx) -> list:
    """Rain and fog, when there are any."""
    lines = []
    if wx.rain == 2:
        lines.append("There is heavy rain.")
    elif wx.rain:
        lines.append("There is rain.")
    if wx.fog_m:
        lines.append("There is fog.")
    return lines


def ils_lines(text) -> list:
    """The ILS part of a card line: "110.30 RWY13", "108.75 RWY13 crs 129, RWY31 crs 309" (one frequency for both) or "RWY13 110.30 crs 126, ..."."""
    lines = []
    frequency = ""
    for part in re.split(r"[,/]", text):
        found_frequency = re.search(r"\d{3}\.\d+", part)
        found_runway = re.search(r"RWY(\w+)", part)
        found_course = re.search(r"crs (\d+)", part)
        if found_frequency:
            frequency = found_frequency.group(0)
        if not found_runway or not frequency:
            continue
        line = f"The ILS for runway {found_runway.group(1)} is {frequency}"
        if found_course:
            line += f", course {found_course.group(1)} degrees"
        lines.append(line + ".")
    return lines


def ndb_lines(text) -> list:
    """"870/490", "489/995 RWY30" or "RWY13 342/923, RWY31 211/435"."""
    lines = []
    for part in text.split(","):
        found_beacons = re.search(r"(\d+)/(\d+)", part)
        found_runway = re.search(r"RWY(\w+)", part)
        if not found_beacons:
            continue
        where = ""
        if found_runway:
            where = f" for runway {found_runway.group(1)}"
        lines.append(f"The NDBs{where} are {found_beacons.group(1)} and {found_beacons.group(2)}.")
    return lines


def field_recovery(airport) -> list:
    """The approach aids of an airfield, from the kneeboard's own line (its parts are two spaces apart, the field's name first)."""
    parts = kneeboard.nav_line(airport).split("  ")
    lines = []
    for part in parts[1:]:
        part = part.strip()
        if part.startswith("ILS "):
            lines += ils_lines(part[4:])
        elif part.startswith("TACAN "):
            lines.append(f"The TACAN is {part.split()[1]}.")
        elif part.startswith("VOR "):
            lines.append(f"The VOR is {part.split()[1]}.")
        elif part.startswith("NDB "):
            lines += ndb_lines(part[4:])
        elif part.startswith("no "):
            missing = part[3:].replace(", no ", " and no ").replace(", ", ", no ").replace(" or ", " and no ")
            lines.append(f"There is no {missing}.")
    return lines


def carrier_recovery(sources) -> list:
    lines = ["Recovery is Case I."]
    if sources.carrier_tacan:
        lines.append(f"The TACAN is {sources.carrier_tacan}.")
    if sources.carrier_icls:
        lines.append(f"The ICLS is channel {sources.carrier_icls}.")
    if sources.carrier_link4_mhz:
        lines.append(f"Link 4 is {sources.carrier_link4_mhz:.1f}.")
    return lines


def tower_station(sources, base, label, is_divert):
    """The home field's or the boat's tower, or the divert field's."""
    if base is None:
        return None
    wx = sources.wx
    is_carrier = base.kind == BaseKind.CARRIER
    recovery = []
    if is_carrier:
        recovery = carrier_recovery(sources)
    else:
        recovery = field_recovery(base.airport)
    facts = {
        "weather": [wind_line(wx), visibility_line(wx), cloud_line(wx)] + falling_lines(wx) + [altimeter_line(wx)],
        "wind": [wind_line(wx)],
        "clouds": [cloud_line(wx)],
        "visibility": [visibility_line(wx)],
        "altimeter": [altimeter_line(wx)],
    }
    add_fact(facts, "recovery", recovery)
    table = station(sources, "Tower", label, clean_name(base.name), facts)
    if table is None:
        return None
    if is_carrier:
        table["carrier"] = True
    if is_divert:
        table["divert"] = True
    return table


# ---- tankers and the AWACS ---------------------------------------------------------------------------------------------------

def tankers_of(sources) -> list:
    """The tankers that fly in this mission and have a frequency."""
    tankers = []
    for support in sources.package.support:
        if not support.slot.startswith("TANKER"):
            continue
        if sources.late_tankers.get(support.slot) == "":          # the red raids last too long for it: it stays on the ground
            continue
        if radio_entry(sources.plan, support.slot) is not None:
            tankers.append(support)
    return tankers


def tanker_numbers(sources, tanker) -> str:
    line = f"{tanker.label} is at {tanker.altitude_ft:,} feet, {tanker.speed_kts} knots"
    tacan = sources.plan.tacan.get(tanker.slot)
    if tacan:
        line += f", TACAN {tacan}"
    return line + "."


def tanker_position(sources, tanker) -> list:
    track = sources.tanker_tracks.get(tanker.slot)
    if track is None:
        return []
    home = sources.home
    lines = [f"{tanker.label}'s track is centred {place_from(clean_name(home.name), (home.x, home.y), track)}.",
             f"{tanker.label}'s track is {place_from('the bullseye', sources.bullseye, track)}."]
    late_time = sources.late_tankers.get(tanker.slot)
    if late_time:
        lines.append(f"{tanker.label} is on station from about {clock_words(late_time)}.")
    return lines


def tanker_station(sources, tanker):
    facts = {}
    add_fact(facts, "position", tanker_position(sources, tanker))
    facts["altitude"] = [f"{tanker.label} is at {tanker.altitude_ft:,} feet."]
    facts["speed"] = [f"{tanker.label} flies at {tanker.speed_kts} knots."]
    tacan = sources.plan.tacan.get(tanker.slot)
    if tacan:
        facts["tacan"] = [f"{tanker.label}'s TACAN is {tacan}."]
    if tanker.refuel == "BOOM":
        facts["boom_or_basket"] = [f"{tanker.label} has a boom and no basket."]
    elif tanker.refuel == "BASKET":
        facts["boom_or_basket"] = [f"{tanker.label} has a basket and no boom."]
    facts["numbers"] = [tanker_numbers(sources, tanker)]
    return station(sources, "Tanker", tanker.slot, radio_entry(sources.plan, tanker.slot).callsign, facts)


def coverage_lines(sources) -> list:
    if sources.awacs_reach is None:
        return []
    reach_nm, short_nm, target_nm = sources.awacs_reach
    lines = [f"The AWACS sees small fighters to about {reach_nm} nautical miles from its orbit."]
    if short_nm:
        lines.append(f"The AWACS picture ends about {short_nm} nautical miles short of the target.")
    elif target_nm <= reach_nm:
        lines.append("The AWACS picture reaches the target.")
    return lines


def threat_site_lines(sources) -> list:
    """The briefing's SAM and radar sites, nearest first. Sites that would be said in the same words share one line: "2 sites of SA-6 Gainful, ..."."""
    counts = {}
    for distance_nm, name, ring_nm in sources.threats:
        where = f"{miles_words(distance_nm)} from the target"
        if round(distance_nm) == 0:
            where = "at the target"
        line = f"{name}, {where}"
        if ring_nm:
            line += f", range about {ring_nm:g} nautical miles"
        counts[line] = counts.get(line, 0) + 1
    lines = []
    for line, count in counts.items():
        if count > 1:
            line = f"{count} sites of {line}"
        lines.append(spoken(line))
    return lines


def awacs_station(sources):
    awacs = radio_entry(sources.plan, "AWACS")
    has_awacs = False
    for support in sources.package.support:
        if support.slot == "AWACS":
            has_awacs = True
    if awacs is None or not has_awacs:
        return None
    facts = {}
    tanker_lines = []
    for tanker in tankers_of(sources):
        entry = radio_entry(sources.plan, tanker.slot)
        tanker_lines.append(tanker_numbers(sources, tanker))
        tanker_lines += tanker_position(sources, tanker)
        tanker_lines.append(f"{tanker.label} is on {mhz_words(entry.mhz)}.")
    add_fact(facts, "tanker", tanker_lines)
    add_fact(facts, "coverage", coverage_lines(sources))
    threat_lines = threat_site_lines(sources)
    for intel_line in sources.intel:
        threat_lines.append(spoken(intel_line))
    add_fact(facts, "briefed_threats", threat_lines)
    return station(sources, "Awacs", "AWACS", awacs.callsign, facts)


# ---- the JTAC ----------------------------------------------------------------------------------------------------------------

def coordinate_words(value, positive, negative) -> str:
    """42.2057 -> "north 42 degrees 12.342 minutes", the form of the card's position."""
    word = positive
    if value < 0:
        word = negative
    value = abs(value)
    degrees = int(value)
    minutes = (value - degrees) * 60
    return f"{word} {degrees} degrees {minutes:.3f} minutes"


def coordinates_line(sources) -> str:
    from dcs import mapping
    position = mapping.Point(sources.target[0], sources.target[1], sources.terrain).latlng()
    return f"The target is at {coordinate_words(position.lat, 'north', 'south')}, {coordinate_words(position.lng, 'east', 'west')}."


def friendly_lines(sources) -> list:
    """From where our troops come and where they stop, as the build really placed them."""
    troops = sources.friendlies
    if troops is None:
        return []
    target_x, target_y = sources.target
    start_x, start_y = troops["start"]
    stop_x, stop_y = troops["stop"]
    side = COMPASS_WORDS[compass(bearing(target_x, target_y, start_x, start_y))]
    metres = int(round(dist(target_x, target_y, stop_x, stop_y), -2))
    return [f"Our troops come from the {side} of the target.", f"Our troops stop about {metres:,} metres short of the target."]


def jtac_station(sources):
    package = sources.package
    entry = radio_entry(sources.plan, "JTAC")
    if not package.jtac or entry is None:
        return None
    facts = {}
    target_lines = []
    asset = sources.state.assets.get(package.objective.target_id)
    if asset is not None:
        target_lines.append(spoken(f"The target is {asset.name}"))
        target_lines.append(f"The target is {strength_word(asset.health)}.")
    add_fact(facts, "target", target_lines)
    home = sources.home
    facts["target_place"] = [f"The target is {place_from(clean_name(home.name), (home.x, home.y), sources.target)}.",
                             f"The target is {place_from('the bullseye', sources.bullseye, sources.target)}."]
    facts["coordinates"] = [coordinates_line(sources)]
    add_fact(facts, "friendlies", friendly_lines(sources))
    facts["laser_code"] = [f"The laser code is {package.jtac_laser_code}."]
    add_fact(facts, "air_defence", threat_site_lines(sources))
    return station(sources, "Jtac", "JTAC", entry.callsign, facts)


# ---- the sortie and the turn before ------------------------------------------------------------------------------------------

def flights_line(opening, rows) -> list:
    """rows: [(callsign, role in words)]. -> "With you are Colt 1 on SEAD and Dodge 1 on TARCAP." as a list of one line, or of none."""
    if not rows:
        return []
    names = []
    for callsign, role in rows:
        names.append(f"{callsign} on {role}")
    if len(names) == 1:
        return [f"{opening} {names[0]}."]
    return [f"{opening} {', '.join(names[:-1])} and {names[-1]}."]


def sortie_lines(sources) -> list:
    player = sources.player
    lines = [spoken(f"The task is {sources.package.objective.description}")]
    lines.append(f"The push is at {clock_words(sources.times['push'])}.")
    time_on_target = clock_words(sources.times["tot"])
    if player.role in (Role.STRIKE, Role.SEAD, Role.CAS):
        lines.append(f"The time on target is {time_on_target}.")
    else:
        lines.append(f"The time on station is {time_on_target}.")
    lines.append(f"Bingo is {sources.bingo} pounds and joker is {sources.joker} pounds.")
    tags = {}                             # callsign -> tag of the support patrols: they guard the tanker, the AWACS, a field or the boat
    for flight in sources.package.flights:
        if flight.tag:
            tags[flight.callsign] = flight.tag
    package_rows = []
    patrol_rows = []
    for row in sources.flight_rows:
        if row["you"]:
            continue
        callsign = row["callsign"]
        if callsign in tags:
            patrol_rows.append((callsign, TAG_WORDS.get(tags[callsign], row["role"])))
        else:
            package_rows.append((callsign, ROLE_WORDS.get(row["role"], row["role"])))
    lines += flights_line("With you are", package_rows)
    lines += flights_line("The patrols are", patrol_rows)
    return lines[:MAX_SORTIE_LINES]


def last_turn_lines(state) -> list:
    """The player's last flown sortie, from the newest history record."""
    if not state.history:
        return []
    record = state.history[-1]
    objective = str(record.get("objective", ""))
    if not objective:
        return []
    lines = [spoken(f"The last sortie was on day {record['day']}, {objective}")]
    if not objective.startswith(AIR_JOBS):
        lines.append(spoken(bda_text(float(record.get("target_damage", 0.0)))))
    for side, key in (("We", "blue_air_lost"), ("The enemy", "red_air_lost")):
        if key not in record:
            continue
        count = int(record[key])
        if count == 0:
            lines.append(f"{side} lost no aircraft.")
        else:
            lines.append(f"{side} lost {count} aircraft.")
    return lines[:MAX_LAST_TURN_LINES]


# ---- the file ----------------------------------------------------------------------------------------------------------------

def make(sources) -> dict:
    """The whole table of `SQE/radio.json`."""
    stations = [tower_station(sources, sources.home, "ATC", False), tower_station(sources, sources.divert, "DIVERT", True),
                awacs_station(sources), jtac_station(sources)]
    for tanker in tankers_of(sources):
        stations.append(tanker_station(sources, tanker))
    kept = []
    for table in stations:
        if table is not None:
            kept.append(table)
    player = sources.player
    result = {"version": VERSION, "sqe": sources.version,
              "you": {"callsign": player.callsign, "group": player.callsign, "aircraft": AIRCRAFT[player.aircraft].display, "jets": player.count},
              "stations": kept, "sortie": sortie_lines(sources)}
    last_turn = last_turn_lines(sources.state)
    if last_turn:
        result["last_turn"] = last_turn
    result["war"] = war_facts.block(sources.state)
    return result
