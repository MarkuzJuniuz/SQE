"""Radio plan: your fixed preset layout, filled with unique frequencies per mission.

    COMM1 (radio 1, UHF):  CH1 AWACS | CH2 TANKER | CH3 JTAC (if any) | CH4 2nd tanker (if any)
    COMM2 (radio 2, VHF):  CH1 FLIGHT | CH2 TOWER (VHF tower for Air Force jets at an airfield; UHF otherwise: Navy COMM2 tunes both) | CH3 DIVERT
    (v0.41.41, XO: the divert tower moved from COMM1 CH5 to COMM2 CH3; an Air Force jet gets the divert field's VHF tower, Navy its UHF)

Why it is built this way
- COMM1 entities are all UHF 225-399.975 so the F-14B(U) ARC-159 and the F-16C UHF radio can both tune them.
- The flight frequency is VHF so DCS (which puts a group's frequency on the first radio able to tune it)
  puts it on COMM2 CH1 and never overwrites a COMM1 preset. That is also why the tower is COMM2 CH2, not CH1 (v0.40.5).
- Only the player's own jet gets presets; AI aircraft ignore them.
"""
from __future__ import annotations
import random
from dataclasses import dataclass, field, replace
from dataclasses import dataclass as _dc
from . import callsigns
from .aircraft import AIRCRAFT
from .models import BaseKind


# Default radio presets (a dataclass default must be built by a function, so each layout gets its own dict).
def _default_comm1() -> dict:
    return {1: "AWACS", 2: "TANKER1", 3: "JTAC", 4: "TANKER2"}


def _default_comm2() -> dict:
    return {1: "FLIGHT", 2: "ATC", 3: "DIVERT"}


@dataclass
@_dc
class RadioLayout:
    """Your fixed preset layout. COMM1 CH3 (JTAC) and CH4 (second tanker) appear only when the mission has them."""
    comm1: dict = field(default_factory=_default_comm1)
    comm2: dict = field(default_factory=_default_comm2)
    optional: frozenset = frozenset({"JTAC", "TANKER2"})
    comm1_radio_id: int = 1
    comm2_radio_id: int = 2


# A10COMM2 (XO 2026-12-09, rig probe test-runs/A10COMM2): in DCS's A-10C II, mission radio 1 is the ARC-210 (VHF and UHF) and radio 2 the ARC-164 (UHF
# only). COMM1's entities (UHF) go on the ARC-164 and COMM2's VHF flight / tower / divert on the ARC-210, so the two radio numbers are swapped for these jets.
SWAPPED_RADIO_JETS = ("A-10C", "A-10C2")

# the radio names the card and the briefing print for a jet, when they are not plain "UHF" / "VHF"
RADIO_NAMES = {"A-10C": ("UHF ARC-164", "ARC-210, PRST"), "A-10C2": ("UHF ARC-164", "ARC-210, PRST")}


def layout_for(aircraft: str, layout: RadioLayout) -> RadioLayout:
    """The layout with the radio numbers this jet needs (the same channels; only which mission radio holds COMM1 and COMM2 changes)."""
    if aircraft in SWAPPED_RADIO_JETS:
        return replace(layout, comm1_radio_id=layout.comm2_radio_id, comm2_radio_id=layout.comm1_radio_id)
    return layout


@_dc
class RadioCfg:
    carrier_tacan: str = "74X"
    carrier_link4_mhz: int = 336


@dataclass
class RadioEntry:
    label: str          # "ATC", "AWACS", "TANKER1", ...
    mhz: float
    callsign: str = ""  # e.g. "Texaco 1-1"
    note: str = ""      # e.g. "TACAN 51X"


@dataclass
class RadioPlan:
    comm1: dict[int, RadioEntry] = field(default_factory=dict)
    comm2: dict[int, RadioEntry] = field(default_factory=dict)
    tacan: dict[str, str] = field(default_factory=dict)       # label -> "51X"
    package_flights: list[RadioEntry] = field(default_factory=list)  # info only (kneeboard)
    others_mhz: float = 130.0                                    # TOWERFREQ: the shared channel of the AI flights outside your package (no tower's)

    def where(self, label: str) -> str:
        """'COMM1 CH2' for a label, '' when the plan has no such entry."""
        for n, tbl in (("COMM1", self.comm1), ("COMM2", self.comm2)):
            for ch, e in tbl.items():
                if e.label == label:
                    return f"{n} CH{ch}"
        return ""

    def freq(self, label: str) -> float:
        for tbl in (self.comm1, self.comm2):
            for e in tbl.values():
                if e.label == label:
                    return e.mhz
        raise KeyError(label)


class FrequencyAllocator:
    """Unique, tidy (0.5 MHz grid) frequencies. Deterministic for a given rng."""
    UHF = (225.0, 399.5)

    def __init__(self, rng: random.Random):
        self.rng = rng
        self.used: set[float] = set()
        # TOWERFREQ (2026-12-11): every airfield tower of the map. A flight put on one hears that tower's traffic (rig test tower-1:
        # Viper 3's flight frequency 131.0 was Batumi Tower's). Avoided when the band has room, never a reason to fail.
        self.towers: set[float] = set()

    def reserve(self, mhz: float) -> None:
        self.used.add(round(mhz, 3))

    def avoid_tower(self, mhz: float) -> None:
        self.towers.add(round(mhz, 3))

    def pick(self, lo: float, hi: float, step: float = 0.5) -> float:
        n = int(round((hi - lo) / step))
        for _ in range(500):
            f = round(lo + self.rng.randint(0, n) * step, 3)
            if f in self.towers:
                continue
            if f not in self.used and not any(abs(f - u) < 1.0 for u in self.used):
                self.used.add(f)
                return f
        # v0.41.9: a busy band (support CAP from folded packages): any free channel on the grid, 0.5 MHz apart; first one that is no tower's
        for k in range(n + 1):
            f = round(lo + k * step, 3)
            if f not in self.used and f not in self.towers:
                self.used.add(f)
                return f
        for k in range(n + 1):
            f = round(lo + k * step, 3)
            if f not in self.used:
                self.used.add(f)
                return f
        raise RuntimeError("frequency pool exhausted")


def build_radio_plan(package, state, atc_mhz: float, rng: random.Random,
                     layout: RadioLayout, mcfg: RadioCfg, divert_mhz: float | None = None, divert_name: str = "", atc_vhf_mhz: float | None = None, divert_vhf_mhz: float | None = None,
                     tower_mhz: list | None = None) -> RadioPlan:
    alloc = FrequencyAllocator(rng)
    # TOWERFREQ: the map's tower frequencies, kept off the flight, package and support channels when there is room
    if tower_mhz:
        for mhz in tower_mhz:
            alloc.avoid_tower(mhz)
    alloc.reserve(atc_mhz)
    if divert_mhz:
        alloc.reserve(divert_mhz)
    if divert_vhf_mhz:
        alloc.reserve(divert_vhf_mhz)
    alloc.reserve(mcfg.carrier_link4_mhz)
    plan = RadioPlan()

    sup = {s.slot: s for s in package.support}
    tacans_used = {mcfg.carrier_tacan}
    for ch, label in layout.comm1.items():
        if label == "DIVERT":                      # old layouts only; the divert tower is on COMM2 now
            continue
        if label in layout.optional and not (package.jtac if label == "JTAC" else label in sup):
            continue
        f = alloc.pick(*FrequencyAllocator.UHF)
        s = sup.get(label)
        # S262 (Boss 2026-12-02): the card said "Shell 31-1" (the package number) while the group flies as "Shell 1-1": use the group's own flight number
        callsign = ""
        if s:
            callsign = f"{s.label} {callsigns.SUPPORT_FLIGHT_NO}-1"
        note = ""
        if label.startswith("TANKER") and s:
            tac = _free_tacan(tacans_used, rng)
            plan.tacan[label] = tac
            note = f"TACAN {tac} {s.refuel.title() if s.refuel else ''}".strip()
        if label == "AWACS" and s:
            note = "Picture / bogey dope"
        if label == "JTAC":
            callsign = f"Axeman {callsigns.jtac_number(package.number)}-1"
            note = f"Laser {package.jtac_laser_code}"
            plan.tacan.pop("JTAC", None)
        plan.comm1[ch] = RadioEntry(label, f, callsign, note)

    player = package.player_flight
    spec = AIRCRAFT[player.aircraft]
    flt = alloc.pick(*spec.comm2_band_mhz, step=0.5)
    for ch, label in layout.comm2.items():
        if label == "FLIGHT":
            plan.comm2[ch] = RadioEntry(label, flt, player.callsign, "Intra-flight")
        elif label == "DIVERT":      # Air Force COMM2 is VHF only: the divert field's VHF tower; Navy COMM2 tunes UHF too
            dv = divert_vhf_mhz if spec.service != "Navy" else (divert_mhz or divert_vhf_mhz)
            if dv:
                plan.comm2[ch] = RadioEntry("DIVERT", dv, divert_name[:14], "Divert tower")
        elif label == "ATC":         # an Air Force jet's COMM2 is VHF only: the field's VHF tower. Navy COMM2 tunes UHF too (and the carrier is UHF)
            vhf = atc_vhf_mhz if (atc_vhf_mhz and spec.service != "Navy") else None
            cv = state.bases[player.base_id].kind == BaseKind.CARRIER
            plan.comm2[ch] = RadioEntry(label, vhf or atc_mhz, note="Carrier control" if cv else "Tower")
    for f in package.flights:
        if f is player:
            continue
        plan.package_flights.append(RadioEntry("PKG", alloc.pick(*spec.comm2_band_mhz, step=0.5),
                                               f.callsign, f"{f.count}x {f.aircraft} {f.role.value}"))
    # TOWERFREQ: the AI flights outside your package shared a fixed 130.0, which is Gudauta Tower's (Caucasus). Drawn last, so the channels above stay as they were
    plan.others_mhz = alloc.pick(*spec.comm2_band_mhz, step=0.5)
    return plan


def _free_tacan(used: set, rng: random.Random) -> str:
    for _ in range(100):
        t = f"{rng.randint(30, 99)}X"
        if t not in used:
            used.add(t)
            return t
    raise RuntimeError("no free TACAN")


def apply_player_presets(unit, plan, layout) -> bool:
    """Write COMM1 and COMM2 presets onto one human aircraft (COMM2 CH1, the flight, is also set by group.set_frequency(); DCS writes the
    group frequency there whatever the preset says). Returns False when pydcs has no preset table for the jet (e.g. F-15C): set those by
    hand from the kneeboard."""
    try:
        if unit.radio is None:
            unit.set_radio_preset()
        for ch, e in plan.comm1.items():
            unit.set_radio_channel_preset(layout.comm1_radio_id, ch, e.mhz)
        for ch, e in plan.comm2.items():
            try:
                unit.set_radio_channel_preset(layout.comm2_radio_id, ch, e.mhz)
            except Exception:
                pass                                                  # a COMM2 without presets: the kneeboard has the frequency
        return True
    except Exception:
        return False
