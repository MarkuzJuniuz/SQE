"""The red air picture of a mission: the known CAP stations of the enemy's daily air plan, the alert aircraft that scramble from enemy fields, and the geometry they use (fleet keep-out, which side of the station the CAP leg runs).

A mixin: `MissionBuilder` inherits these methods (like a C# partial class). They use `self.state`, `self.o` and the other fields the builder sets up.
"""
from __future__ import annotations
import copy
import math

from dcs import action, condition, mapping, planes, task, triggers
from dcs.translation import String
from dcs.unit import Skill

from . import blue_commit, reactive, redair, runways, scramble
from . import reserve as _res
from . import threatmap as tm
from .difficulty import ai_skill
from .loadouts import ENEMY_FIGHTERS, enemy_cap_loadout
from .models import BaseKind, ObjectiveType, Role
from .routes import FT, NM, bearing, dist, offset
from .strike_tasks import KPH

RED_LONG_RANGE = {"Su_27", "Su_30", "MiG_31", "MiG_25PD"}    # v0.41.29: red's long-range class (the Su-27); v0.41.142: the MiG-31 joins it on Levels 2 and 3 (XO 2026-10-24)
RED_CALLIN_ZONE_NM = 25       # ...where it engages inside this circle round the site
RED_CALLIN_NM = 50            # ...and a patrol is called to the SAM site it guards when blue comes this close to that site
CAP_FLEET_KEEPOUT_NM = 78      # Red's known CAP stations stay at least this far from any carrier: the ships' SM-2 reach 70 nm (measured: CAP pairs killed 51 to 67 nm out) + 8 nm margin (v0.41.76: was 90, hand-set)
RELIEF_HORIZON_S = 3600       # v0.41.77: a patrol's relief is flown in this mission when it is due within this long after the time on target (judgment call)
ALERT_REACH_NM = 130          # alert pairs come only from fields this close to the target (the far ones could not arrive in time)
A2A_ZONE_NM = {True: 25, False: 15}
# S45 (XO 2026-11-11, the red counterpart of the F-14B(U) special case): the MiG-31 is a ground-controlled interceptor, not a dogfighter (R-33: a big, heavy missile built against bombers and cruise-missile carriers;
# the aircraft is a heavy Mach 2.8 airframe with a limited g-limit, about 5 g from memory, public reference books, firmness low). It works from inside its own SAM cover and shoots at the R-33's range, so it keeps a larger
# engage circle (judgment call: the R-33's published reach is about 120 km = 65 nm, the circle is a little over half of that) and gets no RED_EXTRA_NM past the SAM cover that the Su-27 gets (scramble.red_station_vs).
RED_STANDOFF = {"MiG_31", "MiG_25PD"}       # S90 P3a: the MiG-25PD is the same kind of ground-controlled interceptor (it keeps the MiG-31's engage circle and stays inside its SAM cover; judgment call: its R-40's reach is shorter than the R-33's, so the circle is generous)
RED_STANDOFF_ZONE_NM = 40


def a2a_zone_nm(tname) -> int:
    """The engage circle (nm) of a red fighter type on patrol / alert: the stand-off interceptor's, else 25 for the long-range class and 15 for the rest."""
    return RED_STANDOFF_ZONE_NM if tname in RED_STANDOFF else A2A_ZONE_NM[tname in RED_LONG_RANGE]


def works_beyond_cover(tname) -> bool:
    """May this type work beyond its SAM cover (scramble.RED_EXTRA_NM)? The Su-27 may, the stand-off MiG-31 may not."""
    return tname in RED_LONG_RANGE and tname not in RED_STANDOFF
# v0.41.111, the base-BARCAP call-in (XO 2026-10-22): when the scramblers are called, the patrols that can reach the hotspot are called to it too, stay a while, then
# fly back to their station. The route has a hotspot leg AFTER the landing point and a Lua SwitchWaypoint jumps a CALLED pair onto it (probe runs of 2026-10-22:
# a flag-released orbit works but sends every pair there at the end of its shift; a pushed engage task never came back; GoToWaypoint is not supported by DCS;
# SwitchWaypoint worked, immediately with from = 1, only after the leg with from = the current waypoint).
CALLIN_REACH_NM = 110         # a patrol answers a hotspot at most this far from its station (judgment call)
CALLIN_MIN_NM = 10            # ...and it is not worth a call when the hotspot is this close already
CALLIN_LUA_DELAY_S = 5         # v0.41.114: the call triggers wait this long, so the Lua that defines SQE_CALLIN (TimeAfter 1) has run
CALLIN_ZONE_NM = 40           # v0.41.115: a called pair engages inside this circle round its hotspot (was 25: the SEAD shooters launched about 36 nm out and never came inside); still capped by the CAP engage limit (judgment call)
CONTEST_NM = 40               # v0.41.119 (XO 2026-10-22: red hums along while its SAMs are destroyed): a patrol guarding a SAM site is called in whatever the odds when blue's shooters (or the target) come this close to that site (judgment call: about the HARM launch distance, 36-40 nm in the runs)
CALLIN_ARRIVE_BEFORE_S = 420  # the call waits so the pair reaches its hotspot this long before the package's time on target (the SEAD shooters launch about then; judgment call). XO 2026-10-22: the run called them at 42 s, they left at 600-1055 s, the HARMs flew at 1093 s
CALLIN_AFTER_TOT_S = 300      # ...and stays this long after the time on target (the HARMs are still flying; judgment call)
CALLIN_STAY_S = 480           # how long a called pair stays at the hotspot before it flies back (judgment call: 8 minutes)
ALERT_ZONE_NM = 40               # v0.41.120: an alert pair engages inside this circle round its station (the call-in hotspot's size; judgment call)
ALERT_ON_STATION_S = 420         # ...and is called by the clock so that it is on station this long before the TOT (as the call-in patrols, CALLIN_ARRIVE_BEFORE_S)
ALERT_RAMP_LAG_S = 300           # ...allowing this from the call to the air for a hot-ramp pair (XO's runs: 200 to 340 s) and
ALERT_DASH_KT = 500              # v0.41.123: an alert pair flies its leg to the station at this speed (was the patrol's 400; Nalchik pairs, 120 nm out, took 1000 s; judgment call, Su-27 / MiG-29 cruise is faster)
ALERT_CLOCK_MIN_S = 60          # ...and only when that call time is at least this far into the mission
ALERT_RWY_LAG_S = 120            # ...this for a pair that waits for the runway (about 2 minutes)
ALERT_STAY_AFTER_TOT_S = 1200   # a scrambled pair flies home this long after the time on target (was an hour, i.e. never in the sortie)
CALLIN_LUA = (
    "SQE_CALLED = SQE_CALLED or {}; "
    "function SQE_CALLIN(n, hot, back, stay, bf) "
    "if SQE_CALLED[n] then return end; "
    "local g = Group.getByName(n); if not g or not g:isExist() then return end; "
    "if trigger.misc.getUserFlag(tostring(bf)) == 1 then return end; "
    "SQE_CALLED[n] = true; "
    "pcall(function() g:getController():setCommand({id='SwitchWaypoint', params={fromWaypointIndex=1, goToWaypointIndex=hot}}) end); "
    "env.info('SQECALLIN ' .. n .. ' called at ' .. math.floor(timer.getTime())); "
    "timer.scheduleFunction(function() local gg = Group.getByName(n); "
    "if gg and gg:isExist() and trigger.misc.getUserFlag(tostring(bf)) ~= 1 then "
    "pcall(function() gg:getController():setCommand({id='SwitchWaypoint', params={fromWaypointIndex=1, goToWaypointIndex=back}}) end); "
    "env.info('SQECALLIN ' .. n .. ' back to station at ' .. math.floor(timer.getTime())) end end, nil, timer.getTime() + stay) "
    "end"
)


class RedAirPicture:
    def _fighter_wings(self, tx, ty):
        st = self.state
        wings = [(w, st.assets[w.base_asset_id]) for w in st.enemy_air if w.available > 0 and not st.assets[w.base_asset_id].destroyed and not runways.is_closed(st, w.base_asset_id)
                 and w.fighter_types()]
        def wing_distance_to_target(wing_entry):
            return dist(wing_entry[1].x, wing_entry[1].y, tx, ty)
        wings.sort(key=wing_distance_to_target)
        return wings

    def _plan_cap_stations(self, package, tx, ty, geom, keepout) -> list:
        """Known enemy CAP stations: the enemy's own air plan for the day (redair.py) decides which patrol pairs are up at the time on target near the
        target or the route, and where (20-25 nm in front of their own base, or over the contested sector for a sweep). The stations here are only moved
        clear of the tanker, AWACS, HVAACAP and the fleet. How many enemy fighters there are overall is still the package's threat size; patrols
        fill the first places, the rest are alert aircraft."""
        self._red_sel = []
        n_fl = package.n_def // 2
        if package.objective.type == ObjectiveType.FLEET_DEFENSE or n_fl <= 0 or not self._fighter_wings(tx, ty):
            return []
        redair.ensure(self.state, self.d)
        tot_min = self._start_min + 20                              # the time on target is not known yet; a package is over the target about 20 minutes in
        self._red_sel = redair.pick(self.state, tot_min, [geom.push, geom.ip, (tx, ty)], tx, ty, max(1, math.ceil(n_fl / 2)))
        keepout = list(keepout) + self._fleet_keepout()
        out, kept = [], []
        pts_ = [geom.push, geom.ip, (tx, ty)]
        for f in self._red_sel:
            sx, sy = f["x"], f["y"]
            for kx, ky, knm in keepout:
                if dist(sx, sy, kx, ky) < knm * NM:
                    sx, sy = offset(kx, ky, bearing(kx, ky, sx, sy), knm * NM)
            # v0.41.75: the keep-out pushes a station AWAY from our marshal point, fields and carrier (130 nm round the boat): that is what put red's patrols
            # behind the target in XO's v0.41.74 run (station 36 nm past the SA-10). A patrol that ends up behind the target is not in the fight: left out.
            if redair.beyond_nm(sx, sy, pts_, tx, ty) > redair.BEHIND_NM:
                continue
            kept.append(f)
            out.append({"x": sx, "y": sy, "side": self._cap_side(sx, sy, tx, ty)})
        self._red_sel = kept
        return out

    def _spawn_red_relief(self, pf, cp, i, manifest, skill, tot_s, tx, ty, alt, spd) -> None:
        """v0.41.77, BARCAP step 3: a patrol's RELIEF. The planned chain (barcap.chain) has the next sortie of the same area start 10 minutes before the
        one on station leaves; when that falls inside this mission, the relief pair is flown: it waits on its field like an alert pair (hidden, put on the
        runway when called) and a timed trigger calls it so it reaches the station when its window opens. The pair on station stays until its own window
        ends, so the station is never empty. Not flown when the wing has no second pair, the airfield is gone, or the unit limit is reached."""
        st = self.state
        def start_of_flight(flight):
            return flight["start"]
        nxt = min((f for f in (st.red_air or {}).get("flights", []) if f.get("area") and f["area"] == pf.get("area") and f["kind"] == "CAP"
                   and f["id"] != pf["id"] and pf["start"] < f["start"] <= pf["end"]), key=start_of_flight, default=None)
        if nxt is None:
            return
        t_arr = (nxt["start"] - self._start_min) * 60
        if t_arr <= 60 or t_arr > tot_s + RELIEF_HORIZON_S:
            return
        w, a = st.enemy_air_at(nxt["wing"]), st.assets.get(nxt["wing"])
        if w is None or a is None or a.destroyed or 2 > self._units_room():
            return
        ap = self.t.airports.get(a.airport) if a.airport else None
        if ap is None:
            return
        sq = _res.pick_red_hold(st, w, self._hold_drawn, {nxt["type"]}) or _res.pick_red_hold(st, w, self._hold_drawn, ENEMY_FIGHTERS)      # v0.41.343 (Phase 6a): the relief pair comes out of the wing's reaction hold; none held, no relief
        if sq is None:
            return
        tname = sq.aircraft
        load = enemy_cap_loadout(tname)
        def pt(x, y):
            return mapping.Point(x, y, self.t)
        sx, sy = cp["x"], cp["y"]
        g, _how = self._alert_group(self.red, f"Relief {i + 1}", getattr(planes, tname), ap, task.CAP, None, 2, (sx, sy))
        self._alerts[-1]["sq"] = sq.id
        t_go = int(max(30, t_arr - dist(a.x, a.y, sx, sy) / spd - 120 - 90))          # flight time + the taxi the runway start no longer does + a minute's slack
        trig = triggers.TriggerOnce(comment=f"relief {g.name}")
        trig.add_condition(condition.TimeAfter(t_go))
        trig.add_action(action.SetFlag(self._alerts[-1]["f"]))
        self.m.triggerrules.triggers.append(trig)
        self._call_by_flag(g, _how, self._alerts[-1]["f"])
        ct = task.ControlledTask(task.OrbitAction(int(alt), int(spd)))
        ct.stop_after_time(int(max(t_arr + 300, (nxt["end"] - self._start_min) * 60)))
        g.add_waypoint(pt(sx, sy), alt, spd, "CAP").tasks.append(ct)
        g.add_waypoint(pt(*offset(sx, sy, bearing(sx, sy, tx, ty) + cp.get("side", 90), 20 * NM)), alt, spd, "CAP2")
        self._land_home(g, ap)
        gx, gy = sx, sy
        self._limit_engage(g, 0, None, (gx, gy, min(a2a_zone_nm(tname), self.o.enemy_cap_engage_nm or 999)))
        names = []
        for j, u in enumerate(g.units, 1):
            u.name = self._red_unit_name(f"ENM-{a.id}-R{i}-{j}"); u.pylons = copy.deepcopy(load); names.append(u.name); self._note_jam(u)
        g.set_skill(skill)
        if self.o.enemy_unlimited_fuel:
            g.points[0].tasks.append(task.SetUnlimitedFuelCommand(True))
        manifest.add("enemy_air", w.base_asset_id, names, ac=tname, grp=g.name)
        self._commit_register("red", g, blue_commit.red_reach_nm(tname), 0, int(max(t_arr + 300, (nxt["end"] - self._start_min) * 60)))      # S160
        relief_line = f"Relief for that patrol: a pair of {tname.replace('_', '-')} from {self._short(a.name)} on station {redair.hhmm(nxt['start'])}."
        if relief_line not in self._red_intel:            # two pairs of one type from one field relieving at the same minute would print the same line twice
            self._red_intel.append(relief_line)

    def _spawn_red_standby(self, pf, cp, i, gname, bf, wings, manifest, skill, tot_s, tx, ty, alt, spd) -> None:
        """v0.41.79: the standby of a red patrol. The hook watches the pair (a jet down, winchester or bingo: the pair leaves) and COVER_DELAY_S later calls
        the NEAREST red field that has a spare pair (XO: "nearest field replaces"): it waits hidden like an alert pair, appears on the runway when
        called and flies to the patrol's station for the rest of its window. Not built when no field within reach has four fighters, or at the unit limit
        (the pair is still watched and sent home)."""
        sx, sy = cp["x"], cp["y"]
        end_s = int(max(tot_s + 300, (pf["end"] - self._start_min) * 60))
        ent = {"g": gname, "n": 2, "bf": bf, "rf": 0, "u": float(end_s)}
        self._cover.append(ent)
        def first_field_of(candidate):
            return candidate[0]
        cands = sorted(((dist(a_.x, a_.y, sx, sy), w_, a_) for w_, a_ in wings if _res.red_hold_left(self.state, w_, self._hold_drawn, ENEMY_FIGHTERS) >= 2 and a_.airport), key=first_field_of)
        if not cands or cands[0][0] > ALERT_REACH_NM * NM or 2 > self._units_room():
            return
        _d, w, a = cands[0]
        ap = self.t.airports.get(a.airport)
        if ap is None:
            return
        sq = _res.pick_red_hold(self.state, w, self._hold_drawn, {pf["type"]}) or _res.pick_red_hold(self.state, w, self._hold_drawn, ENEMY_FIGHTERS)      # v0.41.343 (Phase 6a)
        if sq is None:
            return
        tname = sq.aircraft
        load = enemy_cap_loadout(tname)
        def pt(x, y):
            return mapping.Point(x, y, self.t)
        g, _how = self._alert_group(self.red, f"Standby {i + 1}", getattr(planes, tname), ap, task.CAP, None, 2, (sx, sy))
        self._alerts[-1]["sq"] = sq.id
        ent["rf"] = self._alerts[-1]["f"]
        self._call_by_flag(g, _how, ent["rf"])
        ct = task.ControlledTask(task.OrbitAction(int(alt), int(spd)))
        ct.stop_after_time(end_s + 900)
        g.add_waypoint(pt(sx, sy), alt, spd, "CAP").tasks.append(ct)
        g.add_waypoint(pt(*offset(sx, sy, bearing(sx, sy, tx, ty) + cp.get("side", 90), 20 * NM)), alt, spd, "CAP2")
        self._land_home(g, ap)
        self._limit_engage(g, 0, None, (sx, sy, min(a2a_zone_nm(tname), self.o.enemy_cap_engage_nm or 999)))
        names = []
        for j, u in enumerate(g.units, 1):
            u.name = self._red_unit_name(f"ENM-{a.id}-S{i}-{j}"); u.pylons = copy.deepcopy(load); names.append(u.name); self._note_jam(u)
        g.set_skill(skill)
        if self.o.enemy_unlimited_fuel:
            g.points[0].tasks.append(task.SetUnlimitedFuelCommand(True))
        manifest.add("enemy_air", w.base_asset_id, names, ac=tname, grp=g.name)
        self._commit_register("red", g, blue_commit.red_reach_nm(tname), 0, end_s + 900)      # S160: a standby pair commits once airborne

    def _arm_callin(self, g, ap, st_xy, hot_xy, zone_nm, alt, spd, end_s, tot_s, bf_, cp, tx, ty, cap2=None, land=None) -> None:
        """v0.41.111: adds the hotspot leg AFTER the landing point of a patrol route: HOTSPOT (orbit, engages inside its own circle), BACK (orbit on the
        station until the shift ends), the racetrack leg and a second landing. Nothing flies it unless a SwitchWaypoint (SQE_CALLIN) jumps the pair onto
        it. A pair sent home by the hook (bf_) ends both orbits at once and goes home. v0.41.112 (blue): `cap2` is the racetrack leg's end point and
        `land` the way home, when the caller has its own (a carrier deck, a staggered recovery point)."""
        def pt(x, y):
            return mapping.Point(x, y, self.t)
        sx, sy = st_xy
        hx, hy = hot_xy
        w_h = g.add_waypoint(pt(hx, hy), alt, spd, "HOTSPOT")
        hot_idx = len(g.points)
        w_h.tasks.append(task.EngageTargetsInZone(mapping.Vector2(hx, hy), int(zone_nm * NM), [task.Targets.All.Air]))
        ch = task.ControlledTask(task.OrbitAction(int(alt), int(spd)))
        ch.stop_after_time(int(tot_s + 7200))
        ch.stop_if_user_flag(bf_, True)
        w_h.tasks.append(ch)
        cb = task.ControlledTask(task.OrbitAction(int(alt), int(spd)))
        cb.stop_after_time(int(end_s))
        cb.stop_if_user_flag(bf_, True)
        g.add_waypoint(pt(sx, sy), alt, spd, "BACK").tasks.append(cb)
        g.add_waypoint(pt(*(cap2 or offset(sx, sy, bearing(sx, sy, tx, ty) + cp.get("side", 90), 20 * NM))), alt, spd, "CAP2")
        if land is not None:
            land(g)
        else:
            self._land_home(g, ap)
        stay = int(dist(sx, sy, hx, hy) / max(spd / 3.6, 1.0)) + CALLIN_STAY_S       # v0.41.112: `spd` is km/h, the distance metres: the transit was a third of the real one (it left the hotspot early)
        self._hot_calls.append({"g": g.name, "hot": hot_idx, "back": hot_idx + 1, "stay": stay, "bf": bf_})

    def _red_threat(self, package, geom, x, y):
        """v0.41.119: the blue shooters' launch point nearest (x, y) (the points the TARCAP / escort use), else None."""
        lps = (getattr(self, "_launch_pts", None) or {}).get(package.id) or self._launch_points(package, geom)
        nearest_launch_point = None
        nearest_launch_m = None
        for launch_point in lps:
            launch_m = dist(x, y, launch_point[0], launch_point[1])
            if nearest_launch_m is None or launch_m < nearest_launch_m:
                nearest_launch_point = launch_point
                nearest_launch_m = launch_m
        return nearest_launch_point

    def _contested(self, site_xy, tx, ty, package, geom) -> bool:
        """v0.41.119: is the SAM site a red patrol guards within CONTEST_NM of blue's shooters' launch points or of the target?"""
        lps = (getattr(self, "_launch_pts", None) or {}).get(package.id) or self._launch_points(package, geom)
        return any(dist(site_xy[0], site_xy[1], q[0], q[1]) <= CONTEST_NM * NM for q in list(lps) + [(tx, ty)])

    @staticmethod
    def _callin_call(c) -> str:
        return f"SQE_CALLIN('{c['g']}',{c['hot']},{c['back']},{c['stay']},{c['bf']})"

    def _hot_flag_get(self) -> int:
        """The flag every alert-pair scramble trigger also sets: 'the scramblers have been called' (v0.41.111)."""
        if not self._hot_flag:
            self._flag_n += 1
            self._hot_flag = self._flag_n
        return self._hot_flag

    def _wire_callins(self, wings, tx, ty) -> None:
        """v0.41.111: the call itself. One trigger defines SQE_CALLIN at the start; one fires when the scramblers are called (the flag the alert triggers set,
        or, when the mission has no alert pair, the detection circle of the nearest red field) and calls every armed patrol."""
        t0 = triggers.TriggerOnce(comment="define SQE_CALLIN")
        t0.add_condition(condition.TimeAfter(1))
        t0.add_action(action.DoScript(String(CALLIN_LUA)))
        self.m.triggerrules.triggers.append(t0)
        self._callin_lua = True
        t1 = triggers.TriggerOnce(comment="call in the patrols")
        if self._hot_flag:
            t1.add_condition(condition.FlagIsTrue(self._hot_flag))
        else:
            wa = None
            wing_nearest_m = None
            for wing_entry in wings:
                wing_m = dist(wing_entry[1].x, wing_entry[1].y, tx, ty)
                if wing_nearest_m is None or wing_m < wing_nearest_m:
                    wa = wing_entry
                    wing_nearest_m = wing_m
            zx_, zy_, zr_ = self._field_zone(wa[1], tx, ty)
            zone = self.m.triggers.add_triggerzone(mapping.Point(zx_, zy_, self.t), zr_ * NM, True, f"callin {wa[1].id}")
            t1.add_condition(condition.PartOfCoalitionInZone("blue", zone.id))
        at_ = min([c["at"] for c in self._hot_calls if "at" in c] or [CALLIN_LUA_DELAY_S])
        for c in self._hot_calls:                                      # v0.41.115: the stay runs from the call: until CALLIN_AFTER_TOT_S after the TOT
            if "end" in c:
                c["stay"] = max(c["tr"] + 120, c["end"] - at_)
        t1.add_condition(condition.TimeAfter(max(CALLIN_LUA_DELAY_S, at_)))      # v0.41.114: never before SQE_CALLIN is defined (blue already inside the zone at time 0 gave a script error)
        for c in self._hot_calls:
            t1.add_action(action.DoScript(String(self._callin_call(c))))
        self.m.triggerrules.triggers.append(t1)

    @staticmethod
    def _land_home(g, ap) -> None:
        """v0.41.91: every red patrol / alert route ends with a landing at its own field (before: the last point was an orbit or the station, and a
        pair that ran short was left to DCS). No-op when the field is not on the map."""
        if ap is not None:
            g.land_at(ap)

    def _fleet_keepout(self) -> list:
        """Every carrier in the campaign, whichever package uses it: the escorts' SM-2s reach well past 50 nm, so Red's known CAP stays out of it."""
        return [(b.x, b.y, CAP_FLEET_KEEPOUT_NM) for b in self.state.bases.values() if b.kind == BaseKind.CARRIER]

    def _cap_side(self, sx, sy, tx, ty) -> int:
        """Which way the CAP racetrack leg runs from its station (+90 or -90 off the line to the target): the way that stays further from the fleet."""
        cvs = [(b.x, b.y) for b in self.state.bases.values() if b.kind == BaseKind.CARRIER]
        if not cvs:
            return 90
        h = bearing(sx, sy, tx, ty)
        def far(sd):
            # how far the point 20 nm out on this side is from the nearest carrier group
            side_x, side_y = offset(sx, sy, h + sd, 20 * NM)
            nearest_m = None
            for carrier_x, carrier_y in cvs:
                carrier_m = dist(side_x, side_y, carrier_x, carrier_y)
                if nearest_m is None or carrier_m < nearest_m:
                    nearest_m = carrier_m
            return nearest_m
        return 90 if far(90) >= far(-90) else -90

    def _spawn_air_picture(self, package, tx, ty, tot_s, geom, manifest, keepout):
        """Known CAP flights are airborne from t=0 on briefed stations. The rest of the defenders are alert aircraft sitting on real
        enemy airfields; they take off (scramble) when the package is detected inside the field's detection zone."""
        if package.objective.type == ObjectiveType.FLEET_DEFENSE:
            raid_extra = package.extra or {}
            first_wave = raid_extra.get("layer_of") or raid_extra.get("flank_after")
            if first_wave and first_wave in getattr(self, "_layer_present", ()) and first_wave != package.objective.id and first_wave not in self._layer_impact and first_wave not in self._layer_gone:
                # S183 / S186: this raid goes in behind another raid of the mission (a second SEAD wave, a flank raid): it is built after the mission's other packages, when that raid's missile time is known (`MissionBuilder.build`)
                self._deferred_raid = (package, tx, ty, tot_s, geom, manifest)
                return
            return self._spawn_raid(package, tx, ty, tot_s, geom, manifest)
        st, d, r = self.state, self.d, self.vrng
        n_fl = package.n_def // 2
        if n_fl <= 0:
            return
        wings = self._fighter_wings(tx, ty)
        if not wings:
            return
        skill = getattr(Skill, ai_skill(self.o, "red", d), Skill.High)
        def pt(x, y):
            return mapping.Point(x, y, self.t)
        n_cap = len(self._cap_plan)                         # the planned patrol pairs that are up (redair.py); the rest of the defenders are alert aircraft
        alt, spd = 22000 * FT, 400 * KPH
        # v0.41.20: no needless banzai for red. Blue air-to-air jets in this fight (escorts, sweeps, support CAP) against red's doctrine (redair.commits)
        blue_aa = sum(f.count for f in package.flights if f.role in (Role.TARCAP, Role.ESCORT, Role.SWEEP, Role.CAP))
        tga_ = st.assets.get(package.objective.target_id) if package.objective.target_id else None
        from .war import covering_sams
        own_ = (tm.cluster_ids(tga_) | {x_.id for x_ in covering_sams(st, tga_)}) if tga_ is not None else set()   # the sites blue comes for: defended at any odds
        self._red_held, self._red_contest, self._alert_clock = [], [], []
        self._hot_calls, self._hot_flag = [], 0
        for i in range(n_fl):
            sq_ = None
            if i < n_cap:
                pf_ = self._red_sel[i]
                w, a = st.enemy_air_at(pf_["wing"]), st.assets[pf_["wing"]]
                tname = pf_["type"] if pf_["type"] in w.types_up else r.choice(w.fighter_types())
                if pf_["kind"] == "SWEEP" and dist(pf_["x"], pf_["y"], tx, ty) <= 60 * NM and not redair.commits(d, [tname] * 2, blue_aa):
                    self._red_held.append({"id": pf_["id"], "why": "sweep"})      # outgunned: this sweep stays home today
                    continue
            else:
                if not getattr(self, "_detect_full", True):
                    continue                                  # v0.41.346 (Phase 7a): red did not see this package (detection.cast = "barcap"): no alert pair; the planned CAP picture still flies
                near_ = [wa for wa in wings if dist(wa[1].x, wa[1].y, tx, ty) <= ALERT_REACH_NM * NM]   # v0.41.1: only fields that can reach the fight
                if not near_:
                    continue
                for k_ in range(len(near_)):                # v0.41.343 (Phase 6a): an alert pair comes out of its wing's reaction hold; the next field is tried when a wing has none held, no hold anywhere, no pair
                    w, a = near_[(i + k_) % len(near_)]
                    sq_ = _res.pick_red_hold(st, w, self._hold_drawn, ENEMY_FIGHTERS)
                    if sq_ is not None:
                        break
                if sq_ is None:
                    continue
                tname = sq_.aircraft
            cls = getattr(planes, tname)
            load = enemy_cap_loadout(tname)
            dd = dist(a.x, a.y, tx, ty)
            if i < n_cap:                                   # known CAP, on station from the start
                cp = self._cap_plan[i]
                sx, sy = cp["x"], cp["y"]
                for kx, ky, knm in keepout:                 # tanker / AWACS / HVAACAP stay well clear as well
                    if dist(sx, sy, kx, ky) < knm * NM:
                        sx, sy = offset(kx, ky, bearing(kx, ky, sx, sy), knm * NM)
                self._bandit_stations.append((sx, sy))       # S89 B1: a known CAP station is a wake detector (`_wire_dormant`)
                gx, gy, galt = self._sep(sx, sy, alt, bearing(sx, sy, tx, ty))
                g = self.m.flight_group(self.red, f"Bandit {i + 1}", cls, None, pt(gx, gy), altitude=galt, speed=spd, maintask=task.CAP, group_size=2)
                ct = task.ControlledTask(task.OrbitAction(int(alt), int(spd)))
                ct.stop_after_time(int(max(tot_s + 300, (pf_["end"] - self._start_min) * 60)))       # on station until its planned window ends
                self._flag_n += 1; bf_ = self._flag_n
                ct.stop_if_user_flag(bf_, True)                                                       # v0.41.79: the hook sends a pair home that lost a jet / is winchester / bingo
                g.add_waypoint(pt(sx, sy), alt, spd, "CAP").tasks.append(ct)
                bd_ = bearing(tx, ty, sx, sy)
                self._red_intel.append(f"Reported enemy {'fighter sweep' if pf_['kind'] == 'SWEEP' else 'patrol'}: a pair of {tname.replace('_', '-')} from "
                                       f"{self._short(a.name)}, {dist(sx, sy, tx, ty) / NM:.0f} nm {reactive.compass(bd_)} of the target, {redair.hhmm(pf_['start'])}-{redair.hhmm(pf_['end'])}.")
                g.add_waypoint(pt(*offset(sx, sy, bearing(sx, sy, tx, ty) + cp.get("side", 90), 20 * NM)), alt, spd, "CAP2")
                self._land_home(g, self.t.airports.get(a.airport) if a.airport else None)
                # the same rule as ours: a patrol engages inside a circle round its station, it does not chase a target home
                self._limit_engage(g, 0, None, (gx, gy, min(a2a_zone_nm(tname), self.o.enemy_cap_engage_nm or 999)))   # v0.41.29: by class (Su-27 25 nm, the rest 15)
                callin_ = pf_.get("gx") is not None and pf_["kind"] == "CAP"
                if callin_ and pf_.get("guard") not in own_:
                    mates_ = [q_["type"] for q_ in self._red_sel[:n_cap] if q_.get("guard") == pf_.get("guard") and q_["kind"] == "CAP"]
                    if self._contested((pf_["gx"], pf_["gy"]), tx, ty, package, geom):
                        self._red_contest.append(pf_["id"])                 # v0.41.119: blue's shooters are at its site: it fights whatever the odds
                    elif not redair.commits(d, [t_ for t_ in mates_ for _ in (0, 1)], blue_aa):
                        callin_ = False                                     # outgunned and its site is not the target: it holds its station
                        self._red_held.append({"id": pf_["id"], "why": "callin"})
                ap_home = self.t.airports.get(a.airport) if a.airport else None
                end_s_ = int(max(tot_s + 300, (pf_["end"] - self._start_min) * 60))
                # v0.41.111: called in with the scramblers, to the station an alert pair of its own field would take (a pair that is outgunned stays home:
                # `callin_` is already false for one that guards a site which is not the target; a patrol with no site link is checked here)
                hot_xy, zone_nm = None, max(a2a_zone_nm(tname), min(CALLIN_ZONE_NM, self.o.enemy_cap_engage_nm or 999))
                if pf_["kind"] == "CAP" and (callin_ or (pf_.get("gx") is None and redair.commits(d, [tname] * 2, blue_aa))):
                    # v0.41.119: forward toward the shooters (the longer-range type works further beyond its SAM cover)
                    (hx_, hy_), _why = scramble.red_station_vs(st, (a.x, a.y), tx, ty, self._red_threat(package, geom, a.x, a.y), works_beyond_cover(tname))
                    if CALLIN_MIN_NM <= dist(sx, sy, hx_, hy_) / NM <= CALLIN_REACH_NM and not any(dist(hx_, hy_, kx, ky) < knm * NM for kx, ky, knm in self._fleet_keepout()):
                        hot_xy = (hx_, hy_)
                if hot_xy is None and callin_:
                    hot_xy, zone_nm = (pf_["gx"], pf_["gy"]), RED_CALLIN_ZONE_NM       # v0.41.10: the site it guards
                if hot_xy is not None:
                    self._arm_callin(g, ap_home, (sx, sy), hot_xy, zone_nm, alt, spd, end_s_, tot_s, bf_, cp, tx, ty)
                    tr_ = dist(sx, sy, *hot_xy) / max(spd / 3.6, 1.0)           # v0.41.115: called so it is at the hotspot CALLIN_ARRIVE_BEFORE_S before the TOT
                    self._hot_calls[-1].update(at=max(CALLIN_LUA_DELAY_S, int(tot_s - CALLIN_ARRIVE_BEFORE_S - tr_)), tr=int(tr_), end=int(tot_s + CALLIN_AFTER_TOT_S))
                if callin_ and hot_xy is not None:
                    # v0.41.10: when blue comes within RED_CALLIN_NM of the SAM site this pair guards it is called as well (v0.41.111: by the hotspot leg of
                    # its route, so it comes back to its station; the pushed engage task never did)
                    zc_ = self.m.triggers.add_triggerzone(pt(pf_["gx"], pf_["gy"]), RED_CALLIN_NM * NM, True, f"callin {g.name}")
                    tc_ = triggers.TriggerOnce(comment=f"call in {g.name} to {pf_.get('guard')}")
                    tc_.add_condition(condition.PartOfCoalitionInZone("blue", zc_.id))
                    hc_ = dict(self._hot_calls[-1])                         # v0.41.118: this trigger waits for the strike too (XO 2026-10-22 run: it called the patrols at 5 and 42 s)
                    hc_["stay"] = max(hc_["tr"] + 120, hc_["end"] - hc_["at"])
                    tc_.add_condition(condition.TimeAfter(max(CALLIN_LUA_DELAY_S, hc_["at"])))
                    tc_.add_action(action.DoScript(String(self._callin_call(hc_))))
                    self.m.triggerrules.triggers.append(tc_)
                    self._callins.append({"g": g.name, "site": pf_.get("guard")})
            else:                                           # alert: on the runway, scrambles when detected
                ap = self.t.airports.get(a.airport) if a.airport else None
                if ap is None:
                    continue
                g, how_ = self._alert_group(self.red, f"Alert {i + 1}", cls, ap, task.CAP, None, 2, (tx, ty))
                self._alerts[-1]["sq"] = sq_.id
                if how_ == "ramp":
                    g.add_trigger_action(task.StartCommand())
                    g.uncontrolled = True
                trig = triggers.TriggerOnce(comment=f"scramble {g.name}")
                clock_ = None                                  # v0.41.120: a second, timed trigger (below) for a field close enough to be useful
                if package.flights and any(fl.role == Role.CAS for fl in package.flights):
                    # friendly ground troops sit on the target, so a zone there would fire at once: scramble on a clock instead
                    t_go = max(5, int(tot_s - 120 - 90 - dd / (430 * 0.514444)))
                    trig.add_condition(condition.TimeAfter(t_go))
                else:
                    zx_, zy_, zr_ = self._field_zone(a, tx, ty)
                    zone = self.m.triggers.add_triggerzone(pt(zx_, zy_), zr_ * NM, True, f"detect {a.id}")
                    trig.add_condition(condition.PartOfCoalitionInZone("blue", zone.id))
                    (ix0_, iy0_), _w0 = scramble.red_station_vs(st, (a.x, a.y), tx, ty, self._red_threat(package, geom, a.x, a.y), works_beyond_cover(tname))
                    far_nm_ = dist(a.x, a.y, ix0_, iy0_) / NM
                    t_clk = tot_s - ALERT_ON_STATION_S - (ALERT_RAMP_LAG_S if how_ == "ramp" else ALERT_RWY_LAG_S) - far_nm_ * NM / (ALERT_DASH_KT * 0.514444)
                    t_clk = max(t_clk, ALERT_CLOCK_MIN_S)        # v0.41.123 (XO 2026-10-23 runs): an early TOT made the call fall below the floor and the clock was dropped, so the pair waited for the detection circle (called at 850 s, on station after the strike): call it at the floor instead
                    if far_nm_ <= CALLIN_REACH_NM:
                        # v0.41.120 (XO 2026-10-23 run: both alert pairs were called 160 s before the TOT and airborne 140 to 175 s after it): the pair is also called
                        # on a clock, early enough to be on station ALERT_ON_STATION_S before the TOT: ramp / runway delay + the flight to the station. Whichever
                        # trigger fires first sets the done flag, the other then stays quiet.
                        self._flag_n += 1; done_ = self._flag_n
                        clock_ = (done_, int(t_clk))
                        trig.add_condition(condition.FlagIsFalse(done_))
                trig.add_action(action.SetFlag(self._alerts[-1]["f"]) if how_ == "rwy" else action.AITaskPush(g.id, 1))
                if how_ == "ramp":
                    trig.add_action(action.SetFlag(self._alerts[-1]["f"]))
                if self._hot_calls:
                    trig.add_action(action.SetFlag(self._hot_flag_get()))      # v0.41.111: the patrols are called with the scramblers
                if clock_ is not None:
                    trig.add_action(action.SetFlag(clock_[0]))
                    tk_ = triggers.TriggerOnce(comment=f"scramble {g.name} on the clock")
                    tk_.add_condition(condition.TimeAfter(clock_[1]))
                    tk_.add_condition(condition.FlagIsFalse(clock_[0]))
                    for act_ in trig.actions:
                        tk_.add_action(act_)
                    self.m.triggerrules.triggers.append(tk_)
                    self._alert_clock.append({"g": g.name, "t": clock_[1]})
                self.m.triggerrules.triggers.append(trig)
                ct = task.ControlledTask(task.OrbitAction(int(alt), int(spd)))
                ct.stop_after_time(int(tot_s + ALERT_STAY_AFTER_TOT_S))                  # v0.41.111: was an hour (= never in the sortie)
                (ix_, iy_), _why = scramble.red_station_vs(st, (a.x, a.y), tx, ty, self._red_threat(package, geom, a.x, a.y), works_beyond_cover(tname))   # v0.41.91: a defensive station, not the target itself; v0.41.119: forward toward the shooters
                wi_ = g.add_waypoint(pt(ix_, iy_), alt, ALERT_DASH_KT * KPH, "INTERCEPT")
                wi_.tasks.append(ct)
                # v0.41.120 (XO 2026-10-23 run: two pairs orbited 24 nm from the F-14 TARCAP for 12 minutes and never fired): the station waypoint carried only the
                # orbit, so the "engage air" order of the first point was gone. It now has its own engage circle round the station, like a patrol's.
                wi_.tasks.append(task.EngageTargetsInZone(mapping.Vector2(ix_, iy_), int(max(a2a_zone_nm(tname), min(ALERT_ZONE_NM, self.o.enemy_cap_engage_nm or 999)) * NM), [task.Targets.All.Air]))
                self._land_home(g, ap)
            names = []
            for j, u in enumerate(g.units, 1):
                u.name = self._red_unit_name(f"ENM-{a.id}-{i}-{j}"); u.pylons = copy.deepcopy(load); names.append(u.name); self._note_jam(u)
            g.set_skill(skill)
            if self.o.enemy_unlimited_fuel:
                g.points[0].tasks.append(task.SetUnlimitedFuelCommand(True))
            if not load:
                self.warns.append(f"{tname}: no air-to-air loadout found; spawned unarmed")
            manifest.add("enemy_air", w.base_asset_id, names, ac=tname, grp=g.name)
            # S160: a red patrol / sweep commits until its planned window ends, an alert pair until it flies home
            if i < n_cap:
                commit_end_ = int(max(tot_s + 300, (pf_["end"] - self._start_min) * 60))
            else:
                commit_end_ = int(tot_s + ALERT_STAY_AFTER_TOT_S)
            self._commit_register("red", g, blue_commit.red_reach_nm(tname), 0, commit_end_)
            if i < n_cap and pf_["kind"] == "CAP" and getattr(self, "_detect_full", True):     # v0.41.346: an unseen package draws no standby or relief pair either
                self._spawn_red_relief(pf_, self._cap_plan[i], i, manifest, skill, tot_s, tx, ty, alt, spd)
                self._spawn_red_standby(pf_, self._cap_plan[i], i, g.name, bf_, wings, manifest, skill, tot_s, tx, ty, alt, spd)
        if self._hot_calls:
            self._wire_callins(wings, tx, ty)
