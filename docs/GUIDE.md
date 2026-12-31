# Squadron Campaign Engine (SQE): setup and first run

Windows + Visual Studio Code. Everything below is copy-paste. Budget about 20 minutes for first-time setup.
For what changed in each version see `docs/CHANGES.md`; for how the campaign works and its rules see `docs/CAMPAIGN.md`; for adding a map see `docs/THEATRES.md`.

---------------------------------------------------------------------------------------------------

## 1. What you need installed

| Need | Why | Get it |
|---|---|---|
| **Python 3.13 or 3.14, 64-bit** | runs SQE | python.org/downloads. **Tick "Add python.exe to PATH"** in the installer. |
| **Git** | the F-14B(U) lives in a pydcs *fork* that pip downloads from GitHub | git-scm.com/download/win (defaults are fine) |
| **VS Code** + the **Python** extension (Microsoft) | editor/debugger | code.visualstudio.com, then Extensions (Ctrl+Shift+X) -> "Python" |
| DCS World with the module of the jet you want to fly | to fly the missions | F-14B(U) or F-14B, F/A-18C, F-16C, F-15C, A-10C or A-10A |

Close and reopen VS Code after installing Python/Git so they are on PATH.

Check in a terminal (`Ctrl+` ` in VS Code):
```
py --version
git --version
```
Both must print a version.

---------------------------------------------------------------------------------------------------

## 2. Open the project and install the packages

1. Put the `SQE` folder somewhere simple, e.g. `C:\Dev\SQE` (avoid OneDrive and Program Files).
2. VS Code -> **File > Open Folder...** -> pick the `SQE` folder (the one containing `sqe`, `tools`, `docs`).
3. Open a terminal (**Terminal > New Terminal**, PowerShell) and run:

```
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

* If PowerShell says *"running scripts is disabled"*, run this once, then activate again:
  `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
* The `pydcs` line downloads from GitHub, so it needs internet and Git. It takes a minute.
* When VS Code asks *"We noticed a new environment"*, click **Yes**. Otherwise press `Ctrl+Shift+P`
  -> **Python: Select Interpreter** -> choose `.venv`.

Verify the right pydcs got installed (it must know the F-14BU):
```
python -c "from dcs import planes; print(planes.F_14BU.id)"
```
It must print `F-14BU`. If it errors, see Troubleshooting.

---------------------------------------------------------------------------------------------------

## 3. First run

**A. Headless self-test (no DCS, no window)**
```
python tools/smoke_test.py
```
It checks the core functions (campaigns load and save, missions are generated, the required flights are in a package, the
`.miz` structure is sound, every mission's times run in order) and must end with `SMOKE TEST PASSED`. `--list` shows the checks and `--only <name>` runs one.
(Messages like *"Couldn't detect DCS install"* are harmless.)

**B. The app**
```
python -m sqe
```
or press **F5** in VS Code and pick **"SQE: run app"**, or double-click `run.bat`.

First launch:
1. It tells you to open **Settings**. Two fields:
   * **DCS Saves**: `C:\Users\<you>\Saved Games\DCS` (or `...\DCS_Server`). Everything hangs off this folder:
     missions go to `Missions\SQE_Sortie.miz`, results are read from `SQE\SQE_state.json`, campaigns are saved as `SQE\*.sqe`.
   * **DCS**: your DCS World install folder. Only used by the patch button.
2. Tick **Enable DCS scripting access while SQE is open** (SQE asks on first run; it is off until you agree). SQE patches
   `MissionScripting.lua` when it starts and restores it when it closes (a backup, `MissionScripting.lua.sqe.bak`, is saved next
   to the file). This is required for results to come back from DCS. Keep SQE open until the mission is over.
   If your install is under *Program Files* and it says it cannot write, run VS Code (or SQE.exe) **as administrator** once,
   or edit the file by hand. **DCS updates revert it**: patch again after an update.
3. **File > New Campaign**: name it, pick the map, your jet, your squadron, a difficulty level (1 Insurgent, 2 Regional power,
   3 Near-peer) and the start month/day (the year goes with the map: Caucasus 2006, Syria 2001), then OK.
   **Era Equipment** picks the A-10 and F-14 variants, Link 16 and the **Carrier**: the free CVN-74 Stennis, or the DCS Supercarrier
   (only if you own the module: without it DCS cannot load the mission). These are fixed for the campaign's life.
   After your very first campaign SQE opens the **Missions** page: pick a mission on the left and press the blue **FLY** button next to your flight.

**Your campaigns** are on the **Campaigns** page (left, or File > Campaigns): a table of every campaign in `Saved Games\DCS\SQE`, the one played last first, the open one marked.
**Open** (or double click) switches to it, **Rename** changes the name shown (the file keeps its name), **Duplicate** makes a second campaign from where this one stands,
and **Delete** moves the file into `SQE\deleted` (move it back by hand to get it again). SQE names the files itself, so two campaigns may have the same name. A greyed line is a
campaign this version cannot open, with the reason. **Open from file...** opens a save kept somewhere else. The last six saves of each campaign file are in `SQE\backups`. Opening one of them (or a
deleted campaign) with **Open from file...** plays in a copy, so the kept file stays as it is.
SQE still opens the campaign you had open last.

---------------------------------------------------------------------------------------------------

## 4. How a turn works

The campaign runs in **4-hour turns**, six a day, starting on Day 1 at 08:00 (Caucasus) or 00:00 (Syria). Each turn the planner lays out that turn's
packages for both sides; whatever you do not fly is settled by the war simulation. The packages launch in four waves, an hour
apart, so the start times on the Missions tab are spread over the turn's four hours (about four clusters).

1. **Missions** tab (or **Open the Tasking Order** on the Overview, whose top card says how many packages this turn has and how many you can fly): pick a tasking, then press **FLY** on the row of the flight you want to fly (green rows). SQE writes
   `SQE_Sortie.miz` and opens the **sortie drawer** on the right of the window. Base, carrier, tanker and AWACS cover patrols are planned each turn and
   are AI-only. Red raids on your fields, supply sites and troops are listed as "Intercept" jobs with a red border.
   What a raid carries follows its target (runway-piercing bombs on a runway, cluster bombs on troops, anti-radiation missiles
   fired from about 50 nm on a SAM site); the list is in CAMPAIGN.md, section 5.
2. Start DCS, **Mission > Open > Missions > SQE_Sortie.miz**, fly it. The kneeboard has four pages. **Page 1**: comms, and the
   waypoints with their times, numbered the way your jet's cockpit numbers them. **Page 2**: a north-up map of the sortie with your route, the
   bullseye (a bearing line every 30 degrees, range rings in nm), the enemy SAM sites of this mission with their range, airfields, bigger towns
   and a scale. **Page 3**: bingo/joker, IFF, laser code, the bombs each building needs, and the package who's-who. **Page 4**: other packages,
   threats and intelligence. The map leaves out guns, shoulder-fired missiles, SAMs with a reach under 8 nm and sites whose radars are out.
   Its bearings run from map north, as DCS's own radio calls do.
   In the plain F-14B, the AWACS picture comes to the TID over Link 4: set the AWACS frequency from the jet's own kneeboard page
   TACTICAL DATALINK SYSTEMS on the DATA LINK panel (ON, TAC); the carrier's is 336.0.
   In the A-10C, COMM1 (AWACS, tankers, JTAC) is the UHF ARC-164 and COMM2 (your flight, the tower, the divert) is the ARC-210. The ARC-210 always starts in MAN on 133.000: turn its mode switch to PRST for CH1, your flight (the Radio Presets script does it for you when you start with engines running). After a cold start the ARC-164 is on manual too: turn its mode dial to PRESET.
   The bullseye is a card row with its position (WP "-"), not a waypoint in the jet. The divert field is in the recovery block and on COMM2 CH3, not in the table: it is the field whose straight lines from home and from your IP, target and egress cross the fewest live red SAM rings, among the fields no more than 100 nm farther from home than the nearest one. The tanker is not a waypoint at all: the card's notes and the briefing give its TACAN, channel, height and speed; find it on the A/A TACAN.
   On a strike against a supply site with several buildings (a Standoff Strike included), each building has a read-only F10 map mark, **Building A**, **B**, **C** and so on. A is the main target, and the next letters are spread over the site. Your route has one target waypoint per lettered building, **TGT A**, **TGT B**, **TGT C** and so on, all with the same TOT, so you can step through them and pick a building for each wingman; the card lists them, each row naming its building (Building B: Fuel tank), and page 3 of the kneeboard gives each with lat/long and bearing and distance from the main target. The plain F-14B has no room for them: pick them from the RIO Targets menu (below). With a single target (an EWR, a runway) there is one TGT point. DCS has no radio call to attack a named mark: designate the building with your pod, then send the wingman with **Wingman > Engage > My Target**, one wingman at a time.
   A TARCAP, sweep or escort goes home from its station through an **EGR** point about 10 nm along the leg home (in the plain F-14B that EGR is waypoint 3 and the station is the IP nav point). Going home to the carrier, your route has an **RCV** point 30 nm out on your way in, at 10,000 ft: hold the height to there, then go down to the boat, and your wingmen stay with you (no RCV when the route already ends within about 40 nm of the boat). In the plain F-14B the RCV is not one of your waypoints: the card's by-hand rows give it as the boat's TACAN radial at 30 nm.
   Where a leg of your route would cut a live SAM ring, SQE adds turnpoints, **TP1**, **TP2** and so on in flying order, moves your egress point out of the rings, and puts a strike or SEAD IP outside the rings that hold the
   target. The plain F-14B holds only three waypoints, so every other point of its route (WP column "-", the turnpoints too) has its
   position on the line under its row on page 1, as degrees and decimal minutes (enter the minutes and tenths). When they do
   not fit, they are on an extra page after page 1, **ROUTE POINTS (enter by hand)**, in route order with altitude; the map and the pages behind it then move back by one.
3. The sortie drawer updates live: each package's phase and result, how many of your aircraft are airborne. Its colour says where the
   sortie stands: blue *Waiting for DCS*, green *In Flight*, amber *Results Ready* (DCS reported the mission ended, or you loaded a file).
   * **Accept Results** applies exactly what you see.
   * **Load Results File...** lets you point at an `SQE_state.json` yourself.
   * **Abort Sortie** discards the sortie (after a confirm).
   * **Fold away** (or Esc) tucks the drawer into a narrow tab on the right edge, so you can read the Overview, the Forces or the War Log
     while you fly; the tab shows the state and the airborne count, a click opens the drawer again. It never opens by itself while you fly.
     A campaign saved with a sortie built opens with the tab already there.
4. After Accept the drawer shows the **Debrief**; the clock has moved on and the next turn is planned. When the flown turn was the last of
   the day, **Continue** shows the night's after-action report in the drawer too; the last **Continue** empties the drawer and takes you to the Overview.

**Skip Turn** stands down for the turn: its packages are resolved by the war simulation. The **Auto-Skip** box in the sidebar
keeps skipping for you: *Stand-Down Turns* (turns with nothing you can fly), *Night Turns*, and *Crew Rest* (after a flown
sortie, skip until the chosen number of hours has passed). The options add up, and one after-action report lists everything
that was skipped. The report opens in the same drawer as the sortie; **Continue** puts it away (after a flown sortie, it takes you to the Overview).

The **War Log** page keeps every line of the war, laid out like the after-action report: one heading per turn, newest first, your own
sortie's lines under *Your sortie*, each package's result in colour (green succeeded, amber scrubbed or turned back, red failed) with its
details as bullets, then *Overnight* and *Also this turn* (replacements, runways, moves). A campaign saved before v0.41.835 shows its older
lines without the colours. Above the log, **Last debrief** and **Last report** open the last debrief and the last
after-action report again in the drawer, to read; they are kept until SQE closes or another campaign is opened.

The war behind the turns (what is planned, how red fights, how the campaign is won or lost) is in `docs/CAMPAIGN.md`.

Two features worth knowing: **package merging** (Settings > Mission build) flies every package that starts inside the time
windows (15 minutes before and 30 after yours by default) in the same mission, nearest to your target first, and the **unit
limit** there (250 by default) lets you trade detail for performance: over it, the furthest packages are left out first. The
**Target Area Radius** (15 nm) sets how much of the ground war round your target is built. `--full-map` (alone or with the AI test) builds
every sortie with everything on the map, as a stress test, not for play.

**Field Start** and **Carrier Start** (Settings > General). Where your own flight begins. At an airfield, **Field Start**: **Runway** (the default, engines running), **Ramp, Engines Running**, or **Ramp, Cold**. On the carrier, **Carrier Start**: **Catapult** (the default), **Deck, Engines Running**, or **Deck, Cold**. A ramp or deck start puts your takeoff time later, and the times that follow it (marshal, push, time on target, landing, the rest of your package and the enemy raids you intercept) move with it: 5 minutes to taxi (from the deck, 5 minutes to the catapult), plus for a cold start (ramp or deck) 4 minutes (F-15C, A-10A), 10 (F/A-18C) or 12 (F-16C, A-10C, F-14) to start up and align. These are estimates; **Takeoff Buffer** just below is added on top (60 s by default), so raise it if you are slower and lower it if you are quicker. In the F-14 the quick stored-heading alignment works on a cold start. The kneeboard's TAKEOFF row and the briefing say "ramp" or "deck". If the field has no free parking for your flight you start on the runway and SQE says so.

**Radio Presets (A-10C, F-16C)** (Settings > DCS Integration, not installed by default). Your COMM2 starts on CH1, your flight, so you can check in with your wingmen first and then go to the tower on CH2 yourself. Two jets need help for that: the A-10C's ARC-210 always starts in MAN on 133.000, and the F-16C starts with channel 1's frequencies dialled by hand on both radios instead of on the channel. DCS has no mission setting for either, so a small script on your PC does it: Install copies `sqe_radio_export.lua` to your `Saved Games\DCS\Scripts` folder and adds one line to the end of `Export.lua` there (a backup, `Export.lua.sqe.bak`, is saved first); Remove takes it out again. On a runway start and on a ramp start with engines running it turns the A-10C's mode switch to PRST, or keys in channel 1 for COM1 and COM2 on the F-16C's ICP (about ten seconds; leave the ICP alone until then), one time and only while the radio is still where the mission put it: a channel you picked yourself is left alone. On a cold start SQE touches no radio: you set your channels yourself. Install it before you generate the mission; single player or the dedicated server on this PC. What it did is in `Saved Games\DCS\Logs\SQE_radio.log`.

**AI Fuel Management** (Settings > General, on by default). AI flights, your own AI wingmen included, have unlimited fuel until the PUSH (CAP1 on a TARCAP, sweep or escort), real fuel in the fight, and unlimited fuel again from EGR, so they reach the fight full and get home. Off: everyone flies on real fuel all the way. The rule is meant for your wingmen; whether DCS also gives you, the human lead, unlimited fuel with it on is not yet known. Whatever this setting says, your AI wingmen fly with afterburner restricted in transit: free on the takeoff roll, restricted once they are all airborne, free again from the IP (CAP1 on a TARCAP, escort or CAP) to EGR. The option is for the AI and should leave your own jet alone.

**AI landings.** By day and in good weather, AI flights that land at an airfield fly an overhead break: two low laps, a break above the runway, then one jet after the other. At night, in low cloud or haze, and at your own field from before your takeoff until 5 minutes after it and within 15 minutes of your planned landing, they fly a long straight final. The F-15E and the F-14B(U) always land straight in.

**Calls to your wingmen.** When you lead AI wingmen in a jet with radar missiles (F-14B, F-14B(U), F-15C, F-15E, F-16C, F/A-18C), **F10 > Other > Wingmen** tells them when to fire: **Shoot Early** (maximum range: the bandits turn defensive sooner, but more shots miss), **Shoot Late** (they hold until the bandit can hardly get away: surer shots, but he may shoot first) or **Shoot Normal** (how the mission started). In a test in DCS, an F/A-18C wingman against a MiG-29 coming head-on at 25,000 ft fired his first AIM-120 at 28, 8.5 and 18.5 nm. It changes only the range: they still fire only when they are cleared to fight, and other flights are not affected.

The same menu sends a wingman out: **Bracket Left** or **Bracket Right**. He flies to a point 8 nm to that side of your nose and 10 nm ahead, then on to one 25 nm ahead, at your height and 80 kt faster than you, so a bandit in front of you ends up between the two of you. The points are laid from where you are and where you are heading at the call: he does not follow a later turn. On the way he attacks aircraft within 30 nm, then he comes back by himself. **Rejoin** calls him back sooner; a new bracket replaces the running one. With two or more wingmen the first stays with you and the others go. The route does not look for SAM sites, so check the map before you send him. These three calls are there when you fly TARCAP, sweep, escort or CAP, in a strike package too. They are not on the menu when your own flight attacks the ground (strike, SEAD, CAS), because they would replace your wingman's attack orders.

**Blast Wave** (Settings > General, on by default; it was called Splash Damage before v0.41.655). DCS often leaves a vehicle a few metres from a bomb untouched. With Blast Wave on, when a bomb, rocket or air-to-ground missile (a HARM included) reaches the ground, every ground unit or ship inside a blast radius around the impact takes a blast of its own: the radius is 9 m times the cube root of the warhead's explosive mass in kilograms (capped at 120 m), and the blast is weaker the further the unit is from the impact. The direct hit is left to DCS, and a weapon that ends in the air (a JSOW opening its dispenser, a missile shot down) does nothing. The kills it causes count for the shooter. The numbers are SQE's own judgment. The idea of adding blast damage to DCS explosions is not SQE's: it comes from the community Splash Damage scripts (wheelyjoe's original, then Spencer Shepard's "GRIMM" Splash Damage 2.0 and Stevey666's 3.x). SQE uses no code from them; its script was written for SQE.

**F-14 RIO Enhancements** (Settings > DCS Integration, experimental, not installed by default). Helpers for Jester in the F-14B or F-14B(U) you fly, installed and removed together, with their calls in one menu: **F10 > Other > RIO Enhancements**. Install copies two small scripts to your `Saved Games\DCS\Scripts` and adds their two lines to `Export.lua` (backed up first); Remove undoes both. If you installed RIO Navigation or the Turnpoints script before, click Install again to get the rest. Install before you generate the mission: without it the mission has no such menu. It needs mission scripting access (SQE open) and works in single player and with the dedicated server on your own PC; it cannot work on another computer's server.

**Navigation.** Your two calls: **Your Nav** hands Jester the waypoints, **My Nav** takes them back. He has the nav from the start of the mission (after a cold start, on the ramp or the deck, from 2 minutes before your takeoff time or as soon as you are airborne, because the jet has no power before then) and answers "I have the nav" or "Your nav". He sets your steerpoint to MSHL, moves to PUSH at your departure time (the "hold to" time on the kneeboard), stays on PUSH until push time wherever you are (the marshal is close to it), and then moves on from point to point as you reach each one. In the F-14B(U) the jet does that stepping itself, in auto sequencing; where Jester waits (MSHL until your departure time, PUSH until push time, a station until your exit time, TGT on a strike, home base) he puts it in manual sequencing, so it does not step on early. On a station the F-14B(U) alternates between its two ends until your exit time; the F-14B holds the first end (its destination knob cannot reach the second). A station with no exit time stays until you change it. On a strike (a DEAD run included) he hands the nav back as he selects TGT; say Your Nav after your run and he starts at the point after TGT. Home base (RTB) ends his work: he goes direct to it, in the F-14B(U) in manual sequencing, and the nav is yours. Called on mid-flight, he picks the point you should be flying to by the clock and keeps up, but never skips a route point you have not flown past yet: after a long run on the target he goes to EGR, not on to RCV; Your Nav said while he already has it orders the current steerpoint again, so it also puts things right if the jet is not where he thinks. Every message starts with "RIO:". He also hands the nav back when you take it over: on the F-14B, turning the destination knob yourself or asking Jester for another one; on the F-14B(U), asking Jester for another waypoint, steering mode or sequencing, or pressing a TACAN or steering button (front or back), and he tells you if the jet would not take an order. When he takes the nav in the F-14B(U) he takes you out of Destination steering, so your HUD follows. When he hands it back the jet stays in whichever sequencing it was in. In the F-14B(U) a direct to a point far down the list deletes everything in between. When the jet refuses a point he wants, he loads the mission's flight plan again on the CDNU, which brings every waypoint back with its number, and goes direct to it: about half a minute. He reads the CDNU screen before each key and stops if the page is not the one he expects; he tries once. Points you added to the plan yourself may be lost in the reload. What it sends and sees is logged in `Saved Games\DCS\Logs\SQE_rio_navigation.log`. In the F-14B(U), when DCS-FlightOps is running and works the waypoints itself, Jester steps aside in the first half minute: Your Nav and My Nav leave the menu and he says "FlightOps has the nav."; the Targets folder stays, and if FlightOps lets go the two calls come back. On the F-14B only (the F-14B(U) has every point on Jester's own wheel), **F10 > Other > RIO Enhancements > Turnpoints** lists the route's turnpoints as **Turnpoint 1**, **Turnpoint 2** and so on (TP1, TP2 on the kneeboard; the same words in every mission, so a voice command can be bound to them) and gives you the nav. Jester types its coordinates into the fix point (FP): he types slowly, so wait until the range stops changing and pick the next one early; any route point the jet's three waypoints and IP / ST cannot hold is typed into FP the same way, which leaves FP no longer free for a position fix. With a human RIO there is no Jester to do it.

**Targets.** On a strike against a site of several buildings, **F10 > Other > RIO Enhancements > Targets** lists **TGT A**, **TGT B** and so on in both F-14s: pick one and that building becomes your surface target (ST). In the F-14B(U), TGT A is made the ST shortly after the start. It only moves the ST: nothing is armed and the pod is not pointed. Not yet proven in a flown mission.

**Radar (switched off for now).** The radar calls below are not in the menu at the moment, and red aircraft keep their usual names; Jester's own lock commands (for example through VAICOM's AIRIO "Track Single Target 1") work as usual. When they return: three calls: **Hunt Bandit** has Jester lock an enemy aircraft for you, **Hunt Next** drops it and locks another, **Hunt Off** lets go. SQE picks the nearest enemy ahead that the radar should be able to see (within 65 degrees of your nose, 60 nm) and tells Jester to lock exactly that one, so he cannot lock a friendly; if nothing comes up in a few seconds it tries the next, up to four, then says there is nothing he can lock. The message names what he got: "RIO: Got one. Su-27, 020 for 28, angels 24." (magnetic bearing from you, range in nm, height in thousands of feet). The lock is single-target track: the radar leaves TWS, so no multiple Phoenix shots at once, and the bandit's warning receiver will normally show it. "Lost him" means the lock is gone and Jester will not take it up again on his own. The three names were picked not to clash with common voice-command phrases. In a mission with RIO Enhancements, red aircraft are named AirTarget01 and up (only the first 99 can be locked). What it sends is logged in `Saved Games\DCS\Logs\SQE_rio_radar.log`. Not yet proven in a flown mission.

**Setup Bombs (switched off for now).** Jester no longer sets up your bombs or points the LANTIRN at the target by himself: set up the stations, the pod and, in the F-14B(U), the JDAM coordinates yourself or through Jester's own wheel. Your bombs' fuze delay is still set in the mission for the target (see Bomb fuzes in the Campaign Guide); the cockpit fuze switch is yours. For laser bombs, the LANTIRN and the bombs both use code 1688, which is what your kneeboard shows.

**Radio calls** (Settings > Mission Build: **Radio Calls Need a Tuned Radio**, on by default). The calls SQE puts on your screen follow the radio. Your wingmen's weapon calls (Fox, Magnum, Rifle, Bombs away), hits and splashes come one per volley with the count ("Viper 1-2: Magnum, two, SA-6 bullseye 3-6-0/32."), on your flight's frequency. The AWACS and the other flights' reports (on station, pushing, a site's radars down, their damage) come on the AWACS frequency. Bullseye calls and bomb headings are from map north, like the kneeboard map and DCS's own calls. A pilot who is shot down does not always find the time for a mayday: about one in three says nothing in the jet, and if he ejects, his call comes from the parachute some seconds later. Other flights' weapon calls are never shown: in DCS each AI flight has one frequency, and each flight in your package has its own. With the option on, a call needs one of your radios on its frequency; a report that comes due while you are off the AWACS frequency waits up to a minute. SQE reads the F/A-18C's and F-14B's two radios and the F-16C's and A-10C's UHF radio; the F-16C and A-10C carry the flight frequency on the VHF radio, which SQE cannot read, so they always hear their wingmen, and the F-15C hears everything. While DCS-FlightOps is running and voicing the calls, SQE plays no chime over the voice; the subtitles stay.

**Jammer Model** (Settings, off by default; it was called ECM Script before v0.41.655). With the option off, jammers work as DCS models them. With it on, SQE adds an effect of its own: a radar-guided missile fired at a jet that
has a jammer may be fooled: SQE rolls a chance and, when it comes up, removes the missile partway through its flight. The chance is 20% for a jet with an internal jammer, 45% for
a jet carrying an ECM pod and 30% for a jet without a pod flying within 2 nm of one that has it. The full chance applies to a missile launched from 40 km or more; it shrinks in a
straight line to nothing at 12 km, and inside 12 km the missile "burns through" and jamming does nothing. The same rule serves both sides, your own jet included. A jammer cannot
really destroy a missile: this is the closest a mission script can get to a missile that loses its target, and the numbers are SQE's own judgment, not measured figures. The idea
of scripted jamming in DCS missions is not SQE's: it goes back to the "Complete Electronic War" jamming script that ESAc_matador published on the Eagle Dynamics forum in 2016,
and the campaign tool DCS Retribution offers an electronic warfare script as a plugin. SQE uses no code from either; its script was written for SQE from a description of the
effect. For your own jet, SQE knows the jammer is on by reading the F-16C's ECM lamp or the A-10C II's countermeasure display (OPR) once the jammer script is installed (Settings > DCS Integration);
in an FC3 jet you call it from F10 > Other > SQE ECM Switch. Otherwise your jammer counts as on over the attack leg.

**Experimental: Fly on the local DCS dedicated server** (Settings > DCS Integration, off by default). The idea: the server runs the same mission with the AI at real time and without
a screen, so it may carry bigger missions than the game on its own, and you join it as a client at 127.0.0.1:10308 (no password). It needs the MissionScripting patch, the
`DCS_Server` profile folder (start the dedicated server once by hand so DCS creates it), a free port 10308 and real time only: no time acceleration. SQE keeps your own
`serverSettings.lua` in a backup, and puts it back when the server stops. With the option on, your flight lead gets a client slot (a mission built that way can be flown on a
server only, not in single player), and **Fly starts the server with the sortie**. The mission waits, paused, until you join: start DCS, Multiplayer, connect to
127.0.0.1:10308 and take the only client slot. The sortie drawer reads the results from the server; Accept or Abort stops the server. If the server cannot start, SQE says why
and the sortie stays built: fix the cause, Abort, and Fly again (or turn the option off). Still to be proven by a flown sortie: the radio calls and menus for a client, and the
debrief after a full flight.

**Experimental: Launch DCS into the sortie** (Settings > DCS Integration, off by default). After Fly, SQE starts DCS for you. In single player DCS opens straight on the
sortie's briefing (DCS's own `--mission` start option); press Fly there as usual. With the dedicated server option on, DCS starts, joins the local server by itself and puts you
in your flight lead's slot (DCS's slot screen may stay open with you listed in that slot: pick it there to go to the cockpit). For that SQE copies a small hook, `sqe_autojoin_hook.lua`, into `Saved Games\DCS\Scripts\Hooks` and leaves a one-shot request next to it; the
hook deletes the request as soon as DCS reads it, so a DCS you start by hand later is never touched, and turning the option off removes the hook. If DCS is already running,
SQE starts nothing and tells you to open or join the sortie by hand. Your DCS login is DCS's own: tick its save-password box once, or DCS asks for it on start.
If you click another window while DCS loads (SQE, Virtual Desktop, anything), SQE brings DCS back to the front when its main window opens and once more when the sortie has loaded or you are in your slot, each time only if DCS is not already in front; what it did is noted in `Saved Games\DCS\SQE\sqe_front_log.txt`.

**Experimental: DCS on Performance Cores Only** (Settings > DCS Integration, off by default, needs Launch DCS into the sortie). On a hybrid CPU (Intel 12th generation and later), right after SQE starts DCS it keeps DCS on the performance cores (P-cores), as a Start-menu shortcut with `start /affinity` does, and leaves the efficiency cores to Windows. The box shows the cores found on your PC ("P-cores: FFFF" on a 12700K: logical processors 0 to 15), or "no E-cores on this CPU", where it does nothing. The local DCS server is not touched. What was set is noted in `Saved Games\DCS\SQE\sqe_front_log.txt`.

**Experimental: Black VR Scene When SQE Starts DCS** (Settings > DCS Integration, off by default, needs Launch DCS into the sortie). In VR, DCS shows its menu and loading
view inside a small scene: a Su-27 in a shelter. With this on, a DCS that SQE starts shows plain black there instead. DCS reads that scene from one file in its own folder,
`Scripts\DemoScenes\sceneVR.lua`, so SQE swaps it just before it starts DCS (keeping the original as `sceneVR.lua.sqe.bak`, plus a tiny black picture,
`sqe-black-cube.dds`) and puts the original back when that DCS closes, or when SQE closes if that comes first; after a crash SQE puts it back at its next start. At all
other times the file is DCS's own, so a multiplayer server's file check is not affected by a DCS you start by hand. If a DCS update or repair replaces the file meanwhile,
DCS's new file is kept. Each swap is noted in `vr_scene_log.txt` in SQE's settings folder (`%APPDATA%\SQE`).

**A companion app.** Some companion apps register themselves with SQE when they are set up. Then Settings > DCS Integration has a switch, "Start <app> with SQE" (on by default), and the
sidebar has a line with the app's state: asleep, loading, on the air, fault (with the reason) or not running. A click on the line opens the app's window. With no app registered,
none of this is there. SQE does not close the app.

**A program of your own after a campaign step** (for makers of companion programs; off unless set up). SQE can start one program of yours each time a campaign is created or you accept a sortie's results, right after the
campaign is saved. It never starts it when you abort, skip a turn, build a sortie or open a campaign. The program gets your own arguments first, then the event
(`campaign-created` or `results-accepted`) and the full path of the save. For a script, choose the program that runs it, for example `pythonw.exe`, and put the script's full
path in Arguments, in quotes when it has spaces; batch files (`.bat`, `.cmd`) are not started. SQE opens no console window for it and does not wait for it, and it keeps running
when you close SQE. When it is missing, cannot start or ends with an error while SQE is open, there is one line in `Saved Games\DCS\SQE\companion_program_log.txt`.
To set it up, close SQE and put the two values in `%APPDATA%\SQE\settings.json`: `"companion_program"` (the full path of the .exe, with each backslash doubled) and
`"companion_arguments"` (one line of text, may be empty). While one of them is set, both show in Settings > DCS Integration.

**Registering a companion app** (for makers). Your setup writes `%APPDATA%\SQE\companion.json`: `{"app": "Name", "program": "C:\\Folder\\app.exe"}`. SQE reads it when it
starts and when Settings opens. With the switch on, SQE starts the program once, with `--hidden --sqe <SQE's process number>`; a click on the sidebar line starts it with
`--sqe <number>` alone, and it should then show its window (a second start should hand over to the running one and end with code 0). End your program yourself when that
process is gone. While it runs, write `%APPDATA%\SQE\companion_state.json` about every 2 seconds:
`{"app": "Name", "state": "asleep", "reason": "", "beat": "2026-12-31T12:00:00.000Z"}`, with `state` one of `asleep`, `loading`, `on_air` or `fault`, and `beat` the time now
in UTC. A beat older than 10 seconds, or no readable file, shows as "not running". Delete the file when you end.

If you write such a program: with SQE's source folder and its Python (sections 1 and 2), `python -m sqe.companion_facts "<save file>"` prints a JSON object with what your own side
knows of the campaign: sorties flown, map, dates, your bases, how your last sortie ended and the news of the war. It tells nothing about the enemy's plans or strength. It
only reads the save, and SQE need not be open. A save it cannot read gives an exit code other than 0 and one line of error text.

---------------------------------------------------------------------------------------------------

## 5. Compile to an executable (SQE.exe)

With the venv active (step 2):
```
.\build_exe.bat
```
Result: `dist\SQE\SQE.exe`. Copy the **whole `dist\SQE` folder** wherever you like. Notes:

* The build takes a few minutes and the folder is a few hundred MB (PySide6 is large).
* First launch of an unsigned exe may trigger Windows SmartScreen or antivirus: choose *More info > Run anyway*.
* The exe keeps its settings in `%APPDATA%\SQE\settings.json` (same as running from source).
* If the exe starts and closes instantly, run it from a terminal (`dist\SQE\SQE.exe`) to see the error.

Manual command, if you prefer it to the .bat:
```
pip install pyinstaller
python -m PyInstaller --noconfirm --clean --windowed --name SQE --collect-all dcs --collect-submodules sqe run_sqe.py
```
Releases are built by `.github/workflows/release.yml` on GitHub's own machine (Python and all packages at fixed versions, see `constraints-release.txt`), not on
anybody's PC.

**Check a download (from v0.41.869 on):** each release has a signed record of the commit and the workflow it was built from. With GitHub's command line tool:
```
gh attestation verify SQE_v0.41.869.zip --repo MarkuzJuniuz/SQE
```
It answers whether the zip is exactly the one GitHub built. **If a virus scanner reports SQE:** SQE.exe is an unsigned Python program packed with PyInstaller, and some
scanners report such files in general. Please open an issue with the scanner's name, the exact name of what it found and the version of SQE.

---------------------------------------------------------------------------------------------------

## 6. Terrain data

SQE ships its own map data for the Caucasus and for Syria (a Syria campaign needs the DCS Syria map): where the land and the water are, the ground height, the road net and ready-made spots for ground sites. There is nothing to scan or set up.

---------------------------------------------------------------------------------------------------

## 7. Troubleshooting

| Symptom | Fix |
|---|---|
| `pip install` fails on the pydcs line | Git is missing or not on PATH. Install Git, reopen VS Code, retry. |
| `AttributeError: ... F_14BU` | the wrong pydcs is installed. `pip uninstall pydcs`, then `pip install -r requirements.txt` again. |
| `ModuleNotFoundError: sqe` | run from the project root (the folder that contains `sqe`). In VS Code open that folder, not its parent. |
| Settings says folders are invalid | DCS Saves must already exist (start DCS once). The `Missions` and `SQE` subfolders are created for you. |
| Waiting window stays on "Waiting for DCS results" | MissionScripting not patched (DCS updates revert it); or you flew a different mission than `SQE_Sortie.miz`; or you rebuilt with FLY after starting (stale results are ignored). |
| "Found a results file, but it belongs to a different sortie" | an old file or another campaign. Press FLY again for a fresh one, or use Load Results File... in the sortie drawer. |
| A flight is missing from a package | not enough serviceable aircraft or out of range this turn; jets that flew are in refit for a few hours. |
| Everything flies but the debrief says nothing changed | results were from the first 30 s checkpoint only; fly longer, or check the mission end event fired (exit via the DCS "Mission > Quit" menu). |
| "Saved campaign is from an older version" | campaign formats change between versions; SQE offers to back it up and start a new campaign. |

---------------------------------------------------------------------------------------------------

## 8. Where to look next

* `docs/CAMPAIGN.md`: how the campaign works and what its rules are.
* `docs/CHANGES.md`: what changed in every version, newest first.
* `docs/THEATRES.md`: how a map pack is built.
* `tools/`: `smoke_test.py` (the self-test), `hook_lua_sim.py` (its Lua check) and `capture_loadouts.py` (the loadout capture). Crew Chief's other test and probe scripts are not in Git.
