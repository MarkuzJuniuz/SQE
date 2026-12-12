"""Raid and reactive spawns: red bomber raids (their marshal, bend round blue defences, escorts, target) and the extra pairs that launch mid-mission (reactive dispatch).

A mixin: `MissionBuilder` inherits these methods (like a C# partial class). They use `self.state`, `self.o` and the other fields the builder sets up.
"""
from __future__ import annotations
import copy
import itertools
import math
import random
import zlib

from dcs import action, condition, mapping, planes, statics, task, triggers
from dcs.translation import String
from dcs.mission import StartType
from dcs.point import PointAction
from dcs.unit import Skill
from dcs.unitgroup import VehicleGroup

from . import blue_commit, callsigns, reactive, runways, samtier, scramble
from . import seacheck as seac
from . import threatmap as tm
from .difficulty import ai_skill
from .aircraft import AIRCRAFT
from .loadouts import BOMBER_TYPES, ENEMY_FIGHTERS, enemy_arm_loadout, enemy_bomber_loadout, enemy_cap_loadout, enemy_land_bomber_loadout, enemy_standoff_loadout, enemy_strike_loadout
from .models import AssetKind, BaseKind, ObjectiveType, Role
from .raids import KH59_FLY_S, KH59_LAUNCH_NM       # S209: the plan needs it too (the way in is measured from the launch point)
from .raids import AWACS_DASH_ALT_FT as AWACS_DASH_ALT_FT_PLAN, AWACS_DASH_LAUNCH_NM as AWACS_DASH_LAUNCH_NM_PLAN      # S181 P3b: the booking and the mission use the same figures
from .red_air_picture import CALLIN_LUA, CALLIN_LUA_DELAY_S, CALLIN_MIN_NM, CALLIN_REACH_NM, a2a_zone_nm
from .support_caps import SUPPORT_CAP_ZONE_NM
from .routes import AVOID_NM, FT, NM, RAID_IP_NEAR_NM, RAID_SA11_NM, Wpt, avoid_circles, bearing, dist, offset
from .strike_tasks import KPH

F = VehicleGroup.Formation
BLUE_CALLIN_TAGS = ("BASE_BARCAP", "CARRIER_BARCAP")    # v0.41.112: the blue patrols that are called in with the alert pairs (the tanker / AWACS guards stay with their asset)
BLUE_CALLIN_CV_NM = 60        # the carrier BARCAP answers a hotspot at most this far from its station: the boat is not left bare (judgment call)
RAID_PUSH_NM = 10             # v0.41.29: a raid's PUSH, this far from its marshal toward the target (blue's is up to 10 nm)
RAID_MSHL_MIN_NM = 60         # ...its marshal is at least this far from the target (judgment call: well outside blue's Patriot reach)
RAID_MPS = 232.0              # a red raid's speed (450 kts), the same figure its placement always used
# S181 P3b: the AWACS dash (judgment calls from the plan doc; the MiG-31's R-33 / the MiG-25PD's R-40 reach of about 60 nm and the high, fast profile: public data sheets, from memory, firmness low)
AWACS_DASH_ALT_FT = AWACS_DASH_ALT_FT_PLAN       # 40,000 ft: the booking reads the Patriot ring at the same height (`raids`)
AWACS_DASH_KPH = 1500         # about Mach 1.4 at 40,000 ft (what DCS's AI will hold for a long dash is to be measured)
AWACS_DASH_HOME_KPH = 900
AWACS_DASH_LAUNCH_NM = AWACS_DASH_LAUNCH_NM_PLAN  # 60: its launch point, this far from the E-3's station on the line from its field (the booking tests the same line)
AWACS_DASH_LEAD_S = 480       # it is at its launch point this long before the raid's time over target (the E-3 is the first thing to go)
RAID_MIN_NM = 40              # ...a raid with no time to hold starts no closer than this to its target (it is late instead)
RAID_ESCORT_AHEAD_NM = 4.0    # v0.41.296 (XO 2026-11-05: "the Su-27s are in front of their package"; he first thought 10 nm too much): the fleet raid's escort group flies this far AHEAD of the bomber group it guards. JUDGMENT CALL: no public source gives a spacing (Chipman 1990 says Su-27s "may be tasked to escort" Badgers / Backfires; CIMSEC's Backfire piece has no formation detail)
RAID_ECHELON_NM = 1.5         # ...and the bomber groups of the fleet raid fly in a loose echelon: group by group this far to the side of the line (centred on it), each one RAID_GROUP_GAP_S behind the last. JUDGMENT CALL, same as above
RAID_GROUP_GAP_S = 60         # v0.41.108: the bomber groups of a big raid follow each other, this far apart (judgment call)
RAID_ROUTE_SAMS = 99            # v0.41.256: red SAM sites along a fleet raid's way in that are built in the mission (judgment call: the default is 2; the unit limit still binds)
RAID_SWEEP_LEAD_S = 90        # ...and the raid's sweep escorts fly this far ahead of the first bomber group (judgment call)
SEAD_SWEEP_LEAD_S = 60        # S66 (XO 2026-11-13): the fighter sweep ahead of a SEAD raid flies this far ahead of the SEAD flights on the same route and clock, so blue's intercepts commit to it before the Kh-31P salvo (judgment call). It stops SEAD_SWEEP_STOP_NM from the site, 20 nm short of the launch point (about 160 s at the raid's speed), so it passes its last point about 3 minutes before the salvo
SEAD_SWEEP_STOP_NM = 70       # ...and its last point is this far from the site: outside a Patriot's base 40 nm ring (raids.PATRIOT_NM) by the 20 nm margin the blue sweep uses (sweep.SWEEP_RING_MARGIN_NM); the SEAD flights go on to ARM_LAUNCH_NM (judgment call)
RAID_HOLD_MAX_S = 600         # ...and one with plenty of time appears at most 10 min before it must push
RAID_EGRESS_NM = 30           # ...off target it turns 40 degrees off its way in and leaves this far before heading home     # a fighter on station engages only inside this circle round it (long-range shooters / the rest): no chasing
ARM_LAUNCH_NM = 50            # S107 (XO 2026-11-18): 50 nm, was 40 (v0.41.84: the edge of a Patriot's 40 nm ring); the Kh-31P is the longer-ranged missile and a high launch adds to that. Public figure about 110 km (60 nm) at a high launch, launch envelope 100 m to 15 km (Wikipedia Kh-31, the Russian export catalog esp.fsvts.gov.ru; medium firmness; the DCS value was not found: its forum pages could not be read), so 50 nm keeps 10 nm of margin, like KH59_LAUNCH_NM 50 against 62 (judgment call). v0.41.84: a red SEAD flight fires its Kh-31P this far from the SAM site (S36b: the standoff launch of the SEAD raid) (judgment call: inside the 60 nm the Kh-31 page gives, with margin for a low launch)
SEAD_ZONE_NM = 3             # S59a: the SEAD raid's fallback task engages air defence inside this circle round the targeted site (its own vehicles only, not the next battery) (judgment call)
SEAD_GROUP_GAP_S = 4         # S59a: the bomber groups of ONE SEAD package reach the launch point this far apart (they must not collide there); every package reaches its own launch point at the same time (judgment call; replaces RAID_GROUP_GAP_S for SEAD raids only)
SEAD_AXIS_DEG = 25           # S59a: the SEAD raid's packages launch from points this many degrees apart round the site (a multi-axis salvo splits the radar's attention; one escort force still covers them). Judgment call: a real AN/MPQ-53 searches a sector of about 90 degrees (public figure, firmness medium; DCS's model not checked)
COVER_FIELDS_MAX = 4          # v0.41.220 (XO 2026-10-31): a raid scramble also builds the defences of the fields whose Patriot / HAWK cover the raid's target, nearest first, at most this many (units: a full field is about 30; judgment call)
RAID_SUPPLY_UNITS = 16        # ...and the supply sites round a raid's target are built before the raiders and the alert pairs, at most this many units (v0.41.221: a site's buildings count like wrecks, so that is a dozen sites or more; judgment call: the raid's own load had used the whole 250 before the late supply call)
COVER_AAA_NM = 5              # ...and a covering neighbour's AAA only when the target is this close to it (AAA reaches a few km, not 25 to 40 nm; judgment call)
RAID_LAUNCH_OUT_NM = 20       # v0.41.248 (XO 2026-11-03: the Tu-22M3s flew through the fighters to the carrier): a fleet raid LAUNCHES its anti-ship missiles from a point this far beyond
                              # the blue CAP station (on the raid's bearing), turns home at once and never goes nearer. Judgment call: the Kh-22's published range is up to 600 km (320 nm)
                              # for the M/MA variants (Wikipedia, Kh-22, medium firmness; no Tu-22M3-specific figure), so the launch ring is a game choice, set by where the fighters stand.
RAID_LAUNCH_MIN_NM = 100      # ...and never closer to the carrier than this (judgment call: outside FLEET_RAID_AVOID_NM 70, the cruiser's SM-2 reach measured in XO's runs, plus margin)
RAID_ALERT_STAY_S = 1800      # RAIDALERT: the red sea patrols orbit until this long after the raid reaches its launch point, then fly home (judgment call: the missiles' flight, the egress and the fight round it)
RAID_LAUNCH_WINDOW_S = 120    # ...the attack task runs this long after the bombers reach the launch point, then they go home even if a missile is left (judgment call; the time a full salvo takes is NOT measured: 8 JSOWs took 106 s in XO's Hornet run)

# v0.41.261 (XO 2026-11-03, the fleet-defence run: 24 Tu-22M3 fired their X-22s from 380 km, 87 s into the mission, and sank the carrier and all three escorts): a fleet raid ASSEMBLES
# before it comes in. Half of it is already airborne on its marshal; the rest take off from the bombers' field in batches and join; the whole raid pushes together; its marshal is
# outside the missiles' reach, and the "engage ships" order starts at the PUSH, not at the first waypoint (so nothing fires while it assembles). The weapons keep their full range.
# All the numbers are judgment calls (no measured takeoff times for the Tu-22M3 in XO's runs); tune in DCS. Doctrine support: CIMSEC, "Kamikazes: The Legacy of Soviet Naval Aviation,
# Pt. 2" (medium firmness, one article): a regiment's takeoff took about half an hour, then a cruise formation, the split about 500 km from the task force, and a salvo had to land
# within 1 min (best) or 2 min (satisfactory).
RAID_STAGE_ON = True          # False = the old raid (airborne at its marshal from the start, no runway takeoffs; the engage order still starts at the PUSH)
RAID_BOMBERS_UP = 1           # v0.41.274 (XO 2026-11-04: intelligence has spotted the movement): this many bomber groups (a pair each) are airborne on the marshal at the start...
RAID_GUARD_UP = 1             # ...with this many escort groups (up to 4 jets) guarding them; every other group takes off, the bombers first and the rest of the escorts last
RAID_MEET_LEAD_S = 120        # v0.41.280 (XO 2026-11-04: blue got over Mozdok while the bombers were still taking off and shot the raid on the ramp): the interceptors are timed to be on the intercept point this long before the bombers' planned arrival there (their push + the flight from the marshal). Judgment call
RAID_RAMP_START = True        # v0.41.277 (XO 2026-11-04: "if we stagger them during taxiing DCS will do fine"): the groups that take off start hot on the ramp and taxi out (a timed start), instead of appearing on the runway. False = the old runway start. A group the ramp has no parking for falls back to the runway
RAID_TAXI_S = 480             # ...the allowance for the taxi in the plan (v0.40.10 measured 3 to 11 min from the call to the air for alert pairs); judgment call, tune in DCS
RAID_WAIT_ALL = True          # XO 2026-11-04: no push until everybody is up: a staged group holds at the marshal until its planned time has passed AND every group that took off is at the marshal
RAID_ASM_ZONE_NM = 20         # ...at the marshal = inside this circle round it
RAID_ASM_MAX_S = 1800         # ...a safety net, not a rule: the hold ends this long after its planned time whether or not everybody is up (the Tu-22M3 burns about 0.6% fuel a minute in the cruise, more in the orbit; judgment call)
RAID_EDGE = True              # v0.41.282 (XO 2026-11-04: "I give up with procedurally generated schedules"): the fleet raid is a SETPIECE. Its bombers and escorts spawn already airborne at the
                              # edge of the map on the raid's bearing (they came from Mozdok round the north, beyond the map), with no marshal, ramp, taxi or gate. They are activated once the
                              # SEAD flag is set AND the time has come that puts them on the intercept point RAID_MEET_LEAD_S after blue. Story, not simulation: judgment call
RAID_EDGE_MARGIN_NM = 10      # ...the spawn is this far inside the map edge
RAID_EDGE_MAX_NM = 330        # ...and at most this far from the carrier (judgment call: Tu-22M3 fuel for the way in plus the way home to the bomber base: Mozdok 255 nm from the carrier, Damascus 127; the table radius is 1,200 nm, so any pack's base fits)
RAID_EDGE_MIN_ACT_S = 60      # ...the earliest activation; a spawn that would need to be earlier is moved in along the route instead
# HANDOFF VISIBLE (XO 2026-12-05: "bring up handoff escorts for the TU22s so the low gas escorts could make it home somewhere. That way it will feel like these raids are actually planned"): when the
# war booked a handover (`ex["first_leg"]`, bombers.pick_relief), the bomber fields' own escorts spawn with the bombers at the edge and turn off at the handover point to land at the nearest red field;
# the relief escorts appear out of sight, back toward their own field, and fly in to join the bombers there. All judgment calls (XO's design), no source gives a handover geometry.
HANDOFF_FUEL_SHARE = 0.85     # ...the own escorts' fuel: 2 x radius x this for the whole flight (their field -> the spawn -> along the route -> the field they land at); the share `escort_options` uses for reach
HANDOFF_BEFORE_IP_NM = 90     # ...the handover is at least this far before blue's intercept point on the route, so the relief is with the bombers before blue's first shots (box run HANDOFF-c2s10, 30 nm: the F-14s fired Phoenixes from 77-79 nm and killed all 8 Tu-22M3 about 35 nm before the handover; XO 2026-12-06 chose 90)
HANDOFF_MIN_LEG_NM = 15       # ...a first leg shorter than this is not flown: the relief starts with the bombers at the edge (as before)
HANDOFF_RUN_IN_NM = 40        # ...the relief appears this far back from where it joins, toward its own field (never nearer the fight), and flies in at the raid's speed
RAID_BOMBER_BATCH = 2         # bombers per runway batch (XO: 2 at a time for the big ones)
RAID_FIGHTER_BATCH = 4        # fighters per runway batch (XO: 4 at a time)
RAID_BOMBER_GAP_S = 120       # runway time one bomber batch takes before the next may go (not measured; the hook's alert stagger is 60 s)
RAID_FIGHTER_GAP_S = 60       # ... one fighter batch
RAID_FIRST_TAKEOFF_S = 30     # the first batch takes off this long after the mission starts
RAID_JOIN_S = 60              # the raid pushes this long after the last batch reaches the marshal
RAID_CLIMB_S = 180            # allowance for the climb from the runway to the marshal
RAID_STAGED_GAP_S = 15        # a staged raid's groups push this far apart (the salvo spread; the old raid used RAID_GROUP_GAP_S 60 s)
RAID_SHARED_START_M = 1000    # S194 (found in the U708 server run: 11 raid aircraft died at t=0 to 2 s): two raid groups that would start in the air within this of each other...
RAID_SHARED_START_STEP_M = 300  # ...get their own level, each this much lower than the one before (about 1,000 ft, the usual vertical separation; judgment call, the S26 marshal step of 150 m was for groups on one orbit)
RAID_MSHL_STEP_M = 150        # each group orbits the marshal this much lower than the one before (no two share a level)
RAID_MSHL_SIDE_M = 600.0      # unstaged groups on one marshal start (and orbit) this far apart across the route, four lanes, as a staged raid's groups do (S195s: one point and
                              # 150 m of height were not enough for jets forming up; 600 m is the staged raid's spacing, judgment call)
RAID_ESCORT_ABOVE_M = 300     # S169: the lowest escort flies this far above the HIGHEST bomber lane (judgment call: about the 1,000 ft vertical separation, 305 m), the next escort groups RAID_MSHL_STEP_M higher each. The Escort task holds
                              # a point 300 m above its own bomber, which with the 150 m lane grading put the escort of group 4 exactly in group 2's lane (T3e, t=1145: a RAID-E MiG-23MLD and a RAID-B Su-24M collided at 8,994 m); the first fix
                              # (every escort at one level) made two escort groups collide over the marshal (round 1, t=1101): so every escort group has a level of its own
RAID_REACH_NM = 208           # how far the Tu-22M3's X-22 shoots as DCS flies it: 380 to 385 km (208 nm) in XO's 2026-11-03 run (measured)
RAID_MSHL_CLEAR_NM = 12       # the marshal stays this far outside that

# v0.41.265 (XO 2026-11-04, the fleet-defence run: the Tomcats' dash went to the point they already held, and the Hornets and Eagles never moved up): the interceptors' dash point
# (TGT) is on the BOMBERS' own way in, between their marshal and the missiles' ring, as far out as red's SAM circles and the fighters' own range allow, so the raid passes through the
# fighters' engage circle before it fires. All judgment calls (no source for a fighter dash distance; the concept is the Cold War carrier "outer air battle": fighters stationed up
# the threat axis, cued by AEW; real distances not looked up yet): tune in DCS.
RAID_IP_MAX_NM = 210          # v0.41.301: was 185, the point moved out 25 nm. The longest dash from the hold point to the intercept point (v0.41.267: was 160, but the bombers' way in starts 160-165 nm out at Level 3: no point was ever in range; judgment call, tune in DCS)
RAID_BEND_MAX_NM = 280        # v0.41.268 (XO 2026-11-04): the longest dash by way of a blue field (hold -> field -> intercept point); judgment call from fuel at high and fast, tune in DCS
RAID_IP_STEP_NM = 5           # candidate points along the bombers' way in, this far apart
RAID_IP_LEG_NM = 10           # the orbit leg at the intercept point, across the bombers' line
RAID_IP_LANE_PTS = 12         # waypoint budget for the bends of the dash lane round SAM circles
                              # v0.41.287 (XO 2026-11-04: "every SAM threatening the intercept line"): RAID_BLOCK_MAX (the old cap of 2 blocking sites, PR 2) is retired;
                              # every live site tm.raid_inbound_sites finds now gets its own SEAD/DEAD flight, not just the minimum needed to open a lane
ARM58_LAUNCH_NM = 65          # B2 (XO 2026-11-21): a Kh-58U package fires from this far from the site. Source: the Kh-58U reaches 120 km (65 nm) from a 10,000 m launch and 160 km from 15,000 m (Wikipedia "Kh-58"; medium firmness; the SEAD raid flies SEAD_ALT_FT, 9,100 m, a little under that); 65 nm sits outside a Patriot's 40 nm ring by 25 nm. JUDGMENT CALL on the figure: DCS's own Kh-58U launch range was not found and the AI may not fire it at 65 nm (the code's fallback is the same EngageTargetsInZone task as the Kh-31P package's); raise or lower it only after a flown sortie shows where the missiles fly from
ARM58_MPS = 1050              # B2: the Kh-58U's average speed over the shot, for the launch-time lead (`arm_fly_s`). Source: Mach 3.6 (Wikipedia "Kh-58"), about 1,080 m/s at launch altitude; a little under that as an average because the missile accelerates first (judgment call)
ARM31_MPS = 1000              # B2: the Kh-31P's average speed over the shot (about 1,000 m/s, Wikipedia "Kh-31": Mach 3.1 to 3.5 at altitude; judgment call on the average)
SEAD_ALT_FT = 30000          # S107 (XO 2026-11-18): the SEAD raid's whole route, escorts and sweep included (the raid shares one level): the Kh-31P's range is for a high launch; 30 000 ft is inside its 100 m to 15 km envelope and a loaded Su-24M's reach (judgment call)
ARM_WINDOW_S = 240            # ...the ARM task runs this long (the missile's flight)
PATRIOT_FACE_NM = 63          # S179c: a blue Patriot turns to face a raid's route where it passes this close: the Patriot's reach against a high target (`samtier.RING_BY_ALT_NM`, S171: 63 nm above 8 km, measured)
PATRIOT_FACE_STEP_M = 5000.0  # S179c: the route is sampled this often for that (a judgment call: fine enough for a 63 nm ring)
SEAD_ARC_DEG = 40             # S179c: a SEAD package's launch point lies at most this far off the facing of the target's Patriot radar. Measured on the dedicated server (2026-11-24, `.claude/test-runs/S179b-strip/REPORT.md`): a DCS Patriot detects, engages and can be targeted by an ARM only inside its radar's sector: bombers 44 deg off its facing fired, 52 and 65 deg off never did; turned to face them, they fired. The real AN/MPQ-53 searches about 90 deg (public figure, firmness medium). 40 = the measured 44 with a margin
ARM_IP_NM = 6                 # S179b: the SEAD raid's ARM task starts at an IP this far before the ARM point, on the straight inbound leg (blue's AI HARM flights do the same: `routes.plan_route`, "the IP sits 6 nm before the launch point"; 57 of 82 of them fired in the server runs). Judgment call
# S48: the switch KH59_RAIDS (and the share, the hit size) live in `raids.py`: the plan reads them too, and `raids` cannot import this module. The spawner reads `raids.KH59_RAIDS` at call time.
KH59_WINDOW_S = 240           # ...and the missile task runs this long after the jets reach the launch point (judgment call, like ARM_WINDOW_S; the probe: the jets turn for home on their own within about 25 s of the second missile, so the window never bites)
KH59_TASK = "Bombing"         # ...which DCS task carries the launch: "Bombing" on the aim point (probe 2026-11-12: Bombing and AttackMapObject fire the Kh-59M; AttackGroup and AttackUnit never did; the supply sites and garrisons are statics, no group to attack)
FLEET_RAID_AVOID_NM = 70      # v0.41.31: a red raid's route keeps this far from the carrier group (measured in XO's runs: the cruiser's SM-2s


SUPPLY_BUILDINGS = {      # v0.41.192: what a supply site looks like on the map, for both sides (fuel: tanks and a store; depot: warehouses and ammo bunkers)
    AssetKind.DEPOT: [statics.Warehouse.Warehouse, statics.Warehouse._Ammunition_depot, statics.Warehouse.Warehouse, statics.Warehouse._Ammunition_depot],
    AssetKind.FUEL: [statics.Warehouse.Tank, statics.Warehouse.Tank_2, statics.Warehouse.Tank_3, statics.Warehouse.Warehouse],
}
SUPPLY_PLANTS = {         # v0.41.241 (queue item i): the big sites of the road net look different. Keyed by the asset's variant; a refinery is a FUEL site, a factory a DEPOT one.
    "REFINERY": [statics.Fortification.Chemical_tank_A, statics.Fortification.Fuel_tank, statics.Warehouse.Tank, statics.Warehouse.Tank_2, statics.Fortification.Boiler_house_A],
    "FACTORY": [statics.Fortification.Workshop_A, statics.Fortification.Tech_combine, statics.Fortification.Hangar_A, statics.Fortification.Repair_workshop, statics.Warehouse.Warehouse],
}


ROAD_OFF_M = 100.0            # v0.41.259: the centre of a supply site's block of buildings is this far to one side of the road (judgment call: no public figure; tanks need access and firebreaks; the road heading is rough, see road_front.heading_at)
BUILDING_GAP_M = 55.0         # v0.41.295 (XO 2026-11-05: a depot's warehouses and ammo bunker overlapped, 30 to 38 m apart): the least distance between two buildings of one site, centre to centre. Judgment call: a DCS warehouse is about 30 to 40 m long; measured on XO's rsup_064


# v0.41.376 (S10): the layout of a supply site's buildings, (u, v) in metres from the block centre, per part in SUPPLY_BUILDINGS / SUPPLY_PLANTS order (a damaged
# site uses the first n). u along the road, v away from it. SOURCES (rules section 6): ammunition is stored in earth-covered magazines kept apart by the DoD
# explosives safety standards (DoD Manual 6055.09, now DESR 6055.09; intermagazine distances are set by full-scale test and depend on the explosive weight and the
# magazines' orientation; an older Army lesson gives 235 ft (72 m) for 10,000 lb net explosive weight; firmness: MEDIUM that magazines stand apart by 70 m and up,
# LOW on any exact figure, the tables were not read). Fuel farms are rows of tanks with the pump house at one end (general practice, no figure). JUDGMENT CALLS:
# warehouses and tanks 70 m apart in a row (DCS building 30 to 40 m long, `BUILDING_GAP_M` 55 m least gap); bunkers dispersed 170 and 280 m out from the row.
SITE_LAYOUT = {
    AssetKind.DEPOT: [(-40, 0), (-90, 170), (40, 0), (90, 280)],            # warehouse, bunker, warehouse, bunker
    AssetKind.FUEL: [(-105, 0), (-35, 0), (35, 0), (110, 0)],               # three tanks in a row, the store at the end
    "REFINERY": [(-140, 0), (-70, 0), (0, 0), (70, 0), (140, 0)],
    "FACTORY": [(-140, 0), (-70, 0), (0, 0), (70, 0), (140, 0)],
}


def supply_parts(kind, variant: str = "") -> list:
    """The static buildings of a supply site: the plant's own set for a refinery / factory, else the kind's (fuel farm / depot)."""
    return SUPPLY_PLANTS.get(variant) or SUPPLY_BUILDINGS.get(kind) or []



def sead_package_sizes(n, per):
    """S59a: the jets of a SEAD raid split into packages of `per` (raids.SEAD_JETS by level); the last one takes the remainder, a remainder under 2 joins the previous package. -> [jets, ...]"""
    n, per = max(0, int(n)), max(1, int(per))
    if n <= per:
        return [n]
    full, rem = divmod(n, per)
    out = [per] * full
    if rem >= 2:
        out.append(rem)
    else:
        out[-1] += rem
    return out


SEAD_ONE_MISSILE = "Kh_31P"   # S167 (XO 2026-11-22: "why not have the same sead missile for all?" and "Just use the longer range missile"): every package of a SEAD raid fires this missile, from `arm_ring_nm(kind)` out. None = the B2 alternation (Kh-58U, Kh-31P, ...). XO chose the Kh-58U (65 nm), BUT the server runs T3d / T3e showed it never lands: 46 launches from Su-24Ms with the pod at 60.5 to 62.3 nm (plan 65), ZERO impacts or blasts; the Kh-31P at 48.9 to 50.5 nm (plan 50) lands (T3d: 14 impact rows, T3c: units killed). So the one missile is the Kh-31P until XO says otherwise: "Kh_58U" here (and a closer `ARM58_LAUNCH_NM`) flips it back


def sead_packages(members, per):
    """B2 (XO 2026-11-21), S167: a SEAD raid's packages and the kind of each: ([jets, ...], ["Kh_58U" | "Kh_31P", ...]). The jets are cut into packages as `sead_package_sizes` does. S167: every package fires `SEAD_ONE_MISSILE`
    (the Kh-31P, from `ARM_LAUNCH_NM`); with SEAD_ONE_MISSILE None the packages alternate, the first (and every second) one a Kh-58U package, the others Kh-31P (`ARM_LAUNCH_NM`), and a package with a jet that cannot carry
    the Kh-31P is a Kh-58U package whatever its place. `members` = `raids.raid_members(extra)`: [(wing, type, jets)]."""
    flat = [t for _a, t, n in members for _j in range(int(n))]
    sizes = sead_package_sizes(len(flat), per)
    kinds, i0 = [], 0
    for k, sz in enumerate(sizes):
        chunk = set(flat[i0:i0 + sz]); i0 += sz
        if SEAD_ONE_MISSILE:
            kinds.append(SEAD_ONE_MISSILE)
            continue
        long_only = any(not enemy_arm_loadout(t, "Kh_31P") for t in chunk)
        kinds.append("Kh_58U" if (k % 2 == 0 or long_only) else "Kh_31P")
    return sizes, kinds


def arm_ring_nm(kind):
    """B2: how far from the site a package of this kind launches."""
    return ARM58_LAUNCH_NM if kind == "Kh_58U" else ARM_LAUNCH_NM


def arm_fly_s(kind):
    """B2: the missile's flight time from its launch ring, seconds (ring distance / average speed, judgment call: ARM58_MPS, ARM31_MPS). The packages' launch times are staggered by the difference so that the missiles of every package reach the site together."""
    return arm_ring_nm(kind) * NM / (ARM58_MPS if kind == "Kh_58U" else ARM31_MPS)


class RaidSpawns:
    def _raid_marshal(self, ba, w1, station, dx, dy):
        """v0.41.29: where a red raid marshals: on its way in (field -> w1 -> station), inside the cover of a live red SAM site and at least
        RAID_MSHL_MIN_NM from its target; the one deepest on red's side. None found: just off its own field, toward the target. The mirror of
        blue marshalling behind its own field in friendly, defended airspace."""
        def proj(px, py, a, b):                               # the point on a-b nearest to (px, py)
            vx, vy = b[0] - a[0], b[1] - a[1]
            L2 = vx * vx + vy * vy
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - a[0]) * vx + (py - a[1]) * vy) / L2))
            return a[0] + t * vx, a[1] + t * vy
        legs = [((ba.x, ba.y), w1), (w1, station)]
        best = None
        for s_ in self.state.assets.values():
            if s_.kind != AssetKind.SAM or s_.variant not in AVOID_NM or s_.destroyed or s_.health <= 0.25:
                continue
            for a, b in legs:
                q = proj(s_.x, s_.y, a, b)
                cover = AVOID_NM[s_.variant] - 2
                if dist(q[0], q[1], s_.x, s_.y) <= cover * NM and dist(q[0], q[1], dx, dy) >= RAID_MSHL_MIN_NM * NM:
                    if best is None or dist(q[0], q[1], dx, dy) > dist(best[0], best[1], dx, dy):
                        best = q
        if best is not None:
            return best
        h_ = bearing(ba.x, ba.y, *w1)
        return offset(ba.x, ba.y, h_, min(10 * NM, 0.3 * dist(ba.x, ba.y, *w1)))

    def _raid_marshal_out(self, mshl, ba, w1, dx, dy):
        """v0.41.261: a staged fleet raid's marshal stays outside the missiles' reach (RAID_REACH_NM + RAID_MSHL_CLEAR_NM from the target): the marshal found by
        `_raid_marshal` when it is far enough, else the point on the way from the field to `w1` that is, nearest to w1; the field itself when even that is inside."""
        need = (RAID_REACH_NM + RAID_MSHL_CLEAR_NM) * NM
        if dist(mshl[0], mshl[1], dx, dy) >= need:
            return mshl
        best = None
        for k in range(0, 101):
            q = (ba.x + (w1[0] - ba.x) * k / 100.0, ba.y + (w1[1] - ba.y) * k / 100.0)
            if dist(q[0], q[1], dx, dy) >= need:
                best = q
        return best if best is not None else (ba.x, ba.y)

    @staticmethod
    def _ring_dist(path, dx, dy, ring_m):
        """The distance along `path` to the first point within ring_m of (dx, dy); 0 when it starts inside, the whole length when it never gets in."""
        run = 0.0
        for i in range(len(path) - 1):
            a, b = path[i], path[i + 1]
            L = dist(a[0], a[1], b[0], b[1])
            n = max(1, int(L // 1000))
            for k in range(n + 1):
                q = (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
                if dist(q[0], q[1], dx, dy) <= ring_m:
                    return run + L * k / n
            run += L
        return run

    def _raid_stage(self, ex, ba, path, arrive, V, dx, dy, L):
        """v0.41.261: the plan of a staged fleet raid: which groups start airborne on the marshal and which take off (and when), and the time it pushes. -> dict
        {"plan": {group name: {"rwy": bool, "t": takeoff s | None, "mk": marshal level}}, "T_push": s, "fly_s": s}.
        The push is when the raid would reach the missiles' ring as blue's CAP comes on station (the old rule reached the launch point then), but no earlier than the
        last batch has joined plus RAID_JOIN_S: a raid that cannot assemble in time is late, not thin."""
        def split(n, cap):
            k = max(1, math.ceil(n / cap))
            return [n // k + (1 if i < n % k else 0) for i in range(k)]
        nb, ne = int(ex["bombers"]), int(ex.get("escorts", 0) or 0)
        nbg = len(split(nb, RAID_BOMBER_BATCH)) if nb else 0
        esz = split(ne, RAID_FIGHTER_BATCH) if ne else []
        n_sweep = len(esz) // 2 if len(esz) >= 3 else (1 if (ex.get("mass") and len(esz) >= 2) else 0)
        if ex.get("sead"):                                  # S66: a SEAD raid's sweep is its own groups (`sweeps`) and every escort group escorts (the same rule as `_spawn_raid`)
            n_sweep = len(split(int(ex.get("sweeps", 0) or 0), RAID_FIGHTER_BATCH)) if ex.get("sweeps") else 0
            esz = [0] * n_sweep + esz
        rn_ = self._raid_n          # S47: group numbers continue across the raids of one mission (the same offsets `_spawn_raid` builds with)
        fighters = [f"Raid Sweep {rn_['sw'] + i + 1}" for i in range(n_sweep)] + [f"Raid Escort {rn_['es'] + i + 1}" for i in range(len(esz) - n_sweep)]
        bombers = [f"Raid Bomber {rn_['bg'] + i + 1}" for i in range(nbg)]
        guards = ([n for n in fighters if "Escort" in n] or fighters)[:RAID_GUARD_UP]          # the guard is an escort group, not a sweep
        up_b = bombers[:RAID_BOMBERS_UP]
        queue = [(n, RAID_BOMBER_GAP_S) for n in bombers if n not in up_b] + [(n, RAID_FIGHTER_GAP_S) for n in fighters if n not in guards]          # bombers first, the rest of the escorts last
        offs, o = {}, 0.0
        for n, gap in queue:
            offs[n] = o
            o += gap
        o_last = max(offs.values(), default=0.0)
        fly_s = dist(ba.x, ba.y, path[0][0], path[0][1]) / (V * 0.85) + RAID_CLIMB_S + (RAID_TAXI_S if RAID_RAMP_START else 0.0)
        T_asm = (RAID_FIRST_TAKEOFF_S + o_last + fly_s + RAID_JOIN_S) if queue else 0.0
        t_want = arrive - self._ring_dist(path, dx, dy, RAID_REACH_NM * NM) / V
        T_push = max(t_want, T_asm)
        t0 = T_push - RAID_JOIN_S - fly_s - o_last
        plan, mk = {}, 0
        for n in fighters + bombers:
            on = n in offs
            plan[n] = {"rwy": on, "t": (t0 + offs[n]) if on else None, "mk": mk}
            mk += 1
        return {"plan": plan, "T_push": T_push, "fly_s": fly_s}

    def _raid_axis(self, package, station):
        """The first part of a fleet raid's geometry, shared by the raid itself and by the interceptors' dash point: -> (ba, w1, mshl, staged_ok, apt_r), where `ba` is the bomber
        wing's field asset, `w1` the route's outer point (at most 220 nm from the target), `mshl` the marshal (outside the missiles' reach for a staged raid)."""
        st, ex = self.state, package.extra
        cvb = st.bases[package.objective.target_id]
        aim = ex.get("aim", "") or ""
        dx, dy = (ex.get("dest") or (cvb.x, cvb.y))
        cvg = self.ship.get(cvb.id)
        ba = st.assets[ex["bomber_wing"]]
        w1 = offset(dx, dy, ex["brg"], min(220 * NM, 0.9 * dist(ba.x, ba.y, dx, dy)))
        mshl = self._raid_marshal(ba, w1, station, dx, dy)
        apt_r = self.t.airports.get(ba.airport) if getattr(ba, "airport", None) else None
        staged_ok = RAID_STAGE_ON and (not bool(ex.get("land"))) and cvg is not None and not aim and apt_r is not None and not self._raid_edge_on(package)
        if self._raid_edge_on(package):
            mshl = self._raid_edge(dx, dy, ex["brg"])                       # v0.41.282: the bombers' way in starts at the map edge
        if staged_ok:
            mshl = self._raid_marshal_out(mshl, ba, w1, dx, dy)          # v0.41.261: outside the missiles' reach
        return ba, w1, mshl, staged_ok, apt_r

    def _raid_edge_on(self, package) -> bool:
        """v0.41.282: a carrier raid by the bomber wing (not a land raid, not an aimed one) is the edge-spawn setpiece."""
        ex = package.extra or {}
        cvb = self.state.bases.get(package.objective.target_id)
        return bool(RAID_EDGE and cvb is not None and self.ship.get(cvb.id) is not None and not ex.get("land") and not (ex.get("aim") or "")
                    and ex.get("bomber_wing") and ex.get("brg") is not None)

    def _map_edges(self) -> tuple:
        """(top, bottom, left, right) of the map in DCS metres (x runs north, y east): the active pack's `map_box` {x0, x1, y0, y1} (S90 J8: pydcs's Syria bounds have top below bottom and stop short of Jordan), else the
        terrain's own bounds with top the larger x (the Caucasus: the same numbers as before)."""
        from . import theatres
        return theatres.map_edges(self.t)

    def _raid_edge(self, dx, dy, brg):
        """The point where the ray from the carrier on `brg` leaves the map (RAID_EDGE_MARGIN_NM inside it), at most RAID_EDGE_MAX_NM out."""
        top, bottom, left, right = self._map_edges()
        m = RAID_EDGE_MARGIN_NM * NM
        c, s_ = math.cos(math.radians(brg)), math.sin(math.radians(brg))
        ts = []
        if c > 1e-6:
            ts.append((top - m - dx) / c)
        elif c < -1e-6:
            ts.append((bottom + m - dx) / c)
        if s_ > 1e-6:
            ts.append((right - m - dy) / s_)
        elif s_ < -1e-6:
            ts.append((left + m - dy) / s_)
        ts = [t_ for t_ in ts if t_ > 0]
        t = min(min(ts) if ts else 0.0, RAID_EDGE_MAX_NM * NM)
        return offset(dx, dy, brg, t)

    def _raid_edge_spawn(self, package, edge_xy, V):
        """v0.41.282: where the setpiece's raiders appear and when they may. Blue's intercept-point time was recorded by the interceptors' routes (`_edge_blue`, built first); the
        bombers must be on the point RAID_MEET_LEAD_S after that. From the map edge when the flight there takes less than that, else moved in along the line (never earlier
        than RAID_EDGE_MIN_ACT_S). -> (spawn xy, earliest activation s). The SEAD flag is a second condition on top of the time (see `_late_edge`)."""
        rsp = (getattr(self, "_rsp", {}) or {}).get(package.id) or {}
        ip = (rsp.get("ip") or {}).get("ip")
        tb = (getattr(self, "_edge_blue", {}) or {}).get(package.id)
        if ip is None or tb is None:
            return edge_xy, float(RAID_EDGE_MIN_ACT_S)
        t_arr = tb + RAID_MEET_LEAD_S
        d_ip = dist(edge_xy[0], edge_xy[1], ip[0], ip[1])
        d_sp = min(d_ip, max(0.0, V * (t_arr - RAID_EDGE_MIN_ACT_S)))
        xy = edge_xy if d_sp >= d_ip else offset(ip[0], ip[1], bearing(ip[0], ip[1], edge_xy[0], edge_xy[1]), d_sp)
        return xy, max(float(RAID_EDGE_MIN_ACT_S), t_arr - d_sp / V)

    def _late_edge(self, g, seconds, flag, set_flag=None) -> None:
        """Late activation for a setpiece group: the time has passed AND the SEAD flag is set (both conditions in one trigger). HANDOFF VISIBLE: `set_flag` is set the moment it activates (the relief
        escorts count their own activation from it)."""
        g.late_activation = True
        trig = triggers.TriggerOnce(comment=f"setpiece {g.name}")
        trig.add_condition(condition.TimeAfter(int(seconds)))
        if flag:
            trig.add_condition(condition.FlagIsTrue(int(flag)))
        trig.add_action(action.ActivateGroup(g.id))
        if set_flag:
            trig.add_action(action.SetFlag(int(set_flag)))
        self.m.triggerrules.triggers.append(trig)

    def _late_after_flag(self, g, flag, seconds) -> None:
        """HANDOFF VISIBLE: late activation `seconds` after `flag` was set (the bombers' activation)."""
        g.late_activation = True
        trig = triggers.TriggerOnce(comment=f"handoff {g.name}")
        trig.add_condition(condition.TimeSinceFlag(int(flag), max(1, int(seconds))))
        trig.add_action(action.ActivateGroup(g.id))
        self.m.triggerrules.triggers.append(trig)

    def _handoff_plan(self, package, path, L):
        """HANDOFF VISIBLE: where the own escorts hand the bombers over, for an edge raid whose plan books a first leg (`ex["first_leg"]`). The handover is the last point along the route (sampled a nautical
        mile apart, from its start) where the own escorts can still land at a red field on their fuel (2 x radius x HANDOFF_FUEL_SHARE for their field -> the spawn -> along the route -> the field) and at
        least HANDOFF_BEFORE_IP_NM before blue's intercept point. -> {"s": metres along the route, "xy", "field": the asset they land at, "airport"}, or None (no first leg in the mission: shorter than
        HANDOFF_MIN_LEG_NM, no red field, no fuel)."""
        from .loadouts import ENEMY_RADIUS_NM
        st, ex = self.state, package.extra or {}
        legs = ex.get("first_leg") or []
        if not legs or len(path) < 2 or L <= 0:
            return None
        own_field = st.assets.get(legs[0]["wing"])
        radius_nm = ENEMY_RADIUS_NM.get(legs[0]["type"], 0)
        if own_field is None or radius_nm <= 0:
            return None
        fuel_m = 2.0 * radius_nm * HANDOFF_FUEL_SHARE * NM
        fields = []
        for wing in st.enemy_air:
            field = st.assets.get(wing.base_asset_id)
            if field is None or field.destroyed or not getattr(field, "airport", None):
                continue
            if runways.is_closed(st, field.id):
                continue                       # HANDOFF-LAND (box run HANDOFF90-c2s10): a cratered field takes no landing; the Su-27s aimed at Maykop and DCS sent them on to Krasnodar
            airport = self.t.airports.get(field.airport)
            if airport is not None:
                fields.append((field, airport))
        if not fields:
            return None
        s_end = L - HANDOFF_BEFORE_IP_NM * NM
        ip = (((getattr(self, "_rsp", {}) or {}).get(package.id) or {}).get("ip") or {}).get("ip")
        if ip is not None:
            s_ip, best_m = L, None
            s_ = 0.0
            while s_ <= L:
                p_, _si = tm.point_back_along(path, L - s_)
                d_ = dist(p_[0], p_[1], ip[0], ip[1])
                if best_m is None or d_ < best_m:
                    s_ip, best_m = s_, d_
                s_ += NM
            s_end = min(s_end, s_ip - HANDOFF_BEFORE_IP_NM * NM)
        to_spawn_m = dist(own_field.x, own_field.y, path[0][0], path[0][1])
        found = None
        s_ = 0.0
        while s_ <= s_end:
            p_, _si = tm.point_back_along(path, L - s_)
            nearest = None
            for field, airport in fields:
                d_ = dist(p_[0], p_[1], field.x, field.y)
                if nearest is None or d_ < nearest[0]:
                    nearest = (d_, field, airport)
            if to_spawn_m + s_ + nearest[0] > fuel_m:
                break
            found = {"s": s_, "xy": p_, "field": nearest[1], "airport": nearest[2]}
            s_ += NM
        if found is None or found["s"] < HANDOFF_MIN_LEG_NM * NM:
            return None
        return found

    @staticmethod
    def _seg_clear(a, b, circles) -> bool:
        """True when the segment a-b stays outside every (x, y, nm) circle (a hair of slack: the avoid circles already carry a margin)."""
        vx, vy = b[0] - a[0], b[1] - a[1]
        L2 = vx * vx + vy * vy
        for cx, cy, r in circles:
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((cx - a[0]) * vx + (cy - a[1]) * vy) / L2))
            if dist(a[0] + t * vx, a[1] + t * vy, cx, cy) < r * NM - 0.5 * NM:
                return False
        return True

    def _raid_circles(self, package) -> list:
        """(id, x, y, nm) of the live SAM circles the interceptors keep out of (the same filter as `_zone_sams` for fighters, with the site ids)."""
        return [(a.id, a.x, a.y, max(AVOID_NM[a.variant], RAID_SA11_NM) if a.variant == "SA-11" else AVOID_NM[a.variant]) for a in self.state.assets.values()
                if a.kind == AssetKind.SAM and a.variant in AVOID_NM and not a.destroyed and a.health > 0.25 and not getattr(a, "suppressed", False)]

    def _raid_blockers(self, package, geom, hold) -> tuple:
        """v0.41.287 (XO 2026-11-04: "every SAM threatening the intercept line", not the old minimal-combo search, PR 2/v0.41.267): every live red
        SAM site whose reach touches the bombers' straight way in (`tm.raid_inbound_sites`) is ignored for the lane geometry (so none counts as
        live) and gets its own SEAD/DEAD flight -- not just the fewest sites needed to open a lane.
        -> (site ids, intercept result with those sites ignored or None). ([], result) when nothing threatens the line (the result may still be
        None: no SAM-free point at all, not this package's problem to fix)."""
        ex = package.extra or {}
        cvb = self.state.bases.get(package.objective.target_id)
        if cvb is None or ex.get("bomber_wing") not in self.state.assets or ex.get("brg") is None:
            return [], self._raid_intercept(package, geom, hold)
        dx, dy = ex.get("dest") or (cvb.x, cvb.y)
        ids = [a.id for a, _r in tm.raid_inbound_sites(self.state, (dx, dy), ex["brg"], ex["bomber_wing"])]
        if not ids:
            return [], self._raid_intercept(package, geom, hold)
        ip = self._raid_intercept(package, geom, hold, ignore=ids)
        if ip is not None:
            return ids, ip
        if ex.get("land") or ex.get("aim"):
            return ids, None
        return ids, self._raid_bent(package, geom, hold, ignore=ids)

    def _raid_ip_points(self, package, w1, mshl) -> list:
        """v0.41.289 (XO 2026-11-04: the battle where his ruler is, not out over the featureless steppe): the candidate intercept points on the bombers' way in, NEAREST
        FIRST: on the raid's bearing from RAID_IP_NEAR_NM out to the route's outer point w1, then on from w1 toward the marshal, every RAID_IP_STEP_NM.
        -> [((x, y), nm from w1; negative = inside it), ...]. (Before: the same line from w1 out only, searched furthest first.)"""
        ex = package.extra or {}
        cvb = self.state.bases[package.objective.target_id]
        dx, dy = ex.get("dest") or (cvb.x, cvb.y)
        step = RAID_IP_STEP_NM * NM
        d_w1 = dist(dx, dy, w1[0], w1[1])
        out = []
        s = min(RAID_IP_NEAR_NM * NM, d_w1)
        while s < d_w1 - 1:
            out.append((offset(dx, dy, ex["brg"], s), (s - d_w1) / NM))
            s += step
        L = dist(w1[0], w1[1], mshl[0], mshl[1])
        if L >= 1:
            ux, uy = (mshl[0] - w1[0]) / L, (mshl[1] - w1[1]) / L
            out += [((w1[0] + ux * k * step, w1[1] + uy * k * step), k * RAID_IP_STEP_NM) for k in range(int(L / step) + 1)]
        else:
            out.append((tuple(w1), 0.0))
        return out

    def _raid_bent(self, package, geom, hold, ignore=()):
        """v0.41.268 (PR 3; XO 2026-11-04: "the F-14s have so much time to wait on orbit they could overfly on blue bases and get closer"): the intercept lane when none is clear
        straight from the hold point. The dash goes hold -> a blue field -> the intercept point, each leg bent round the SAM circles; the point is (v0.41.289) the NEAREST from RAID_IP_NEAR_NM out on the bombers'
        way in that some field reaches within RAID_BEND_MAX_NM (the shortest way by field when several do). Same result shape as `_raid_intercept`, plus "via": [(x, y, field name)].
        v0.41.287: `ignore` = sites the raid SEAD is sent against (treated as dead for this geometry, as `_raid_intercept` already does).
        -> dict or None (no field, or no point reachable: the interceptors hold at their station)."""
        ex = package.extra or {}
        if ex.get("land") or ex.get("aim"):
            return None
        try:
            ba, w1, mshl, staged_ok, apt_r = self._raid_axis(package, (hold[0], hold[1]))
        except (KeyError, AttributeError):
            return None
        circles = [(cx, cy, r) for i_, cx, cy, r in self._raid_circles(package) if i_ not in ignore]
        fields = [b for b in self.state.bases.values() if b.kind == BaseKind.AIRFIELD and b.id not in self.state.assets
                  and not any(dist(b.x, b.y, cx, cy) < r * NM for cx, cy, r in circles)]
        if not fields:
            return None
        for P, s_nm in self._raid_ip_points(package, w1, mshl):          # v0.41.289: nearest first, from RAID_IP_NEAR_NM
            if any(dist(P[0], P[1], cx, cy) < r * NM for cx, cy, r in circles):
                continue
            best = None
            for b in fields:
                leg1 = avoid_circles([Wpt("HOLD", hold[0], hold[1], 0, 0), Wpt("BASE", b.x, b.y, 0, 0)], circles, RAID_IP_LANE_PTS, 1)
                leg2 = avoid_circles([Wpt("BASE", b.x, b.y, 0, 0), Wpt("IP", P[0], P[1], 0, 0)], circles, RAID_IP_LANE_PTS, 1)
                xy = [(w.x, w.y) for w in leg1] + [(w.x, w.y) for w in leg2[1:]]
                if not all(self._seg_clear(xy[i], xy[i + 1], circles) for i in range(len(xy) - 1)):
                    continue
                n_ = sum(dist(xy[i][0], xy[i][1], xy[i + 1][0], xy[i + 1][1]) for i in range(len(xy) - 1))
                if n_ <= RAID_BEND_MAX_NM * NM and (best is None or n_ < best[0]):
                    best = (n_, b, xy)
            if best is None:
                continue
            _n, b, xy = best
            perp = ex["brg"] + 90                                           # v0.41.289: across the bombers' line (bearing w1 -> marshal breaks for a point inside w1)
            for sgn in (1, -1):
                P2 = offset(P[0], P[1], perp if sgn > 0 else perp + 180, RAID_IP_LEG_NM * NM)
                if not any(dist(P2[0], P2[1], cx, cy) < r * NM for cx, cy, r in circles):
                    return {"ip": P, "ip2": P2, "lane": xy[1:-1], "from_w1_nm": round(s_nm), "via": [(b.x, b.y, b.name)], "path_nm": round(_n / NM)}
        return None

    def _raid_intercept(self, package, geom, hold, ignore=()):
        """v0.41.265: where the fleet raid's interceptors dash to. On the bombers' way in (marshal to the route's outer point `w1`, beyond which they are in range of the fleet),
        the point (v0.41.289: nearest first from RAID_IP_NEAR_NM, `_raid_ip_points`; was the furthest out from w1) that (a) is outside every live SAM's circle the fighters keep out of (`_zone_sams`), (b) is at most RAID_IP_MAX_NM from the hold point `hold`, and
        (c) can be reached from the hold along a lane that bends round those circles (`avoid_circles`) and ends clear. The orbit there is a short leg across the bombers' line.
        -> {"ip": (x, y), "ip2": (x, y), "lane": [(x, y), ...] bends only, hold and ip excluded} or None (no such point: the interceptors keep their old shape)."""
        ex = package.extra or {}
        if ex.get("land") or ex.get("aim"):
            return None
        try:
            ba, w1, mshl, staged_ok, apt_r = self._raid_axis(package, (hold[0], hold[1]))
        except (KeyError, AttributeError):
            return None
        circles = [(cx, cy, r) for i_, cx, cy, r in self._raid_circles(package) if i_ not in ignore]          # (v0.41.267: `ignore` = sites the raid SEAD is sent against)
        for P, s_nm in self._raid_ip_points(package, w1, mshl):          # v0.41.289: nearest first, from RAID_IP_NEAR_NM (was: furthest out first, from w1)
            if dist(hold[0], hold[1], P[0], P[1]) > RAID_IP_MAX_NM * NM or any(dist(P[0], P[1], cx, cy) < r * NM for cx, cy, r in circles):
                continue
            pts = avoid_circles([Wpt("HOLD", hold[0], hold[1], 0, 0), Wpt("IP", P[0], P[1], 0, 0)], circles, RAID_IP_LANE_PTS, 1)
            xy = [(w.x, w.y) for w in pts]
            if not all(self._seg_clear(xy[i], xy[i + 1], circles) for i in range(len(xy) - 1)):
                continue
            perp = ex["brg"] + 90                                           # v0.41.289: across the bombers' line
            for sgn in (1, -1):
                P2 = offset(P[0], P[1], perp if sgn > 0 else perp + 180, RAID_IP_LEG_NM * NM)
                if not any(dist(P2[0], P2[1], cx, cy) < r * NM for cx, cy, r in circles):
                    return {"ip": P, "ip2": P2, "lane": xy[1:-1], "from_w1_nm": round(s_nm)}
        return None

    def _raid_hold_xy(self, package, geom):
        """The leashed station of a fleet raid's interceptors (the first point of the racetrack that `_leash_fleet_cap` walks clear of the SAMs): their hold point."""
        pts = [Wpt("CAP1", geom.cap1[0], geom.cap1[1], 0, 0, "", "CAPORBIT"), Wpt("CAP2", geom.cap2[0], geom.cap2[1], 0, 0)]
        self._leash_fleet_cap(pts, 0, geom.tx, geom.ty)
        return (pts[0].x, pts[0].y)

    def _raid_bend(self, pts, raided, alt_ft=20000):
        """v0.41.29: a red raid's legs bend round blue's Patriot fields (raids.PATRIOT_NM; the field it raids is the one it goes for, so not that
        one), and (v0.41.31) round the carrier group (FLEET_RAID_AVOID_NM). Only fields whose defences are standing (defense >= 0.15, the rule _place_base builds by). -> the points with turn points added."""
        # S171: the Patriot's ring against a jet at the raid's altitude (samtier.ring_nm: 40 low, 54 from 9,843 ft, 63 from 26,247 ft; measured, see samtier)
        patriot_ring_nm = samtier.ring_nm("Patriot", alt_ft)
        circles = [(b.x, b.y, patriot_ring_nm) for b in self.state.bases.values()
                   if b.kind == BaseKind.AIRFIELD and b.id != raided.id and b.defense >= 0.15 and b.id not in getattr(self, "_bend_exempt", ())]
        # v0.41.31: and round the carrier group (its escorts' SM-2s), unless the fleet is what it is raiding
        circles += [(b.x, b.y, FLEET_RAID_AVOID_NM) for b in self.state.bases.values() if b.kind == BaseKind.CARRIER and b.id != raided.id]
        if not circles or len(pts) < 2:
            return list(pts)
        wps = [Wpt("P", x, y, alt_ft, 450) for x, y in pts]
        for _ in range(4):                  # a leg straight through a big circle needs more than one turn point (two passes per call)
            n0 = len(wps)
            avoid_circles(wps, circles, 24, 1)
            if len(wps) == n0:
                break
        return [(w.x, w.y) for w in wps]

    def _layer_exempt_fields(self, ex) -> set:
        """S183 rule 2: the airfield ids whose Patriot ring a second SEAD wave does not bend round (the outer Patriot's field, `extra["layer_sites"]`)."""
        exempt = set()
        for layer_id in (ex.get("layer_sites") or []):
            layer_site = (self.state.blue_sams or {}).get(layer_id)
            if layer_site is not None:
                exempt.add(layer_site.guards)
        return exempt

    def _raid_route_lines(self, packages) -> tuple:
        """S188: [(x1, y1, x2, y2)] the lines the red raids of this mission fly BEFORE they are spawned: from each wing that flies in a raid (raiders, escorts, sweep, pooled wings) to the raid's target, bent round
        blue's Patriot fields by the same `_raid_bend` the spawner uses. A raid that is already under way at mission start flies along the same line, so it is covered. Fleet (carrier) raids have no
        land target here and are left out. The tanker track keeps `threatmap.TANKER_RAID_NM` from these lines. S189: -> (lines, sweep lines): the sweep wings' lines are a list of their own
        (`threatmap.TANKER_SWEEP_NM` / `AWACS_SWEEP_NM`: a red sweep hunts the tanker and the AWACS far from its bombers)."""
        st = self.state
        lines = []
        sweep_lines = []
        for package in packages:
            ex = package.extra or {}
            if package.objective.type != ObjectiveType.FLEET_DEFENSE or not ex.get("land") or not ex.get("dest"):
                continue
            raided = st.bases.get(package.objective.target_id)
            if raided is None:
                continue
            layer_of = ex.get("layer_of")
            if layer_of and layer_of not in getattr(self, "_layer_present", {layer_of}):
                continue                                          # S183: a second wave whose first wave is not in the mission is not built
            altitude_ft = SEAD_ALT_FT if ex.get("sead") else 20000
            wing_ids = {ex.get("bomber_wing"), ex.get("escort_wing")}
            for partner in (ex.get("pool") or []):
                wing_ids.add(partner.get("wing"))
            for partner in (ex.get("esc_pool") or []):
                wing_ids.add(partner.get("wing"))
            sweep_ids = {ex.get("sweep_wing")}
            for partner in (ex.get("sweep_pool") or []):
                sweep_ids.add(partner.get("wing"))
            wing_ids -= sweep_ids
            self._bend_exempt = self._layer_exempt_fields(ex)
            dest = (float(ex["dest"][0]), float(ex["dest"][1]))
            for wing_ids_of_kind, into in ((wing_ids, lines), (sweep_ids, sweep_lines)):
                for wing_id in sorted(w for w in wing_ids_of_kind if w):
                    field = st.assets.get(wing_id)
                    if field is None:
                        continue
                    path = self._raid_bend([(field.x, field.y), dest], raided, altitude_ft)
                    for index in range(len(path) - 1):
                        into.append((path[index][0], path[index][1], path[index + 1][0], path[index + 1][1]))
        self._bend_exempt = set()
        return lines, sweep_lines

    def _face_patriots_to_raid(self, route, package_routes) -> None:
        """S179c (XO 2026-11-24): every blue field Patriot within reach of a red raid's route turns to face the part of the route it can reach. A DCS Patriot
        sees and shoots only inside its radar's sector (about 45 degrees either side, measured), and the builder faces it to the nearest enemy fighter field,
        so raiders passed a neighbouring field's Patriot on its blind side. A site a SEAD raid goes for keeps facing its own raid; a site already turned for
        an earlier raid of this mission keeps that facing. Only headings change: no unit moves."""
        routes = [list(route)]
        for package_route in (package_routes or []):
            routes.append(list(package_route))
        for field_groups in self.base_ad.values():
            group = field_groups.get("pat")
            if group is None or group.id in self._patriot_faced:
                continue
            radar = None
            for unit in group.units:
                if unit.type == "Patriot str":
                    radar = unit
            if radar is None:
                continue
            # the mean bearing of the route points within the Patriot's reach, sampled every PATRIOT_FACE_STEP_M along each leg
            sum_north = 0.0
            sum_east = 0.0
            samples = 0
            for one_route in routes:
                for index in range(len(one_route) - 1):
                    start = one_route[index]
                    end = one_route[index + 1]
                    steps = max(1, int(dist(start[0], start[1], end[0], end[1]) / PATRIOT_FACE_STEP_M))
                    for step in range(steps + 1):
                        x = start[0] + (end[0] - start[0]) * step / steps
                        y = start[1] + (end[1] - start[1]) * step / steps
                        if dist(radar.position.x, radar.position.y, x, y) > PATRIOT_FACE_NM * NM:
                            continue
                        angle = math.radians(bearing(radar.position.x, radar.position.y, x, y))
                        sum_north += math.cos(angle)
                        sum_east += math.sin(angle)
                        samples += 1
            if samples == 0:
                continue
            facing = math.degrees(math.atan2(sum_east, sum_north)) % 360
            for unit in group.units:
                unit.heading = facing
            self._patriot_faced[group.id] = "cover"

    def _raid_launch(self, package, station, w1=None):
        """v0.41.248: where a raid on the FLEET fires from: on the raid's bearing, RAID_LAUNCH_OUT_NM beyond the blue CAP `station`, not closer than RAID_LAUNCH_MIN_NM
        to the carrier, not past the route's outer point `w1`. None for a land raid. The raid's own route and the CAP's engage circle (so the fighters may fight up to
        the launch point) both use it."""
        ex = package.extra or {}
        cv = self.state.bases.get(package.objective.target_id)
        if ex.get("land") or ex.get("aim") or cv is None or cv.kind != BaseKind.CARRIER:
            return None
        dx, dy = ex.get("dest") or (cv.x, cv.y)
        if w1 is None:
            ba = self.state.assets[ex["bomber_wing"]]
            w1 = offset(dx, dy, ex["brg"], min(220 * NM, 0.9 * dist(ba.x, ba.y, dx, dy)))
        d_l = max(dist(station[0], station[1], dx, dy) + RAID_LAUNCH_OUT_NM * NM, RAID_LAUNCH_MIN_NM * NM)
        d_l = min(d_l, max(dist(*w1, dx, dy) - 5 * NM, RAID_LAUNCH_MIN_NM * NM * 0.5))
        return offset(dx, dy, ex["brg"], d_l)

    def _raid_dests(self, packages) -> list:
        """v0.41.220: where each raid scramble's raiders are going (the field, supply site, garrison or sector: `extra["dest"]`, else the field itself), for the
        packages that are raid scrambles (FLEET_DEFENSE with a raid in `extra`)."""
        out = []
        for p in packages:
            if p.objective.type != ObjectiveType.FLEET_DEFENSE or not p.extra or p.objective.target_id not in self.state.bases:
                continue
            c = self.state.bases[p.objective.target_id]
            d_ = p.extra.get("dest") or (c.x, c.y)
            if all(dist(d_[0], d_[1], q[0], q[1]) > 1.0 for q in out):
                out.append((float(d_[0]), float(d_[1])))
        return out

    def _raid_cover_bases(self, packages) -> dict:
        """v0.41.220 (XO 2026-10-31: a raid target was built but the base's SAMs and nearby sites were not): {base id: (x, y)} of every field whose live Patriot
        (PATRIOT_NM) or HAWK (HAWK_NM) covers a raid scramble's target, the point being what `_place_base` measures the reach from. The war sim and the raid gate
        already count these fields (`raids.covering_fields`); the mission now builds them, nearest first, at most COVER_FIELDS_MAX per raid."""
        from .raids import covering_fields
        out = {}
        for x, y in self._raid_dests(packages):
            for b in covering_fields(self.state, x, y)[:COVER_FIELDS_MAX]:
                out.setdefault(b.id, (x, y))
        return out

    def _raid_cap(self, package, f) -> bool:
        """v0.41.28: an AI fighter of a raid intercept (FLEET_DEFENSE, not a support CAP): TARCAP rules for its route and engage circle."""
        return (package.objective.type == ObjectiveType.FLEET_DEFENSE and f.role == Role.CAP and not f.tag
                and (not f.is_player or self.o.player_is_ai) and package.objective.target_id in self.state.bases)

    def _spawn_reactive(self, package, extras, tx, ty, tot_s, geom, manifest, despawn) -> None:
        o, st, d = self.o, self.state, self.d
        if not o.reactive:
            return
        rr = random.Random(self.seed_code + ":react")
        fight = {Role.CAP, Role.TARCAP, Role.ESCORT, Role.SWEEP}
        pkgs = [package] + list(extras)
        blue_f = sum(f.count for pk in pkgs for f in pk.flights if f.role in fight and not f.tag)
        used = {}
        for g in manifest.groups:
            if g["kind"] == "enemy_air":
                used[g["ref"]] = used.get(g["ref"], 0) + len(g["units"])
        base_n = sum(used.values())
        fleet_obj = package.objective.type in (ObjectiveType.BARCAP, ObjectiveType.FLEET_DEFENSE)
        unseen_ = not getattr(self, "_detect_full", True)                               # v0.41.346 (Phase 7a): an unseen package (detection.cast = "barcap") draws no red reactive pair (blue's pairs below are unchanged)
        picks = reactive.plan_red(st, d, rr, tx, ty, base_n, blue_f, used, ENEMY_FIGHTERS, bearing, self._hold_drawn) if not (fleet_obj or unseen_) else []
        skill = getattr(Skill, ai_skill(self.o, "red", d), Skill.High)
        def pt(x, y):
            return mapping.Point(x, y, self.t)
        alt, spd = 22000 * FT, 400 * KPH
        placed_red, seen_src = 0, set()
        for k, pk in enumerate(picks, 1):
            if pk["size"] > self._units_room():
                self.warns.append("enemy reinforcements left out to stay under the unit limit")
                break
            a = st.assets[pk["base"]]
            ap = self.t.airports.get(a.airport) if a.airport else None
            if ap is None:
                continue
            cls = getattr(planes, pk["type"])
            load = enemy_cap_loadout(pk["type"])
            g, how_ = self._alert_group(self.red, f"Reinforce {k}", cls, ap, task.CAP, None, pk["size"], (tx, ty))
            self._alerts[-1]["sq"] = pk.get("sq", "")
            if how_ == "ramp":
                g.add_trigger_action(task.StartCommand())
                g.uncontrolled = True
            trig = triggers.TriggerOnce(comment=f"reinforce {g.name}")
            delay = int(rr.uniform(60, 240))
            if any(fl.role == Role.CAS for fl in package.flights):
                trig.add_condition(condition.TimeAfter(max(5, int(tot_s - 120 - 90 - pk["nm"] * NM / (430 * 0.514444))) + delay))
            else:
                zx_, zy_, zr_ = self._field_zone(a, tx, ty)
                zone = self.m.triggers.add_triggerzone(pt(zx_, zy_), zr_ * NM, True, f"reinforce {a.id} {k}")
                trig.add_condition(condition.PartOfCoalitionInZone("blue", zone.id))
                trig.add_condition(condition.TimeAfter(delay))
            trig.add_action(action.SetFlag(self._alerts[-1]["f"]) if how_ == "rwy" else action.AITaskPush(g.id, 1))
            if how_ == "ramp":
                trig.add_action(action.SetFlag(self._alerts[-1]["f"]))
            self.m.triggerrules.triggers.append(trig)
            ct = task.ControlledTask(task.OrbitAction(int(alt), int(spd)))
            ct.stop_after_time(int(tot_s + 3600))
            (ix_, iy_), _why = scramble.red_station(st, (a.x, a.y), tx, ty)              # v0.41.91: a defensive station, then home
            g.add_waypoint(pt(ix_, iy_), alt, spd, "INTERCEPT").tasks.append(ct)
            self._land_home(g, ap)
            self._limit_engage(g, o.enemy_cap_engage_nm)
            self._commit_register("red", g, blue_commit.red_reach_nm(pk["type"]), 0, tot_s + 3600)      # S160: a red raid-defence pair commits once airborne
            names = []
            for j, u in enumerate(g.units, 1):
                u.name = self._red_unit_name(f"ENM-{a.id}-R{k}-{j}"); u.pylons = copy.deepcopy(load); names.append(u.name); self._note_jam(u)
            g.set_skill(skill)
            if o.enemy_unlimited_fuel:
                g.points[0].tasks.append(task.SetUnlimitedFuelCommand(True))
            manifest.add("enemy_air", a.id, names, ac=pk["type"], grp=g.name)
            placed_red += pk["size"]
            if a.id not in seen_src:
                seen_src.add(a.id)
                self._intel.append(f"Enemy fighters at {self._short(a.name)} ({reactive.compass(pk['brg'])} of the target) are within reach of the target area and may be sent to reinforce.")

        # ---- blue alert pairs ---------------------------------------------------------------------------------------------------
        raid_x = next((x for x in extras if x.objective.type == ObjectiveType.FLEET_DEFENSE), None)
        self._blue_callins(package, raid_x, fleet_obj, tx, ty, tot_s)
        n_pairs = reactive.blue_pairs(rr, base_n + placed_red, blue_f, fleet_obj, raid_x is not None)
        if not n_pairs:
            return
        dpt = (tx, ty) if (fleet_obj or raid_x is None) else self._target_xy(raid_x)
        committed = {}
        for f_, _g in self.flight_groups:
            committed[f_.squadron_id] = committed.get(f_.squadron_id, 0) + f_.count
        srcs = reactive.blue_sources(st, AIRCRAFT, fight, committed, *dpt)
        taken = {(g_.name) for g_ in getattr(self.usa, "plane_group", [])}
        for k in range(n_pairs):
            if not srcs:
                break
            sq, base, nm, free = srcs[0]
            if 2 > self._units_room():
                self.warns.append("blue alert aircraft left out to stay under the unit limit")
                break
            if base.kind == BaseKind.CARRIER:
                carrier = self.ship.get(base.id)
                if carrier is None:
                    srcs = srcs[1:]
                    continue
            elif base.id not in self.apt:
                self._place_base(base, tx, ty)
            spec = AIRCRAFT[sq.aircraft]
            fno = next((n for n in range(9, 0, -1) if f"{sq.callsign} {n}" not in taken), None)
            if fno is None:
                break
            label = f"{sq.callsign} {fno}"
            taken.add(label)
            if base.kind == BaseKind.CARRIER:            # hidden until called, then on the catapult (the same queue as a runway)
                g = self.m.flight_group_from_unit(self.usa, label, spec.dcs_type, self.ship[base.id], maintask=task.CAP, start_type=StartType.Runway, group_size=2)
                g.late_activation = True
                how_ = "rwy"
                self._note_alert(label, base.name, spec.dcs_type)
                self._rwyq.append({"g": label, "f": self._flag_n, "b": f"carrier:{base.id}"})
            else:
                g, how_ = self._alert_group(self.usa, label, spec.dcs_type, self.apt[base.id], task.CAP, None, 2, dpt)
            if how_ == "ramp":
                g.add_trigger_action(task.StartCommand())
                g.uncontrolled = True
            trig = triggers.TriggerOnce(comment=f"alert {label}")
            if fleet_obj or raid_x is not None:
                zone = self.m.triggers.add_triggerzone(pt(*dpt), 120 * NM, True, f"alert {label}")
                trig.add_condition(condition.PartOfCoalitionInZone("red", zone.id))
            else:
                trig.add_condition(condition.TimeAfter(max(5, int(tot_s - 240 - nm * NM / (420 * 0.514444)))))
            trig.add_action(action.SetFlag(self._alerts[-1]["f"]) if how_ == "rwy" else action.AITaskPush(g.id, 1))
            if how_ == "ramp":
                trig.add_action(action.SetFlag(self._alerts[-1]["f"]))
            self.m.triggerrules.triggers.append(trig)
            p_ = spec.profile
            ct = task.ControlledTask(task.OrbitAction(int(p_.cap_alt_ft * FT), int(p_.cap_kts * KPH)))
            ct.stop_after_time(int(tot_s + o.cap_minutes * 60))
            sx_, sy_ = scramble.blue_station(st, dpt[0], dpt[1], scramble.raid_origin(st, raid_x or package, dpt[0], dpt[1]))[0]    # v0.41.91: forward, under our own cover
            g.add_waypoint(pt(sx_, sy_), p_.cap_alt_ft * FT, p_.cap_kts * KPH, "CAP").tasks.append(ct)
            self._limit_engage(g, o.friendly_cap_engage_nm, (tot_s + (o.fighter_engage_minutes + 5) * 60) if o.fighter_engage_minutes > 0 else None)
            if base.kind == BaseKind.AIRFIELD:
                g.land_at(self.apt[base.id])
            else:
                rtb = g.add_waypoint(pt(base.x, base.y), 600, 300 * KPH, "RTB")
                rtb.type, rtb.action = "Land", PointAction.Landing
                rtb.link_unit = self.ship[base.id].units[0].id          # S264b: both fields, as the Mission Editor writes a carrier landing (pydcs: helipad_id)
                rtb.helipad_id = self.ship[base.id].units[0].id
            cs = callsigns.apply(g, sq.callsign, fno, callsigns.table(sq.aircraft))
            load = self.lo.for_role(sq.aircraft, Role.CAP)
            names = []
            for i, u in enumerate(g.units):
                u.name = cs[i]; u.pylons = copy.deepcopy(load); names.append(u.name); self._ulabels[u.name] = u.name.upper(); self._note_jam(u)
            g.set_skill(getattr(Skill, ai_skill(self.o, "blue", self.d), Skill.High))
            # TOWERFREQ: a fixed 130.0 was Gudauta Tower's; the radio plan's shared channel, given when the plan is made if it is not there yet
            others_mhz = getattr(self, "_others_mhz", None)
            if others_mhz is None:
                g.set_frequency(130.0)
                getattr(self, "_waiting_for_channel", []).append(g)
            else:
                g.set_frequency(others_mhz)
            manifest.add("friendly", f"alert_{sq.id}_{fno}", names, squadron=sq.id, callsign=label, player=False)
            if self.o.ai_despawn_on_land:
                despawn.extend(names)
            committed[sq.id] = committed.get(sq.id, 0) + 2
            from .mission_builder import cover_reach_nm          # lazy: the builder module imports this one
            self._commit_register("blue", g, cover_reach_nm(sq.aircraft), 0, tot_s + o.cap_minutes * 60)      # S160: a blue alert pair commits once airborne
            srcs = reactive.blue_sources(st, AIRCRAFT, fight, committed, *dpt)
            alert_line = f"Alert fighters of {sq.name} ({self._short(base.name)}) are on cockpit alert and may launch to help."
            if alert_line not in self._intel:              # one line per squadron: two alert pairs of one squadron printed it twice
                self._intel.append(alert_line)
                self._own_intel.append(alert_line)         # RADIOFACTS: our own fighters, no threat

    def _raid_cap_station(self, package, geom, wps) -> None:
        """v0.41.114 (XO 2026-10-22, the Kobuleti run): a raid scramble's CAP racetrack sat on the line from the PLAYER's base to the target (37 nm west of the
        field over the sea, 32 nm off the raid's way in). It now sits where an alert pair would: up the raid's way in, as far forward as our own air defence
        still covers it and clear of red's SAM rings (scramble.blue_station). Land fields only: the carrier keeps its old geometry."""
        st = self.state
        tb = st.bases.get(package.objective.target_id)
        k1 = next((i for i, w in enumerate(wps) if w.action == "CAPORBIT"), None)
        if k1 is None or k1 + 1 >= len(wps):
            return
        tx, ty = geom.tx, geom.ty
        if tb is None or tb.kind != BaseKind.AIRFIELD:
            self._leash_fleet_cap(wps, k1, tx, ty)
            return
        (sx, sy), _why = scramble.blue_station(st, tx, ty, scramble.raid_origin(st, package, tx, ty))
        leg = max(dist(wps[k1].x, wps[k1].y, wps[k1 + 1].x, wps[k1 + 1].y), 5 * NM)
        wps[k1].x, wps[k1].y = sx, sy
        wps[k1 + 1].x, wps[k1 + 1].y = offset(sx, sy, bearing(sx, sy, tx, ty) + 90, leg)

    def _leash_fleet_cap(self, wps, k1, tx, ty) -> None:
        """v0.41.255 (XO 2026-11-03, the carrier-raid run: the Tomcats' racetrack ended 17 nm from the Sukhumi SA-10 and the CAP flew in its reach).
        The fleet raid's CAP racetrack is walked back toward the fleet, 2 nm at a time, until both ends are clear of live SA-10s and SAM rings
        (scramble.clear_for_station). Same orbit leg and heading; no clear spot = left as is. Judgment call: the 45 nm SA-10 figure is SQE's own station margin."""
        a, b = wps[k1], wps[k1 + 1]
        leg_b, leg_d = bearing(a.x, a.y, b.x, b.y), dist(a.x, a.y, b.x, b.y)
        home_b = bearing(a.x, a.y, tx, ty)
        d0 = dist(a.x, a.y, tx, ty)
        for step in range(0, int(d0 / (2 * NM)) + 1):
            x, y = offset(a.x, a.y, home_b, step * 2 * NM)
            x2, y2 = offset(x, y, leg_b, leg_d)
            if scramble.clear_for_station(self.state, x, y) and scramble.clear_for_station(self.state, x2, y2):
                break
        else:
            return
        a.x, a.y, b.x, b.y = x, y, x2, y2

    def _blue_callins(self, package, raid_x, fleet_obj, tx, ty, tot_s) -> None:
        """v0.41.112 (XO 2026-10-22): the base-BARCAP call-in, blue side. In a defensive mission (a raid on blue, or the fleet under attack) the blue
        base and carrier BARCAPs that can reach the hotspot (where the alert pairs would station themselves) are called to it when red comes within
        120 nm of the target (the alert pairs' own trigger), stay a while, then fly back to their station until their shift ends. Same Lua call as
        red's (red_air_picture.py): the route has a hotspot leg AFTER the home leg, a SwitchWaypoint jumps the pair onto it."""
        if not (fleet_obj or raid_x is not None):
            return
        st, o = self.state, self.o
        dpt = (tx, ty) if (fleet_obj or raid_x is None) else self._target_xy(raid_x)
        (hx, hy), _why = scramble.blue_station(st, dpt[0], dpt[1], scramble.raid_origin(st, raid_x or package, dpt[0], dpt[1]))
        calls = []
        for f, g in list(self.flight_groups):
            if f.tag not in BLUE_CALLIN_TAGS or f.is_player or len(g.points) < 3:
                continue
            c1 = next((p_ for p_ in g.points if p_.name == "CAP1"), None)
            c2 = next((p_ for p_ in g.points if p_.name == "CAP2"), None)
            ct = next((t_ for t_ in (c1.tasks if c1 is not None else []) if isinstance(t_, task.ControlledTask)), None)
            if c2 is None or ct is None:
                continue
            sx, sy = c1.position.x, c1.position.y
            reach = BLUE_CALLIN_CV_NM if f.tag == "CARRIER_BARCAP" else CALLIN_REACH_NM
            if not (CALLIN_MIN_NM <= dist(sx, sy, hx, hy) / NM <= reach):
                continue
            sc = ct.params.get("stopCondition", {})
            end_s = int(sc.get("time", tot_s + o.cap_minutes * 60))
            if sc.get("userFlag"):
                bf_ = int(sc["userFlag"])
            else:                                                  # a relief has no watch flag of its own: one that is never set
                self._flag_n += 1
                bf_ = self._flag_n
            base = st.bases[f.base_id]
            alt, spd = c1.alt, c1.speed * 3.6                      # pydcs keeps the speed in m/s; _arm_callin takes km/h
            n0 = len(self._hot_calls)
            def blue_lands_home(g_, b_=base):
                return self._blue_back_home(g_, b_)
            self._arm_callin(g, None, (sx, sy), (hx, hy), SUPPORT_CAP_ZONE_NM, alt, spd, end_s, tot_s, bf_, {}, tx, ty,
                             cap2=(c2.position.x, c2.position.y), land=blue_lands_home)
            calls.append(self._hot_calls.pop())
            assert len(self._hot_calls) == n0
        if not calls:
            return
        def pt(x, y):
            return mapping.Point(x, y, self.t)
        if not self._callin_lua:
            t0 = triggers.TriggerOnce(comment="define SQE_CALLIN")
            t0.add_condition(condition.TimeAfter(1))
            t0.add_action(action.DoScript(String(CALLIN_LUA)))
            self.m.triggerrules.triggers.append(t0)
            self._callin_lua = True
        t1 = triggers.TriggerOnce(comment="call in the blue patrols")
        zone = self.m.triggers.add_triggerzone(pt(*dpt), 120 * NM, True, "callin blue")
        t1.add_condition(condition.PartOfCoalitionInZone("red", zone.id))
        t1.add_condition(condition.TimeAfter(CALLIN_LUA_DELAY_S))
        for c in calls:
            t1.add_action(action.DoScript(String(self._callin_call(c))))
        self.m.triggerrules.triggers.append(t1)

    def _blue_back_home(self, g, base) -> None:
        """The second way home of a called-in blue patrol (after its shift): the field's landing, or its recovery entry point when this base type
        skips landings; the boat's deck. The recovery net of the first home leg still covers the group."""
        def pt(x, y):
            return mapping.Point(x, y, self.t)
        if base.kind == BaseKind.AIRFIELD:
            if self._skip_landing(base):
                lp_ = g.points[-1].position
                rx_, ry_ = offset(base.x, base.y, bearing(base.x, base.y, lp_.x, lp_.y), 8 * NM)
                rcv = g.add_waypoint(pt(rx_, ry_), 3000 * FT, 300 * KPH, "RCV")
                rcv.tasks.append(task.RunScript(f"SQE_RECOVER('{g.name}')"))
            else:
                g.land_at(self.apt[base.id])
        else:
            rtb = g.add_waypoint(pt(base.x, base.y), 600, 300 * KPH, "RTB")
            rtb.type, rtb.action = "Land", PointAction.Landing
            rtb.link_unit = self.ship[base.id].units[0].id          # S264b: both fields, as the Mission Editor writes a carrier landing (pydcs: helipad_id)
            rtb.helipad_id = self.ship[base.id].units[0].id

    # ---- what the raiders are going for: the friendly garrison, supply site or troops they will bomb ---------------------------
    def _place_buildings(self, country, aim, kind, cx, cy, hdg, scale=1.0, variant=""):
        """v0.41.192 (XO 2026-10-29: a fuel farm or depot is buildings, not trucks): the static buildings of a supply site, for either side. Returns their
        unit names `<aim>|b<n>` (the debrief reports a static's death by its UNIT name, so the unit is named, not only the group). `scale` < 1 leaves out
        some of them (a site already damaged); at least one stays."""
        parts = supply_parts(kind, variant)
        n = max(1, round(len(parts) * scale)) if parts else 0
        names = []
        from . import road_front, theatres
        rh = road_front.heading_at(theatres.active(), cx, cy) if n else None     # v0.41.259 (XO 2026-11-03): the buildings stand in one block beside the road, not on it
        bx, by = cx, cy
        side = 1
        if rh is not None:
            side = 1 if zlib.crc32(aim.encode()) % 2 == 0 else -1                # one side per site, the same every build
            bx, by = offset(cx, cy, rh + 90 * side, ROAD_OFF_M)
            if not seac.site_ok(bx, by):                                         # that side is sea or water: the other side
                side = -side
                bx, by = offset(cx, cy, rh + 90 * side, ROAD_OFF_M)
            if not seac.site_ok(bx, by):
                rh = None
        ring = BUILDING_GAP_M / (2 * math.sin(math.pi / n)) if n > 1 else 0.0      # v0.41.295: the old ring, kept as the last fallback
        # v0.41.376 (XO musing 2, S10): rows, not a ring. u runs along the road (`rh`, else `hdg`), v away from it. See SITE_LAYOUT.
        axis = rh if rh is not None else hdg
        away = axis + 90 * side
        lay = SITE_LAYOUT.get(variant) or SITE_LAYOUT.get(kind) or []
        def at(ox, oy, u, v):
            x, y = offset(ox, oy, axis if u >= 0 else axis + 180, abs(u))
            return offset(x, y, away if v >= 0 else away + 180, abs(v))
        spots = None
        if len(lay) >= n:
            cands = [(bx, by)] + [offset(bx, by, ang, rad) for rad in (60.0, 120.0, 200.0, 300.0) for ang in range(0, 360, 45)]      # not in the water: the whole layout moves, never squeezed
            for ox, oy in cands:
                cand = [at(ox, oy, u, v) for u, v in lay[:n]]
                if all(seac.site_ok(x, y) for x, y in cand):
                    spots = cand
                    break
        if spots is None:                                                          # nothing fits: the old ring, as before
            spots = [offset(bx, by, k * (360 / n) + hdg, ring) for k in range(n)]
            if not all(seac.site_ok(x, y) for x, y in spots):
                for ang in range(0, 360, 45):
                    bx2, by2 = offset(bx, by, ang, ring + 30.0)
                    cand = [offset(bx2, by2, k * (360 / n) + hdg, ring) for k in range(n)]
                    if all(seac.site_ok(x, y) for x, y in cand):
                        spots = cand
                        break
        for k, vt in enumerate(parts[:n]):
            x, y = spots[k]
            nm = f"{aim}|b{k + 1}"          # b: never clashes with a guard vehicle `<aim>|<n>` in the same site
            sg = self.m.static_group(country, nm, vt, mapping.Point(x, y, self.t), heading=hdg + (k * 37 % 61 - 30))      # a little turn per building, so a site does not look like a parade
            sg.units[0].name = nm
            names.append(nm)
            self._bld_xy.setdefault(aim, []).append((x, y))          # v0.41.309: where each building stands, for the SLAM-ER aim points
            self._bld_kind.setdefault(aim, []).append(vt.id)         # TGTKIND: what each building is, same order (the kneeboard names the lettered ones)
        return names

    def _spawn_raid_target(self, package, base, aim, dx, dy, manifest):
        """Put the thing under attack on the map: a field's garrison, a fuel farm / depot, or a column of friendly troops. They are what the
        raiders bomb, so the intercepting player sees what is at stake. Small groups (a handful of vehicles or statics)."""
        from . import raids, ground
        st, d, r = self.state, self.d, self.vrng
        kind = raids.aim_kind(aim)
        def pt(x, y):
            return mapping.Point(x, y, self.t)
        if kind == "sam":                               # S36b: the SAM site under SEAD attack is already on the map (the field's batteries)
            return
        if kind == "supply":
            a = st.blue_assets[aim]
            names = self._place_buildings(self.usa, aim, a.kind, a.x, a.y, r.randint(0, 359), variant=a.variant)
            manifest.add("blue_site", aim, names, label=a.name, health_before=a.health)          # v0.41.241: the debrief reads the buildings back
            self._supply_built.add(aim)
            return
        if kind == "sector":
            i = int(aim.split(":")[1])
            sc = max(0.5, min(1.5, ground.blue_strength(st, i) / 50.0))
            comp = [("M_1_Abrams", r.randint(1, 2)), ("M_2_Bradley", r.randint(1, 2)), ("M1043_HMMWV_Armament", 1), ("M1097_Avenger", 1)]
            scale, label, head = sc, st.ground["names"][i], r.randint(0, 359)
        else:
            gar = st.blue_assets.get(aim if kind == "garrison" else f"bgar_{base.id}")
            if gar is None or gar.destroyed:
                return
            comp = [("M_1_Abrams", r.randint(1, 2)), ("M_2_Bradley", r.randint(1, 2)), ("Vulcan", 1), ("M1097_Avenger", 1), ("M_818", 1)]
            scale, label, head = d.blue_garrison_size * max(0.5, gar.health), gar.name, r.randint(0, 359)
            aim = gar.id
            dx, dy = gar.x, gar.y
        g = self._platoon(self.usa, f"Friendly {label}", comp, dx, dy, head, F.Star if kind != "sector" else F.Line, scale=scale)
        if g is None:
            return
        self._ground_orders(g)                          # v0.41.39
        names = []
        for k, u in enumerate(g.units, 1):
            u.name = f"{aim}|{k}"; names.append(u.name)
        manifest.add("blue_site", aim, names, label=label, health_before=(st.blue_assets[aim].health if aim in st.blue_assets else None))

    @staticmethod
    def _arm_pts(path, dx, dy, fx=None, fy=None, ring_nm=None):
        """The raid's way in without the points near the field (inside ARM_LAUNCH_NM + 10, or `ring_nm` + 10 for a Kh-59M raid, S48): the SEAD / DEAD flights and the gate use these. With (fx, fy), the
        points near that other field are dropped too (a SEAD group for a neighbouring battery)."""
        pts = list(path[:-1])
        ring_ = ARM_LAUNCH_NM if ring_nm is None else ring_nm
        def near(q):
            return dist(*q, dx, dy) <= (ring_ + 10) * NM or (fx is not None and dist(*q, fx, fy) <= (ring_ + 10) * NM)
        while len(pts) > 1 and near(pts[-1]):
            pts.pop()
        return pts

    def _raid_asm_triggers(self, asm, path, pt) -> None:
        """v0.41.277 (XO 2026-11-04: "no push until everybody is up"): one trigger per staged group. Its flag is set when the group's planned leave time has passed AND every group
        that took off has a unit inside the marshal circle (conditions in one trigger are all required). A second trigger sets the same flag RAID_ASM_MAX_S after the planned
        time, so a group that never gets off the ground cannot hold the raid until its fuel is gone."""
        if not asm["groups"]:
            return
        zone = self.m.triggers.add_triggerzone(pt(*path[0]), RAID_ASM_ZONE_NM * NM, True, "raid marshal")
        for name_, g_, flag_, leave_ in asm["groups"]:
            tr = triggers.TriggerOnce(comment=f"raid {name_} pushes: planned time and everybody up")
            tr.add_condition(condition.TimeAfter(int(leave_)))
            for gu in asm["up"]:
                tr.add_condition(condition.PartOfGroupInZone(gu.id, zone.id))
            tr.add_action(action.SetFlag(flag_))
            self.m.triggerrules.triggers.append(tr)
            t2 = triggers.TriggerOnce(comment=f"raid {name_} pushes: the wait is over")
            t2.add_condition(condition.TimeAfter(int(leave_ + RAID_ASM_MAX_S)))
            t2.add_action(action.SetFlag(flag_))
            self.m.triggerrules.triggers.append(t2)

    def _raid_clock_prep(self, package, sx_, sy_, tot_s) -> None:
        """v0.41.280: the fleet raid's push time, known BEFORE the interceptors are built (they are built first, the raiders after). It repeats the first half of `_spawn_raid`
        (marshal, lane, launch point, assembly plan) without building anything, and draws the raid's arrival jitter here so `_spawn_raid` uses the same number. Stores
        `self._rclock[package.id] = {"t_leave", "mshl", "u"}`; nothing when the package is not a staged fleet raid (the interceptors then keep their head start)."""
        ex = package.extra or {}
        try:
            cvb = self.state.bases[package.objective.target_id]
            station = (sx_, sy_)
            aim = ex.get("aim", "") or ""
            if ex.get("land") or aim or self.ship.get(cvb.id) is None or not ex.get("bomber_wing"):
                return
            dx, dy = (ex.get("dest") or (cvb.x, cvb.y))
            ba, w1, mshl, staged_ok, apt_r = self._raid_axis(package, station)
            V = RAID_MPS
            u = self.vrng.uniform(60, 150)
            if not hasattr(self, "_rclock"):
                self._rclock = {}
            self._rclock[package.id] = {"u": u, "mshl": mshl, "t_leave": None}
            arrive = tot_s + u
            lane = [mshl, offset(*mshl, bearing(*mshl, *(w1 if dist(*mshl, *w1) > 15 * NM else station)), RAID_PUSH_NM * NM)]
            if dist(*mshl, dx, dy) > dist(*w1, dx, dy) + 15 * NM:
                lane.append(w1)
            launch = self._raid_launch(package, station, w1)
            path = self._raid_bend(lane, cvb, 30000) + [launch]          # a fleet raid flies at 30,000 ft (S171)
            L = sum(dist(*path[i], *path[i + 1]) for i in range(len(path) - 1))
            stg = self._raid_stage(ex, ba, path, arrive, V, dx, dy, L) if staged_ok else None
            self._rclock[package.id]["t_leave"] = stg["T_push"] if stg else arrive - L / V
        except (KeyError, AttributeError, TypeError, IndexError):
            return

    # ---- bomber raid on the fleet: already en route from the first second, along a real path from their base ----------------
    def _blue_e3_group(self):
        """The E-3's group in this mission, or None (no AWACS on station, or the carrier's E-2C only)."""
        for country in self.m.coalition["blue"].countries.values():
            for group in country.plane_group:
                if group.units and group.units[0].type == "E-3A":
                    return group
        return None

    def _spawn_awacs_dash(self, package, tot_s, manifest):
        """S181 P3b: the MiG-31 / MiG-25PD dash that rides with this raid (`raids.plan_awacs_dash`): high and fast from its field straight at the E-3's station, so that it is
        AWACS_DASH_LAUNCH_NM from the station AWACS_DASH_LEAD_S before the raid's time over target; it attacks the E-3's group (an AttackGroup task, when the E-3 is in the mission,
        else a fighter sweep through the station), then flies home. Late-activated when it would start before the mission does. The player's own flight is never scripted by this."""
        dash = (package.extra or {}).get("awacs_dash")
        if not dash:
            return
        field = self.state.assets.get(dash.get("wing", ""))
        cls = getattr(planes, str(dash.get("type", "")), None)
        if field is None or cls is None:
            return
        sx, sy = float(dash["station"][0]), float(dash["station"][1])
        speed_ms = AWACS_DASH_KPH / 3.6
        alt = AWACS_DASH_ALT_FT * FT
        launch = offset(sx, sy, bearing(sx, sy, field.x, field.y), AWACS_DASH_LAUNCH_NM * NM)
        arrive_s = max(60.0, float(tot_s) - AWACS_DASH_LEAD_S)
        to_launch = dist(field.x, field.y, launch[0], launch[1])
        start_s = arrive_s - to_launch / speed_ms
        # with no time to fly in from its field, it still starts over its field (at the mission's start) and arrives late, like a raid with no time to hold;
        # it is never placed part-way, inside blue's SAM and ship rings (server run 2026-11-27: a pair placed 25 km short of its launch point died to SM-2ER in 3 minutes)
        start = (field.x, field.y)
        if start_s < 0:
            start_s = 0.0

        def pt(x, y):
            return mapping.Point(x, y, self.t)

        name = f"Raid Dash {package.number}"
        g = self.m.flight_group_inflight(self.red, name, cls, pt(*start), int(alt), int(AWACS_DASH_KPH), task.FighterSweep, group_size=int(dash.get("n", 2)))
        # on the way in it only shoots back: the sweep's own "engage any fighter" task goes (server run 2026-11-27: the pair fought every F-16 it met and never reached the E-3)
        kept_tasks = []
        for first_task in g.points[0].tasks:
            if getattr(first_task, "Id", "") != "EngageTargets":
                kept_tasks.append(first_task)
        g.points[0].tasks = kept_tasks
        g.points[0].tasks.append(task.OptROE(task.OptROE.Values.ReturnFire))
        g.points[0].tasks.append(task.OptRTBOnBingoFuel(True))
        e3 = self._blue_e3_group()
        g.add_waypoint(pt(*launch), int(alt), int(AWACS_DASH_KPH), "LAUNCH")
        # at its launch point it opens fire, at the E-3 when it is in the mission (else at whatever it meets on the way through the station)
        g.points[-1].tasks.append(task.OptROE(task.OptROE.Values.OpenFire))
        if e3 is not None:
            g.points[-1].tasks.append(task.AttackGroup(e3.id))
        else:
            g.points[-1].tasks.append(task.EngageTargets(int(AWACS_DASH_LAUNCH_NM * NM), [task.Targets.All.Air]))
        g.add_waypoint(pt(sx, sy), int(alt), int(AWACS_DASH_KPH), "STN")
        g.add_waypoint(pt(field.x, field.y), int(alt), int(AWACS_DASH_HOME_KPH), "RTB")
        load = enemy_cap_loadout(dash["type"])
        names = []
        for k, u in enumerate(g.units, 1):
            u.name = self._red_unit_name(f"RAID-D{package.number}-{k}")
            u.pylons = copy.deepcopy(load)
            names.append(u.name)
            self._note_jam(u)
        g.set_skill(getattr(Skill, ai_skill(self.o, "red", self.d), Skill.High))
        if start_s >= 30:
            self._late(g, start_s)
        manifest.add("enemy_air", field.id, names, ac=dash["type"])          # charged to its own wing and type

    def _raid_alert_points(self, package, launch) -> list:
        """RAIDALERT: the red sea patrols' stations. On the raid's bearing, halfway between the bombers' launch point and blue's intercept point (`_rsp`; RAID_IP_NEAR_NM out when
        there is none), one per booked station, RAID_ALERT_SPREAD_NM apart across the bearing. A station inside blue's cover (`blue_commit.blue_sam_circles`: SAM rings and the carrier
        groups, with their margin; the fleet keep-out CAP_FLEET_KEEPOUT_NM) is walked out along the bearing, 2 nm at a time, up to 60 nm; still inside: None for that station.
        -> [(x, y) or None] for stations 1, 2..."""
        from . import redair
        from .red_air_picture import CAP_FLEET_KEEPOUT_NM
        from .support_caps import RAID_ALERT_SPREAD_NM
        ex = package.extra or {}
        cv = self.state.bases[package.objective.target_id]
        dx, dy = ex.get("dest") or (cv.x, cv.y)
        brg = float(ex["brg"])
        launch_d = dist(dx, dy, launch[0], launch[1])
        ip_d = RAID_IP_NEAR_NM * NM
        ip_ = ((getattr(self, "_rsp", {}) or {}).get(package.id) or {}).get("ip") or {}
        if ip_.get("ip") is not None:
            ip_d = dist(dx, dy, ip_["ip"][0], ip_["ip"][1])
        mid_d = (launch_d + max(ip_d, launch_d + 10 * NM)) / 2.0
        circles = blue_commit.blue_sam_circles(self.state)
        for kx, ky, knm in self._fleet_keepout():
            circles.append((kx, ky, knm * NM))
        n = len(redair.raid_alert_flights(self.state))
        out = []
        for k in range(n):
            across = (k - (n - 1) / 2.0) * RAID_ALERT_SPREAD_NM * NM
            found = None
            for step in range(31):
                cx, cy = offset(dx, dy, brg, mid_d + step * 2 * NM)
                x, y = offset(cx, cy, brg + 90, across)
                inside = False
                for rx, ry, rm in circles:
                    if dist(x, y, rx, ry) < rm:
                        inside = True
                if not inside:
                    found = (x, y)
                    break
            out.append(found)
        return out

    def _spawn_raid_alert(self, package, launch, tot_s, manifest) -> None:
        """RAIDALERT (XO 2026-12-05 player rule, "for fun"): the red pairs booked for the carrier raid's turn (`redair._raid_alert`) patrol over the sea on the raid's way in, airborne at their
        stations from the mission start (`_raid_alert_points`), a CAP orbit and an engage circle round the station (the patrol's `a2a_zone_nm`), until the raid is over, then home. Built after
        the SAMs and the raid; a pair the unit limit has no room for is left out (warned). Of a station's booked pairs the one up at the raid's time flies (the others are its reliefs)."""
        from . import redair
        from .mission_builder import AAM_WEAPONS          # lazy: the builder's module imports this one
        st = self.state
        stations = redair.raid_alert_flights(st)
        if not stations:
            if self._raid_alert_want() > 0:
                self.warns.append(f"RAIDALERT: no red sea patrol pairs: none booked of the {self._raid_alert_want()} asked for (no ready fighters left in reach after the patrols and the escorts)")
            return
        points = self._raid_alert_points(package, launch)
        skill = getattr(Skill, ai_skill(self.o, "red", self.d), Skill.High)
        alt, spd = 22000 * FT, 400 * KPH
        brg = float(package.extra["brg"])
        raid_min = self._start_min + tot_s / 60.0
        end_s = int(tot_s + RAID_ALERT_STAY_S)
        def pt(x, y):
            return mapping.Point(x, y, self.t)
        built = 0
        for k, entries in enumerate(stations):
            pf = entries[-1]
            for entry in entries:
                if entry["start"] <= raid_min % 1440 <= entry["end"]:
                    pf = entry
                    break
            w = st.enemy_air_at(pf["wing"])
            a = st.assets.get(pf["wing"])
            xy = points[k] if k < len(points) else None
            if w is None or a is None or a.destroyed or xy is None:
                self.warns.append(f"RAIDALERT: red sea patrol {k + 1} not built (" + ("no station clear of blue's SAMs and ships" if xy is None else "its field is gone") + ")")
                continue
            if self._units_room() < 2:
                self.warns.append(f"RAIDALERT: red sea patrol {k + 1} left out to stay under the {self.o.max_units}-unit limit")
                continue
            tname = pf["type"]
            sx, sy = xy
            gx, gy, galt = self._sep(sx, sy, alt, (brg + 180) % 360)
            g = self.m.flight_group(self.red, f"Raid Patrol {k + 1}", getattr(planes, tname), None, pt(gx, gy), altitude=galt, speed=spd, maintask=task.CAP, group_size=2)
            ct = task.ControlledTask(task.OrbitAction(int(alt), int(spd)))
            ct.stop_after_time(end_s)
            g.add_waypoint(pt(sx, sy), alt, spd, "CAP").tasks.append(ct)
            g.add_waypoint(pt(*offset(sx, sy, brg + 90, 15 * NM)), alt, spd, "CAP2")
            self._land_home(g, self.t.airports.get(a.airport) if a.airport else None)
            self._limit_engage(g, 0, None, (gx, gy, min(a2a_zone_nm(tname), self.o.enemy_cap_engage_nm or 999)))
            rtb_ = task.OptRTBOnOutOfAmmo(); rtb_.params["action"]["params"]["value"] = AAM_WEAPONS
            g.points[0].tasks.append(rtb_)
            load = enemy_cap_loadout(tname)
            names = []
            for j, u in enumerate(g.units, 1):
                u.name = self._red_unit_name(f"RAID-P-{k + 1}-{j}"); u.pylons = copy.deepcopy(load); names.append(u.name); self._note_jam(u)
            g.set_skill(skill)
            if self.o.enemy_unlimited_fuel:
                g.points[0].tasks.append(task.SetUnlimitedFuelCommand(True))
            manifest.add("enemy_air", pf["wing"], names, ac=tname, grp=g.name)
            self._commit_register("red", g, blue_commit.red_reach_nm(tname), 0, end_s)
            self._bandit_stations.append((sx, sy))
            built += 1
            cv = st.bases[package.objective.target_id]
            self.raid_alert_report.append({"side": "red", "group": g.name, "type": tname, "wing": pf["wing"], "x": sx, "y": sy,
                                           "carrier_nm": round(dist(sx, sy, cv.x, cv.y) / NM, 1), "launch_nm": round(dist(sx, sy, launch[0], launch[1]) / NM, 1)})
        if built:
            self._red_intel.append("Red fighters are expected on patrol over the sea on the raid's way in, between the bombers' launch point and our intercept point, airborne before the raid arrives.")
        if built < len(stations) or len(stations) < self._raid_alert_want():
            self.warns.append(f"RAIDALERT: {built} red sea patrol pairs flown of the {self._raid_alert_want()} asked for (fewer booked or built)")

    def _raid_alert_want(self) -> int:
        from . import bombers
        level = max(1, min(3, int(getattr(self.d, "level", 1)))) if self.d is not None else 1
        return bombers.RAID_ALERT_RED_PAIRS.get(level, 0)

    def _spawn_raid(self, package, sx_, sy_, tot_s, geom, manifest):
        st, d, r = self.state, self.d, self.vrng
        ex = package.extra
        if not ex:
            return
        self._spawn_awacs_dash(package, tot_s, manifest)                 # S181 P3b
        # S183 rule 2: wave 2 of a layered SEAD raid is built only when wave 1 is in this mission (`_layer_present`) and flown (`_layer_gone`: wave 1 had already struck); the war sim resolves it then
        layer_of = ex.get("layer_of") or ex.get("flank_after")          # S186: a flank raid waits for its SEAD raid like a second layer does
        your_own = package.objective.id == getattr(self, "_anchor_objective_id", None)      # S209: the raid you were sent to stop is never left out (you would take off to nothing)
        if layer_of and not your_own and (layer_of in getattr(self, "_layer_gone", set()) or layer_of not in getattr(self, "_layer_present", {layer_of})):
            self.warns.append(f"package #{package.number}: the second SEAD wave is not in this mission (wave 1 is not flown in it)")
            return
        self._bend_exempt = self._layer_exempt_fields(ex)        # S183 rule 2: the field of the outer Patriot a second wave strips past: the route does not bend round it (that crossing is the point of the layers); every other live Patriot's ring is still avoided
        sead_fly_s = 0.0                                         # S183: the longest missile flight of the raid's packages (all its packages' missiles land together); 0 for a raid that is not a SEAD raid
        cvb = st.bases[package.objective.target_id]
        aim = ex.get("aim", "") or ""
        # S171: the altitude the raid flies (the `alt` further down: land raids 12,000 / 20,000, SEAD raids SEAD_ALT_FT, fleet raids 30,000): the Patriot ring it bends round depends on it
        if not ex.get("land"):
            bend_alt_ft = 30000
        elif ex.get("sead"):
            bend_alt_ft = SEAD_ALT_FT
        else:
            bend_alt_ft = 20000
        sead_r = bool(ex.get("sead"))                            # S36b (XO 2026-11-11): a SEAD raid on a blue SAM site: its "bombers" are the SEAD flights, they fire from standoff and turn home
        from . import raids as _raids48
        from .raids import raid_members, escort_members
        bmem = raid_members(ex) if (ex.get("land") or ex.get("pool")) else [(ex["bomber_wing"], ex.get("raider", "Tu_22M3"), int(ex["bombers"]))]     # S46: [(wing, type, jets)], the lead first; one entry for every raid that is not pooled (B1: a carrier raid drawn from several bomber fields is)
        kh59_r = bool(_raids48.is_kh59(ex) and ex.get("land") and not sead_r
                      and all(enemy_standoff_loadout(t_) for _a, t_, _n in _raids48.raid_members(ex)))       # S48 (the switch is `raids.KH59_RAIDS`, read now): every member carries a Kh-59M (S209: the plan books only carrying types)
        launch_ = None
        strike_kind = {"field": "runway", "garrison": "troops", "sector": "troops", "supply": "supply"}.get(_raids48.aim_kind(aim))          # B3: what a plain raid attacks -> its kit (`loadouts.STRIKE_KITS`): the runway (no aim), troops and garrisons, supply sites
        pk_sizes, pk_path, pk_kind, pk_off = None, None, None, None      # S59a: a SEAD raid's packages and each one's own route (the shared way in, then its own launch point); B2: each package's kind and launch delay
        sead_rep = []                                           # B2: one line per SEAD package (kind, jets, launch distance, times), kept on `self.sead_report` for the checks; nothing reads it in the mission
        dx, dy = (ex.get("dest") or (cvb.x, cvb.y))              # where the raiders are going: the field, a supply site, a garrison or a sector
        cvg = self.ship.get(cvb.id)
        def pt(x, y):
            return mapping.Point(x, y, self.t)
        station = (sx_, sy_)
        ba, w1, mshl, staged_ok, apt_r = self._raid_axis(package, station)          # v0.41.265: one place for the marshal and the outer point (the interceptors' dash point uses them too)
        V = RAID_MPS
        edge = self._raid_edge_on(package)
        t_act = 0.0
        if edge:
            mshl, t_act = self._raid_edge_spawn(package, mshl, RAID_MPS)          # v0.41.282: the setpiece: appears at the map edge, once SEAD is done
        edge_flag = ((getattr(self, "_rsp", {}) or {}).get(package.id) or {}).get("flag")
        u_ = (getattr(self, "_rclock", {}).get(package.id) or {}).get("u")          # (v0.41.280: drawn earlier by `_raid_clock_prep`, the same number)
        arrive = tot_s + (u_ if u_ is not None else r.uniform(60, 150))                    # at the station: 1-2.5 min after our scramble's TOT
        t_tgt = arrive + dist(sx_, sy_, dx, dy) / V            # the raid's own TOT
        if ex.get("flank_after") and not sead_r:
            # S186 (XO 2026-11-24): the flank raid reaches its IP (the station point `arrive` is the time at) layer_gap_s after the SEAD raid's missiles are due to land; the bomb run follows
            sead_impact_s = (getattr(self, "_layer_impact", {}) or {}).get(ex["flank_after"])
            if sead_impact_s is not None:
                flank_shift_s = sead_impact_s + float(ex.get("layer_gap_s", 300)) - arrive
                arrive += flank_shift_s
                t_tgt += flank_shift_s
        # v0.41.29: the raid flies blue's shape. Marshal on red's side (in a red SAM's cover along its way in, else just off its field), PUSH,
        # ingress bent round blue's Patriot fields (not the one it is raiding), the target at its TOT, then egress and home.
        lane = [mshl, offset(*mshl, bearing(*mshl, *(w1 if dist(*mshl, *w1) > 15 * NM else station)), RAID_PUSH_NM * NM)]
        if dist(*mshl, dx, dy) > dist(*w1, dx, dy) + 15 * NM:
            lane.append(w1)
        # v0.41.248 (XO 2026-11-03): a raid on the FLEET launches from a stand-off point and turns home; it never flies to the carrier. The point is on the raid's
        # bearing, RAID_LAUNCH_OUT_NM beyond the blue CAP station (so the fighters meet it before it fires), at least RAID_LAUNCH_MIN_NM from the carrier, and no farther
        # than the route's own outer point. The bombers reach it when the scramble's CAP is on station (`arrive`).
        standoff = (not bool(ex.get("land"))) and cvg is not None and not aim
        launch = self._raid_launch(package, station, w1) if standoff else None
        if standoff:
            t_tgt = arrive                                      # (the launch point, not the carrier)
            lane = self._raid_bend(lane, cvb, bend_alt_ft) + [launch]
            path = lane
        else:
            lane = self._raid_bend(lane, cvb, bend_alt_ft) + [station]
            path = lane + [(dx, dy)]
            if sead_r or kh59_r:                                # the way in without the points inside the launch ring, ending on the Kh-31P launch point ARM_LAUNCH_NM from the site (S48: the Kh-59M launch point KH59_LAUNCH_NM from the aim)
                ring_ = KH59_LAUNCH_NM if kh59_r else ARM_LAUNCH_NM
                path_in = path
                if sead_r:                                      # B2: the packages' kinds; the central route (the sweep's, the raid's clock) is a Kh-31P route when any package is one, else the Kh-58U's
                    pk_sizes, pk_kind = sead_packages(bmem, _raids48.sead_n(d))
                    if "Kh_31P" not in pk_kind:
                        ring_ = ARM58_LAUNCH_NM
                pts_ = self._arm_pts(path_in, dx, dy, ring_nm=ring_)
                launch_ = offset(dx, dy, bearing(dx, dy, *pts_[-1]), ring_ * NM)
                path = pts_ + [launch_]
                if sead_r:                                      # S59a: P packages, package k launches from a point on bearing b0 + (k - (P - 1) / 2) * SEAD_AXIS_DEG (b0 = the old launch bearing); each flies the shared way in, then its own leg. B2: a package's launch point is its kind's ring from the site, and its way in loses the points inside that ring + 10 (`_arm_pts`)
                    b0_ = bearing(dx, dy, *pts_[-1])
                    # S179c (XO 2026-11-24: "Both"): a Patriot works only inside its radar's sector. The targeted site turns to face the raid's way in (its crew knows
                    # the threat axis), and every package's launch bearing is kept inside the arc, so each SEAD group has an emitter to fire at.
                    site_group = (self.base_ad.get(cvb.id) or {}).get(aim.rsplit("_", 1)[1])
                    radar_facing = None
                    if site_group is not None:
                        has_sector_radar = False
                        for site_unit in site_group.units:
                            if site_unit.type == "Patriot str":
                                has_sector_radar = True
                        if has_sector_radar:
                            radar_facing = b0_ % 360
                            for site_unit in site_group.units:
                                site_unit.heading = radar_facing
                            self._patriot_faced[site_group.id] = "target"      # it keeps facing its own raid, whatever else flies past
                    package_bearings = []
                    for k_ in range(len(pk_kind)):
                        package_bearing = b0_ + (k_ - (len(pk_sizes) - 1) / 2.0) * SEAD_AXIS_DEG
                        if radar_facing is not None:
                            off_facing = (package_bearing - radar_facing + 180) % 360 - 180
                            if off_facing > SEAD_ARC_DEG:
                                package_bearing = radar_facing + SEAD_ARC_DEG
                            if off_facing < -SEAD_ARC_DEG:
                                package_bearing = radar_facing - SEAD_ARC_DEG
                        package_bearings.append(package_bearing)
                    pk_path = [(pts_ if arm_ring_nm(kd_) == ring_ else self._arm_pts(path_in, dx, dy, ring_nm=arm_ring_nm(kd_)))
                               + [offset(dx, dy, package_bearings[k_], arm_ring_nm(kd_) * NM)] for k_, kd_ in enumerate(pk_kind)]
                    fly_ = [arm_fly_s(kd_) for kd_ in pk_kind]
                    pk_off = [max(fly_) - f_ for f_ in fly_]      # B2: a package with a shorter missile flight launches this much later, so that every package's missiles reach the site together
                t_tgt = arrive + dist(sx_, sy_, *launch_) / V
                if sead_r:
                    sead_fly_s = max(fly_)
                    first_impact_s = (getattr(self, "_layer_impact", {}) or {}).get(layer_of) if layer_of else None
                    if first_impact_s is not None:
                        # S183 rule 2: arrive so that this wave's missiles land layer_gap_s after wave 1's (it never lands before wave 1's plus the gap)
                        layer_shift_s = first_impact_s + float(ex.get("layer_gap_s", 300)) - (t_tgt + sead_fly_s)
                        arrive += layer_shift_s
                        t_tgt += layer_shift_s
        if standoff:
            # v0.41.256 (XO 2026-11-03: no SAMs across the mountains, so blue's F-15s could bum-rush the bombers): the red SAM sites whose ring touches the bombers' way in
            # (the route starts at most 220 nm from the fleet) are live in the mission, RAID_ROUTE_SAMS of them beyond the ones already built; the unit limit still binds
            near_ = ((getattr(self, "_rsp", {}) or {}).get(package.id) or {}).get("ip")                  # v0.41.285 (XO 2026-11-04): every route SAM is live; the unit limit trims the ones furthest from the intercept point
            self._spawn_opfor_ground(package, dx, dy, manifest, list(path), route_sites=RAID_ROUTE_SAMS, route_near=(near_["ip"] if near_ else launch), all_sams=bool(ex.get("setpiece")))
        ox, oy = launch if standoff else (launch_ if launch_ is not None else (dx, dy))               # where the route ends: the launch point, else the target
        self._face_patriots_to_raid(path, pk_path)
        L = sum(dist(*path[i], *path[i + 1]) for i in range(len(path) - 1))
        Lc, Lcap = L, L                                        # S59a: Lc = the central route; L = the longest package route (the raid pushes so that it arrives on time); Lcap = the shortest (a raid already under way cannot start further back than that)
        pk_L = None
        if pk_path:
            pk_L = [sum(dist(*p_[i], *p_[i + 1]) for i in range(len(p_) - 1)) for p_ in pk_path]
            L, Lcap = max(pk_L), min(pk_L)
        handoff = None
        if edge and standoff and ex.get("first_leg"):
            handoff = self._handoff_plan(package, path, L)              # HANDOFF VISIBLE: None = no first leg in the mission (the relief starts with the bombers, as before)
        handoff_flag = None
        if handoff is not None:
            self._flag_n += 1
            handoff_flag = self._flag_n                                 # set when the bombers activate
        stg = self._raid_stage(ex, ba, path, arrive, V, dx, dy, L) if (staged_ok and standoff) else None
        t_leave = stg["T_push"] if stg else t_tgt - L / V      # v0.41.261: a staged raid pushes when it has assembled (and blue's CAP is up), see _raid_stage
        hold_until, act_ = None, 0.0
        if edge:                                               # v0.41.282: appears at the start of its route, activated at t_act (and the SEAD flag)
            back_ = L
            (sx, sy), remaining = path[0], path[1:]
            hit_s = t_act + L / V
        elif t_leave >= 0:                                       # it holds at its marshal until it must push, appearing at most RAID_HOLD_MAX_S before
            (sx, sy), remaining = path[0], path[1:]
            hold_until, act_ = t_leave, max(0.0, t_leave - RAID_HOLD_MAX_S)
            hit_s = t_leave + L / V
        else:                                                  # no time to hold: already on its way in, but never closer than RAID_MIN_NM (then it is late)
            back_ = min(Lcap, max(RAID_MIN_NM * NM, V * t_tgt))
            (sx, sy), seg_i = tm.point_back_along(path, back_)
            remaining = path[seg_i:]
            hit_s = back_ / V
        if sead_r:                                              # S183: when this raid's missiles land (mission seconds), for the wave behind it
            if not hasattr(self, "_layer_impact"):
                self._layer_impact = {}
            self._layer_impact[package.objective.id] = float(hit_s + sead_fly_s)
        egr_ = offset(ox, oy, bearing(ox, oy, *remaining[-2] if len(remaining) > 1 else (sx, sy)) + 40, RAID_EGRESS_NM * NM)
        def home_of(aid_):                                       # S46: a pooled raid's members each go home to their OWN field (the lead's is `ba`)
            a_ = st.assets.get(aid_) or ba
            return self._raid_bend([egr_, (a_.x, a_.y)], cvb, bend_alt_ft)[1:]
        home_ = home_of(ex["bomber_wing"])                       # turn points round blue's Patriot fields, then its own field
        home_n = {}                                              # group name -> how many of its last points are the way home
        pooled_ = bool(ex.get("pool") or ex.get("esc_pool"))
        from .raids import sweep_members
        skill = getattr(Skill, ai_skill(self.o, "red", d), Skill.High)
        land = bool(ex.get("land"))
        alt = ((12000 if any(t_ in _raids48.attack_types() for _a, t_, _n in bmem) else SEAD_ALT_FT if sead_r else 20000) if land else 30000) * FT      # S107 (XO 2026-11-18): a SEAD raid flies high (the Kh-31P reaches farther from altitude). S46: the whole raid flies at its slowest, lowest member's altitude (a Su-25 in it: 12 000 ft)
        apt = self.t.airports.get(cvb.airport) if (land and cvb.airport and not aim) else None

        fin_ = "ARM" if (sead_r or kh59_r) else ("BASE" if bool(ex.get("land")) else ("LAUNCH" if standoff else "FLEET"))
        sead_tgt = (self.base_ad.get(cvb.id) or {}).get(aim.rsplit("_", 1)[1]) if sead_r else None          # the site's mission group (Patriot "pat", HAWK "hawk")
        back0 = 0.0 if hold_until is not None else back_
        def start_at(shift_s, path_=None, L_=None):
            """Where a group starts and which points it still has to fly, `shift_s` seconds later (+) or earlier (-) than the raid's lead. S59a: `path_` / `L_` = a SEAD package's own route (it
            leaves the marshal (L - L_) / V later so that it arrives with the others); the default is the central route."""
            path_ = path if path_ is None else path_
            L_ = Lc if L_ is None else L_
            if edge:                                           # later: behind the spawn point on the line; earlier: that far ahead along the route
                if shift_s >= 0:
                    p0 = path[0]
                    return (offset(p0[0], p0[1], bearing(path[1][0], path[1][1], p0[0], p0[1]), shift_s * V) if shift_s else p0), path[1:], None, t_act
                p_, si = tm.point_back_along(path, min(L, max(RAID_MIN_NM * NM * 0.5, L + shift_s * V)))
                return p_, path[max(1, si):], None, t_act
            if hold_until is not None:
                h = max(0.0, hold_until + shift_s + (L - L_) / V)
                return path_[0], path_[1:], h, max(0.0, h - RAID_HOLD_MAX_S)
            b = min(L_, max(RAID_MIN_NM * NM * 0.5, back0 + shift_s * V))
            p_, si = tm.point_back_along(path_, b)
            return p_, path_[si:], None, 0.0

        asm = {"groups": [], "up": [], "pos": None}              # v0.41.277: the staged groups (name, group, flag, planned leave) and the ones that take off

        def hold_stop(ct_, g_, name_, hold_, from_ground=False):
            """A staged group's marshal orbit ends at its planned time (the old rule) or, with RAID_WAIT_ALL, on its own flag, which `asm_triggers` sets once that time has passed
            and everybody who took off is at the marshal."""
            if stg and RAID_WAIT_ALL and name_ in stg["plan"]:
                self._flag_n += 1
                ct_.stop_if_user_flag(self._flag_n, True)
                asm["groups"].append((name_, g_, self._flag_n, float(hold_)))
                if from_ground:
                    asm["up"].append(g_)
            else:
                ct_.stop_after_time(int(hold_))

        mshl_lvl = [0]                                         # S26: the next free marshal level for an unstaged group

        def build_group(name, cls, count, task_cls, bomber=False, shift=0.0, behind_nm=0.0, lateral_nm=0.0, home=None, path_=None, L_=None, stop_short=False, aim_at=None,
                        leave_at=None, run_in=None, level_m=0.0, set_flag=None):
            """HANDOFF VISIBLE: `leave_at` (the `_handoff_plan`): the group flies the route only to the handover point, then lands at the plan's field (the own escorts' first leg). `run_in` (field xy,
            activation delay s): the group appears HANDOFF_RUN_IN_NM back from its start toward that field, flies in to it and activates that long after the bombers (the relief). `level_m`: flown this
            much above the raid's level. `set_flag`: set when it activates (the lead bomber group)."""
            pos, rem, hold, act = start_at(shift, path_, L_)
            fin = fin_
            if leave_at is not None and edge:
                # the route as far as the handover point (measured from the route's start; the group starts on or behind it)
                cut_rem, along_m, prev = [], 0.0, path[0]
                for q in path[1:]:
                    leg_m = dist(prev[0], prev[1], q[0], q[1])
                    if along_m + leg_m < leave_at["s"]:
                        cut_rem.append(q)
                        along_m += leg_m
                        prev = q
                    else:
                        cut_rem.append(leave_at["xy"])
                        break
                rem, fin = cut_rem, "HANDOFF"
            if stop_short and launch_ is not None and len(path) > 2 and rem and rem[-1] == launch_:          # S66: a SEAD raid's sweep never flies the last leg (same route and clock as the SEAD flights, `shift` s ahead): the launch point is ARM_LAUNCH_NM from the site, on the edge of a Patriot's low 40 nm ring (raids.PATRIOT_NM; S171, XO 2026-11-23: INSIDE its 63 nm ring against a 30,000 ft jet, accepted: the Kh-31P reaches about 50 nm, T3c-T3e lost no Su-24M); its last point is SEAD_SWEEP_STOP_NM out, on the line site - last way-in point (the launch point lies on it), and it turns home from there
                stop_ = offset(dx, dy, bearing(dx, dy, *path[-2]), SEAD_SWEEP_STOP_NM * NM) if dist(*path[-2], dx, dy) > (SEAD_SWEEP_STOP_NM + 1) * NM else None
                rem, fin = rem[:-1] + ([stop_] if stop_ is not None else []), "ING"
                if hold is None and dist(*pos, dx, dy) < SEAD_SWEEP_STOP_NM * NM:          # (it would have spawned inside that ring: it starts on its last point and only turns for home)
                    pos, rem = (stop_ if stop_ is not None else path[-2]), []
            home = home_ if home is None else home
            if behind_nm and rem:
                pos = offset(pos[0], pos[1], bearing(rem[0][0], rem[0][1], pos[0], pos[1]), behind_nm * NM)      # (negative: ahead of its start)
            if lateral_nm and edge and rem:                    # v0.41.296: the echelon: the whole route is shifted to the side, leg by leg, not only the start
                _prev, _rem2 = pos, []
                for q in rem:
                    _rem2.append(offset(q[0], q[1], bearing(_prev[0], _prev[1], q[0], q[1]) + 90, lateral_nm * NM)); _prev = q
                pos = offset(pos[0], pos[1], bearing(pos[0], pos[1], rem[0][0], rem[0][1]) + 90, lateral_nm * NM)
                rem = _rem2
            act_after_flag = None
            if run_in is not None and edge and rem:
                # the relief: it appears back toward its own field, out of the fight's sight, and flies in to the point where it joins the bombers (never farther than its field, never before the bombers)
                (field_x, field_y), delay_s = run_in
                back_m = min(HANDOFF_RUN_IN_NM * NM, max(0.0, dist(pos[0], pos[1], field_x, field_y) - 5 * NM), max(0.0, (delay_s - 1.0) * V))
                join = pos
                if back_m > 0:
                    pos = offset(join[0], join[1], bearing(join[0], join[1], field_x, field_y), back_m)
                    rem = [join] + rem
                act_after_flag = delay_s - back_m / V
            nm_ = (["PUSH"] + ["ING"] * (len(rem) - 2) + [fin]) if hold is not None else (["ING"] * (len(rem) - 1) + [fin])
            sl = stg["plan"].get(name) if (stg and hold is not None) else None          # v0.41.261: a staged raid's group: on the marshal from the start, or off the runway
            m_alt = alt - (sl["mk"] * RAID_MSHL_STEP_M if sl else 0.0)
            if sl is None and hold is None and act < 30 and not edge:
                # S194: a group that starts in the air at mission start where another raid group of this mission already starts (a raid already under way: the groups' places on the route
                # coincide when the route left is short or the start is clamped) flies its own level the whole way, so they do not collide at t=0
                if not hasattr(self, "_raid_air_starts"):
                    self._raid_air_starts = []
                already_here = 0
                for start_x, start_y in self._raid_air_starts:
                    if dist(start_x, start_y, pos[0], pos[1]) < RAID_SHARED_START_M:
                        already_here += 1
                if already_here:
                    m_alt = alt - already_here * RAID_SHARED_START_STEP_M
                self._raid_air_starts.append((pos[0], pos[1]))
            mshl_slot = None
            if sl is None and hold is not None:                # S26 (run 12-38-58: three groups on one marshal point at one level collided at t=0): an unstaged group on the marshal gets its own level too
                m_alt = alt - mshl_lvl[0] * RAID_MSHL_STEP_M
                mshl_slot = mshl_lvl[0]
                mshl_lvl[0] += 1
            m_alt += level_m
            r_alt = m_alt if (sl or m_alt != alt) else alt     # v0.41.263: a staged group keeps its own level the whole way (they used to climb to one common level and meet)
            g = None
            if sl is not None and sl["rwy"]:
                ramp_ = False
                g = self._from_airport(self.red, name, cls, apt_r, task_cls, StartType.Warm, count, quiet=True) if RAID_RAMP_START else None          # v0.41.277: hot on the ramp, started by a timer
                if g is not None:
                    ramp_ = True
                else:
                    g = self._from_airport(self.red, name, cls, apt_r, task_cls, StartType.Runway, count, quiet=True)
                if g is not None:
                    mw = g.add_waypoint(pt(*pos), m_alt, 450 * KPH, "MSHL")
                    ct_ = task.ControlledTask(task.OrbitAction(int(m_alt), int(450 * KPH), pattern=task.OrbitAction.OrbitPattern.Circle))
                    hold_stop(ct_, g, name, hold, True); mw.tasks.append(ct_)
                    if ramp_:
                        g.add_trigger_action(task.StartCommand())
                        g.uncontrolled = True
                        trs_ = triggers.TriggerOnce(comment=f"start {name}")
                        trs_.add_condition(condition.TimeAfter(int(max(5.0, sl["t"]))))
                        trs_.add_action(action.AITaskPush(g.id, 1))
                        self.m.triggerrules.triggers.append(trs_)
                    else:
                        self._late(g, max(5.0, sl["t"]), "take off")
                    asm["pos"] = pos
                    act = 0.0
                else:
                    sl = None
            if g is None:
                if sl is not None:                             # on the marshal from the start, side by side and one level apart
                    h_ = bearing(rem[0][0], rem[0][1], pos[0], pos[1]) + 90
                    pos = offset(pos[0], pos[1], h_, ((sl["mk"] % 4) - 1.5) * 600.0)
                    act = 0.0
                elif mshl_slot is not None and rem:
                    # marshal spread (S195s server run, 2026-11-24: Raid Bomber 4's and Raid Sweep 1's wingmen collided at 0:06): every unstaged group started on
                    # the very same marshal point, 150 m above the next, its jets 10 m apart; forming up into the orbit they met. They start side by side
                    # instead, like a staged raid's groups (RAID_MSHL_SIDE_M apart across the route, four lanes), each still on its own level, and orbit there
                    side_heading = bearing(rem[0][0], rem[0][1], pos[0], pos[1]) + 90
                    pos = offset(pos[0], pos[1], side_heading, ((mshl_slot % 4) - 1.5) * RAID_MSHL_SIDE_M)
                g = self.m.flight_group(self.red, name, cls, None, pt(*pos), altitude=m_alt, speed=450 * KPH, maintask=task_cls, group_size=count)
                if hold is not None:                           # its marshal: orbit until it must push
                    ct_ = task.ControlledTask(task.OrbitAction(int(m_alt), int(450 * KPH), pattern=task.OrbitAction.OrbitPattern.Circle))
                    hold_stop(ct_, g, name, hold, False); g.points[0].tasks.append(ct_)
                    g.points[0].name = "MSHL"
            for k, q in enumerate(rem):
                task_wp = None
                if k == len(rem) - 1 and bomber and sead_r:
                    # S179b: the ARM task hangs on an IP on the straight leg into the ARM point, not on the ARM point itself. DCS starts a point's tasks only
                    # when the group gets close to the point; on a sharp turn home the group cut the fly-by ARM point about 10 km short, its task never
                    # started and it fired nothing (S174 / S178 runs: Raid Bomber 3 and 4). A fly-over ARM point (S179) made a group that had dodged a SAM
                    # circle back low to overfly it and fire nothing either (S179 run). At the IP there is no turn to cut.
                    leg_start = pos
                    if k > 0:
                        leg_start = rem[k - 1]
                    leg_m = dist(leg_start[0], leg_start[1], q[0], q[1])
                    ip_back_m = ARM_IP_NM * NM
                    if leg_m < 2 * ip_back_m:
                        ip_back_m = leg_m / 2.0
                    ip_xy = offset(q[0], q[1], bearing(q[0], q[1], leg_start[0], leg_start[1]), ip_back_m)
                    task_wp = g.add_waypoint(pt(*ip_xy), r_alt, 450 * KPH, "IP")
                wp = g.add_waypoint(pt(*q), r_alt, 450 * KPH, nm_[k])
                if k == len(rem) - 1 and bomber:
                    if sead_r:                                  # S36b: the SEAD flight fires its Kh-31P at the site's radars from the launch point (an ARM task on the site's group), then turns home
                        wp = task_wp                             # S179b: the tasks below go on the IP
                        wp.tasks.append(task.OptROE(task.OptROE.Values.OpenFire))
                        if sead_tgt is not None:
                            ca_ = task.ControlledTask(task.AttackGroup(sead_tgt.id, weapon_type=task.WeaponType.ARM, group_attack=True, expend=task.Expend.All))      # v0.41.399: all Kh-31P at the site in one go (the Auto default fired one a jet at any radar), then home
                            ca_.stop_after_duration(int(ARM_WINDOW_S)); wp.tasks.append(ca_)          # S59a / S178 / S179b: the window runs ARM_WINDOW_S from when the group reaches the point that carries the task (the IP) (it was an absolute time: a group delayed by an evasive dive arrived after it had ended and never fired, S174)
                        zt_ = task.ControlledTask(task.EngageTargetsInZone(mapping.Vector2(dx, dy), int(SEAD_ZONE_NM * NM), [task.Targets.All.GroundUnits.AirDefence]))      # S59a: the fallback, after the AttackGroup: the site's own air defence, inside SEAD_ZONE_NM
                        zt_.stop_after_duration(int(ARM_WINDOW_S)); wp.tasks.append(zt_)          # S178: the same duration for the fallback zone task
                    elif kh59_r:                                # S48: the Kh-59M flight fires its missiles at the aim from the launch point (the point task chosen by KH59_TASK), then turns home
                        wp.tasks.append(task.OptROE(task.OptROE.Values.OpenFire))
                        aim_x, aim_y = aim_at or (dx, dy)       # S209: a runway raid gives each flight its own point along the runway
                        tk_ = (task.AttackMapObject(mapping.Vector2(aim_x, aim_y), group_attack=True) if KH59_TASK == "AttackMapObject"
                               else task.Bombing(mapping.Vector2(aim_x, aim_y), expend=task.Expend.All, group_attack=True))
                        ca_ = task.ControlledTask(tk_)
                        ca_.stop_after_time(int(hit_s + shift + KH59_WINDOW_S)); wp.tasks.append(ca_)
                    # S275: every jet drops its whole load (Expend All, group attack). With DCS's defaults only the leader attacked: one bomb on a point, his own
                    # load on a runway, the wingmen nothing (S250 box probes 2026-12-05, Su-24M and Su-30 alike), while the war sim counts every jet that gets through
                    elif land and apt is not None:
                        wp.tasks.append(task.BombingRunway(airport_id=apt.id, expend=task.Expend.All, group_attack=True))
                    elif land and aim:
                        wp.tasks.append(task.Bombing(mapping.Vector2(dx, dy), expend=task.Expend.All, group_attack=True))
                    elif cvg is not None and cls is planes.Tu_22M3:
                        ca_ = task.ControlledTask(task.AttackGroup(cvg.id, group_attack=True, expend=task.Expend.All) if standoff else task.AttackGroup(cvg.id))      # v0.41.248: the whole group fires everything at once (XO: saturate, then home)
                        if standoff:                           # v0.41.248: fire from the launch point, then leave; the task ends after the window whatever is left
                            ca_.stop_after_time(int(hit_s + shift + RAID_LAUNCH_WINDOW_S))
                        wp.tasks.append(ca_)
            if bomber and sead_r:
                # S59a: pydcs puts the "engage air defence" order (no zone) on the FIRST point of a SEAD group, so the raid attacked any radar it detected from take-off and was drawn onto
                # other SAM sites (run 2026-11-12_14-45-46: the Vaziani raid killed the Kutaisi HAWK on the way). Removed, not moved: the ARM point carries AttackGroup and the zone task.
                for p_ in g.points:
                    p_.tasks = [t_ for t_ in p_.tasks if getattr(t_, "Id", "") != "EngageTargets"]
            if bomber and standoff and cls is planes.Tu_22M3:
                # v0.41.261 (XO 2026-11-03: "they don't get that shoot-at-ships order on the start"): pydcs puts the anti-ship "engage ships" order on the FIRST point, so a raid
                # fired from wherever it was the moment the carrier was in range (380 km, 87 s into the run). It now starts at the PUSH, the first point after the marshal.
                eng_ = [t_ for t_ in g.points[0].tasks if getattr(t_, "Id", "") == "EngageTargets"]
                if eng_ and len(g.points) > 1:
                    g.points[0].tasks = [t_ for t_ in g.points[0].tasks if t_ not in eng_]
                    pi_ = next((i_ for i_, p_ in enumerate(g.points) if getattr(p_, "name", "") == "PUSH"), None)
                    if pi_ is None:
                        pi_ = 2 if (sl is not None and sl["rwy"]) else 1
                    for t_ in reversed(eng_):
                        g.points[pi_].tasks.insert(0, t_)
            if leave_at is not None and edge:
                # HANDOFF VISIBLE: from the handover point to the field it lands at, round blue's Patriot fields, and down there
                land_field = leave_at["field"]
                way_ = self._raid_bend([leave_at["xy"], (land_field.x, land_field.y)], cvb, bend_alt_ft)[1:-1]
                for q in way_:
                    g.add_waypoint(pt(*q), r_alt, 450 * KPH, "AVD")
                g.land_at(leave_at["airport"])
                home_n[g.name] = len(way_) + 1
            else:
                g.add_waypoint(pt(*egr_), r_alt, 450 * KPH, "EGR")
                for k, q in enumerate(home):
                    g.add_waypoint(pt(*q), r_alt, 450 * KPH, "RTB" if k == len(home) - 1 else "AVD")
                home_n[g.name] = len(home)
            g.points[0].tasks.append(task.OptRTBOnBingoFuel(True))
            g.set_skill(skill)
            if edge and act_after_flag is not None and handoff_flag:
                self._late_after_flag(g, handoff_flag, act_after_flag)
            elif edge:
                self._late_edge(g, act, edge_flag, set_flag=set_flag)
            elif act >= 30 and not g.late_activation:
                self._late(g, act)
            return g

        def sizes(n, cap=4):
            """pydcs makes one group of at most 4: a bigger raid is several groups of nearly equal size (12 -> 4+4+4, 6 -> 3+3). A staged raid's bombers go in pairs (RAID_BOMBER_BATCH)."""
            k = max(1, math.ceil(n / cap))
            return [n // k + (1 if i < n % k else 0) for i in range(k)]

        def bomber_kit(t_, kind_=None):
            """(class, task, loadout) of a raider type. S46: one per member, a pooled raid flies each type with its own loadout. B2: a SEAD package's kit is its kind's (`kind_`: "Kh_58U" | "Kh_31P")."""
            if land:
                return (getattr(planes, t_), (task.SEAD if sead_r else (task.GroundAttack if (aim or kh59_r) else task.RunwayAttack)),
                        enemy_arm_loadout(t_, kind_ or "Kh_31P") if sead_r else enemy_standoff_loadout(t_) if kh59_r else (enemy_land_bomber_loadout("Tu_22M3") if t_ == "Tu_22M3" else enemy_strike_loadout(t_, strike_kind)))      # v0.41.355 (Phase 10a): the Tu-22M3 land strike carries OFAB-250 racks, no Kh-22, no anti-ship task
            return planes.Tu_22M3, task.AntishipStrike, enemy_bomber_loadout("Tu_22M3")
        kits_ = {}
        def kit_of(t_, kind_=None):
            """B2: the kit of a type (and a SEAD package's kind), built once; an empty one warns."""
            if (t_, kind_) not in kits_:
                kits_[(t_, kind_)] = bomber_kit(t_, kind_)
                if not kits_[(t_, kind_)][2]:
                    self.warns.append(f"{t_.replace('_', '-')}: no bomb or missile found; the raid is unarmed.")
            return kits_[(t_, kind_)]
        bomber_gs, rn_ = [], self._raid_n          # S47: one counter set per mission (`self._raid_n`): a second raid folded into this mission continues the numbers, so no unit or group name repeats
        gap_ = RAID_STAGED_GAP_S if stg else RAID_GROUP_GAP_S      # (a SEAD raid's groups use SEAD_GROUP_GAP_S inside a package and none between packages, see below)
        bcap_ = RAID_BOMBER_BATCH if stg else 4
        bent_ = [(aid_, t_, k_) for aid_, t_, n_ in bmem for k_ in sizes(n_, bcap_)]         # S46: [(wing, type, jets)] one entry per group: each member's jets in groups of at most four (a raid with one wing is what it was)
        bpk_ = [None] * len(bent_)                        # S59a: a SEAD raid: the package of each group; the jets are cut into packages first, then into groups of at most four inside a package
        if sead_r:
            flat_ = [(aid_, t_) for aid_, t_, n_ in bmem for _j in range(n_)]
            bent_, bpk_, i0_ = [], [], 0
            for pk_, sz_ in enumerate(pk_sizes):
                chunk_ = flat_[i0_:i0_ + sz_]; i0_ += sz_
                for key_, run_ in itertools.groupby(chunk_):
                    for k_ in sizes(len(list(run_)), bcap_):
                        bent_.append((key_[0], key_[1], k_)); bpk_.append(pk_)
        lat_ = [(i_ - (len(bent_) - 1) / 2.0) * RAID_ECHELON_NM if len(bent_) > 1 else 0.0 for i_ in range(len(bent_))]         # v0.41.296: echelon, centred on the route
        bsh_, bpa_, bLk_, pk_seen = [], [], [], {}
        runway_points = []
        if kh59_r and aim.startswith("bsam_"):              # S209: a Kh-59M raid on a SAM site: the flights aim at its radars first, then its launchers
            site_group = (self.base_ad.get(cvb.id) or {}).get(aim.rsplit("_", 1)[1])
            if site_group is not None:
                radars = []
                others = []
                for site_unit in site_group.units:
                    name = str(site_unit.type)
                    if name == "Patriot str" or name.startswith("Hawk") and name.endswith((" sr", " tr", " cwar", " pcp")):
                        radars.append((site_unit.position.x, site_unit.position.y))
                    else:
                        others.append((site_unit.position.x, site_unit.position.y))
                runway_points = radars + others
        if kh59_r and not aim:                              # S209: a Kh-59M runway raid: one aim point along the runway for each bomber group
            raided_airport = self.t.airports.get(cvb.airport) if cvb.airport else None
            if raided_airport is not None:
                runway_points = runways.aim_points(raided_airport, len(bent_))
        for gi, (aid_, t_, n_) in enumerate(bent_):         # v0.41.108: a big raid is several groups, a minute apart on the same route
            cls_b, task_b, load = kit_of(t_, pk_kind[bpk_[gi]] if sead_r else None)
            if sead_r:                                      # S59a: every package arrives at T on its own leg; the groups of one package SEAD_GROUP_GAP_S apart. B2: and a package whose missile flies shorter leaves pk_off later
                pk_i = bpk_[gi]
                bsh_.append(pk_seen.get(pk_i, 0) * SEAD_GROUP_GAP_S + pk_off[pk_i])
                if pk_i not in pk_seen:
                    sead_rep.append({"pkg": pk_i, "kind": pk_kind[pk_i], "jets": pk_sizes[pk_i], "ring_nm": arm_ring_nm(pk_kind[pk_i]), "launch_nm": round(dist(*pk_path[pk_i][-1], dx, dy) / NM, 1),
                                     "fly_s": round(arm_fly_s(pk_kind[pk_i]), 1), "launch_t": round(hit_s + pk_off[pk_i], 1), "impact_t": round(hit_s + pk_off[pk_i] + arm_fly_s(pk_kind[pk_i]), 1)})
                pk_seen[pk_i] = pk_seen.get(pk_i, 0) + 1
                bpa_.append(pk_path[pk_i]); bLk_.append(pk_L[pk_i])
            else:
                bsh_.append(gi * gap_); bpa_.append(None); bLk_.append(None)
            aim_at = None
            if runway_points:
                aim_at = runway_points[gi % len(runway_points)]
            lead_flag = None
            if gi == 0:
                lead_flag = handoff_flag                    # HANDOFF VISIBLE: the bombers' activation starts the relief's clock (every bomber group activates on the same trigger conditions)
            g = build_group(f"Raid Bomber {rn_['bg'] + 1}", cls_b, n_, task_b, bomber=True, shift=bsh_[gi], lateral_nm=lat_[gi], home=home_of(aid_), path_=bpa_[gi], L_=bLk_[gi], aim_at=aim_at,
                            set_flag=lead_flag)
            rn_["bg"] += 1
            # S215a: how long its weapons fly after it launches or bombs, so the debrief knows when the target can show the damage
            weapons_fly_s = 0.0
            if sead_r:
                weapons_fly_s = float(arm_fly_s(pk_kind[bpk_[gi]]))
            elif kh59_r:
                weapons_fly_s = float(KH59_FLY_S)
            names = []
            for u in g.units:
                rn_["bu"] += 1
                u.name = self._red_unit_name(f"RAID-B-{rn_['bu']}"); u.pylons = copy.deepcopy(load); names.append(u.name); self._note_jam(u)
            manifest.add("enemy_air", aid_, names, ac=t_, raid_base=cvb.id, raid_aim=aim, raid_label=package.objective.description.replace("Intercept a raid on ", "").replace("Intercept an air attack on ", ""),
                         raid_arrive_s=float(hit_s + bsh_[gi]), raid_group=g.name, raid_kh59=kh59_r, raid_weapons_s=weapons_fly_s, **({"raid_pkg": int(bpk_[gi])} if sead_r else {}))          # S46: each group is charged to its own wing and type (the debrief takes a loss off that squadron)
            bomber_gs.append(g)
        self.sead_report = sead_rep                                # B2: read by the checks
        self._spawn_raid_target(package, cvb, aim, dx, dy, manifest)
        if ex.get("escorts") or (sead_r and ex.get("sweeps")):
            # v0.41.108: the escorts of a big raid split in two jobs. Half (at least 3 groups) fly a sweep RAID_SWEEP_LEAD_S ahead of the bombers on the same
            # route and fight what they meet; the rest escort the bomber groups (spread over them). A small raid keeps its single escort group.
            eent_ = [(aid_, t_, k_) for aid_, t_, n_ in escort_members(ex) for k_ in sizes(n_, RAID_FIGHTER_BATCH)]      # S46: [(wing, type, fighters)] one entry per group, each escort member's jets in groups of at most RAID_FIGHTER_BATCH
            n_sweep = len(eent_) // 2 if len(eent_) >= 3 else (1 if (ex.get("mass") and len(eent_) >= 2) else 0)        # v0.41.156: a mass raid (8 or more bombers) always opens with a sweep
            if sead_r:                                          # S66 (XO 2026-11-13): a SEAD raid's sweep is its own booking (`sweeps`, groups of RAID_FIGHTER_BATCH) and EVERY escort group escorts (no half-split); other raids keep the rule above
                swe_ = [(aid_, t_, k_) for aid_, t_, n_ in sweep_members(ex) for k_ in sizes(n_, RAID_FIGHTER_BATCH)]
                eent_, n_sweep = swe_ + eent_, len(swe_)
            from .mission_builder import AAM_WEAPONS            # lazy: the builder's module imports this one
            n_relief = len(eent_)
            leg_ = []
            if handoff is not None:                             # HANDOFF VISIBLE: the own escorts' first leg, groups of at most RAID_FIGHTER_BATCH, after the relief's groups
                for leg in ex.get("first_leg") or []:
                    for k_ in sizes(int(leg["n"]), RAID_FIGHTER_BATCH):
                        leg_.append((leg["wing"], leg["type"], k_))
            handoff_s = handoff["s"] / V if handoff is not None else 0.0      # when the lead bombers reach the handover, counted from their activation
            for ei, (eaid_, et_, n_) in enumerate(eent_ + leg_):
                eload = enemy_cap_loadout(et_)
                esc_nm_ = a2a_zone_nm(et_)
                ehome_ = home_of(eaid_) if (pooled_ or (sead_r and ei < n_sweep) or ex.get("first_leg")) else None        # S46: a pooled raid's escorts go home to their own field; a one-wing raid keeps the old way (the raid's field). HANDOVER: the relief escorts go home to theirs
                relief_kw = {}
                if handoff is not None and ei < n_relief:
                    # the relief: with the group's place in the raid `nominal_s` (a sweep ahead, an escort with its bomber group), it activates when that place reaches the handover (the sweep's place is
                    # then ahead of it) and starts there; `build_group` moves its start back toward its own field for the run-in
                    if ei < n_sweep:
                        nominal_s = -RAID_SWEEP_LEAD_S - 15 * ei
                    else:
                        nominal_s = bsh_[bomber_gs.index(bomber_gs[(ei - n_sweep) * len(bomber_gs) // max(1, n_relief - n_sweep)])]
                    delay_s = handoff_s + max(nominal_s, 0.0)
                    relief_field = st.assets.get(eaid_) or ba
                    relief_kw = {"shift": nominal_s - delay_s, "run_in": ((relief_field.x, relief_field.y), delay_s), "level_m": 2 * RAID_MSHL_STEP_M}
                if ei >= n_relief:
                    # HANDOFF VISIBLE: an own escort group of the first leg: with its bomber group from the edge to the handover point, then down at the nearest red field
                    bg = bomber_gs[(ei - n_relief) * len(bomber_gs) // max(1, len(leg_))]
                    bi_ = bomber_gs.index(bg)
                    eg = build_group(f"Raid Escort {rn_['es'] + 1}", getattr(planes, et_), n_, task.Escort, shift=bsh_[bi_], behind_nm=-RAID_ESCORT_AHEAD_NM, lateral_nm=lat_[bi_], leave_at=handoff)
                    rn_["es"] += 1
                    eg.points[0].tasks = [t_ for t_ in eg.points[0].tasks if getattr(t_, "Id", "") != "Escort"]
                    for pt_ in eg.points[:len(eg.points) - home_n[eg.name]]:
                        pt_.tasks.append(task.EngageTargetsInZone(mapping.Vector2(pt_.position.x, pt_.position.y), int(esc_nm_ * NM), [task.Targets.All.Air]))
                elif ei < n_sweep:
                    sweep_kw = {"shift": -(SEAD_SWEEP_LEAD_S if sead_r else RAID_SWEEP_LEAD_S) - 15 * ei}
                    sweep_kw.update(relief_kw)
                    eg = build_group(f"Raid Sweep {rn_['sw'] + 1}", getattr(planes, et_), n_, task.FighterSweep, home=ehome_, stop_short=sead_r, **sweep_kw)
                    rn_["sw"] += 1
                else:
                    ci = ei - n_sweep
                    bg = bomber_gs[ci * len(bomber_gs) // max(1, n_relief - n_sweep)]
                    escort_kw = {"shift": bsh_[bomber_gs.index(bg)]}
                    escort_kw.update(relief_kw)
                    eg = build_group(f"Raid Escort {rn_['es'] + 1}", getattr(planes, et_), n_, task.Escort, behind_nm=(-RAID_ESCORT_AHEAD_NM if edge else 3), lateral_nm=lat_[bomber_gs.index(bg)], home=ehome_, path_=bpa_[bomber_gs.index(bg)], L_=bLk_[bomber_gs.index(bg)], **escort_kw)
                    rn_["es"] += 1
                    # v0.41.29: the escorts stay with the bombers and fight only what comes within their class's reach of them (Su-27 25 nm, the rest
                    # 15 nm), up to the bombers' egress point; home once their air-to-air missiles are gone. No chasing.      # S69: lastWptIndex counts waypoints from 1, so len - home_n is the EGR point; it was len - 1 - home_n, the target / ARM point, and the escorts left as the bombers began their attack (run 2026-11-12_23-29-27)
                    eg.points[0].tasks = [t_ for t_ in eg.points[0].tasks if getattr(t_, "Id", "") != "Escort"]      # pydcs's default escort task has no group
                    if standoff:
                        # v0.41.255 (XO 2026-11-03, the carrier-raid run: the Su-27 escorts split from the bombers): the fleet raid's escorts fly the bombers' own
                        # route and clock (same shift, 3 nm behind) and engage only inside a circle round themselves, a waypoint at a time, so a fight cannot
                        # pull them off the route (no Escort task: that one lets them chase out to its distance and they never come back)
                        for k_, pt_ in enumerate(eg.points[:len(eg.points) - home_n[eg.name]]):
                            if str(getattr(pt_, "type", "")) == "TakeOff":          # (a staged escort starts on the runway: no fighting zone round the field)
                                continue
                            pt_.tasks.append(task.EngageTargetsInZone(mapping.Vector2(pt_.position.x, pt_.position.y), int(esc_nm_ * NM), [task.Targets.All.Air]))
                    else:
                        # S169: the escort's point is above the highest bomber lane, and each escort group on a level of its own (RAID_MSHL_STEP_M apart, like the bomber lanes): none shares a level with a bomber group or another escort group
                        top_lane_m = max(group_.points[1].alt for group_ in bomber_gs if len(group_.points) > 1)
                        escort_level_m = top_lane_m + RAID_ESCORT_ABOVE_M + RAID_MSHL_STEP_M * ci
                        escort_height_m = max(RAID_ESCORT_ABOVE_M, escort_level_m - bg.points[1].alt) if len(bg.points) > 1 else RAID_ESCORT_ABOVE_M
                        eg.points[0].tasks.insert(0, task.EscortTaskAction(group_id=bg.id, engagement_max_dist=int(esc_nm_ * NM), lastwpt=len(bg.points) - home_n[bg.name],
                                                                            targets=[task.Targets.All.Air.id], position={"x": -1000, "y": escort_height_m, "z": 500}))
                rtbe_ = task.OptRTBOnOutOfAmmo(); rtbe_.params["action"]["params"]["value"] = AAM_WEAPONS
                eg.points[0].tasks.append(rtbe_)
                en = []
                for u in eg.units:
                    rn_["eu"] += 1
                    u.name = self._red_unit_name(f"RAID-E-{rn_['eu']}"); u.pylons = copy.deepcopy(eload); en.append(u.name); self._note_jam(u)
                manifest.add("enemy_air", eaid_, en, ac=et_)                    # S46: charged to the escort member's own wing and type
        self._raid_asm_triggers(asm, path, pt)
        if ex.get("setpiece") and standoff and launch is not None:
            self._spawn_raid_alert(package, launch, tot_s, manifest)          # RAIDALERT: after the SAMs and the raid itself
