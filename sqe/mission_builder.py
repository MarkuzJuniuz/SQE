"""Package -> SQE_Sortie.miz (terrain, date and airfields come from the campaign's theatre pack).

* Your flight (and wingmen) sit hot on the catapult/runway, or on the ramp / deck if you choose it (player_start.py); the F-14B(U) INS is pre-aligned.
* Every other friendly flight is already airborne and holds at MARSHAL until PUSH (a clock time; nobody waits for anybody).
* Enemy defenders are late-activated and arrive at the target at TOT +/- 1-2 minutes, from the ENEMY side.
* Tanker/AWACS sit well back from enemy bases with an HVAACAP; carriers always have escorts; coalition bases always have SAM/AAA.
* SAM sites and armor columns are single groups (a battery needs its radar and launchers in one group).
"""
from __future__ import annotations
import copy
import datetime
import hashlib
import math
import os
import random
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from dcs import action, condition, mapping, planes, task, triggers, vehicles
from dcs.translation import String
from dcs.mission import Mission, StartType
from dcs.point import PointAction
from . import theatres, weather
from dcs.unit import Skill
from dcs.unitgroup import VehicleGroup

from . import ai_landings, barcap, blue_commit, briefing as brief, callsigns, detection, f117, profiles, relief, runways
from . import seacheck as seac
from . import pydcs_patch
from . import threatmap as tm
from . import samtier
from . import missile_ranges
from . import f14_scheme
from . import bomb_needs, building_marks, vehicle_clump, fuze_settings, player_start, radio_facts, rio_bombs, rio_nav, rio_radar, turnpoints, wing_calls
from .aircraft import AIRCRAFT, F14_KEYS, JDAM_HOGS
from .words import strength_word

TUNE_PARAMS = {"F-16C": ("COMM1_FREQ",), "A-10C": ("UHF_FREQ",), "A-10C2": ("UHF_FREQ",), "FA-18C": ("COMM1_FREQ", "COMM2_FREQ"), "F-14BU": ("COMM1_FREQ", "COMM2_FREQ"), "F-14B": ("COMM1_FREQ", "COMM2_FREQ")}   # v0.41.215: the player's radios SQE can read (XO's probes 2026-10-28 / 30); the F-15C (FC3) has none
# S261: jets whose radio that holds the flight frequency (COMM2, the VHF band) SQE can read. The F-16C and A-10C carry it on the VHF radio, which reads nothing: no check, always tuned
FLIGHT_TUNE_READABLE = ("FA-18C", "F-14B", "F-14BU")
# TOWERCH2: jets whose COMM2 `data/sqe_radio_export.lua` can turn to CH2 (the A-10C II's COMM2 is its UHF radio, which cannot tune the VHF tower; FC3 jets have no cockpit to click)
TOWER_CH2_JETS = ("FA-18C", "F-14B", "F-14BU", "F-16C", "A-10C", "A-10C2")
AWACS_PICTURE_MIN_NM = 10      # AWACSREACH step 6a: the briefing says where the AWACS picture ends only when it ends at least this far short of the target (judgment call)
TUNE_BAND_MHZ = 0.05           # v0.41.215: tuned = within this much of the AWACS frequency (judgment call; the probe used 0.1)
from .debrief import Manifest, install_hook, site_targets
from .difficulty import Difficulty, ai_skill
from .fighter_stations import FighterStations, TARCAP_MIN, ESCORT_AFTER_TOT_S, TARCAP_AFTER_TOT_S, axis_station, ENGAGE_LEAD_S
from .support_caps import SupportCaps
from .red_air_picture import RedAirPicture, A2A_ZONE_NM
from .raid_spawns import RAID_MEET_LEAD_S, RAID_MPS, RAID_SUPPLY_UNITS, SUPPLY_BUILDINGS, RaidSpawns
from .dormant_sites import DormantSites
from .raid_sead import RaidSead
from .cas_ground import CasGround
from .site_layout import SiteLayout
from .site_spawns import SiteSpawns   # it reads SUPPLY_BUILDINGS, ENEMY_FIGHTERS, TRACK_RADARS and SEARCH_RADARS from this module (imports above look unused to pyflakes: keep them)
from .strike_tasks import StrikeTasks, DEAD_GATE_KM, SEAD_WAVE_KM, TRACK_RADARS, SEARCH_RADARS, KPH
from . import kneeboard
from .kneeboard import latlon, render_pages
from .loadouts import LoadoutLibrary, ENEMY_FIGHTERS, JSOW_FLIGHT_KITS, LASER_BOMB_JETS, PEN_REACH
from .models import SEAD_AIMS, AssetKind, BaseKind, ObjectiveType, Role, tag_label, task_label
pydcs_patch.install()           # v0.41.66: pydcs's scattered formation could loop forever and freeze a build (sqe/pydcs_patch.py)

TARCAP_LEAD_S = 120           # v0.41.115 (was 0; XO 2026-10-22: fighters in first, BMS-style): a TARCAP arrives this long before the first flight it covers. 2 min, not
                              # v0.41.0's 5-minute head start, which let the SA-10 kill six waiting Eagles (judgment call). v0.41.1 had it arrive WITH the HARM shooters.
FIELD_DETECT_NM = tm.FIELD_DETECT_NM   # an alert field scrambles when blue comes within this of the field (less for fields close to the fight)
RUNWAY_HALF_LEN_M = 2600.0    # v0.41.48: ground groups keep out of a corridor this far either side of the airfield reference point along each runway heading (pydcs has only the heading; judgment call, long enough for the longest Caucasus strips)
PARKED_MAX = 8               # v0.41.297 (XO 2026-11-05: a counter-air strike has nothing to hit, the ramp is empty): at most this many parked jets (v0.41.324: real units, was 12 statics) stand on the target field's ramp. Judgment call: a statics-count cap for VR; the wing's true strength stays in the state (a static costs `wreck_static_weight` of a unit)
DORMANT_WEIGHT = 0.0             # S89 (XO 2026-11-17): the share of an ADDED group's units that `max_units` counts: 0 = the limit ignores them. Only the groups added after the mission is built as before (S89 C blue fields, S89 F red EWR / SAM extras) are tagged; the belt and supply guards of B1 / B2 count whole, exactly as with the setting off
WAKE_MARGIN_NM = 8              # S89 B1 (XO 2026-11-16): a dormant SAM site's wake ring is its engagement ring plus this, so the woken radars reach the player's RWR before engagement range
DORMANT_SLEEP = True            # S89 E (plan 7.3, XO 2026-11-16): a woken dormant group goes back to AI OFF 30 s after no enemy unit is in any zone that covers it, and wakes again (AI ON) when one enters. False = stage B / C exactly (woken groups stay awake). Read at build time by `_wire_dormant`
DORMANT_SLEEP_MAX_TRIGGERS = 400  # S89 E judgment call (XO prompt): the most continuous triggers the sleep rules may add to one mission (2 + 2 per covering zone, per group); groups further from the route than the cap allows stay awake once woken
S89_LOG = os.environ.get("SQE_DEBUG") == "1"  # S132 (XO 2026-11-21): the wake / sleep log lines and the 10 s tick in dcs.log (`_s89_log`, `_s89_tick_lua`), only for a run with the environment variable SQE_DEBUG=1 (performance tracking); a normal install never writes them. Read at import. False = no log action at all
BLUE_AAA_NM = 3                 # S89 C (plan 7.2): a blue airfield AAA group's wake ring (the guns reach about 3 nm); judgment call, plus WAKE_MARGIN_NM
SOFT_WAKE_NM = 10               # S89 B2 judgment call: a dormant soft site / garrison has no `RANGE_NM` (a Shilka reaches 3 nm, the rest is armour with MANPADS); its wake ring is this plus WAKE_MARGIN_NM
BARCAP_DETECT_NM = 50           # S89 B1 judgment call: a fighter radar on a fighter-size target sees 40 to 60 nm (from memory); the same figure as tm.FIELD_SAM_DETECT_NM
RUNWAY_HALF_WIDTH_M = 120.0   # ...and this far either side of the centreline (runway about 45-60 m wide plus a margin; judgment call)
SCRUB_POINT_NM = 20           # v0.41.223: a package flight's SCRUB point (where a scrubbed flight goes first) sits this far from its home field, on the bearing of its route's last point (the same shape as the stand-off ABORT point)
BLUE_BASE_DEF_SKILL = "Excellent"   # v0.41.222 (XO 2026-10-31): blue's base Patriot / HAWK / AAA are always the top DCS skill, whatever the Blue skill setting or the level says. Why: under "level" they were left at pydcs's Average while red's sites run at the level's skill (High on L3), and XO saw them barely fire. Judgment call (no public figure for operator quality).
# S155 (XO 2026-11-22, test T1fix Caucasus): TARCAP 15 -> 5. With 15 nm the loop (DCS overshoots CAP2 by 8 to 13 km) took the TARCAP 36 km from its station for about
# 9 minutes a lap, away through most of the strike window. 5 nm keeps it within about 15 to 20 km and about 4 minutes a lap. Judgment call; 5 is also cap2_point's floor.
CAP_SPREAD_NM = {"TARCAP": 5, "ESCORT": 10, "SWEEP": 20,
                 "BASE_BARCAP": 25, "CARRIER_BARCAP": 30, "HVAACAP": 20, "TKR_HVAACAP": 20, "FLEET_ALERT": 10}   # S9 (v0.41.350): the support CAPs, used by support_caps (judgment calls, no public figure); Phase 8 (v0.41.349): the race-track leg from CAP1 (the station) to CAP2, across the threat axis. Judgment calls: no public leg length found (FAA anchor tracks of about 50 nm are civil)
STATION_EGR_NM = 10.0         # S267 (XO 2026-12-02: "Put EGR on every flight that is player flyable ... just for the unlimited fuel trick"): a station flight's EGR lies this far along its leg home from the station, so unlimited fuel comes back as it leaves (judgment call: just clear of the race-track)
CAP2_ROOM_NM = 8            # Phase 8: CAP2 must have at least this much SAM room (nm to the nearest SAM ring), or as much as the station itself has when that is less (8 is the cover circle's own floor)
TARCAP_BEHIND_NM = 8          # v0.41.43 (16; v0.41.115: 8, XO 2026-10-22: it sat 56 nm from red's patrols, too far to snipe): with a JSOW flight the TARCAP holds this far behind the JSOW launch point, further back (stepped) until it is outside live medium-range SAM rings (judgment call)
TARCAP_FWD_NM = 20           # v0.41.120: the TARCAP's engage circle tries to reach this far past its station toward red (judgment call: red's alert pairs held 24 nm from the station in XO's 2026-10-23 run)
TARCAP_NEAR_STRIKE_NM = 22   # S231b: only for a type with no measured missile range (`missile_ranges.station_nm`). v0.41.181 (XO 2026-10-28): a STRIKE package's TARCAP holds this far from the shooters' middle (was 26 for all); judgment call: it protects the package, it does not hunt red's patrols
TARCAP_FWD_CAS_NM = 10      # v0.41.181: engage reach past the station for a CAS / strike package's TARCAP (20 for SEAD / DEAD, unchanged); judgment call from two CAS runs where the Eagles pushed out into red's scrambles and lost 9-10 to R-27ERs
TARCAP_FWD_STRIKE_NM = 12
TARCAP_NEAR_NM = 18          # S231b: only for a type with no measured missile range (`missile_ranges.station_nm`). v0.41.168 (XO 2026-10-27: 16, the TARCAP dived into red's BARCAP swarm; 26 is a judgment call between the old 16 and the 56 nm that was too far to snipe). v0.41.118: ...then it moves in toward the middle of the shooters' launch points until it is this far from it (judgment call: AIM-54 / AIM-120 reach covers the HARM point from there; still outside the SAM rings and TARCAP_BEHIND_NM from the JSOW point)
ESCORT_AT_EXPOSED = True     # S121 (XO 2026-11-20, run 2026-11-20_00-29-13: one red Su-27 pair shot down six SEAD F-16s while the package escort stood about 45 km away behind the JSOW flight): the package escort of a SEAD / JSOW package holds ESCORT_BEHIND_NM behind the shooters' launch point nearest red's patrols (the SEAD flights on the red side), not behind the JSOW point. False = the old station (behind the JSOW point)
ESCORT_BEHIND_NM = 8          # v0.41.42: a package escort in a Standoff DEAD stations itself this far behind the JSOW flight's launch point (judgment call)
ESCORT_FOLLOWS = False      # T7 (XO decides): OFF after five server runs (T4fix, S165, S168, T7 rounds 1 and 2): the follow escort never flew with its leader (it never went near its MSHL / PUSH points, flew its own curve at 11,000 m and 570 to 700 kt, was 56 to 62 nm from the strikers by t=540 and died to the Sukhumi Buk there); a smaller `Escort` engagement distance and a hold until the lead was airborne changed nothing. False = the station escort. Was True: S138a (v0.41.547, XO 2026-11-21): the AI package escort of a plain STRIKE / CAS package flies WITH the lead striker (DCS Escort task, the strikers' push time, no station race-track) and fights what comes within its class's reach of them, up to the strikers' egress. False = the station escort (S137's tethered circle). Judgment call; XO flies it
TARCAP_PKG_ZONE_NM = 15       # UNUSED since S137 (v0.41.546: the strike / CAS TARCAP circle is tethered round the strikers, full reach); was, v0.41.185 (XO 2026-10-28: the CAS / strike TARCAP goes maverick): the circle of a CAS or strike TARCAP is this big and does not reach out to the BARCAP circle (judgment call)
TARCAP_COVER_MAX_NM = 45      # S157: 35 -> 45 (the F-14's cover reach). v0.41.42: the TARCAP / escort circle round the shooters' launch points is at most this big (judgment call; was 20 nm wanted, moved off every SAM)
# S45 (XO 2026-11-11: "make the F-14B(U) a special case ... just depend on the Phoenix's range"; he also asked for the player's Tomcat waypoints to sit further out). The Tomcat's TARCAP / escort
# station sits this much further from the fight than the Eagle's and the engage circle of a hunting TARCAP is the Phoenix's reach, not the AIM-120's. Judgment calls, no public figure fixes them:
# the longest test Phoenix shot was 110 nm at a Mach 1.5 drone (1973, secondary sources), the AIM-120's reach is about 60 to 70% of the Phoenix's (forum estimate), and DCS's Mk47 does not
# loft inside about 21 nm, so a station 18 nm from the shooters (TARCAP_NEAR_NM) puts the first shots inside the Phoenix's weak zone; 12 nm more puts the bandits 30 nm and more out. Firmness: low.
STAND_BACK_NM = {"F-14BU": 12, "F-14B": 12}
# S157 (XO 2026-11-22, test T1fix3 Syria: in 11 of 12 fights the red shooter fired from 13 to 31 nm while outside every blue engage circle, so the blue fighters
# were not allowed to attack and kept cruising): the blue cover fighters' engage reach (station and transit circles). Red keeps A2A_ZONE_NM. Judgment calls:
# the R-27ER first shots seen were 36 to 58 km (19 to 31 nm); 40 nm lets a long-range shooter start its attack before that.
COVER_REACH_NM = {True: 40, False: 30}      # long-range air-to-air shooters (LONG_RANGE_A2A) / the rest
COVER_REACH_F14_NM = 45
COMMIT_ALL_MISSION_S = 10 ** 6       # S160: a commit window with no end of its own (the group's own route ends it)
TARCAP_BARCAP_OVERLAP_NM = 4  # v0.41.138: the TARCAP circle reaches this far (less 2 nm of margin) inside the nearest BARCAP circle, so there is no unguarded strip between them (judgment call: a few miles so a bandit crossing from one to the other is always inside one)
COVER_ZONE_NM = 20            # v0.41.0: a TARCAP / escort engages inside this circle round the package's launch points (where the shooters are)
SLAM_AIMS = 2                # v0.41.309: aim points (buildings) of a SLAM-ER launch, a missile each per jet's two (the Standoff Strike kit carries two AGM-84H a jet)
SLAM_ATTACK_S = 240           # the SLAM-ER launch window after the launch point's ETA, then return fire. Was 90 (v0.41.309; XO's run fired its four in 20 s). v0.41.362: 240 (judgment call): XO's run 2026-11-10 22-33-46 reached the SLAM point about 95 s after the window closed, the marshal exit costing about 55 s; 240 is that plus margin. The JSOW window is 240 too
LATE_ATTACK_S = 600           # v0.41.16: an AI strike flight drops only within this of its TOT
PERSON_WING_LATE_S = 1800     # a person's AI wingmen drop within this of the planned TGT time: a person keeps looser time than an AI flight (judgment call)
RAMP_CLUSTER_M = 250          # v0.41.328: the parking slots this close to the ramp middle give the pass its heading (judgment call: the parked jets stood in about 300 m)
RUNWAY_AIM_STEP_M = 500        # UNUSED in effect since S138b (v0.41.548: one aim point, offset 0); was, S70: an AI runway strike's plain Bombing aim points lie this far apart along the runway axis, about the airfield reference point (judgment call: inside the hook's 2,600 m half-length rectangle, a few hundred metres apart so the bombs make separate craters)
RAMP_AXIS_MIN_M = 150          # v0.41.326: a ramp line shorter than this is bombed from any heading (judgment call)
CV_PATTERN_NM = 6             # v0.41.72: an AI carrier flight within this of the boat...
CV_PATTERN_S = 90             # ...for this long (about two laps of the pattern) is recovered
CV_RECOVER_NM = 10            # v0.41.17: AI carrier flights (and your wingmen) are recovered this far from the boat instead of joining the deck queue
CV_RCV_NM = 30            # v0.41.127 (XO 2026-10-23: F-14s flew 65 nm home at 2,000 ft): a flight going home to the boat keeps its height to a point this far out, then descends (judgment call)
CV_RCV_FT = 10000         # ...and crosses that point at this height (the Marshal stack is lower; judgment call)
RCV_NM = 8                    # v0.41.10: an AI flight's recovery entry point, this far from its field...
UNDER_MARGIN_FT = 500          # S140d2: a leg flown under a ring is this far under the ring system's floor height (`profiles.ENVELOPE`); XO's SA-5 probe: nothing at 500 ft, 20 nm at 5,000 ft. Judgment call
UNDER_MIN_FT = 300             # S140d2: and never lower than this above the ground (radio altitude). Judgment call
UNDER_BRACKET_NM = 20.0        # S140d2: the descent before the ring and the climb after it take this far (the S33 / LOW tier use 30); a leg without the room keeps its detour
LOW_NM_FUEL = 1.5              # S140d2: a nm flown low counts this many route nm against the fuel budget (no fuel figure for a low leg exists in `profiles` or `routes`: `PENALTY["low"]` is a risk score). Judgment call
HOME_SAM_VARIANTS = ("SA-15", "SA-8", "SA-19", "SA-9", "AAA", "MANPAD")     # S33 (XO 2026-11-11): the short-range air defence an AI fighter's way home stays high over
HOME_RING_MARGIN_NM = 3.0     # ...its ring (threatmap.RANGE_NM) plus this counts as touching the leg (judgment call, the same size as the CAS DEAD rule)
HOME_FLOOR_MARGIN_FT = 4000   # ...and the leg stays this far above the highest ceiling (profiles.ENVELOPE) among the rings it crosses (judgment call: Tor 20,000 -> 24,000 ft)
HOME_FLOOR_NAME = "HFLR"      # ...at one point named so (no other code looks for it)
RCV_SPREAD = (0, 30, -30, 60, -60)    # ...on its own bearing (degrees off the way it comes home), by stack slot
SA10_REACH_NM = samtier.get("SA-10", "fighter_nm")            # v0.41.14: the farthest an SA-10 fired at our jets in the runs (54-57 km); S90 P4: per umbrella system in samtier.SYSTEMS
SWEEP_AFTER_TOT_S = 120       # v0.41.13: a sweep holds until 2 min after the first package it covers is over the target
HOMEWARD_ENGAGE_NM = 20       # v0.41.5: after its hold a TARCAP / escort / sweep still engages air within this of itself on the way home
from .packages import LONG_RANGE_A2A     # the long-range shooters; F-16 and F/A-18 are secondary air-to-air
RAID_RUSH_KTS = 500         # v0.41.256: the raid SEAD flies at least this fast to its HARM point (judgment call: a loaded Hornet's cruise-to-dash; XO: as fast as they can)
RAID_F14_HOLD_FT = 30000    # v0.41.256 (XO 2026-11-03): the F-14 raid CAP holds high, where a jet burns least and a Phoenix leaves with the most energy (judgment call; fuel flow not checked)
RAID_F14_DASH_FT = 35000    # ...and crosses high
RAID_F14_HOLD_KTS = 300     # ...at an endurance speed while it waits
RAID_F14_DASH_KTS = 500     # ...and dashes at this speed once the gate opens (judgment call; v0.41.286 XO 2026-11-04: was 650, "shouldn't be gas-guzzling in afterburners all the way", and the intercept point is now short of the mountains, so the lane is shorter)
RAID_OTHER_DASH_KTS = 500   # v0.41.286: was 600 (see RAID_F14_DASH_KTS). v0.41.265: the Hornets and Eagles that dash with them (judgment call; the F-14 is the fastest of the three at altitude)
RAID_SEAD_LEAD_S = 240      # v0.41.256: the raid SEAD's HARMs land this long before the interceptors are due on station (judgment call; v0.41.255 had 180)
RAID_SEAD_DONE_S = 150      # v0.41.283 (XO 2026-11-04): when the player is not the raid SEAD flyer the SEAD is already done: its HARMs landed this long before the mission starts (judgment call)
RAID_SCRIPT_KILL = 0.5      # (OLD SAVES ONLY since v0.41.357: a carrier raid with a prep record, `extra["prep_rec"]`, has no scripted result, see `_raid_prep_standing`) ...and this share of the live site's launchers and vehicles is destroyed at second 2, with all its tracking radars (a scripted result; judgment call)
RAID_PLAYER_WAIT_S = 300    # v0.41.284 (XO 2026-11-04: "it's unrealistic if red will wait forever"): when the player flies the raid SEAD, red's raiders spawn this long after his HARMs, the radars dead or not (judgment call; "5 minutes?")
RAID_DASH_WAIT_S = 180      # v0.41.256: the interceptors cross this long after the HARMs if the tracking radars are not all dead by then (judgment call)
RAID_HEAD_S = 300         # v0.41.278 (XO 2026-11-04: "intelligence is intelligence. Must've put two and two together"): the AI interceptors of the fleet-defence raid spawn this far along their route, as if they had launched this long before the mission began. A player's flight is not moved. Judgment call: ~50 nm at the dash speed; 0 = they start at the field
RAID_SAM_RESERVE = 50    # v0.41.291 (XO 2026-11-04: spawn every red SAM, "trim the furthest when over budget"): the carrier-defence setpiece's extra SAM sites stop this many units short of the limit, so the relief sorties, standby pairs and wrecks built after them still fit. Judgment call from probes: the old build spent 36 to 50 units after its SAMs.
RAID_F14_HOLD = False     # v0.41.276 (XO 2026-11-04: "the interceptors should just fly fast and bend away from SAMs"): False = the fleet-defence F-14s and F-15s have no HOLD and no gate: they leave at the start, fly the SAM-bending lane at the dash speed and wait on the intercept point. True = the v0.41.256 hold-then-dash with the SEAD gate.
COVER_ONSTATION_S = 120      # S141a (XO 2026-11-22: "on station 120 s before the first striker's IP"): a TARCAP / station escort is on its station this long before the first ground-attack flight of its package reaches its first protect point (IP, HARM / JSOW / SLAM / REL point or TGT). Doctrine: the cover is on station before the strike group enters the threat area (JP 3-01, from memory, firmness medium). Judgment call (180 was proposed).
COVER_LEAD_MAX_S = 900        # S141a: judgment call: the cover never pushes more than this ahead of its old push (`TARCAP_LEAD_S` via `stagger`), so a far station cannot drag a TARCAP out of the marshal by half an hour
OVERWATCH_BACK_MAX_NM = 20    # S231b: only for a type with no measured missile range (`missile_ranges.station_nm`). S141b (XO 2026-11-22: "at most 20 nm behind the package point"): a TARCAP / station escort holds on red's line into the package, at most this far behind the protect point nearest red (+ STAND_BACK_NM for the F-14); beyond it, the old station. About the AIM-120's head-on reach at altitude (20 to 30 nm, public figures, firmness medium): a point further back cannot cover the package. Judgment call.
STAGGER = {Role.SWEEP: -90, Role.ESCORT: -90, Role.SEAD: -60, Role.TARCAP: -TARCAP_LEAD_S}      # seconds relative to the strikers' push (BMS-style)


SEAD_ENGAGE_NM = 30            # a SEAD flight, or a fighter held at its stand-off point, engages only what is within this of that point
DEAD_SEAD_LEAD_S = 300         # in a DEAD package the SEAD flight is on the site this long before the DEAD flight
JSOW_TRAIL_S = -30             # v0.41.195 (XO 2026-10-29: SEAD and DEAD should fire as one salvo, JSOWs a few seconds after the HARMs; the HARMs, being faster, draw the SAMs' attention first): was 120. In his run the JSOWs began launching 150-200 s after the HARMs (HARMs 545-682 s, JSOWs 752-904 s), so the push moves 150 s earlier (negative = ahead of the SEAD push). A judgment call from one run; retune after the next. v0.41.11 (below) is why it was 120: a Standoff DEAD's JSOW flight pushes this long after its HARM shooters, so it reaches SA-10 range once the
                               # HARMs have landed (about 2 min of flight). Was 0 (together): the v0.41.10 run, the SA-10 fired at the JSOW jets while the HARMs were in the air
                               # (on two axes), the HARMs go first, the JSOWs land a few minutes later on a radar that is dead or has shut down.
                               # v0.39.19 had the JSOW flight 160 s ahead so the WEAPONS would land together: it went in alone and died (v0.39.19 run, Viper 2).
SEAD_LEAD_S = 90               # S38 (XO run 2026-11-11 16-53: the SEAD came 5.4 min ahead of the strikers, no radar was up, it left, SA-11 + Tor killed the strikers): in a STRIKE / CAS package the SEAD's HARM point is timed to this long before the strikers' time over target, not to the push. Judgment call: the HARMs go as the strikers commit and the SAMs come up on their approach (JP 3-01 / JP 3-09: SEAD works the window the package is in; no public figure for the lead)
SEAD_WINDOW_S = 120            # S38: ...and the SEAD stays on station (orbit at the HARM point) until the last striker's time over target plus this, its ARM tasks live for the whole window. Judgment call
SEAD_REACH_MARGIN_S = 45       # S86 (XO run 2026-11-14 10-11, Nalchik runway strike: the SEAD's HARMs landed 265 s after a crater jet was shot down): the HARMs are down on the covering site(s) this long before the strikers first cross the site's reach (AVOID_NM), not before their time over target (JDAM carriers release 3 min before it and the SAM engages them earlier still). Judgment call; no public figure
SEAD_IMPACT_S = 30             # S86: from the SEAD's arrival at its HARM point to the HARMs' impact on the site (measured in that run: point reached about t=1620, impacts t=1648 to 1651; the first HARMs go from about 15 km before the point). One run, judgment call
SEAD_HOLD_KTS = 350            # S38: the SEAD's orbit speed at the HARM point (the attack speed would make the circle huge). Judgment call
A2G_ROLES = (Role.STRIKE, Role.SEAD, Role.CAS)
NATIVE_ECM = {"F-15C"}         # jets with a jammer that switch DCS's ECM on over the attack leg (the ECM script counts the F-15C too since v0.40.9)
AAM_WEAPONS = 264241152       # DCS weapon flags: air-to-air missiles (a Fighter Sweep's RTB when out of ammo)
# DCS weapon flags for "RTB when out of ammo": bombs (guided, iron, cluster), air-to-ground missiles (HARM, JSOW, Maverick) and rockets.
# Not guns and not air-to-air missiles, so a flight goes home once its air-to-ground load is gone.
# S258 (rig 2026-12-07): the F-14B got AWACS tracks on its TID on the frequency its own kneeboard lists for that AWACS
LINK4_AWACS_LINE = ("Link 4 (the AWACS picture on the TID): the AWACS frequency is on your jet's kneeboard page TACTICAL DATALINK SYSTEMS. "
                    "Set it on the DATA LINK panel (ON, TAC).")
A2G_WEAPONS = 14 | 240 | 768 | 4161536 | 30720
# Air-to-ground jets whose loadouts carry radar missiles (AIM-120, AIM-54; checked in loadouts.py): after the attack they may shoot back.
ECM_READ = {"F-16C", "A-10C", "A-10C2"}      # jets whose jammer `data/sqe_ecm_export.lua` can read (both A-10C keys fly DCS's A-10C II)
SHOOTS_BACK = {"F-16C", "FA-18C", "F-14BU", "F-14B", "F-15E"}
WINGCALL_JETS = SHOOTS_BACK | {"F-15C"}        # WINGRANGE / WINGBRACKET: every loadout of these carries radar missiles (checked in loadouts.py 2026-12-10)
RELIEF_BACK_NM = 12            # v0.41.78: a relief sortie appears this far behind its station (toward its base) and flies up to it (judgment call)
RELIEF_ON_STATION_NM = 5       # GUARDROT: a relief counts as on station within this distance of its orbit point; then the pair it relieves goes home (judgment call: well inside RELIEF_BACK_NM)
# GUARDROT: the mission-start function the support CAPs' orbit tasks stop on (`_chain_rotation`). A late-activated relief not yet active, or one shot down, never counts.
RELIEF_ON_LUA = """-- SQE GUARDROT: is a relief sortie on its station yet? (the pair it relieves stays until it is)
function SQE_RELIEF_ON(name, x, z, radius)
  local group = Group.getByName(name)
  if group == nil or not group:isExist() then return false end
  for _, unit in ipairs(group:getUnits()) do
    if unit:isExist() and unit:isActive() then
      local point = unit:getPoint()
      local dx = point.x - x
      local dz = point.z - z
      if dx * dx + dz * dz <= radius * radius then return true end
    end
  end
  return false
end
"""
# S276 / S277: the DCS start type behind each choice of Field Start and Carrier Start
PLAYER_START_TYPES = {player_start.RUNWAY: StartType.Runway, player_start.HOT: StartType.Warm, player_start.COLD: StartType.Cold}
# The hook keeps AI groups off your runway until you have taken off, but not for ever: PRWY_HOLD_S into the mission, or PRWY_HOLD_AFTER_S past your
# planned take-off when that is later (S276: a cold start can run past 15 minutes). Both are judgment calls.
PRWY_HOLD_S = 900
PRWY_HOLD_AFTER_S = 600
# WINGAB (XO 2026-12-05 decisions): your AI wingmen fly with DCS's Restrict Afterburner option (option 16) in transit. Free on the takeoff roll and the
# catapult stroke, ON once every wingman is airborne (a mission script, not a waypoint), OFF at the IP (CAP1 on a route with no IP), ON again at EGR.
# Set whether or not AI unlimited fuel is ticked. Why: in S263's all-AI runs Two had burned about 10% more fuel than the lead by the IP (AB bursts holding formation).
WINGAB_ON = True
WINGAB_CHECK_S = 3             # how often the script looks whether the wingmen are airborne (judgment call: the join takes minutes, 3 s is soon enough and cheap)


def wingab_lua(group_name, wing_names, give_up_s, off_s=None, on_s=None, check_s=WINGAB_CHECK_S) -> str:
    """WINGAB: the mission script for one player group. It waits until every wingman (units 2..n, never the human lead) is in the air, then sets
    PROHIBIT_AB on the group's controller and on each wingman's own controller (each call in a pcall), once. It gives up at `give_up_s` (mission
    seconds: the planned IP / CAP1 time), so it can never undo the IP's OFF. `off_s` / `on_s`: a switch whose waypoint the jet's waypoint scheme
    dropped (the plain F-14B keeps 3 points), done at that point's planned time instead."""
    names = []
    for name in wing_names:
        names.append('"' + str(name).replace("\\", "\\\\").replace('"', '\\"') + '"')
    lines = [
        "-- SQE WINGAB: your AI wingmen keep out of the afterburner in transit (free on the takeoff roll and from the IP to EGR)",
        "do",
        '  local group_name = "' + str(group_name).replace("\\", "\\\\").replace('"', '\\"') + '"',
        "  local wing_names = { " + ", ".join(names) + " }",
        "  local give_up = %d" % int(give_up_s),
        "  local check = %d" % int(check_s),
        "  local function set_burner(prohibit)",
        "    local group = Group.getByName(group_name)",
        "    if group ~= nil then",
        "      pcall(function() group:getController():setOption(AI.Option.Air.id.PROHIBIT_AB, prohibit) end)",
        "    end",
        "    for _, name in ipairs(wing_names) do",
        "      local unit = Unit.getByName(name)",
        "      if unit ~= nil then",
        "        pcall(function() unit:getController():setOption(AI.Option.Air.id.PROHIBIT_AB, prohibit) end)",
        "      end",
        "    end",
        "  end",
        "  local function airborne_check(_, now)",
        "    if now > give_up then return nil end",
        "    local seen = 0",
        "    local on_ground = 0",
        "    for _, name in ipairs(wing_names) do",
        "      local unit = Unit.getByName(name)",
        "      if unit ~= nil and unit:isExist() then",
        "        seen = seen + 1",
        "        if not unit:inAir() then on_ground = on_ground + 1 end",
        "      end",
        "    end",
        "    if seen == 0 or on_ground > 0 then return now + check end",
        "    set_burner(true)",
        "    return nil",
        "  end",
        "  timer.scheduleFunction(airborne_check, nil, timer.getTime() + check)",
    ]
    if off_s is not None:
        lines.append("  timer.scheduleFunction(function() set_burner(false) return nil end, nil, %d)" % int(off_s))
    if on_s is not None:
        lines.append("  timer.scheduleFunction(function() set_burner(true) return nil end, nil, %d)" % int(on_s))
    lines.append("end")
    return "\n".join(lines) + "\n"


SPAWN_SEP_M = 2000           # airborne flights never appear closer than this to each other (same height band, same minute)


def cover_reach_nm(aircraft) -> float:
    """S157: how far (nm) a blue cover fighter (TARCAP, station escort, sweep) may engage: the F-14 COVER_REACH_F14_NM, a long-range shooter COVER_REACH_NM[True], the rest COVER_REACH_NM[False]."""
    if aircraft in F14_KEYS:
        return COVER_REACH_F14_NM
    if aircraft in LONG_RANGE_A2A:
        return COVER_REACH_NM[True]
    return COVER_REACH_NM[False]


def carrier_heading(x, y, prefer):
    """A heading with 120 nm of open sea ahead (and 8 nm off the coast all the way), nearest to `prefer`. None if there is none."""
    for d in (0, 15, -15, 30, -30, 45, -45, 60, -60, 75, -75, 90, -90, 120, -120, 150, -150, 180):
        h = (prefer + d) % 360
        if seac.clear_run(x, y, h, 120 * NM, 8 * NM):
            return h
    return None


def carrier_station(state, b, tx, ty, min_enemy_nm) -> tuple | None:
    """Where the carrier sits for a sortie against (tx, ty): slid back along the line of retreat (up to 60 nm, swinging up to 110 degrees)
    onto open water, at least min_enemy_nm from the target and every enemy fighter base. (x, y, heading), or None = it stays home.
    The mission builder moves the carrier here; the planner uses the same spot to time the carrier's SEAD packages (v0.39.22)."""
    enemies = tm.fighter_bases(state)
    need = min_enemy_nm * NM
    away = (bearing(b.x, b.y, tx, ty) + 180) % 360
    for nm in range(0, 66, 10):
        for da in ((0,) if nm == 0 else (0, 25, -25, 50, -50, 80, -80, 110, -110)):
            x, y = offset(b.x, b.y, away + da, nm * NM)
            if not seac.open_water(x, y, 25 * NM):
                continue
            if dist(x, y, tx, ty) >= need:
                far_from_enemies = True                       # at least `need` from every enemy field
                for enemy_x, enemy_y in enemies:
                    if not dist(x, y, enemy_x, enemy_y) >= need:
                        far_from_enemies = False
                        break
                if far_from_enemies:
                    h = carrier_heading(x, y, away)
                    if h is not None:
                        return (x, y, h)
    return None


def other_package_name(title, description) -> str:
    """Kneeboard page 3, OTHER PACKAGES: the package's name as the Missions list shows it, then what it does, without saying a word twice.
    "Standoff DEAD" + "Standoff DEAD: destroy ..." -> the description alone; "Base Defense: Intercept" + "Intercept a raid ..." -> "Base Defense: Intercept a raid ..."."""
    if description.lower().startswith(title.lower()):
        return description
    title_words = title.split(" ")
    last_word = title_words[-1]
    first_word = description.split(" ")[0]
    if len(title_words) > 1 and last_word.lower() == first_word.lower():
        return " ".join(title_words[:-1]) + " " + description
    return f"{title}: {description}"


def _has_untagged_flight(package) -> bool:
    """True when the package has at least one flight that is not a standing-patrol (tagged) flight."""
    for flight in package.flights:
        if not flight.tag:
            return True
    return False


# FOURSHIP (XO 2026-12-06, Q1/1: "Second AI element"): the second element of a strike on a supply site pushes this long after the first. JUDGMENT CALL, no public figure
# found for the gap: it keeps the elements apart over buildings 55 to 120 m apart (the first element's bombs land and their fragments fall before the second
# element arrives; from memory, not checked: a 2,000 lb bomb's fragments stay dangerous out to about 1 km and take some seconds to fall), and it is short enough that the site's guns
# cannot reset between them.
ELEMENT_GAP_S = 60

# RUINBLAST: how far past a ruin's spread a ground unit or static keeps the ruin's scripted blast off (smoke and fires only then). JUDGMENT CALL, not
# measured in DCS: the blasts are 40 to 120 kg (`_add_ruin` pw); from memory, a charge that size wrecks a vehicle within a few tens of metres; 60 m
# keeps a margin while a ruin with nothing near it keeps its bang.
RUIN_BLAST_CLEAR_M = 60


def stagger(package, role) -> int:
    """SEAD leads the strikers by five minutes in a DEAD package (the radars must be blind before the DEAD flight commits); the sweep and the
    escorts keep their usual 30 s spacing around it: the sweep ahead, the escorts behind."""
    if package.objective.type == ObjectiveType.DEAD and package.objective.aim == "DEAD":      # the DEAD stage: the SEAD package went in 25 min earlier
        return {Role.SWEEP: -60, Role.ESCORT: -60, Role.TARCAP: -TARCAP_LEAD_S}.get(role, 0)
    if package.objective.type == ObjectiveType.DEAD:
        jsow = False
        if package.objective.aim in SEAD_AIMS:
            for flight in package.flights:
                if getattr(flight, "kit", "") == "JSOW":
                    jsow = True
        if jsow and role == Role.STRIKE:                     # the JSOW flight (Standoff DEAD): with the HARM shooters, on its own axis
            return -DEAD_SEAD_LEAD_S + JSOW_TRAIL_S
        if role == Role.SEAD:
            return -DEAD_SEAD_LEAD_S
        if role in (Role.ESCORT, Role.SWEEP):
            return -DEAD_SEAD_LEAD_S - 30
        if role == Role.TARCAP:                              # TARCAP: on station before anyone else
            return -DEAD_SEAD_LEAD_S - TARCAP_LEAD_S
    return STAGGER.get(role, 0)
from .packages import Package, folded_n_def
from .options import MissionOptions
from .radio import RADIO_NAMES, SWAPPED_RADIO_JETS, RadioCfg, RadioPlan, apply_player_presets, build_radio_plan, layout_for
from .routes import _seg_hits as routes_seg_hits, FUEL_ROUTE_FACTOR, route_nm, trim_margin, cap2_point, out_of_rings, jsow_launch_xy, SLAM_LAUNCH_NM, JSOW_KEEP_HIGH_NM, SA10_AVOID_NM, SA10_STATION_NM, AVOID_NM, AVOID_MARGIN_NM, avoid_circles, safe_path_edge, AGM88_LAUNCH_NM, OBJECTIVE_ACTIONS, NM, FT, Wpt, assign_times, bearing, dist, hold_leave_s, hold_leg_s, hold_next, in_progress, leg_seconds, make_geometry, objective_wp, offset, plan_route, terrain_clear, home_leg_ft
from .state import CampaignState

F = VehicleGroup.Formation
MAIN_TASK = {Role.CAP: task.CAP, Role.TARCAP: task.CAP, Role.ESCORT: task.FighterSweep, Role.SWEEP: task.FighterSweep, Role.SEAD: task.SEAD,
             Role.STRIKE: task.PinpointStrike, Role.CAS: task.CAS}
ARMOR_DENSITY = (0.5, 1.5)    # vehicles in a front-line column = the base mix x (0.5 + 1.5 x the sector's enemy strength): 2x at full strength, 1x at 33%
                              # killed CAP pairs 51 to 67 nm out; 70 is just past that)
LASER = ["1688", "1687", "1686", "1685", "1684", "1683", "1682", "1681"]


class _Veh:
    """Case-insensitive vehicle lookup (pydcs forks rename a few classes)."""
    def __init__(self, ns): self._ns = ns

    def __getattr__(self, name):
        for a in dir(self._ns):
            if a.lower() == name.lower():
                return getattr(self._ns, a)
        raise AttributeError(name)


_AD, _UN, _AR = _Veh(vehicles.AirDefence), _Veh(vehicles.Unarmed), _Veh(vehicles.Armor)
_ART = _Veh(vehicles.Artillery)          # S233: the front's guns and rocket launchers (searched last, so no older name changes meaning)


def _vt(name):
    for ns in (_AD, _UN, _AR, _ART):
        try:
            return getattr(ns, name)
        except AttributeError:
            continue
    return None


SITES = {
    "AAA":    [("ZU_23_Emplacement", 3), ("Ural_375_ZU_23", 2), ("ZSU_23_4_Shilka", 1)],
    "MANPAD": [("SA_18_Igla_manpad", 4), ("SA_18_Igla_comm", 1)],
    "SA-2":   [("S_75M_Volhov", 4), ("SNR_75V", 1), ("ZSU_23_4_Shilka", 1)],
    "SA-3":   [("x_5p73_s_125_ln", 4), ("snr_s_125_tr", 1), ("p_19_s_125_sr", 1)],
    "SA-6":   [("Kub_2P25_ln", 3), ("Kub_1S91_str", 1), ("ZSU_23_4_Shilka", 1)],
    "SA-11":  [("SA_11_Buk_LN_9A310M1", 3), ("SA_11_Buk_SR_9S18M1", 1), ("SA_11_Buk_CC_9S470M1", 1)],
    "SA-10":  [("S_300PS_5P85C_ln", 2), ("S_300PS_5P85D_ln", 2), ("S_300PS_40B6M_tr", 1), ("S_300PS_64H6E_sr", 1), ("S_300PS_54K6_cp", 1)],
    "SA-15":  [("Tor_9A331", 2), ("ZSU_23_4_Shilka", 1)],
    "SA-19":  [("x_2S6_Tunguska", 2)],
    "SA-8":   [("Osa_9A33_ln", 2)],
    # S90 P3b (Syria 2000). SA-5 (S-200 "Gammon"): the whole set pydcs has, the same three units the Mission Editor lists under SAM SA-5 (no command post unit exists): launchers (one
    # missile each, no reload in DCS; a real battery has six, a site of four is a judgment call that keeps the unit cap), the 5N62V "Square Pair" tracking radar and the ST-68U "Tin Shield"
    # search radar (both in TRACK_RADARS / SEARCH_RADARS, so the DEAD gate and the radar kill logic see them). SA-9 "Gaskin": a platoon of Strela-1 launchers (9P31 on a BRDM-2; the real
    # platoon is four, two keep the short-range kinds' size); it has no radar, so a site is only ever "up" through its launchers.
    "SA-5":   [("S_200_Launcher", 4), ("RPC_5N62V", 1), ("RLS_19J6", 1)],
    "SA-9":   [("Strela_1_9P31", 2)],
    "EWR":    [("x_1L13_EWR", 1)], "EWR55": [("x_55G6_EWR", 1)],
}
SOFT = {
    AssetKind.C2:    [("ZIL_131_KUNG", 2), ("Ural_375", 3), ("ZSU_23_4_Shilka", 2)],
    AssetKind.FUEL:  [("ZSU_23_4_Shilka", 1)],      # v0.41.192: the buildings are statics (raid_spawns.SUPPLY_BUILDINGS); only the guard is a vehicle group
    AssetKind.DEPOT: [("ZSU_23_4_Shilka", 2)],
    AssetKind.AIRFIELD: [("ZSU_23_4_Shilka", 2), ("Ural_375", 3)],
    AssetKind.ARMOR: [("T_72B", 4), ("BMP_2", 3), ("BTR_80", 2), ("ZSU_23_4_Shilka", 1)],
    # S233d: red's gun battery behind a sector (the scenery battery's 3 x 2S1) with its own air defence: a Shilka and two Igla teams (judgment call; ED's own CAS mission puts
    # Shilka / Igla / Strela by its rocket batteries, `probes/s233/read_ed_battle.py`)
    AssetKind.ARTILLERY: [("SAU_Gvozdika", 3), ("ZSU_23_4_Shilka", 1), ("SA_18_Igla_manpad", 2)],
}


@dataclass
class BuildResult:
    miz: Path
    manifest: Manifest
    radio: RadioPlan
    waypoints: list
    package: Package
    timeline: dict
    text: dict
    counts: dict = field(default_factory=dict)
    whois: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    seed: str = ""
    merged: list = field(default_factory=list)      # extra packages folded into this mission
    pkg_units: dict = field(default_factory=dict)   # S139a: package id -> the units that merged (or ruin) package added to the mission
    trimmed: bool = False                           # S139a: something (a supply or SAM site, a front battle, a relief sortie, reinforcements ...) was left out to stay under the unit limit; the wrecks do not count (decor, trimmed last by design)
    base_units: int = 0                             # S139a: the units before the wrecks (they are decor and fit into what is left): what the mission needs without them


def home_floor_exit(path, rings):
    """S33: where an AI fighter's way home leaves the last short-range air-defence ring. `path` = [(x, y), ...] (route end, SCRUB, RCV), `rings` = [(x, y, r_m), ...].
    -> (distance along the path in m, the leg index it falls on, the point (x, y), the indexes of the rings the path touches) or None when no ring touches the path.
    A ring that contains the path's end counts as exiting at the end."""
    best, hit = None, []
    cum = 0.0
    segs = []
    for i in range(len(path) - 1):
        (ax, ay), (bx, by) = path[i], path[i + 1]
        L = math.hypot(bx - ax, by - ay)
        segs.append((cum, L, ax, ay, bx, by))
        cum += L
    for n, (cx, cy, r) in enumerate(rings):
        last = None
        for si, (c0, L, ax, ay, bx, by) in enumerate(segs):
            if L <= 0:
                continue
            dx, dy = (bx - ax) / L, (by - ay) / L
            fx, fy = ax - cx, ay - cy
            b = fx * dx + fy * dy
            disc = b * b - (fx * fx + fy * fy - r * r)
            if disc < 0:
                continue
            u1, u2 = -b - math.sqrt(disc), -b + math.sqrt(disc)
            if u2 < 0 or u1 > L:
                continue
            last = (c0 + min(u2, L), si, ax + dx * min(u2, L), ay + dy * min(u2, L))
        if last is not None:
            hit.append(n)
            if best is None or last[0] > best[0]:
                best = last
    return None if best is None else (best[0], best[1], (best[2], best[3]), hit)



def reach_entry_s(pts, sx, sy, r_m):
    """S86: the first time the polyline pts [(x, y, eta_s)] is within r_m of (sx, sy) (linear in time along a leg), or None."""
    for (x0, y0, t0), (x1, y1, t1) in zip(pts, pts[1:]):
        if math.hypot(x0 - sx, y0 - sy) <= r_m:
            return t0
        if math.hypot(x1 - sx, y1 - sy) <= r_m:
            lo, hi = 0.0, 1.0
            for _ in range(30):
                mid = (lo + hi) / 2
                if math.hypot(x0 + (x1 - x0) * mid - sx, y0 + (y1 - y0) * mid - sy) <= r_m:
                    hi = mid
                else:
                    lo = mid
            return t0 + (t1 - t0) * hi
    return None

class MissionBuilder(StrikeTasks, FighterStations, SupportCaps, RedAirPicture, RaidSpawns, DormantSites, RaidSead, CasGround, SiteLayout, SiteSpawns):
    def __init__(self, state: CampaignState, d: Difficulty, opts: MissionOptions | None = None,
                 loadouts: LoadoutLibrary | None = None, rng: random.Random | None = None):
        self.state, self.d = state, d
        self.o = opts or MissionOptions()
        self.lo = loadouts or LoadoutLibrary()
        self.rng = rng or random.Random()
        self._runway_busy = set()                                      # bases whose runway / catapult already holds a group at mission start
        self._dormant_sites = []                                       # S89 B1: (asset, group, ring nm) of every route SAM site built dormant (`_spawn_opfor_ground`); `_wire_dormant` wakes them
        self.raid_alert_report = []                                    # RAIDALERT: one entry per red sea patrol built (`_spawn_raid_alert`), for the checks; nothing in the mission reads it
        self._bandit_stations = []                                     # S89 B1: (x, y) of every known red CAP station ("Bandit N", live from second 0): the BARCAP detectors
        self._dormant_red_added = []                                   # S89 F: ids of the red EWR / SAM sites `_dormant_red_extras` added (probes)
        self._dormant_fields = []                                      # S89 C: ids of the blue fields built dormant (probes)
        self._dormant_blue = []                                        # S89 C: (x, y, ring nm, group) of every blue airfield defence group built dormant (`_dormant_blue_fields`); `_wire_dormant` wakes them on red aircraft
        self._dormant = set()                                          # S89: ids of the groups tagged dormant (`_tag_dormant`); `_counts` weighs them DORMANT_WEIGHT
        self._pkg_units = {}                                           # S139a: package id -> units that merged package (or ruin) added (`_add_merged`); `Session.fly` budgets with it
        self._units_pre_wrecks = 0                                     # S139a: `_counts()["units"]` just before the wrecks
        self._rwyq, self._flag_n, self._prwy, self._alerts = [], 9000, "", []
        self._raid_n = {"bu": 0, "eu": 0, "bg": 0, "sw": 0, "es": 0}            # S47: raid unit numbers (bomber, escort) and group numbers (bomber, sweep, escort), one count per mission so folded raids never repeat a name
        self._ecm_player = ""                           # v0.41.210: how the hook learns the player's jammer: "live" (F-16C lamp, A-10C II window, via Export.lua), "f10" (FC3 jet), "" (old attack-leg window)
        self._raid_xy = []                              # v0.41.220: where each raid scramble's raiders are going (the supply circle runs round these too)
        self._bld_xy = {}                   # v0.41.309: supply site id -> where its buildings stand (`_place_buildings`), the Standoff Strike aims at them
        self._bld_letters = []              # the player's strike target's buildings as [(letter, x, y)], A = the TGT building (`building_marks`)
        self._bld_kind = {}                 # TGTKIND: supply site id -> each building's static type id, in `_bld_xy` order (`_place_buildings`)
        self._bld_words = {}                # TGTKIND: letter -> what that lettered building is, in plain words ("Fuel tank"), for the kneeboard
        self._bld_letters_target = None     # BOMBSPER: the site id the letters belong to (`_add_building_marks`)
        self._bld_bombs = {}                # BOMBSPER: letter -> the bombs that building needs, "2 GBU-38" (`_bomb_card`), for the card's TGT notes
        self._bomb_rows = {}                # BOMBSPER: letter -> {"bombs", "plan"} for the card's BUILDINGS band
        self._bomb_line = ""                # BOMBSPER: the card's line under the band: all the buildings' bombs against what the flight carries
        self._bomb_pairs = []               # TANKPAIR: the card's pair-aim rows [{"name", "x", "y", "bombs", "plan"}]
        self._aim_table = None              # AIMTABLE: the strike plan as a table for companion apps (`SQE/aims.json` in the .miz), or None
        self._bomb_dumb = False             # BOMBSPER: the flight's bombs are unguided (Mk-82): the card warns that they scatter
        self._relief_gids = set()           # GUARDROT (XO 2026-12-05: "Add reliefs, don't count"): support-CAP relief groups, left out of the unit limit (`_counts`)
        self._relief_ct = {}                # GUARDROT: id(relief flight) -> (its orbit task, station x, station y), to chain the rotation
        self._rotation_on = False           # GUARDROT: some orbit task waits for a relief: the mission needs `RELIEF_ON_LUA`
        self._wingab = {}                   # WINGAB: player group name -> its afterburner switch points and tasks (`_wingab_points`)
        self._ramp_tasks = []               # v0.41.329: the counter-air Bombing tasks made before the jets spawn; `_retarget_ramp_tasks` re-aims them
        self._ramp_pts = []                 # v0.41.313: the parked static jets' positions of this mission (counter-air strike)
        self._supply_built = set()                      # v0.41.209: blue supply sites already put on the map this mission (a raid target is one)
        self._rwy_rel, self._hot = {}, None                            # v0.41.96: release times already given per runway; the hot-runway slot of the flight being built
        self._protect_pts = {}                                         # S137: package id -> [(x, y)] the TARCAP / escort protect (strikers' IP, TGT, egress)
        self._launch_pts = {}                                          # package id -> [(x, y)] where its HARM / JSOW / strike flights launch (the cover zone)             # alert groups waiting for a runway (the hook lines them up), trigger flags, your runway
        self._air_spawns = []                                          # [(x, y, alt_m, t)]: where and when each airborne flight appears, so no two appear on top of each other

    # =====================================================================================================
    def build(self, package: Package, out_path, extras: list | tuple = (), ruins: list | tuple = (), preroll: dict | None = None) -> BuildResult:
        """extras: other packages (AI only) folded into this mission: same area, starting at or after yours. They share the ground world,
        the support aircraft and the enemy air picture, and fly live with their own push, TOT and stagger."""
        o = self.o
        # TOWERFREQ: blue AI groups built before the radio plan exists wait in this list for the plan's shared channel
        self._others_mhz = None
        self._waiting_for_channel = []
        tm.set_ramp_lead(bool(getattr(o, "hot_ramp_scrambles", False)))          # v0.41.92: bigger scramble circles when the pairs taxi from the ramp
        st = self.state = copy.copy(self.state)                       # a private view: the carrier may be moved back for this sortie only
        copied_bases = {}
        for base_id, base in st.bases.items():
            copied_bases[base_id] = copy.copy(base)
        st.bases = copied_bases
        pf = package.player_flight
        if pf is None:
            raise ValueError("choose your flight first")
        warns: list = []
        self.warns = warns
        # S219: RIO Radar in this mission: airborne red aircraft are named for Jester's lock order as they are made (`_red_unit_name`)
        # S237: off while `rio_radar.RADAR_CALLS_ON` is False
        self._radar_names = bool(rio_radar.RADAR_CALLS_ON and o.f14_radar and pf.is_player and not o.player_is_ai and pf.aircraft in ("F-14B", "F-14BU"))
        self._radar_named = 0
        self._reset_build_lists(package)
        extras = self._with_own_flights(extras)
        self._extras = list(extras)
        self._layer_present = {extra_package.objective.id for extra_package in extras}      # S183 rule 2: the objectives in this mission (the anchor and the folded ones): a second SEAD wave is built only when wave 1 is one of them
        self._layer_present.add(package.objective.id)
        self._anchor_objective_id = package.objective.id      # S209: your own raid is built even when the raid it goes in behind is not in the mission
        ruins = self._with_own_flights(ruins)
        self._preroll, self._ruin_sites = dict(preroll or {}), []
        self._detect_full = detection.any_full(package, extras)           # v0.41.346 (Phase 7a): red scrambles for this mission only if it saw ANY package in it (the stored verdict, `detection.cast`)
        package = self._gather_support(package, extras)
        air_pkg = copy.copy(package)
        air_pkg.n_def = folded_n_def(package, extras, o.enemy_air_sum)       # enemy air: the biggest package's need plus a share of the others'
        out_path = Path(out_path); out_path.parent.mkdir(parents=True, exist_ok=True)

        theatres.use(st.theatre)
        from . import clock as _clock_mod                                              # (not `clock`: this method has a local of that name)
        _clock_mod.use(st.start_hour)                                                  # S90 J5b: this campaign's Day 1 hour (an old save: 8)
        m = Mission(theatres.terrain())
        self.m, self.t = m, m.terrain
        self.usa, self.red = m.country("USA"), m.country("Russia")
        date = st.campaign_date()
        hh, mm = int(package.start[:2]), int(package.start[3:5])
        start = datetime.datetime(date.year, date.month, date.day, hh, mm)
        self._start_min, self._red_intel, self._red_sel = hh * 60 + mm, [], []
        m.start_time = start
        def clock(seconds):
            """The mission clock time (hh:mm:ss) `seconds` after the start."""
            return (start + datetime.timedelta(seconds=seconds)).strftime("%H:%M:%S")
        date_str = start.strftime("%d %b %Y").upper()
        self.wx = weather.for_package(st, o.weather_mode, theatres.active(), package, bool(o.ils_low_vis))
        self.wx_notes = []
        self._weather(m, date)

        tx, ty = self._target_xy(package)
        self._fleet_obj = package.objective.type in (ObjectiveType.BARCAP, ObjectiveType.FLEET_DEFENSE)
        self._pull_back_carriers(tx, ty)
        tx, ty = self._target_xy(package)
        seed = f"{st.campaign_id}:{st.day}:{st.sortie_counter + 1}:{package.number}"   # every FLY re-rolls the layout
        self.vrng = random.Random(seed)
        self.seed_code = hashlib.md5(seed.encode()).hexdigest()[:5].upper()
        self.site_pos, self.armor_id, self.armor_center = {}, None, None
        self._cas_zones = set()
        self._tf_names = {}                                       # S84: package number -> the name of its friendly company group (the JTAC follows it when the land check shifts it)
        self._svc_k, self.cas_tot = {}, None
        tx, ty = self._jitter_primary(package, tx, ty)
        pbase = st.bases[pf.base_id]
        pspec = AIRCRAFT[pf.aircraft]
        fleet_obj = package.objective.type in (ObjectiveType.BARCAP, ObjectiveType.FLEET_DEFENSE)
        tgt_asset = None if fleet_obj else st.assets[package.objective.target_id]
        mshl_xy = tm.package_marshal(st, (pbase.x, pbase.y), bearing(pbase.x, pbase.y, tx, ty), (tx, ty), package.flights)     # S77: the package's marshal, not the player's base's
        geom = make_geometry(pbase.x, pbase.y, tx, ty, pspec.profile, mshl_xy, carrier=pbase.kind == BaseKind.CARRIER,
                             vary_deg=f117.approach_deg(st, package, (pbase.x, pbase.y), tx, ty, pspec.profile) if f117.is_job(package.objective) else 0.0)      # S104c: the F-117A never flies the same route twice
        # enemy CAP stations are planned first so the egress can stay clear of them too (they sit 20-25 nm in front of their own base)
        # v0.41.76: no fixed keep-outs round our marshal point, fields or carrier any more (v0.41.10: 45 / 130 nm): red's patrol stations are BARCAP
        # stations (barcap.py), clear of blue's SAM rings and the ships' reach (CAP_FLEET_KEEPOUT_NM, applied in `_plan_cap_stations`).
        keep0 = []
        self._cap_plan = self._plan_cap_stations(air_pkg, tx, ty, geom, keep0)
        if tgt_asset is not None:                      # steer the egress away from SAM rings and CAP
            self._steer_egress(package, tgt_asset, geom, pspec, tx, ty)
        manifest = Manifest(st.campaign_id, st.sortie_counter + 1, package.id, st.day)
        manifest.cur_pkg = package.id
        self.groups_by_asset, self.flight_groups = {}, []; self._armor_comps = {}
        self._support_units = {}                       # v0.41.87: support asset key -> its aircraft's unit name in this mission
        self._hvaa_groups = []                         # S176b: the group names of blue's tankers and AWACS in this mission (they may pull back from enemy fighters)
        self._patriot_faced = {}                       # S179c: Patriot group id -> "target" / "cover": the sites already turned to face a red raid of this mission
        self.base_ad = {}                              # v0.41.84: base id -> {"pat": group, "hawk": group} (blue field air defence, the targets of a red SEAD pair)
        self._blue_site_groups = []                    # S215a: (field id, site key, group) of every blue air-defence group built (`_record_blue_sites`)

        # ---- bases, base defenses, carrier + escorts --------------------------------------------------------
        self.ship, self.apt = {}, {}
        self._main_base = pbase.id                    # your home field (AI landing setting); since v0.41.30 every field gets the same air defence
        self._paint_fields()
        self._place_bases(package, extras, ruins, tx, ty)
        self._crater_blasts = self._crater_points()     # v0.41.336: closed fields get a few scripted blasts on the runway (the hook fires them)
        atc = (o.carrier_atc_mhz if pbase.kind == BaseKind.CARRIER else self.t.airports[pbase.airport].atc_radio.uhf_hz / 1e6)

        # ---- enemy ground: everything the route touches is live from the first second ----------------------------------
        polyline = [(pbase.x, pbase.y), geom.mshl, geom.push, geom.ip, (tx, ty), geom.egr]
        self._poly = polyline
        self._spawn_opfor_ground(package, tx, ty, manifest, polyline)
        tx, ty = self._aim_at_a_building(package, geom, tx, ty)           # S218 / S222: now that the buildings stand
        self._add_building_marks(package, tx, ty)                       # Building A, B, C... on the F10 map and the kneeboard
        if o.full_map:
            self._spawn_everything(package, manifest, tx, ty)

        # ---- radios + support -----------------------------------------------------------------------------------------
        div = self._divert(pbase, (geom.ip, (tx, ty), geom.egr))          # S264: the lines to the divert from the far end of the route stay out of the SAM rings
        div_mhz = self.t.airports[div.airport].atc_radio.uhf_hz / 1e6 if div.airport else None
        atc_vhf = self._field_vhf_mhz(pbase)
        div_vhf = self._field_vhf_mhz(div)
        plan = build_radio_plan(package, st, atc, self.rng, o.layout, RadioCfg(o.carrier_tacan, o.carrier_link4_mhz), div_mhz, div.name, atc_vhf, div_vhf,
                                self._map_tower_mhz())
        self._others_mhz = plan.others_mhz                            # TOWERFREQ: the shared channel of the AI flights outside your package (raid alerts too)
        for waiting_group in self._waiting_for_channel:
            waiting_group.set_frequency(plan.others_mhz)
        self._waiting_for_channel = []
        tanker_xy, awacs_unit, hav_xy = self._place_support(package, plan, geom, extras)
        for key_, nm_ in self._support_units.items():                          # v0.41.87: a support aircraft shot down comes off its asset (debrief)
            manifest.add("support", key_, [nm_], label=nm_.rsplit(" ", 1)[0])

        # ---- timeline: YOUR times. Roles are staggered around the strikers' push (sweep, SEAD, escorts go first) ---------
        # S276: a ramp start puts your take-off later; every time below hangs on it, so the whole plan moves with it
        self._start_kind = self._player_start_kind(pf, pbase, pspec)
        self._start_on_carrier = pbase.kind == BaseKind.CARRIER
        launch_s = float(player_start.allowance_s(self._start_kind, pf.aircraft, self._start_on_carrier) + o.takeoff_buffer_s)
        skip1 = {tgt_asset.id} if (tgt_asset is not None and package.objective.type == ObjectiveType.DEAD) else ()
        geom.tier = self._pick_tier(geom, pf.role, pspec.profile, tx, ty, skip1)
        self._flight_plans(geom, package, tx, ty, skip1)
        self._follow_pkgs = {package.id}                                     # S138a: the package whose escort may follow its strikers (merged packages keep the station escort); set before _cover_staggers reads it
        self._cov_stg = self._cover_staggers(package, geom)                  # S141a: id(flight) -> the push of a TARCAP / station escort relative to the strikers' push
        pkg_p, geom_p, psite = package, geom, None           # v0.41.284: the player flying the raid SEAD gets the SEAD job on a raid site (his own stand-in package and geometry), like the AI SEAD flights
        if self._raid_player_sead(package):
            psite = self._raid_player_site(package, geom, pf)
            if psite is not None:
                pkg_p, geom_p = self._raid_sead_geom(package, pf, psite)
        pw = self._player_route(package, pkg_p, geom, geom_p, pf, pspec, pbase)
        dep_s = launch_s + 60 + dist(pbase.x, pbase.y, pw[0].x, pw[0].y) / (pspec.profile.depart_kts * 0.514444) * 1.12     # roll + climb-out to the first point (DEP off a carrier, else the marshal)
        self._dep_s = dep_s
        assign_times(pw, dep_s)
        mshl = pw[-1]                                       # the first HOLD / CAPORBIT point, else the last point
        for w in pw:
            if w.action in ("HOLD", "CAPORBIT"):
                mshl = w
                break
        k = pw.index(mshl)
        leg_m = hold_leg_s(pw, k) if (mshl.action == "HOLD" and k + 1 < len(pw)) else 0.0        # S140b1: to the PUSH, turn points between included
        player_push = math.floor((mshl.eta_s + (0 if pf.role == Role.CAP else o.marshal_slack_min * 60) + leg_m) / 60.0 + 0.5) * 60.0     # S77 (XO 2026-11-14): nearest minute, not up, so a 1-minute hold stays about a minute (was ceil: 1 to 2)
        player_push = max(player_push, math.ceil((dep_s + 120) / 60.0) * 60.0)
        leave_s = hold_leave_s(pw, player_push)
        P0 = player_push - self._cov_stg.get(id(pf), stagger(package, pf.role))      # the strikers' push; everyone else is relative to it
        self._escort_pend = []                                               # S138a: [(escort flight, its group, lead striker flight)] the Escort task is attached once the lead's group exists
        def push_of(f):
            """When flight `f` pushes: its own adjusted time, else the strikers' push plus its stagger (a standing patrol and a following escort have none)."""
            if id(f) in self._push_adj:
                return self._push_adj[id(f)]
            if f.tag:
                return P0
            if self._escort_lead(package, f) is not None:
                return P0
            if getattr(f, "element", 0) == 2:
                return P0 + stagger(package, f.role) + ELEMENT_GAP_S          # FOURSHIP: the second element of a supply strike, on its own buildings
            return P0 + self._cov_stg.get(id(f), stagger(package, f.role))
        assign_times(pw, dep_s, player_push)
        tgt = objective_wp(pw) or pw[-1]
        ptot = tgt.eta_s + RAID_SEAD_LEAD_S if psite is not None else tgt.eta_s          # v0.41.284: the time the raid's other flights work to: the interceptors are due on station RAID_SEAD_LEAD_S after your HARMs
        egr = pw[-1]                                        # the EGR point, else the last point
        for w in pw:
            if w.name == "EGR":
                egr = w
                break
        rtb_s = egr.eta_s + leg_seconds(egr, Wpt("RTB", pbase.x, pbase.y, 0, 300))
        self._p_times = (float(launch_s), float(rtb_s))                 # v0.41.97: your takeoff and landing, for the hot starts at your own field
        tl = {"launch": clock(launch_s), "marshal": clock(mshl.eta_s), "push": clock(player_push), "tot": clock(tgt.eta_s),
              "egress": clock(egr.eta_s), "rtb": clock(rtb_s), "push_s": player_push, "tot_s": tgt.eta_s, "rtb_s": rtb_s,
              "start": player_start.words(self._start_kind, self._start_on_carrier), "start_do": player_start.do_first(self._start_kind, self._start_on_carrier)}

        # ---- friendly flights --------------------------------------------------------------------------------------------
        despawn, pkg_table = [], []
        self._reset_flight_lists()
        self._protect_pts[package.id] = self._protect_points(package, geom)    # S137
        self._launch_pts[package.id] = self._launch_points(package, geom)    # v0.41.42: known before any flight is built (an escort / TARCAP may be built first)
        self._barcap_zones = self._barcap_circles(package, geom)             # v0.41.138: the BARCAP circles a TARCAP's circle must meet (whatever order the flights are built in)
        striker_tots = []                                                    # v0.41.38: each ground-attack flight's own target time (strike / SEAD / CAS), for the TARCAP hold
        if package.objective.type == ObjectiveType.FLEET_DEFENSE and package.objective.target_id in st.bases:
            if not self._raid_edge_on(package):                              # (v0.41.282: the edge-spawn setpiece has no push time: it is timed to blue instead)
                self._raid_clock_prep(package, tx, ty, tgt.eta_s)             # v0.41.280: the raid's push time, known before the interceptors are built
            self._raid_sead_prep(package, geom, ptot, manifest)          # v0.41.256: the SEAD's site and the interceptors' DASH flag exist before the CAP flights are built
        for idx, f in enumerate(package.flights):
            if self._raid_sead(package, f):                  # v0.41.255: its own SEAD job on the SAMs over the raid's launch point
                g, tot_f = self._spawn_raid_sead(package, f, plan, geom, idx, ptot, manifest, despawn)
                if g is None:
                    continue
                pkg_table.append({"callsign": f.callsign, "role": "SEAD", "push": "-", "tot": clock(tot_f) if tot_f else "-", "you": False, "flight": id(f)})
                continue
            g, tot_f = self._spawn_flight((pkg_p if f.is_player else package), f, plan, (geom_p if f.is_player else geom), tanker_xy, hav_xy, push_of(f), (tgt.eta_s if f.is_player else ptot), rtb_s, idx, manifest, despawn)
            if f.is_player:
                tot_f = tgt.eta_s
            if f.role in (Role.STRIKE, Role.SEAD, Role.CAS) and not f.tag and tot_f:
                striker_tots.append(float(tot_f))
            if f.role == Role.CAS and tot_f:
                self.cas_tot = tot_f
            push_text = "-"
            if not f.tag and id(f) not in self._no_push_flights:
                push_text = clock(push_of(f))
            pkg_table.append({"callsign": f.callsign, "role": task_label(f, package.objective), "push": push_text,
                              "tot": clock(tot_f) if tot_f else "-", "you": f.is_player, "flight": id(f)})
        self._resolve_escorts()
        whois = self._datalinks(package)

        # ---- enemy air picture (known CAP airborne from the start + alert aircraft that scramble when detected) ----
        keep = []                                         # v0.41.76: only the AWACS anchor / HVAACAP is kept clear of red's patrols (the tanker picks its own spot clear of them, threatmap.tanker_spot)
        if hav_xy is not None:
            keep.append((hav_xy[0], hav_xy[1], 100))
        keep += self._fleet_keepout()
        self._spawn_air_picture(air_pkg, tx, ty, ptot, geom, manifest, keep)
        self._spawn_cas_support(package, plan, geom, manifest)
        self._agm88_refs = []                                           # [(x, y, t)]: SEAD waves timed in this mission; merged SEAD packages on the same ground match them
        if package.objective.type == ObjectiveType.DEAD and package.objective.aim in SEAD_AIMS and package.objective.target_id:
            hs_ = self._agm88_time(package, geom, pbase, P0)
            if hs_ is not None:
                t_ = st.assets[package.objective.target_id]
                self._agm88_refs.append((t_.x, t_.y, hs_))
        merged = self._add_merged(package, extras, P0, manifest, despawn, atc, div_mhz, div.name, clock, ruins)
        if self._deferred_raid is not None:
            deferred_raid = self._deferred_raid
            self._deferred_raid = None
            manifest.cur_pkg = deferred_raid[0].id
            self._spawn_raid(*deferred_raid)                                  # S183 / S186: now that the first raid's missile time is known
        self._stage_front_battles(package, manifest, tx, ty, [(w_.x, w_.y) for w_ in pw], tgt.eta_s)             # S81: the ground war on the map, under any flight
        self._extend_support_caps(merged, rtb_s, manifest, despawn)
        self._extend_station_holds(striker_tots, merged, tx, ty, ptot)
        self._fill_egress(pkg_table, egr.eta_s, clock)                     # FLIGHTEGR: only now are the station holds final
        self._finish_late_tankers(manifest, clock)               # S193 PR 3: when a late tanker may launch (after the raids are spawned)
        self._add_commit_scripts()                               # S158 / S160: after the holds are extended, so each commit window ends with its hold
        manifest.cur_pkg = ""
        self._intel = ([geom.tier.reason] if geom.tier.reason else []) + ([geom.cas_floor[1]] if geom.cas_floor else []) + list(self._red_intel)
        self._place_the_rest(package, extras, tx, ty, ptot, geom, manifest, despawn)
        manifest.merged =[{k: v for k, v in m_.items() if k in ("id", "number", "objective", "type", "tot_s", "rtb_s", "unseen")} for m_ in merged if not m_.get("struck")]
        bx, by = geom.push
        m.coalition["blue"].bullseye = {"x": bx, "y": by}

        # ---- waypoint table as the jet numbers it ------------------------------------------------------------------------------
        card_letters = self._finish_card_route(pw, pkg_p, pf, pspec, pbase, geom_p)
        rows = self._card_rows(pw, pbase, pspec, geom_p, launch_s, rtb_s)
        n_route = len(rows)
        # the points round SAM rings are TP1, TP2, ... on the card (the route itself keeps the planner's name, "AVD")
        tp_points = turnpoints.numbered([row[0] for row in rows])
        labels = self._card_labels(tp_points, rows, card_letters)
        # S263d (XO 2026-12-03: "the tanker doesn't need a wp now even on my kneeboards since i'll be navving to it using tacan"): no TKR row on the card;
        # the tanker's TACAN, channel, height and speed are in the notes line (`tkr_line`, S262's content)
        # S263e (XO 2026-12-03): no DIVERT row (the recovery block, the briefing and COMM2 CH3 already give the field); the BULLS row shows its position, not a waypoint
        rows.append(("BULLS", bx, by, 0, "", "", latlon(bx, by, self.t)))
        player_wps = self._card_waypoints(rows)
        kn_rows, hand_rows = self._card_table(rows, n_route, labels, card_letters, pspec, pw, leave_s, clock)

        turnpoint_line, radar_line = self._add_rio_helpers(package, pf, rows, tp_points, leave_s)
        self._add_tower_channel(pf, pspec, plan)

        # ---- codes, fuel, text, hook, kneeboard -----------------------------------------------------------------------------
        x = self._briefing_facts(package, pf, pspec, pbase, div, plan, whois, pkg_table, merged, air_pkg.n_def, date_str, latlon(bx, by, self.t), tx, ty, manifest)
        tune = self._radio_tune_flags(package, pf, plan)
        if tune[0]:
            x["tune_mhz"] = tune[1]
        text = brief.build_text(st, package, tl, plan, self.rng, (tx, ty), x)
        m.set_description_text(text["full"])
        m.set_description_bluetask_text(text["blue_task"])
        m.set_sortie_text(f"{date_str}  day {st.day}: {package.objective.description}")
        self._radio_facts = self._make_radio_facts(package, pf, plan, pbase, div, (bx, by), (tx, ty), tl, pkg_table, x, geom, clock)
        awacs_label = "AWACS"
        awacs = self._support_of(package, "AWACS")
        if awacs is not None:
            awacs_label = awacs.label
        calls = self._timed_calls(package, plan, pf, pspec, awacs_label, P0, tgt.eta_s)
        with tempfile.TemporaryDirectory(prefix="sqe_kb_") as td:
            sounds = self._squelch(td)
            self._install_mission_hook(package, pf, pbase, manifest, despawn, calls, sounds, awacs_label, merged, ptot, tune)
            route = {"points": pw, "table": kn_rows, "hand_table": hand_rows, "turnpoint_line": turnpoint_line, "radar_line": radar_line}
            ctx = self._kneeboard_context(package, pf, pspec, pbase, div, plan, x, whois, text["threats"], merged, route, tx, ty)
            for pg in render_pages(td, ctx):
                m.add_aircraft_kneeboard(pspec.dcs_type, pg)
            warns += list(dict.fromkeys(self.lo.warnings))
            self._place_front_show(manifest)                  # S233: the front's guns last, from the room left over (scenery never pushes out a flight)
            self._wire_dormant()
            counts = self._counts()
            self._free_locked_speeds(m)
            self._add_ship_warehouses(m)
            self._save_without_carrier_slots(m, out_path)
            self._add_miz_member(out_path, "SQE/aims.json", self._aim_table)
            self._add_miz_member(out_path, "SQE/radio.json", self._radio_facts)
        return BuildResult(out_path, manifest, plan, player_wps, package, tl, text, counts, whois, warns, self.seed_code, merged,
                           dict(self._pkg_units), any("left out to stay under" in w_ and "wrecks" not in w_ for w_ in warns), self._units_pre_wrecks)

    def _reset_build_lists(self, package):
        """Empty the lists and tables this build fills (a builder may be used again)."""
        self._anchor_id = package.id
        self._radio_facts = None                                        # RADIOFACTS: what the radio stations know, for companion apps (`SQE/radio.json` in the .miz), or None
        self._own_intel = []                                            # RADIOFACTS: the intelligence lines that are about our own aircraft (alert fighters, a late tanker)
        self._cas_troops = {}                                           # RADIOFACTS: package id -> its friendly company's group, or None
        self._fcalls, self._ulabels, self._pkg_who = [], {}, {}
        self._bomb_tgt = {}                                             # S149: striker unit name -> (x, y) of its target point (the hook's jettison test)
        self._support_lbl = {}                                          # v0.41.215: tanker / AWACS unit name -> its label, for the damage calls
        self._gates = []                                                # DEAD flights that turn back when the site's radars are still up
        self._you_rcv = None                                            # S264b: your own flight's RCV point on the way home to the boat (a Wpt), for the card
        self._f14ab = None                                              # S103d: the plain F-14B player's waypoint scheme once built: {"keep": [(name, x, y)], "ntp": [(code, name, x, y)], "extra": [(code, x, y)]} (kneeboard labels)
        self._route_end = {}                                            # v0.41.223: group name -> where its route ended before the SCRUB point was added (the home leg is built from there)
        self._home_via = {}                                             # S140b1: group name -> (index of its route end in g.points, [(x, y)] the AVD points between it and its SCRUB point), for _home_floor
        self._armor_comps = {}                                          # S92b: asset id -> its rolled armor composition (see _armor_site_comp)
        self._cas_stock = {}                                            # S92: package id -> True when the AI CAS flight keeps the stock Maverick + cluster kit and attacks the column's air defence unit by unit
        self._cas_floors = {}                                           # S31a: package id -> the AI CAS attack floor in ft (0 = none)
        self._casdone = []                                              # S93: AI CAS flights the hook sends home when their target group is done (group, target units, EGR index, target point)
        self._scrub = []                                                # v0.41.223: every package flight for the hook's package scrub (group, unit names, kind, SCRUB point)
        self._sead_grps = {}                                            # site id -> the SEAD flights' group names (all merged packages); the gate aborts when they are all down
        self._blind_site = set()

    def _with_own_flights(self, packages) -> list:
        """The packages that have a flight of their own (not only standing patrols)."""
        kept = []
        for one_package in packages:
            if _has_untagged_flight(one_package):
                kept.append(one_package)
        return kept

    def _steer_egress(self, package, tgt_asset, geom, pspec, tx, ty):
        """Turn the way out (geom.egr) away from SAM rings, red's patrol stations and its fighter fields."""
        st = self.state
        skip = set()
        if package.objective.type == ObjectiveType.DEAD:
            skip = {tgt_asset.id}                     # a DEAD target is the one thing we are killing
        avoid = []                                    # circles to keep the egress out of: our patrol stations (35 nm) and the enemy fighter fields (40 nm)
        for cap_station in self._cap_plan:
            avoid.append((cap_station["x"], cap_station["y"], 35))
        for field_x, field_y in tm.fighter_bases(st):
            avoid.append((field_x, field_y, 40))
        geom.egr = (tm.first_safe_egress(st, tx, ty, geom.hdg, skip, avoid=avoid) or
                    tm.first_safe_egress(st, tx, ty, geom.hdg, skip) or
                    tm.safe_egress(st, tx, ty, geom.hdg, pspec.profile.egress_nm, tm.cluster_ids(tgt_asset)) or geom.egr)

    def _paint_fields(self):
        """Give every airfield on the map its side: the campaign's fields, then the fields the war leaves out."""
        st = self.state
        for bs in st.bases.values():
            if bs.kind == BaseKind.AIRFIELD:
                self.t.airports[bs.airport].set_blue()
        for a in st.assets.values():
            if a.kind == AssetKind.AIRFIELD and a.airport:
                self.t.airports[a.airport].set_red()
        # v0.41.282 (XO 2026-11-04): every red-held field in the theatre data is red in every mission, also the ones this level's roster left out (they stayed neutral, and
        # long-legged jets that RTB to the nearest field landed on them)
        blue_aps_ = set()                                                      # (a field we took is a blue base: it stays blue)
        for blue_base in st.bases.values():
            if blue_base.kind == BaseKind.AIRFIELD:
                blue_aps_.add(blue_base.airport)
        for f_ in theatres.active().get("red_fields", []):
            if f_.get("airport") in self.t.airports and f_["airport"] not in blue_aps_:
                self.t.airports[f_["airport"]].set_red()
        # v0.41.286 (XO 2026-11-04): and the fields beyond the mountains that are not part of the war (Mineralnye Vody and the Krasnodar / Anapa / Novorossiysk fields): a jet
        # that runs dry or is chased north landed on a neutral one. Mission-only list, no campaign asset
        for ap_ in theatres.active().get("red_extra_airports", []):
            if ap_ in self.t.airports:
                self.t.airports[ap_].set_red()
        # v0.41.539 (XO 2026-11-20): the other fields on the map get the side their 2001 politics give them (theatre `painted_airports`), so no neutral field is left that a red
        # jet and an F-16 can both land on (a red attacker landed on a Cyprus field). Mission-only, no campaign asset, never over an SQE base or a field the campaign already painted
        th_ = theatres.active()
        sqe_aps_ = set(blue_aps_)                                              # blue's fields, the campaign's asset fields and every field the pack names
        for asset in st.assets.values():
            if asset.airport:
                sqe_aps_.add(asset.airport)
        for field_list_name in ("blue_fields", "red_fields"):
            for pack_field in th_.get(field_list_name, []):
                sqe_aps_.add(pack_field.get("airport"))
        for side_, aps_ in (th_.get("painted_airports") or {}).items():
            for ap_ in aps_:
                if ap_ not in self.t.airports or ap_ in sqe_aps_:
                    continue
                if side_ == "blue":
                    self.t.airports[ap_].set_blue()
                else:
                    self.t.airports[ap_].set_red()

    def _place_bases(self, package, extras, ruins, tx, ty):
        """Build the fields and the carrier group this mission uses, with their air defences."""
        st = self.state
        # v0.41.28: a raid scramble also builds the field the raid is coming for (the XO's Kobuleti run: the raided field had no defences
        # because nothing launched from it)
        raided_ = []
        if package.objective.type == ObjectiveType.FLEET_DEFENSE and package.objective.target_id in st.bases:
            raided_ = [package.objective.target_id]
        base_ids = []
        for flight in package.flights:
            base_ids.append(flight.base_id)
        base_ids += raided_
        for folded_package in list(extras) + list(ruins):
            for flight in folded_package.flights:
                if not flight.tag:
                    base_ids.append(flight.base_id)
        for bid in dict.fromkeys(base_ids):                   # (each field once, in this order)
            self._place_base(st.bases[bid], tx, ty)
        # v0.41.220 (XO 2026-10-31): a raid scramble also builds the neighbouring fields whose Patriot / HAWK cover the raid's target (the war sim and the raid gate already
        # count them; before, only the raided field and the fields with flights were built, so the target stood alone)
        self._raid_xy = self._raid_dests([package] + list(extras))
        for bid, near_ in self._raid_cover_bases([package] + list(extras)).items():
            if bid not in self.apt and bid in st.bases:
                self._place_base(st.bases[bid], tx, ty, near=near_)
        for cvb_ in st.bases.values():                  # v0.41.209 (XO 2026-10-30): the carrier group is always in the mission (4 ships, about 100 nm out); it was built only when a flight used the boat
            if cvb_.kind == BaseKind.CARRIER and cvb_.id not in self.ship:
                self._place_base(cvb_, tx, ty)

    def _free_merged_channels(self):
        """TOWERFREQ: the merged packages' VHF channels, 128.0 to 136.5 on the 0.5 grid, without the map's tower frequencies (all of them if none is free)."""
        towers = set()
        for mhz in self._map_tower_mhz():
            towers.add(round(mhz, 1))
        channels = []
        for step in range(18):
            mhz = round(128.0 + 0.5 * step, 1)
            if mhz not in towers:
                channels.append(mhz)
        if not channels:
            for step in range(18):
                channels.append(round(128.0 + 0.5 * step, 1))
        return channels

    def _map_tower_mhz(self):
        """TOWERFREQ: every airfield tower frequency of the map in MHz (VHF high and UHF; the low bands are below any radio plan)."""
        found = []
        for airport in self.t.airports.values():
            radio = getattr(airport, "atc_radio", None)
            if not radio:
                continue
            if radio.vhf_high_hz:
                found.append(radio.vhf_high_hz / 1e6)
            if radio.uhf_hz:
                found.append(radio.uhf_hz / 1e6)
        return found

    def _field_vhf_mhz(self, base):
        """The VHF tower frequency of an airfield in MHz, or None (a carrier, or a field without one)."""
        if base.kind == BaseKind.CARRIER or not base.airport:
            return None
        radio = getattr(self.t.airports[base.airport], "atc_radio", None)
        if not radio or not radio.vhf_high_hz:
            return None
        return radio.vhf_high_hz / 1e6

    def _player_route(self, package, pkg_p, geom, geom_p, pf, pspec, pbase) -> list:
        """The player's route as waypoints without times: the same points the group is built with."""
        pw = plan_route(pf.role, (pbase.x, pbase.y), geom_p, pspec.profile, is_player=True, tanker_xy=None, jsow=getattr(pf, "kit", "") in JSOW_FLIGHT_KITS,
                        jsow_side=self._jsow_side(pkg_p, geom_p), keep_out=self._umbrella_keep(pkg_p), agm88_deg=self._agm88_deg(pkg_p, geom_p))
        if package.objective.type == ObjectiveType.FLEET_DEFENSE and pf.role == Role.CAP and (package.extra or {}).get("setpiece") and not pf.tag:
            self._raid_cap_station(package, geom, pw)               # v0.41.256: your racetrack is walked back clear of the SAMs like your wingmen's, and the card shows it
        self._add_cap2(pkg_p, pw, pspec, geom_p)               # Phase 8: the card shows CAP1 and CAP2, the same points the flight is built with
        return self._leg_rules(pkg_p, pf, pw, pspec, False, geom_p)          # S140c: and the turn points round the rings (the same legs the group is built with)

    def _reset_flight_lists(self):
        """Empty the lists and tables the flights of this mission fill."""
        self._sup_cts = []                                                   # HVAACAP / base BARCAP orbit tasks: their stop time is extended once the merged packages are known
        self._cover = []                                                     # v0.41.79: [{g, n, bf, rf, u}] the CAP pairs the hook watches (debrief.py COVER)
        self._relief_src = {}                                                # v0.41.78: callsign -> what _spawn_flight needs to build that support CAP's relief sorties
        self._relief_names = []                                              # relief flights built so far (their callsigns are taken)
        self._ct_flight = {}                                                 # id(orbit task) -> callsign of the support CAP it belongs to
        self._striker_egr = []                                               # v0.41.40: [((x, y), egress time)] of this mission's strikers
        self._flight_egr = {}                                                # FLIGHTEGR: id(flight) -> its own egress time (its EGR point, or when it leaves its station), for the package table
        self._no_push_flights = set()                                        # TOTPUSH: id(flight) of the flights built so far with no hold, so no timed push
        self._home_s = {}                                                    # id(flight) -> when that flight is home (its spawned route), for the kneeboard's DONE column of the other packages
        self._striker_wps = {}                                               # S86: package id -> its STRIKE / CAS flights' (natural pace) waypoints, for the time the strikers first cross the covering SAMs' reach
        self._striker_tgt = {}                                               # S38: package id -> its STRIKE / CAS flights' time over target, for the SEAD's window
        self._sead_info = {}                                                 # S86: id(SEAD flight) -> the reach-crossing numbers its push was timed with (probe)
        self._layer_impact = {}                                              # S183 rule 2: raid objective id -> when its SEAD missiles land (mission seconds), for the second wave behind it
        self._layer_gone = set()                                             # ...and the raids not flown in this mission (a second wave behind one is not built)
        self._deferred_raid = None                                           # S183 / S186: the anchor raid that waits for the raid it goes in behind (built after `_add_merged`)
        self._push_adj = {}                                                  # S38: id(flight) -> the push time an AI SEAD actually uses (timed to the strikers, not the push)
        self._commit_flights = []                                            # S158: AI cover flights the blue commit script watches (blue_commit.py)
        self._holds = []                                                     # v0.41.10: TARCAP / escort holds, extended to the last package over their target area
        self._you_hold = None                                                # S141d: the hold of a person's own station flight, only so the card can say when to leave (no task is attached to it)
        self._exit_s = None                                                  # S141d: when your flight leaves its station (the hold's end after _extend_holds)
        self._snipe_at = {}                                                  # v0.41.10: id(group) -> the station waypoint where max-range shots begin
        self._callins = []
        self._callin_lua = False                                           # v0.41.112: SQE_CALLIN is defined in the mission (red's wiring or blue's)
        self._hold_drawn = {}                                                # v0.41.343 (Phase 6a): red squadron id -> hold jets this build's scrambles drew (reserve.pick_red_hold)
        self._hot_calls, self._hot_flag = [], 0                              # v0.41.111: the base-BARCAP call-in (red_air_picture.py)
        self._recov = []                                                     # v0.41.25: the recovery net (see _recov_net)

    def _extend_support_caps(self, merged, rtb_s, manifest, despawn):
        """HVAACAP and base BARCAP guard the tanker, AWACS and home field: they stay until the last flight of ANY package in this mission is home
        (they used to leave 40 min after your TOT, so later merged packages flew with the tanker and AWACS unguarded)."""
        last_home = rtb_s
        for m_ in merged:
            if not m_.get("struck") and m_["rtb_s"] > last_home:
                last_home = m_["rtb_s"]
        last_home = last_home + 300
        for ct_ in self._sup_cts:
            src_ = self._relief_src.get(self._ct_flight.get(id(ct_)))
            if src_ is None:
                if last_home > ct_.params.get("stopCondition", {}).get("time", 0):
                    ct_.stop_after_time(int(last_home))
                continue
            full_ = int(max(src_["full"], last_home))
            if full_ <= src_["end"]:                                         # its first sortie covers the whole mission
                ct_.stop_after_time(full_)
                chain_ = []
            else:
                chain_ = self._spawn_reliefs(src_, full_, manifest, despawn)          # v0.41.78: the rest of the time is flown by relief sorties
            standby_ = self._spawn_replacement(src_, min(full_, src_["end"]), full_, manifest, despawn)         # v0.41.79: one standby pair per support CAP
            standby_ct_ = None
            if standby_ is not None and id(standby_) in self._relief_ct:
                standby_ct_ = self._relief_ct[id(standby_)][0]
            self._chain_rotation(ct_, chain_, full_, standby_ct_)            # GUARDROT: each pair waits on station for its relief
        if self._rotation_on:
            rule_ = triggers.TriggerStart(comment="SQE support CAP rotation")
            rule_.add_action(action.DoScript(String(RELIEF_ON_LUA)))
            self.m.triggerrules.triggers.append(rule_)

    def _fill_egress(self, pkg_table, player_egr_s, clock):
        """FLIGHTEGR (XO 2026-12-15: every flight has its own TOT and egress): each package table row gets that flight's own egress time.
        An attack flight's is its planned time over its own EGR point; a station flight's (TARCAP, sweep, escort) is when it leaves station,
        its hold's end after `_extend_holds`; yours is your timeline's Egress. A support patrol or a flight with neither shows "-"."""
        for hold in self._holds:
            flight_id = hold.get("flight")
            if flight_id is not None and not hold.get("you"):
                self._flight_egr[flight_id] = float(hold["end"])
        for row in pkg_table:
            egress_s = self._flight_egr.get(row.pop("flight", None))         # the link is only needed here
            if row["you"]:
                egress_s = player_egr_s
            row["egr"] = "-"
            if egress_s:
                row["egr"] = clock(egress_s)

    def _extend_station_holds(self, striker_tots, merged, tx, ty, ptot):
        """v0.41.38 (XO 2026-10-20): a TARCAP / escort stays until the LAST ground-attack flight of its own package is off target (+ the usual after-time),
        not just until its own station time (when the player flew the TARCAP, tgt was the TARCAP's own station: it left 7.5 min after arriving)."""
        events = [((tx, ty), ptot)]
        self._last_striker_s = None
        if striker_tots:
            self._last_striker_s = max(striker_tots)
            events.append(((tx, ty), self._last_striker_s))
        for m_ in merged:
            if not m_.get("struck") and m_.get("txy"):
                events.append((m_["txy"], m_["tot_s"]))
        if self._you_hold is not None:
            self._holds.append(self._you_hold)
        self._extend_holds(events, egr_events=self._striker_egr)
        # S141d: when your flight leaves its station: the same time an AI flight in your seat gets
        self._exit_s = None
        for hold in self._holds:
            if hold.get("you"):
                self._exit_s = hold["end"]
                break

    def _place_the_rest(self, package, extras, tx, ty, ptot, geom, manifest, despawn):
        """What goes in after every flight, in order of importance: the unit limit cuts from the end."""
        self._spawn_supply_in_radius(package, tx, ty, manifest, only_raid=True, max_units=RAID_SUPPLY_UNITS)       # v0.41.220: what a raid scramble is about is built before the raiders and the alert pairs use the unit limit
        self._spawn_reactive(package, extras, tx, ty, ptot, geom, manifest, despawn)
        self._spawn_parked_jets(package, manifest)
        self._dry_pass()
        self._spawn_supply_in_radius(package, tx, ty, manifest)
        self._dormant_red_extras(tx, ty, manifest, (AssetKind.EWR,))      # S89 F: red's other early-warning radars, live (detectors never sleep; a few units, so before the blue fields)
        self._dormant_blue_fields(tx, ty)                # S89 C: after everything else, so the sleeping defences never push a flight out
        self._dormant_red_extras(tx, ty, manifest, (AssetKind.SAM,))      # S89 F: the rest of red's SAM sites, asleep
        self._units_pre_wrecks = self._counts()["units"]
        self._place_carcasses()
        self._record_blue_sites(manifest)               # S215a: after the last blue field is placed: the debrief reads the sites' losses

    def _finish_card_route(self, pw, pkg_p, pf, pspec, pbase, geom_p) -> bool:
        """The last points of the card's route (EGR of a station route, TGT B, C...), added after every time was worked out. -> True when the targets have letters."""
        # S267b: a station route's EGR, as `_flight_route` gives your group (since S267 the card missed it, so its numbers after CAP2 were one short and the plain
        # F-14B card had no waypoint 3). Added only now, after every time above was worked out from the route without it, so the timing of the mission does not change.
        if self._add_station_egr(pw, pspec, pbase, geom_p):
            for index in range(1, len(pw)):
                if pw[index].name == "EGR":
                    pw[index].eta_s = pw[index - 1].eta_s + leg_seconds(pw[index - 1], pw[index])
        # TGTLETTERS: the card's route gets the same TGT B, TGT C... rows as your group (`_spawn_flight`), so the card and the jet number them alike
        self._bomb_card(pkg_p, pf)                             # BOMBSPER: the bombs each lettered building needs and who drops them
        if pf is not None and pf.is_player and not self.o.player_is_ai and not self._f14ab_player(pf):
            return self._add_target_letters(pw)
        return False

    def _card_rows(self, pw, pbase, pspec, geom_p, launch_s, rtb_s) -> list:
        """The route rows of the card, takeoff to landing: (name, x, y, time, altitude text, knots, note)."""
        to_note = self._short(pbase.name)
        if pbase.kind == BaseKind.CARRIER:                       # Case III wording: the leg to DEP is the departure radial
            to_note += f", depart radial {int(bearing(pbase.x, pbase.y, *geom_p.dep)):03d}"
        if self._start_kind != player_start.RUNWAY:
            to_note += ", " + player_start.words(self._start_kind, self._start_on_carrier)
        rows = [("TAKEOFF", pbase.x, pbase.y, launch_s, "", "", to_note)]
        for w in pw:
            if self._f14ab and w.name == "DEP":                 # S103e: the plain F-14B player skips the climb-out and goes straight to MSHL: no DEP row on the card
                continue
            altitude_text = f"{w.alt_ft // 1000}K"
            if w.agl:
                altitude_text = "AGL 0"
            elif w.rad:
                altitude_text = f"{w.alt_ft}AGL"
            rows.append((w.name, w.x, w.y, w.eta_s, altitude_text, w.speed_kts, w.note))
        if self._you_rcv is not None:
            # S264b: your RCV point on the way home to the boat, where your group has it (the same point, so the jet and the card agree)
            rcv = self._you_rcv
            rcv_s = rcv.eta_s
            if pw:
                rcv_s = pw[-1].eta_s + leg_seconds(pw[-1], rcv)
            rows.append((rcv.name, rcv.x, rcv.y, rcv_s, f"{rcv.alt_ft // 1000}K", rcv.speed_kts, rcv.note))
        rows.append(("RTB", pbase.x, pbase.y, rtb_s, "-", 300, self._rtb_note(pspec, pbase)))
        return rows

    def _card_labels(self, tp_points, rows, card_letters) -> dict:
        """Row index -> the name the card prints instead of the planner's: TP1, TP2... round SAM rings, TGT A with lettered targets."""
        labels = {}
        for point in tp_points:
            labels[point["index"]] = point["label"]
        if card_letters:
            for index, row in enumerate(rows):
                if row[0] == "TGT":
                    labels[index] = "TGT A"                 # TGTLETTERS: the card and the RIO messages say "TGT A", as the jet does
        return labels

    def _card_waypoints(self, rows) -> list:
        """The card's rows as waypoints, for the window's map."""
        waypoints = []
        for row in rows:
            altitude_ft = 0
            if row[4] not in ("", "-", "AGL 0") and not str(row[4]).endswith("AGL"):
                altitude_ft = int(str(row[4]).rstrip("K")) * 1000
            speed_kts = 0
            if str(row[5]).isdigit():
                speed_kts = int(row[5])
            waypoints.append(Wpt(row[0], row[1], row[2], altitude_ft, speed_kts, row[6]))
        return waypoints

    def _card_note(self, row, has_orbit) -> str:
        """The note a card row prints: only the rows where it says something new."""
        if row[0] in ("TGT", "TKR", "RTB", "DIVERT", "TAKEOFF", "BULLS") or row[0].startswith("TGT "):
            return row[6]
        if row[0] == "CAP1" and has_orbit:
            return row[6]
        return ""

    def _card_table(self, rows, n_route, labels, card_letters, pspec, pw, leave_s, clock):
        """The kneeboard's waypoint table as the jet numbers it, and the plain F-14B's by-hand rows. `n_route`: the rows that are the route; the rest are on the card only.
        `clock`: seconds after the start -> hh:mm:ss."""
        # S263c (XO 2026-12-03: "I asked for all to fix the bingo issue. I know I could navigate to them using tacan anyway"): DIVERT, TKR and BULLS are no longer
        # waypoints after the landing point in any jet (the plain F-14B never had them): on the card only, WP "-". S263 server runs: with them in the group
        # the AI wingmen called bingo early (at EGR on low fuel). The tanker's TACAN is in the briefing and on the card (`tkr_line`).
        has_orbit = False
        for w_ in pw:
            if w_.orbit:
                has_orbit = True
        windows = {"PUSH": "+/-30s", "TGT": "+/-1m", "SEAD": "+/-1m"}
        kn_rows = []
        hand_rows = []
        for i, r in enumerate(rows, 1):
            leg = ""
            if i < n_route:
                nx = rows[i]
                leg = f"{int(bearing(r[1], r[2], nx[1], nx[2])):03d}/{dist(r[1], r[2], nx[1], nx[2]) / NM:.0f}"
            tstr = ""
            if r[3]:
                tstr = clock(r[3])                                  # every time on the card is hh:mm:ss
            win = windows.get(r[0], "")
            if r[0] == "MSHL":
                win = f"hold to {clock(leave_s)}"
            elif r[0] == "CAP1" and self._exit_s is not None:
                win = f"leave {clock(self._exit_s)}"                  # S141d: card text only
            wp_text = pspec.wp_label(i)
            if self._f14ab:
                wp_text = self._f14ab_label(i, r, n_route)
            elif i > n_route:
                wp_text = "-"                                       # S263c: DIVERT / TKR / BULLS are on the card only
            kn_rows.append({"wp": wp_text, "name": labels.get(i - 1, r[0]), "time": tstr, "alt": r[4], "kts": str(r[5]), "leg": leg, "win": win,
                            "note": self._card_note(r, has_orbit)})
            # S175: a route point the plain F-14B cannot hold (its WP column is "-") goes on the by-hand page with its position, in route order
            if self._f14ab and i < n_route and kn_rows[-1]["wp"] == "-":
                hand_row = self._hand_row(rows, i, n_route)
                hand_row["name"] = labels.get(i - 1, hand_row["name"])
                hand_rows.append(hand_row)
                kn_rows[-1]["pos"] = hand_row["pos"]
        if card_letters and self._bld_words.get("A"):
            # TGTKIND: the TGT A row says first what building A is (the B, C... rows carry it in their own note)
            for kn_row in kn_rows:
                if kn_row["name"] in ("TGT", "TGT A"):
                    kn_row["bld"] = building_marks.label("A") + ": " + self._bld_words["A"] + "."
                    if self._bld_bombs.get("A"):
                        kn_row["bld"] = building_marks.label("A") + ": " + self._bld_words["A"] + ", " + self._bld_bombs["A"] + "."      # BOMBSPER
        for code, _x, _y in (self._f14ab or {}).get("extra", []):             # S103e: the nav target points the planner has no row for (the hostile area), right after HB so the card reads in flight order
            name = "HOSTILE"
            note = "Hostile area: nearest SAM site (navigation target point)"
            if code == "ST":
                name = "TARGET"
                note = "Package ground target (navigation target point)"
            kn_rows.insert(n_route, {"wp": code, "name": name, "time": "", "alt": "", "kts": "", "leg": "", "win": "", "note": note})
        return kn_rows, hand_rows

    def _add_tower_channel(self, pf, pspec, plan):
        """TOWERCH2 (XO 2026-12-09): on a ramp or deck start, ask the COMM2 Tower Channel export script on this PC to turn your COMM2 from CH1 (flight) to CH2
        (tower / carrier control) once the radio has power. DCS has no mission field for the selected channel, and moving the group frequency would move your
        wingmen's calls too, so a script on your PC turns the knob. The mission only writes the request (aircraft type, both frequencies in Hz)."""
        if not self.o.radio_tower or pf is None or not pf.is_player or self.o.player_is_ai:
            return
        if pf.aircraft not in TOWER_CH2_JETS:
            return
        ramp = self._start_kind == player_start.HOT or self._start_kind == player_start.COLD
        # A10PRST-RUNWAY (XO 2026-12-09): the A-10C's ARC-210 starts in MAN even on a runway start, so there the request asks for CH1 (both frequencies the
        # flight's): the script only turns it to PRST. Other jets already start on CH1 on the runway: no request.
        runway_prst = self._start_kind == player_start.RUNWAY and pf.aircraft in SWAPPED_RADIO_JETS
        if not ramp and not runway_prst:
            return
        flight = plan.comm2.get(1)
        tower = plan.comm2.get(2)
        if flight is None or tower is None:
            return
        target = tower
        if runway_prst:
            target = flight
        line = "SQERADIO|%s|%d|%d" % (pspec.dcs_type.id, round(flight.mhz * 1e6), round(target.mhz * 1e6))
        script = ("-- SQE COMM2 Tower Channel (TOWERCH2): the request for Scripts\\sqe_radio_export.lua on this PC\n"
                  "if io and lfs then\n"
                  "  local file = io.open(lfs.writedir() .. [[Logs\\SQE_radio.req]], \"w\")\n"
                  "  if file then\n"
                  "    file:write(\"" + line + "\\n\")\n"
                  "    file:close()\n"
                  "  end\n"
                  "end\n")
        rule = triggers.TriggerStart(comment="SQE COMM2 tower channel")
        rule.add_action(action.DoScript(String(script)))
        self.m.triggerrules.triggers.append(rule)

    def _add_rio_helpers(self, package, pf, rows, tp_points, leave_s):
        """Jester's helpers for a person's F-14 (RIO Enhancements). -> (the turnpoint line, the radar line) of the card."""
        turnpoint_line = ""
        if self.o.f14_turnpoints and pf is not None and pf.is_player and not self.o.player_is_ai and pf.aircraft in ("F-14B", "F-14BU"):
            turnpoint_line = self._add_rio_navigation(pf, rows, tp_points, leave_s)
            if self.o.f14_script_old:
                self.warns.append("RIO Enhancements: the installed navigation script is an older copy and will not work your waypoints. Update it in Settings > DCS integration.")

        radar_line = ""
        if self._radar_names:
            radar_line = self._add_rio_radar(pf)
            if self.o.f14_radar_old:
                self.warns.append("RIO Enhancements: the installed radar script is an older copy. Update it in Settings > DCS integration.")
        # S242: the Setup Bombs calls (the same export script as the radar calls): the player's F-14 on a bombing job
        # S270: off while `rio_bombs.SETUP_BOMBS_ON` is False
        if rio_bombs.SETUP_BOMBS_ON and self.o.f14_radar and pf is not None and pf.is_player and not self.o.player_is_ai and pf.aircraft in ("F-14B", "F-14BU") and pf.role == Role.STRIKE:
            bombs_line = self._add_rio_bombs(pf, package)
            if bombs_line:
                radar_line = (radar_line + " " + bombs_line).strip()
                if self.o.f14_radar_old:
                    self.warns.append("RIO Enhancements: the installed RIO script is an older copy and will not set up your bombs. Update it in Settings > DCS integration.")
        return turnpoint_line, radar_line

    def _support_of(self, package, slot):
        """The package's support aircraft in this slot ("AWACS", "TANKER1"), or None."""
        for support in package.support:
            if support.slot == slot:
                return support
        return None

    def _target_line(self, package, pbase, tx, ty, manifest) -> str:
        """v0.41.175: a target line for the briefing: where it is, from your home field, what is there."""
        line = (f"Target position {latlon(tx, ty, self.t)}, bearing {int(bearing(pbase.x, pbase.y, tx, ty)):03d} degrees, "
                f"{dist(pbase.x, pbase.y, tx, ty) / NM:.0f} nm from {pbase.name}.")
        target = self.state.assets.get(package.objective.target_id)
        if target is not None:
            line += f" {target.name} is {strength_word(target.health)}."
        return line + self._ramp_line(package, manifest)

    def _tanker_line(self, tanker, plan) -> str:
        """S103d / S263c: no jet has a tanker waypoint: the briefing and the card say where it is by TACAN."""
        # S263d: S262's tanker facts (Boss 2026-12-02: its own height and speed, not the player's refuelling height) moved here from the old TKR card row
        tanker_channel = plan.where("TANKER1")
        channel_text = ""
        if tanker_channel:
            channel_text = f" ({tanker_channel})"
        return (f"Tanker {tanker.label}: TACAN {plan.tacan.get('TANKER1', '')}, {plan.freq('TANKER1'):.3f} MHz{channel_text}, "
                f"{tanker.altitude_ft:,} ft, {tanker.speed_kts} kt. It is not a waypoint: find it on the A/A TACAN.")

    def _briefing_facts(self, package, pf, pspec, pbase, div, plan, whois, pkg_table, merged, n_def, date_str, bullseye, tx, ty, manifest) -> dict:
        """What the briefing and the kneeboard print beside the route: codes, fuel, weather, intel, target, tanker and AWACS lines."""
        mode3 = self._mode3(package, pf)
        laser = self._laser(package, pf)
        link16 = False
        for row in whois:
            if row["stn"] != "-":
                link16 = True
        alert_lines = []
        for number, alert in enumerate(self._alerts, 1):
            alert_lines.append(f"Scramble {number} ({alert['ty']}, {alert['b']})")
        merged_numbers = []                                    # v0.41.351: a raid blue did not detect is never named
        for m_ in merged:
            if not m_.get("struck") and not m_.get("unseen"):
                merged_numbers.append(m_["number"])
        x = {"date": date_str, "mode3": mode3, "laser": laser, "bingo": f"{pspec.bingo_lbs:,}", "joker": f"{pspec.joker_lbs:,}",
             "bullseye": bullseye, "divert": div.name, "weather": weather.describe(self.wx), "weather_short": weather.metar(self.wx), "wx_notes": self.wx_notes,
             "link16": link16, "pkg_table": pkg_table,
             "n_def": n_def, "intel": self._intel, "ecm_player": self._ecm_player, "qra": alert_lines, "merged_nums": merged_numbers}
        if package.objective.type in (ObjectiveType.STRIKE, ObjectiveType.CAS, ObjectiveType.DEAD, ObjectiveType.COUNTER_AIR):
            x["target_line"] = self._target_line(package, pbase, tx, ty, manifest)
        tanker = self._support_of(package, "TANKER1")
        if tanker is not None:
            x["tkr_line"] = self._tanker_line(tanker, plan)
        awacs_line = self._awacs_picture_line(tx, ty)
        if awacs_line:
            x["awacs_line"] = awacs_line
        # S258: DCS makes each AWACS a Link 4 host by itself, on a frequency it picks (the ActivateLink4 command is refused on aircraft), so the card says where the F-14B finds it
        if pf.aircraft == "F-14B" and not self.o.player_is_ai and self._support_of(package, "AWACS") is not None:
            x["link4_line"] = LINK4_AWACS_LINE
        return x

    def _radio_tune_flags(self, package, pf, plan):
        """The flags that say one of your radios is on a frequency: (AWACS flags, AWACS MHz, flight flags). Empty for a jet whose radio cannot be read: always counts as tuned."""
        o = self.o
        tune_flags = []
        tune_mhz = 0.0
        if o.awacs_tuned and not o.player_is_ai and self._support_of(package, "AWACS") is not None:
            tune_mhz = float(plan.freq("AWACS"))
            tune_flags = self._tune_triggers(pf.aircraft, tune_mhz)           # v0.41.215
        # S261 (XO 2026-12-01: "just wingmen, awacs, tower, jtac, etc, and only when tuned"): your wingmen's calls need a radio on your flight's frequency, as the AWACS calls need the AWACS one
        flight_tune_flags = []
        if o.awacs_tuned and not o.player_is_ai and pf.aircraft in FLIGHT_TUNE_READABLE:
            flight_tune_flags = self._tune_triggers(pf.aircraft, float(plan.freq("FLIGHT")))
        return tune_flags, tune_mhz, flight_tune_flags

    def _timed_calls(self, package, plan, pf, pspec, awacs_label, push_s, tot_s) -> list:
        """The radio calls that come by the clock: [(seconds, text)]: tanker on station, push, five minutes to TOT, and the other flights' reports."""
        calls = []
        you = pf.callsign.upper()
        tanker = self._support_of(package, "TANKER1")
        if tanker is not None:
            where = f"{plan.where('TANKER1')}."
            if pspec.fc3:
                where = f"{plan.freq('TANKER1'):.3f}."
            calls.append((25, f"{tanker.label.upper()} to {you}: on station, TACAN {plan.tacan.get('TANKER1', '')}, " + where))
        calls.append((push_s, f"{awacs_label.upper()} to {you}: package, push, push, push."))
        if tot_s - 300 > 60:
            calls.append((tot_s - 300, f"{awacs_label.upper()} to {you}: five minutes to TOT."))
        calls += self._fcalls
        return calls

    def _install_mission_hook(self, package, pf, pbase, manifest, despawn, calls, sounds, awacs_label, merged, ptot, tune):
        """Put SQE's mission script in: calls, gates, alerts, kills and the state file. `sounds`: (any call, a call to you); `tune`: what `_radio_tune_flags` gave."""
        st = self.state
        o = self.o
        sound, sound_you = sounds
        tune_flags, tune_mhz, flight_tune_flags = tune
        self._quiet_ruin_blasts()
        for gt_ in self._gates:                                    # every SEAD flight of this mission on the site, merged packages included (they spawned above)
            gt_["seads"] = list(self._sead_grps.get(gt_["site"], []))
        landed_despawn = []
        if o.ai_despawn_on_land:
            landed_despawn = despawn
        hook_calls = []                                            # (time, text, is it to you)
        for call_s, call_text in calls:
            hook_calls.append((call_s, call_text, f"TO {pf.callsign.upper()}:" in call_text.upper()))
        enemy_air = []                                             # v0.41.324: the parked jets are real aircraft now: kills on them are attributed like any red jet
        for group_row in manifest.groups:
            if group_row["kind"] == "enemy_air":
                enemy_air += group_row["units"]
        jams = {}
        jamw = {}
        if o.ecm_script:
            jams = self._jams
            jamw = self._jamw
        watch = []                                                 # v0.41.317: the all-AI test flight is watched too (AWACS said "no further tasking" while it was still inbound)
        for flight, group in self.flight_groups:
            if not flight.tag and (not flight.is_player or o.player_is_ai):
                watch.append(group.name)
        done_after = float(ptot)
        for m_ in merged or []:
            done_after = max(done_after, float(m_["tot_s"]))
        awacs_unit = ""
        if self._support_of(package, "AWACS") is not None:
            awacs_unit = f"{awacs_label} 1-1"
        damage_labels = {}                                         # unit name -> label for the damage calls; "*" marks a tanker / AWACS
        if o.damage_calls:
            damage_labels.update(self._ulabels)
            for unit_name, label in self._support_lbl.items():
                damage_labels[unit_name] = "*" + label
        home_point = None
        if pbase.kind == BaseKind.AIRFIELD:
            home = self._pt(pbase.x, pbase.y)
            home_point = [home.x, home.y]
        install_hook(self.m, st.campaign_id, manifest.sortie, package.id, landed_despawn, manifest.player_unit,
                     group=pf.callsign, calls=hook_calls, wps=[], sound=sound, sound_you=sound_you, flights=self._ulabels, bomb_tgt=self._bomb_tgt,
                     enemy_air=enemy_air,
                     sites=self._hook_sites(manifest), ruins=self._ruin_sites, gates=self._gates, ai_test=bool(o.player_is_ai), gate_km=DEAD_GATE_KM, jams=jams, jamw=jamw,
                     watch=watch,
                     done_after=done_after, awacs=awacs_label.upper(), splash=bool(o.splash_damage),
                     rwyq=self._rwyq, prwy=self._prwy, prwy_hold_s=max(PRWY_HOLD_S, int(self._p_times[0]) + PRWY_HOLD_AFTER_S), alerts=self._alerts, cover=self._cover, ecm_player=self._ecm_player, ecm_msg=bool(o.ecm_status),
                     scrub=self._scrub, casdone=self._casdone, tune_flags=tune_flags, tune_mhz=tune_mhz, flight_tune_flags=flight_tune_flags, awacs_unit=awacs_unit,
                     dmg=damage_labels, dmg_on=bool(o.damage_calls),
                     cfg={"splash_damage": bool(o.splash_damage), "ecm_script": bool(o.ecm_script), "version": __import__("sqe").__version__,
                          # v0.41.17: your wingmen leave at the boat (10 nm) once you are back, after your TOT
                          "cvrec": self._wing_recovery(pbase, ptot), "recov": list(self._recov),
                          "phome": home_point,
                          "rwys": runways.fields_for_hook(st, self.t), "craters": self._crater_blasts,
                          "blue_places": self._blue_places(),
                          "magvar": runways.mag_var_deg()})          # S184: bullseye bearings in the shot calls are magnetic (the pack's `mag_var_deg`, east positive)

    def _numbering_note(self, pspec) -> str:
        """How this jet numbers its waypoints, for the card."""
        if not pspec.first_wp_label:
            return "waypoint 1 = start point"
        if self._f14ab:
            return ("0 for the start point, then 1, 2, 3, HB = landing. IP / ST / DP / HA are navigation target points (DP = CAP2, ST = the package target, "
                    "HA = the hostile area); every other point is on this card only")
        return f"{pspec.first_wp_label} for the start point, then 1, 2, 3..."

    def _other_packages(self, merged) -> list:
        """The card's rows for the other packages in this mission (never one blue did not detect)."""
        others = []
        for m_ in merged:
            if m_.get("unseen"):
                continue
            status = ""
            if m_.get("struck"):
                status = "already struck, heading home; its target is in ruins"
            elif m_.get("underway"):
                status = "airborne when you start"
            others.append({"line": f"#{m_['number']} {other_package_name(m_['title'], m_['objective'])}", "push": m_["push"], "tot": m_["tot"], "rtb": m_["rtb"],
                           "flights": m_["flights"], "status": status})
        return others

    def _kneeboard_context(self, package, pf, pspec, pbase, div, plan, x, whois, threats, merged, route, tx, ty) -> dict:
        """Everything the kneeboard pages print. `x`: what `_briefing_facts` gave; `route`: the waypoint table, by-hand rows, RIO lines and route line of the build."""
        cbu_aim = self._cbu_card(package, pf)              # VEHCLUMP: where your cluster bombs cover the most soft vehicles
        tdata = ""
        buildings = []
        if pf.role in (Role.STRIKE, Role.SEAD, Role.CAS):
            tdata = f"TARGET  {latlon(tx, ty, self.t)}   ({package.objective.description})"
            buildings = self._building_rows(tx, ty)
        intel = []                                         # shorter words than the briefing: the card's lines are narrow
        for line in self._intel:
            line = line.replace(" are within reach of the target area and may be sent to reinforce.", " may reinforce.")
            line = line.replace(" are on cockpit alert and may launch to help.", " on alert, may launch.")
            intel.append(line)
        nav = []
        for nav_row in (self._nav_row("HOME", pbase), self._nav_row("DIVERT", div)):
            if nav_row:
                nav.append(nav_row)
        return {"date": x["date"], "callsign": f"{pf.callsign}-1", "role": task_label(pf, package.objective), "objective": package.objective.description,
                "comm1": plan.comm1, "comm2": plan.comm2, "radio_names": RADIO_NAMES.get(pf.aircraft), "fc3": pspec.fc3, "waypoints": route["table"], "jet": pspec.display,
                "numbering": self._numbering_note(pspec),
                "bingo": x["bingo"], "joker": x["joker"], "weather": x["weather_short"], "mode3": x["mode3"], "laser": x["laser"],
                "tkr_line": x.get("tkr_line", ""), "awacs_line": x.get("awacs_line", ""), "link4_line": x.get("link4_line", ""), "bullseye": x["bullseye"],
                "whois": whois, "link16_off": not getattr(self.state, "link16", True), "threats": threats, "n_def": x["n_def"], "target_data": tdata, "cbu_aim": cbu_aim,
                "buildings": buildings, "bomb_line": self._bomb_line, "bomb_dumb": self._bomb_dumb, "slam_note": self._slam_note,
                "others": self._other_packages(merged),
                "intel": intel,
                "zulu_note": self._zulu_note(), "msa": relief.msa_ft(self._poly), "detour_line": self._detour_line(route["points"]),
                "turnpoint_line": route["turnpoint_line"],
                "radar_line": route["radar_line"],
                "hand_table": route["hand_table"],
                "nav": nav}

    def _skip_landing(self, base) -> bool:
        """v0.41.18: does an AI flight going home to this base get recovered short of it instead of landing (Settings: AI landings)?"""
        mode = (self.o.ai_land_carrier if base.kind == BaseKind.CARRIER else self.o.ai_land_field) or "never"
        return mode == "always" or (mode == "home" and base.id == getattr(self, "_main_base", None))

    def _blue_places(self) -> list:
        """S130b: the names of blue's own landing places in this mission: every airfield painted blue and every blue ship. The hook asks the game whose a place is; this list
        is only its fallback when that call fails. A jet that lands anywhere else (a red or a neutral field) is captured or interned (`debrief.stranded_jets`)."""
        names = []
        for blue_base in self.state.bases.values():
            if blue_base.kind == BaseKind.AIRFIELD and blue_base.airport:
                names.append(blue_base.airport)
        painted_blue = (theatres.active().get("painted_airports") or {}).get("blue", [])
        for airport_name in painted_blue:
            if airport_name in self.t.airports:
                names.append(airport_name)
        for ship_group in self.ship.values():
            for ship_unit in ship_group.units:
                names.append(ship_unit.name)
        return sorted(set(names))

    def _wing_recovery(self, pbase, tot_s):
        """v0.41.18: the hook's watch on your wingmen: recovered at your home base (10 nm) once you are back after your TOT, when that base type is
        set to skip landings (always / home both apply: it is your home). None otherwise."""
        o = self.o
        if o.player_is_ai or not self._skip_landing(pbase):
            return None
        if pbase.kind == BaseKind.CARRIER:
            return {"cv": self.ship[pbase.id].units[0].name, "r": CV_RECOVER_NM * NM, "t": float(tot_s or 0)} if pbase.id in self.ship else None
        p = self.apt[pbase.id].position
        return {"x": p.x, "z": p.y, "r": CV_RECOVER_NM * NM, "t": float(tot_s or 0)}

    def _add_merged(self, anchor, extras, P0, manifest, despawn, atc, div_mhz, div_name, clock, ruins=()) -> list:
        """Fold extra packages into this mission. Their flights are AI, airborne on their own schedule (late-activated so they push at
        THEIR time), with their own geometry, route and TOT. Support (tanker, AWACS, HVAACAP, base BARCAP) is shared, so tag flights are skipped."""
        from types import SimpleNamespace
        st = self.state
        def hm(p):
            return int(p.start[:2]) * 60 + int(p.start[3:5])
        used = {f.callsign for f in anchor.flights}
        out = []
        ruin_ids = {x.id for x in ruins}
        self._merged_units = getattr(self, "_merged_units", 0)
        prev_ = self._counts()["units"]
        prev_id = None
        in_front = []
        behind = []
        for extra_package in extras:
            extra_plan = extra_package.extra or {}
            if extra_plan.get("layer_of") or extra_plan.get("flank_after"):
                behind.append(extra_package)                      # S183 / S186: a raid that goes in behind another is built after it (it needs that raid's missile time)
            else:
                in_front.append(extra_package)
        for k, x in enumerate(in_front + behind + [r for r in ruins if r.id not in {e.id for e in extras}]):
            now_ = self._counts()["units"]                  # what the previous package brought (flights, its sites, ruins) is exempt from the base limit
            self._merged_units += now_ - prev_
            if prev_id is not None:
                self._pkg_units[prev_id] = now_ - prev_      # S139a: what that package added (0 for a skipped one), for `Session.fly`'s unit budget
            prev_, prev_id = now_, x.id
            xp = copy.deepcopy(x)
            xp.flights = [f for f in xp.flights if not f.tag]
            for f in xp.flights:
                f.is_player = False
                nm, no = f.callsign.rsplit(" ", 1)
                no = int(no)
                while f"{nm} {no}" in used:           # callsigns must be unique across the whole mission
                    no += 1
                f.callsign = f"{nm} {no}"; used.add(f.callsign)
            manifest.cur_pkg = xp.id
            # the flight the package's timeline is built on; a SEAD package's JSOW slingers never lead it (its event is the HARM salvo, which they are timed to)
            lead = None
            lead_score = None
            for lead_candidate in xp.flights:
                lead_weight = 2
                if getattr(lead_candidate, "kit", "") not in JSOW_FLIGHT_KITS:
                    lead_weight = {Role.STRIKE: 3, Role.SEAD: 3, Role.CAS: 3}.get(lead_candidate.role, 1)
                candidate_score = lead_weight * 10 + lead_candidate.count
                if lead_score is None or candidate_score > lead_score:
                    lead = lead_candidate
                    lead_score = candidate_score
            base2, spec2 = st.bases[lead.base_id], AIRCRAFT[lead.aircraft]
            tx2, ty2 = self._target_xy(xp)
            tx2, ty2 = self._jitter_primary(xp, tx2, ty2)
            raid2 = xp.objective.type == ObjectiveType.FLEET_DEFENSE            # v0.41.101: a raid scramble folded in: its target is a field, not an asset
            tgt2 = st.assets.get(xp.objective.target_id) if raid2 else st.assets[xp.objective.target_id]
            if tgt2 is None:
                tgt2 = SimpleNamespace(id=xp.objective.target_id, x=tx2, y=ty2)
            mshl2 = tm.package_marshal(st, (base2.x, base2.y), bearing(base2.x, base2.y, tx2, ty2), (tx2, ty2), xp.flights)
            geom2 = make_geometry(base2.x, base2.y, tx2, ty2, spec2.profile, mshl2, carrier=base2.kind == BaseKind.CARRIER,
                                  vary_deg=f117.approach_deg(st, xp, (base2.x, base2.y), tx2, ty2, spec2.profile) if f117.is_job(xp.objective) else 0.0)
            skip = {tgt2.id} if xp.objective.type == ObjectiveType.DEAD else set()
            if not raid2:
                geom2.egr = (tm.first_safe_egress(st, tx2, ty2, geom2.hdg, skip) or
                             tm.safe_egress(st, tx2, ty2, geom2.hdg, spec2.profile.egress_nm, tm.cluster_ids(tgt2)) or geom2.egr)
            # timeline: this package pushes (start difference) minutes after yours. An EARLIER package has a negative offset: it is already underway when the mission starts.
            P0x = P0 + (hm(xp) - hm(anchor)) * 60.0
            geom2.tier = self._pick_tier(geom2, lead.role, spec2.profile, tx2, ty2, {tgt2.id} if xp.objective.type == ObjectiveType.DEAD else ())
            self._flight_plans(geom2, xp, tx2, ty2, {tgt2.id} if xp.objective.type == ObjectiveType.DEAD else ())
            cs2_ = self._cover_staggers(xp, geom2)                 # S141a
            pw2 = plan_route(lead.role, (base2.x, base2.y), geom2, spec2.profile, is_player=True, tanker_xy=None, jsow=getattr(lead, "kit", "") in JSOW_FLIGHT_KITS,
                             keep_out=self._umbrella_keep(xp))
            self._add_cap2(xp, pw2, spec2, geom2)
            assign_times(pw2, 0.0, P0x + cs2_.get(id(lead), stagger(xp, lead.role)))
            pu = next((w for w in pw2 if w.name == "PUSH"), None)
            if pu is not None and P0x + cs2_.get(id(lead), stagger(xp, lead.role)) < pu.eta_s:            # it pushes before it could even have reached its marshal point in this timeline: shift the whole leg after PUSH
                sh = (P0x + cs2_.get(id(lead), stagger(xp, lead.role))) - pu.eta_s
                for w in pw2:
                    w.eta_s += sh
            tg2 = objective_wp(pw2) or pw2[-1]
            if xp.objective.type == ObjectiveType.DEAD and xp.objective.aim in SEAD_AIMS and tg2.action == "SEAD":
                # the builder's sync: a SEAD package on the same ground as one already timed in this mission reaches its HARM point with it.
                # The planner's estimate can be minutes off (v0.39.21 run: it timed the USAF package from Kutaisi, the mission flew it from Senaki,
                # and the Navy HARMs came 3.7 minutes after the USAF ones); here the real routes are known.
                ref_ = next((r for r in self._agm88_refs if dist(r[0], r[1], tgt2.x, tgt2.y) <= SEAD_WAVE_KM * 1000), None)
                if ref_ is None:
                    self._agm88_refs.append((tgt2.x, tgt2.y, tg2.eta_s))
                elif abs(ref_[2] - tg2.eta_s) >= 5:
                    dt_ = ref_[2] - tg2.eta_s
                    P0x += dt_
                    for w in pw2:
                        w.eta_s += dt_
            eg2 = next((w for w in pw2 if w.name == "EGR"), pw2[-1])
            rtb2 = eg2.eta_s + leg_seconds(eg2, Wpt("RTB", base2.x, base2.y, 0, 300))
            struck = tg2.eta_s < -60
            if raid2 and (struck or rtb2 <= 0 or (xp.id in ruin_ids and not struck)):
                if not hasattr(self, "_layer_gone"):
                    self._layer_gone = set()
                self._layer_gone.add(xp.objective.id)             # S183: this raid is not flown in this mission: a second SEAD wave behind it is not built either
            if xp.id in ruin_ids and not struck:
                continue                                       # an earlier package that has not struck yet and is not a merge candidate: left to the war sim
            ruined = False
            if struck and xp.id in self._preroll and xp.objective.type not in (ObjectiveType.BARCAP, ObjectiveType.FLEET_DEFENSE) \
                    and xp.objective.target_id not in self.groups_by_asset and len(self._ruin_sites) < 3:
                self._add_ruin(xp, tx2, ty2, self._preroll[xp.id], manifest)
                ruined = True
                if rtb2 <= 0:
                    continue                                   # struck and already landed: just the ruins, no aircraft
            elif rtb2 <= 0 or struck:                          # it has already struck and gone home before the mission starts: not flown, the war sim resolves it
                if xp.id not in ruin_ids:
                    self.warns.append(f"package #{xp.number} had already finished before your start and is not in this mission")
                continue
            if not ruined and not raid2:
                self._spawn_opfor_ground(xp, tx2, ty2, manifest, [(base2.x, base2.y), geom2.mshl, geom2.push, geom2.ip, (tx2, ty2), geom2.egr])
                tx2, ty2 = self._aim_at_a_building(xp, geom2, tx2, ty2)            # S218 / S222
                self._cas_floor_for(geom2, xp, tx2, ty2)                 # S92: the target column is live now, so its own air defence counts in the floor
            # TOWERFREQ: the same spread over 128.0 to 136.5, but only on channels no airfield tower of the map uses
            free_channels = self._free_merged_channels()
            freqs = []
            for i, f in enumerate(xp.flights):
                channel = free_channels[(k * 7 + i * 3) % len(free_channels)]
                freqs.append(SimpleNamespace(callsign=f.callsign, mhz=channel))
            def package_freq(slot, _k=k):
                return 252.0 + 3.5 * (_k + 1)
            plan2 = SimpleNamespace(package_flights=freqs, freq=package_freq, others_mhz=self._others_mhz or free_channels[0])
            tots = []
            cas_tot = None
            # TOTPUSH: page 3's push is the own push of the flight that holds and is last on target (the strikers in a strike package). The strikers' push
            # itself (P0x) read after the TOT for a SEAD stage with no strikers, and a package of patrols only (no hold) has no push: "-"
            push_text = "-"
            last_holding_tot = None
            for i, f in enumerate(xp.flights):
                psh = P0x + cs2_.get(id(f), stagger(xp, f.role))
                g, tot_f = self._spawn_flight(xp, f, plan2, geom2, None, None, psh, tg2.eta_s, rtb2, i, manifest, despawn)
                holds = g is not None and id(f) not in self._no_push_flights
                if holds and tot_f and (last_holding_tot is None or tot_f > last_holding_tot):
                    last_holding_tot = tot_f
                    push_text = clock(self._push_adj.get(id(f), psh))
                if tot_f:
                    tots.append(tot_f)
                if f.role == Role.CAS and tot_f:
                    cas_tot = tot_f
            if raid2:
                self._spawn_raid(xp, tx2, ty2, tg2.eta_s, geom2, manifest)       # the raiders themselves, timed to the scramble's station
            if xp.objective.type == ObjectiveType.CAS and xp.jtac:
                self.armor_id = xp.objective.target_id
                self.armor_center = self.site_pos.get(self.armor_id)
                self.cas_tot = cas_tot
                self._spawn_cas_support(xp, plan2, geom2, manifest)
            tot = max(tots) if tots else tg2.eta_s
            # DONE on the kneeboard: when the package's flights are really home, from their spawned routes. The planner route's time (rtb2) can
            # fall before the TOT: a raid intercept's route is re-timed to its scramble station. rtb_s too: the support CAPs stay until then (`last_home`, GUARDROT).
            done_s = rtb2
            for f in xp.flights:
                home_s = self._home_s.get(id(f))
                if home_s is not None and home_s > done_s:
                    done_s = home_s
            out.append({"id": xp.id, "number": xp.number, "objective": xp.objective.description, "type": xp.objective.type.value, "title": xp.title, "txy": (tx2, ty2),
                        "start": xp.start, "push": push_text, "tot": clock(tot), "rtb": clock(done_s), "tot_s": tot, "rtb_s": done_s, "underway": P0x < 0, "struck": ruined, "unseen": bool((xp.extra or {}).get("unseen_raid")),
                        "flights": ", ".join(f"{f.callsign} {f.count}x{f.aircraft}" for f in xp.flights)})
        self._merged_units += self._counts()["units"] - prev_
        if prev_id is not None:
            self._pkg_units[prev_id] = self._counts()["units"] - prev_
        return out

    def _alert_group(self, side, name, typ, ap, maintask, start, size, toward, key=None):
        """An alert / scramble group: hot on the ramp, held, and it taxis when called (v0.40.7; the runway stays free for flights that are
        scheduled to take off). A field with no parking for the type: the group waits, hidden, for the runway instead, and the mission
        hook lines it up there when it is called, at least RWY_STAGGER_S after the last group that went from that runway (and only once you
        have left it, at your own field). -> (group, "ramp" | "rwy")"""
        # v0.41.0: no taxiing. The v0.40.10 run's ramp starts took 3 to 11 minutes from the call to the air and two pairs at Sukhumi never
        # made it (DCS AI taxiing); the runway-queued pairs were airborne in about 45 s. Every alert pair now waits hidden and appears on the
        # runway ALERT_TAXI_S after it is called (the taxi it would have done), RWY_STAGGER_S apart at one runway.
        # v0.41.80 (XO's experiment, optional setting): at a LAND field the pair may instead wait hot on the ramp, uncontrolled, and taxi when called
        # (AITaskPush StartCommand). Not at your own field (your ramp start is there), and only when the field has parking for the type; otherwise
        # the hidden runway start above.
        if getattr(self.o, "hot_ramp_scrambles", False) and not key and self._prwy != f"{self.usa.name}:{ap.name}":
            g = self._from_airport(side, name, typ, ap, maintask, StartType.Warm, size, quiet=True)
            if g is not None:
                self._note_alert(name, ap.name, typ)
                return g, "ramp"
        g = self.m.flight_group_from_airport(side, name, typ, ap, maintask=maintask, start_type=StartType.Runway, group_size=size)
        g.late_activation = True
        self._note_alert(name, ap.name, typ)
        self._rwyq.append({"g": name, "f": self._flag_n, "b": key or f"{side.name}:{ap.name}"})
        return g, "rwy"

    def _call_by_flag(self, g, how, flag) -> None:
        """v0.41.80: a pair the hook calls by a flag (a relief, a standby): on the hidden runway start the hook puts it on the runway itself; a hot ramp
        pair is started by a trigger when the flag is set."""
        if how != "ramp":
            return
        g.add_trigger_action(task.StartCommand())
        g.uncontrolled = True
        trig = triggers.TriggerOnce(comment=f"start {g.name}")
        trig.add_condition(condition.FlagIsTrue(int(flag)))
        trig.add_action(action.AITaskPush(g.id, 1))
        self.m.triggerrules.triggers.append(trig)

    def _note_alert(self, name, where, typ) -> int:
        """A trigger flag for this alert group (its scramble trigger sets it) and its line in the hook's alert log."""
        self._flag_n += 1
        self._alerts.append({"g": name, "f": self._flag_n, "b": where, "ty": getattr(typ, "id", str(typ)), "sq": ""})
        return self._flag_n

    def _from_airport(self, side, name, typ, ap, maintask, start, size, quiet=False):
        """None when the runway is taken and the field has no parking for this type: a second group on the runway would collide with the first."""
        try:
            return self.m.flight_group_from_airport(side, name, typ, ap, maintask=maintask, start_type=start, group_size=size)
        except Exception:
            if not quiet:
                self.warns.append(f"{name} left out: {ap.name} has its runway taken and no parking for the type")
            return None

    def _clear_spawn(self, s0, wps, act_s) -> None:
        """Two flights on the same route and schedule (the two SEAD flights of a package already underway) used to appear at the same point
        and height and fly into each other at mission start: v0.39.24 run, 4 pairs collided in the first 2 minutes and 9 jets were lost."""
        nxt = next((w for w in wps[1:] if dist(s0.x, s0.y, w.x, w.y) > 100), None)
        hdg = bearing(s0.x, s0.y, nxt.x, nxt.y) if nxt is not None else 0.0
        s0.x, s0.y, alt = self._sep(s0.x, s0.y, s0.alt_ft * FT, hdg, act_s)
        s0.alt_ft = alt / FT

    def _sep(self, x0, y0, a0, hdg, t=0.0):
        """An airborne group's spawn point, moved 2 km to the side and 1000 ft up (further if needed) when another group would appear within
        2 km and 300 m of it, within 90 s of it. Both coalitions share the list: a mid-air at spawn kills either side."""
        for k in range(12):
            x, y = offset(x0, y0, hdg + 90, SPAWN_SEP_M * ((k + 1) // 2) * (1 if k % 2 else -1)) if k else (x0, y0)
            alt = a0 + 1000 * FT * ((k + 1) // 2)
            if not any(dist(x, y, ox, oy) < SPAWN_SEP_M and abs(alt - oa) < 300 and abs(t - ot) < 90 for ox, oy, oa, ot in self._air_spawns):
                break
        self._air_spawns.append((x, y, alt, t))
        return x, y, alt

    def _add_ruin(self, xp, x, y, roll, manifest) -> None:
        """Smoke and fire where an earlier package already struck. Success: a destroyed site (three plumes, big fire). Failure: a single small fire.
        Kept to a handful of effects so VR performance is untouched. The roll was made in advance and is applied to the war at debrief."""
        ok = bool(roll.get("success"))
        if xp.objective.type == ObjectiveType.DEAD and roll.get("dead") and not roll.get("killed"):
            ok = False
        if xp.objective.type == ObjectiveType.DEAD and not roll.get("dead") and roll.get("blinded"):
            ok = False                                         # a SEAD-only package blinds the radars; it does not leave a burning site
        # v0.41.19: an airfield's ruins are smoke only, no blast: the blast at 4 s killed the Gudauta airbase object in DCS, which then started
        # nobody there (its alert pairs stuck in the v0.41.12 and v0.41.14 runs)
        af_ = xp.objective.type == ObjectiveType.COUNTER_AIR or any(dist(x, y, b.x, b.y) < 6000 for b in self.state.assets.values() if b.kind == AssetKind.AIRFIELD)
        self._ruin_sites.append({"x": x, "z": y, "n": 3 if ok else 1, "r": 110 if ok else 40, "p": 2 if ok else 3, "dn": 0.9 if ok else 0.6,
                                 "pw": 0 if af_ else (120 if ok else 40), "s": self.vrng.uniform(0, 6.28)})
        manifest.ruins.append({"id": xp.id, "number": xp.number})

    def _quiet_ruin_blasts(self) -> None:
        """RUINBLAST: a ruin keeps its smoke and fires but loses its blast (pw 0, as at an airfield) when a ground unit or static of this mission stands
        within its reach. The ruin is decided while the merged packages are built; a dormant site or a later placement can still put units on that spot,
        and the blast killed them with no shooter (XO's Viper Tide sortie 2026-12-12: three SA-2 launchers and the fuel farm guard at Gudauta, 0:04),
        which the debrief then counts against the site even when the earlier strike had failed. Called once every group is in, before the hook is written."""
        positions = []
        for coalition in self.m.coalition.values():
            for country in coalition.countries.values():
                for attribute in ("vehicle_group", "static_group"):
                    for group in getattr(country, attribute, []):
                        for unit in group.units:
                            positions.append((unit.position.x, unit.position.y))
        for ruin in self._ruin_sites:
            if ruin["pw"] <= 0:
                continue
            # the blasts sit on the ruin's centre and up to `r` metres from it (hook_lua RUINS)
            reach_m = ruin["r"] + RUIN_BLAST_CLEAR_M
            for x, y in positions:
                if dist(x, y, ruin["x"], ruin["z"]) <= reach_m:
                    ruin["pw"] = 0
                    break

    def _dry_pass(self) -> None:
        """Last step before saving: any ground group with a unit (or a driving destination) in the water is moved as a whole, as little as possible,
        to where all of it is on dry land. The JTAC moves with its task force. Uses the shipped water map, otherwise the rough coastline."""
        from . import seacheck
        def dry(x, y):
            return seacheck.site_ok(x, y, 150.0)
        groups = []
        for coal in self.m.coalition.values():
            for c in coal.countries.values():
                groups += list(getattr(c, "vehicle_group", []))
        shifts = {}

        def pts(g):
            return [(u.position.x, u.position.y) for u in g.units] + ([(g.points[-1].position.x, g.points[-1].position.y)] if len(g.points) > 1 else [])

        def fits(g, dx, dy):
            for px, py in pts(g):
                if not dry(px + dx, py + dy):
                    return False
            # S226: a moved group must not end up with an off-road leg through the sea
            for number in range(1, len(g.points)):
                before = g.points[number - 1].position
                after = g.points[number].position
                if g.points[number].action != PointAction.OffRoad:
                    continue
                if not self._dry_part((before.x + dx, before.y + dy), (after.x + dx, after.y + dy))[1]:
                    return False
            return True

        def is_jtac_group(group):
            return group.name.startswith("Axeman")
        order = sorted(groups, key=is_jtac_group)        # task forces before their JTAC (False sorts before True)
        for g in order:
            if not g.units:
                continue
            dx = dy = 0.0
            if g.name.startswith("Axeman "):
                num_ = g.name.split()[1].split("-")[0]
                tf = shifts.get(self._tf_names.get(num_, "Friendly Task Force " + num_))
                if tf:
                    dx, dy = tf
                    self._translate(g, dx, dy)
                    dx = dy = 0.0
            if fits(g, 0, 0):
                continue
            found = None
            r = 250.0
            while r <= 8000.0 and found is None:
                for k in range(24):
                    a = math.radians(k * 15)
                    sx, sy = r * math.cos(a), r * math.sin(a)
                    if fits(g, sx, sy):
                        found = (sx, sy)
                        break
                r += 250.0
            if found is None:
                self.warns.append(f"{g.name}: could not find dry ground for the whole group; check it in the editor")
                continue
            self._translate(g, *found)
            shifts[g.name] = found

    @property
    def _jams(self) -> dict:
        return self.__dict__.setdefault("_jams_d", {})

    @property
    def _jamw(self) -> dict:
        return self.__dict__.setdefault("_jamw_d", {})

    def _red_unit_name(self, usual: str) -> str:
        """S219: the name of an airborne red aircraft: `AirTargetNN` when this mission has RIO Radar (the first `rio_radar.MAX_NAMES` made), else `usual`."""
        if not self._radar_names:
            return usual
        if self._radar_named >= rio_radar.MAX_NAMES:
            warning = "RIO Enhancements: Jester can lock only the first %d enemy aircraft of this mission." % rio_radar.MAX_NAMES
            if warning not in self.warns:
                self.warns.append(warning)
            return usual
        self._radar_named += 1
        return rio_radar.target_name(self._radar_named)

    def _add_rio_radar(self, pf) -> str:
        """S219: the radar calls in F10 > Other > RIO Enhancements for the player's F-14 and the mission script that runs them (`rio_radar`). -> the line for the kneeboard."""
        group = None
        for flight, flight_group in self.flight_groups:
            if flight is pf:
                group = flight_group
        if group is None:
            return ""
        script = rio_radar.mission_script(group.id, group.units[0].name, runways.mag_var_deg())
        rule = triggers.TriggerStart(comment="SQE F-14 RIO radar")
        rule.add_action(action.DoScript(String(script)))
        self.m.triggerrules.triggers.append(rule)
        return "F10 > Other > RIO Enhancements: Hunt Bandit locks a bandit, Hunt Next another, Hunt Off lets go."

    def _add_rio_bombs(self, pf, package=None) -> str:
        """S242: the player's F-14 Setup Bombs (`rio_bombs`; automatic since v0.41.771, no F10 item): the trigger zone LantirnZone01 on the TGT point and the mission script.
        -> the line for the kneeboard, or "" when the jet carries no bombs or the route has no TGT point."""
        from dcs import weapons_data
        group = None
        for flight, flight_group in self.flight_groups:
            if flight is pf:
                group = flight_group
        if group is None or not group.units:
            return ""
        pylon_weapons = {}
        for pylon, value in (group.units[0].pylons or {}).items():
            clsid = value.get("CLSID", "") if isinstance(value, dict) else ""
            entry = weapons_data.weapon_ids.get(clsid) or {}
            pylon_weapons[int(pylon)] = str(entry.get("name", clsid))
        stations, wheel, jdam = rio_bombs.bomb_stations(pylon_weapons)
        if not stations:
            return ""
        # S242c: the F-14B(U)'s special-point names rename the target point "TGTXST" (_f14_special_namer; "TGTXSTL" from S242e to S273); the plain F-14B keeps "TGT"
        target_names = ("TGT", "TGT A", "TGTXST", "TGTXSTL")
        tgt_index = None
        for index, point in enumerate(group.points):
            name = str(getattr(point, "name", "") or "")
            if name in target_names and tgt_index is None:
                tgt_index = index
        # S242c: the plain F-14B's three-waypoint scheme (_f14ab_scheme) drops the target point from the group and saves it as the ST
        # navigation target point; the zone then goes on ST. There is no waypoint number for Jester, which only the JDAM order needs (B(U) only)
        target_x = None
        target_y = None
        if tgt_index is not None:
            tgt = group.points[tgt_index]
            target_x = tgt.position.x
            target_y = tgt.position.y
        elif self._f14ab:
            for code, _name, point_x, point_y in self._f14ab.get("ntp", []):
                if code == "ST" and target_x is None:
                    target_x = point_x
                    target_y = point_y
        if target_x is None:
            return ""
        self.m.triggers.add_triggerzone(self._pt(target_x, target_y), radius=150, hidden=True, name=rio_bombs.LANTIRN_ZONE)
        # the fuze follows the bombs and the target (rio_bombs.fuze_orders): the target asset's kind, a runway strike's aim
        target_kind = ""
        runway = False
        if package is not None:
            target = self.state.assets.get(package.objective.target_id)
            if target is not None:
                target_kind = target.kind.value
            runway = package.objective.aim == "RUNWAY"
        # S242e: a target waypoint named as a LANTIRN waypoint ("TGTXSTL") is pointed at with the LANTIRN stick, not the zone track. Since S273 no route carries that
        # name, so the B(U) would take the zone track as before S242e (Setup Bombs is off anyway, S270)
        waypoint_cue = False
        if tgt_index is not None and str(getattr(group.points[tgt_index], "name", "")) == "TGTXSTL":
            waypoint_cue = True
        script = rio_bombs.mission_script(group.id, group.units[0].name, stations, wheel, jdam, tgt_index, list(pylon_weapons.values()), target_kind, runway, waypoint_cue)
        rule = triggers.TriggerStart(comment="SQE F-14 RIO setup bombs")
        rule.add_action(action.DoScript(String(script)))
        self.m.triggerrules.triggers.append(rule)
        return "Setup Bombs (automatic): once the LANTIRN is on Jester designates TGT; once airborne he arms singles on the bomb stations, attack mode MAN."

    def _note_jam(self, u) -> None:
        """Remember what jamming equipment this unit has (ecm.py) for the hook's missile roll."""
        from . import ecm
        t = ecm.tier(getattr(u, "type", ""), getattr(u, "pylons", None))
        if t:
            self._jams[u.name] = t

    def _hook_sites(self, manifest) -> list:
        """Enemy sites the call-outs track: units, radars, the package they belong to and who reports on them."""
        out = []
        fallback = next(iter(self._pkg_who.values()), "STRIKE")
        for g in manifest.groups:
            if g["kind"] != "asset":
                continue
            prim_pkgs = g.get("primary_pkgs") or []
            who = next((self._pkg_who[p_] for p_ in (prim_pkgs or [g.get("pkg", "")]) if p_ in self._pkg_who), fallback)
            out.append({"id": g["ref"], "label": g.get("label", g["ref"]), "who": who, "prim": bool(g.get("primary") or prim_pkgs),
                        "units": site_targets(g), "trk": g.get("trk", []), "srch": g.get("srch", [])})      # S224: a supply site is its buildings
        return out

    def _squelch(self, folder) -> tuple:
        """Two short beeps bundled into the mission, played with the radio call-outs: a single 1 kHz tone (0.2 s) for calls to anyone else, and a
        double higher tone for calls addressed to the player's flight. Returns the in-mission file names ('' on failure)."""
        try:
            import struct
            import wave
            rate = 22050

            def tone(freq, secs, amp=11000):
                out = bytearray()
                for i in range(int(rate * secs)):
                    t = i / rate
                    env = min(1.0, t / 0.01, (secs - t) / 0.03)              # short fade in / out so it does not click
                    out += struct.pack("<h", int(math.sin(2 * math.pi * freq * t) * amp * max(0.0, env)))
                return bytes(out)

            def put(name, data):
                p = Path(folder) / name
                with wave.open(str(p), "wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(data)
                self.m.map_resource.add_resource_file(str(p))
                return "l10n/DEFAULT/" + name
            gap = bytes(2 * int(rate * 0.05))
            return put("sqe_beep.wav", tone(1000, 0.20)), put("sqe_beep_you.wav", tone(1500, 0.09) + gap + tone(1500, 0.09))
        except Exception:
            self.warns.append("radio beep sound could not be bundled; call-outs are text only")
            return "", ""

    # =====================================================================================================
    def _weather(self, m, date):
        try:
            weather.apply(m, self.wx)
        except Exception as ex:
            self.warns.append(f"could not set the weather ({ex}); the mission keeps pydcs's clear default")

    def _units_room(self) -> float:
        """Units still free: the Settings unit limit (`max_units`) minus what the mission counts (S164a, XO 2026-11-22: the fixed ceiling of sqe/data/limits.json is parked, the setting is the only cap)."""
        c = self._counts()
        u = c["units"]
        if self.o.max_units >= 10 ** 5:                            # full-map stress test: no limit at all
            return float(10 ** 9)
        return self.o.max_units - u     # v0.41.131: the whole mission counts again; S89: the limit sees dormant groups weighted

    def _fits(self, n: int, extra: int = 0) -> bool:
        """S89 B1: does a site of `n` units (+2 spare, + `extra`) still fit? Exactly `_units_room() >= n + 2 + extra`; the belt and the supply guards count whole, as with the setting off."""
        return self._units_room() >= n + 2 + extra

    def _counts(self) -> dict:
        """Units for the VR budget. A dead static (wreck) and a live static (a supply site's building) are cheap, no AI and they never move, so both count
        `wreck_static_weight` of a unit (v0.41.221, XO 2026-10-31: the buildings used to count whole units); 'wrecks' and 'statics' are how many there are.
        S89: 'units' weighs a group tagged by `_tag_dormant` DORMANT_WEIGHT per unit (what `max_units` limits); 'units_total' counts every unit whole (reporting)."""
        g = u = u_w = w = n_s = 0
        for coal in self.m.coalition.values():
            for c in coal.countries.values():
                for attr in ("plane_group", "helicopter_group", "vehicle_group", "ship_group", "static_group"):
                    for grp in getattr(c, attr, []):
                        if attr == "static_group":
                            if getattr(grp, "dead", False):
                                w += len(grp.units)
                            else:
                                n_s += len(grp.units); g += 1
                            continue
                        g += 1; u += len(grp.units)
                        if getattr(grp, "id", None) in self._relief_gids:
                            continue                                 # GUARDROT: a support CAP's relief sortie is outside the unit limit (counted in units_total only)
                        dz_ = getattr(grp, "id", None) in self._dormant
                        u_w += len(grp.units) * (DORMANT_WEIGHT if dz_ else 1)
        st_ = int(math.ceil((w + n_s) * self.o.wreck_static_weight))
        return {"groups": g, "units": int(math.ceil(round(u_w, 6))) + st_, "units_total": u + st_, "wrecks": w, "statics": n_s}

    def _aim_at_a_building(self, package, geom, tx, ty) -> tuple:
        """S218 / S222: a strike on a supply site aims at one of its buildings, the one nearest the site's centre. The centre itself is empty ground (the building block stands
        beside the road, and its first building is off the block's own centre): 40 to 145 m from a lone building (server runs 2026-11-26: six such sites, no bomb within
        20 m of it), and 40 to 108 m from the nearest of several on 12 of 13 sites measured. Returns the target point and moves `geom` to it: the AI's bomb task, your target
        steerpoint and the kneeboard's coordinates alike. An AI JDAM flight still spreads its bombs over all the buildings (`_gbu_spread_tasks`). Runway and sweep jobs aim
        their own way. STANDOFFTGT (SMOKETGT's check, XO 2026-12-05): a Standoff Strike on a supply site aims at a building too (it aimed at the centre: your SLAM-ER's
        TGT was 35 to 108 m from the nearest building); the AI's SLAM-ERs keep their own aims, one per building spot (`strike_tasks._slam_aims`). An EWR or artillery
        stand-off strike has no buildings and keeps its aim on the radar / gun."""
        objective = package.objective
        if objective.type != ObjectiveType.STRIKE or objective.aim in ("RUNWAY", "SWEEP"):
            return tx, ty
        spots = self._bld_xy.get(objective.target_id) or []
        if not spots:
            return tx, ty
        nearest_spot = None
        nearest_gap = None
        for spot in spots:
            gap = dist(spot[0], spot[1], tx, ty)
            if nearest_gap is None or gap < nearest_gap:
                nearest_spot = spot
                nearest_gap = gap
        geom.tx, geom.ty = nearest_spot
        return nearest_spot

    def _add_building_marks(self, package, tx, ty):
        """XO 2026-12-03: the strike target's buildings lettered A, B, C... (A = the TGT building at tx, ty), each a read-only blue F10 mark placed at
        mission start, and kept in `_bld_letters` for the kneeboard. Only a STRIKE on a site of two or more buildings, the same jobs `_aim_at_a_building`
        aims at a building (a Standoff Strike on a supply site too since STANDOFFTGT). Marks only here; the person's own route gets TGT B, TGT C... from
        `_add_target_letters` (TGTLETTERS)."""
        self._bld_letters = []
        self._bld_words = {}
        self._bld_letters_target = None
        objective = package.objective
        if objective.type != ObjectiveType.STRIKE or objective.aim in ("RUNWAY", "SWEEP"):
            return
        spots = self._bld_xy.get(objective.target_id) or []
        buildings = building_marks.lettered(spots, tx, ty)
        if not buildings:
            return
        self._bld_letters = buildings
        self._bld_letters_target = objective.target_id
        # TGTKIND: what each lettered building is, found by its spot (lettered() returns the spots themselves, in another order)
        kinds = self._bld_kind.get(objective.target_id) or []
        for letter, x, y in buildings:
            for index, spot in enumerate(spots):
                if index < len(kinds) and spot[0] == x and spot[1] == y:
                    self._bld_words[letter] = building_marks.kind_word(kinds[index])
        rule = triggers.TriggerStart(comment="SQE building marks")
        rule.add_action(action.DoScript(String(building_marks.mission_script(buildings))))
        self.m.triggerrules.triggers.append(rule)

    def _add_target_letters(self, wps) -> bool:
        """TGTLETTERS (XO 2026-12-05: "there would be multiple TGT waypoints. Their TOT will be the same. Name them TGT A, TGT B and so on"): right after the
        TGT point (building A, `_add_building_marks`), one point for each other lettered building, "TGT B", "TGT C", ..., at TGT's height and speed and with
        the same planned time (the TOT). Every lettered building, no cap (XO: "I want to be able to cycle to all and see which is appropriate for each wingman").
        TGT itself keeps its name here (the code finds it as "TGT"); the jet and the card call it "TGT A". Only the person's own route: the points are for
        cycling the steerpoints, an AI lead would zigzag over the site (its bomb task is on the IP). -> True when points were added."""
        if len(self._bld_letters) < 2:
            return False
        target_index = None
        for index, point in enumerate(wps):
            if point.name == "TGT" and point.action == "BOMB":
                target_index = index
                break
        if target_index is None:
            return False
        target = wps[target_index]
        new_points = []
        for letter, x, y in self._bld_letters[1:]:
            # TGTKIND (XO 2026-12-06: "remove the note that says "same TOT as..."? Instead ... a note of what the target is"): "Building B: Fuel tank"
            note = building_marks.label(letter)
            if self._bld_words.get(letter):
                note = note + ": " + self._bld_words[letter]
            if self._bld_bombs.get(letter):
                note = note + ", " + self._bld_bombs[letter]           # BOMBSPER: "Building B: Warehouse, 2 GBU-38"
            point = Wpt("TGT " + letter, x, y, target.alt_ft, target.speed_kts, note, "", target.eta_s, agl=target.agl, rad=target.rad)
            new_points.append(point)
        wps[target_index + 1:target_index + 1] = new_points
        return True

    def _building_rows(self, tx, ty) -> list:
        """The kneeboard's rows for the lettered buildings: letter name, lat / long, true bearing and metres from the TGT point. No elevation: the
        relief grid is too coarse to tell one building from the next (every building of a site read the same), the pod gives the true one."""
        rows = []
        for letter, x, y in self._bld_letters:
            gap_m = dist(tx, ty, x, y)
            where = "TGT point"
            if gap_m >= 5:
                where = f"{int(round(bearing(tx, ty, x, y))) % 360:03d}T {gap_m:.0f} m"
            bombs = self._bomb_rows.get(letter) or {}
            rows.append({"name": building_marks.label(letter), "pos": latlon(x, y, self.t), "from_tgt": where,
                         "bombs": bombs.get("bombs", ""), "plan": bombs.get("plan", "")})
        for pair in self._bomb_pairs:
            # TANKPAIR: "Aim A/B", the midpoint to aim at
            where = f"{int(round(bearing(tx, ty, pair['x'], pair['y']))) % 360:03d}T {dist(tx, ty, pair['x'], pair['y']):.0f} m"
            rows.append({"name": "Aim " + pair["name"], "pos": latlon(pair["x"], pair["y"], self.t), "from_tgt": where, "bombs": pair["bombs"], "plan": pair["plan"]})
        return rows

    def _bomb_card(self, package, pf) -> None:
        """BOMBSPER (XO 2026-12-06: "indicate on the kneeboard what would be optimal, 1 each tgt? Pairs?"): the card's words for the person's strike on a lettered
        site: per letter the bombs it needs ("2 GBU-38", measured direct hits, `bomb_needs`) and who drops them by SQE's plan (`_bomb_plan`: the wingmen's bomb
        tasks, then your own bombs on what they leave), and one line of totals. Nothing for another job, an all-AI test or a site without letters."""
        self._bld_bombs = {}
        self._bomb_rows = {}
        self._bomb_line = ""
        self._bomb_dumb = False
        self._bomb_pairs = []
        self._aim_table = None
        self._slam_note = ""
        if pf is None or not pf.is_player or self.o.player_is_ai or pf.role != Role.STRIKE or not self._bld_letters:
            return
        if self._bld_letters_target != package.objective.target_id:
            return
        if getattr(pf, "kit", "") == "SLAM":                   # STANDOFFWING: no bombs to plan, only which buildings your wingmen's missiles go to
            self._slam_note = self._slam_card_note(pf)
            return
        bomb_plan = None
        others = []                                  # FOURSHIP: the package's other strike flights on this site (a second element), each with its plan
        for flight, flight_plan in self._package_bomb_plans(package):
            if flight is pf:
                bomb_plan = flight_plan
            else:
                others.append(flight_plan)
        if bomb_plan is None or bomb_plan["letters"] != len(self._bld_letters):
            return
        attackers = bomb_plan["attackers"]
        wingmen = self._wingmen_words(attackers)
        # the PLAN words per aim: a letter ("A"), or a pair aim ("A/B", TANKPAIR: one 2,000 lb bomb between two soft tanks)
        aim_parts = {}
        pair_xy = {}
        for key, each in bomb_plan["ai"]:
            words = "%s %d each" % (wingmen, each)
            if attackers == 1:
                words = "%s %d" % (wingmen, each)
            aim_parts.setdefault(self._aim_name(bomb_plan, key), []).append(words)
        for key, bombs in bomb_plan["you"]:
            aim_parts.setdefault(self._aim_name(bomb_plan, key), []).append("you %d" % bombs)
        for other in others:
            for key, each in other["ai"]:
                words = "%s %d" % (other["callsign"], each)           # in the element's own bombs: the totals line names them
                if other["attackers"] > 1:
                    words = words + " each"
                if key in other.get("backup_keys", []):           # BACKUPAIM: spare bombs on your building, in case you miss
                    words = words + " backup"
                aim_parts.setdefault(self._aim_name(other, key), []).append(words)
        for flight_plan in [bomb_plan] + others:
            for key in range(flight_plan["letters"], len(flight_plan["site"])):
                pair_xy.setdefault(self._aim_name(flight_plan, key), flight_plan["site"][key]["xy"])
        for index in range(bomb_plan["letters"]):
            letter = self._bld_letters[index][0]
            needed = "%d %s" % (bomb_plan["site"][index]["need"], bomb_plan["label"])
            self._bld_bombs[letter] = needed
            parts = list(aim_parts.get(letter, []))
            for name in pair_xy:
                if letter in name.split("/") and aim_parts.get(name):
                    parts.append("Aim " + name)
            plan_text = " + ".join(parts)
            if not plan_text:
                plan_text = "not planned"
            self._bomb_rows[letter] = {"bombs": needed, "plan": plan_text}
        self._bomb_pairs = []
        for name, (x_, y_) in pair_xy.items():
            if not aim_parts.get(name):
                continue
            # TANKPAIR: a row of its own under the buildings, with the point to aim at (the midpoint), and an F10 mark there
            self._bomb_pairs.append({"name": name, "x": x_, "y": y_, "bombs": "1 %s" % bomb_plan["label"], "plan": " + ".join(aim_parts[name])})
        if self._bomb_pairs:
            marks = []
            for pair in self._bomb_pairs:
                marks.append((pair["name"], pair["x"], pair["y"]))
            rule = triggers.TriggerStart(comment="SQE pair aim marks")
            rule.add_action(action.DoScript(String(building_marks.pair_marks_script(marks))))
            self.m.triggerrules.triggers.append(rule)
        # the bombs the whole site takes by the plan's aims (a pair aim counts one bomb for its two tanks)
        kinds = []
        for index in range(bomb_plan["letters"]):
            kinds.append(bomb_plan["site"][index]["kind"])
        pairs = []
        for key in range(bomb_plan["letters"], len(bomb_plan["site"])):
            first, second = bomb_plan["site"][key]["covers"]
            pairs.append((first, second, 0.0, 0.0))
        total_need = 0
        for _key, need in bomb_needs.plan_needs(bomb_needs.site_lives(kinds), bomb_plan["warhead"], pairs):
            total_need += need
        per_jet = bomb_plan["per_jet"]
        self._bomb_dumb = bomb_plan["label"].startswith("Mk-")
        carried = per_jet * (attackers + 1)
        line = "All %d buildings: %d %s. Your flight carries %d (you %d" % (bomb_plan["letters"], total_need, bomb_plan["label"], carried, per_jet)
        if attackers == 1:
            line = line + ", Two %d" % per_jet
        if attackers > 1:
            line = line + ", %s %d each" % (wingmen, per_jet)
        line = line + ")."
        for other in others:
            # FOURSHIP: the second element and its bombs ("Ford 4 carries 4 (2 each).")
            other_bombs = "%d" % (other["per_jet"] * other["attackers"])
            if other["label"] != bomb_plan["label"]:
                other_bombs = other_bombs + " " + other["label"]
            line = line + " %s carries %s (%d each)." % (other["callsign"], other_bombs, other["per_jet"])
        self._bomb_line = line
        self._aim_table = self._make_aim_table(package, pf, bomb_plan, others)

    def _wingmen_words(self, attackers) -> str:
        """The card's name for your AI wingmen: "Two", "Two, Three" or "Two-Four"."""
        if attackers == 2:
            return "Two, Three"
        if attackers >= 3:
            return "Two-Four"
        return "Two"

    def _slam_card_note(self, pf) -> str:
        """STANDOFFWING: the line under the card's building list on your SLAM-ER strike: which lettered buildings your wingmen's missiles go to (the aims of their IP
        tasks, `_slam_buildings`) and which are left for you. "" when you fly alone."""
        attackers = self._bomb_attackers(pf)
        if attackers == 0:
            return ""
        aims = self._slam_buildings(self._bld_letters_target)
        theirs = []
        yours = []
        for letter, x_, y_ in self._bld_letters:
            if (x_, y_) in aims:
                theirs.append(letter)
            else:
                yours.append(letter)
        verb = "fires"
        if attackers > 1:
            verb = "each fire"
        shots = []
        for letter in theirs:
            if not shots:
                shots.append("1 SLAM-ER at " + letter)
            else:
                shots.append("1 at " + letter)
        note = "%s %s %s on Complete mission and rejoin, called just before the IP." % (self._wingmen_words(attackers), verb, " and ".join(shots))
        if yours:
            note = note + " Yours: " + ", ".join(yours) + "."
        return note

    def _cbu_card(self, package, pf):
        """VEHCLUMP (XO 2026-12-06: "Clumped vehicles only for missions where vehicles are the point"; Q1/1: the card and a mark for the person, the AI keeps its zone
        attack): on a vehicle job (CAS, or a strike on an armour column / garrison) where the person's kit carries cluster bombs, the point that covers the most soft
        vehicles within `vehicle_clump.CBU_KILL_M` (the target group as it starts). Adds an F10 mark "CBU AIM" there and a `cbu_aim` entry to the aim table.
        -> {"pos", "text"} for kneeboard page 2, or None."""
        if pf is None or not pf.is_player or self.o.player_is_ai:
            return None
        objective = package.objective
        asset = self.state.assets.get(objective.target_id)
        vehicle_job = objective.type == ObjectiveType.CAS
        if objective.type == ObjectiveType.STRIKE and asset is not None and asset.kind == AssetKind.ARMOR:
            vehicle_job = True
        if not vehicle_job:
            return None
        if not vehicle_clump.carries_cluster(self.lo.for_role(pf.aircraft, pf.role, getattr(pf, "kit", ""))):
            return None
        group = self.groups_by_asset.get(objective.target_id)
        if group is None:
            return None
        vehicles = []
        for unit in group.units:
            vehicles.append((str(unit.type), unit.position.x, unit.position.y))
        aim = vehicle_clump.best_aim(vehicles)
        if aim is None:
            return None
        tanks = aim["all"] - aim["soft"]
        text = "Covers %d of %d soft vehicles within %d m (CBU-87, box test)." % (aim["covers"], aim["soft"], int(vehicle_clump.CBU_KILL_M))
        if tanks > 0:
            text = text + " %d tanks: cluster bombs did not kill them, use Mavericks." % tanks
        if len(group.points) > 1:
            text = text + " Where they stand at mission start; the column moves."
        rule = triggers.TriggerStart(comment="SQE CBU aim mark")
        rule.add_action(action.DoScript(String(building_marks.cbu_mark_script(aim["x"], aim["y"]))))
        self.m.triggerrules.triggers.append(rule)
        position = mapping.Point(aim["x"], aim["y"], self.t).latlng()
        entry = {"lat": round(position.lat, 6), "lon": round(position.lng, 6), "x": round(aim["x"], 1), "y": round(aim["y"], 1),
                 "covers": aim["covers"], "soft": aim["soft"], "vehicles": aim["all"]}
        if self._aim_table is None:
            from . import __version__
            kind = ""
            if asset is not None:
                kind = asset.kind.value
            self._aim_table = {"version": 1, "sqe": __version__,
                               "target": {"id": objective.target_id, "name": objective.description, "kind": kind},
                               "buildings": [], "pairs": [], "flights": [], "call": ""}
        self._aim_table["cbu_aim"] = entry
        return {"pos": latlon(aim["x"], aim["y"], self.t), "text": text}

    def _aim_name(self, flight_plan, key) -> str:
        """TANKPAIR: the name of a plan row's aim: its building's letter, or "A/B" for a pair aim (a key past the letters)."""
        if key < flight_plan["letters"]:
            return self._bld_letters[key][0]
        first, second = flight_plan["site"][key]["covers"]
        return self._bld_letters[first][0] + "/" + self._bld_letters[second][0]

    def _make_aim_table(self, package, pf, bomb_plan, others) -> dict:
        """AIMTABLE (XO 2026-12-06: "on mission start the flight will already be briefed of assigned targets for maximum effect so that I wouldn't have to assign anymore"):
        the plan the card shows, as plain data for a companion app (DCS-FlightOps reads it to brief the flight and to report per building). Written into the .miz as
        `SQE/aims.json` (`_add_miz_member`). Version 1; keys are plain words, no SQE internals."""
        from . import __version__
        asset = self.state.assets.get(package.objective.target_id)
        kind = ""
        if asset is not None:
            kind = asset.kind.value
            if getattr(asset, "variant", ""):
                kind = asset.variant
        buildings = []
        for index in range(bomb_plan["letters"]):
            building = bomb_plan["site"][index]
            letter, x_, y_ = self._bld_letters[index]
            position = mapping.Point(x_, y_, self.t).latlng()
            needs = {}
            for warhead in bomb_needs.HIT_DAMAGE:
                needs[warhead] = bomb_needs.bombs_needed(building["kind"], warhead)
            buildings.append({"letter": letter, "type": building["kind"] or "", "label": building_marks.kind_word(building["kind"]),
                              "lat": round(position.lat, 6), "lon": round(position.lng, 6), "x": round(x_, 1), "y": round(y_, 1), "needs": needs})
        flights = [self._aim_table_flight(pf, bomb_plan, 1, True)]
        for other in others:
            flights.append(self._aim_table_flight(other["flight"], other, 2, False))
        pairs = []
        for pair in self._bomb_pairs:
            # TANKPAIR: a pair aim: one 2,000 lb bomb at the midpoint kills both soft tanks
            position = mapping.Point(pair["x"], pair["y"], self.t).latlng()
            pairs.append({"aim": pair["name"], "letters": pair["name"].split("/"), "lat": round(position.lat, 6), "lon": round(position.lng, 6),
                          "x": round(pair["x"], 1), "y": round(pair["y"], 1)})
        return {"version": 1, "sqe": __version__,
                "target": {"id": package.objective.target_id, "name": package.objective.description, "kind": kind},
                "buildings": buildings, "pairs": pairs, "flights": flights,
                "call": "Complete mission and rejoin, just before the IP"}

    def _aim_table_flight(self, f, flight_plan, element, person) -> dict:
        """AIMTABLE: one flight's row: its DCS group name (the callsign), element, jets, bombs, and its plan by letter."""
        plan_rows = []
        for key, each in flight_plan["ai"]:
            row = {"letter": self._aim_name(flight_plan, key), "bombs_per_jet": each}
            if key in flight_plan.get("backup_keys", []):          # BACKUPAIM: a backup on the person's building
                row["backup"] = True
            plan_rows.append(row)
        you_rows = []
        for key, bombs in flight_plan["you"]:
            you_rows.append({"letter": self._aim_name(flight_plan, key), "bombs": bombs})
        # "plan" is per AI jet ("ai_jets" of them: the person's wingmen, or every jet of an AI flight); "you" is the person's own bombs
        return {"group": f.callsign, "callsign": f.callsign, "element": element, "jets": f.count, "ai_jets": flight_plan["attackers"], "person": person,
                "bomb": flight_plan["label"], "per_jet": flight_plan["per_jet"], "plan": plan_rows, "you": you_rows}

    @staticmethod
    def _add_miz_member(out_path, member, table) -> None:
        """Add a table for companion apps to the saved .miz (after pydcs wrote it): `SQE/aims.json` (AIMTABLE), `SQE/radio.json` (RADIOFACTS). DCS reads only the members it knows,
        so the extra one is left alone. Nothing is written for an empty table."""
        if not table:
            return
        import json
        import zipfile
        with zipfile.ZipFile(str(out_path), "a", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(member, json.dumps(table, indent=1))

    def _make_radio_facts(self, package, pf, plan, pbase, div, bullseye, target, tl, pkg_table, x, geom, clock):
        """RADIOFACTS: collect what the radio stations know of this sortie and let `radio_facts.make` put it in words. Only for a person's flight, like the aim table; None otherwise."""
        if not pf.is_player or self.o.player_is_ai:
            return None
        from . import __version__
        tx, ty = target
        # the intelligence lines about enemy aircraft: not the height advice of the route, not the ones about our own alert fighters and late tankers
        not_enemy = [geom.tier.reason] + self._own_intel
        if geom.cas_floor:
            not_enemy.append(geom.cas_floor[1])
        late_tankers = {}
        for entry in (getattr(self, "_late_tankers", None) or []):
            late_tankers[entry["slot"]] = ""
            if entry["flown"]:
                late_tankers[entry["slot"]] = clock(entry["t"])
        enemy_intel = []
        for line in self._intel:
            if line not in not_enemy:
                enemy_intel.append(line)
        friendlies = None
        company = self._cas_troops.get(package.id)
        if company is not None:
            first_point = company.points[0].position
            last_point = company.points[-1].position
            friendlies = {"start": (first_point.x, first_point.y), "stop": (last_point.x, last_point.y)}
        sources = radio_facts.Sources(
            version=__version__, state=self.state, package=package, player=pf, plan=plan, wx=self.wx, terrain=self.t, home=pbase, divert=div,
            bullseye=bullseye, target=target, times=tl, flight_rows=pkg_table, bingo=x["bingo"], joker=x["joker"], intel=enemy_intel,
            threats=brief.threat_sites(self.state, tx, ty), carrier_tacan=self.o.carrier_tacan, carrier_icls=self.o.carrier_icls,
            carrier_link4_mhz=self.o.carrier_link4_mhz, awacs_reach=self._awacs_reach(tx, ty), tanker_tracks=self._tanker_tracks,
            late_tankers=late_tankers, friendlies=friendlies)
        return radio_facts.make(sources)

    def _target_xy(self, package):
        o = package.objective
        if o.type == ObjectiveType.FLEET_DEFENSE:           # CAP station on the bearing the raid will arrive on
            c = self.state.bases[o.target_id]
            cx_, cy_ = package.extra.get("dest") or (c.x, c.y)
            brg_ = package.extra.get("brg", 20.0)
            # v0.41.28: the station steps back toward what it guards (2 nm at a time, at least 10 nm out) until it is clear of red SAMs, the
            # same rule as the support CAPs (_sam_clear): the scramblers meet the raid on our side of the SAM belt, not over it
            for nm_ in range(40 if package.extra.get("land") else 85, 9, -2):
                sx_, sy_ = offset(cx_, cy_, brg_, nm_ * NM)
                if self._sam_clear(sx_, sy_):
                    break
            return sx_, sy_
        if o.type == ObjectiveType.BARCAP:
            b = self.state.bases[o.target_id]
            air = [a for a in self.state.assets.values() if a.kind == AssetKind.AIRFIELD and not a.destroyed]
            n = None
            nearest_airfield_m = None
            for enemy_airfield in air:
                airfield_m = dist(b.x, b.y, enemy_airfield.x, enemy_airfield.y)
                if nearest_airfield_m is None or airfield_m < nearest_airfield_m:
                    n = enemy_airfield
                    nearest_airfield_m = airfield_m
            return offset(b.x, b.y, bearing(b.x, b.y, n.x, n.y), 60 * NM)
        a = self.state.assets[o.target_id]
        return a.x, a.y

    @staticmethod
    def _short(name):
        n = name.split("(")[0].strip()
        return n[:-3].strip() if n.endswith(" AB") else n

    def _rtb_note(self, spec, pbase=None):
        nm = self._short(pbase.name) if pbase is not None else ""
        if (pbase.kind if pbase is not None else spec.home) == BaseKind.CARRIER:
            return f"{nm}: Case I TACAN {self.o.carrier_tacan} ICLS {self.o.carrier_icls}".lstrip(": ")
        return (f"{nm}: Land. Tower, ATC frequency" if spec.fc3 else f"{nm}: Land. Tower COMM2 CH2").lstrip(": ")

    def _divert(self, pbase, from_points=()):
        """The divert field: an open friendly airfield, not the home base. S264 (XO 2026-12-02: "divert should be safe"): a jet that leaves the package
        (bingo, RTB) flies straight to it, so the straight lines to it from the route's far points (`from_points`: IP, target, egress) and from home must
        stay clear of every live red SAM ring (`divert_ring_hits`). The field whose lines touch the fewest rings wins, the nearest to home among equals;
        only fields at most `tm.DIVERT_EXTRA_NM` farther from home than the nearest one count (a divert is also for a jet short of fuel).
        With no `from_points` only home counts, as before (nearest to home)."""
        fields = [b for b in self.state.bases.values() if b.kind == BaseKind.AIRFIELD and b.id != pbase.id]
        fields = [b for b in fields if not runways.is_closed(self.state, b.id)] or fields          # v0.41.254: not a cratered field (unless every other one is)
        nearest_m = None
        for candidate_field in fields:
            field_m = dist(candidate_field.x, candidate_field.y, pbase.x, pbase.y)
            if nearest_m is None or field_m < nearest_m:
                nearest_m = field_m
        near_fields = []
        for candidate_field in fields:
            field_m = dist(candidate_field.x, candidate_field.y, pbase.x, pbase.y)
            if field_m <= nearest_m + tm.DIVERT_EXTRA_NM * NM:
                near_fields.append(candidate_field)
        circles = tm.divert_threat_circles(self.state)
        best_field = None
        best_key = None
        for candidate_field in near_fields:
            starts = [(pbase.x, pbase.y)]
            for point in from_points:
                if point is not None:
                    starts.append(point)
            hits = tm.divert_ring_hits(starts, (candidate_field.x, candidate_field.y), circles)
            field_m = dist(candidate_field.x, candidate_field.y, pbase.x, pbase.y)
            key = (hits, field_m)
            if best_key is None or key < best_key:
                best_field = candidate_field
                best_key = key
        if best_key is not None and best_key[0] > 0:
            self.warns.append("S264: no divert field has a line clear of the red SAM rings; %s is the least exposed" % best_field.name)
        return best_field

    def _mode3(self, package, pf) -> str:
        i = package.flights.index(pf)
        return f"4{package.number % 8}{i % 8}{(i + package.number) % 8}"

    def _laser(self, package, pf) -> str:
        if pf.role == Role.CAS:
            return str(package.jtac_laser_code)
        # S242 (XO 2026-11-28: "he makes sure that the laser and bomb has the same code"): an F-14's LANTIRN code cannot be set from the mission and its bombs keep DCS's default,
        # 1688 (pydcs weapon settings `laser_code`, defValue 1688), so its card says 1688 and pod, bombs and card agree
        if pf.aircraft in ("F-14B", "F-14BU") and pf.role == Role.STRIKE:
            return "1688"
        return LASER[package.flights.index(pf) % 8]

    # ---- bases -------------------------------------------------------------------------------------------------------
    def _carrier_heading(self, x, y, prefer):
        return carrier_heading(x, y, prefer)

    # ---- enemy ground: every mission re-rolls layout, mix and posture (seeded by campaign/day/sortie) ----------
    GUARD_CLEAR_M = 70.0        # v0.41.376 (S10): the guard group's centre is at least this far beyond the nearest building (a Star group is about 60 m across; judgment call)

    def _jitter_primary(self, package, tx, ty):
        o = package.objective
        self._runway_target_xy = None              # S272: set below for a runway strike; `_red_approach` skips that field under a station
        if o.type in (ObjectiveType.BARCAP, ObjectiveType.FLEET_DEFENSE):
            return tx, ty
        if o.type == ObjectiveType.COUNTER_AIR and o.aim != "SWEEP":          # v0.41.297: a counter-air strike goes for the ramp, where the jets park, not the airfield's reference point (the garrison)
            r_ = self._ramp_xy(self.state.assets[o.target_id])
            if r_ is not None:
                return r_
        # S272 (XO's F-14B(U) runway strike 2026-12-04: both JDAMs hit the TGT point and killed the garrison, no runway hit): an airfield's site centre is moved off the
        # runway for its garrison (`_off_runway`, 344 m across the strip at Anapa), so a runway strike aims at the field's reference point instead: where the AI's bombs
        # go (`_runway_bomb_tasks`) and what the hook's runway rectangle is centred on. The garrison keeps its own spot.
        if o.type == ObjectiveType.STRIKE and o.aim == "RUNWAY":
            target = self.state.assets[o.target_id]
            airport = None
            if getattr(target, "airport", None):
                airport = self.t.airports.get(target.airport)
            if airport is not None:
                self._runway_target_xy = (airport.position.x, airport.position.y)
                return airport.position.x, airport.position.y
        return self._site_center(self.state.assets[o.target_id])

    def _ramp_xy(self, a):
        """The middle of an airfield's aircraft ramp: the parking slot nearest to the centre of all its airplane slots (a real paved spot). None: no airport or no airplane slots."""
        ap = self.t.airports.get(a.airport) if getattr(a, "airport", None) else None
        slots = [q for q in (ap.parking_slots if ap else []) if q.airplanes]
        if not slots:
            return None
        cx_ = sum(q.position.x for q in slots) / len(slots); cy_ = sum(q.position.y for q in slots) / len(slots)
        q = None
        slot_nearest_m = None
        for parking_slot in slots:
            slot_m = dist(parking_slot.position.x, parking_slot.position.y, cx_, cy_)
            if slot_nearest_m is None or slot_m < slot_nearest_m:
                q = parking_slot
                slot_nearest_m = slot_m
        return q.position.x, q.position.y

    @staticmethod
    def _ramp_line(package, manifest) -> str:
        """v0.41.308 (XO 2026-11-05): a counter-air strike says how many jets stand on the target's ramp in THIS mission (the parked statics, not the wing's total: some are airborne or over the cap)."""
        o = package.objective
        if o.type != ObjectiveType.COUNTER_AIR or o.aim == "SWEEP":
            return ""
        n = sum(len(g["units"]) for g in manifest.groups if g["kind"] == "enemy_air" and g.get("parked") and g["ref"] == o.target_id)
        return f" {n} aircraft stand parked on the ramp." if n else " No aircraft are parked on the ramp today."

    def _crater_points(self) -> list:
        """v0.41.336 (XO 2026-11-09): [[x, z, power], ...] scripted blasts along the runway of every cratered field (`runways.crater_points`, for show: the hook fires them a few
        seconds into the mission). A closed runway stays closed in SQE's own state either way; this only makes it look hit. Seeded by the field and the turn it was hit."""
        st, out = self.state, []
        for fid in sorted(runways.closed_ids(st)):
            o_ = st.bases.get(fid) or st.assets.get(fid)
            ap = self.t.airports.get(getattr(o_, "airport", None) or "")
            if ap is None:
                continue
            turn = (st.ground or {}).get("craters", {}).get(fid, {}).get("turn", 0)
            for x, y in runways.crater_points(st, fid, ap, random.Random(f"{st.campaign_id}:crater:{fid}:{turn}")):
                out.append([round(x, 1), round(y, 1), runways.CRATER_POWER])
        return out

    def _spawn_parked_jets(self, package, manifest) -> None:
        """v0.41.297 (XO 2026-11-05, "if those jets are really available on that field then spawn them parked"): a counter-air strike (not the sweep) finds the target field's jets
        parked on the ramp, as real uncontrolled aircraft on free parking spots. How many: the wing's serviceable jets of each type, minus the jets this mission launches from that field
        (alert pairs, raid and CAP flights are in `manifest` by now: they are in the air, not on the ramp), at most PARKED_MAX, the free parking spots, and what the unit limit leaves.
        They are an `enemy_air` group of the wing marked `parked`, so a destroyed one comes off the wing in the debrief like a shot-down flight."""
        o = package.objective
        if o.type != ObjectiveType.COUNTER_AIR or o.aim == "SWEEP":
            return
        st = self.state
        a = st.assets.get(o.target_id)
        w = st.enemy_air_at(o.target_id) if a is not None else None
        ap = self.t.airports.get(a.airport) if (a is not None and getattr(a, "airport", None)) else None
        if w is None or ap is None or a.destroyed:
            return
        left = {}
        for q in w.sqns:
            left[q.aircraft] = left.get(q.aircraft, 0) + q.available
        for g in manifest.groups:                                               # in the air, not parked
            if g["kind"] == "enemy_air" and g["ref"] == a.id and not g.get("parked"):
                for _ in g["units"]:
                    t_ = g.get("ac") if left.get(g.get("ac"), 0) > 0 else max(left, key=left.get, default=None)
                    if t_ is not None and left.get(t_, 0) > 0:
                        left[t_] -= 1
        # a mixed wing parks its types in turn, so a cut at PARKED_MAX keeps the mix
        pools = {t_: n_ for t_, n_ in left.items() if n_ > 0}
        seq = []
        while pools and len(seq) < PARKED_MAX:
            for t_ in list(pools):
                seq.append(t_); pools[t_] -= 1
                if pools[t_] <= 0:
                    del pools[t_]
        rw_h = ap.runways[0].heading if ap.runways else 0.0
        made, names_by = 0, {}
        for t_ in seq:
            cls = getattr(planes, t_, None)
            if cls is None or self._units_room() < 1:
                continue
            slot = ap.free_parking_slot(cls)
            if slot is None:
                continue
            # v0.41.324 (XO 2026-11-06, "put untasked real jets"): a real, cold, uncontrolled aircraft on its parking spot. A destroyed static gave the hook no name
            # it could count; a real unit dies like any other aircraft. One group each, named for the ramp (a full unit each in the unit budget).
            nm = f"PARK {a.id}|{made + 1}"
            try:
                pg = self.m.flight_group_from_airport(self.red, nm, cls, ap, start_type=StartType.Cold, group_size=1, parking_slots=[slot])
            except Exception:
                continue
            made += 1
            pg.uncontrolled = True
            pg.units[0].name = nm
            self._ramp_pts.append((slot.position.x, slot.position.y))        # v0.41.313: where the JSOW-As of a Standoff Counter-Air aim
            names_by.setdefault(t_, []).append(nm)
        for t_, names in names_by.items():
            manifest.add("enemy_air", a.id, names, ac=t_, parked=True)
        self._retarget_ramp_tasks()

    def _retarget_ramp_tasks(self) -> None:
        """v0.41.329 (XO 2026-11-06: "no way to aim at the parked jets once they are spawned?"): the strike flights are built before the jets exist, so their bomb tasks were made on
        an estimate (the ramp slots' middle). Now the jets are placed: every counter-air bomb task made by `_bomb_task` is pointed at the middle of the real jets and, when they stand
        in a line longer than `RAMP_AXIS_MIN_M`, given the heading along it. DCS takes one point per task, so it is the middle of the cluster, not one jet. No jets: unchanged."""
        pts_ = list(self._ramp_pts)
        if not pts_ or not self._ramp_tasks:
            return
        cx_, cy_ = sum(q[0] for q in pts_) / len(pts_), sum(q[1] for q in pts_) / len(pts_)
        span_ = max((dist(p[0], p[1], q[0], q[1]) for p in pts_ for q in pts_), default=0.0)
        # v0.41.331 (XO): aim at the jet nearest the middle, not at the empty middle
        ramp_middle_x, ramp_middle_y = cx_, cy_
        ramp_nearest_m = None
        for ramp_point in pts_:
            ramp_point_m = dist(ramp_point[0], ramp_point[1], ramp_middle_x, ramp_middle_y)
            if ramp_nearest_m is None or ramp_point_m < ramp_nearest_m:
                cx_, cy_ = ramp_point
                ramp_nearest_m = ramp_point_m
        dir_ = None
        if span_ >= RAMP_AXIS_MIN_M:
            p1_, p2_ = None, None
            ramp_widest_m = None
            for ramp_point_a in pts_:
                for ramp_point_b in pts_:
                    ramp_apart_m = dist(ramp_point_a[0], ramp_point_a[1], ramp_point_b[0], ramp_point_b[1])
                    if ramp_widest_m is None or ramp_apart_m > ramp_widest_m:
                        p1_, p2_ = ramp_point_a, ramp_point_b
                        ramp_widest_m = ramp_apart_m
            dir_ = int(round(math.degrees(math.atan2(p2_[1] - p1_[1], p2_[0] - p1_[0])))) % 360
        for bt_ in self._ramp_tasks:
            bt_.params["x"], bt_.params["y"] = cx_, cy_
            bt_.params["directionEnabled"] = dir_ is not None
            bt_.params["direction"] = dir_ if dir_ is not None else 0

    # ---- support: tanker + AWACS well back from the enemy, with an HVAACAP at the same spot ----------------------------
    def _pkg_target_xy(self, package):
        """(x, y) of a package's ground target, or None (fleet / base patrols)."""
        a = self.state.assets.get(package.objective.target_id) if package.objective.target_id else None
        return (a.x, a.y) if a is not None else None

    # ---- friendly flights -------------------------------------------------------------------------------------------------
    def _pt(self, x, y):
        """A map point in this theatre's coordinates (was a lambda inside _spawn_flight)."""
        return mapping.Point(x, y, self.t)

    def _spawn_flight(self, package, f, plan, geom, tanker_xy, hav_xy, push_s, tot_s, rtb_s, idx, manifest, despawn):
        st = self.state
        spec = AIRCRAFT[f.aircraft]
        base = st.bases[f.base_id]
        past_push, act_s = False, 0
        self._hot = None
        csname, fno = f.callsign.rsplit(" ", 1)
        fno = int(fno)

        cap_zone = None
        if f.tag:       # support CAP: airborne on station for the whole package
            cap_zone, wps, stop = self._support_cap_route(package, f, geom, hav_xy, tot_s, rtb_s)
            self._add_station_egr(wps, spec, base, geom)           # S267: its EGR on the leg home, for the fuel rule
            stop, act_s = self._support_sortie(package, f, wps, stop, (plan, geom, tanker_xy, hav_xy, push_s, tot_s, rtb_s, idx))
        else:
            r_ = self._flight_route(package, f, geom, idx, push_s, tot_s)
            if r_ is None:
                return None, None                          # already back on the ground
            r_ = self._fuel_ladder(package, f, geom, idx, push_s, tot_s, r_)
            if r_ is None:
                return None, None                          # S140d1: no safe route inside its fuel: left out of the mission
            wps, act_s, past_push, stop = r_
            push_s = self._push_adj.get(id(f), push_s)             # S38
            if f.is_player and not self.o.player_is_ai and not self._f14ab_player(f):
                # TGTLETTERS: TGT B, TGT C... after TGT, after every time above was worked out (the plain F-14B gets them in its RIO Targets menu instead)
                self._add_target_letters(wps)

        g, first, cs_names = self._make_group(f, spec, base, wps, act_s, csname, fno)
        names, run_t0 = self._dress_group(package, f, spec, g, wps, push_s, tot_s, cs_names)
        lead_ = self._escort_lead(package, f)
        if lead_ is not None:
            self._escort_pend.append((f, g, lead_))               # S138a
        stw = next((w for w in wps if w.action in ("TARCAP", "ESCORT", "SWEEP") and w.orbit), None)
        hold_end = self._hold_end(stw, tot_s, getattr(f, "hold_short", False)) if stw is not None else None
        if f.is_player and not self.o.player_is_ai and not f.tag and stw is not None and hold_end is not None:
            # S141d: a person's own station flight has no engage task, but its time on station is extended like an AI flight's (`_extend_holds`): the card shows when to leave
            self._you_hold = {"cts": [], "starts": [], "tgt": (geom.tx, geom.ty), "end": int(hold_end), "eta": int(stw.eta_s), "you": True, "gate_s": self._gate_slack_s(package), "flight": id(f),
                              "first": stw.action == "SWEEP",
                              "after": SWEEP_AFTER_TOT_S if stw.action == "SWEEP" else TARCAP_AFTER_TOT_S if stw.action == "TARCAP" else ESCORT_AFTER_TOT_S}
        self._engage_tasks(package, f, g, wps, stw, hold_end, cap_zone, stop, tot_s, geom, base)
        self._crew_setup(f, spec, g, names, plan, manifest, despawn, past_push)
        self._announce(package, f, g, names, wps, push_s, manifest)
        armor, ai_sead, ai_a2g = self._roe_defaults(package, f, g)
        special = self._f14_special_namer(wps) if (f.is_player and f.aircraft == "F-14BU") else None
        self._attach_waypoints(package, f, g, wps, first, ai_a2g, ai_sead, run_t0, push_s, tot_s, stop, hold_end, stw, armor, special)
        if f.role == Role.SEAD and package.objective.target_id:
            self._sead_grps.setdefault(package.objective.target_id, []).append(g.name)
        gate = self._dead_gate(package, f, g, wps, first, stw, tot_s, base)
        self._scrub_point(package, f, g, base, wps, tot_s)
        self._cas_done(package, f, g, armor, ai_a2g)
        self._home_leg(f, g, base, wps, idx, hold_end, stop, special, package)
        if self._f14ab_player(f):
            self._f14ab_scheme(package, f, g, wps, first, geom, gate)
        self._add_wingab(g)
        self._add_wing_calls(f, g)
        if gate is not None and gate.get("ai") and gate.get("dead"):
            self._gate_stop_slack(g, int(gate.get("acap") or 0))
        if gate is not None:
            if gate["to"] is None:
                gate["to"] = len(g.points)                              # the landing point
            self._gates.append(gate)
        tw = None if f.tag else objective_wp(wps)
        if tw is not None and f.role in (Role.STRIKE, Role.CAS) and tw.action in ("BOMB", "CAS"):
            for un_ in names:
                self._bomb_tgt[un_] = (tw.x, tw.y)
        if tw is not None and f.role in (Role.STRIKE, Role.CAS) and getattr(f, "kit", "") not in JSOW_FLIGHT_KITS:
            self._striker_tgt.setdefault(package.id, []).append(float(tw.eta_s))            # S38
            self._striker_wps.setdefault(package.id, []).append([(w.x, w.y, w.eta_s) for w in wps])            # S86
        if tw is not None and f.role in (Role.STRIKE, Role.SEAD, Role.CAS):
            egr_ = next((w.eta_s for w in wps if w.name == "EGR"), None)          # v0.41.40: when this striker is OUT, for the escorts to wait on
            self._striker_egr.append(((geom.tx, geom.ty), float(egr_ if egr_ is not None else tw.eta_s + 180)))
            if egr_ is not None and egr_ > tw.eta_s:
                self._flight_egr[id(f)] = float(egr_)                   # FLIGHTEGR: its own planned time over its EGR point
        if not f.tag:
            self._home_s[id(f)] = self._home_time(wps, stw, hold_end, stop, base)
        # TOTPUSH: only a flight that holds has a timed push (it leaves the hold to cross PUSH on time). One with no hold (a patrol, a station flight
        # from far away or spawned in the air, one already past its push) is timed to its station, about a minute before the package's push:
        # the package table shows "-" for its push, as for the support patrols, so it never reads as on station before it pushes
        has_hold = False
        for w in wps:
            if w.action == "HOLD":
                has_hold = True
        if not has_hold:
            self._no_push_flights.add(id(f))
        return g, (tw.eta_s if tw is not None else None)

    @staticmethod
    def _home_time(wps, stw, hold_end, stop, base) -> float:
        """When a flight is back over its base, from its spawned route: the last point's time, plus the time it stays on its station past the
        route's own pace, plus the leg home. A patrol orbit (CAPORBIT) counts at most TARCAP_MIN minutes, as the fuel ladder counts it (it
        orbits until its stop time and goes home at bingo). Only the kneeboard's DONE column reads it."""
        last_point = wps[-1]
        leave_s = float(last_point.eta_s)
        if stw is not None and hold_end is not None:
            # a TARCAP / escort / sweep station: it leaves at its hold end, not at its natural pace
            leave_s += max(0.0, hold_end - stw.eta_s)
        else:
            for point in wps:
                if point.action == "CAPORBIT":
                    leave_s += min(max(0.0, stop - point.eta_s), TARCAP_MIN * 60.0)
                    break
        home_point = Wpt("RTB", base.x, base.y, 0, 300)
        return leave_s + leg_seconds(last_point, home_point)

    def _gate_stop_slack(self, g, slack_s):
        """v0.41.363 (attack fix plan, Stage B1): an AI gated STRIKE / CAS flight may hold up to the gate's cap (acap) outside the fight, but its attack
        tasks stop at TOT + LATE_ATTACK_S (bombs) or TGT ETA + 420 / + 1080 (CAS): a long hold expired them even when the hold itself worked. So their
        stop times grow by the cap. Only ground attack ControlledTasks that already have a stop time; never the Orbit / ROE / ECM tasks."""
        if slack_s <= 0:
            return
        for pt_ in g.points:
            for t_ in pt_.tasks:
                if getattr(t_, "Id", "") != "ControlledTask":
                    continue
                st_ = t_.params.get("stopCondition", {})
                inner_ = t_.params.get("task", {})
                if "time" not in st_ or inner_.get("id") not in ("Bombing", "CarpetBombing", "AttackGroup", "EngageTargetsInZone"):
                    continue
                if inner_["id"] == "EngageTargetsInZone" and "Air" in (inner_.get("params", {}).get("targetTypes") or []):
                    continue
                st_["time"] = int(st_["time"]) + slack_s

    def _support_sortie(self, package, f, wps, full_stop, ctx):
        """v0.41.78: a support CAP sortie flies only its airframe's time on station (barcap.endurance_min); the rest of the mission is covered by relief
        sorties built after the merged packages are known (_spawn_reliefs). -> (stop, act_s) for THIS sortie. A relief (f.relief set) is air-spawned
        RELIEF_BACK_NM behind its station and late-activated so it arrives on station HANDOVER_MIN before the sortie it replaces leaves."""
        rel = getattr(f, "relief", None)
        if rel is not None:
            base = self.state.bases[f.base_id]
            s0 = wps[0]
            back = min(RELIEF_BACK_NM * NM, max(0.0, dist(s0.x, s0.y, base.x, base.y) - 2 * NM))
            if back > 0:
                s0.x, s0.y = offset(s0.x, s0.y, bearing(s0.x, s0.y, base.x, base.y), back)
            lead = int(back / NM / max(1.0, s0.speed_kts) * 3600) + 30
            if rel.get("flag"):                                               # v0.41.79: a replacement is called by the hook, not by the clock
                return int(rel["end"]), 0
            return int(rel["end"]), max(1, int(rel["start"]) - lead)
        e_ = int(barcap.endurance_min(f.aircraft, f.tag == "TKR_HVAACAP") * 60)
        self._flag_n += 1
        self._relief_src[f.callsign] = {"package": package, "f": f, "ctx": ctx, "full": int(full_stop), "end": min(int(full_stop), e_), "E": e_, "bf": self._flag_n}
        return min(int(full_stop), e_), 0

    def _spawn_replacement(self, src, end_s, full, manifest, despawn):
        """v0.41.79: the standby for one support CAP's first sortie. The hook watches the pair: a jet down, winchester or bingo sends the whole pair
        home and, COVER_DELAY_S later, calls this copy of the flight (a pair that appears RELIEF_BACK_NM behind the station, as a relief does) to take
        the station for the rest of the sortie plus the handover. One standby per CAP (the chain's later sorties are watched for nothing yet).
        Not built when the unit limit is reached: the pair is still watched and sent home, only nothing replaces it."""
        f0 = src["f"]
        ent = {"g": f0.callsign, "n": int(f0.count), "bf": src["bf"], "rf": 0, "u": float(end_s)}
        used = {x.callsign for x in src["package"].flights} | {x.callsign for x in self._relief_names} | {x.callsign for x, _g in self.flight_groups}
        free = next((f"{c_} {n}" for c_ in [f0.callsign.rsplit(" ", 1)[0]] + [c for c in callsigns.table(f0.aircraft)] for n in range(1, 10) if f"{c_} {n}" not in used), None)
        if free is not None and f0.count <= self._units_room():
            self._flag_n += 1
            nf = copy.deepcopy(f0)
            nf.callsign, nf.is_player = free, False
            nf.relief = {"k": 0, "start": 0, "end": int(min(full, end_s + barcap.HANDOVER_MIN * 60)), "flag": self._flag_n}
            self._relief_names.append(nf)
            plan, geom, tanker_xy, hav_xy, push_s, tot_s, rtb_s, idx = src["ctx"]
            self._spawn_flight(src["package"], nf, plan, geom, tanker_xy, hav_xy, push_s, tot_s, rtb_s, idx, manifest, despawn)
            ent["rf"] = self._flag_n
            self._cover.append(ent)
            return nf
        self.warns.append(f"{f0.callsign}: no standby pair (unit limit or no free callsign)")
        self._cover.append(ent)
        return None

    def _chain_rotation(self, first_ct, chain, full_s, standby_ct=None) -> None:
        """GUARDROT (XO 2026-12-05: "for HVAACAP the guards should be in rotation. The current won't go home until relief has come."): each sortie of a support
        CAP (HVAACAP, base BARCAP) orbits until the next one is on station (within RELIEF_ON_STATION_NM of its orbit point, `SQE_RELIEF_ON`), not until a clock
        time; its clock stop moves to `full_s`, the end of the cover, as a backstop. Losses, winchester and bingo still send a pair home (the hook's flag, DCS's
        own fuel). The last sortie keeps its own stop time. The first sortie's standby (`_spawn_replacement`) waits for the first relief the same way."""
        orbit_tasks = [first_ct]
        for entry in chain:
            orbit_tasks.append(entry[1])
        radius_m = int(RELIEF_ON_STATION_NM * NM)
        for index in range(len(chain)):
            name, _orbit_task, x, y = chain[index]
            safe_name = name.replace("\\", "").replace('"', "")
            # DCS points are x north, z east (pydcs's x, y)
            predicate = 'return SQE_RELIEF_ON ~= nil and SQE_RELIEF_ON("%s", %.1f, %.1f, %d)' % (safe_name, x, y, radius_m)
            waiting = [orbit_tasks[index]]
            if index == 0 and standby_ct is not None:
                waiting.append(standby_ct)
            for orbit_task in waiting:
                orbit_task.stop_after_time(int(full_s))
                orbit_task.stop_if_lua_predicate(predicate)
            self._rotation_on = True

    def _spawn_reliefs(self, src, full, manifest, despawn) -> list:
        """v0.41.78: the relief sorties of one support CAP: sortie k starts k * (E - HANDOVER_MIN) after the mission began and flies E minutes (the last
        one only to `full`, the time the mission needs cover until). Each is a copy of the flight with its own callsign, late-activated, on the same
        station. The background war does not track these (no replacement of losses yet: v0.41.79).
        GUARDROT (XO 2026-12-05: "Add reliefs, don't count"): reliefs are outside the unit limit (`_relief_gids`, `_counts`), so none is left out for it.
        -> [(group name, orbit task, station x, station y)] in order, for `_chain_rotation`."""
        f0, package, E = src["f"], src["package"], src["E"]
        step = E - barcap.HANDOVER_MIN * 60
        used = {x.callsign for x in package.flights} | {x.callsign for x in getattr(self, "_relief_names", [])} | {x.callsign for x, _g in self.flight_groups}
        names = getattr(self, "_relief_names", None)
        if names is None:
            names = self._relief_names = []
        chain = []
        k, start = 1, step
        while start < full - 300:
            nf = copy.deepcopy(f0)
            nm, no = f0.callsign.rsplit(" ", 1)
            alln = used | {x.callsign for x in names}
            free = next((f"{c_} {n}" for c_ in [nm] + [c for c in callsigns.table(f0.aircraft) if c != nm] for n in range(1, 10) if f"{c_} {n}" not in alln), None)
            if free is None:                                              # every name of the type taken nine times over: not reachable with real flight counts
                self.warns.append(f"{f0.callsign}: no free callsign for its relief")
                break
            nf.callsign = free
            nf.is_player = False
            nf.relief = {"k": k, "start": int(start), "end": int(min(start + E, full))}
            names.append(nf)
            plan, geom, tanker_xy, hav_xy, push_s, tot_s, rtb_s, idx = src["ctx"]
            group, _tot = self._spawn_flight(package, nf, plan, geom, tanker_xy, hav_xy, push_s, tot_s, rtb_s, idx, manifest, despawn)
            if group is not None:
                self._relief_gids.add(group.id)
                orbit = self._relief_ct.get(id(nf))
                if orbit is not None:
                    chain.append((group.name, orbit[0], orbit[1], orbit[2]))
            k += 1
            start += step
        return chain

    def _add_station_egr(self, wps, spec, base, geom) -> bool:
        """S267: a route with a station (an orbit point, a CAP race-track) and no EGR gets one on its leg home: STATION_EGR_NM past the last station point
        (CAP2 when there is one) toward the next point, or half way when that leg is shorter. The route's shape does not change. Used by the fuel rule
        (unlimited again from EGR). No room in the airframe's route: nothing is added. -> True when EGR was added."""
        for w in wps:
            if w.name == "EGR":
                return False
        last_station = None
        for index, w in enumerate(wps):
            if w.orbit or w.station or w.action == "CAPORBIT" or w.name == "CAP2":
                last_station = index
        if last_station is None:
            return False
        if len(wps) + 1 + 2 > spec.profile.max_points:
            return False
        start = wps[last_station]
        if last_station + 1 < len(wps):
            next_x = wps[last_station + 1].x
            next_y = wps[last_station + 1].y
        else:
            next_x = base.x                                    # the landing comes next (the builder adds it)
            next_y = base.y
        leg_m = dist(start.x, start.y, next_x, next_y)
        along_m = min(STATION_EGR_NM * NM, leg_m / 2.0)
        if along_m < 1.0:
            return False
        x, y = offset(start.x, start.y, bearing(start.x, start.y, next_x, next_y), along_m)
        wps.insert(last_station + 1, Wpt("EGR", x, y, start.alt_ft, spec.profile.egress_kts, "Exit: off station, head home", rad=start.rad))
        return True

    def _add_cap2(self, package, wps, spec, geom) -> bool:
        """Phase 8 (v0.41.349, campaign rules plan decision 22): the far end of a TARCAP / escort / sweep station's race-track, a point (CAP2) right after the station
        (CAP1). It lies CAP_SPREAD_NM[job] from the station across the line to the target, on the side with more SAM room, the leg halved (floor 5 nm) until it is clear. S141c: a TARCAP / escort station
        first tries the point straight BEHIND the station on red's line (`_red_approach`), the same halving; only when that is not clear (or there is no red approach) the across-the-line point.
        No clear point, or no room in the airframe's route: nothing is added and the station keeps its circle. The point is never an objective (no action, no orbit):
        the station stays the one place the flight is timed to. -> True when CAP2 was added.
        S259: a TARCAP / escort station that has a hot-leg-first race-track (`FighterStations._station_tracks`, built by plan_route) already has its CAP2: nothing is added here."""
        k = next((i for i, w in enumerate(wps) if w.orbit and w.action in CAP_SPREAD_NM), None)
        if k is None or any(w.name == "CAP2" for w in wps):
            return False
        if len(wps) + 1 + 2 > spec.profile.max_points:
            return False
        st_ = wps[k]
        need_ = min(CAP2_ROOM_NM, self._room(st_.x, st_.y, package))
        def margin_(x, y):
            return self._room(x, y, package) - need_
        xy = None
        if st_.action in ("TARCAP", "ESCORT"):
            # S141c: the race-track on red's line: CAP2 BEHIND the station (away from red), so the orbit flies station -> CAP2 (cold) -> station (hot, nose on red), not the
            # beam to red on both legs (S141 probe: median 84 degrees off the threat axis; a fighter's radar looks about 60 degrees either side of the nose). Judgment call until flown
            thr_ = self._red_approach(st_.x, st_.y)
            if thr_ is not None:
                xy = cap2_point(st_.x, st_.y, bearing(st_.x, st_.y, thr_[0], thr_[1]) + 90.0, CAP_SPREAD_NM[st_.action], margin_, sides=(90.0,))
                self.__dict__.setdefault("_cap2_axis", []).append(xy is not None)          # probe only
        if xy is None:
            xy = cap2_point(st_.x, st_.y, bearing(st_.x, st_.y, geom.tx, geom.ty), CAP_SPREAD_NM[st_.action], margin_)
        if xy is None:
            return False
        wps.insert(k + 1, Wpt("CAP2", xy[0], xy[1], st_.alt_ft, st_.speed_kts))
        return True

    def _push_to_s(self, package, f, geom, names=None, station=False):
        """S141a: the seconds from the flight's PUSH to its first point after PUSH that is named in `names` (or its station when `station`: the first orbit point
        with the TARCAP / ESCORT action), over the route `_protect_points` plans (the same plan_route call). None when it does not plan, has no PUSH or no such point."""
        base = self.state.bases[f.base_id]
        # S231b: the player's own TARCAP / escort station when it has one (`_stand_key`)
        own_station = len(self._stand_key(f, self._flight_profile(f, package), geom)) == 3
        try:
            wps = plan_route(f.role, (base.x, base.y), geom, self._flight_profile(f, package), is_player=False, tanker_xy=None,
                             jsow=getattr(f, "kit", "") in JSOW_FLIGHT_KITS, jsow_side=self._jsow_side(package, geom), keep_out=self._umbrella_keep(package),
                             agm88_deg=self._agm88_deg(package, geom), rel=self._rel_kind(package, f), player_station=own_station)
        except ValueError:
            return None
        pi_ = next((k for k, w in enumerate(wps) if w.name == "PUSH"), None)
        if pi_ is None:
            return None
        t = 0.0
        for k in range(pi_ + 1, len(wps)):
            t += leg_seconds(wps[k - 1], wps[k])
            w = wps[k]
            if station:
                if w.orbit and w.action in ("TARCAP", "ESCORT"):
                    # S259: with a hot-leg-first race-track the real station is CAP2, the point after the orbit point
                    if k + 1 < len(wps) and wps[k + 1].station:
                        t += leg_seconds(w, wps[k + 1])
                    return t
            elif w.name in names:
                return t
        return None

    def _cover_staggers(self, package, geom) -> dict:
        """S141a (XO 2026-11-22): {id(flight): push seconds relative to the strikers' push P0} for every TARCAP and every station escort (a follow escort keeps 0), timed so the
        flight is on its station COVER_ONSTATION_S before the first ground-attack flight of its package reaches its first protect point. Before v0.41.561 a TARCAP pushed TARCAP_LEAD_S
        ahead of the strikers' push whatever the distances were: it reached its station a median 37 s before the TOT, after it in 30 % of builds, while the strikers pass their IP
        about 3 min before. The value is never later than `stagger` and never more than COVER_LEAD_MAX_S earlier. {} when no striker plans. Each time is the PLANNED route's, so it
        stays an estimate (a spawn point and the climb are not in it)."""
        first_s = None
        for f in package.flights:
            if f.tag or f.role not in (Role.STRIKE, Role.SEAD, Role.CAS):
                continue
            t_ = self._push_to_s(package, f, geom, names=("IP", "SEAD", "JSOW", "SLAM", "REL", "TGT"))
            if t_ is None:
                continue
            t_ += stagger(package, f.role)
            if first_s is None or t_ < first_s:
                first_s = t_
        out = {}
        if first_s is None:
            return out
        for f in package.flights:
            if f.tag or f.role not in (Role.TARCAP, Role.ESCORT) or (f.role == Role.ESCORT and self._escort_lead(package, f) is not None):
                continue
            ts_ = self._push_to_s(package, f, geom, station=True)
            if ts_ is None:
                continue
            old_ = stagger(package, f.role)
            val = max(min(old_, first_s - COVER_ONSTATION_S - ts_), old_ - COVER_LEAD_MAX_S)
            out[id(f)] = val
            self.__dict__.setdefault("_cov_info", {})[id(f)] = {"first_s": first_s, "t_station": ts_, "old": old_, "val": val, "clamped": first_s - COVER_ONSTATION_S - ts_ < old_ - COVER_LEAD_MAX_S}      # for the probe
        return out

    def _escort_lead(self, package, f):
        """S138a: the striker flight this AI package escort flies with, or None (the station escort). Only the main package, a plain STRIKE / CAS one (no JSOW / SLAM flight:
        the S121 rule keeps that escort at the exposed shooters). The lead is the first AI plain STRIKE / CAS flight, else the person's own (the mission is the same for a person)."""
        if (not ESCORT_FOLLOWS or f.role != Role.ESCORT or f.tag or (f.is_player and not self.o.player_is_ai) or package.id not in getattr(self, "_follow_pkgs", ())
                or package.objective.type not in (ObjectiveType.STRIKE, ObjectiveType.CAS)):
            return None
        if any(getattr(x, "kit", "") in (*JSOW_FLIGHT_KITS, "SLAM") for x in package.flights):
            return None
        sk = [x for x in package.flights if x.role in (Role.STRIKE, Role.CAS) and not x.tag]
        return next((x for x in sk if not x.is_player or self.o.player_is_ai), None) or next((x for x in sk if x.is_player), None)

    def _resolve_escorts(self):
        """S138a: now that every flight of the package is built: give each following escort its Escort task, at its PUSH point (both flights are airborne there), on the lead
        striker's group, within the class's reach of it (25 nm Eagle / Su-27 class, 15 nm the rest), until the striker's egress point (lastWptIndex counts from 1)."""
        for f, g, lead in self._escort_pend:
            lg = next((g_ for f_, g_ in self.flight_groups if f_ is lead), None)
            pu = next((p_ for p_ in g.points if getattr(p_, "name", "") == "PUSH"), None)
            ei = next((k for k, p_ in enumerate(lg.points) if getattr(p_, "name", "") == "EGR"), None) if lg is not None else None
            if lg is None or pu is None or ei is None:
                self.warns.append(f"{f.callsign}: escort could not be tied to its strikers (lead group or its PUSH / EGR point missing)")
                continue
            pu.tasks.insert(0, task.EscortTaskAction(group_id=lg.id, engagement_max_dist=int(A2A_ZONE_NM[f.aircraft in LONG_RANGE_A2A] * NM), lastwpt=ei + 1,
                                                     targets=[task.Targets.All.Air.id], position={"x": -1000, "y": 300, "z": 500}))
        self._escort_pend = []

    @staticmethod
    def _natural_station_s(wps, hold_i, station_egr_added) -> float:
        """The point an AI flight's spawn is timed to, at its natural pace: it gets there about a minute or two before its push.
        A hold is timed to the PUSH after it (S140b1: turn points can sit between); a patrol to its orbit point (CAPORBIT); anything else
        to its last point, but never to CAP2 (Phase 8: a sweep with no hold is timed to its station, not to CAP2 behind it).
        TOTPUSH: nor to the EGR that S267 put after the station: timed to it, a sweep spawned in the air reached its station about 5 min early."""
        if hold_i is not None:
            return wps[hold_next(wps, hold_i)].eta_s
        for w in wps:
            if w.action == "CAPORBIT":
                return w.eta_s
        for w in reversed(wps):
            if w.name == "CAP2":
                continue
            if station_egr_added and w.name == "EGR":
                continue
            return w.eta_s
        return wps[-1].eta_s

    def _flight_route(self, package, f, geom, idx, push_s, tot_s):
        """Everyone else's route: plan_route, terrain, times. -> (wps, act_s, past_push, stop), or None when the flight is already back on the ground. Moved out of _spawn_flight in v0.41.54, unchanged."""
        o = self.o
        spec = AIRCRAFT[f.aircraft]
        base = self.state.bases[f.base_id]
        past_push, act_s = False, 0
        # FUELFIELD: the whole route of a flight that starts already airborne, for the fuel rule; set again on every build of this flight
        self.__dict__.setdefault("_fuel_full", {}).pop(id(f), None)
        sp = None
        if not f.is_player:
            sp = self._spawn_point(f, base, geom)
        wps = plan_route(f.role, (base.x, base.y), geom, self._flight_profile(f, package), is_player=f.is_player, tanker_xy=None, stack_idx=idx,
                         spawn=sp[0] if sp else None, spawn_alt_ft=sp[1] if sp else 0, spawn_kts=sp[2] if sp else 0,
                         jsow=getattr(f, "kit", "") in JSOW_FLIGHT_KITS, jsow_side=self._jsow_side(package, geom), keep_out=self._umbrella_keep(package), agm88_deg=self._agm88_deg(package, geom),
                         rel=self._rel_kind(package, f))
        if self._escort_lead(package, f) is not None:
            # S138a: the escort flies with the strikers: no station (the Escort task replaces it), out through the package egress point
            pi_ = next((i for i, w in enumerate(wps) if w.name == "PUSH"), None)
            wps = [w for i, w in enumerate(wps) if w.name not in ("CAP1", "CAP2") and not (w.name == "AVD" and pi_ is not None and i > pi_)]      # S140b1: the turn points planned for the station leg go with it; _leg_rules routes PUSH -> EGR
            if not any(w.name == "EGR" for w in wps):
                pr_ = self._flight_profile(f, package)
                wps.append(Wpt("EGR", *out_of_rings(geom.egr, geom.all_rings or []), pr_.alt_ft.get(f.role, 20000), pr_.egress_kts, "Exit with the package"))      # S140b2: an AI escort's egress point is out of the rings
        if getattr(f, "rush", False):
            self._rush_speeds(wps)                                    # v0.41.256: the raid SEAD
        shaped_, meet_ = False, None
        if self._raid_cap(package, f):
            k0_ = next((i for i, w in enumerate(wps) if w.action == "CAPORBIT"), None)
            o12_ = ((wps[k0_].x, wps[k0_].y), (wps[k0_ + 1].x, wps[k0_ + 1].y)) if (k0_ is not None and k0_ + 1 < len(wps)) else None
            self._raid_cap_station(package, geom, wps)                # v0.41.114: the station up the raid's way in, not on the player's line
            rsp_ = getattr(self, "_rsp", {}).get(package.id)
            ip_ = (rsp_ or {}).get("ip")
            if o12_ is not None and rsp_ is not None and (f.aircraft.startswith("F-14") or ip_ is not None) and (package.extra or {}).get("setpiece"):
                wps = self._raid_f14_shape(wps, k0_, o12_, ip_, idx, f.aircraft.startswith("F-14"))      # v0.41.256: HOLD (high, slow) -> PUSH -> IP -> TGT, the intercept point (v0.41.265: on the bombers' way in, for every raid CAP)
                if RAID_F14_HOLD:
                    f.gate_flag = rsp_["flag"]
                push_s = rsp_["t_flag"]                                   # the briefed push is the gate's own latest time
                shaped_ = True
                rc_ = getattr(self, "_rclock", {}).get(package.id)
                if rc_ and rc_.get("t_leave") is not None and ip_ is not None and not RAID_F14_HOLD:
                    # v0.41.280: be on the intercept point RAID_MEET_LEAD_S before the bombers get there (their push + the flight from the marshal)
                    meet_ = rc_["t_leave"] + dist(rc_["mshl"][0], rc_["mshl"][1], ip_["ip"][0], ip_["ip"][1]) / RAID_MPS - RAID_MEET_LEAD_S
        self._add_cap2(package, wps, spec, geom)          # Phase 8: before the terrain check and the times, so both count it
        if not f.tag:
            wps = self._leg_rules(package, f, wps, spec, shaped_, geom)          # S140b1: the legs the plan did not route (a scramble CAP's way out, what follows a station)
        station_egr_added = self._add_station_egr(wps, spec, base, geom)       # S267: a station flight's EGR on its leg home, for the fuel rule (AI and player alike)
        if not f.is_player or o.player_is_ai:
            terrain_clear(wps)                          # an AI flight climbs on its own schedule: its altitudes must clear the ridges on each leg
        if f.is_player:
            assign_times(wps, self._dep_s, push_s)
            act_s = 0
        else:
            assign_times(wps, 0.0)                      # natural pace from the spawn
            push_s, sead_hold_ = self._sead_window(package, f, wps, push_s)          # S38
            hold_i = next((i for i, w in enumerate(wps) if w.action == "HOLD"), None)
            nat = self._natural_station_s(wps, hold_i, station_egr_added)
            act_raw = int(push_s - nat - (120 if hold_i is not None else 60))      # arrive ~2 min early, hold, push on time
            if shaped_ and not RAID_F14_HOLD:
                act_raw = int(meet_ - nat) if meet_ is not None else -RAID_HEAD_S     # v0.41.280: timed to the raid; without a raid clock the v0.41.278 head start (already airborne)
            act_s = max(0, act_raw)
            assign_times(wps, float(act_raw), push_s)
            if sead_hold_ is not None:
                sw_ = next(w for w in wps if w.action == "SEAD")
                dw_ = max(0.0, sead_hold_ - sw_.eta_s)
                for w in wps[wps.index(sw_) + 1:]:
                    w.eta_s += dw_                       # EGR and home come after the window
                sw_.hold_to = sead_hold_
            if shaped_ and self._raid_edge_on(package):               # v0.41.282: when blue is on the intercept point; the setpiece's raiders are timed to the last of them
                tw_ = next((w for w in wps if w.name == "TGT" and w.action == "CAPORBIT"), None)
                if tw_ is not None:
                    eb_ = self.__dict__.setdefault("_edge_blue", {})
                    eb_[package.id] = max(eb_.get(package.id, 0.0), float(tw_.eta_s))
            self._hot = self._hot_slot(package, f, base, wps, act_raw, hold_i is not None)
            if act_raw < 0:                              # its schedule began before the mission did (an earlier package folded in): it is already underway
                # v0.41.23: its time on station counts: the points after the station come that much later, and a flight still within its
                # hold starts on its station (it was placed as if it never loitered: past its station, already on its way home)
                leave_ = {}
                si_ = next((i for i, w in enumerate(wps) if w.action in ("TARCAP", "ESCORT", "SWEEP") and w.orbit), None)
                if si_ is not None:
                    lv_ = self._hold_end(wps[si_], tot_s, getattr(f, "hold_short", False))
                    dw_ = max(0, lv_ - wps[si_].eta_s)
                    for w in wps[si_ + 1:]:
                        w.eta_s += dw_
                    leave_[si_] = lv_
                # FUELFIELD (XO 2026-12-09: "Count fuel from the field always"): the fuel rule counts the route from its first point, the part flown
                # before 0:00 included; the mission still starts the flight where it is at 0:00
                self._fuel_full[id(f)] = list(wps)
                wps = in_progress(wps, (base.x, base.y), leave_)
                if wps is None:                          # already back on the ground
                    return None
                past_push = not any(w.name == "PUSH" for w in wps)
        stop = int(tot_s + o.cap_minutes * 60)
        return wps, act_s, past_push, stop

    def _striker_cross_s(self, package):
        """S86: the mission time at which the strikers (STRIKE / CAS flights, natural pace) first come within the reach (AVOID_NM) of a SAM site the SEAD is tasked on (the sites covering the
        target, the umbrella SA-10), or None (no such site, or the strikers never get that close). Tors (no AVOID_NM entry) are not counted."""
        wl = self._striker_wps.get(package.id)
        tg = self.state.assets.get(package.objective.target_id) if package.objective.target_id else None
        if not wl or tg is None:
            return None
        from .war import covering_sams
        sites = {a.id: a for a in covering_sams(self.state, tg, short=package.objective.type == ObjectiveType.CAS)}
        um = tm.umbrella_site(self.state, tg)
        if um is not None:
            sites[um.id] = um
        best = None
        for a in sites.values():
            r = AVOID_NM.get(a.variant)
            if r is None:
                continue
            for pts in wl:
                t = reach_entry_s(pts, a.x, a.y, r * NM)
                if t is not None and (best is None or t < best):
                    best = t
        return best

    def _sead_window(self, package, f, wps, push_s):
        """S38: an AI SEAD flight in a STRIKE / CAS package works the strikers' window (a radar that is off is not suppressed: SAMs come up when the strikers appear). Its HARM point
        is timed SEAD_LEAD_S before the first striker's time over target (never earlier than the old push-relative time: only delays the push) and it holds there until the last
        striker's time over target + SEAD_WINDOW_S. -> (push_s, hold_to or None). Strikers not built yet (no time recorded) or no PUSH / SEAD point: unchanged. Natural-pace etas expected in wps."""
        tg = self._striker_tgt.get(package.id)
        if (f.role != Role.SEAD or f.tag or getattr(f, "kit", "") == "JSOW" or package.objective.type not in (ObjectiveType.STRIKE, ObjectiveType.CAS) or not tg):
            return push_s, None
        sw = next((w for w in wps if w.action == "SEAD"), None)
        pu = next((w for w in wps if w.name == "PUSH"), None)
        if sw is None or pu is None:
            return push_s, None
        dsw = sw.eta_s - pu.eta_s
        new = min(tg) - SEAD_LEAD_S - dsw
        push_s = max(push_s, new)
        cross = self._striker_cross_s(package)
        if cross is not None:
            # S86: never later than the old time; earlier when the strikers cross the covering site's reach before the HARMs would have landed. Floor: the flight's own spawn (no push before it can be there)
            early = cross - SEAD_REACH_MARGIN_S - SEAD_IMPACT_S - dsw
            hold_i = next((i for i, w in enumerate(wps) if w.action == "HOLD"), None)
            nat = wps[hold_next(wps, hold_i)].eta_s if hold_i is not None else next((w.eta_s for w in wps if w.action == "CAPORBIT"), next(w for w in reversed(wps) if w.name != "CAP2").eta_s)      # as _flight_route computes it
            floor = nat + (120 if hold_i is not None else 60)                                       # act_raw >= 0
            if early < push_s:
                push_s = min(push_s, max(early, floor))
            self._sead_info[id(f)] = {"cross": cross, "early": early, "floor": floor, "push": push_s}
        self._push_adj[id(f)] = push_s
        return push_s, max(tg) + SEAD_WINDOW_S

    HOT_ROLL_S = 45          # v0.41.96: runway start to wheels up (alert pairs measured about 45 s in v0.41.0 runs); judgment call for full packages
    HOT_CLIMB_KTS = 300      # average speed from the runway to the pretend-DEP point (climbing), judgment call
    HOT_HOME_S = 600         # v0.41.97: no runway release at your own field this close to your planned landing (judgment call)
    RWY_GAP_S = 60           # the hook's RWY_STAGGER_S: releases from one runway are at least this far apart

    def _tune_triggers(self, aircraft: str, mhz: float) -> list:
        """v0.41.215 (XO 2026-10-30): one flag per readable radio of the player's jet, set while that radio is within TUNE_BAND_MHZ of the AWACS frequency
        (Mission Editor "Cockpit Parameter is in range" triggers; probed in DCS 2026-10-28 / 30: F-16C COMM1, F/A-18C and F-14B COMM1 + COMM2, A-10C UHF).
        A jet not in TUNE_PARAMS (the FC3 F-15C) gets no flags and counts as always tuned. A radio tuned to another band reads far outside the window."""
        flags = []
        for name in TUNE_PARAMS.get(aircraft, ()):
            self._flag_n += 1
            fl = self._flag_n
            flags.append(fl)
            lo, hi = mhz - TUNE_BAND_MHZ, mhz + TUNE_BAND_MHZ
            for rng_, want_set in (((lo, hi), True), (("0.000001", lo - 0.1), False), ((hi + 0.1, "1000000000000"), False)):
                t = triggers.TriggerContinious(comment=f"SQE tuned {name} {'on' if want_set else 'off'}")
                t.add_condition(condition.CockpitParamInRange(name, f"{float(rng_[0]):.6f}" if not isinstance(rng_[0], str) else rng_[0], f"{float(rng_[1]):.6f}" if not isinstance(rng_[1], str) else rng_[1]))
                t.add_condition(condition.FlagIsFalse(fl) if want_set else condition.FlagIsTrue(fl))
                t.add_action(action.SetFlag(fl) if want_set else action.ClearFlag(fl))
                self.m.triggerrules.triggers.append(t)
        return flags

    def _hot_slot(self, package, f, base, wps, act_raw, held):
        """v0.41.96: may this AI flight start on the runway instead of airborne, and when is it released? Only package flights from LAND fields
        other than yours, with the setting on. The flight is due at its first point (the pretend DEP) at act_raw; the runway start adds the roll
        and the climb-out to it, so it is released that much earlier. The route already has a margin before the push (2 min with a hold, 1 min
        without; the flight arrives early and waits), and up to margin - 30 s of lateness (a runway shared with an earlier release) is taken out of
        that margin. Anything that cannot be released in time stays an airborne spawn. -> {"t", "b"} or None"""
        if not getattr(self.o, "hot_runway_starts", False) or f.is_player or f.tag or base.kind != BaseKind.AIRFIELD:
            return None
        if base.id not in self.apt or act_raw < 0:
            return None
        own = base.id == getattr(self, "_main_base", None)
        if own and not getattr(self.o, "hot_runway_own_field", False):
            return None                  # v0.41.99: your own field only with the sub-setting
        p_launch, p_rtb = getattr(self, "_p_times", (0.0, 1e9))
        if any(x is not f and x.callsign == f.callsign for x in package.flights):
            return None                  # a guard shares this callsign (v0.41.88): the hook finds a group by name, so it stays an airborne spawn
        lead = self.HOT_ROLL_S + 15 + dist(base.x, base.y, wps[0].x, wps[0].y) / NM / self.HOT_CLIMB_KTS * 3600
        slack = (120 if held else 60) - 30
        want = act_raw - lead
        used = self._rwy_rel.setdefault(base.id, [])
        t = max(0.0, want)
        if own:
            # v0.41.97: your own field. Nothing is released before you are rolling (the hook also waits until you have taken off) and nothing
            # in the last HOT_HOME_S before you land: that one stays an airborne spawn.
            if not used:
                used.append(p_launch)
            t = max(t, p_launch + self.RWY_GAP_S)
        while t <= want + slack + 1e-6:
            if own and t > p_rtb - self.HOT_HOME_S:
                return None
            if all(abs(t - u) >= self.RWY_GAP_S for u in used):
                used.append(t)
                return {"t": int(t), "b": f"{self.usa.name}:{self.apt[base.id].name}"}
            t += 5
        return None

    def _hot_group(self, f, spec, base):
        """The runway-start group for a hot-runway flight, or None (no room: it spawns airborne after all). Built once per flight."""
        if self._hot.get("g") is None:
            self._hot["g"] = self._from_airport(self.usa, f.callsign, spec.dcs_type, self.apt[base.id], MAIN_TASK[f.role], StartType.Runway, f.count, quiet=True) or False
        return self._hot["g"] or None

    def _parking_for(self, f, spec, base) -> bool:
        """Does the field have a free parking spot for every jet of this flight? Asked before the group is made: pydcs raises half way through."""
        slots = self.apt[base.id].free_parking_slots(spec.dcs_type)
        return len(slots) >= f.count

    def _player_start_kind(self, f, base, spec) -> str:
        """S276 / S277: how your own flight starts in this mission: the setting for a field or for the carrier, or the runway / catapult when the ramp cannot be used."""
        on_carrier = base.kind == BaseKind.CARRIER
        if on_carrier:
            kind = player_start.carrier_choice(self.o.carrier_start)
        else:
            kind = player_start.choice(self.o.player_start)
        if kind == player_start.RUNWAY or not f.is_player or self.o.player_is_ai:
            return player_start.RUNWAY
        if on_carrier:
            return kind
        if not self._parking_for(f, spec, base):
            self.warns.append(f"Your start: {base.name} has no free parking for your flight, so you start on the runway.")
            return player_start.RUNWAY
        return kind

    def _make_group(self, f, spec, base, wps, act_s, csname, fno):
        """The DCS group: on the runway (or the ramp) for your own flight, already airborne for an AI flight, facing its way; callsigns. -> (g, first, cs_names)."""
        pt = self._pt
        if f.is_player and self.o.player_is_ai:
            # S170 (XO 2026-11-23): the all-AI test's stand-in for the player starts AIRBORNE on its first route point, like every other AI flight. "From Runway" made DCS taxi the group
            # about 330 s at 16 kt (2.9 to 3.9 km, T7r3 / T1fix7 / S160c tracks) before its takeoff roll, so it was 330 to 400 s late against its plan and every timeline built round it shifted.
            # The route and its ETAs are the person's own (`first` = 0: every route point is added after this start point); only the all-AI test takes this branch.
            s0 = wps[0]
            g = self.m.flight_group(self.usa, f.callsign, spec.dcs_type, None, pt(s0.x, s0.y), altitude=s0.alt_ft * FT,
                                    speed=s0.speed_kts * KPH, maintask=MAIN_TASK[f.role], group_size=f.count)
            first = 0
        elif f.is_player:       # on the runway / catapult, or on the ramp / deck (S276, S277)
            start_type = PLAYER_START_TYPES[self._start_kind]
            if base.kind == BaseKind.CARRIER:
                g = self.m.flight_group_from_unit(self.usa, f.callsign, spec.dcs_type, self.ship[base.id], maintask=MAIN_TASK[f.role],
                                                  start_type=start_type, group_size=f.count)
            else:
                if start_type != StartType.Runway and not self._parking_for(f, spec, base):
                    # something took the spots after the start was chosen: the times stay, the jets go to the runway
                    self.warns.append(f"Your start: the parking at {base.name} filled up, so you start on the runway.")
                    start_type = StartType.Runway
                g = self.m.flight_group_from_airport(self.usa, f.callsign, spec.dcs_type, self.apt[base.id], maintask=MAIN_TASK[f.role],
                                                     start_type=start_type, group_size=f.count)
            self._runway_busy.add(("blue", base.id))
            self._prwy = f"{self.usa.name}:{self.apt[base.id].name}" if base.kind != BaseKind.CARRIER else f"carrier:{base.id}"
            first = 0
        elif self._hot is not None and self._hot_group(f, spec, base) is not None:
            g = self._hot_group(f, spec, base)             # v0.41.96: hot on the runway; the hook puts it there at its release time
            g.late_activation = True
            self._rwyq.append({"g": f.callsign, "f": 0, "t": self._hot["t"], "b": self._hot["b"]})
            first = 0
        else:                 # already airborne
            s0 = wps[0]
            self._clear_spawn(s0, wps, act_s)
            g = self.m.flight_group(self.usa, f.callsign, spec.dcs_type, None, pt(s0.x, s0.y), altitude=s0.alt_ft * FT,
                                    speed=s0.speed_kts * KPH, maintask=MAIN_TASK[f.role], group_size=f.count)
            first = 1
        if (not f.tag or getattr(f, "relief", None)) and not f.is_player and act_s > 0 and not (self._hot is not None and g.late_activation):
            label = "activate"
            tanker_flag = None
            if f.tag:
                label = "support relief"
            if f.tag == "TKR_HVAACAP":
                tanker_flag = getattr(self, "_late_tanker_flag", None)     # LATETANKER: a relief of a late tanker's guard waits for its time AND for the tanker
            self._late(g, act_s, label, tanker_flag)                       # they 'depart' on their own schedule, not at mission start
        if getattr(f, "relief", None) and f.relief.get("flag") and not f.is_player:
            self._late_flag(g, f.relief["flag"])                # v0.41.79: a replacement waits hidden until the hook calls it
        if (first == 1 and (not f.tag or getattr(f, "relief", None))) or (f.is_player and self.o.player_is_ai):   # face the way they are going (in-flight groups spawn pointing north); S170: the stand-in too
            nxt = next((w for w in wps[1:] if dist(wps[0].x, wps[0].y, w.x, w.y) > 100), None)
            if nxt is not None:
                hdg = bearing(wps[0].x, wps[0].y, nxt.x, nxt.y)
                for u_ in g.units:
                    u_.heading = hdg
        cs_names = callsigns.apply(g, csname, fno, callsigns.table(f.aircraft))
        return g, first, cs_names

    def _dress_group(self, package, f, spec, g, wps, push_s, tot_s, cs_names):
        """Loadout (weather-adapted), unit names, jammer windows, skill, bingo return, and where this package's shooters launch. -> (names, run_t0)."""
        o = self.o
        kit_ = getattr(f, "kit", "") or ("FLEET" if (f.aircraft in F14_KEYS and f.role in (Role.CAP, Role.SWEEP) and (package.extra or {}).get("setpiece")) else "")      # v0.41.271: 6 Phoenix for the fleet-defence Tomcats
        if not kit_ and f.role == Role.CAS and f.aircraft in JDAM_HOGS and not f.tag and (not f.is_player or o.player_is_ai) and self._cas_floors.get(package.id, 0) > 0 and not self._cas_stock.get(package.id, True):
            kit_ = "GUIDED"                                                   # S31a part A2: an AI A-10 attacking a dug-in garrison from the high floor carries guided bombs; S92: a moving column, or a garrison with only its own air defence, keeps the stock Maverick + cluster kit; a person's flight keeps the stock CAS loadout
        load = self.lo.for_role(f.aircraft, f.role, kit_)
        if self.wx.mode != "clear":
            load, wnotes, _k, _d = weather.adapt(spec.dcs_type, load, self.wx)
            if wnotes and not f.tag:
                self.wx_notes.append(f"{f.callsign}: " + "; ".join(sorted(set(wnotes))))
        # S243: the bombs' fuze delay follows what the package attacks (fuze_settings), for AI and player alike; a flight with no bombs is unchanged
        fuze_target = self.state.assets.get(package.objective.target_id)
        fuze_kind = ""
        if fuze_target is not None:
            fuze_kind = fuze_target.kind.value
        load = fuze_settings.apply(load, fuze_kind, package.objective.aim == "RUNWAY")
        names = []
        for i, u in enumerate(g.units):
            u.name = cs_names[i]; names.append(u.name)
            u.pylons = copy.deepcopy(load); self._note_jam(u)
            # the player's F-14: the INS reference is stored, so a cold start can use the quick stored-heading alignment (Heatblur manual p.1181);
            # harmless on a hot, runway or catapult start
            if f.is_player and f.aircraft in F14_KEYS:
                u.set_property("INSAlignmentStored", True)
        self._jam_flight = bool(not f.tag and (self._jams.get(names[0]) or f.aircraft in NATIVE_ECM))     # S134: a jet with a jammer (the AI's or your wingmen's) keeps its run-in under a SAM launch
        run_t0 = run_t1 = None
        if f.is_player and o.ecm_script and self._jams.get(names[0]):
            # your jammer, until the hook can read your switch: the script counts it on over the attack leg only, PUSH to egress, like the AI's
            p0_ = float(push_s)
            p1_ = float(next((w.eta_s for w in wps if w.name == "EGR"), (tot_s if tot_s is not None else push_s) + 900))
            for un_ in names:
                self._jamw[un_] = (p0_, p1_)
            if not o.player_is_ai:                                            # v0.41.210 (XO): read the player's own jammer: the F-16C's lamp or the A-10C II's window (Export.lua flag file), or F10 ECM ON / OFF for an FC3 jet
                self._ecm_player = "live" if f.aircraft in ECM_READ else ("f10" if AIRCRAFT[f.aircraft].fc3 else "")
        if not f.tag and not f.is_player and (self._jams.get(names[0]) or f.aircraft in NATIVE_ECM):
            run_t0 = float(push_s)                                            # the jammers run for the attack leg only: PUSH to EGR
            run_t1 = float(next((w.eta_s for w in wps if w.name == "EGR"), (tot_s if tot_s is not None else push_s) + 900))
            if o.ecm_script:
                for un_ in names:
                    self._jamw[un_] = (run_t0, run_t1)
        g.set_skill(getattr(Skill, ai_skill(self.o, "blue", self.d), Skill.High))
        # v0.41.11: every AI flight goes home on bingo fuel; v0.41.16: your own flight too (it applies to your AI wingmen: in the v0.41.14 run they
        # queued at the tanker until they flamed out)
        g.points[0].tasks.append(task.OptRTBOnBingoFuel(True))
        if not f.tag and f.role in (Role.SEAD, Role.STRIKE, Role.CAS) and f.is_player and not o.player_is_ai:      # where this package's shooters launch: the TARCAP / escort cover zone (AI flights: _launch_points, before the loop)
            lp_ = next((w for w in wps if w.action in ("SEAD", "JSOW")), None) or next((w for w in wps if w.name == "IP"), None)
            if lp_ is not None:
                self._launch_pts.setdefault(package.id, []).append((lp_.x, lp_.y))
        return names, run_t0

    def _engage_tasks(self, package, f, g, wps, stw, hold_end, cap_zone, stop, tot_s, geom, base):
        """How the flight fights: the engage circles, hold and homeward fight, ROE and range options. One method for each kind of flight below
        (S150, XO 2026-12-07: split so each kind reads on its own)."""
        o = self.o
        ai_flown = not f.is_player or o.player_is_ai
        if f.tag:
            self._engage_support_cap(package, f, g, wps, cap_zone, stop)
        elif stw is not None and ai_flown:
            self._engage_station(package, f, g, wps, stw, hold_end, geom, base)
        elif stw is None and self._escort_lead(package, f) is not None:
            self._engage_close_escort(package, g, wps, base)
        elif ai_flown and f.role in (Role.TARCAP, Role.ESCORT, Role.SWEEP, Role.SEAD):
            self._engage_cover_flight(package, f, g, wps, tot_s)
        elif self._raid_cap(package, f):
            self._engage_raid_scramble(package, f, g, wps, stop)

    def _engage_support_cap(self, package, f, g, wps, cap_zone, stop):
        """A support CAP (base / carrier BARCAP, fleet alert, HVAACAP, the tanker's guard): fights inside its circle, snipes, commits on a leash."""
        # the circle is held round the CAP's first point for the guards of a base or the fleet
        hold_point = None
        if len(wps) > 1 and f.tag in ("BASE_BARCAP", "CARRIER_BARCAP", "FLEET_ALERT"):
            hold_point = (wps[1].x, wps[1].y)
        czone_ = self._clear_zone(cap_zone, package, hold=hold_point)
        self._limit_engage(g, self.o.friendly_cap_engage_nm, None, czone_)
        # v0.41.14: support CAP snipes (maximum range: the bandits turn defensive before they reach what it guards) and goes home when its
        # air-to-air missiles are gone (the SAMs and the boat's SM-2s cover what it guards)
        g.points[0].tasks.append(task.OptAAMissileAttackRange(task.OptAAMissileAttackRange.Values.MaxRange))
        # v0.41.26: the tanker CAP was timid in the XO's Nalchik run. Radar searching all the time, so it shoots first at maximum range
        # at anything coming at the tanker; the circle round the tanker (TKR_HVAACAP_ZONE_NM) keeps it with the tanker.
        # v0.41.35: NO explicit weapons free any more. Weapons free = "engage any enemy group in contact" (ME docs), which overrides the
        # circle: in all three of XO's runs of 2026-10-16/17 the tanker CAP (the only support CAP with it) ran 50-78 nm out into the
        # Sukhumi S-300, and the v0.41.34 pull-back could not stop it (the option outlives a new route). Default ROE, like the others.
        # S177: every support CAP searches with its radar all the time (before only the tanker CAP did), so a pair sees a bandit beside it
        # without waiting for a datalink or being fired on
        g.points[0].tasks.append(task.OptRadarUsing(task.OptRadarUsing.Values.UseForContinuousSearch))
        rtbt_ = task.OptRTBOnOutOfAmmo()
        rtbt_.params["action"]["params"]["value"] = AAM_WEAPONS
        g.points[0].tasks.append(rtbt_)
        # S160: the support CAPs commit too; a tanker / AWACS guard only HVAACAP_REACH_NM and on a leash round its station
        commit_end_ = COMMIT_ALL_MISSION_S
        if stop:
            commit_end_ = stop
        station_ = None
        for w_ in wps:
            if w_.name == "CAP1":
                station_ = (w_.x, w_.y)
                break
        # S176a: the race-track's far end, so the leash is round the whole track the patrol flies
        track_end = None
        for w_ in wps:
            if w_.name == "CAP2":
                track_end = (w_.x, w_.y)
                break
        if f.tag == "TKR_HVAACAP" and getattr(self, "_late_tanker_flag", None) and getattr(f, "relief", None) is None:
            # S193 PR 3: the tanker's guard launches with the late tanker (same flag). LATETANKER: only the first pair; its standby waits for the hook's own flag, its reliefs
            # for their time and the tanker's flag together (`_make_group`)
            self._late_flag(g, self._late_tanker_flag)
        if f.tag in ("HVAACAP", "TKR_HVAACAP"):
            # S235: the AWACS sends this guard at fighters closing on what it guards (the AWACS for an HVAACAP, the tanker for a TKR_HVAACAP)
            guarded_kind = "awacs"
            if f.tag == "TKR_HVAACAP":
                guarded_kind = "tanker"
            self._commit_register("blue", g, blue_commit.HVAACAP_REACH_NM, 0, commit_end_, station_, blue_commit.HVAACAP_LEASH_NM, track_end, guarded_kind)
        else:
            # S160c: a base / carrier BARCAP guard is on a leash round its station too, so it does not fight out of its SAM and SM-2 cover
            barcap_leash_nm = blue_commit.BARCAP_LEASH_BASE_NM
            if f.tag in ("CARRIER_BARCAP", "FLEET_ALERT"):
                barcap_leash_nm = blue_commit.BARCAP_LEASH_FLEET_NM
            barcap_reach_nm = min(cover_reach_nm(f.aircraft), blue_commit.BARCAP_REACH_NM)
            self._commit_register("blue", g, barcap_reach_nm, 0, commit_end_, station_, barcap_leash_nm, track_end)

    def _engage_station(self, package, f, g, wps, stw, hold_end, geom, base):
        """An AI sweep, TARCAP or station escort: no chasing. It fights inside a circle round its station or round the package, holds until the
        package is done, fights on the way in from PUSH and on the way home, snipes at maximum range."""
        # S259: the circles are round the REAL station: CAP2 of a hot-leg-first race-track, else the orbit point itself
        stn_ = stw
        for w_ in wps:
            if w_.station:
                stn_ = w_
        if stw.action == "SWEEP" or not self._launch_pts.get(package.id):
            zone_ = self._sweep_circle(package, f, stw, stn_, base)
            cover_lo_ = False
        else:
            zone_ = self._package_cover_circle(package, f, stw, stn_)
            cover_lo_ = True            # v0.41.42 (XO): the circle takes in the shooters first; only an SA-10 keeps it out (an SA-11 / SA-6 no longer pushes it off the launch points)
        zct_ = self._limit_engage(g, 0, hold_end, self._clear_zone(zone_, package, long_only=cover_lo_))
        if stw.action in ("SWEEP", "ESCORT") and hold_end is not None and stw.eta_s - ENGAGE_LEAD_S > 0 and hasattr(zct_, "start_after_time"):
            zct_.start_after_time(int(stw.eta_s - ENGAGE_LEAD_S))      # v0.41.314 (XO 2026-11-06 run: the sweep's engage zone was live from takeoff, it ran down the Su-27s at 880 kt, 250 km out, hit bingo, went home 14 min before the TOT)
        hold_ = None
        if hold_end is not None:
            # how long after the TOT the cover stays, by its job
            after_tot_s = ESCORT_AFTER_TOT_S
            if stw.action == "SWEEP":
                after_tot_s = SWEEP_AFTER_TOT_S
            elif stw.action == "TARCAP":
                after_tot_s = TARCAP_AFTER_TOT_S
            hold_ = {"cts": [zct_], "starts": [], "tgt": (geom.tx, geom.ty), "end": int(hold_end), "eta": int(stw.eta_s), "you": bool(f.is_player), "flight": id(f),
                     "gate_s": self._gate_slack_s(package),     # v0.41.315: the strikers may sit at a gate this long before TOT; the cover stays for it
                     "first": stw.action == "SWEEP",           # v0.41.13: a sweep holds until the FIRST package it covers is over the target
                     "after": after_tot_s}
            self._holds.append(hold_)
            self._transit_fight(package, f, g, wps, stw, base, hold_end, hold_)
            self._homeward_fight(package, g, stn_, base, hold_end, hold_)
        rtb_a = task.OptRTBOnOutOfAmmo()
        rtb_a.params["action"]["params"]["value"] = AAM_WEAPONS
        if stw.action != "SWEEP":    # (a sweep gets it below): out of air-to-air missiles, the homeward fight is over
            g.points[0].tasks.append(rtb_a)
        # snipe: fire at maximum range, radar searching all the time (red's warning receivers light up and it turns away early). AI
        # launch behaviour still varies by type in DCS (forum reports), so the shot log is the check.
        # v0.41.10: on the way out, closer shots (halfway between max range and the no-escape zone): fewer, surer missiles, kept for the
        # station. Maximum range from the station on (set at that waypoint below). Out of fuel: home (v0.41.8 run: Venom 9-4 flamed out).
        # S156 (XO 2026-11-22, test T1fix2 Syria: Su-27s opened with R-27ERs at 40 km and the F-15Cs held their shots): maximum range from the start, no longer
        # "half way to the no-escape zone" until the station
        g.points[0].tasks.append(task.OptAAMissileAttackRange(task.OptAAMissileAttackRange.Values.MaxRange))
        self._snipe_at[id(g)] = stw
        g.points[0].tasks.append(task.OptRadarUsing(task.OptRadarUsing.Values.UseForContinuousSearch))
        if stw.action == "SWEEP":    # a sweep goes home once its air-to-air missiles are gone
            rtb_ = task.OptRTBOnOutOfAmmo()
            rtb_.params["action"]["params"]["value"] = AAM_WEAPONS
            g.points[0].tasks.append(rtb_)

    def _sweep_circle(self, package, f, stw, stn_, base):
        """The engage circle (x, y, nm) of a sweep, or of a cover flight with no launch points to cover: round its station, clear of SAMs."""
        st = self.state
        back_ = bearing(stn_.x, stn_.y, base.x, base.y)
        # v0.41.10: a sweep engages within 25 nm whatever it flies (the v0.41.8 F-16 sweep, 15 nm, never fired while MiGs went past it)
        radius_nm = cover_reach_nm(f.aircraft)      # S157
        if stw.action == "SWEEP":
            radius_nm = max(COVER_REACH_NM[True], cover_reach_nm(f.aircraft))
        if stw.action == "SWEEP":
            # v0.41.14: the circle stops short of every live SA-10's reach (31 nm measured): the v0.41.13 sweep chased a MiG to 10 nm of
            # the Sukhumi SA-10 and lost Venom 9-2. Let red come out to it.
            d10_ = 999.0 - SA10_REACH_NM
            for a in st.assets.values():
                if a.variant in tm.UMBRELLA_VARIANTS and not a.destroyed and a.health > 0.25:
                    room_nm = dist(stn_.x, stn_.y, a.x, a.y) / NM - samtier.get(a.variant, "fighter_nm")
                    if room_nm < d10_:
                        d10_ = room_nm
            radius_nm = max(8.0, min(radius_nm, d10_))
        # v0.41.23: moved, not only shrunk: the circle's centre may shift (toward home or to either side) to keep its full size clear of
        # SAMs, as long as it still takes in the station
        # v0.41.33: a sweep's circle also takes in the red station it was sent after (sweep.station_for puts it REACH_NM away), as far
        # as that stays clear of SAMs (its own station first)
        vs_ = None
        if stw.action == "SWEEP":
            vs_ = package.extra.get("sweep_vs")
        cpts_ = [(stn_.x, stn_.y)]
        c0_ = (stn_.x, stn_.y)
        if vs_:
            cpts_.append((vs_["x"], vs_["y"]))
            c0_ = ((stn_.x + vs_["x"]) / 2, (stn_.y + vs_["y"]) / 2)
        return self._cover_circle(cpts_, c0_, package, radius_nm, back_)

    def _package_cover_circle(self, package, f, stw, stn_):
        """The engage circle (x, y, nm) of a TARCAP or station escort that covers the package: round its launch points (or, on a strike or CAS, what
        it protects) and its own station, reaching toward red and toward the nearest BARCAP, clear of the SAMs it is not sent against."""
        lp_ = self._launch_pts[package.id]
        cx_ = sum(p_[0] for p_ in lp_) / len(lp_)
        cy_ = sum(p_[1] for p_ in lp_) / len(lp_)
        # v0.41.23: the TARCAP's circle covers the package's launch points and its own station, at COVER_ZONE_NM at least, placed where
        # that circle is clear of every SAM the package is not sent against (v0.41.22 only shrank it: 44% trimmed, 9% down to 8 nm)
        # v0.41.120 (XO 2026-10-23 run: red's pairs held 24 nm from the F-14 station, outside its 15 nm circle, and nobody fired): the circle also tries to
        # reach TARCAP_FWD_NM past the station toward red's nearest patrol station or fighter base (last in the list: the launch points and the station
        # come first, and the circle is never bigger than TARCAP_COVER_MAX_NM)
        fpts_ = []
        thr_ = None
        if stw.action == "TARCAP":
            thr_ = self._red_approach(stn_.x, stn_.y)
        fwd_nm_ = TARCAP_FWD_NM
        if package.objective.type == ObjectiveType.CAS:
            fwd_nm_ = TARCAP_FWD_CAS_NM
        elif package.objective.type == ObjectiveType.STRIKE:
            fwd_nm_ = TARCAP_FWD_STRIKE_NM
        if thr_ is not None and dist(stn_.x, stn_.y, *thr_) > fwd_nm_ * NM:
            fpts_ = [offset(stn_.x, stn_.y, bearing(stn_.x, stn_.y, *thr_), fwd_nm_ * NM)]
        # v0.41.138 (XO 2026-10-27, engagement circles): the circle meets the nearest BARCAP circle (a point just inside its edge, listed after the
        # station and before the forward point, so the shooters and the station come first and the reach toward red is what gives way). A TARCAP
        # is wanted at the sweep size for its type (25 nm long-range shooters, 15 nm the rest); the launch points still make it bigger.
        bpts_ = []
        want_ = cover_reach_nm(f.aircraft)       # S157: an escort's circle too (was COVER_ZONE_NM 20)
        if stw.action == "TARCAP":
            want_ = cover_reach_nm(f.aircraft)      # S45: the Tomcat's circle is the Phoenix's reach; S157: COVER_REACH_NM
            pkg_zone_ = package.objective.type in (ObjectiveType.CAS, ObjectiveType.STRIKE)      # v0.41.185: protects the package, does not hunt
            # S137: a strike / CAS TARCAP is no longer capped at TARCAP_PKG_ZONE_NM: its circle is tethered round what it protects instead
            bz_ = []
            if not pkg_zone_:
                for z_ in getattr(self, "_barcap_zones", []):
                    if dist(stn_.x, stn_.y, z_[0], z_[1]) / NM > z_[2] - TARCAP_BARCAP_OVERLAP_NM:
                        bz_.append(z_)
            if bz_:
                bx_, by_, br_ = None, None, None
                barcap_zone_best_nm = None
                for barcap_zone in bz_:
                    barcap_zone_nm = dist(stn_.x, stn_.y, barcap_zone[0], barcap_zone[1]) / NM - barcap_zone[2]
                    if barcap_zone_best_nm is None or barcap_zone_nm < barcap_zone_best_nm:
                        bx_, by_, br_ = barcap_zone
                        barcap_zone_best_nm = barcap_zone_nm
                bpts_ = [offset(bx_, by_, bearing(bx_, by_, stn_.x, stn_.y), max(0.0, br_ - TARCAP_BARCAP_OVERLAP_NM) * NM)]
        # S137 (tethered aggression): round what the package protects (the strikers' IP, TGT and egress), full reach, then the station
        pp_ = self._protect_pts.get(package.id) or []
        if pp_ and package.objective.type in (ObjectiveType.CAS, ObjectiveType.STRIKE):
            cx_ = sum(p_[0] for p_ in pp_) / len(pp_)
            cy_ = sum(p_[1] for p_ in pp_) / len(pp_)
            cpts_ = list(pp_) + [(stn_.x, stn_.y)] + bpts_ + fpts_
        else:
            cpts_ = list(lp_) + [(stn_.x, stn_.y)] + bpts_ + fpts_
        return self._cover_circle(cpts_, (cx_, cy_), package, want_, bearing(cx_, cy_, stn_.x, stn_.y),
                                  long_only=True, max_nm=TARCAP_COVER_MAX_NM)

    def _transit_fight(self, package, f, g, wps, stw, base, hold_end, hold_):
        """S156 (XO 2026-11-22): fight on the way in too. Circles along the route from PUSH to the station, live from PUSH until the hold ends
        (the hold's later extensions move their stop too). Before this the flight only engaged round the package and was shot from outside it."""
        reach_ = cover_reach_nm(f.aircraft)
        push_eta_ = 0
        for w_ in wps:
            if w_.name == "PUSH":
                push_eta_ = int(w_.eta_s)
                break
        transit_ = self._transit_circles(package, wps, stw, base, reach_)
        self._commit_register("blue", g, reach_, push_eta_, hold_)      # S158: the commit window ends with the (extended) hold
        self.__dict__.setdefault("_transit_info", {})[g.name] = transit_          # probe only
        for k_, (tx_, ty_, tr_) in enumerate(transit_):
            tw_ = task.ControlledTask(task.EngageTargetsInZone(mapping.Vector2(tx_, ty_), int(tr_ * NM), [task.Targets.All.Air]))
            if push_eta_ > 0:
                tw_.start_after_time(push_eta_)
            tw_.stop_after_time(int(hold_end))
            g.points[0].tasks.insert(1 + k_, tw_)
            hold_["cts"].append(tw_)

    def _homeward_fight(self, package, g, stn_, base, hold_end, hold_):
        """v0.41.5: on the way home the flight still fights what comes within HOMEWARD_ENGAGE_NM of it. In the v0.41.4 run a lone MiG-29 chased
        Springfield (F-14s, 5 of about 40 missiles fired) home after the hold ended and fired four R-27s while they only defended.
        v0.41.15: a fixed circle over the way home (station to home field), not one that moves with the jet: the v0.41.14 run, flights
        chasing a MiG north under the moving 20 nm circle ended up over Gudauta and Sochi."""
        hcx_ = (stn_.x + base.x) / 2
        hcy_ = (stn_.y + base.y) / 2
        hr_ = dist(stn_.x, stn_.y, base.x, base.y) / 2 + HOMEWARD_ENGAGE_NM * NM
        circles_ = [(hcx_, hcy_, hr_ / NM)]
        if self._room(hcx_, hcy_, package) < hr_ / NM - 0.5:
            # v0.41.23: one big circle would reach a SAM (v0.41.22 cut 136 of 320 short, 60 down to 20 nm): up to three smaller circles
            # along the way home instead, each HOMEWARD_ENGAGE_NM where it can be, each clear of SAMs (moved toward home if need be)
            leg_nm_ = dist(stn_.x, stn_.y, base.x, base.y) / NM
            n_ = max(2, min(3, math.ceil(leg_nm_ / (2 * HOMEWARD_ENGAGE_NM)) + 1))
            hb_ = bearing(stn_.x, stn_.y, base.x, base.y)
            circles_ = []
            for k_ in range(n_):
                px_, py_ = offset(stn_.x, stn_.y, hb_, leg_nm_ * k_ / (n_ - 1) * NM)
                circles_.append(self._cover_circle([(px_, py_)], (px_, py_), package, HOMEWARD_ENGAGE_NM, hb_))
        for k_, (cx2_, cy2_, cr_) in enumerate(circles_):
            hw_ = task.ControlledTask(task.EngageTargetsInZone(mapping.Vector2(cx2_, cy2_), int(cr_ * NM), [task.Targets.All.Air]))
            hw_.start_after_time(int(hold_end))
            g.points[0].tasks.insert(1 + k_, hw_)
            if hold_ is not None:
                hold_["starts"].append(hw_)

    def _engage_close_escort(self, package, g, wps, base):
        """S138a: the escort flies with its lead striker (the Escort task is attached once the striker's group exists, _resolve_escorts): no circles, no hold.
        Over the way home from the strikers' egress point it fights what comes within HOMEWARD_ENGAGE_NM, like the station escort; out of air-to-air missiles it goes home."""
        ew_ = None
        for w in wps:
            if w.name == "EGR":
                ew_ = w
                break
        if ew_ is not None:
            hb_ = bearing(ew_.x, ew_.y, base.x, base.y)
            hx_, hy_, hr_ = self._cover_circle([(ew_.x, ew_.y), (base.x, base.y)], ((ew_.x + base.x) / 2, (ew_.y + base.y) / 2), package,
                                               dist(ew_.x, ew_.y, base.x, base.y) / 2 / NM + HOMEWARD_ENGAGE_NM, hb_)
            hw_ = task.ControlledTask(task.EngageTargetsInZone(mapping.Vector2(hx_, hy_), int(hr_ * NM), [task.Targets.All.Air]))
            hw_.start_after_time(int(ew_.eta_s))
            g.points[0].tasks.insert(1, hw_)
        rtb_a = task.OptRTBOnOutOfAmmo()
        rtb_a.params["action"]["params"]["value"] = AAM_WEAPONS
        g.points[0].tasks.append(rtb_a)
        g.points[0].tasks.append(task.OptAAMissileAttackRange(task.OptAAMissileAttackRange.Values.HalfWayRMaxNoEsc))
        g.points[0].tasks.append(task.OptRadarUsing(task.OptRadarUsing.Values.UseForContinuousSearch))

    def _engage_cover_flight(self, package, f, g, wps, tot_s):
        """An AI TARCAP, escort, sweep or SEAD flight with no station: the settings' leash round its hold / SEAD point and time limit; it commits
        unless it is a SEAD flight."""
        m_ = self.o.fighter_engage_minutes
        zone = None
        if self.o.fighter_engage_nm > 0:                        # a leash: engage only what is inside a circle around the hold / SEAD point (DCS's distance limit moves with the aircraft)
            zw = None
            for w in wps:
                if w.orbit:
                    zw = w
                    break
            if zw is None:
                for w in wps:
                    if w.action == "SEAD":
                        zw = w
                        break
            if zw is None:
                zw = objective_wp(wps)
            if zw is not None:
                zone_nm = self.o.fighter_engage_nm
                if zw.orbit or f.role == Role.SEAD:
                    zone_nm = min(self.o.fighter_engage_nm, SEAD_ENGAGE_NM)
                zone = (zw.x, zw.y, zone_nm)
        # a SEAD flight has no distance limit; the time limit runs from the TOT when the settings give one
        engage_nm = self.o.fighter_engage_nm
        if f.role == Role.SEAD:
            engage_nm = 0
        engage_until = None
        if m_ > 0 and tot_s is not None:
            engage_until = tot_s + m_ * 60
        self._limit_engage(g, engage_nm, engage_until, self._clear_zone(zone, package, fighters=f.role != Role.SEAD))
        if f.role != Role.SEAD:                                 # S160: a cover flight without a station commits too
            commit_end_ = COMMIT_ALL_MISSION_S
            if m_ > 0 and tot_s is not None:
                commit_end_ = tot_s + m_ * 60
            self._commit_register("blue", g, cover_reach_nm(f.aircraft), 0, commit_end_)

    def _engage_raid_scramble(self, package, f, g, wps, stop):
        """v0.41.28: a raid scramble follows the TARCAP rules. It engages only inside a circle that takes in its station and the place the
        raid is going (25 nm round the long-range shooters, 15 for the rest, larger when it must reach both), moved / trimmed clear of red
        SAMs. No chasing (the XO's Kobuleti run: Eagles went to dogfight range and lost to Fulcrums). Max-range shots, radar on,
        home once its air-to-air missiles are gone."""
        st = self.state
        cw_ = None
        for w in wps:
            if w.action == "CAPORBIT":
                cw_ = w
                break
        if cw_ is not None:
            cb_ = st.bases[package.objective.target_id]
            dx_, dy_ = package.extra.get("dest") or (cb_.x, cb_.y)
            lp_ = self._raid_launch(package, (cw_.x, cw_.y))             # v0.41.248: a fleet raid fires from its launch point: the leash takes it in
            if lp_ is not None:
                dx_, dy_ = lp_
                ipz_ = ((getattr(self, "_rsp", {}).get(package.id) or {}).get("ip") or {}).get("ip")
                if ipz_ is not None:                                         # v0.41.265: the circle that opens at the dash is round the intercept point, where the dash ends
                    dx_, dy_ = ipz_
            zone_ = self._cover_circle([(cw_.x, cw_.y), (dx_, dy_)], ((cw_.x + dx_) / 2, (cw_.y + dy_) / 2), package,
                                       A2A_ZONE_NM[f.aircraft in LONG_RANGE_A2A], bearing(cw_.x, cw_.y, dx_, dy_))
            dash_ = None
            if lp_ is not None:
                dash_ = getattr(self, "_rsp", {}).get(package.id) or None
            if dash_ is not None:
                # v0.41.256 (XO 2026-11-03: the Tomcats were killed by the SAMs and the missiles got through; "the gating perfect"): until the SEAD's verdict the
                # interceptors fight only inside a SAM-clear circle round their leashed station, where the Kh-22s come to them. The DASH flag (the site's tracking
                # radars dead, or the wait after the HARMs, see `_raid_sead_prep`) then swaps it for the full circle out to the launch point: they cross, as fast as they can.
                if RAID_F14_HOLD:
                    hw_ = cw_                                          # an F-14's hold is its own point (`_raid_f14_shape`)
                    for w in wps:
                        if w.action == "HOLD":
                            hw_ = w
                            break
                    hold_ = self._clear_zone((hw_.x, hw_.y, A2A_ZONE_NM[f.aircraft in LONG_RANGE_A2A]), package)
                    et_ = self._limit_engage(g, 0, stop, hold_)
                    if et_ is None:
                        et_ = task.ControlledTask(task.EngageTargetsInZone(mapping.Vector2(hold_[0], hold_[1]), int(hold_[2] * 1852), [task.Targets.All.Air]))
                        g.points[0].tasks.insert(0, et_)
                    if isinstance(et_, task.ControlledTask):
                        et_.stop_if_user_flag(dash_["flag"], True)
                dash_t = task.ControlledTask(task.EngageTargetsInZone(mapping.Vector2(zone_[0], zone_[1]), int(zone_[2] * 1852), [task.Targets.All.Air]))
                if RAID_F14_HOLD:
                    dash_t.start_if_user_flag(dash_["flag"], True)                     # (v0.41.276: with no hold the full circle, SAM-clear, is on from the start)
                if stop is not None:
                    dash_t.stop_after_time(max(60, int(stop)))
                dash_position = 0
                if RAID_F14_HOLD:
                    dash_position = 1
                g.points[0].tasks.insert(dash_position, dash_t)
            else:
                self._limit_engage(g, 0, stop, self._clear_zone(zone_, package))
        g.points[0].tasks.append(task.OptAAMissileAttackRange(task.OptAAMissileAttackRange.Values.MaxRange))
        g.points[0].tasks.append(task.OptRadarUsing(task.OptRadarUsing.Values.UseForContinuousSearch))
        rtbr_ = task.OptRTBOnOutOfAmmo()
        rtbr_.params["action"]["params"]["value"] = AAM_WEAPONS
        g.points[0].tasks.append(rtbr_)
        commit_end_ = COMMIT_ALL_MISSION_S
        if stop:
            commit_end_ = stop
        self._commit_register("blue", g, cover_reach_nm(f.aircraft), 0, commit_end_)      # S160: raid / fleet interceptors commit too

    def _crew_setup(self, f, spec, g, names, plan, manifest, despawn, past_push):
        """Your own seat and radio presets, or an AI flight's frequency, despawn on landing and fuel."""
        o = self.o
        if f.is_player:
            u0 = g.units[0]
            if not o.player_is_ai:                              # test mode: the slot stays an AI aircraft, so nothing has to be changed in the editor
                u0.set_client() if o.player_is_client else u0.set_player()
            # A10COMM2: the A-10C keys hold COMM1 on mission radio 2 (ARC-164) and COMM2 on radio 1 (ARC-210)
            layout = layout_for(f.aircraft, o.layout)
            if spec.fc3:
                pass                                           # FC3 radios have no presets or channels: frequencies are on the kneeboard
            elif not (hasattr(spec.dcs_type, "panel_radio") and spec.dcs_type.panel_radio and apply_player_presets(u0, plan, layout)):
                self.warns.append(f"{spec.display}: COMM1 presets can't be set automatically; set them from the kneeboard comms page.")
            try:
                g.set_frequency(plan.freq("FLIGHT"), radio_id=layout.comm2_radio_id)
            except Exception:
                g.set_frequency(plan.freq("FLIGHT"))
            manifest.player_unit = u0.name
            if o.ai_unlimited_fuel and len(g.units) > 1 and not o.player_is_ai:
                g.points[0].tasks.append(task.SetUnlimitedFuelCommand(not past_push))      # S266: your AI wingmen, unlimited until the push (as the AI flights)
            if self._wingab_flight(f, g):
                g.points[0].tasks.append(task.OptRestrictAfterburner(False))      # WINGAB: the burner is free for the takeoff roll; the mission script restricts it once the wingmen are airborne
            g.points[0].ETA = 0; g.points[0].ETA_locked = True       # takeoff pinned at mission start. If it is unlocked while PUSH / the target are locked, DCS back-computes a start time from them and holds the player ("Flight is delayed to start"). The kneeboard still shows the buffered takeoff time.
        else:
            g.set_frequency(next((e.mhz for e in plan.package_flights if e.callsign == f.callsign), plan.others_mhz))
            if o.ai_despawn_on_land:
                despawn.extend(names)
            if o.ai_unlimited_fuel:
                g.points[0].tasks.append(task.SetUnlimitedFuelCommand(not past_push))      # already past its PUSH point: the combat leg burns real fuel

    def _wingab_flight(self, f, g) -> bool:
        """WINGAB: your own flight with AI wingmen (a person flies the lead; not the all-AI test)."""
        return bool(WINGAB_ON and f.is_player and not self.o.player_is_ai and len(g.units) > 1)

    def _wingab_points(self, f, g, route):
        """WINGAB: where your AI wingmen's afterburner restriction comes off (the IP, else CAP1) and back on (the first EGR after it).
        -> {"off_wpt", "on_wpt", "off_task", "on_task"} (the tasks are filled in as the waypoints are made), or None: not your flight with
        wingmen, or a route with neither an IP nor a CAP1 (then nothing is restricted at all)."""
        if not self._wingab_flight(f, g):
            return None
        off_index = None
        for index, w in enumerate(route):
            if off_index is None and w.name == "IP":
                off_index = index
        if off_index is None:
            for index, w in enumerate(route):
                if off_index is None and w.name == "CAP1":
                    off_index = index
        if off_index is None or route[off_index].eta_s is None:
            return None
        on_wpt = None
        for w in route[off_index + 1:]:
            if on_wpt is None and w.name == "EGR":
                on_wpt = w
        info = {"off_wpt": route[off_index], "on_wpt": on_wpt, "off_task": None, "on_task": None}
        self._wingab[g.name] = info
        return info

    def _add_wingab(self, g):
        """WINGAB: the mission script that restricts your AI wingmen's afterburner once they are all airborne (`wingab_lua`). Run after the plain F-14B's
        waypoint scheme: a switch whose waypoint it dropped (the IP, an escort's CAP1, a BARCAP's EGR) is done by the script at that point's planned time."""
        info = self._wingab.get(g.name)
        if info is None:
            return
        kept = set()
        for point in g.points:
            for point_task in point.tasks:
                kept.add(id(point_task))
        off_s = None
        if info["off_task"] is None or id(info["off_task"]) not in kept:
            off_s = info["off_wpt"].eta_s
        on_s = None
        if info["on_wpt"] is not None and info["on_wpt"].eta_s is not None:
            if info["on_task"] is None or id(info["on_task"]) not in kept:
                on_s = info["on_wpt"].eta_s
        wing_names = []
        for unit in g.units[1:]:
            wing_names.append(unit.name)
        script = wingab_lua(g.name, wing_names, info["off_wpt"].eta_s, off_s, on_s)
        rule = triggers.TriggerOnce(comment="SQE WINGAB " + g.name)
        rule.add_condition(condition.TimeAfter(2))
        rule.add_action(action.DoScript(String(script)))
        self.m.triggerrules.triggers.append(rule)

    def _add_wing_calls(self, f, g):
        """WINGRANGE, WINGBRACKET: the F10 menu that tells your AI wingmen when to shoot and sends them out to the side (`wing_calls`). Only your own flight, with wingmen, in a jet with radar missiles."""
        if not f.is_player or self.o.player_is_ai or len(g.units) < 2 or f.aircraft not in WINGCALL_JETS:
            return
        # "Shoot Normal" goes back to what the mission gave the flight (a raid scramble or close escort has a setting of its own)
        normal = wing_calls.DCS_DEFAULT
        for point_task in g.points[0].tasks:
            if isinstance(point_task, task.OptAAMissileAttackRange):
                normal = point_task.params["action"]["params"]["value"]
        wing_names = []
        for unit in g.units[1:]:
            wing_names.append(unit.name)
        # a bracket or rejoin replaces the wingman's whole task: never on a flight that attacks the ground, he could lose his attack order
        attacks_ground = f.role in A2G_ROLES or getattr(f, "kit", "") == "JSOW"
        script = wing_calls.mission_script(g.id, g.units[0].name, wing_names, normal, moves=not attacks_ground)
        rule = triggers.TriggerOnce(comment="SQE WINGCALLS " + g.name)
        rule.add_condition(condition.TimeAfter(2))
        rule.add_action(action.DoScript(String(script)))
        self.m.triggerrules.triggers.append(rule)

    def _announce(self, package, f, g, names, wps, push_s, manifest):
        """Record the flight in the manifest and queue the radio calls (on station / pushing / egressing)."""
        manifest.add("friendly", f.id, names, squadron=f.squadron_id, callsign=f.callsign, player=f.is_player)
        self.flight_groups.append((f, g))
        # who speaks: every AI aircraft (your own wingmen included, never you) is announced by callsign; extra packages carry a package prefix
        pfx = "" if package.id == self._anchor_id else f"P{package.number} "
        for i, un in enumerate(names):
            if not (f.is_player and i == 0):
                self._ulabels[un] = pfx + un.upper()
        lab = pfx + f.callsign.upper()
        if not f.is_player:
            if f.tag:
                self._fcalls.append((60.0, f"{lab}: on station."))
            else:
                self._pkg_who.setdefault(package.id, lab)
                cap = next((w.eta_s for w in wps if w.action == "CAPORBIT"), None)
                egr = next((w.eta_s for w in wps if w.name == "EGR"), None)
                if cap is not None:
                    if cap > 10:
                        self._fcalls.append((float(cap), f"{lab}: on station."))
                else:
                    if push_s > 10:
                        self._fcalls.append((float(push_s), f"{lab}: pushing."))
                    if egr is not None and egr > 10:
                        self._fcalls.append((float(egr), f"{lab}: off target, egressing."))

    def _roe_defaults(self, package, f, g):
        """Rules of engagement for ground-attack and SEAD jets (restricted, return fire, out-of-ammo return). -> (armor, ai_sead, ai_a2g)."""
        o = self.o
        armor = self.groups_by_asset.get(package.objective.target_id)
        ai_sead = (f.role == Role.SEAD or getattr(f, "kit", "") in JSOW_FLIGHT_KITS) and not f.tag and (not f.is_player or o.player_is_ai)
        if ai_sead:         # a SEAD (or JSOW) jet's job is the radar, not the fighters: v0.39.9 run, both Hornet SEAD flights chased MiGs into Tor and SA-11 range and died 150 s before their HARM point
            g.points[0].tasks.append(task.OptROE(task.OptROE.Values.ReturnFire))        # shoots back when shot at; weapons free again at the HARM point (below)
        # Every AI ground-attack flight (strike, DEAD, SEAD, JSOW, CAS) stays on its job: v0.39.23 run, strikers with nothing but guns left
        # turned on fresh MiGs and Su-27s and most of the coalition's air losses were these flights never leaving after their task.
        # On the way in: evade, never attack aircraft. After the attack (EGR): a jet with radar missiles shoots back at whoever shoots it,
        # a jet without them (the Hog) stays restricted and relies on the air cover. Out of air-to-ground weapons: home.
        ai_a2g = not f.tag and (not f.is_player or o.player_is_ai) and (f.role in A2G_ROLES or getattr(f, "kit", "") == "JSOW")
        if ai_a2g:
            g.points[0].tasks.append(task.OptRestrictAirToAirAttack(True))
            # LGBLASE: a laser-bomb jet must fly on until its bombs are down; its route takes it home
            drops_laser_bombs = f.role == Role.STRIKE and not getattr(f, "kit", "") and f.aircraft in LASER_BOMB_JETS
            if not drops_laser_bombs:
                rtb = task.OptRTBOnOutOfAmmo(); rtb.params["action"]["params"]["value"] = A2G_WEAPONS
                g.points[0].tasks.append(rtb)
            if not ai_sead:
                g.points[0].tasks.append(task.OptROE(task.OptROE.Values.ReturnFire))    # weapons free again at the attack point (below)
        return armor, ai_sead, ai_a2g

    def _attach_waypoints(self, package, f, g, wps, first, ai_a2g, ai_sead, run_t0, push_s, tot_s, stop, hold_end, stw, armor, special):
        """Add each route point to the group with its tasks: ETAs, ROE, ECM, fuel, orbits, bombs, JSOW, CAS, SEAD attacks."""
        o = self.o
        pt = self._pt
        # v0.41.322 (XO 2026-11-06: the AI F-16s with GBU-31 / CBU-103 crossed the target at 20,000 ft and never released): a waypoint's task only starts when the jet
        # reaches that waypoint, and the TGT waypoint IS the target, so the bomb task started with no run-in left. DCS forum threads on AI bombing runs (forum.dcs.world
        # topic 241006, 369730: "task on the IP, 25 to 30 nm out") put it on the approach point. So an AI striker's bomb task sits on the IP, aimed at the target.
        passive_ = bool(getattr(self, "_jam_flight", False) and f.role == Role.STRIKE and not getattr(f, "kit", "") and not f.tag)      # S134: strike flights with a jammer (not SEAD / CAS, not the stand-off kits)
        ip_tgt_ = None
        ca_ramp_ = package.objective.type == ObjectiveType.COUNTER_AIR and package.objective.aim not in ("SWEEP", "STANDOFF")      # v0.41.325
        if ai_a2g and f.role == Role.STRIKE and not f.tag and package.objective.aim != "STANDOFF":       # S27 (runs 13-01-59 and 13-11-32: the runway strikers turned 8 to 12 km short of TGT and dropped nothing): runway strikes take the IP rule too, BombingRunway starts on the IP
            ws_ = list(wps[first:])
            tg_i = next((k for k, w_ in enumerate(ws_) if w_.name == "TGT" and w_.action == "BOMB"), None)
            if tg_i is not None and tg_i >= 1 and ws_[tg_i - 1].name in ("IP", "LOW") and ws_[tg_i].eta_s is not None:
                ip_tgt_ = ws_[tg_i]
        # Stage C (2026-11-11, run 00-06-03): same fault for AI CAS: Hawg 1 passed 3 nm from its column and fired nothing, because AttackGroup / EngageTargetsInZone
        # on TGT start only overhead, with no run-in. Judgment (same shape as the strike fault above, not an ED statement): they sit on the IP, stop times still from the TGT ETA.
        ip_cas_ = None
        if ai_a2g and f.role == Role.CAS and not f.tag:
            ws_ = list(wps[first:])
            tg_i = next((k for k, w_ in enumerate(ws_) if w_.name == "TGT" and w_.action == "CAS"), None)
            if tg_i is not None and tg_i >= 1 and ws_[tg_i - 1].name in ("IP", "LOW") and ws_[tg_i].eta_s is not None:
                ip_cas_ = ws_[tg_i]
                ip_cas_ip_ = ws_[tg_i - 1]
        # S76 (XO 2026-11-13): a person's flight with a specific ground target (a STRIKE package: runway, depot / supply site, EWR) also gets the AI's attack task on its IP, for the AI wingmen
        # (whether DCS runs a waypoint task for the wingmen of a human lead is untested; the one-hit runway crater is the fallback). Not CAS, not DEAD / SEAD (their tasks hang on a launch point a
        # person's route does not have). The route itself is unchanged; the TGT point's own task below is added only when the IP got none.
        # STANDOFFWING: the SLAM stand-off strike too: its launch point is far short of the target, so a task on TGT was no launch at all.
        ip_hum_ = None
        if f.is_player and not o.player_is_ai and f.role == Role.STRIKE and not f.tag and package.objective.type == ObjectiveType.STRIKE:
            ws_ = list(wps[first:])
            tg_i = next((k for k, w_ in enumerate(ws_) if w_.name == "TGT" and w_.action == "BOMB"), None)
            if tg_i is not None and tg_i >= 1 and ws_[tg_i - 1].name in ("IP", "LOW") and ws_[tg_i].eta_s is not None:
                ip_hum_ = ws_[tg_i]
        # F14BWING (XO 2026-12-07, "Im ok pushing the order on push"): your plain F-14B keeps only three route points as waypoints and the IP is not one of them, so a task
        # on the IP left the group with it (`_f14ab_scheme`). Its wingmen's order goes on PUSH, which the jet keeps.
        order_point = "IP"
        if self._f14ab_player(f):
            for w_ in wps[first:]:
                if w_.name == "PUSH":
                    order_point = "PUSH"
        has_letters = False
        for w in wps:
            if w.name.startswith("TGT "):
                has_letters = True
        wingab_ = self._wingab_points(f, g, wps[first:])
        wingmen_tasked = False
        for w in wps[first:]:
            wp = g.add_waypoint(pt(w.x, w.y), w.alt_ft * FT, w.speed_kts * KPH, w.name)
            if w.rad:
                wp.alt_type = "RADIO"                                 # LOW tier: height above the ground
            if passive_ and w.name in ("PUSH", "EGR"):                # S134 (XO 2026-11-20): PUSH to EGR, jammers and countermeasures only, no break (DCS's default EvadeFire made the runway strikers dive away from the run-in); EvadeFire again at EGR. The option acts on the AI, so it only touches your AI wingmen
                wp.tasks.append(task.OptReactOnThreat(task.OptReactOnThreat.Values.PassiveDefense if w.name == "PUSH" else task.OptReactOnThreat.Values.EvadeFire))
            if f.is_player:
                if w.agl:
                    wp.alt, wp.alt_type = 0, "RADIO"                 # on the ground: sensors and weapons slave to the target
                self._set_eta(wp, w, wps)
                if w.name == "TGT" and has_letters:
                    wp.name = "TGT A"                                # TGTLETTERS: building A, the first of the lettered targets
                if special:
                    nm = special(w)
                    if nm:
                        wp.name = nm
                if not o.player_is_ai:                                       # all-AI test: the player's flight now gets the AI tasks below, like any AI flight
                    if ip_hum_ is not None and w.name == order_point:        # S76: the AI wingmen's attack task on the IP (`order_point`), stop times from the TGT ETA
                        kit_ = getattr(f, "kit", "")
                        wp.tasks.append(task.OptROE(task.OptROE.Values.OpenFire))
                        task_count_before = len(wp.tasks)
                        if kit_ == "SLAM":
                            # STANDOFFWING: no return-fire task after it: that would hold your wingmen's weapons for the rest of the flight
                            wp.tasks += self._slam_launch_tasks(package, ip_hum_, ip_hum_.eta_s + PERSON_WING_LATE_S)
                        elif kit_ in JSOW_FLIGHT_KITS:                       # the stand-off kits: the EWR strike's / the runway crater's JSOW / PEN tasks (a launch point is not needed for a Bombing task on a point)
                            self._jsow_tasks(wp, f, armor, package, ip_hum_.eta_s)
                        else:
                            wp.tasks += self._ai_bomb_tasks(package, f, ip_hum_, ip_hum_.eta_s + PERSON_WING_LATE_S)
                        wingmen_tasked = len(wp.tasks) > task_count_before
                    # those tasks are the wingmen's whole attack: one more Bombing All here sent them round again on building A
                    if w.action == "BOMB" and not wingmen_tasked:
                        wp.tasks += self._bomb_tasks(package, w)
                    # S266 (XO 2026-12-02: "the same unlimited fuel trick via WP to the player wing too when it's set"): your AI wingmen get the AI flights'
                    # fuel rule: real fuel from PUSH (or CAP1), unlimited again from EGR. Whether the command also touches your own jet is untested
                    if o.ai_unlimited_fuel and len(g.units) > 1 and w.name in ("PUSH", "CAP1"):
                        wp.tasks.insert(0, task.SetUnlimitedFuelCommand(False))
                    if o.ai_unlimited_fuel and len(g.units) > 1 and w.name == "EGR":
                        wp.tasks.insert(0, task.SetUnlimitedFuelCommand(True))
                    # WINGAB: your AI wingmen's afterburner is free from the IP (CAP1 on a route with no IP) to EGR, restricted again from EGR
                    if wingab_ is not None and w is wingab_["off_wpt"]:
                        burner_free = task.OptRestrictAfterburner(False)
                        wp.tasks.append(burner_free)
                        wingab_["off_task"] = burner_free
                    if wingab_ is not None and w is wingab_["on_wpt"]:
                        burner_restricted = task.OptRestrictAfterburner(True)
                        wp.tasks.append(burner_restricted)
                        wingab_["on_task"] = burner_restricted
                    continue
            if ai_a2g and w.name == "EGR":
                wp.tasks.append(task.OptROE(task.OptROE.Values.ReturnFire))                      # and no chasing on the way home either
                if f.aircraft in SHOOTS_BACK:
                    wp.tasks.append(task.OptRestrictAirToAirAttack(False))                       # self-defence only: return fire, at whoever shoots
            if ai_a2g and not ai_sead and w.action in ("BOMB", "CAS"):
                # S30 (XO run 2026-11-11 14-07-37: two of four SLAM-ERs went at radiating EWRs under Weapon Free): the SLAM point is Open Fire, designated target only (not flown)
                wp.tasks.append(task.OptROE(task.OptROE.Values.OpenFire))   # the ground target; aircraft stay off limits (restricted); v0.41.396: every AI strike attacks its designated point only (runs 17-09-47, 18-24-28: Weapon Free bombed depots and SAMs near the IP); S92: CAS too is Open Fire now (run 13-51-15), the larger CAS_ZONE_M circle does the finding
            if ip_tgt_ is not None and w.name == "IP":
                wp.tasks.append(task.OptROE(task.OptROE.Values.OpenFire))   # v0.41.322: the attack starts here, on the way in; v0.41.396: designated target only for every strike (XO: no hunting)
                wp.tasks += self._ai_bomb_tasks(package, f, ip_tgt_, ip_tgt_.eta_s + LATE_ATTACK_S)
            if ip_cas_ is not None and w is ip_cas_ip_:
                wp.tasks.append(task.OptROE(task.OptROE.Values.OpenFire))           # Stage C: the attack starts here, on the way in; S92: Open Fire, not Weapon Free
                self._cas_tasks(wp, ip_cas_, armor, tot_s, self._cas_floors.get(package.id, 0), self._cas_stock.get(package.id, True))
            if run_t0 is not None:
                if w is wps[first]:
                    wp.tasks.append(task.OptECMUsing(task.OptECMUsing.Values.NeverUse))          # jammers off until the attack leg
                if w.name == "PUSH":
                    # the ECM script models jamming itself (always on over the attack leg). Without it, DCS's own ECM: the AI switches it on only
                    # when a radar has locked it, which is close to the action. Burn-through is not modelled by DCS's AI choice; on the way in
                    # and out it stays off, so it never gives the formation away from afar.
                    wp.tasks.append(task.OptECMUsing(task.OptECMUsing.Values.AlwaysUse if o.ecm_script else task.OptECMUsing.Values.UseIfOnlyLockByRadar))
                elif w.name == "EGR":
                    wp.tasks.append(task.OptECMUsing(task.OptECMUsing.Values.NeverUse))
            if o.ai_unlimited_fuel and w.name in ("PUSH", "CAP1"):
                wp.tasks.insert(0, task.SetUnlimitedFuelCommand(False))          # the combat leg burns real fuel
            if o.ai_unlimited_fuel and w.name == "EGR":
                wp.tasks.insert(0, task.SetUnlimitedFuelCommand(True))           # and the trip home is free again
            if w.action == "HOLD":
                ct = task.ControlledTask(task.OrbitAction(int(w.alt_ft * FT), int(w.speed_kts * KPH), pattern=task.OrbitAction.OrbitPattern.Circle))
                ct.stop_after_time(int(hold_leave_s(wps, push_s)))
                if getattr(f, "gate_flag", None):
                    ct.stop_if_user_flag(f.gate_flag, True)          # v0.41.256: the raid interceptors' hold ends when the SEAD gate opens
                wp.tasks.append(ct)
            elif w.action == "CAPORBIT":
                ct = task.ControlledTask(task.OrbitAction(int(w.alt_ft * FT), int(w.speed_kts * KPH)))
                ct.stop_after_time(stop); wp.tasks.append(ct)
                if f.tag and getattr(f, "relief", None):
                    self._relief_ct[id(f)] = (ct, w.x, w.y)           # GUARDROT: the sortie before it waits for this one on station
                if f.tag and not getattr(f, "relief", None):
                    self._sup_cts.append(ct)
                    self._ct_flight[id(ct)] = f.callsign
                    bf_ = (self._relief_src.get(f.callsign) or {}).get("bf")
                    if bf_:
                        ct.stop_if_user_flag(bf_, True)              # v0.41.79: the hook sends a pair home when it loses a jet / is winchester / bingo
            elif w.orbit:                                                    # fighters held short of live SAM cover / on their station
                if self._snipe_at.get(id(g)) is w:                              # v0.41.10: on station: maximum-range shots (snipe) from here on
                    wp.tasks.append(task.OptAAMissileAttackRange(task.OptAAMissileAttackRange.Values.MaxRange))
                # v0.41.43: a Circle, not DCS's default Race-Track. A race-track runs from this point to the NEXT waypoint, which here is RTB:
                # 2026-10-20 tracks show Springfield 7 / Hornet 6 flying 57-60 nm from their station to RTB and back (the "north to south" orbit)
                # Phase 8: with CAP2 next, the default Race-Track runs station -> CAP2 and back (that is what it is for); without, the Circle stays
                k_ = next((i_ for i_, x_ in enumerate(wps) if x_ is w), None)
                race_ = k_ is not None and k_ + 1 < len(wps) and wps[k_ + 1].name == "CAP2"
                ct = task.ControlledTask(task.OrbitAction(int(w.alt_ft * FT), int(w.speed_kts * KPH)) if race_
                                         else task.OrbitAction(int(w.alt_ft * FT), int(w.speed_kts * KPH), pattern=task.OrbitAction.OrbitPattern.Circle))
                ct.stop_after_time(hold_end if (w is stw and hold_end is not None) else stop); wp.tasks.append(ct)
                if w is stw and self._holds and self._holds[-1]["end"] == hold_end and ct not in self._holds[-1]["cts"]:
                    self._holds[-1]["cts"].append(ct)
            elif w.action == "BOMB":
                # v0.41.16: the attack is only good until LATE_ATTACK_S after its TOT; later, the flight flies on to its egress and home (the
                # v0.41.14 run: the lead, alone after its wingmen flamed out, bombed 30 min late and met a live SA-6)
                if w.name == "SLAM":
                    wp.tasks += self._bomb_tasks(package, w)
                elif w is not ip_tgt_:                                                   # v0.41.322: that task is on the IP
                    wp.tasks += self._ai_bomb_tasks(package, f, w, w.eta_s + LATE_ATTACK_S)
            elif w.action == "JSOW":
                self._jsow_tasks(wp, f, armor, package, w.eta_s)
            elif w.action == "CAS" and w is not ip_cas_:                     # Stage C: with an IP before it, those tasks are on the IP
                self._cas_tasks(wp, w, armor, tot_s, self._cas_floors.get(package.id, 0), self._cas_stock.get(package.id, True))
            elif w.action == "SEAD" and armor is not None:                 # 'armor' is simply the target asset's group here
                self._sead_attack_tasks(package, f, wp, w, armor)
                if w.hold_to is not None:                                   # S38: the HARM point is a hold until the strikers are through (the ARM tasks above stay live: their stops are 180 to 780 s after the point)
                    oc_ = task.ControlledTask(task.OrbitAction(int(w.alt_ft * FT), int(SEAD_HOLD_KTS * KPH), pattern=task.OrbitAction.OrbitPattern.Circle))
                    oc_.stop_after_time(int(w.hold_to)); wp.tasks.append(oc_)

    def _scrub_point(self, package, f, g, base, wps, tot_s):
        """v0.41.223 (XO 2026-10-31): the package scrub's part of the route. Every non-support package flight is recorded for the hook (`self._scrub`); an AI flight also gets a
        SCRUB point before its home leg, the point a scrubbed flight is sent to (the stand-off ABORT point when it already has one). The hook does the rest (debrief.py)."""
        if f.tag or f.role not in (Role.STRIKE, Role.CAS, Role.SEAD, Role.TARCAP, Role.ESCORT, Role.SWEEP) or not wps:
            return
        kind = "M" if f.role in (Role.STRIKE, Role.CAS) else "C" if f.role in (Role.TARCAP, Role.ESCORT, Role.SWEEP) else "O"
        ai = bool(not f.is_player or self.o.player_is_ai)
        to = 0
        if ai:
            from types import SimpleNamespace
            self._route_end[g.name] = SimpleNamespace(x=g.points[-1].position.x, y=g.points[-1].position.y)      # _home_leg builds the recovery point from the route's real end
            if getattr(g.points[-1], "name", "") == "ABORT":
                to = len(g.points)
            else:
                lw = wps[-1]
                bx, by = offset(base.x, base.y, bearing(base.x, base.y, lw.x, lw.y), SCRUB_POINT_NM * NM)
                alt_ = home_leg_ft((lw.x, lw.y), (bx, by), min(lw.alt_ft, 9000))      # clears the ground between the route's last point and here
                ke_ = len(g.points) - 1
                avd_, need_ = self._home_avd(package, f, g, (lw.x, lw.y), (bx, by), lw.alt_ft, alt_, 320 * KPH, 6)      # S140b1: round the live rings (this point, SCRUB, the floor point, RCV, the landing and two spare must still fit)
                if avd_:
                    alt_ = max(alt_, need_)
                    self._home_via[g.name] = (ke_, avd_)
                g.add_waypoint(self._pt(bx, by), alt_ * FT, 320 * KPH, "SCRUB")
                to = len(g.points)
        self._scrub.append({"pkg": package.id, "grp": g.name, "k": kind, "units": [u.name for u in g.units], "to": to, "ai": ai, "you": bool(f.is_player),
                            "tot": float(tot_s if tot_s is not None else 86400)})

    def _home_floor(self, f, g, wps, rcv_xy, rcv_ft):
        """S33 (XO 2026-11-11, run 14-35-51: Ford 8 flew home down to 295 m past a Tor site and both jets died). An AI fighter flight (TARCAP / escort / sweep / fleet defence;
        never a player's own flight, whose route stays as it is) keeps its height over the live, unsuppressed short-range air defence (SA-15, SA-8, SA-19, AAA, MANPAD: their ring
        from threatmap.RANGE_NM plus HOME_RING_MARGIN_NM) along its way home: route end -> SCRUB -> RCV. One point (HOME_FLOOR_NAME) goes where the way home leaves the last
        ring, at the highest ceiling among the rings it touches (profiles.ENVELOPE) plus HOME_FLOOR_MARGIN_FT, so DCS starts the descent to the RCV only there. A flight already
        above the floor and below that point keeps its height (no climb); one inside the ceiling climbs to the floor. Where a ring reaches past the SCRUB point or the RCV, those
        points are raised to the floor instead (the point goes on the SCRUB -> RCV leg, or nowhere when the ring holds the RCV itself). -> the RCV altitude in ft to use."""
        o = self.o
        if f.tag or f.role not in (Role.TARCAP, Role.ESCORT, Role.SWEEP) or not wps or (f.is_player and not o.player_is_ai):
            return rcv_ft
        a_ = self._route_end.get(g.name)
        if a_ is None:
            return rcv_ft
        pts_ = g.points
        scr_ = pts_[-1] if getattr(pts_[-1], "name", "") == "SCRUB" else None
        ke_, avd_ = self._home_via.get(g.name, (None, []))                    # S140b1: the turn points between the route end and the SCRUB point are part of the way home
        path = [(a_.x, a_.y)] + (list(avd_) if scr_ is not None else []) + ([(scr_.position.x, scr_.position.y)] if scr_ is not None else []) + [rcv_xy]
        sites = [a for a in self.state.assets.values() if a.kind == AssetKind.SAM and a.variant in HOME_SAM_VARIANTS and not a.destroyed and not a.suppressed]
        rings = [(a.x, a.y, (tm.RANGE_NM.get(a.variant, 0) + HOME_RING_MARGIN_NM) * NM) for a in sites]
        ex = home_floor_exit(path, rings)
        if ex is None:
            return rcv_ft
        ceil_ = max(profiles.ENVELOPE[sites[n].variant][1] for n in ex[3])
        floor_ = ceil_ + HOME_FLOOR_MARGIN_FT
        end_ft = wps[-1].alt_ft
        alt_ = end_ft if ceil_ + 1000 <= end_ft < floor_ else floor_          # a flight already clear of the ceiling does not climb; one under the floor never dives below it
        total_ = sum(math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1]) for i in range(len(path) - 1))
        na_ = len(avd_) if scr_ is not None else 0
        seg_ = ex[1] if scr_ is not None else 0                               # <= na_: route end -> (turn points ->) SCRUB (-> RCV when there is no SCRUB); na_ + 1: SCRUB -> RCV
        if scr_ is not None and seg_ == na_ + 1:
            scr_.alt = max(scr_.alt, alt_ * FT)                                # the ring reaches past the SCRUB point: that point stays high too
        room_ = len(pts_) + 1 + 1 + 1 + 2 <= AIRCRAFT[f.aircraft].profile.max_points          # this point, RCV, the landing and the builder's spare
        if ex[0] >= total_ - 100:
            return max(rcv_ft, alt_)                                          # the ring holds the RCV itself: the floor runs up to it
        if not room_:
            return rcv_ft
        spd_ = scr_.speed if scr_ is not None else 320 * KPH
        g.add_waypoint(self._pt(*ex[2]), alt_ * FT, spd_, HOME_FLOOR_NAME)
        if scr_ is not None and seg_ <= na_:
            pts_.insert(len(pts_) - 2 if not na_ else ke_ + seg_ + 1, pts_.pop())      # in front of the vertex the exit leg ends at (the SCRUB point when there are no turn points; it moved one place down: the hook's "to" follows)
            for r_ in reversed(self._scrub):
                if r_["grp"] == g.name:
                    if r_["to"]:
                        r_["to"] += 1
                    break
        return rcv_ft

    def _home_avd(self, package, f, g, a, b, a_alt_ft, b_alt_ft, spd, reserve):
        """S140b1 (plan 2.2): the turn points of the leg a -> b of an AI flight's way home (route end -> SCRUB -> RCV, or the carrier RCV) round every live SAM ring (`routes.safe_path_edge`: a base near
        the front takes its ring by the edge). They go onto `g` now, at height max(a_alt, b_alt, what the ground along the new legs needs) (ft), speed `spd`, name AVD, with no time and no lock
        (`_free_locked_speeds` does the rest, design notes section 8). `reserve` = the points still to be added after these. A person's own flight, a leg with no way round and a flight with no room
        keep the straight leg. -> ([(x, y)] added, the ground clearance in ft the leg's end point also needs)"""
        o = self.o
        if package is None or (f.is_player and not o.player_is_ai):
            return [], 0
        rings = self._zone_sams(package, True)
        if not rings:
            return [], 0
        pts = safe_path_edge(a, b, rings)
        if not pts:
            if pts is None:
                self.__dict__.setdefault("_leg_unrouted", []).append((f.callsign, "home"))          # probe only: no way round
            return [], 0
        if len(g.points) + len(pts) + reserve > AIRCRAFT[f.aircraft].profile.max_points:
            self.__dict__.setdefault("_leg_unrouted", []).append((f.callsign, "home-room"))
            return [], 0
        poly = [tuple(a)] + pts + [tuple(b)]
        need = max(home_leg_ft(poly[i], poly[i + 1], b_alt_ft) for i in range(len(poly) - 1))
        alt = max(a_alt_ft, b_alt_ft, need)
        for x, y in pts:
            g.add_waypoint(self._pt(x, y), alt * FT, spd, "AVD")
        return pts, need

    def _clear_cap_orbit(self, package, wps, k1, geom) -> int:
        """S140b2 (plan 2.3): a scramble / raid / fleet CAP's race-track (CAP1 + CAP2, the guarded point `geom.tx, ty`) with an end inside a live ring (+ AVOID_MARGIN_NM; `FighterStations._room`) is moved out:
        CAP2 alone first (`cap2_point`: its leg across or along, halved to 5 nm) when CAP1 is clear, else both ends together walked toward the guarded point, 2 nm at a time (the walk `_leash_fleet_cap`
        does for the fleet raid), until both are clear. Nothing clear within that: the points stay and the flight is noted in `self._cap_in_ring` (probe only). -> 0 unchanged / already clear, 1 CAP2 moved, 2 both."""
        if k1 + 1 >= len(wps) or wps[k1 + 1].name != "CAP2" or geom is None:
            return 0
        a, b = wps[k1], wps[k1 + 1]
        def ok(x, y):
            return self._room(x, y, package) >= AVOID_MARGIN_NM
        if ok(a.x, a.y) and ok(b.x, b.y):
            return 0
        leg_b, leg_d = bearing(a.x, a.y, b.x, b.y), dist(a.x, a.y, b.x, b.y)
        if ok(a.x, a.y):
            def room_beyond_margin(x, y):
                return self._room(x, y, package) - AVOID_MARGIN_NM
            c2 = cap2_point(a.x, a.y, leg_b - 90.0, leg_d / NM, room_beyond_margin)
            if c2 is not None:
                b.x, b.y = c2
                return 1
        home_b = bearing(a.x, a.y, geom.tx, geom.ty)
        for step in range(1, int(dist(a.x, a.y, geom.tx, geom.ty) / (2 * NM)) + 1):
            x, y = offset(a.x, a.y, home_b, step * 2 * NM)
            x2, y2 = offset(x, y, leg_b, leg_d)
            if ok(x, y) and ok(x2, y2):
                a.x, a.y, b.x, b.y = x, y, x2, y2
                return 2
        self.__dict__.setdefault("_cap_in_ring", []).append(package.id)
        return 0

    def _fuel_nm(self, f, base, r_, push_s, tot_s) -> float:
        """S140d1: the route nm of a built flight (`_flight_route`'s result): every leg of its route, the straight way home to its field, the minutes held at the marshal point (until it leaves for PUSH) and
        on its station (until `_hold_end`, or the stop time of a CAP) at that point's speed."""
        wps, stop = r_[0], r_[3]
        # FUELFIELD: a flight already airborne at 0:00 is counted on its whole route (holds and station once), not from where it appears
        full = self.__dict__.get("_fuel_full", {}).get(id(f))
        if full is not None:
            wps = full
        nm = route_nm(wps) + dist(wps[-1].x, wps[-1].y, base.x, base.y) / NM
        for a_, b_ in zip(wps, wps[1:]):
            if a_.name == "UIN" and b_.name == "UOUT":              # S140d2: a leg flown low under a ring burns more (`LOW_NM_FUEL` route nm per nm)
                nm += (LOW_NM_FUEL - 1.0) * dist(a_.x, a_.y, b_.x, b_.y) / NM
        for w in wps:
            if w.action == "HOLD" and push_s is not None:
                nm += max(0.0, hold_leave_s(wps, push_s) - w.eta_s) * w.speed_kts / 3600.0
            elif w.action == "CAPORBIT":                      # a patrol orbits until its stop time (the whole mission) and goes home at bingo: counted as TARCAP_MIN minutes, not the length of the mission
                nm += min(max(0.0, stop - w.eta_s), TARCAP_MIN * 60.0) * w.speed_kts / 3600.0
            elif w.orbit and w.action in ("TARCAP", "ESCORT", "SWEEP"):
                nm += max(0.0, self._hold_end(w, tot_s, getattr(f, "hold_short", False)) - w.eta_s) * w.speed_kts / 3600.0
        return nm

    def _fuel_ladder(self, package, f, geom, idx, push_s, tot_s, r_):
        """S140d1 (plan 2.6): the fuel budget of a built route and the ladder when it does not fit. Budget = FUEL_ROUTE_FACTOR x the jet's combat radius (x 1.5 where a tanker fits, x PEN_REACH for the PEN kit).
        Rungs, in XO's order: 1 fly as built; 2 the turn points keep no margin from the rings (`routes.trim_margin`); [S140d2 slots "under the ring" here]; 4 a TARCAP / sweep holds `HOLD_FLOOR_MIN`;
        5 the flight is left out (None) with a `BuildResult.warnings` line, never flown through the rings. "Via the tanker" is the x1.5 of the budget (no tanker routing here). A person's own flight is
        never left out, nor the all-AI test's stand-in for it (judgment call, flagged for XO: the card is built from that flight): it flies as built and the warning says so. A support CAP (tag) has no ladder. -> the route tuple to use, or None."""
        if f.tag:
            return r_
        f.hold_short = f.under_ring = False
        spec = AIRCRAFT[f.aircraft]
        base = self.state.bases[f.base_id]
        tk = 1.5 if tm.tanker_station(self.state, (base.x, base.y), (geom.tx, geom.ty)) is not None else 1.0
        bud = FUEL_ROUTE_FACTOR * spec.combat_radius_nm * (PEN_REACH if getattr(f, "kit", "") == "PEN" else 1.0) * tk
        nm = self._fuel_nm(f, base, r_, push_s, tot_s)
        log = {"cs": f.callsign, "role": f.role.value, "nm": round(nm, 1), "bud": round(bud, 1), "rung": 1}
        self.__dict__.setdefault("_fuel_log", []).append(log)
        if nm <= bud:
            return r_
        has_stn = any(w.orbit and w.action in ("TARCAP", "ESCORT", "SWEEP") for w in r_[0])
        for rung, name in ((2, "margin"), (3, "under"), (4, "hold")):
            if name == "hold":
                if not has_stn:
                    continue
                f.hold_short = True
            if name == "under":
                f.under_ring = True                                  # `_leg_rules` flies a detour low under a ring where it can (it stays on for rung 4)
            with trim_margin():
                r2 = self._flight_route(package, f, geom, idx, push_s, tot_s)
            if r2 is None:
                continue
            if name == "under" and not any(w.name == "UIN" for w in r2[0]):
                continue                                            # no detour could go under: nothing new to try
            n2 = self._fuel_nm(f, base, r2, push_s, tot_s)
            if n2 <= bud:
                log.update(rung=rung, nm=round(n2, 1))
                return r2
        f.hold_short = f.under_ring = False
        log["rung"] = 5
        self.warns.append(f"{f.callsign}: no route round the SAM rings fits its fuel ({nm:.0f} nm of {bud:.0f}); " + ("it flies as built (the player's seat)." if f.is_player else "left out of the mission."))
        return r_ if f.is_player else None          # the player's seat (a person, or the all-AI test's stand-in) always flies: the card and the hook are built from it

    def _under_ring(self, wps, spec):
        """S140d2 (plan 2.8 first bullet, XO answer 4; ladder rung 3): each detour (a run of AVD points between two other points) whose straight leg crosses only rings a low flight can pass under is replaced by that straight
        leg flown low: UDSC (cruise height, `UNDER_BRACKET_NM` before the ring) - UIN (low, 2 nm before the first ring) - UOUT (low, 2 nm after the last) - UCLB (cruise height again). Height = the lowest `profiles.ENVELOPE` floor
        among the crossed rings minus `UNDER_MARGIN_FT` (a ring with a floor under 1,000 ft is passable only as a radar SAM whose reach halves against a low flight, `profiles.LOW_RADAR_FACTOR`: the leg must stay outside half the
        ring); at least `UNDER_MIN_FT`. The low leg must keep out of every live short-range air-defence ring (`HOME_SAM_VARIANTS`, + `HOME_RING_MARGIN_NM`) whose ceiling is above it, needs the ground-height grid, and leaves
        room in the airframe's point list. A run that fails any of these keeps its detour. The points are radio-altitude (they follow the ground, like the LOW tier). Route shape only: no task."""
        if not relief.available():
            return wps
        st = self.state
        live = [a for a in st.assets.values() if a.kind == AssetKind.SAM and not a.destroyed and a.health > 0.25 and not getattr(a, "suppressed", False)]
        rv = [(a.x, a.y, AVOID_NM[a.variant], a.variant) for a in live if a.variant in AVOID_NM]
        sr = [(a.x, a.y, (tm.RANGE_NM.get(a.variant, 0) + HOME_RING_MARGIN_NM), a.variant) for a in live if a.variant in HOME_SAM_VARIANTS and tm.RANGE_NM.get(a.variant, 0) > 0]
        out, i = [], 0
        while i < len(wps):
            if wps[i].name == "AVD" and out:
                j = i
                while j < len(wps) and wps[j].name == "AVD":
                    j += 1
                low = self._low_leg(out[-1], wps[j], rv, sr) if j < len(wps) else None
                if low is not None and len(out) + len(low) + len(wps) - j + 2 <= spec.profile.max_points:
                    out.extend(low)
                else:
                    out.extend(wps[i:j])
                i = j
                continue
            out.append(wps[i])
            i += 1
        return out

    @staticmethod
    def _low_leg(a, b, rv, sr):
        """S140d2: the four points (UDSC, UIN, UOUT, UCLB) that fly the straight leg a -> b low under the rings it crosses, or None (see `_under_ring`)."""
        circ = [(x, y, r) for x, y, r, _v in rv]
        hit = routes_seg_hits((a.x, a.y), (b.x, b.y), [(x, y, r * NM) for x, y, r in circ])
        if not hit:
            return None
        h_ft = 10 ** 9
        for k in hit:
            x, y, r, v = rv[k]
            fl = profiles.ENVELOPE.get(v, (0, 0))[0]
            if fl >= 1000:
                h_ft = min(h_ft, fl - UNDER_MARGIN_FT)
            elif v in profiles.RADAR:
                if routes_seg_hits((a.x, a.y), (b.x, b.y), [(x, y, r * NM * profiles.LOW_RADAR_FACTOR)]):
                    return None                                     # the low leg would still be inside the halved reach
                h_ft = min(h_ft, UNDER_MIN_FT)
            else:
                return None
        h_ft = max(UNDER_MIN_FT, h_ft if h_ft < 10 ** 9 else UNDER_MIN_FT)
        for x, y, r, v in sr:
            if profiles.ENVELOPE.get(v, (0, 0))[1] > h_ft and routes_seg_hits((a.x, a.y), (b.x, b.y), [(x, y, r * NM)]):
                return None
        L = dist(a.x, a.y, b.x, b.y)
        ins = []
        for x, y, r, _v in rv:
            r_m = r * NM
            fx, fy, vx, vy = a.x - x, a.y - y, b.x - a.x, b.y - a.y
            q = 2 * (fx * vx + fy * vy)
            c = fx * fx + fy * fy - r_m * r_m
            disc = q * q - 4 * L * L * c
            if disc > 0:
                t0, t1 = (-q - disc ** 0.5) / (2 * L * L), (-q + disc ** 0.5) / (2 * L * L)
                if t1 > 0 and t0 < 1:
                    ins.append((max(0.0, t0), min(1.0, t1)))
        if not ins:
            return None
        e_in, e_out = min(t for t, _ in ins) * L, max(t for _, t in ins) * L
        d1, d2 = min(UNDER_BRACKET_NM * NM, e_in - 3 * NM), min(UNDER_BRACKET_NM * NM, L - e_out - 3 * NM)
        if d1 < 2 * NM or d2 < 2 * NM:
            return None                                             # no room to come down before the ring and climb after it
        cruise = max(a.alt_ft, b.alt_ft)
        def at(s):
            return offset(a.x, a.y, bearing(a.x, a.y, b.x, b.y), s)
        return [Wpt("UDSC", *at(e_in - 2 * NM - d1), cruise, a.speed_kts, "Descend: low under the SAM ring"),
                Wpt("UIN", *at(e_in - 2 * NM), int(h_ft), a.speed_kts, "Low under the SAM ring", rad=True),
                Wpt("UOUT", *at(e_out + 2 * NM), int(h_ft), a.speed_kts, "Low under the SAM ring", rad=True),
                Wpt("UCLB", *at(e_out + 2 * NM + d2), cruise, a.speed_kts, "Climb: clear of the ring")]

    def _leg_rules(self, package, f, wps, spec, shaped=False, geom=None):
        """S140b1 (plan 2.2): the legs of an AI package flight that `plan_route` could not route, once the route is final (the scramble CAP's station is moved, CAP2 is in): a scramble CAP's way out to its station
        (the orbit leg CAP1 -> CAP2 stays as it is; an F-14's crossing leg goes toward the SAMs on purpose, once the gate opens), and every leg after a TARCAP / escort / sweep orbit (CAP2, else CAP1 -> EGR),
        or from PUSH on for an escort that flies with its strikers. Every live ring (`_zone_sams(package, True)`), a leg that starts or ends inside one by its edge. -> wps"""
        rings = self._zone_sams(package, True)
        if not rings:
            return wps
        wps = self._leg_rules_routed(package, f, wps, spec, shaped, geom, rings)
        return self._under_ring(wps, spec) if getattr(f, "under_ring", False) else wps

    def _leg_rules_routed(self, package, f, wps, spec, shaped, geom, rings):
        mp = spec.profile.max_points
        if f.role == Role.CAP:
            k1 = next((i for i, w in enumerate(wps) if w.action == "CAPORBIT"), None)
            if k1 is not None and not shaped:
                self._clear_cap_orbit(package, wps, k1, geom)          # S140b2: the station's two ends out of the rings first
                bs_ = self.state.bases[f.base_id]
                wps = avoid_circles(wps[:k1 + 1], rings, mp - (len(wps) - k1 - 1), 1, edge=True, start=(bs_.x, bs_.y), prefer=(geom.prefer if geom is not None else None)) + wps[k1 + 1:]
            return self._person_home(f, wps, rings, mp)
        if f.role not in (Role.TARCAP, Role.ESCORT, Role.SWEEP):
            return self._person_home(f, wps, rings, mp)
        ko = max((i for i, w in enumerate(wps) if w.orbit or w.name == "CAP2"), default=None)
        if ko is None and self._escort_lead(package, f) is not None:
            ko = next((i for i, w in enumerate(wps) if w.name == "PUSH"), None)
        if ko is not None and ko + 1 < len(wps):
            avoid_circles(wps, rings, mp, ko + 1, edge=True, prefer=(geom.prefer if geom is not None else None))
        return self._person_home(f, wps, rings, mp)

    def _person_home(self, f, wps, rings, mp):
        """S140c: a person's way home (his last route point -> the field) round the live rings, as plain AVD points in his route (card rows, group waypoints) before the landing point the builder adds; an AI
        flight's way home is built into its group (`_home_avd`). The leg ends at the field itself: a field inside a ring is entered by the ring's edge (`safe_path_edge`). Nothing is tasked."""
        if not (f.is_player and not self.o.player_is_ai) or not wps:
            return wps
        base = self.state.bases[f.base_id]
        home_ = Wpt("HOME", base.x, base.y, wps[-1].alt_ft, wps[-1].speed_kts)
        return avoid_circles(wps + [home_], rings, mp - 4, len(wps), edge=True)[:-1]          # the landing point, DIVERT, TKR and BULLS still follow

    def _player_rcv_point(self, f, g, base, wps):
        """S264b part 2 (XO 2026-12-03, reverses v0.41.132): your own flight going home to the boat gets the same RCV point the AI flights have, CV_RCV_NM out at CV_RCV_FT.
        Box runs: on a leg that ends at the carrier's Land point the AI wingman drops to 6,000 ft and falls behind the lead (DCS's own); with this point first it holds the height on the lead's wing.
        The point goes into the group and into `wps` (the plain F-14B scheme drops it from the jet like a turn point, so it stays on the card only there); the card row is made from `self._you_rcv`.
        Nothing is tasked on it and its time is not locked."""
        last = g.points[-1].position
        if dist(base.x, base.y, last.x, last.y) <= (CV_RCV_NM + 10) * NM:          # already close to the boat: no extra point, as for the AI flights
            return
        rcv_x, rcv_y = offset(base.x, base.y, bearing(base.x, base.y, last.x, last.y), CV_RCV_NM * NM)
        g.add_waypoint(self._pt(rcv_x, rcv_y), CV_RCV_FT * FT, 300 * KPH, "RCV")
        rcv = Wpt("RCV", rcv_x, rcv_y, CV_RCV_FT, 300, "Recovery: hold the height to here, then down to the boat")
        if wps:
            rcv.eta_s = wps[-1].eta_s + leg_seconds(wps[-1], rcv)
        wps.append(rcv)
        self._you_rcv = rcv

    def _overhead_break(self, f, g, base, wps, hold_end, stop):
        """AILANDING: an AI flight that lands at a field flies DCS's overhead break, when its jet can (`ai_landings.BREAK_JETS`), by day, in good weather,
        and not while you take off or land at that field."""
        if AIRCRAFT[f.aircraft].dcs_class not in ai_landings.BREAK_JETS or not wps:
            return
        # when it is home: its last point or the end of its time on station, then the leg to the field
        leaves_s = max(float(wps[-1].eta_s), float(hold_end or 0))
        if f.tag:
            leaves_s = max(leaves_s, float(stop))
        landing_s = leaves_s + leg_seconds(wps[-1], Wpt("RTB", base.x, base.y, 0, 300))
        if not ai_landings.flown_by_eye(self.wx, self.m.start_time, landing_s):
            return
        if not self.o.player_is_ai and base.id == self._main_base:
            your_takeoff_s, your_landing_s = self._p_times
            if ai_landings.meets_you(landing_s, your_takeoff_s, your_landing_s):
                return
        ai_landings.set_overhead_break(g)

    def _home_leg(self, f, g, base, wps, idx, hold_end, stop, special, package=None):
        """The way home: the recovery entry point, landing or deck recovery."""
        o = self.o
        pt = self._pt
        if base.kind == BaseKind.AIRFIELD:
            if not f.is_player or o.player_is_ai:
                # v0.41.10: staggered recovery. Each AI flight comes home through its own entry point, 8 nm out on its own bearing and height, so the
                # flights do not all arrive over the field at once (two F-15 wingmen collided low and slow on the way home in two runs)
                lp_ = self._route_end.get(g.name) or g.points[-1].position
                rb_ = bearing(base.x, base.y, lp_.x, lp_.y) + RCV_SPREAD[idx % len(RCV_SPREAD)]
                rx_, ry_ = offset(base.x, base.y, rb_, RCV_NM * NM)
                rcv_alt_ = home_leg_ft((lp_.x, lp_.y), (rx_, ry_), 3000 + 1000 * (idx % 4))      # v0.41.49: the home leg clears the ridges (was a fixed 3,000-6,000 ft)
                rcv_alt_ = self._home_floor(f, g, wps, (rx_, ry_), rcv_alt_)      # S33: an AI fighter stays high over short-range air defence on the way home
                pp_ = g.points[-1]
                _, need_ = self._home_avd(package, f, g, (pp_.position.x, pp_.position.y), (rx_, ry_), pp_.alt / FT, rcv_alt_, 300 * KPH, 4)      # S140b1: the last leg home round the live rings (RCV, the landing and two spare must still fit)
                rcv_alt_ = max(rcv_alt_, need_)
                rcvp_ = g.add_waypoint(pt(rx_, ry_), rcv_alt_ * FT, 300 * KPH, "RCV")
                if self._skip_landing(base):          # v0.41.18: recovered at its entry point instead of landing (setting "AI landings: airfields")
                    rcvp_.tasks.append(task.RunScript(f"SQE_RECOVER('{g.name}')"))
                    self._recov_net(g, f, None, base.x, base.y, wps, hold_end, stop)
            if (f.is_player and not o.player_is_ai) or not self._skip_landing(base):
                g.land_at(self.apt[base.id])
                if not f.is_player or o.player_is_ai:
                    self._overhead_break(f, g, base, wps, hold_end, stop)
            if special:
                g.points[-1].name = "RTBXHB"
        player_flies = f.is_player and not o.player_is_ai
        if base.kind != BaseKind.AIRFIELD and base.id in self.ship and player_flies:
            self._player_rcv_point(f, g, base, wps)
        if base.kind != BaseKind.AIRFIELD and base.id in self.ship and not player_flies:
            lp_ = self._route_end.get(g.name) or g.points[-1].position
            if dist(base.x, base.y, lp_.x, lp_.y) > (CV_RCV_NM + 10) * NM:          # else it is already close: no extra point
                cx_, cy_ = offset(base.x, base.y, bearing(base.x, base.y, lp_.x, lp_.y), CV_RCV_NM * NM)
                cv_ft_ = self._home_floor(f, g, wps, (cx_, cy_), CV_RCV_FT)
                pp_ = g.points[-1]
                _, need_ = self._home_avd(package, f, g, (pp_.position.x, pp_.position.y), (cx_, cy_), pp_.alt / FT, cv_ft_, 300 * KPH, 4)      # S140b1: round the live rings
                g.add_waypoint(pt(cx_, cy_), max(cv_ft_, need_) * FT, 300 * KPH, "RCV")      # S33: the floor over short-range air defence
        if base.kind == BaseKind.AIRFIELD:
            pass
        elif (not f.is_player or o.player_is_ai) and self._skip_landing(base):
            # v0.41.72 (XO 2026-10-21: "pretend they still land, but if the don't-land switch is on they are despawned after a few rounds on their
            # pattern"): an AI flight going home to the boat gets the real Land waypoint tied to the ship, so DCS homes on the moving boat itself (the
            # fixed RTB point of v0.41.17 missed a boat that had steamed on). The hook removes it, counted as landed, once it has been within
            # CV_PATTERN_NM of the boat for CV_PATTERN_S seconds, and a flight that never gets there is recovered after RECOV_STALE_S.
            rtb = g.add_waypoint(pt(base.x, base.y), 600, 300 * KPH, "RTBXHB" if special else "RTB")
            rtb.type, rtb.action = "Land", PointAction.Landing
            # S264b: the boat's unit id goes in both fields, as the Mission Editor writes a carrier landing. pydcs names the second one helipad_id;
            # without it DCS drops the route at the point before the landing and flies the jets home itself (the AI Two then sank to 6,000 ft)
            rtb.link_unit = self.ship[base.id].units[0].id
            rtb.helipad_id = self.ship[base.id].units[0].id
            self._recov_net(g, f, self.ship[base.id].units[0].name if base.id in self.ship else None, base.x, base.y, wps, hold_end, stop,
                            r_nm=CV_PATTERN_NM, dwell_s=CV_PATTERN_S)
        else:
            rtb = g.add_waypoint(pt(base.x, base.y), 600, 300 * KPH, "RTBXHB" if special else "RTB")
            rtb.type, rtb.action = "Land", PointAction.Landing
            # S264b: the boat's unit id goes in both fields, as the Mission Editor writes a carrier landing. pydcs names the second one helipad_id;
            # without it DCS drops the route at the point before the landing and flies the jets home itself (the AI Two then sank to 6,000 ft)
            rtb.link_unit = self.ship[base.id].units[0].id
            rtb.helipad_id = self.ship[base.id].units[0].id
        # v0.41.32: the player's landing point speed is not forced free here: land_at() leaves it locked, which is safe; _free_locked_speeds frees a
        # speed lock only where the ME actually needs one (once DIVERT / TKR / BULLS followed it; since S263c the landing point is the group's last).

    @staticmethod
    def _add_ship_warehouses(m):
        """The Mission Editor writes a warehouse entry for every ship (keyed by unit id) and pydcs writes none. A carrier with no entry leaves the
        player's aircraft with no warehouse to spawn from, which dropped the player into the F10 map until the mission was resaved in the editor."""
        for coal_name, coal in (("blue", m.coalition.get("blue")), ("red", m.coalition.get("red"))):
            if coal is None:
                continue
            for country in coal.countries.values():
                for sg in country.ship_group:
                    for u in sg.units:
                        m.warehouses.warehouses[u.id] = {
                            "jet_fuel": {"InitFuel": 100}, "gasoline": {"InitFuel": 100}, "diesel": {"InitFuel": 100}, "methanol_mixture": {"InitFuel": 100},
                            "unlimitedFuel": True, "unlimitedMunitions": True, "unlimitedAircrafts": True,
                            "OperatingLevel_Air": 10, "OperatingLevel_Eqp": 10, "OperatingLevel_Fuel": 10,
                            "aircrafts": {}, "weapons": {}, "suppliers": {}, "allowHotStart": False, "dynamicCargo": True, "dynamicSpawn": False,
                            "periodicity": 30, "size": 100, "speed": 16.666666, "coalition": coal_name}

    @staticmethod
    def _save_without_carrier_slots(m, out_path):
        """pydcs writes allowLso / allowAirboss = true for every carrier, which adds "LSO" and "Air Boss" client slots to the slot list when you
        fly from the boat. SQE has no use for them, so they are written as false (the pinned pydcs is left unmodified; we wrap its dict() for the save)."""
        from dcs import unit as dcs_unit
        orig = dcs_unit.Ship.dict
        def patched(self):
            d = orig(self)
            if "allowLso" in d:
                d["allowLso"] = False
            if "allowAirboss" in d:
                d["allowAirboss"] = False
            return d
        dcs_unit.Ship.dict = patched
        try:
            m.save(str(out_path))
        finally:
            dcs_unit.Ship.dict = orig

    @staticmethod
    def _free_locked_speeds(m):
        """Mission Editor refuses to save a route where every point between two time-locked points has a locked speed (free the first one),
        and the mirror: any point with BOTH speed and time free needs a time-locked point on each side, so a point past the last time-locked
        waypoint (the tail after a station, or the trailing DIVERT/TKR/BULLS steerpoints on the player's own route) can never be both-unlocked
        (lock its speed; v0.41.32, "Viper 2: Waypoint 8 ..."). Runs last, after every point (including the trailing steerpoints) is in place."""
        for co in m.coalition.values():
            for c in co.countries.values():
                for grp in list(c.plane_group) + list(c.helicopter_group):
                    p = grp.points
                    L = [i for i, x in enumerate(p) if getattr(x, "ETA_locked", False)]
                    for a, b in zip(L, L[1:]):
                        mid = p[a + 1:b]
                        if mid and all(getattr(x, "speed_locked", False) for x in mid):
                            mid[0].speed_locked = False
                        elif not mid and getattr(p[b], "speed_locked", False):
                            p[b].speed_locked = False        # v0.41.393: two time-locked points side by side (takeoff, PUSH of a sweep with no marshal point): the Editor counts the second one, so its speed is freed
                    tail = p[(L[-1] + 1):] if L else p[1:]
                    for x in tail:
                        if not getattr(x, "ETA_locked", False) and not getattr(x, "speed_locked", False):
                            x.speed_locked = True

    @staticmethod
    def _f14_special_namer(wps):
        """F-14B(U) (ED mission-editor naming): a waypoint whose name carries 'X' + a code is also a special point the jet can select
        (IP, ST = target, HB = home base, B = bullseye; X1..X3 = priority points). Each code may appear only once, otherwise the jet ignores
        the duplicates, so every code is handed out to the first matching planner waypoint only. Untested in the cockpit (a Settings toggle)."""
        by = {}
        for w in wps:
            by.setdefault(w.name, w)
        tgt = next((w for w in wps if w.action in OBJECTIVE_ACTIONS), None)
        plan = {}
        if "IP" in by:
            plan[id(by["IP"])] = "IPXIP"
        # a station keeps its own name (CAP1), as on the card: it is not a surface target
        # TGTLETTERS (XO 2026-12-05): with lettered targets (TGT B... in the route) the target is "TGT A" like every other jet ("I don't see a reason anymore to do
        # TGTXST"); with one target (an EWR, a runway centre, a lone building) the special name with the L: "TGTXSTL" ("*XSTL included"). That undoes S273 for
        # the single target: with "TGTXSTL" XO's flight of 2026-12-04 found TGT not in the LTS list, and "STL" may cost the ST designation (first flight checks both)
        has_letters = False
        for w in wps:
            if w.name.startswith("TGT "):
                has_letters = True
        if tgt is not None and tgt.name != "CAP1":
            if has_letters:
                plan[id(tgt)] = "TGT A"
            elif tgt.action in ("BOMB", "SEAD", "CAS"):
                plan[id(tgt)] = "TGTXSTL"
            else:
                plan[id(tgt)] = "TGTXST"                        # an air point (a raid's intercept point, an escort / sweep point): unchanged, XO's rule is about ground targets
        if "RTB" in by:
            plan[id(by["RTB"])] = "RTBXHB"
        if "BULLS" in by:
            plan[id(by["BULLS"])] = "BULLSXB"
        for nm, code in (("DEP", "DEPX1"), ("MSHL", "MSHLX2"), ("PUSH", "PUSHX3")):
            if nm in by and id(by[nm]) not in plan:
                plan[id(by[nm])] = code
        def code_of(w):
            return plan.get(id(w))
        return code_of

    @staticmethod
    def _set_eta(wp, w, wps):
        """Write the planned time on the waypoint so the jet's own TOS / TOT page (F-16 CRUS) shows the kneeboard time instead of the mission start.
        Only PUSH and the objective point are time-locked; speed is left free on points between two locked ones (as Retribution does)."""
        wp.ETA = max(0, int(w.eta_s))
        # v0.41.2: a TARCAP / escort / sweep station is not time-locked. Its route goes PUSH -> station -> home, so a locked station put the
        # landing point (speed locked) straight after a locked time, and DCS refused the mission ("Viper 3: All waypoints (5-5) have locked
        # speed and surrounded by waypoints 4 and 5 with locked time"). PUSH stays locked: that is the time you have to hit.
        # v0.41.60: "a station" is a waypoint that orbits (TARCAP / ESCORT / SWEEP stations) or a TARCAP's own point; before the rename this was the action list
        # ("TARCAP", "ESCORT", "SWEEPSTN"). A flight with no station of its own (stand-off setting off, fleet-defence fighters) still flies its ESCORT / SWEEP point to a time.
        # v0.41.392: a CAP / sweep station (CAP1, action CAPORBIT) is a station too: locked, it followed the locked takeoff or PUSH with nothing between
        # ("Wolf 1: All waypoints (2-2) have locked speed and surrounded by waypoints 1 and 2 with locked time"). The raid's TGT CAPORBIT intercept point stays locked.
        station = w.orbit or w.action == "TARCAP" or (w.action == "CAPORBIT" and w.name == "CAP1")
        locked = w.name == "PUSH" or (w.action in OBJECTIVE_ACTIONS and not station)
        wp.ETA_locked = locked
        idx = {x.name: i for i, x in enumerate(wps)}
        lo = idx.get("PUSH"); hi = next((i for i, x in enumerate(wps) if x.action in OBJECTIVE_ACTIONS), None)
        here = idx.get(w.name)
        between = lo is not None and hi is not None and here is not None and lo < here < hi
        wp.speed_locked = not between
        if lo is not None and here is not None and here == lo - 1 and here >= 1 and w.name != "TAKEOFF":
            wp.speed_locked = False       # the Mission Editor refuses takeoff(locked) .. PUSH(locked) with every point between at locked speed; the leg into PUSH stays free

    def _spawn_point(self, f, base, geom):
        """Where an AI flight 'just departed': a pretend-DEP point behind the base. Carrier jets and land jets start differently and
        flights of the same service are spaced a few miles apart (slow climb-out, lateral offset) so nobody stacks on anybody."""
        navy = base.kind == BaseKind.CARRIER
        k = self._svc_k.get(navy, 0)
        self._svc_k[navy] = k + 1
        brg = bearing(base.x, base.y, *geom.mshl)
        room = max(4.0, dist(base.x, base.y, *geom.mshl) / NM - 9.0)
        along = min(room, 4.0 + 3.0 * k)
        x, y = offset(base.x, base.y, brg, along * NM)
        x, y = offset(x, y, brg + 90, (1.5 if k % 2 else -1.5) * NM * (1 + k // 2))
        return (x, y), (2500 if navy else 4500), (300 if navy else 360)

    def _awacs_reach(self, tx, ty):
        """How far this mission's AWACS sees a small fighter, how far short of the target its picture ends (0 when it does not, or by less than AWACS_PICTURE_MIN_NM), both
        rounded to 5 nm, and how far the target is from its orbit in nm. None without an AWACS. The briefing's line and the radio facts file share these numbers."""
        picture = getattr(self, "_awacs_picture", None)
        if picture is None:
            return None
        centre_x, centre_y, awacs_key = picture
        reach_nm = detection.small_fighter_reach_nm(self.state, awacs_key)
        target_nm = dist(centre_x, centre_y, tx, ty) / NM
        short_nm = int(round((target_nm - reach_nm) / 5.0)) * 5
        if short_nm < AWACS_PICTURE_MIN_NM:
            short_nm = 0
        return int(round(reach_nm / 5.0)) * 5, short_nm, target_nm

    def _awacs_picture_line(self, tx, ty) -> str:
        """AWACSREACH step 6a (XO decision 4, 2026-12-05): DCS's AWACS sees a small fighter out to `detection.small_fighter_reach_nm` (E-3 about 180 nm, E-2C about 150). When the target is
        farther than that from the middle of this mission's AWACS racetrack, the briefing and the card say about how far short of the target the picture ends (both rounded to 5 nm).
        -> the line, or "" when the target is inside the reach (or within AWACS_PICTURE_MIN_NM of it) or the mission has no AWACS."""
        reach = self._awacs_reach(tx, ty)
        if reach is None:
            return ""
        reach_text, short_nm, _target_nm = reach
        if not short_nm:
            return ""
        return (f"AWACS picture ends about {short_nm} nm short of the target (it sees small fighters to about {reach_text} nm from its orbit). "
                "Past that you are on your own radar.")

    # ---- S103d: the plain F-14B player's waypoint scheme --------------------------------------------------------------------
    @staticmethod
    def _detour_line(pw) -> str:
        """S140c (plan 2.6, last bullet): the card's one line about the turn points round the SAM rings: how many, and what they add against the same route without them. "" when the route has none or they add under 1 nm."""
        straight = [w for w in pw if w.name != "AVD"]
        n = len(pw) - len(straight)
        if not n:
            return ""
        nm = (sum(dist(a.x, a.y, b.x, b.y) for a, b in zip(pw, pw[1:])) - sum(dist(a.x, a.y, b.x, b.y) for a, b in zip(straight, straight[1:]))) / NM
        s = sum(leg_seconds(a, b) for a, b in zip(pw, pw[1:])) - sum(leg_seconds(a, b) for a, b in zip(straight, straight[1:]))
        return f"Round SAM rings: {n} turnpoint{'s' if n > 1 else ''} (TP), +{nm:.0f} nm, +{s / 60:.0f} min vs straight." if nm >= 1 else ""

    def _add_rio_navigation(self, pf, rows, turnpoint_points, leave_s) -> str:
        """S210: F-14 RIO Navigation for the player's F-14B / F-14B(U): F10 > Other > RIO Enhancements ("Your Nav" / "My Nav"; Jester has the nav at the start), on the plain F-14B also "Turnpoints", and the mission script that runs them (`rio_nav`). Which slot or
        waypoint number each point has is read from the jet's own points as they were built. -> the line for the kneeboard."""
        group = None
        for flight, flight_group in self.flight_groups:
            if flight is pf:
                group = flight_group
        if group is None:
            return ""
        card_rows = []
        for row in rows:
            card_rows.append((row[0], row[1], row[2], row[3]))
        labels = {}
        for number, point in enumerate(turnpoint_points, 1):
            labels[point["index"]] = point["label"]
        points = []
        for point in group.points:
            points.append((point.position.x, point.position.y))
        bu = pf.aircraft == "F-14BU"
        zones = []
        turnpoint_zones = {}
        if bu:
            legs = rio_nav.bu_legs(card_rows, labels, points)
        else:
            for number, point in enumerate(turnpoint_points[:rio_nav.MAX_ZONES], 1):
                turnpoint_zones[point["index"]] = number
                row = card_rows[point["index"]]
                zones.append((number, row[1], row[2]))
            nav_points = []
            for nav in group.nav_target_points:
                nav_points.append((str(nav.text_comment), nav.position.x, nav.position.y))
            legs, more_zones = rio_nav.plain_legs(card_rows, labels, points, nav_points, turnpoint_zones)
            zones += more_zones
        if not legs:
            return ""
        items = []
        if not bu:                      # the F-14B(U) picks any point on Jester's own wheel: only the plain F-14B gets the Turnpoints menu
            for number, point in enumerate(turnpoint_points[:rio_nav.MAX_ZONES], 1):
                # the entry is the same words in every mission ("Turnpoint 1"), so a voice command can be bound to it; the leg changes and goes in the message
                items.append({"label": "Turnpoint %d" % number, "note": "%s, %s" % (point["label"], point["leg"]), "zone": turnpoint_zones[point["index"]]})
        for number, x, y in zones:
            self.m.triggers.add_triggerzone(self._pt(x, y), radius=500, hidden=False, name=rio_nav.zone_name(number))
        strike = pf.role == Role.STRIKE          # a DEAD package's bombers fly the STRIKE role too (XO: a DEAD run is a strike)
        target_items = []
        if strike:                               # the flight that bombs the lettered buildings; its TARCAP / escort has no use for them
            target_items = self._rio_target_items(group, bu, len(zones))
        # S276: after a cold start Jester waits for the jet to have power before he presses anything
        cold_takeoff_s = None
        if self._start_kind == player_start.COLD:
            cold_takeoff_s = self._p_times[0]
        script = rio_nav.mission_script(group.id, group.units[0].name, bu, strike, legs, items, leave_s, self._exit_s, target_items, cold_takeoff_s)
        rule = triggers.TriggerStart(comment="SQE F-14 RIO navigation")
        rule.add_action(action.DoScript(String(script)))
        self.m.triggerrules.triggers.append(rule)
        when = "from the start"
        if cold_takeoff_s is not None:
            when = "from 2 minutes before takeoff"
        line = f"F10 > Other > RIO Enhancements: Jester has the nav {when}. My Nav takes it, Your Nav hands it back."
        if items:
            line += " Turnpoints: pick a TP and he sets it."
        if target_items:
            line += " Targets: pick a TGT letter and it becomes the ST."
        return line

    def _rio_target_items(self, group, bu, zones_used) -> list:
        """TGTLETTERS: the RIO Targets folder's entries for the lettered buildings, TGT A first. Plain F-14B: each building gets a trigger zone (numbered after the
        zones already made) that Jester types into the ST. F-14B(U): the waypoint number of that building's TGT point in the jet (TGT A, TGT B... from
        `_add_target_letters`; the takeoff is 0). [] when the target has no letters."""
        items = []
        if len(self._bld_letters) < 2:
            return items
        if bu:
            for letter, _x, _y in self._bld_letters:
                number = None
                for index, point in enumerate(group.points):
                    if str(getattr(point, "name", "") or "") == "TGT " + letter and number is None:
                        number = index
                if number is not None and number <= 99:
                    items.append({"label": "TGT " + letter, "note": building_marks.label(letter), "zone": None, "num": number})
            return items
        zone_number = zones_used
        for letter, x, y in self._bld_letters:
            if zone_number >= rio_nav.MAX_ZONES:
                break
            zone_number += 1
            self.m.triggers.add_triggerzone(self._pt(x, y), radius=50, hidden=False, name=rio_nav.zone_name(zone_number))
            items.append({"label": "TGT " + letter, "note": building_marks.label(letter), "zone": zone_number, "num": None})
        return items

    def _f14ab_player(self, f) -> bool:
        """Your own flight in the plain F-14B (not the all-AI test, not the B(U), whose X-name scheme stays): the jet has three numbered waypoints."""
        return bool(f is not None and f.is_player and not self.o.player_is_ai and f.aircraft == "F-14B")

    def _hand_row(self, rows, i, n_route) -> dict:
        """S175: one row of the plain F-14B's "ROUTE POINTS (enter by hand)" page for card row `i` (1 = TAKEOFF): its number in the route (TAKEOFF = 0),
        its name, the leg it sits on (for a turn point round a SAM ring, "AVD"), its position in the jet's format and its altitude."""
        r = rows[i - 1]
        leg = ""
        if r[0] == "AVD":
            before = "TAKEOFF"
            for k in range(i - 2, -1, -1):
                if rows[k][0] != "AVD":
                    before = rows[k][0]
                    break
            after = "HB"
            for k in range(i, n_route):
                if rows[k][0] != "AVD":
                    after = rows[k][0]
                    break
            leg = f"{before} -> {after}"
        if r[0] == "RCV" and self._you_rcv is not None:
            # S264c: you fly to the RCV point on the boat's TACAN: its radial (magnetic, as the jet shows TACAN; the pack's variation, east positive) and distance
            boat = rows[n_route - 1]
            radial_true = bearing(boat[1], boat[2], r[1], r[2])
            radial_magnetic = int(round(radial_true - runways.mag_var_deg())) % 360
            leg = f"boat TACAN R-{radial_magnetic:03d} / {CV_RCV_NM} nm"
        return {"n": str(i - 1), "name": r[0], "leg": leg, "pos": latlon(r[1], r[2], self.t), "alt": r[4]}

    def _f14ab_label(self, i, r, n_route):
        """The card's WP column for row `i` (1 = TAKEOFF) of the plain F-14B player: 0 the start, 1 to 3 the kept route points, HB the landing, the nav target point's code where a point is one
        (ST, IP), and "-" for a point that is on the card only."""
        fk = self._f14ab
        if i == 1:
            return "0"
        if i == n_route:
            return "HB"
        for k, (nm, x, y) in enumerate(fk["keep"], 1):
            if r[0] == nm and abs(r[1] - x) < 1.0 and abs(r[2] - y) < 1.0:
                return str(k)
        for code, nm, x, y in fk["ntp"]:
            if r[0] == nm and abs(r[1] - x) < 1.0 and abs(r[2] - y) < 1.0:
                return code
        return "-"

    def _f14ab_scheme(self, package, f, g, wps, first, geom, gate):
        """S103d / S103e / S103f (XO 2026-11-18, probe slot B-B; XO 2026-11-21 from the Jester menu): the group keeps the takeoff point, at most three route points as waypoints 1 to 3 (MSHL, PUSH, EGR) and the
        landing point (the Home Base); the other route points are dropped from the group. Editor Navigation Target Points: `IP` (a strike's IP, a fighter's station) and `ST` (a strike's target, a fighter's CAP2)
        and `HA` (the nearest live SAM site with 10 nm reach or more within 80 nm of the target; not a Jester destination, kept in case the HSD shows it). One of each code. Which points are which: `f14_scheme.choose`.
        The route SHAPE is the planner's (the card still lists every point). Tasks hung on a dropped point go with it (a human lead's AI wingmen keep the tasks of the kept points: their attack order, which `_attach_waypoints` puts on PUSH for this jet (F14BWING: the IP is dropped),
        and a station's orbit). Indices the hook keeps into this group's points (the DEAD gate, the CAS go-home entry) are re-mapped."""
        route = list(wps[first:])
        pts = g.points
        if len(pts) != len(route) + 2:                       # an unexpected extra point: leave the route as it is, never guess
            self.warns.append("F-14B: the route has points the 3-waypoint scheme did not expect; left as planned.")
            return
        keep, st_i, ip_i, dp_i = f14_scheme.choose(route, f.role.value in f14_scheme.GROUND_ROLES)
        kept = [1 + i for i in keep]
        # S264c (XO 2026-12-03: "I'm OK dropping the extra waypoints since I could nav to them using tacan"): the RCV point on the way home to the boat stays in the group
        # after waypoint 3, so the AI wingmen fly it and hold their height (on a leg to the carrier's Land point they sink to 6,000 ft). The jet may not read a
        # 4th waypoint (probe slot B-A); the pilot flies to it on the boat's TACAN (its radial, 30 nm). On the card it stays "-" with its by-hand row.
        rcv_index = None
        if route and route[-1].name == "RCV" and (len(route) - 1) not in keep:
            rcv_index = len(route) - 1
            kept.append(1 + rcv_index)
        old = list(pts)
        pts[:] = [old[0]] + [old[j] for j in kept] + [old[-1]]

        def remap(j):                                        # an old index -> where it points in the shorter list (the next kept point at or after it)
            return 1 + sum(1 for k in kept if k < j) if j < len(old) - 1 else len(pts) - 1 + (j - (len(old) - 1))
        for gt in ([gate] if gate is not None else []) + [x_ for x_ in self._gates if x_.get("grp") == g.name]:
            for key in ("from", "to"):
                if gt.get(key) is not None:
                    gt[key] = remap(int(gt[key]))
        for c_ in self._casdone:
            if c_.get("grp") == g.name:
                c_["to"] = remap(int(c_["to"]))
        ntp, extra = [], []
        for code, i in (("IP", ip_i), ("ST", st_i), ("DP", dp_i)):
            if i is not None and i not in keep:                  # a point that is already numbered waypoint 1-3 (a BARCAP's CAP1 / CAP2) is not saved a second time as IP / ST
                w = route[i]
                g.add_nav_target_point(self._pt(w.x, w.y), code)
                ntp.append((code, w.name, w.x, w.y))
        sam = [(math.hypot(a.x - geom.tx, a.y - geom.ty), a) for a in self.state.assets.values()
               if a.kind == AssetKind.SAM and not a.destroyed and tm.RANGE_NM.get(a.variant, 0) >= 10 and math.hypot(a.x - geom.tx, a.y - geom.ty) <= 80 * NM]
        if sam:
            nearest_sam_entry = None
            for sam_entry in sam:
                if nearest_sam_entry is None or sam_entry[0] < nearest_sam_entry[0]:
                    nearest_sam_entry = sam_entry
            a = nearest_sam_entry[1]
            g.add_nav_target_point(self._pt(a.x, a.y), "HA")
            extra.append(("HA", a.x, a.y))
        if st_i is None and dp_i is not None and f.role.value in ("TARCAP", "ESCORT") and package.objective.type in (ObjectiveType.STRIKE, ObjectiveType.DEAD, ObjectiveType.CAS):
            g.add_nav_target_point(self._pt(geom.tx, geom.ty), "ST")            # XO 2026-11-21: a station fighter's ST is the package's ground target, a row just above HA
            extra.append(("ST", geom.tx, geom.ty))
        self._f14ab = {"keep": [(route[i].name, route[i].x, route[i].y) for i in keep], "ntp": ntp, "extra": extra}

    # ---- Link 16 / SADL: the package flies as one network ------------------------------------------------------------------
    def _datalinks(self, package) -> list:
        stn = {}
        whois = []
        # S103a (XO 2026-11-18): the campaign's Link 16 switch (Era Equipment). Off = no jet is a member or donor of any SQE-built network, no STN is set and every STN in the
        # who's-who is "-" (so the briefing has no Link 16 text). Each jet keeps the single-member network pydcs gives it, which DCS treats like any lone jet; the `datalinks`
        # entry is NOT removed: a unit with none is not known to be "off" in DCS (it may join a default coalition network), a lone network is.
        on = bool(getattr(self.state, "link16", True))
        for f, g in self.flight_groups:               # your own flight is one network: wingmen are members of each other (blue on the HSD/TAD)
            for u1 in g.units:
                if getattr(u1, "datalink", None) is None or not on:
                    continue
                if len(g.units) > 1:
                    try:
                        u1.datalink.settings.flight_lead = (u1 is g.units[0])
                    except Exception:
                        pass
                for u2 in g.units:
                    if u1 is not u2 and getattr(u2, "datalink", None) is not None:
                        u1.datalink.network.add_member(u2.id)
        for f, g in self.flight_groups:
            lead = g.units[0]
            lead_stn = "-"
            for i, u in enumerate(g.units, 1):
                dl = getattr(u, "datalink", None)
                if dl is None or not on:
                    continue
                lt = dl.link_type.name
                stn[lt] = stn.get(lt, 0) + 1
                code = f"{stn[lt]:05o}" if lt == "LINK16" else f"{stn[lt]:04o}"
                u.set_property("STN_L16" if lt == "LINK16" else "SADL_TN", code)
                nm = u.callsign_dict["name"]
                u.set_property("VoiceCallsignLabel", (nm[0] + nm[:-2][-1]).upper())
                u.set_property("VoiceCallsignNumber", nm[-2:])
                if i == 1:
                    lead_stn = code
            pidx = package.flights.index(f)
            whois.append({"cs": f"{f.callsign}-1..{f.count}", "ac": f.aircraft, "role": (tag_label(f.tag) if f.tag else f.role.value)[:7],
                          "m3": f"4{package.number % 8}{pidx % 8}{(pidx + package.number) % 8}", "stn": lead_stn, "you": f.is_player})
        # v0.41.41 (XO 2026-10-20): the AWACS is neither member nor donor. Members are your wing (above); donors are the Link 16 capable flights
        # of the SAME package (their leads), nothing from other packages and no support aircraft
        mine = {id(f_) for f_ in package.flights if not f_.tag}
        for f, g in self.flight_groups:
            if id(f) not in mine:
                continue
            for u in g.units:
                dl = getattr(u, "datalink", None)
                if dl is None or not on:
                    continue
                net = dl.network
                for of, og in self.flight_groups:
                    if of is f or id(of) not in mine:
                        continue
                    odl = getattr(og.units[0], "datalink", None)
                    if odl is None or odl.link_type != dl.link_type:
                        continue
                    if not net.add_donor(og.units[0].id):
                        net.add_member(og.units[0].id)
        return whois

    CAS_ROAD_SNAP_M = 1500.0      # v0.41.180 (XO 2026-10-28): a CAS column's start and stop points move onto a road this close (judgment call)

    CAS_APPROACH_M = 4200.0       # v0.41.193 (XO 2026-10-29 run: the columns started 1.7 km apart and fought from second 34, 14 minutes before the CAS TOT; was 2500): v0.41.137: the friendly task force starts at most this far from the contact point (v0.41.170: 6000; XO 2026-10-28 run: it stalled 0.7 km out, 11 min in, and never met the column; judgment call, closer hides the stall)
    CAS_TF_STOP_M = 2700          # v0.41.193: was 1500, so with the red column's 1200 m creep the two finish 1.5 km apart (before: 300 m) and start 4.2 km apart, outside gun range until they arrive. v0.41.179 (XO 2026-10-28; was 400 m): the task force stops this far short of the contact point. Three runs ended with the columns at 190-400 m, in forest, and no fire from either side (DCS trees block ground line of sight, unproven); a test of whether more room lets them fight. Judgment call.
    CAS_DCS_SPEED_SHARE = 0.7     # S228: DCS drives a column at about this share of its set speed (server runs 2026-11-27: red column On Road 1.7 of 2.5 m/s = 0.68, Blue Company 2.3 of 3.25 = 0.70; the coast task force 0.49 cross-country along the shore) from CAS_DCS_SLOW_FROM_MS up; replaces v0.41.157's CAS_TF_SPEED_MARGIN 1.3
    CAS_DCS_SLOW_FROM_MS = 2.5    # S228: ...set at this or faster
    CAS_DCS_FULL_SPEED_MS = 1.2   # S228: at or below this set speed DCS drives a column at CAS_DCS_LOW_SHARE of it; a straight line between the two
    CAS_DCS_LOW_SHARE = 0.95      # S228: measured at 1.0 to 1.19 m/s set (server runs 2026-11-27: S228-road red 1.06, blue 0.93; S228-road2 red 0.92, blue 0.94; mean 0.96)
    CAS_COLUMN_MIN_MS = 1.0       # S228: no column is set slower than this (3.6 km/h), so DCS does not stall it or show it parked (judgment call); where it binds, the column waits at its start first (`cas_ground._time_column`)
    CAS_HOLD_MIN_S = 60.0         # S228: a wait shorter than this is not set (judgment call). Probe 2026-11-27 (`probes/s228/speeds.py`, L2 / L3 seeds 1-6): the floor binds for 46 % of Caucasus columns, 33 % of Syria's (meeting times median 36:34 / 28:10), early by median 8:47 / 12:22 without a wait
    CAS_SHORTEST_LEG_M = 150.0    # a leg shorter than this is not driven (was CAS_PATROL_MIN_M; S228 removed v0.41.190's out-and-back patrol leg: DCS skipped it in every server run, the "back" point being the column's own start)
    CAS_ARRIVE_LEAD_S = 60.0      # the columns meet this long before the CAS flight arrives

    # S80 (XO 2026-11-14): the battle is decided by air power, not by DCS's ground AI dice. CAS_DECIDE_S after the contact time the red column is counted: below
    # CAS_BREAK_FRAC of its vehicles the attack is broken (it halts); above it, a script destroys CAS_OVERRUN_MIN..CAS_OVERRUN_MAX of our company, one vehicle every CAS_OVERRUN_GAP_S.
    # Judgment calls, to tune after a flown test.
    CAS_DECIDE_S = 600.0
    CAS_BREAK_FRAC = 0.40
    CAS_OVERRUN_MIN, CAS_OVERRUN_MAX, CAS_OVERRUN_GAP_S = 0.30, 0.80, 20
    CAS_ENEMY_ADVANCE_M = 1200.0  # v0.41.137: the enemy column creeps this far toward us; it never starts far from the CAS point

    CAS_COAST_M = 150.0           # v0.41.384 (S29): a CAS column's or the JTAC's start, stop and patrol points keep this far from the sea (judgment call; SITE_MARGIN 1500 m would push a coastal column far inland)
    CAS_LAND_SEARCH_M = 6000.0    # v0.41.384: how far a point may be moved to reach land (a column is never thrown further, e.g. across a bay)
    CAS_LEG_STEP_M = 100.0        # S226: an off-road leg is checked for sea every this far (judgment call; the water map's cells are 250 m)
    CAS_LEG_BEARINGS_DEG = (10, -10, 20, -20, 30, -30, 45, -45, 60, -60)      # S226: other bearings tried when a start or stop leg crosses the sea (judgment call)
    CAS_JTAC_STOP_M = 3800        # the JTAC's one waypoint, this far from the CAS target toward our side
    CAS_TF_START_SHARES = (1.0, 0.85, 0.75, 0.6)      # S226: a start nearer than the full approach distance may be the only dry one (judgment call)
    CAS_STOP_SLIP_M = 500.0       # S226: a task force stop moved further than this to reach land is no longer used when the leg is wet (judgment call)
    CAS_APPROACH_TURNS_DEG = (20, -20, 40, -40, 60, -60, 75, -75, 90, -90, 120, -120)   # S226: the whole approach swung round onto land (judgment call)

    FRONT_BATTLES_MAX = 2          # S81: battles staged per mission (judgment call: the unit limit and the VR frame rate)
    FRONT_ADVANCE_M = 1200.0       # the attacking side creeps this far toward the other
    FRONT_RATIO = 1.2              # a side attacks when it is this much stronger than the other (else both hold)

    AGM88_AXES = (0, 15, -15, 30, -30)                        # v0.41.24: degrees the HARM axis may turn off the package's own axis

    JSOW_AXES = (30, -30, 50, -50, 15, -15, 70, -70)       # v0.41.22: degrees off the HARM shooters' axis, tried in this order

    # ---- late activation helper ------------------------------------------------------------------------------------------------
    def _late_flag(self, g, flag):
        g.late_activation = True
        trig = triggers.TriggerOnce(comment=f"support replacement {g.name}")
        trig.add_condition(condition.FlagIsTrue(int(flag)))
        trig.add_action(action.ActivateGroup(g.id))
        self.m.triggerrules.triggers.append(trig)

    def _late(self, g, seconds, label="activate", flag=None):
        """The group appears `seconds` into the mission; with a `flag` only once that flag is set too."""
        g.late_activation = True
        trig = triggers.TriggerOnce(comment=f"{label} {g.name}")
        trig.add_condition(condition.TimeAfter(int(seconds)))
        if flag:
            trig.add_condition(condition.FlagIsTrue(int(flag)))
        trig.add_action(action.ActivateGroup(g.id))
        self.m.triggerrules.triggers.append(trig)

    def _field_zone(self, a, tx, ty):
        """v0.41.1: an alert field scrambles on what ITS radar sees: a circle round the field (not round the target), sized by how far the
        field is from the fight (FIELD_DETECT_NM at most). The v0.41.0 Batumi run: an earlier package already airborne inside one big circle
        round the target scrambled all 20 pairs from six fields 10 s into the mission. -> (x, y, radius nm)"""
        return a.x, a.y, tm.field_detect_nm((a.x, a.y), (tx, ty), self.state)

    # ---- reactive dispatch: enemy reinforcements and blue alert pairs launched during the sortie ---------------------------------
    def _pick_tier(self, geom, role, profile, tx, ty, skip=()):
        """The altitude profile for this package from the SAM picture (profiles.py); the role altitude when nothing is better."""
        pts = [geom.push, geom.ip, (tx, ty), geom.egr]
        return profiles.choose(self.state, role, profile, pts, (tx, ty), getattr(self.wx, "ceiling_ft", None), skip, relief.msa_ft(pts[1:]))

    def _cas_floor_for(self, geom, package, tx, ty):
        """S31a / S92: an AI CAS package's attack floor from the short-range air defence near the target and the run-in AND the air defence travelling in the target's own
        group (so the target must be spawned first: it is, for the main package and, after the refresh below, for a merged one). The stock Maverick + cluster kit and the
        unit-by-unit attack orders (`_cas_tasks`) are kept unless a dug-in garrison sits under air defence NEAR it (a site's floor: the guided kit, S31a part A2); a moving
        column always keeps them (GPS bombs miss it)."""
        if package.objective.type != ObjectiveType.CAS:
            geom.cas_floor = None
            return
        tid_ = package.objective.target_id
        tt_ = self.state.assets.get(tid_ or "")
        pts_ = [geom.ip, (tx, ty), geom.egr]
        col_ = profiles.column_ad_units(self.groups_by_asset.get(tid_)) + profiles.area_ad(self.state, self.groups_by_asset, tid_, pts_, self._site_types)       # S92b: and the neighbours' air defence
        site_ = profiles.cas_floor(self.state, pts_)
        geom.cas_floor = profiles.cas_floor(self.state, pts_, col_) if col_ else site_
        self._cas_floors[package.id] = geom.cas_floor[0] if geom.cas_floor else 0
        self._cas_stock[package.id] = site_ is None or bool(tt_ is not None and tt_.kind == AssetKind.ARMOR and tt_.variant != "GARRISON")

    def _stand_key(self, f, prof, geom):
        """S231b: the key of a flight's station in geom.stand. Flights of one role and profile share a station, keyed (role, profile); the player's own
        TARCAP / escort (a person flies it, not the all-AI test's stand-in) whose type has a measured missile range gets its own, (role, profile, "player"),
        because its station takes the max firing range and the AI's the optimal one (XO 2026-11-27). routes.plan_route looks it up the same way."""
        key = (f.role, id(prof))
        if not f.is_player or geom.ai_player:
            return key
        if f.role not in (Role.TARCAP, Role.ESCORT):
            return key
        if missile_ranges.station_nm(f.aircraft, 20000, True) is None:
            return key
        return (f.role, id(prof), "player")

    def _flight_plans(self, geom, package, tx, ty, skip=()):
        """Per kind of flight: its own altitude tier, and for AI escorts and sweeps the point short of live SAM cover where they stop.
        Keyed (role, profile) like routes.plan_route looks them up. The player's own route is never cut short; a package whose job IS the sweep
        (COUNTER_AIR) goes in as before."""
        geom.tiers, geom.stand = {}, {}
        geom.ai_player = bool(self.o.player_is_ai)
        geom.launch_nm = SLAM_LAUNCH_NM if (package.objective.type == ObjectiveType.STRIKE and package.objective.aim == "STANDOFF"
                                            and not any(getattr(f_, "kit", "") in JSOW_FLIGHT_KITS for f_ in package.flights)) else 0.0      # v0.41.299: the Standoff Strike's launch distance; S60: not for an EWR strike's JSOW / PEN flight, which takes the JSOW rule (30 to 45 nm)
        from .packages import is_sweep
        geom.sweep = is_sweep(package.objective)
        self._cas_floor_for(geom, package, tx, ty)                                                                                  # S31a, S92
        tid_ = package.objective.target_id
        tt_ = self.state.assets.get(tid_) if tid_ else None
        geom.jsow_keep = [(a.x, a.y, samtier.get(a.variant, "jsow_keep_nm")) for a in self.state.assets.values()            # every live SA-10 near the target, itself included (v0.41.46: 40 nm, as the loop used to force)
                          if tt_ is not None and a.variant in tm.UMBRELLA_VARIANTS and not a.destroyed and not getattr(a, "suppressed", False)
                          and dist(a.x, a.y, tt_.x, tt_.y) <= (samtier.get(a.variant, "reach_km") / 1.852 + samtier.get(a.variant, "harm_nm")) * NM]
        # v0.41.46: the target site's own live SAMs too (SA-11 20 nm, SA-6 16, SA-2 26, SA-3 15: AVOID_NM, reach plus margin): the 2026-10-20 run's JSOW point sat
        # 19.6 nm from the Gudauta SA-11 it was shooting at and lost two jets to it
        if tt_ is not None:
            own_ = tm.cluster_ids(tt_)
            geom.jsow_keep += [(a.x, a.y, AVOID_NM[a.variant]) for a in self.state.assets.values()
                               if a.id in own_ and a.kind == AssetKind.SAM and a.variant in AVOID_NM and a.variant not in tm.UMBRELLA_VARIANTS
                               and not a.destroyed and a.health > 0.05 and not getattr(a, "suppressed", False)]
        # v0.41.11: every other live SA-10 within 150 nm: AI strike / SEAD / CAS routes bend around it (routes.avoid_circles)
        um_ = tm.umbrella_site(self.state, tt_) if tt_ is not None else None             # the one the HARMs go for: the flights must come to it
        # v0.41.20: every live medium / long-range SAM (SA-2/3/6/11/10), each by its own reach (AVOID_NM). A site whose circle holds the target
        # itself is the one this package comes for (its DEAD, or the site a CAS escort's HARMs keep quiet): no bending round that one
        geom.prefer = self._red_approach(tx, ty)                                           # S140e: red's nearest patrol station / fighter field: a detour of about the same length takes the side away from it
        geom.shared = {}                                                                   # S140b2: the package's one PUSH -> IP detour (`routes.shared_leg`)
        geom.all_rings = list(self._zone_sams(package, True))                              # S140b1: every live ring, for the transit, fighter and home legs (the target's own included)
        geom.sa10_avoid = [(a.x, a.y, AVOID_NM[a.variant]) for a in self.state.assets.values()
                           if a.kind == AssetKind.SAM and a.variant in AVOID_NM and not a.destroyed and a.health > 0.25 and not getattr(a, "suppressed", False)
                           and a.id not in (tid_, getattr(um_, "id", None)) and dist(a.x, a.y, tx, ty) <= 150 * NM
                           and dist(a.x, a.y, tx, ty) > (AVOID_NM[a.variant] + 3) * NM]
        pts = [geom.push, geom.ip, (tx, ty)]
        for f in package.flights:
            if f.tag:
                continue
            prof = self._flight_profile(f, package)                                   # v0.41.299: a JDAM / SLAM-ER striker has its own (high, no LOW) profile
            tier_key = (f.role, id(prof))
            if tier_key not in geom.tiers:
                geom.tiers[tier_key] = self._pick_tier(geom, f.role, prof, tx, ty, skip)
            key = self._stand_key(f, prof, geom)                                       # S231b: the player's own cover flight has a station of its own
            if key in geom.stand or not self.o.fighter_standoff or f.role not in (Role.TARCAP, Role.ESCORT, Role.SWEEP):
                continue
            if package.objective.type in (ObjectiveType.COUNTER_AIR, ObjectiveType.BARCAP, ObjectiveType.FLEET_DEFENSE) and not geom.sweep:
                continue
            # TARCAP and ESCORT roles: a station of their own, for you and for the AI alike (v0.40.1)
            t = geom.tiers[tier_key]
            alt_ = t.alt_ft if t.changed else prof.alt_ft.get(f.role, 20000)
            # S231b: the type's missile range at this height (AI: optimal, the player's flight: max); None = no figure, the old constants stay
            human_flight = f.is_player and not geom.ai_player
            measured_nm = missile_ranges.station_nm(f.aircraft, alt_, human_flight)
            geom.stand[key] = profiles.station(self.state, pts, alt_, geom.egr)
            if package.objective.type == ObjectiveType.CAS and not geom.sweep and profiles._long_range_threat(self.state, pts[-1], alt_) is not None:
                geom.stand[key] = profiles.cas_station(self.state, pts, alt_, geom.egr, measured_nm)       # v0.41.177: close enough to cover the A-10s
            if geom.sweep:
                geom.stand[key] = self._sweep_station(geom.stand[key], tx, ty, pts[0], package)
            elif f.role in (Role.ESCORT, Role.SWEEP, Role.TARCAP) and any(getattr(x_, "kit", "") in (*JSOW_FLIGHT_KITS, "SLAM") for x_ in package.flights):      # v0.41.299: the SLAM-ER flight is shepherded the same way
                # v0.41.42 (XO 2026-10-20): the package escort shepherds the JSOW flight, not the HARM shooters' station: it holds ESCORT_BEHIND_NM
                # behind the JSOW launch point (on its own axis), where the JSOW jets release and turn home (the 2026-10-20 run lost all five to MiG-29s
                # with the escort 20 nm away). Not kept out of SAM cover: that is the shepherd's risk. It leaves from the station, not by the package egress.
                jx_, jy_ = jsow_launch_xy(geom, self._jsow_side(package, geom))
                ax_ = bearing(tx, ty, jx_, jy_)
                back_extra_ = STAND_BACK_NM.get(f.aircraft, 0)         # S45: the Tomcat stands further out (see STAND_BACK_NM)
                if f.role == Role.ESCORT:                  # the package escort (before v0.41.50 the SWEEP role)
                    if ESCORT_AT_EXPOSED:                  # S121: behind the launch point nearest red's patrols (the JSOW point when it is the only shooter or the nearest)
                        lps2_ = self._launch_pts.get(package.id) or self._launch_points(package, geom)
                        if lps2_:
                            thr2_ = self._red_approach(sum(q_[0] for q_ in lps2_) / len(lps2_), sum(q_[1] for q_ in lps2_) / len(lps2_))
                            if thr2_ is not None:
                                jx_, jy_ = None, None
                                launch_point_best_m = None
                                for launch_point in lps2_:
                                    launch_point_m = dist(launch_point[0], launch_point[1], thr2_[0], thr2_[1])
                                    if launch_point_best_m is None or launch_point_m < launch_point_best_m:
                                        jx_, jy_ = launch_point
                                        launch_point_best_m = launch_point_m
                                ax_ = bearing(tx, ty, jx_, jy_)
                    ex_, ey_ = offset(jx_, jy_, ax_, (ESCORT_BEHIND_NM + back_extra_) * NM)
                else:
                    # v0.41.43 (XO 2026-10-20): the TARCAP overwatches from just behind the JSOW flight (where it used to turn round with the HARM shooters),
                    # TARCAP_BEHIND_NM back, and further back (1 nm steps, at most 14 more) until it is outside every live medium / long-range SAM ring plus
                    # the stand-off margin. The JSOW point itself is already 40 nm from every SA-10, so the SA-10 rule holds.
                    sites_ = profiles._cover_sites(self.state, t.alt_ft if t.changed else prof.alt_ft.get(f.role, 20000))
                    back_ = TARCAP_BEHIND_NM
                    while True:
                        ex_, ey_ = offset(jx_, jy_, ax_, back_ * NM)
                        if back_ >= TARCAP_BEHIND_NM + 14 or all(dist(ex_, ey_, a_.x, a_.y) > r_ for a_, r_ in sites_):
                            break
                        back_ += 1.0
                    # v0.41.118 (XO 2026-10-22 run: a red Su-27 pair killed two Hornets at the HARM point 36 nm from the TARCAP and was not engaged for 150 s):
                    # from there the TARCAP moves toward the middle of the shooters' launch points, 1 nm at a time, until it is TARCAP_NEAR_NM from it, never
                    # closer than TARCAP_BEHIND_NM to the JSOW point and never into a SAM ring (the step back's rings, but an SA-10 at SA10_STATION_NM (45 nm, the 35 nm reach measured in
                    # the runs plus 10) instead of its 48 nm table ring + 5, which held the TARCAP 53 nm from the SA-10 while the HARM point is 36 nm from it)
                    near_nm_ = (TARCAP_NEAR_STRIKE_NM if package.objective.type == ObjectiveType.STRIKE else TARCAP_NEAR_NM) + back_extra_
                    # S231b: a type with a measured missile range holds that far from the shooters (the F-14's stand-back is inside its own figure)
                    if measured_nm is not None:
                        near_nm_ = measured_nm
                    lps_ = self._launch_pts.get(package.id) or self._launch_points(package, geom)       # the stations are planned before _launch_pts is filled in
                    if lps_:
                        mx_, my_ = sum(q_[0] for q_ in lps_) / len(lps_), sum(q_[1] for q_ in lps_) / len(lps_)
                        while dist(ex_, ey_, mx_, my_) > near_nm_ * NM:
                            nx_, ny_ = offset(ex_, ey_, bearing(ex_, ey_, mx_, my_), 1.0 * NM)
                            if dist(nx_, ny_, jx_, jy_) < TARCAP_BEHIND_NM * NM or not self._station_clear(nx_, ny_, sites_):
                                break
                            ex_, ey_ = nx_, ny_
                        # v0.41.119 (XO 2026-10-22: the TARCAP sat on the sea side, about 90 degrees off the way red comes, so it could not snipe): the station is then put
                        # near_nm_ from the shooters' middle on the bearing toward red's nearest patrol station or fighter base, swung off it (15 degrees at a time,
                        # 180 at most, so the clear point nearest the axis) as far as the SAM rings and the JSOW distance force; the station above stays when that is no nearer the axis
                        thr_ = self._red_approach(mx_, my_)
                        if thr_ is not None:
                            def station_is_clear(x_, y_):
                                return self._station_clear(x_, y_, sites_)
                            ax2_ = axis_station((mx_, my_), thr_, (jx_, jy_), near_nm_, TARCAP_BEHIND_NM,
                                                station_is_clear, (ex_, ey_))
                            if ax2_ is not None:
                                ex_, ey_ = ax2_
                geom.stand[key] = (ex_, ey_, [], dist(ex_, ey_, tx, ty) / NM, False)
            elif f.aircraft in STAND_BACK_NM and f.role in (Role.TARCAP, Role.ESCORT):
                geom.stand[key] = self._stand_back(geom.stand[key], tx, ty, alt_, geom.egr, STAND_BACK_NM[f.aircraft])      # S45: the station of a package with no JSOW / SLAM flight, moved out
        if not geom.sweep and self.o.fighter_standoff and package.objective.type in (ObjectiveType.STRIKE, ObjectiveType.CAS, ObjectiveType.DEAD):
            done_, pp_ = set(), None
            # S154: the TARCAP picks first (it takes the most exposed axis), then the escort (the next axis, when the package flies on more than one)
            cover_flights = []
            for f in package.flights:
                if f.role == Role.TARCAP:
                    cover_flights.append(f)
            for f in package.flights:
                if f.role != Role.TARCAP:
                    cover_flights.append(f)
            axes_ = []
            axis_turn = 0
            for f in cover_flights:
                if f.tag or (f.role == Role.ESCORT and self._escort_lead(package, f) is not None):
                    continue
                prof = self._flight_profile(f, package)
                tier_key = (f.role, id(prof))
                key = self._stand_key(f, prof, geom)                                   # S231b: the player's own station, when it has one
                if f.role not in (Role.TARCAP, Role.ESCORT) or key in done_ or key not in geom.stand:
                    continue
                done_.add(key)
                if pp_ is None:
                    by_flight_ = self._protect_points_by_flight(package, geom)
                    pp_ = []
                    for points_ in by_flight_:
                        pp_.extend(points_)
                    if pp_:
                        axes_ = self._cover_axes(by_flight_)                    # S154: one list of points per axis, most exposed first
                    else:
                        pp_ = self._launch_pts.get(package.id) or self._launch_points(package, geom)       # S141b: the points the cover protects
                        axes_ = [pp_] if pp_ else []
                axis_points_ = pp_
                if axes_:
                    axis_points_ = axes_[axis_turn % len(axes_)]
                axis_turn += 1
                self.__dict__.setdefault("_ow_axis", {})[(package.id, f.role.value)] = (len(axes_), axis_points_)      # probe only: how many axes, and the points this flight covers
                t = geom.tiers[tier_key]
                alt_ = t.alt_ft if t.changed else prof.alt_ft.get(f.role, 20000)
                # S231b: at most the type's missile range behind the protect point (AI: optimal, the player's flight: max); no figure: the old cap
                back_max_nm = OVERWATCH_BACK_MAX_NM + STAND_BACK_NM.get(f.aircraft, 0)
                measured_nm = missile_ranges.station_nm(f.aircraft, alt_, f.is_player and not geom.ai_player)
                if measured_nm is not None:
                    back_max_nm = measured_nm
                ow_ = self._overwatch_station(package, geom, f, alt_, axis_points_, back_max_nm)
                self.__dict__.setdefault("_ow_info", {})[(package.id, f.role.value)] = getattr(self, "_ow_why", "?")          # probe only: "" = overwatch found, else why the old station stayed
                if ow_ is not None:
                    geom.stand[key] = (ow_[0], ow_[1], [], dist(ow_[0], ow_[1], tx, ty) / NM, profiles.leg_clear(self.state, ow_, geom.egr, alt_))     # S141b: the same tuple shape profiles.station returns
        if not geom.sweep:
            self._stagger_stations(geom, package, tx, ty)        # v0.41.139 (XO 2026-10-27): a long-range TARCAP stands behind and to one side of a short-range escort
            self._station_tracks(geom, package)                  # S259: after every station has its final place: the race-track behind it

    def _commit_register(self, side, g, reach_nm, t0, t1, anchor=None, leash_nm=0, anchor_end=None, guards="") -> None:
        """S160: put an AI air-to-air group on its side's commit script (blue_commit.py). t1 is a mission time, or a hold dict whose (extended) end is used.
        anchor (x, y) + leash_nm: the flight must stay within the leash of that point (HVAACAPs). Players are never registered (callers test it).
        S235: guards "awacs" / "tanker": the AWACS may send this guard at a fighter closing on what it guards (`blue_commit.GUARD_CUE_NM`)."""
        entry = {"side": side, "g": g.name, "reach": reach_nm * NM, "t0": t0, "t1": t1, "guards": guards}
        if anchor is not None and leash_nm:
            entry["ax"] = anchor[0]
            entry["az"] = anchor[1]
            entry["leash"] = leash_nm * NM
            if anchor_end is not None:
                entry["bx"] = anchor_end[0]          # S176a: the leash is round the race-track CAP1 to CAP2, not round CAP1 alone
                entry["bz"] = anchor_end[1]
        self._commit_flights.append(entry)

    def _add_commit_scripts(self) -> None:
        """S158 / S160: one commit script per side (blue_commit.py), each a DoScript two seconds in. A side is skipped when its switch is off or nothing registered."""
        self._commit_info = {}                                   # probe only: side -> the flight rows
        for side in ("blue", "red"):
            if side == "blue" and not blue_commit.BLUE_COMMIT:
                continue
            if side == "red" and not blue_commit.RED_COMMIT:
                continue
            flights = []
            for entry in self._commit_flights:
                if entry["side"] != side:
                    continue
                row = dict(entry)
                if isinstance(row["t1"], dict):                   # a hold: its end after _extend_holds
                    row["t1"] = row["t1"]["end"]
                flights.append(row)
            hvaa = []
            if side == "blue":
                hvaa = list(self._hvaa_groups)
            if not flights and not hvaa:
                continue
            if side == "blue":
                sams = blue_commit.red_sam_circles(self.state)
            else:
                sams = blue_commit.blue_sam_circles(self.state)
            late_rows = []
            if side == "blue":
                late_rows = [e for e in (getattr(self, "_late_tankers", None) or []) if e.get("flown")]
            script = blue_commit.commit_lua(side, flights, sams, hvaa, late_rows)
            trig = triggers.TriggerOnce(comment=f"SQE {side} commit")
            trig.add_condition(condition.TimeAfter(2))
            trig.add_action(action.DoScript(String(script)))
            self.m.triggerrules.triggers.append(trig)
            self._commit_info[side] = flights

    def _stand_back(self, stn, tx, ty, alt_ft, egr, back_nm):
        """S45: a TARCAP / escort station (x, y, names, nm short, egress clear) moved up to `back_nm` further from the target along the target-to-station line, the
        furthest point (2 nm steps) that is outside every live medium / long-range SAM ring as the other stations are (an SA-10 at SA10_STATION_NM). None clear: unchanged."""
        x, y, names, short, ok = stn
        brg = bearing(tx, ty, x, y)
        sites_ = profiles._cover_sites(self.state, alt_ft)
        n_ = int(back_nm)
        while n_ > 0:
            nx, ny = offset(x, y, brg, n_ * NM)
            if self._station_clear(nx, ny, sites_):
                return (nx, ny, names, dist(nx, ny, tx, ty) / NM, egr is not None and profiles.leg_clear(self.state, (nx, ny), egr, alt_ft))
            n_ -= 2
        return stn

    RECOV_STALE_S = 1500      # v0.41.71: a homebound AI flight still out this long after its work is done is recovered where it is (XO's 2026-10-21 run: nine Navy jets
                               # followed the tanker for 15 minutes and never landed). A judgment call: the flight home is 5-10 minutes.
    RECOV_NET_NM = 12          # v0.41.25: a homebound AI flight this close to its deck / field counts as recovered, waypoint reached or not

    def _recov_net(self, g, f, cv_unit, x, y, wps, hold_end, stop, r_nm=None, dwell_s=0) -> None:
        """v0.41.25: the safety net for SQE_RECOVER. A flight sent home early (bingo, out of missiles) flies straight to its deck or field and
        never passes its recovery point, so it never ran SQE_RECOVER (the v0.41.24 run: Hornets circling the boat). The hook recovers the group
        once its lead is within RECOV_NET_NM of the carrier (where it is now, not where it started) or the field, after its work is done."""
        t_ = max(float(wps[-1].eta_s) if wps else 0.0, float(hold_end or 0), float(stop) if f.tag else 0.0)
        self._recov.append({"g": g.name, "cv": cv_unit or "", "x": float(x), "z": float(y), "r": (r_nm or self.RECOV_NET_NM) * NM, "t": t_, "t2": t_ + self.RECOV_STALE_S, "dwell": float(dwell_s)})

    COVER_SHIFTS = (0, 4, 8, 12, 16, 20, 24)                 # v0.41.23: nm the centre may move, toward our side first, then sideways
    COVER_TURNS = (0, 30, -30, 60, -60, 90, -90)

    def _nav_row(self, label, b) -> str:
        """v0.41.177: one kneeboard line of approach aids for a home / divert base: a land field's ILS (with its runway), TACAN, NDB / VOR; the boat's TACAN and ICLS."""
        if b is None:
            return ""
        if b.kind == BaseKind.CARRIER:
            # S258: the boat's Link 4 (site_spawns switches it on at carrier_link4_mhz) was printed nowhere; the F-14 dials it on the DATA LINK panel
            link4_text = f"LINK4 {self.o.carrier_link4_mhz:.1f}"
            return f"{label:<6} {b.name.upper()[:14]}  TACAN {self.o.carrier_tacan}  ICLS {self.o.carrier_icls}  {link4_text}  Case I"
        ln = kneeboard.nav_line(b.airport)
        return f"{label:<6} {ln}" if ln else ""

    def _zulu_note(self) -> str:
        tz = float(theatres.active().get("tz", 0) or 0)
        return "Times are local. Zulu = local" + (f" - {tz:g} h." if tz > 0 else f" + {-tz:g} h." if tz < 0 else " (no offset).")

