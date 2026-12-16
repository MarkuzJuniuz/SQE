"""DCS-native callsigns (ids verified against what pydcs/DCS assigns per aircraft type)."""
GENERIC = {"Enfield": 1, "Springfield": 2, "Uzi": 3, "Colt": 4, "Dodge": 5, "Ford": 6, "Chevy": 7, "Pontiac": 8}
EXTRA = {
    "FA-18C": {"Hornet": 9, "Squid": 10, "Ragin": 11, "Roman": 12, "Sting": 13, "Jury": 14, "Joker": 15, "Ram": 16,
               "Hawk": 17, "Devil": 18, "Check": 19, "Snake": 20},
    "F-16C": {"Viper": 9, "Venom": 10, "Lobo": 11, "Cowboy": 12, "Python": 13, "Rattler": 14, "Panther": 15,
              "Wolf": 16, "Weasel": 17, "Wild": 18, "Ninja": 19, "Jedi": 20},
    "F-15E": {"Dude": 9, "Thud": 10, "Gunny": 11, "Mad": 12, "Trek": 13, "Sniper": 14, "Sled": 15, "Best": 16, "Jazz": 17, "Rage": 18, "Tahoe": 19},   # v0.41.358: pydcs F_15E.callnames, ids from 9 like the other types
    "A-10C": {"Hawg": 9, "Boar": 10, "Pig": 11, "Tusk": 12},
    "A-10A": {"Hawg": 9, "Boar": 10, "Pig": 11, "Tusk": 12},       # S103b: the same airframe names
    "A-10C2": {"Hawg": 9, "Boar": 10, "Pig": 11, "Tusk": 12},      # S103e
}
TANKER = {"Texaco": 1, "Arco": 2, "Shell": 3}
AWACS = {"Overlord": 1, "Magic": 2, "Wizard": 3, "Focus": 4, "Darkstar": 5}
# S262: the flight number every tanker / AWACS group flies with ("Shell 1-1"); the COMMS card uses the same, so the card says what DCS says on the radio
SUPPORT_FLIGHT_NO = 1
JTAC = {"Axeman": 1}             # the FAC task's callsign id
JTAC_NUMBER_MAX = 9              # DCS flight numbers go from 1 to 9; what it does with a higher one in a FAC task is not known here


def jtac_number(package_number: int) -> int:
    """JTACNAME: the number the JTAC calls himself by ("Axeman 3-1"): his package's number, or 1 when that is above 9. The FAC task and the COMMS card both use it."""
    if 1 <= package_number <= JTAC_NUMBER_MAX:
        return package_number
    return 1


def table(aircraft_key: str) -> dict:
    return {**GENERIC, **EXTRA.get(aircraft_key, {})}


def apply(group, name: str, flight_no: int, tbl: dict) -> list:
    """Set DCS callsigns on every unit: 'Springfield 1-2' = flight 1, aircraft 2. Returns the unit callsign strings."""
    out = []
    for i, u in enumerate(group.units, 1):
        u.callsign_dict = {1: tbl[name], 2: flight_no, 3: i, "name": f"{name}{flight_no}{i}"}
        out.append(f"{name} {flight_no}-{i}")
    return out
