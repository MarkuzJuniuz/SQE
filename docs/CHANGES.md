# CHANGES.md

## v0.41.879, a progress bar for crew stories
When a companion app writes stories for your crew, a small bar in the sidebar shows whose story it is on, how many are done and about how long the rest takes.
You never have to wait for it: FLY and everything else work as always. Without a companion app you see no bar.

## v0.41.878, a held save never goes over a newer file
When another program holds a save for a moment and puts a newer version there meanwhile (a sync tool), SQE no longer writes over it: it says the save failed, and the next one goes into a file of its own.

## v0.41.877, a companion app can start with SQE
A companion app whose setup registers it with SQE now starts hidden with SQE (Settings > DCS Integration, "Start ... with SQE") and shows its state in the sidebar; a click opens its window. With none registered, nothing changes. The two lines for a program after a new campaign or accepted results now show only when the settings file names one; the guide says where. A save that another program holds for a moment is now tried again before SQE says it was not saved.

## v0.41.876, a Campaigns page, and two campaigns of one name no longer overwrite each other
A new **Campaigns** page lists your campaigns with map, jet, squadron, difficulty, day, sorties, state, and when each was created and last played. From it you open, start, rename, duplicate and delete them (a deleted one is moved to `SQE\deleted`, not destroyed). SQE names the files itself, so a new "Iron Tide" never replaces the old one; your existing files keep their names. File > Open, Open Recent and Save As are gone: use Campaigns, and "Open from file..." there for a save kept elsewhere. A save that cannot be written now says so, closing during an automatic skip keeps its turns, a backup or deleted file is opened as a copy, and a second window's changes are never written over.

## v0.41.874, SQE can start a program of yours
Settings > DCS Integration has a new line: a program to start after a campaign is created or results are accepted. It gets the event and the path of the save. It is empty by default, and then nothing changes. SQE never waits for the program, and if it is missing or fails, one line in a log says so.
For makers of companion programs: `python -m sqe.companion_facts <save file>` prints what your own side knows of a campaign, without changing the save. The guide has the details.

## v0.41.872, the state of the war for companion apps
The file for companion apps inside your mission (`SQE/radio.json`) now also holds what your own side knows of the war: fields lost, taken or back, cut runways, how the front stands, the next objective, and the strikes, lost jets and rescued crews of the last three days. Every pilot of your side who ejects in a mission you fly is picked up, always. It never says anything about the enemy's losses or strength, or about a raid your side did not see. The mission itself is unchanged. Old campaigns open as before; days that nobody wrote down stay empty.

## v0.41.870, a new player lands on the Missions page
After you create your very first campaign, SQE now opens the Missions page and shows one line saying what to do next: pick a mission, then press the blue FLY button. The line goes away for good once you have pressed FLY. If you already have a campaign, nothing changes.

## v0.41.869, SQE.exe says what it is
SQE.exe now carries its name, version and author (right click, Properties, Details). From this version on, each release also has a signed record of where it was built, so you can check that your download really came from SQE's own GitHub page. The guide says how.

## v0.41.868, guides and pictures brought up to date
The guide describes the four kneeboard pages with the map, calls from map north, late maydays and the F-14's quick alignment. The campaign guide adds a SAM site that is out of action, a tanker that has left its track, and the wind in low cloud. The theatre guide lists the file with the town names. The sample briefing and the README screenshots come from this version; `docs/images/kneeboard/2-map.png` is new.

## v0.41.867, no "I'm hit" just before a mayday
A hit is now called three seconds later instead of two: many pilots eject exactly two seconds after the hit, and said both.

## v0.41.866, some maydays come from the parachute
A pilot who is shot down no longer always finds the time to call. About one in three says nothing when his jet goes down: if he ejects, his mayday comes from the parachute some seconds later, and if he does not get out, you hear nothing. A hit is now called two seconds later, so the hit that kills no longer gets an "I'm hit" first.

## v0.41.865, a tanker that moved away comes back to its track
A tanker that has moved away from enemy fighters now flies its straight track again once it calls "back on track", so you can refuel from it. Before, it flew to the far end of its track and turned tight circles there for the rest of the mission. The AWACS returns the same way. While the tanker is off its track it gives no fuel: wait for the "back on track" message.

## v0.41.864, a shorter tanker line
The tanker's line on the kneeboard and in the briefing ends after its speed: the sentence that it is not a waypoint and is found on the A/A TACAN is gone. Its TACAN channel, frequency, height and speed stay.

## v0.41.863, the map is kneeboard page 2
The map now comes right behind the times: page 1 comms and times, page 2 the map, page 3 fuel, codes and package, page 4 other packages, threats and intel. In the plain F-14B, the positions you enter by hand go on an extra page when page 1 has no room for them; the map then comes behind that page.

## v0.41.862, a map on the kneeboard
Your kneeboard has a fourth page: a north-up map of the sortie, for every jet. It shows your route with the waypoint numbers of your jet, the bullseye with a bearing line every 30 degrees and range rings, the enemy SAM sites of the mission with their range, the airfields and bigger towns by name, and a scale in nautical miles. A site whose radars are out has no ring.
The bearings run from map north, like DCS's own radio calls. SQE's on-screen shot calls ("Fox 3, group bullseye ...", and the heading of a bomb release) now do the same; they were magnetic, 6 degrees less on the Caucasus and 4 on Syria.

## v0.41.861, the F-16C's radios start on their channels
On a runway or hot ramp start the F-16C had the right frequencies, but dialled by hand: the DED showed 251.50 instead of channel 1. The radio script in Settings > DCS Integration, now called **Radio Presets (A-10C, F-16C)**, keys in channel 1 on both radios with the ICP in the first seconds of the flight. A radio you have already changed is left alone, and a cold start is still all yours.
Press **Update Radio Preset Script** in Settings, then generate the mission.

## v0.41.860, COMM2 starts on your flight
On a ramp or deck start your COMM2 now stays on CH1, your flight, so you can check in with your wingmen before you call the tower on CH2 yourself. On a cold start SQE touches no radio.
The script "COMM2 Tower Channel" in Settings > DCS Integration is now called **A-10C Radio Preset** and only serves the A-10C: with the engines running it turns the ARC-210 from MAN to PRST, CH1. An installed copy keeps working as it is. A request left over from an earlier mission is cleared at mission start.

## v0.41.859, a knocked-out SAM site is really out
A red SAM site at 30 % health or less now stands in the mission without its radars and holds fire, with everything in its group, until it has repaired itself. Before, it could still shoot, while your route might be planned straight through its ring.
Planning uses that one limit everywhere: routes, fighter stations, tanker and AWACS tracks, escorts and follow-up strikes ignore a site that is out. The threat list, the kneeboard and the map rings leave it out, and the overview shows it as "out of action, under repair".

## v0.41.858, five small fixes
In low cloud or visibility the ground wind now favours the ILS runway of your own home field. On Syria it used to favour the end without an ILS at Akrotiri, Larnaca, Paphos and Muwaffaq Salti; the Caucasus is unchanged.
A tanker that waits for the red raids to end no longer launches long after you are home, whatever job you fly, and the relief and standby pairs of its guard no longer appear together with the first pair.
The JTAC's callsign in DCS now matches your COMMS card: Axeman and the package number, or Axeman 1-1 for package 10 and up.
In the war behind your sorties, a follow-up strike with its own SEAD escort now uses the success rate measured in DCS, like the other follow-up strikes. The log line for a squadron that changed field gives the right number of hours.

## v0.41.857, no script error box without the DCS patch
When DCS's MissionScripting.lua is not patched, flights that finish a job or recover no longer throw "attempt to call global SQE_PASSED / SQE_RECOVER" error boxes in the mission. Results still cannot be saved until the file is patched.

## v0.41.856, each flight's own egress time
The briefing's package table has an EGR column: every flight's own egress time, next to its push and TOT. A strike, SEAD or CAS flight's is its time over its own egress point; a TARCAP, sweep or escort's is when it leaves its station; a support patrol shows "-". The self-test checks that no flight's egress comes before its TOT.

## v0.41.855, F-14 stored alignment
Your own F-14 has the stored INS alignment option set again, so on a ramp or deck cold start you can use the quick stored-heading alignment instead of the full one. AI F-14s are unchanged.

## v0.41.854, fresh screenshots
The README screenshots are rendered again from this version. A new one, `docs/images/sortie.png`, shows the wider sortie drawer open over the Missions page while it waits for DCS.

## v0.41.853, guide updates
The campaign guide now says that a patrol has no push time, what a ruin of an earlier strike is, and that a Su-24M supply raid carries four FAB-500 only. The guide's self-test line mentions the new time-order check.

## v0.41.852, the self-test checks that times run in order
SQE's built-in self-test now checks every mission it builds for times out of order: no route that goes back in time, push before IP before target before egress, and no TOT before its push in the briefing's package table or on kneeboard page 3. It would have caught the patrol push times fixed in v0.41.850. Nothing changes in the missions themselves.

## v0.41.851, earlier strikes' ruins no longer kill live units
Where a package in the same mission had already struck before you start, SQE marks the spot with smoke, fires and a small blast. When enemy units still stood there (a site that wakes up later, a guard), that blast killed some of them a few seconds in, with nobody firing, and the debrief counted them, even after a failed strike. Such a ruin now keeps its smoke and fires but has no blast.

## v0.41.850, patrols show no push time
The briefing's package table showed CAP flights with a TOT about a minute before their push. A CAP has no push: it flies straight to its station and is there about a minute before the package pushes. Its push now reads "-", like the support patrols, and so does any other flight with no hold. Kneeboard page 3 had the same problem for some packages and now shows the push of the flight that is last on target.
A fighter sweep spawned in the air or from a far field could reach its station about five minutes early; it now gets there about a minute before its push, as meant.

## v0.41.849, a wider sortie drawer
The drawer with the sortie, the debrief and the night report is wider (820 instead of 600), about as wide as the old Debrief window, so the package table and results wrap less. It never grows past the main window.

## v0.41.848, flight channels off the airfield towers
Your flight's radio channel, the other flights' channels and the support channels could land on another airfield's tower frequency (in the Caucasus about half of them did), so you heard that tower on your flight channel. They now keep clear of every tower on the map.

## v0.41.847, red Su-24M raids drop their whole load
A Su-24M on a raid with plain bombs (on a supply site, for one) carried four FAB-500 and four FAB-250, but DCS's AI drops only one kind of bomb in an attack, so the FAB-500s came home. It now carries four FAB-500 and drops them all. Other red bombers' loads are unchanged.

## v0.41.846, README screenshots
The pictures in the README show the current windows: the new Overview, the mission list, New Campaign with the **Carrier** choice, and the two start settings.

## v0.41.845, strikes do not wait for fighters that are not there
A strike or close air support flight holds outside while red fighters are up near the target, and goes home when they stay too long. Red fighters that had not been called into the mission yet counted too. Only those really in the air do now. It was rare.

## v0.41.844, no attack orders to jets that are not there yet
A standby pair or a later wave waits outside the mission until it is called in. The script that sends fighters at enemy fighters counted such jets as already flying, on both sides: a waiting pair could be "sent" (with a radio message to you), its target then counted as taken, and now and then a fighter was sent at an enemy that had not arrived. Only jets that are in the mission count now.

## v0.41.843, AI flights break over the field
AI flights coming home to an airfield by day and in good weather now fly DCS's overhead break: low over the field, a break above the runway, a short final, and the jets land one at a time instead of side by side. Several flights at one field are down sooner. They keep the long straight final at night, in low cloud or haze, and at your own field around your takeoff and landing. The F-15E and the F-14B(U) always do; your own flight is not touched.

## v0.41.842, the JTAC on his briefed frequency
On close air support missions the JTAC's radio was written into the mission file a million times too high (255,500,000 MHz instead of 255.5). He is now on the frequency on your card.

## v0.41.841, a quieter rejoin
A companion app can send SQE's **Rejoin** with every rejoin order. "Wingmen: coming back to you." now shows only when a wingman was sent out on a bracket; otherwise nothing is shown. Picked from the F10 menu with nobody out, it says so.

## v0.41.840, no bracket on ground-attack jobs
When your own flight attacks the ground (strike, SEAD, CAS), **F10 > Other > Wingmen** no longer offers **Bracket Left**, **Bracket Right** and **Rejoin**: they replace your wingman's orders, and he could lose his attack order. The three Shoot calls stay. On TARCAP, sweep, escort and CAP nothing changes.

## v0.41.839, send your wingman out to the side
**F10 > Other > Wingmen** has three more calls. **Bracket Left** and **Bracket Right** send your wingman 8 nm out to that side and ahead of you, so a bandit ends up between the two of you; on the way he attacks the aircraft he meets, then he comes back to formation by himself. **Rejoin** calls him back at any time. With two or more wingmen the first stays with you and the others go.

## v0.41.838, tell your wingmen when to shoot
When you lead AI wingmen in a jet with radar missiles, **F10 > Other > Wingmen** has three calls. **Shoot Early** has them fire at maximum range, **Shoot Late** has them hold until the bandit can hardly escape, **Shoot Normal** goes back to how the mission started. Pick again at any time.

## v0.41.837, radio facts for companion apps
Each mission you fly now carries a small file, `SQE/radio.json`, with what its tower, AWACS, JTAC and tankers know, written as lines to be spoken.
It is for companion apps only: DCS ignores it and nothing in the mission changes.

## v0.41.836, the Supercarrier as a campaign choice
New Campaign's Era Equipment group has a **Carrier** row: the free CVN-74 Stennis (the default) or the DCS Supercarrier, which needs the module. It is fixed for the campaign's life. The carrier keeps the campaign's name (Stennis on the Caucasus, Eisenhower in Syria); with the Supercarrier the ship is the CVN-75 hull, so only the painted deck number differs. Older campaigns stay on the free carrier.

## v0.41.835, the War Log reads like the after-action report
The War Log now has one heading per turn, newest first, with the turn's lines in the order they happened: your own sortie under "Your sortie", each package's result in the report's colours with its details as bullets, then "Overnight" and "Also this turn". Older saves keep their lines; those written before this version show without colours.

## v0.41.834, after-action reports in the drawer, War Log links
Skip Turn and the end of an Auto-Skip run now show their after-action report in the sortie drawer instead of a separate window. The War Log page has two links above the log, **Last debrief** and **Last report**, that open them again to read (kept until SQE closes). An Auto-Skip run that follows a flown sortie now ends on the Overview, like a sortie without one.

## v0.41.833, the sortie in a drawer
The sortie, its debrief and the night's after-action report no longer open separate windows: they slide in from the right of the main window, over the page. **Fold away** (or Esc) tucks the drawer into a narrow tab on the right edge that shows how the sortie stands (Waiting for DCS, In Flight with the airborne count, Results Ready), so you can read the Overview or the War Log while you fly and open it again with one click. After the debrief's last Continue you land on the Overview. The "Resume sortie in progress" button and the "Sortie pending" pill are gone: the tab does their job, and a campaign saved with a sortie built opens with the tab already there.

## v0.41.832, Open the Tasking Order
The Overview's tasking button now reads **Open the Tasking Order**. It still just opens the Missions page.

## v0.41.831, a cleaner Overview
The Overview now starts with this turn's tasking: a large card ("10 packages, you can fly 4") with a **Choose Your Mission** button that opens the Missions page. The front, the ground odds and both sides' force and air-defence figures sit in one compact strip under it, the figures in a small table. Colour now means something: neutral words are plain, losing is red, a figure is amber or red only when it is low, and a small up or down arrow shows how it moved since the last turn. The situation briefing opens on the first view of a turn and then folds to its "Now:" line; "Read the full briefing" opens it again.

## v0.41.830, fuel counted from the field
An AI flight that is already airborne when the mission starts now needs the fuel for its whole route from its field, not just from where it appears. A long-range escort that only fitted because of its head start now stays home, and a start setting (ramp or deck, cold or hot) no longer decides whether it flies.

## v0.41.829, A-10C on the runway: ARC-210 to PRST
With the COMM2 Tower Channel script installed, an A-10C runway start now has its ARC-210 turned from MAN to PRST once it is powered, so COMM2 sits on CH1, your flight. Ramp starts still go to CH2. Other jets are unchanged.

## v0.41.828, A-10C radios
In the A-10C, COMM1 (AWACS, tankers, JTAC) is now on the UHF ARC-164 and COMM2 (your flight, the tower, the divert) on the ARC-210, which can tune them. Until now the VHF channels sat on the UHF radio, which could not use them. The ARC-210 starts in MAN: turn it to PRST for your presets. The card names both radios. The COMM2 Tower Channel script now works in the A-10C too: on a ramp start it sets PRST and turns to CH2.

## v0.41.827, COMM2 starts on the tower channel
Settings > DCS Integration > **COMM2 Tower Channel**: install it, and on a ramp or deck start your COMM2 starts on CH2 (the tower, or carrier control on the boat) instead of your flight's CH1. Once the radio has power the script turns it one time, and only if it is still on CH1. F/A-18C, F-14B, F-14B(U) and F-16C; not the A-10C or the Flaming Cliffs jets. Runway and catapult starts are unchanged.

## v0.41.826, cold start on the carrier deck
Carrier Start has a third choice, **Deck, Cold**, the way carrier jets normally start: you start up and align on the deck, then taxi to the catapult. Your takeoff moves 15 minutes later in the F/A-18C and 17 in the F-14 (Takeoff Buffer on top), and the mission's times move with it. In the F-14, Jester takes the nav 2 minutes before your takeoff time, or once you are airborne.

## v0.41.825, start on the carrier deck
Settings > General now has **Field Start** and **Carrier Start**, separate. Carrier Start: Catapult (as before) or **Deck, Engines Running**: you taxi to the catapult yourself, which puts your takeoff 5 minutes later (Takeoff Buffer is added on top) and moves the mission's times with it. The kneeboard's TAKEOFF row and the briefing say "deck". There is no cold start on the boat, and your carrier flight stays two jets at most.

## v0.41.824, start on the ramp
Settings > General > **Your Start**: Runway (as before), Ramp with engines running, or Ramp cold. A ramp start puts your takeoff later (5 minutes to taxi, plus 4 to 12 by jet for a cold start) and your mission's times move with it; Takeoff Buffer corrects the estimate.
Airfields only for now: on the carrier you still start on the catapult.

## v0.41.823, README screenshots
The kneeboard picture now shows the current wingman call: just before the IP. No change in play.

## v0.41.822, a longer, tougher Caucasus Level 3
The coalition now pulls out only when its Force Index is at 50% or less (was 60%), the next push after a base falls waits 6 days (was 3), the Lutorin plants must stay destroyed 18 days (was 12) and while they stand they feed red's push harder.
In simulated wars with nobody flying, a win now takes about six weeks instead of five. Running campaigns get the new values too.

## v0.41.821, the mission build in named steps
The function that builds a mission went from about 590 lines to 270: fields, player route, waypoint card, briefing, radio calls and kneeboard are now named steps it calls in order. Nothing changes in play: 148 test missions come out identical.

## v0.41.820, easier to read code
The function that tells each AI fighter flight how to fight was split into nine small named steps, one for each kind of flight and circle. Nothing changes in play: 148 test missions come out identical.

## v0.41.819, the Tomcat's AWACS picture
The F-14B can show the AWACS picture on its TID over Link 4: the briefing and kneeboard now say where to find the AWACS frequency (your jet's own kneeboard page Tactical Datalink Systems). The carrier stays on 336.0.

## v0.41.818, AI laser bombs hit
AI flights with laser bombs (F-14B, F/A-18C, F-117A) turned for home the moment their last bomb left, so the bombs lost their laser and fell tens to hundreds of metres off. They now fly on past the target until the bombs are down.

## v0.41.817, your F-14B wingmen bomb again
On a strike you fly in the plain F-14B, your AI wingmen had no attack order: it sat on the IP, which is not one of the jet's three waypoints. It is on PUSH now. Call "Complete mission and rejoin" just before the IP, as page 2 of the kneeboard says, and they bomb their buildings.

## v0.41.816, laser bombs spread over quiet targets
On a supply strike where no live SAM site covers the target, F-14B flights with laser bombs (your AI wingmen too) now aim at several buildings instead of putting every bomb on one, and the kneeboard's bomb plan says who takes which. They fly a second pass to do it, so under a SAM site they still drop everything in one.

## v0.41.815, a Qt font warning gone
SQE no longer prints "QFont::setPointSize" warnings in the console when you use a list or a number box. The windows look the same.

## v0.41.814, your wingmen fire their SLAM-ERs
On a Standoff Strike you fly, your AI wingmen now have a real launch order: call "Complete mission and rejoin" just before the IP and they fire their SLAM-ERs at the buildings page 2 of the kneeboard names. The kneeboard no longer lists bombs on this job; your jets carry none. EWR stand-off strikes get the same order.

## v0.41.813, call your wingmen before the IP
Page 2 of the kneeboard now says to call "Complete mission and rejoin" just before the IP, not at or after it. Tested in DCS: called before, Two hits each of his planned buildings; called after, he puts every bomb on the last one.

## v0.41.812, your wingmen make one pass
On a strike you fly, your AI wingmen no longer have a second bombing order on your TGT point after their planned drops. They bomb their own buildings (or the runway) once, and no longer come round again for building A. If you run late they still drop up to 30 minutes after your planned target time (was 10); stand-off JSOW strikes keep their short window.

## v0.41.811, a joining flight backs up your buildings
When an AI pair joins your strike as a second element and has bombs left after its own buildings, it now puts them on your buildings instead of piling them on its last one. If you miss, they cover it. Page 2 of the kneeboard shows it under your row ("+ Thud 1 1 each backup").

## v0.41.810, README screenshots refreshed
The README's Overview, Missions and kneeboard pictures are re-rendered from this version. The kneeboard pages now show a supply strike: Bassel al-Assad's fuel farm, with its four lettered buildings and the bomb plan on page 2.

## v0.41.809, kneeboard page 2: the PACKAGE heading reads clean
The package table's heading on page 2 is now just "PACKAGE". The old "PACKAGE (STN = LINK 16 / SADL)" ran into the TYPE heading. A short line under the table says what STN means. It only shows when the campaign has Link 16 on.

## v0.41.808, where to drop cluster bombs on a vehicle group
On a CAS or armour strike, when you carry cluster bombs (A-10C CBU-87s, for example), page 2 of the kneeboard gets a "CBU AIM" row. It gives the point that catches the most trucks and light armoured vehicles within 30 m ("Covers 3 of 3 soft vehicles"), and the F10 map has a mark there. Tanks are left out, since bomb tests showed cluster bombs don't kill them. The card says so and points you to Mavericks. If the group moves, the point is where it stands at mission start. AI flights attack as before.

## v0.41.807, one bomb for two refinery tanks
At a refinery, two of the light storage tanks stand 70 m apart. One 2,000 lb bomb dropped between them destroys both, so the bomb plan now aims one there. Page 2 of the kneeboard gets a row "Aim A/D" with that point's coordinates, the two buildings point to it, and the F10 map has a mark there. AI flights with 2,000 lb JDAMs aim at the same point, so a pair now covers the whole refinery. 500 lb bombs still go on each tank, since bomb tests showed they don't reach that far.

## v0.41.806, the strike plan inside the mission file
On a strike against several buildings, the mission file now carries SQE's bomb plan as a small table: each lettered building, where it is and how many hits it needs, and which flight bombs which building. Companion apps such as DCS-FlightOps can read it to brief your flight at the start and report results per building. The mission itself plays the same.

## v0.41.805, a second element for big strikes
DCS sends every jet of one flight at the same building, so a four-ship covers no more buildings than a pair. On a strike against a supply site, an AI four-ship of JDAM jets now splits into two pairs with buildings of their own when that destroys more. When your own flight can't cover every building, an AI pair joins your package as a second element, 60 seconds behind you, with the buildings you can't reach. Page 2 of the kneeboard names it in the PLAN column ("Viper 6 2 each") and counts its bombs in the totals line.

## v0.41.804, bombs per building on the kneeboard
On a strike against several buildings, page 2 of the kneeboard now says how many direct hits each lettered building needs with your flight's bombs ("2 GBU-38", "1 GBU-31"), and who drops them: your wingmen's plan, then yours. A line below adds it all up against what the flight carries. The numbers come from bomb tests on SQE's own buildings: a warehouse takes 2 GBU-38 or 1 GBU-31, an ammo bunker or workshop 6 GBU-38 or 2 GBU-31. AI JDAM flights now drop to the same plan, cheapest buildings first, instead of spreading evenly. The TGT rows on page 1 carry the count too. The old "Engage > My Target" hint is replaced by the call that works: Complete mission and rejoin, at or after the IP.

## v0.41.803, F-14B(U): DCS-FlightOps can take the nav
When DCS-FlightOps is running and works the F-14B(U)'s waypoints itself, SQE's Jester steps aside: Your Nav and My Nav leave the RIO Enhancements menu, and the message "RIO: FlightOps has the nav." shows. The Targets folder and TGT A as the ST stay. If FlightOps lets go later, the two calls come back. Without FlightOps nothing changes.

## v0.41.802, F-14 Your Nav after a long target run
Saying Your Nav late now sends Jester to the next route point you have not flown yet, instead of the one the clock says you should be at. After a long run on a target, he goes to EGR instead of skipping ahead to RCV. In the F-14B(U) that skip deleted EGR from the CDNU, since a direct-to past a waypoint deletes it.

## v0.41.801, the handover escorts land at an open field
After a carrier-raid handover, the bomber field's own escorts now head for the nearest red field whose runway is open. Before, they could be sent to a field with a cratered runway, and DCS then diverted them elsewhere on its own.

## v0.41.800, DCS on the performance cores (experimental)
A new experimental setting, off by default: DCS on Performance Cores Only (Settings > DCS Integration, needs Launch DCS Into the Sortie). On a hybrid CPU (Intel 12th generation and later), the DCS that SQE starts is kept on the performance cores, as a Start-menu shortcut with start /affinity does. The settings window shows the cores it found (for example "P-cores: FFFF"). The local DCS server is left on all cores.

## v0.41.799, the kneeboard names each lettered target
On a strike against several buildings, each TGT A, TGT B... row on page 1 of the kneeboard now says what that building is (Building B: Fuel tank, Building C: Ammo bunker) instead of "same TOT as TGT A"; the times on the rows already show that the TOT is the same. DCS's storage tanks ("Tank 1" to "Tank 3") read as Storage tank.

## v0.41.798, shorter kneeboard notes
In every jet, the NOTES on page 1 of the kneeboard now hold only what you use in the cockpit: the PUSH and TOT tolerance, local time against Zulu, the tanker's TACAN, frequency, height and speed, and the MSA. The waypoint-numbering line, the SAM-detour line and the F-14's RIO Enhancements menu lines are gone. The F-14 menus themselves are unchanged and are described in the Guide.

## v0.41.797, you see the carrier raid's escort handover
When a carrier raid needs handover escorts, you can now watch the handover in the mission. The bomber field's own fighters come in from the map edge with the Tu-22M3s and hand over before the fleet's fighters can reach them, even with Phoenix missiles (about 90 nm short of where the interceptors are timed to meet the raid), then land at the nearest red field they can reach on their fuel. The relief fighters fly in from their own field's side, not out of nowhere, and join the bombers at that point for the rest of the way.

## v0.41.796, handover escorts for the carrier raid
When the fleet sails out of reach of the bomber field's own escort fighters on the warning day (on the Caucasus, Mozdok's Su-27s), red now holds back fighters from a field that can reach the fleet, such as MiG-29s at Sochi or MiG-31s at Anapa. The own escorts take the Tu-22M3s out, and those fighters guard them the rest of the way. A war-log line names them. Fewer carrier raids are called off for want of escorts (most at Level 2).

## v0.41.795, a warned carrier raid comes or is called off
A carrier raid announced the day before used to vanish quite often, mostly at Level 2: the runway was cut again on launch day, or the escorts were short, and no raid came and nothing was said. Now a raid whose runway is closed at its turn waits for the next turn of the same day in which the runway is open. If the raid cannot go at all that day, it is called off out loud, with a banner and a war-log line that say why (runway cut, too few bombers, too few escorts, or escorts that cannot reach the fleet), and the fleet returns to its station.

## v0.41.794, the guides catch up
The Guide now describes the lettered TGT A, TGT B... waypoints on a strike against several buildings (Standoff Strike included) and the F-14's RIO Targets menu. The Campaign Guide says that guards and base BARCAPs stay on station until their relief arrives and every package is home, and that reliefs do not count against the unit limit. Nothing else changed.

## v0.41.793, a black VR scene when SQE starts DCS (experimental)
A new experimental setting, off by default: Black VR Scene When SQE Starts DCS (Settings > DCS Integration, needs Launch DCS Into the Sortie). While a DCS that SQE started is running, the VR menu and loading view are plain black instead of the Su-27 in its shelter. SQE changes one DCS file for this (`Scripts\DemoScenes\sceneVR.lua`) and puts the original back when that DCS closes or when SQE closes, so the file is DCS's own at all other times.

## v0.41.792, your Standoff Strike aims at a building
When you fly the Hornet's SLAM-ER Standoff Strike on a depot or fuel farm, your TGT waypoint now sits on a building, not on the empty ground at the site's centre (it was 35 to 108 m off). You also get lettered TGT A, TGT B... waypoints and the Building A, B... map marks, as on any other supply strike. The AI's SLAM-ERs keep their aim points, one per building.

## v0.41.791, the smoke test checks every strike target waypoint
The smoke test now builds every kind of stationary strike (runway, depot, fuel farm, EWR, command post, artillery) for every jet you can fly strikes in. It checks that each TGT waypoint, lettered TGT and F-14B ST sits on the building, radar or truck it names, or inside the runway. Run it alone with `--only targets`.

## v0.41.790, your AI wingmen stay out of the afterburner in transit
Your AI wingmen now fly with afterburner restricted on the way to the fight and on the way home, so they should save fuel instead of burning it to hold formation. It is free on the takeoff roll and the catapult stroke and comes on once they are all airborne. It is free again from the IP (CAP1 on a TARCAP, escort or CAP) to EGR. AI flights and the all-AI test are unchanged.

## v0.41.789, the carrier raid opens with fighters up over the sea
In the carrier-raid mission both sides now have fighters up from the start. Red flies pairs on patrol on the raid's way in, between the bombers' launch point and blue's intercept point. Blue flies extra BARCAP pairs halfway from the carrier to the intercept point. There is one pair a side at Level 2 and two at Level 3, from jets left over after the other patrols. The briefing warns of red fighters over the sea, and a raid nobody flies counts them on both sides.

## v0.41.788, red's Tu-22M3s go to work
Red's Tu-22M3 wing now flies its land strikes far more often, and on garrisons and forward positions as well as supply sites, still never under a Patriot or HAWK. A strike with nothing to hit or no jets free waits for the next turn instead of being lost. A carrier raid red judges safe is staged only when blue has left the bomber fields alone for 2 days; a desperate red still comes. The day before a carrier raid is no longer quiet: red flies its raids and strikes as usual, while fighters from other fields guard the bomber fields.

## v0.41.787, the AWACS and base guards rotate
A pair guarding the AWACS, the tanker or a base (HVAACAP, base BARCAP) now stays on station until its relief has arrived, instead of leaving at a set time. It still goes home early when it is shot up, out of weapons or low on fuel. The guards also stay until every package of the mission is really home. Relief pairs no longer count against the mission's unit limit, so a busy mission may now hold one or two more packages.

## v0.41.786, RIO Targets menu in the F-14
On a strike against a site of several buildings, F10 > Other > RIO Enhancements now has a Targets folder in both F-14s: pick TGT A, TGT B and so on, and that building becomes the surface target (ST). In the F-14B(U), TGT A is made the ST shortly after the start. It only moves the ST: nothing is armed and the pod is not pointed. Needs RIO Navigation installed (Settings > DCS integration).

## v0.41.785, a target waypoint for every building
On a strike against a site of several buildings, your own route now has one target waypoint per lettered building: TGT A (the main target, as before), then TGT B, TGT C and so on, all with the same TOT, so you can step through them and pick a building for each wingman. The card lists them. The F-14B(U) names them the same way; with a single target (an EWR, a runway) its target waypoint is TGTXSTL. The plain F-14B is unchanged for now (its targets come in a RIO menu next). AI flights are unchanged.

## v0.41.784, kneeboard page 3 tidied
OTHER PACKAGES now names each package as the Missions list does ("Base Defense: Intercept a raid on Incirlik AB", not "FLEET_DEFENSE: ..."), and its DONE time is when that package's flights are really home (an intercept could read done before its TOT). An intelligence line no longer repeats when two alert pairs of one squadron, or two relief pairs, are in the mission (kneeboard and briefing).

## v0.41.783, the Hawkeye off the carrier's deck, and where the AWACS picture ends
In the war, the carrier's E-2C now orbits 30 nm from the carrier toward red's nearest fighter field when that spot is safe, so it sees more of red's raids when no E-3 is up. When your target lies beyond the AWACS's radar reach, the briefing and the kneeboard say about how far short of it the AWACS picture ends.

## v0.41.782, the AWACS sits where it can see the fight
DCS's AWACS radar has a reach (an E-3 sees a MiG-29 at about 205 nm), and the E-3's station used to be chosen for safety alone, often too far back to see red's fields and raids (on Syria it saw a fifth of your targets). Of the safe spots it now takes the one that sees most of the fight, and may give up a little of its safety margin for a spot that sees much more. Red can now reach it more often with its AWACS raids. Your own routes are unchanged.

## v0.41.781, Su-30s fly red's strikes at Level 3
At Level 3, in both theatres, red's Su-24Ms are gone: the same number of Su-30s fly its field raids, supply and runway strikes, SEAD (Kh-31P) and Kh-59M raids, from the same fields. These strike squadrons fly ground jobs first and escort or sweep when red is short of fighters; red's Su-30 fighter squadrons fly fighter jobs first and join a strike when red is short of strikers. Su-30 kits: KAB-500S on supply sites, BetAB-500 on runways, two Kh-31P or two Kh-59M a jet, no pods. Levels 1 and 2 keep the Su-24M. Syria's Level 3 wars run longer than before (tuning follows).

## v0.41.780, every jet in a red bomb raid drops its bombs
In the missions you fly, only the leader of a red bomb raid used to attack: one bomb on a depot or on troops, his own load on a runway, and his wingmen dropped nothing. Now every jet in the raid drops its whole load, as the war's own results already assumed, so a red raid that gets through to your depots, troops or runway does real damage. Red's Kh-59M, anti-radiation and bomber raids were not affected.

## v0.41.779, Lutorin's works on the Black Sea coast
At Levels 2 and 3 the Caucasus war can now also be won by destroying Lutorin's five shore plants (Adler, Tuapse, Gelendzhik, Novorossiysk) or by breaking Russia's supply, as in Syria; the march to Sochi (and Krymsk) still wins too. A plant in a city you take is yours and never works again. The Level 2 and 3 stories tell who Lutorin is here. With nobody flying the wars now run about 11 days at Level 1, 15 at Level 2 and five weeks at Level 3, where about three in four are won.

## v0.41.778, a taken airfield is ready in 3 days
An airfield you take now gets its AAA and HAWK the first night, its Patriot the second, and a new squadron of yours on the third day (it was days 3, 6, 9 and 16). The next push follows on day 3, in every theatre (it waited 9 days; Level 1 in Syria still waits 1). With nobody flying, a Caucasus war now runs about 11 days at Level 1 and 16 at Level 2 (it was 22 and 27); Level 3 is shorter too (see the next version).

## v0.41.777, README screenshots refreshed
The README's Overview, Missions, Settings (Mission Build, DCS Integration) and kneeboard pictures are re-rendered from this version, so they match what the app and the cards show now. Nothing else changed.

## v0.41.776, F-14B(U) target waypoint is the plain Surface Target again
In the F-14B(U), the TGT waypoint is again only your Surface Target (ST), as before v0.41.758. The extra LANTIRN mark it carried did not reach the pod, so you still had to make TGT the pod's waypoint yourself, and it could cost the ST designation. To point the pod at the target, make TGT a LANTIRN waypoint on the CDNU and step the pod to it.

## v0.41.775, runway strikes aim at the runway
On a runway strike, your TGT waypoint (and the JDAM coordinates it gives) was on the airfield's garrison, a few hundred metres beside the strip, so your bombs hit the guns and trucks and never counted on the runway. TGT is now the middle of the runway, where the AI's bombs already go. The fighters covering a runway strike now face the next enemy field instead of the one being bombed.

## v0.41.774, F-14 Setup Bombs switched off
In the F-14, Jester no longer sets up your bombs or points the LANTIRN at the target by himself: you (or your RIO) set up the stations, the pod and the JDAM coordinates. The RIO navigation (your waypoints, F10 > Other > RIO Enhancements) is unchanged, and your bombs' fuze delay is still set for the target in the mission. Nothing to reinstall.

## v0.41.773, the briefing names your squadron
The Mission section of the briefing has one more line: your squadron, your flight's callsign, and the carrier you fly from or the field you are based at (for example "Squadron: VF-31 'Tomcatters', callsign Springfield 1, aboard USS Stennis (CVN-74)."). A carrier squadron moved ashore after its ship was lost names its field. Routes, units and the kneeboard are unchanged.

## v0.41.772, DCS comes to the front after Launch DCS Into the Sortie
With the Experimental setting "Launch DCS Into the Sortie" on, SQE brings the DCS window to the front when it opens, and once more when the sortie has loaded (or, on the local server, when you are in your slot), even if you clicked another window while DCS was loading. It does this only when DCS is not already in front, and never after that, so it does not fight you. In VR you no longer have to take the headset off to find DCS.

## v0.41.771, F-14 Setup Bombs runs by itself
In the F-14, the RIO's Setup Bombs no longer has an F10 menu item. Once the LANTIRN is on, Jester still points it at the target and designates. Once you are airborne, he checks the pod is on the target, then arms the bomb stations: weapon wheel, attack mode manual, singles, the fuze, and JDAM coordinates in the F-14B(U). Nothing to reinstall: the RIO script in Settings is unchanged.

## v0.41.770, lettered buildings on supply strikes
A strike on a supply site with several buildings now marks each one on the F10 map as Building A, B, C and so on. A is your TGT point. Kneeboard page 2 lists them with lat/long and bearing and distance from TGT, so the flight can share them out. To send a wingman at one, designate it with your pod and use Engage > My Target. Routes and AI tasks are unchanged.

## v0.41.769, guides brought up to date
The Player Guide and the Campaign guide now describe the EGR point on station routes, the RCV point on the way home to the carrier, how the divert field is chosen, AI Fuel Management for your wingmen and the quiet chime under DCS-FlightOps. The Campaign guide's unflown air fights and its Syria war lengths match the current war sim.

## v0.41.768, kneeboard: no divert row, bullseye position shown
The waypoint table no longer has a DIVERT row: the divert field is in the recovery block, the briefing and on COMM2 CH3. The BULLS row now shows the bullseye's position. It is still not a waypoint in your jet.

## v0.41.767, no tanker row on the kneeboard
The kneeboard's waypoint table no longer has a TKR row. The tanker's TACAN, radio channel, height and speed are in the card's notes and the briefing, so you find it on the A/A TACAN.

## v0.41.766, no waypoints after home
Your flight's route no longer carries DIVERT, TKR and BULLS after the landing point, in any jet. They stay on the kneeboard (WP "-"). The briefing and the card give the tanker's TACAN. Your AI wingmen may have counted those points when working out their fuel, and called bingo early.

## v0.41.765, the plain F-14B's wingmen fly the RCV point too
In the plain F-14B, the RCV point on the way home to the boat is now in the flight's route after waypoint 3, so your AI wingmen hold 10,000 ft to it instead of sinking to 6,000 ft. Your jet may not show it as a waypoint. Fly to it on the boat's TACAN: the card's by-hand page gives the radial and distance.

## v0.41.764, the kneeboard shows the EGR of station routes
Since v0.41.761 TARCAP, sweep and escort routes have an EGR point after the station, but the kneeboard left it out, so the waypoint numbers after CAP2 were one short. In the plain F-14B, waypoint 3 was missing from the card. The card now lists EGR, and its numbers match the jet again.

## v0.41.763, your carrier flight gets the RCV point home
Your own flight going home to the boat now has the same RCV point as the AI flights: 30 nm out at 10,000 ft, then down to the boat. Before, your AI wingman dropped to 6,000 ft from EGR and fell behind; with the point it stays on your wing at height. It is on the kneeboard. In the plain F-14B it is on the card only (enter it by hand), like a turn point.

## v0.41.762, carrier flights keep their route home
The landing point on the carrier now names the ship the way the Mission Editor does. Before, DCS could not use it: flights going home to the boat dropped their route at the point before the landing and flew home on DCS's own course instead.

## v0.41.761, an EGR point on every station route
TARCAP, sweep, CAP and escort flights that go home from their station now have an EGR point on the way home, about 10 nm past the station, so AI Fuel Management can turn unlimited fuel back on when they leave. The route itself does not change shape. In the plain F-14B, a TARCAP's waypoint 3 is now that EGR and the station is the IP nav point, as for escorts.

## v0.41.760, AI fuel management for your wingmen too
With Settings > AI Fuel Management on, your own AI wingmen now get the same fuel rule as the AI flights: unlimited until the push, real fuel in the fight, unlimited again from egress. With the setting off (as before) nothing changes.

## v0.41.759, a shorter RIO menu
In the F-14, F10 > Other > RIO Enhancements now lists Turnpoints first, then Your Nav and My Nav. Setup Bombs is one command at the bottom instead of a submenu with Arm Singles and Arm Pairs: it arms singles for every bomb.

## v0.41.758, the LANTIRN goes to the target by itself
In the F-14, once the LANTIRN is on and ready, Jester now points it at your TGT point, zooms in and designates it without being asked. In the F-14B(U) the TGT waypoint is now one of the pod's LANTIRN waypoints, so the pod steps straight to it; Arm Singles / Arm Pairs leave it there. Reinstall RIO Enhancements (Settings > DCS Integration): the radar script on your PC has changed.

## v0.41.757, a safer divert
The divert field on your card is no longer simply the one nearest home. SQE now prefers a field whose straight line from the target area and from home stays clear of red SAM sites, short-range ones and those travelling with the ground columns included, as long as it is no more than 100 nm farther than the nearest. A jet that leaves the package flies straight there.

## v0.41.756, Setup Bombs sets the attack mode to manual
Arm Singles and Arm Pairs now have Jester turn the attack mode knob to MAN for every bomb. It went to CMPTR TGT before, which the F-14 manual does not allow for JDAMs.

## v0.41.755, one set of tanker numbers
The tanker's details now agree everywhere. The kneeboard's tanker point gives the height and speed the tanker really flies (it gave your own jet's refuelling height, 20,000 ft in the F-14, while the S-3B orbits at 12,000), plus its TACAN and radio channel. The COMMS page shows the tanker's TACAN, and the tanker and AWACS are called by the names they answer to on the radio (Shell 1-1, not Shell 31-1). The Mission Editor now shows their real frequency.

## v0.41.754, F-14 Setup Bombs in every F-14
The RIO's Setup Bombs menu was never built into F-14B(U) missions (the target waypoint has another name in that jet) or into plain F-14B missions (the target is a navigation point there, not a waypoint). Every F-14 strike that carries bombs now gets it; in the plain F-14B Jester points the LANTIRN at the ST point.

## v0.41.753, F-14 Setup Bombs with the pod already on
If the LANTIRN is already on when the mission starts, the RIO's Setup Bombs menu now shows within a couple of seconds. Before, a pod that was up at spawn never brought the menu.

## v0.41.752, the war's air fight refitted on the new cover track
The war sim's air fights for packages nobody flies were fitted before the cover race-track changed. With the new track, plain strikes and CAS meet far fewer red fighters, and blue loses fewer jets to air, in DCS. The sim now follows: plain strikes lose and cost red far fewer jets, DEAD and SEAD packages meet a little fewer fighters, and blue's air losses are lower.

## v0.41.751, quiet chime under DCS-FlightOps
While DCS-FlightOps is running and voicing the radio calls, SQE no longer plays its chime over the voice. The subtitles stay as they were, so FlightOps can read them; without FlightOps nothing changes.

## v0.41.750, radio calls follow the radio
You no longer see every flight's Fox, Magnum, Rifle and Bombs away. Only your wingmen's weapon calls, hits and splashes reach you, one call per volley with the count ("Magnum, two, ..."), on your flight's frequency. The AWACS and the other flights' reports (on station, pushing, a site down, damage) come on the AWACS frequency. With Settings > Radio Calls Need a Tuned Radio on (it was AWACS Calls Need a Tuned Radio), each needs a radio on its frequency; the F/A-18C and F-14B are read on both radios.

## v0.41.749, Campaign guide: PUSH and the race-track
The Campaign guide now explains where PUSH lies, how a TARCAP's or escort's race-track runs (CAP1 at the rear, hot leg first, CAP2 the station) and the carrier's recovery aids, Link 4 included.

## v0.41.748, the carrier's Link 4 frequency on the kneeboard
The carrier has always sent Link 4 on 336.0 MHz, but SQE printed it nowhere. The kneeboard's RECOVERY line for the boat and the briefing's recovery line now give it next to the TACAN and ICLS, for the F-14's DATA LINK panel.

## v0.41.747, PUSH is 10 nm from the marshal
The PUSH point now lies 10 nm from the marshal point toward the target on every route (it was 40 % of the way to the IP, 10 nm at most), so there is over a minute of straight flight to hit the push time. AI flights' side-by-side lanes at PUSH no longer cut that leg short: about one AI flight in five had its PUSH 7 to 9.5 nm out.

## v0.41.746, TARCAP and escort stations: the first leg is the hot one
A TARCAP's or escort's race-track now starts behind its station: you arrive at CAP1, the end away from red's fighters, and fly the hot leg, nose on red, to CAP2, which is the station itself. The leg is 10 nm (the TARCAP's was 5). The station end keeps clear of the SAM rings even when an AI flight turns late past it, and the cover is timed to be on the station (CAP2) before the strikers reach their IP. Sweeps and the support CAPs keep their tracks.

## v0.41.745, strikes, SAM losses and intercepts you do not fly, as DCS shows them
More of the war you do not fly now follows the 56 test turns flown all-AI in DCS: supply strikes take about half a site, not four fifths; strikes behind a SEAD hit seven times in ten; strikes with their own SEAD escort and Standoff Strikes have their own measured odds; jets lost to SAMs and ground fire match DCS for each kind of package (more for close air support and strikes behind a SEAD, fewer for Standoff DEAD); intercepts of red's raids cost about one blue jet in seven. Syria's Level 3 red flies mostly MiG-29S now, with room again for its Su-24M bombers (about 70, against 28 Su-25s); Level 3 stays a hard fight on both maps.

## v0.41.744, AI skill counts in the air war you do not fly
The air fights of unflown packages now count each side's AI skill, as measured in DCS duels between AI pilots of different skills: Average pilots fight at about half the strength of High ones, Good and Excellent about the same as High. Level 1's Average red loses more of those fights; your Settings choice of skill per side counts too.

## v0.41.743, the air war refitted on all 56 DCS test turns
The air fights of the packages you do not fly are fitted again, now on all 56 whole turns flown all-AI in DCS (35 before): strikes and close air support meet a few more red fighters, and blue loses a little less in each fight. To keep Level 3 a hard fight, Syria's red gets 12 more fighters (about 343 jets) and red's Caucasus wings at Levels 2 and 3 get their replacements every 12 hours. Levels 1 and 2 are unchanged.

## v0.41.742, guides brought up to date
The campaign guide was rechecked against the code: the red airfield counts (12 and 14 on the Caucasus at Levels 2 and 3, 5, 11 and 15 on Syria), Syria's Level 3 jets (about 336 placed of 402), its Su-30 bomber escorts and Su-25 raids, today's war lengths and the SAM sites at each red field. The theatre-pack guide lists the new `red_repl_min` key. The README screenshots are rendered again from the current windows.

## v0.41.741, the air war you do not fly, as DCS fights it; a bigger red at Level 3
The packages nobody flies now have their own air fight, measured on whole turns flown all-AI in DCS: about as many red fighters as the briefing expects come up (more against DEAD packages near red's SAM sites, few against quick strikes), and both sides lose jets as they did in DCS. Red's air force now wears down when it fights, so Level 3 gets more of it: Syria adds Al Qusayr, Mezzeh, Marj Ruhayyil and Khalkhalah and about 340 jets; the Caucasus adds Novorossiysk and Krasnodar-Pashkovsky, 324 jets and more SAM sites at every field, and red's Caucasus wings at Levels 2 and 3 get replacements every 16 hours. Level 3 stays a hard fight; Levels 1 and 2 are unchanged.

## v0.41.740, Fly can start DCS for you (experimental)
A new experimental setting, Launch DCS Into the Sortie (Settings > DCS Integration, off by default): after Fly, SQE starts DCS. In single player it opens straight on the sortie's briefing; with the local dedicated server option it joins the server by itself and puts you in your flight lead's slot. Nothing is started when DCS is already running.

## v0.41.739, Syria Level 3: red flies its best jets
On Syria at Level 3, red's fighters are now all MiG-29S and Su-30 (the MiG-29As and Su-27s are gone, and the bomber escorts fly the Su-30 too), and its strike force is mostly Su-24M with Su-25s for the front in place of the Su-17s. Syria Level 3 is now the harder theatre: in test wars blue wins about half.

## v0.41.738, the war's fighter strengths measured in DCS at High skill
The strength of each fighter type in the fights you do not fly now comes from hundreds of DCS duels between every blue and every red fighter, flown with the AI at High skill as SQE flies it, in pairs and in uneven fights, at long range and up close. The F-15C is now the strongest blue fighter; the F-14s count for less than before (their first shots are strong, but they are caught once the fight closes); red's Su-30 and MiG-29S still lead red but count for less against blue than first guessed. Each theatre's overall air strength stays where it was tuned.

## v0.41.737, red raids no longer collide on their marshal at the start
A red raid that starts the mission holding on its marshal point (a SEAD raid waiting for its time) had every group on the same spot, each only 150 m above the next. Jets forming up could collide in the first seconds. Its groups now start and orbit side by side, 600 m apart, each still at its own height.

## v0.41.736, the war's air fights count each jet type
In the fights you do not fly, the war now counts each fighter by how well its type did in DCS head-to-head tests, not one jet as good as another. A Su-30 or MiG-29S counts for far more than an old MiG-23 or MiG-21, and an F-14 with Phoenix missiles for more than an F-16C. Each theatre's overall air strength stays where it was tuned, so Level 3 is as hard as before; what changes is that losing its best fighters now hurts red more.

## v0.41.735, guides brought up to date
The campaign guide now explains how bomb fuzes are set for the target and that AI bombers keep their height over the target. The theatre-pack guide lists the new `bomber_escort_type` key (the type of a level's bomber escorts).

## v0.41.734, AI bombers over high ground drop their whole load
AI strike flights now keep their planned height over the target instead of climbing before they drop. Over high ground (the Caucasus mountains) they used to climb 2 km or more into the release, dropped only a few of their bombs and once hit themselves with their own bomb. In a test over the Caucasus a four-ship now released 11 of its 16 bombs on its first pass, where before it released 5, late.

## v0.41.733, bomb fuzes set for the target
Blue's bombs, AI and yours, now have their fuze delay set for what the package attacks: no delay against vehicles, SAM sites, artillery and fuel, a short delay against buildings so the bomb goes off inside, and a longer one against runways. It applies to every bomb DCS gives fuze settings (laser-guided bombs, JDAMs, Mk-80 series); cluster bombs and stand-off weapons are unchanged.

## v0.41.732, F-14 RIO "Setup Bombs" (experimental)
With the F-14 RIO Enhancements installed, a strike job's F10 > Other > RIO Enhancements menu now has Setup Bombs once the LANTIRN is on: Arm Singles or Arm Pairs. Jester selects the bomb stations, the bomb type, computer-target attack and single or pairs delivery, points the LANTIRN at the target point and zooms in; in the F-14B(U) he sends the target coordinates to the JDAMs. He also sets the fuze for the bombs and the target (nose for Mk-80s, nose/tail for Snakeyes, the electrical fuze instant against vehicles and sites, delayed against buildings and runways). An F-14 strike flight's kneeboard now shows laser code 1688, the code its LANTIRN and bombs use. Update the installed RIO script in Settings > DCS Integration.

## v0.41.731, the Su-30 joins red at Level 3
At Level 3 red flies the Su-30, armed with six R-77 active-radar missiles and four R-73s: on the Caucasus it replaces every Su-27, bomber escorts included, and in Syria two thirds of them. In DCS tests its missiles keep homing after it is shot down, so it trades about one for one with blue's fighters. Blue's F-117As now return to a target two days after striking it (was seven), so they fly more of their night jobs. Levels 1 and 2 are unchanged.

## v0.41.730, AI bombers stick to their targets
AI JSOW flights on a Standoff DEAD and the AI air strikes over a front battle now attack only their own targets, like every other AI strike. A JSOW flight had been spending spare weapons on whatever it saw on the way, once on an armour column 30 km from its SAM site.

## v0.41.729, loss details no longer crowded out by buildings
The mission's record of why each aircraft or vehicle was lost (last hit, fuel, height) keeps up to 200 entries. Destroyed buildings no longer take those places, so a busy Syria mission keeps the detail for every unit lost. Scoring was never affected.

## v0.41.728, strikes on red's artillery
Red's gun battery behind each ground sector is now a real target. Where our troops are in contact, blue plans a strike on it: a plain bombing strike, or a Standoff Strike with F-16C or F/A-18C JSOW-As when a radar SAM covers the guns (under an SA-10 or SA-11 it waits for the DEAD job). With its guns gone, red fights that sector's nightly battle at 80% strength until the battery is rebuilt (a quarter a day). When the sector's battle is on the map, the guns firing at our line are the battery you bomb.

## v0.41.727, a second platoon on each side of the front
A side with 40 or more strength in a front battle's sector now has a second, dug-in platoon in reserve, 800 m behind its first group: M113s and a Humvee for blue, BMP-1s and a BTR for red. The guns fire at both of the other side's groups, and a platoon that loses half its vehicles pulls back too. Its losses cost its side's strength in that sector, sharing the cap a front battle already had. Like the guns, the platoons go in only where the unit limit still has room.

## v0.41.726, the front battles come alive
A front battle on the map now has artillery: behind each side a gun battery, and rocket launchers (blue at every level, red at Level 3), fire into the other side's line every few minutes, and smoke columns burn at both lines. The two sides stand 2 km apart: a balanced sector is an artillery duel, and the stronger side moves up into a direct-fire clash. A group that loses half its vehicles pulls back instead of fighting to the last one. The guns are scenery: they go in only where the unit limit still has room after every flight.

## v0.41.725, F-14 Hunt Bandit calls off for now
The F-14's Hunt Bandit, Hunt Next and Hunt Off calls are no longer added to the RIO Enhancements menu, and enemy aircraft keep their usual names. The navigation calls stay, and so does the Settings page. Jester's own lock commands work as before.

## v0.41.724, red learns from its raids
At Levels 2 and 3, when blue's fighters stop a red raid you do not fly (or it gets through but loses two or more bombers), red's next raid on that target brings one more escort pair. After a second such loss it brings two, and a SEAD raid also gets one more package of anti-radiation jets and a bigger sweep, within the raid's limits. The extra jets come out of red's other raids and fade after a couple of quiet days. Caucasus Level 3 gets a little harder for blue and Syria Level 3 a little easier; Levels 1 and 2 play as before. The campaign guide now explains both sides' learning.

## v0.41.723, blue sends more cover where red's fighters bled it
When a strike, DEAD or CAS package that you do not fly fails, or loses jets, mostly to red's fighters, blue's planners expect more fighters in that area. The next packages there get a bigger TARCAP and then a Fighter Sweep ahead of them. The extra cover fades after a couple of quiet days, and its jets come out of the other jobs. Level 3 Caucasus gets a little easier for blue; Syria and Levels 1 and 2 play as before.

## v0.41.722, cover stations from measured missile ranges
SQE now carries the launch ranges each fighter's missiles showed in DCS test duels (AI against a defending target, three heights). Where a TARCAP or escort station is set by a missile's reach, it now uses the flight's own type and height: AI flights the range at which DCS's AI shoots best, your own flight the longest range it fires at. Today the cover usually takes the nearest safe point on the enemy's way into the package, so most missions fly as before.

## v0.41.721, the AWACS sends its guards
While an AWACS is up, it now sends the AI fighters guarding it, and those guarding the tankers, at enemy fighters that come within 80 nm of what they guard. They no longer wait until their own radar picks the bandits up. The guard follows the AWACS or tanker when it pulls back, and breaks off when the threat turns away. A text message shows it ("COWBOY 3: committing, bandits 70 miles from Overlord 1").

## v0.41.720, red's fast interceptors go for the AWACS
At Levels 2 and 3, alongside a big SEAD raid near the AWACS, red can now send a pair of MiG-31s (or Su-27s where it has no MiG-31 free) high and fast at the E-3 on its orbit, to fire long-range missiles and turn for home. Red only tries it when its way in is clear of blue's Patriots and the carrier group's missiles, so it comes late in a war, once blue's defences have thinned. At most one such dash a day. They hold their fire until they are close to the AWACS, and the intercept briefing names them.

## v0.41.719, packages you do not fly lose jets more like they do in DCS
The war's figures for blue's losses now follow DCS test missions: a plain supply strike loses fewer jets than before, a strike behind a SEAD and a stand-off DEAD package lose more (halfway to what DCS showed). Level 3 gets a little harder; Levels 1 and 2 are unchanged.

## v0.41.718, red's carrier raid flies once its runway is repaired
When blue has cut the Tu-22M3 fields, red no longer sits the whole day out: it plans its carrier raid for the first turn a bomber field is open again, and a staged raid is called off only if no turn of its day opens. More carrier raids reach the fleet at Levels 2 and 3 in the Caucasus.

## v0.41.717, no red site ends up in the sea
A red SAM site that pulls back or moves after a hit, and the guard that goes with it, now always lands on dry ground. One road supply spot on the Caucasus coast that lay in the water is no longer used. New Caucasus campaigns lay out their road supply sites a little differently.

## v0.41.716, the ground fight starts when the CAS flight arrives
In a CAS mission both columns now reach their meeting point about a minute before your time on target. They used to get there 5 to 15 minutes early, because DCS skipped the short detour meant to delay them. A column with time to spare waits where it starts, then drives in slowly.

## v0.41.715, a warning when red goes for your runway or the AWACS's
The red intelligence strip at the top (the one the carrier raid uses) now also shows when a red raid you can see is expected on your own field's runway or on the E-3's. While such a runway is cut, it says what that means: why you cannot fly from your field and for how long, or that no E-3 can take off and raids beyond the Hawkeye's reach may come unseen.

## v0.41.714, red goes for the AWACS's runway first
At Levels 2 and 3, when red raids one of your airfields, it now goes first for the field your E-3 flies from, as long as an E-3 can still take off there.

## v0.41.713, the Hawkeye alone sees only near the fleet
With the E-3 up, every red raid is seen as before. When only the carrier's E-2C is up, it sees a raid only when its target or the last 100 nm of its way in lies within 160 nm of the carrier; the others come unseen, so you do not get to intercept them.

## v0.41.712, a cut runway grounds the AWACS and the tankers
When red cuts the runway of the field your E-3 and KC-135s fly from, they stay on the ground until it is repaired; one already on station finishes its shift. Without the E-3 up, raids can come unseen. The carrier's E-2C and S-3B are not affected.

## v0.41.711, ground columns stay out of the sea
No column starts in the sea or drives across it: every straight cross-country leg is checked against the water map. Where the straight way in from our side is water, the friendly task force and its JTAC come round along the coast instead, as far from the enemy as before.

## v0.41.710, shipped map data only, no terrain scans
SQE now reads only the map data that ships with it, with a new land and water map of the Caucasus and Syria; a terrain scan in your Saved Games folder is no longer used.
Sites are placed against the real coast and ground columns drive on the roads for everyone. A campaign you already have may move a few sites back from the shore when you open it.

## v0.41.709, three hits cut a runway
A runway is now cut when 3 bombs or missiles hit it (it was 4), so a two-jet flight with 4 GBUs can afford one miss. The same rule holds for red's Kh-59M raids on your fields.

## v0.41.708, supply strikes you do not fly hit as hard as they do in DCS
A strike on a depot or fuel farm with no air defence job in front of it, resolved by the war, now succeeds about nine times in ten and takes four fifths of a full site, as measured in DCS test missions. Before, it took about a third. The Lutorin works are unchanged. Level 3 is a little easier for blue.

## v0.41.707, a supply site is its buildings
Destroying all the buildings of a depot, fuel farm or plant now destroys it. Before, the guard vehicle counted as part of the site, so a site with every building burned could keep a fifth of its health. The guards no longer count either way.

## v0.41.706, F-14 RIO Enhancements (experimental)
RIO Navigation and RIO Radar are now one: one Install button in Settings > DCS Integration, and one menu, F10 > Other > RIO Enhancements (Your Nav, My Nav, Turnpoints, Hunt Bandit, Hunt Next, Hunt Off). If you had one of them installed, click Install again to get both.

## v0.41.705, supply strikes aim at a building
On a supply site with several buildings, the target point was open ground between them, so bombs dropped on it hit nothing. It is now the building nearest that spot: your target steerpoint and kneeboard coordinates too. AI jets with GPS bombs still spread them over all the buildings.

## v0.41.704, red no longer loses a jet that flew home
After a mission, a red raid that got through to its target still cost red one aircraft, even when every one of them survived. Only the jets really shot down are taken off now. Raids nobody flew are unchanged.

## v0.41.703, a long bomb release counts again
A bomb released more than 20 km from its target was treated as thrown away: no "Bombs away" call, and its hits on a runway did not count. Long JDAM releases are normal, so a runway could be hit and stay open. The limit is now 35 km.

## v0.41.702, F-14 RIO Radar (experimental): Hunt Bandit
A new option for the F-14: F10 > Other > RIO Radar. Hunt Bandit has Jester lock an enemy aircraft (never a friendly) and tells you what it is; Hunt Next takes another, Hunt Off lets go. Install it in Settings > DCS Integration.

## v0.41.701, strikes on a single building aim at it
A supply site with one building was bombed at the middle of the site, which is empty ground up to 145 m away. The AI now bombs the building, and your target steerpoint and the kneeboard's coordinates are on it.

## v0.41.700, intercepts you do not fly cost fighters
When the war settles an intercept of an escorted raid, your interceptors and red's escorts now shoot each other down, at the rates measured in DCS. Red loses more, so Level 3 is easier than before.

## v0.41.699, your batteries remember what they lost
A Patriot or HAWK that loses its radar or launchers stays without them: the next mission is built that way. Without a radar it cannot fire until a replacement arrives (5 to 7 days); other parts take about a day. The war's own results take parts the same way.

## v0.41.698, raids are scored from what they hit
In a mission you fly, a red raid now costs you what its target really lost: your air-defence units, supply buildings, garrison and troop vehicles. The debrief names what was destroyed. Before, it counted the bombers still alive, whatever they had done.

## v0.41.697, guides brought up to date
The campaign guide gives today's Syria war lengths, and the setup guide covers both maps (jets, year, start hour) and the range red's anti-radiation missiles are fired from.

## v0.41.696, README screenshots refreshed
The README's screenshots show the current windows.

## v0.41.695, F-14 RIO Navigation: PUSH waits for push time
Jester now keeps you on PUSH until push time, so orbiting at the marshal no longer skips it. In the F-14B(U) it is held in manual sequencing like the marshal, and a waiting point the jet steps onto by itself is ordered again instead of ending his work.

## v0.41.694, F-14B(U): just Your Nav and My Nav
The F-14B(U) no longer has the Turnpoints menu: every point is on Jester's own wheel. Your Nav now always orders the current point again, even when Jester already has the nav, and reloads the flight plan if the jet has lost it.

## v0.41.693, F-14B(U): the station is listed as CAP1
On a patrol, escort, sweep or TARCAP flight the F-14B(U) listed your first station point as TGT, marked as a surface target. It is now CAP1, as on the kneeboard.

## v0.41.692, F-14B(U): Jester brings deleted waypoints back
A direct to the tanker deletes home base and everything you have not flown from the F-14B(U). Now, when you hand Jester the nav back or pick a turnpoint and the jet no longer has the point, he reloads the mission's flight plan on the CDNU and takes you there. Click Update in Settings if you had installed the script.

## v0.41.691, F-14 RIO Navigation: Your Nav and My Nav
The calls are now in F10 > Other > RIO Navigation: Your Nav hands Jester the waypoints, My Nav takes them back, and he tells you whenever the nav is yours again. Home base ends his work: he goes direct to it and, in the F-14B(U), leaves the jet in manual sequencing.

## v0.41.690, F-14B(U) RIO Navigation uses the jet's own sequencing
In the F-14B(U) Jester now leaves the jet in auto sequencing between points, so it steps on by itself as you pass them. Where he waits (the marshal until your push time, a station until your exit time, TGT on a strike) he puts it in manual. RTB now goes to your landing point, not to a later point such as the bullseye. Click Update in Settings if you had installed the script.

## v0.41.689, the Caucasus can be lost on supply
On the Caucasus the war is now also lost if the coalition's Force Index stays at 60% or less for three days: Washington calls the war off. The Overview warns you while it is that low. In practice only Level 3 gets there.

## v0.41.688, F-14 RIO Navigation (experimental)
With the script installed, Jester works your F-14B or F-14B(U) steerpoints through the flight (F10 > Other > Work the Waypoints: On / Off), switching off on TGT for a strike and when you take the navigation over; in the F-14B(U) it takes you out of Destination steering so your HUD follows it. The Turnpoints menu now serves the B(U) too. The Settings entry is now F-14 RIO Navigation: click Update if you had the Turnpoints script.

## v0.41.687, strikes behind a SEAD hit as they do in DCS
In the war outside your missions, a strike or close air support mission that goes in behind a SEAD now usually damages its target, as it did in DCS tests. Before, most of them did nothing.

## v0.41.685, the A-10C II's jammer is read
With the jammer script installed, SQE's Jammer Model now knows when your A-10C II is jamming (the OPR on its countermeasure display), as it does for the F-16C. Install the script again in Settings to get it.

## v0.41.682, red's stand-off missiles are less sure
In the war outside your missions, red's Kh-59M raids now work as they did in DCS tests: some are stopped before launch, most launched salvos are shot down by your fighters, and only some arrive. Red no longer uses them on your troops: they are bombed as before.

## v0.41.680, red's stand-off missiles reach your SAM sites and troops
Red now sends Kh-59M missiles at your HAWK and Patriot sites, behind its anti-radiation raid or on their own, and at your troops in contact, at every level. Fixed: a raid that went in behind another one could be missing from the mission when it was the one you flew against.

## v0.41.679, red cuts your runways with stand-off missiles
Red's raids on your airfields now fire Kh-59M missiles along the runway from about 55 nm whenever a bomber wing that carries them can reach, under SAM cover or not. Four or more hits close the field for a day. These raids no longer damage the defences or parked jets.

## v0.41.678, red's stand-off missiles reach under your SAM cover
Red now fires Kh-59M missiles at supply sites and garrisons under HAWK or Patriot cover too, at every level, coming in on the least defended side. The batteries cannot stop the launch: your fighters have to.

## v0.41.677, your squadron is offered the most important jobs it can fly
Your squadron used to be put on a random half of each turn's jobs. It is now offered a seat on the most important ones your jet can fly, about half of them.

## v0.41.676, red uses its stand-off missiles whenever it can
At Levels 2 and 3 red now fires Kh-59M stand-off missiles at your supply sites and garrisons whenever a bomber wing that carries them can reach, instead of on some raids only. A raid is massed when red has saved up the jets for it, not on a random day.

## v0.41.675, ground attacks go in when the odds are there
On the front a side now attacks whenever it is strong enough, instead of by chance. Red attacks less often than before (at Level 1 almost never), and blue a little more. The background supply strikes of a skipped day go for the best target.

## v0.41.674, patrols go where the threat is, and a worn wing under threat pulls back
Both sides now put their patrol pairs on the most threatened stations instead of drawing them by chance (the carrier group keeps its own share). A squadron worn down to a third whose field the enemy can reach always stands down to recover, rather than sometimes.

## v0.41.673, fewer dice in what each side tasks
Which targets get the turn's jobs, red's raid targets, sizes, escorts and strategic-bomber strikes, and how many patrols and sweeps go up no longer come from chance: the best target is taken and fractions are carried to the next turn. Combat results, weather and what a side fails to spot are still uncertain.

## v0.41.672, red picks its raids by the state of the war, not by chance
While your Patriots and HAWKs cover what red would hit, it goes after the air defences first (SEAD), then airfields. Once they are down it supports its ground forces: troops at the front, garrisons, then supply. At Level 1 the insurgents go for troops and garrisons first. At Levels 2 and 3 red raids more where it had been holding back.

## v0.41.671, red looks at every kind of target before giving up
When the kind of target red picked has nothing open, it now tries the other kinds before turning to your SAM sites, so an open target is not missed.

## v0.41.670, at Level 2 red raids far more often
At Level 2 red could barely afford a raid. It now raids your SAM sites most days of the first week, and its bombers follow once your cover thins. Levels 1 and 3 are unchanged.

## v0.41.669, blue tasks by doctrine, not for variety
The planner no longer holds any job type to 40% of the list or saves a place for one of each. After the SAM wave and close air support for troops in contact (up to two a turn), it takes jobs in order of how much they matter: air defences first, then radars, supply and the rest. Mid-war you will see more strikes; rear garrisons get close air support less often.

## v0.41.668, missions build faster
The kneeboard pages loaded their fonts again for every line of text. They are now loaded once, which takes about a quarter off the time to build a mission. The pages look the same.

## v0.41.667, the release build is hardened
The workflow that builds the release now runs pinned versions of its tools, asks for write access only where it publishes, and no longer pastes a tag name into a script. Nothing changes in the program.

## v0.41.666, a dropped job is replaced by a new one
When a listed job cannot be crewed, the turn now tries other targets (not the same list again), only ones the jets left over can fly, and may add a strike behind a SEAD package that has been built. You see more jobs, mostly early in a war; at Level 3 blue also loses more jets flying them.

## v0.41.665, the planner names only targets a squadron can reach
The planner now asks the same range question the mission builder asks (the route round the SAM rings), so jobs nobody could fly are no longer listed and then dropped. More of each turn's jobs are flown.

## v0.41.664, stand-off jobs are named only while their jets are free
The planner used to list several stand-off jobs (SLAM-ER strikes, Standoff DEAD, stand-off radar strikes) for the same few jets, and most were then dropped. It now counts the jets that carry each weapon and gives the other slots to other targets. A stand-off job still waits for its jets; it is never flown as a plain strike instead.

## v0.41.663, the smoke test no longer stops itself on the waypoint-lock check
The waypoint-lock check can take more than two minutes, so it now has a five-minute limit of its own. Before, the full smoke test could stop partway on a busy PC.

## v0.41.662, the smoke test compiles every mission script
The smoke test now checks that each script built into a mission compiles in Lua 5.1, the version DCS runs, so a syntax error is caught before it becomes an error popup in the game.

## v0.41.661, campaign guide: how red fighters find an F-117A
`docs/CAMPAIGN.md` now says that red fighters need their own radar contact before they go after an F-117A. No change in the game.

## v0.41.660, red fighters need their own radar to go after an F-117A
Red's patrols and alert pairs were ordered onto any blue jet in reach as long as red had an early-warning radar or an AWACS alive, the F-117A included. Against an F-117A they now need to pick it up on their own radar first.

## v0.41.659, the Turnpoints menu entries are "Turnpoint 1", "Turnpoint 2", ...
The entries under F10 > Other > Turnpoints now carry the same words in every mission, so you can bind voice commands to them. Which leg the point is on shows in the message after you pick it.

## v0.41.658, your F-16C jammer lamp is read on the dedicated server too
With the Jammer script installed, SQE now sees your F-16C's ECM lamp when the sortie runs on the dedicated server on this PC; before, it only did in single player. Open Settings > DCS Integration and click Update Jammer Script to get the new copy.

## v0.41.657, turnpoints (TP), and an F10 menu to load them in the F-14B (experimental)
The turn points that take your route round SAM sites are now TP1, TP2, ... on the kneeboard (they were all called AVD). The F-14B cannot hold them, so there is a new optional script (Settings > DCS Integration > F-14B Turnpoints Script): with it installed, F10 > Other > Turnpoints has Jester type the one you pick into the fix point and turn the destination knob to it. Jester types slowly, so pick the next one early. It works in single player and with the dedicated server on your own PC, not on another computer's server.

## v0.41.656, red's escorts and sweep can come from further away
When a red raid's escort or sweep wing is short of fighters, the wings that top it up may now lie up to 300 nm away (it was 200) and there can be two of them, so the far wings, which hold most of red's Su-27s, help staff the raids on the front fields. The raiders themselves are drawn as before.

## v0.41.655, two settings get new names
In Settings, "Splash Damage" is now "Blast Wave" and the "ECM Script" group is now "Jammer Model" (its Install button reads Install Jammer Script, and the status line Jammer script). Nothing else changes: your saved choices, the installed script and the F10 menu calls (SQE ECM Switch, SQE ECM OFF) are as they were. Both are still SQE's own code; the guide and the Settings text credit the community scripts the ideas come from.

## v0.41.654, red's SEAD raids: doctrine escorts, a bigger sweep, and Caucasus fighters near the front
At Levels 2 and 3 red's SEAD raids fly one escort fighter for every two jets (the doctrine figure), and the fighter sweep ahead of them grows (up to 16) so the raid keeps its fighter strength. On the Caucasus at Level 3 red's fighters are MiG-29S and Su-27 only, and most of them now sit on the fields near the front, so red can staff the raids on Senaki (before, its raids there were often short of fighters and sometimes did not come at all). Level 1 is unchanged.

## v0.41.653, red raid groups no longer start on top of each other
In a big merged mission with a red raid already under way at the start, several of its groups could spawn at exactly the same point and collide in the first seconds (11 of 20 raid aircraft in a test). A group that would start where another raid group starts now flies about 1,000 ft lower than the one before it.

## v0.41.652, a tanker with no safe station waits for the raid to end
When no tanker spot is clear of the mission's red raids and sweeps, the tanker no longer sits out beyond the covered area: it waits on the ground and launches about ten minutes after the last raid's time over its target, once no red fighter is near its track, and its guard launches with it. The briefing's intelligence gives the time. A tanker that could only launch long after your planned recovery does not fly that mission.

## v0.41.651, the AWACS and the tankers stay under cover
The AWACS and the tankers are placed under blue cover (a defended field, the carrier group, or a BARCAP flying that turn) first, and keep clear of red's raid routes second. On Syria the AWACS no longer ends up at the western edge of the map; on the Caucasus it now sits under cover on almost every turn (it was under cover on about half the Level 3 turns).

## v0.41.650, the server mission is called SQE_Sortie
On the local dedicated server the mission is now named SQE_Sortie in DCS's server list (it was SQE_test). The old copy is deleted when the server starts.

## v0.41.649, the waiting window shows the whole "how to join" line
The instructions at the top of the waiting window (connect to the local server, or open the mission file) wrap onto a second line instead of being cut off.

## v0.41.648, internal test logging
A test-only logging switch for development runs. Nothing changes for players.

## v0.41.647, the ECM settings sit tidier
In Settings > DCS Integration the "Show ECM Status" box is now right under "ECM Script", and the Install / Update ECM Script button keeps one width, so Remove no longer shifts when its label changes.

## v0.41.646, the dedicated-server option moves to the DCS Integration tab
"Fly on the Local DCS Dedicated Server (Experimental)" was a checkbox far down the Mission Build tab; it is now at the bottom of the DCS Integration tab, with the other DCS settings.

## v0.41.645, one command for the smoke test
`tools\smoke_test.bat` runs the self-test from any folder using the project's `.venv` (it makes the venv first if it is missing). Extra arguments are passed on, e.g. `--only locks`.

## v0.41.644, README screenshots refreshed
The README pictures show the current windows (HVAACAP in the Missions table and the kneeboard, the new AWACS and tanker texts). Docs only.

## v0.41.643, more code clean-up (S150 PR 14)
The small one-line helpers behind the buttons, menus and tables in the windows are now plain named functions, for readability. Nothing changes in the game or the windows.

## v0.41.642, code clean-up (S150 PR 13)
The last small one-line helpers outside the windows are now plain named functions, for readability. Nothing changes in the game.

## v0.41.641, the AWACS and tanker guards are called HVAACAP
The fighters that guard the AWACS and the tankers are now called HVAACAP (high value airborne asset CAP), the U.S. Air Force term, in the package table, briefings, kneeboard and guide. Old saves are converted when opened.

## v0.41.640, the AWACS finds a clear station
On Caucasus Level 3 the AWACS station was too close to a red raid or sweep on most turns, because it only looked straight back and never found a clear spot. It now searches behind the rear base and to either side, up to 150 nm, never nearer to red and never off the map, and moves 70 to 100 nm where it has to. Its guard fighters follow it; the tanker stays where it was. Syria is unchanged.

## v0.41.639, docs: how the tanker and the AWACS keep clear of red
The campaign guide now says where the tanker and the AWACS stay away from red's raids and sweeps, and how they turn away from a fighter. Docs only.

## v0.41.638, the "Bombs away" call says where and which way
An AI flight's "Bombs away" now follows the brevity manual: it adds where the bombs left (bullseye bearing and range) and the track they fly, as a heading, for example "Bombs away, bullseye 1-2-5/27, heading 2-7-0". "Rifle" and "Magnum" are unchanged.

## v0.41.637, the tanker and the AWACS also keep clear of red sweeps
Red's fighter sweeps hunt: in the test runs they shot down the tanker and the AWACS far from their own bombers. The tanker's track and the AWACS station now stay at least 100 nm from the route a red sweep flies, as well as 50 nm (tanker) and 40 nm (AWACS) from the raid's. The AWACS stays where it was when no spot behind it is clear. The sweeps themselves are unchanged.

## v0.41.636, Level 3: a bomber raid comes in behind red's SEAD, from another side
At Level 3, when red sends SEAD against a field's Patriot, it may send one bomber raid at that same field, from an axis at least 100 degrees away from the SEAD raid's, reaching its attack run about 5 minutes after the SEAD missiles are due. In the mission the Patriot keeps facing the SEAD raid, so the bombers meet only the rest of the field's defences (HAWK, guns, Stinger, your fighters). In the war simulation the field's air defence counts half against such a raid. Levels 1 and 2 are unchanged.

## v0.41.635, the tanker and the AWACS keep clear of red raids
In a mission with a red raid, the tanker's track now stays at least 50 nm from the routes the raid's bombers, escorts and sweeps fly, and the AWACS station moves back (up to 60 nm) when a raid booked that turn passes within 40 nm of it. In the test missions the tanker ends up further from the raids and often nearer home; the player's own route is unchanged.

## v0.41.634, Level 3: red's SEAD strips the Patriot belt in two layers
At Level 3, when red raids an outer Patriot, a second SEAD wave goes for the Patriot behind it (the one only the outer site covers), its missiles due 5 minutes after the first wave's land. The second wave may cross the outer site's ring but no other live Patriot's. If the first wave leaves the outer Patriot standing, the second meets it too. Levels 1 and 2 are unchanged.

## v0.41.633, internal clean-up: named functions in the engine, campaign set-up and red air planning code
Thirty-four one-line functions (lambdas) in the turn engine, the campaign set-up and red's air planning were given names. Nothing changes in play: eight unflown campaigns come out identical turn for turn, and 127 test missions too.

## v0.41.632, internal clean-up: named functions in the war, ground war and patrol planning code
Thirty-one one-line functions (lambdas) in the war simulation, the ground war and blue's patrol planning were given names. Nothing changes in play: eight unflown campaigns come out identical turn for turn, and 127 test missions too.

## v0.41.631, internal clean-up: plain functions in the raid planning and SAM code
Eighteen one-line functions (lambdas) in the code that plans red's raids and moves and repairs SAM sites were rewritten as small named functions and plain loops. Nothing changes in play: eight unflown campaigns come out identical turn for turn, and 127 test missions too.

## v0.41.630, internal clean-up: plain functions in the strike task, threat map and SEAD timing code
Twelve more one-line functions (lambdas) were rewritten as plain loops and small named functions. Nothing changes in play: 127 test missions come out identical.

## v0.41.629, internal clean-up: plain functions in the support CAP, station, sweep and site layout code
Twelve more one-line functions (lambdas) were rewritten as plain loops and small named functions. Nothing changes in play: 127 test missions come out identical.

## v0.41.628, red's SEAD takes your Patriots from the outside in
Red's SEAD raids no longer fly past one live Patriot to attack a site behind it. A raid goes for the outermost sites first (the ones red can attack without another live Patriot reaching its attack point); a site behind them becomes a target when the ones in front are down.

## v0.41.627, tankers and AWACS pull back from enemy fighters
A blue tanker or AWACS now leaves its track when an enemy fighter comes within 60 nm: it flies 40 nm straight away from it and orbits there (and moves again if it is still being chased), then goes back to its track once no fighter has been within 80 nm for five minutes. You get a line when it moves and when it is back; the tanker's TACAN stays on.

## v0.41.626, the ECM script option says what it does
The description of the ECM Script option in Settings was wrong about what the script does. It now says it plainly: a radar-guided missile fired at a jet with a jammer may be fooled (a chance, higher with a pod and from far away, none inside about 12 km) and is then removed in flight. The guide describes it too.

## v0.41.625, shot calls by the book: what was fired at, and where
Your flights' weapon calls now follow the brevity and air control communication publications: an air-to-air shot says the group's position off the bullseye, its altitude and "hostile" ("Fox 3, group bullseye 0-8-5/27, 29 thousand, hostile"), and an anti-radar shot names the system by its SA number and its position ("Magnum eleven bullseye 3-6-0/32"). Bearings are magnetic and read digit by digit. Rifle and Bombs away are unchanged.

## v0.41.624, internal clean-up: plain functions in the package merging code
Nine one-line functions (lambdas) in the code that folds neighbouring packages into one mission were rewritten as small named functions. Nothing changes in play: 126 test missions come out identical.

## v0.41.623, internal clean-up: plain functions in the route planner and the red air picture
Twenty one-line functions (lambdas) in the route planner and in the code that places red patrols were rewritten as plain loops and small named functions. Nothing changes in play: 126 test missions come out identical.

## v0.41.622, internal clean-up: plain functions in the raid and site spawning code
Eighteen one-line functions (lambdas) in the code that places red raids and ground sites were rewritten as plain loops and small named functions. Nothing changes in play: 126 test missions come out identical.

## v0.41.621, internal clean-up: no lambdas left in the mission builder
The last 21 one-line functions (lambdas) in the mission builder were rewritten as plain loops and small named functions. Nothing changes in play: 126 test missions come out identical.

## v0.41.620, experimental: Fly starts the sortie on your local DCS server
With the experimental server option on (Settings, off by default), Fly now starts the local DCS dedicated server with the sortie; it waits, paused, until you join (Multiplayer, 127.0.0.1:10308, the only client slot). The waiting window reads the server's results, and Accept or Abort stops the server and puts your own server settings back. Not yet flown by a person from start to debrief.

## v0.41.619, the AWACS guard is a four-ship
The fighters that guard the land-based AWACS (E-3) now fly as four when their squadron has the jets, not as a pair; red raid escorts were shooting the AWACS down past a pair. The guard squadron (194th FS, 8 F-15C) now guards only that AWACS, four jets one turn and the other four the next; the tankers and the carrier's E-2C get their guard pair from the ordinary fighter squadrons.

## v0.41.618, a raided field's Patriot faces the raid, and red's SEAD attacks inside its arc
A Patriot only sees, shoots and can be hit by anti-radar missiles inside about 45 degrees either side of where its radar faces. The Patriot of a field that a red SEAD raid goes for now faces the raid's way in, every other blue Patriot within reach of a raid's route turns to face it too, and red's SEAD groups launch from inside the targeted Patriot's arc. Before, half of red's SEAD bombers attacked from outside it and went home without firing, and the Patriot did not shoot at raiders on its blind side.

## v0.41.617, red SEAD raids start their attack run before the launch point
A red SEAD bomber group now starts its missile attack at a point on the straight leg 6 nm before its launch point. The fly-over launch point of v0.41.614 is taken back: a group that had dodged a SAM circled back low to overfly it and did not fire.

## v0.41.616, blue guard fighters react anywhere on their patrol track
A base or carrier BARCAP could not go after a bandit while it flew the far end of its own race-track (its leash was measured from the start of the track). The leash now covers the whole track. The tanker and AWACS guards also go after bandits a little farther out (30 nm, was 25), because red escorts were firing first.

## v0.41.615, F-14B kneeboard: every route point to enter by hand
The plain F-14B holds only three waypoints. Every other point of your route now shows its position on page 1, right under its row (or on an extra page after page 1 when they do not fit), all of them in route order (before: only the turn points round SAM rings, at most eight, on page 2).

## v0.41.614, red SEAD and Kh-59M raids fly over their launch point
A red SEAD or Kh-59M bomber group now flies over its launch point before it turns home. On a sharp turn it used to cut the corner about 10 km short, stay out of missile range and go home without firing.

## v0.41.613, blue guard fighters keep their radar searching
The fighter pairs that guard bases, the carrier, the tanker and the AWACS now search with their radar all the time, as the tanker guard already did. Before, a pair could fly near red jets and not see them until it was fired on.

## v0.41.612, red SEAD raids still fire when they arrive late
The time window in which a red SEAD bomber group may fire its anti-radiation missiles now runs from when the group reaches its launch point, not to a fixed clock time. A group delayed by a dive, a turn or a hold used to arrive after its window had ended and fired nothing; now it fires.

## v0.41.611, internal clean-up: the start of the mission builder in plain Python
Fourteen lambdas and one-line loops in the first part of the mission builder were rewritten as plain loops and small named functions. Nothing changes in play: 125 test missions come out identical.

## v0.41.610, internal clean-up: the station and ring code in plain Python
The helpers that decide where a fighter station may stand (outside SAM rings) were rewritten as plain loops with full names. Nothing changes in play.

## v0.41.609, internal clean-up: unused code removed
Twenty functions and ten constants that nothing in the program used any more were deleted (about 190 lines). Nothing changes in play.

## v0.41.608, Syria Level 1 is a longer war: free the cities
On Syria, Level 1 is no longer won by one base: you take Bassel Al-Assad, Rene Mouawad and Shayrat, one after another, and the push after each fall waits one day instead of nine. A war nobody flies now lasts about two weeks at Level 1 (it was three days), about 18 days at Level 2 (it was 8) and about two months at Level 3 (it was one): the war against Lutorin is now won only when all five works have stayed destroyed for 11 days (Level 2) or 12 days (Level 3), while his stockpile runs out. The Level 1 story is rewritten as a march through the cities. A campaign already in progress keeps its old pace and goal.

## v0.41.607, a turn tries the next candidate jobs when one cannot be crewed
When a job the planner named could not be flown (no stand-off jets free, a target out of reach, no SEAD seat), the turn used to be one package short. It now tries the planner's next candidates, a few at a time, so a turn builds about as many packages as it aims at. On day 1 that is about one more package on the Caucasus; on Syria Level 3 the crews are the limit and nothing changes.

## v0.41.606, the all-AI test's stand-in flight starts in the air
In the all-AI test mode the flight that stands in for you spent about five and a half minutes taxiing in DCS, so it flew 330 to 400 seconds behind its plan and pulled the whole package's timing with it. It now starts in the air on its first point, like every other AI flight. Your own flight is unchanged.

## v0.41.605, red raid escorts no longer fly in a bomber's lane
In a test, a red raid escort and a raid bomber collided in mid-air: the escort's formation point sat exactly at another bomber group's altitude. Every escort group now flies on a level of its own, at least 300 m above the highest bomber lane. The raid's route and timing are unchanged.

## v0.41.604, red fields about as many jets as blue at Levels 2 and 3
On the Caucasus red gets two more air bases (Anapa-Vityazevo and Krasnodar-Center) so it can park about as many jets as the coalition's 284: about 240 at Level 2 and 284 at Level 3 (the bomber wing not counted), with more Su-27 and Su-24M at Level 3 and fewer Su-25. On Syria red grows to 270 jets at Level 2 and 284 at Level 3, with fewer Su-17M4; at Level 3 red flies only fourth-generation fighters (MiG-29, Su-27, MiG-31): the MiG-23s and MiG-25s are gone. New campaigns only; Level 3 stays harder through its types and SAMs, not its count.

## v0.41.603, an experimental switch for flying on a local DCS dedicated server
Settings > Mission Build has a new experimental option, off by default, to fly on a DCS dedicated server on your PC (real time only). In this first version it gives your flight lead a client slot and adds the server start / stop code that keeps your own server settings safe; the Fly button does not use it yet.

## v0.41.602, a jet that lands at a field that is not yours is lost
A blue jet (AI or yours) that put down at an enemy field is now captured, and one that put down at a neutral field is interned: both count as a lost airframe, with a line in the debrief. Landing at your own fields and on your carrier is unchanged.

## v0.41.601, an old save's runway-strike line in the sortie history reads as today's
A save made before the runway job was renamed still showed "Crater the runway at ..." in its sortie history (and in an unfinished sortie). Opening it now maps that line to "OCA: Runway Strike, ..." like the rest of the plan.

## v0.41.600, a CAS flight sent home flies through its egress point
When an AI CAS flight is sent home (its target group is destroyed, or it strayed too far), it now flies the leg into its egress point instead of turning straight for home, so it keeps to the route that avoids SAMs.

## v0.41.599, red raids keep out of a Patriot's real reach
In tests a Patriot fired at jets up to 54 nm away at medium altitude and 63 nm at high altitude, further than the 40 nm red's raids kept to. Red raid routes now bend round your Patriot fields at 54 nm (raids at 12,000 to 20,000 ft) or 63 nm (SEAD and fleet raids at 30,000 ft). SEAD raids still launch their missiles from about 50 nm, inside that reach.

## v0.41.598, escorts hold a station again instead of following the strikers
In tests the AI escort that was meant to fly with the lead striker never did: it ran ahead of its leader while the strikers were still taxiing, ended up 55 to 60 nm away on its own and was shot down by a SAM. Escorts of strike and CAS packages now hold a covering station near the strikers again, as before the follow mode was added. In the test the escort survived and shot down a fighter.

## v0.41.597, SAM rings follow what the SAMs really fire
In tests an SA-11 Buk fired at jets up to 28 nm away, and the ships' SM-2 missiles up to 78 nm, further than the rings the AI kept to. Your fighter cover and escorts now keep out of an SA-11's real reach for their altitude (18 nm low down, 24 nm from 10,000 ft and 26 nm from 26,000 ft up) and out of 78 nm round the carrier group. This moves a few cover stations and turn points, yours included when you fly cover. Strike routes and the Patriot ring are unchanged.

## v0.41.596, red SEAD raids: Su-24M only, one missile
Red's SEAD raids against your Patriot and HAWK sites are now flown by Su-24Ms only, all firing the Kh-31P from about 50 nm out. The Su-17M4, which could never fire its Kh-58U, goes back to CAS and bombing work only. Raids at 30,000 ft now fly as designed, because the Su-17M4 no longer pulls the whole raid down to 12,000 ft. Expect about half as many SEAD raids, as the Su-24M is the smaller pool.

## v0.41.595, F-15C patrol jets carry eight AIM-120C
The F-15Cs that fly TARCAPs, sweeps and the carrier or base patrols now carry eight AIM-120C and three fuel tanks, where they carried four AIM-120C and four Sidewinders. In tests the four-missile jets fired everything and then hung about on station with only Sidewinders. The F-15C escorts keep four AIM-120C and four Sidewinders, because they are the ones that get into the close fight. A TARCAP or escort you fly in an F-15C gets the same kit. Other aircraft are unchanged.

## v0.41.594, red Su-24M SEAD jets now carry the pod they need to fire
A red Su-24M sent to hit your air defences with Kh-31P anti-radiation missiles now carries its L-081 Fantasmagoria pod. Without it the jets flew to their launch point and went home without firing. In a test the eight Su-24Ms fired all sixteen missiles at a Patriot and HAWK site. The Su-17M4s, which carry the longer-range Kh-58U, still do not fire.

## v0.41.593, carrier and base patrol fighters stay near what they guard, hurt fighters hold back
The fighters that guard a carrier group or an airfield are now kept within 25 nm (carrier) or 15 nm (base) of their station, so they no longer chase enemy fighters out of the reach of their own ships' and SAMs' cover. A fighter flight that breaks off a fight because it lost a jet now commits on nothing for five minutes, for both sides, so a hurt pair no longer goes straight for the strikers. Your own flight is unchanged.

## v0.41.592, cover fighters no longer park inside a live SAM ring
When every point within 20 nm behind a package was covered by an enemy SAM ring, the escort and the TARCAP kept their old station, inside the ring, and the SAM shot them down. They now stand on the first clear point further back, up to 60 nm behind the package. Packages whose cover already found a clear point are unchanged.

## v0.41.591, the unit limit can go up to 750
The "units max" box in Settings > Mission Build now goes up to 750 (it stopped at 400); the default stays 250. A regular merged mission holds roughly 500 to 750 units, so at the top of the range packages and ground sites are no longer left out for size. The groups that sleep until they wake (the Dormant Sites setting) still do not count against the limit. In tests on a dedicated server, missions of 490 to 590 units ran at real-time speed using 0.4 to 0.8 CPU cores; DCS in single player was not measured, so raise it step by step.

## v0.41.590, one unit limit: the fixed 500 ceiling is gone
A mission's size is now limited only by the Mission Build setting "units max". The separate hidden ceiling of 500 units (a file you could edit, `limits.json`) never applied at the default, because the setting was always lower, and it is removed. Nothing changes at the default limit of 250.

## v0.41.589, fighters back off a little earlier from SAM rings and stop switching
An AI fighter that is chasing an enemy now breaks off 5 nm before the other side's SAM rings and only starts a chase when it is 8 nm outside them, so it no longer flips between attacking and backing off at the ring edge. After breaking off from a pair because it ran toward the rings, went out of reach or lost a jet, it leaves that pair alone for two minutes (five after a loss), and a flight that loses a jet breaks off at once. Your own flight is unchanged.

## v0.41.588, fighters of both sides commit on enemy fighters, and stay out of their SAM cover
Every AI air-to-air flight now goes after an enemy fighter that comes within its reach (blue: TARCAPs, escorts, sweeps, BARCAPs, HAVCAPs, alert pairs and raid interceptors; red: patrols, alert pairs, reliefs and standbys) while an AWACS is up, or its own radar has it (red also counts its early-warning radars). A flight never flies into the other side's SAM rings: it can shoot at a jet under SAM cover from outside it and breaks off when it would enter, runs out of reach, or its time on station ends. At most two flights go for one enemy pair, and a tanker or AWACS guard stays near what it guards. Red's raid escorts and sweeps are unchanged. Your own flight is unchanged.

## v0.41.587, cover fighters commit on red fighters
AI TARCAPs, escorts that hold a station and sweeps now go after a red fighter as soon as it comes within their reach (40 nm for the F-15C) while an AWACS is up or their own radar has it, the way red's alert fighters are sent at you. They break off when the red jet flies back under its own SAM cover, runs well out of reach, or when their time on station ends, then fly their route again. Red fighters sitting under their SAMs are left alone. Your own flight is unchanged.

## v0.41.586, cover fighters reach further, fly higher and carry the AIM-120C
AI TARCAPs, station escorts and sweeps may now attack from much further out (40 nm for the F-15C, 45 for the F-14, 30 for the F-16 and F/A-18, still kept clear of SAM rings): in testing red fired its first missile from outside the blue fighters' fight area in 11 of 12 engagements, so they were never allowed to attack first. F-15C and F-14 cover flights fly their station at 33,000 ft and a faster 460 / 440 kt, and the F-15C's air-to-air kit carries the AIM-120C instead of the AIM-120B. A TARCAP, escort or sweep you fly in an F-15C or F-14 gets the new altitude, speed and kit too.

## v0.41.585, cover fighters fight on the way in and shoot first
AI TARCAPs, escorts that hold a station and sweeps now also fight what comes within their reach along their route from the push point to their station, not only round the package, and they fire at maximum range from the start instead of holding their shots until the station. In testing, Su-27s shot an F-15C TARCAP down from just outside its fight circle and it never fired back. Your own flight is unchanged.

## v0.41.584, TARCAP race-track shortened
A TARCAP's race-track is now 5 nm long instead of 15, so it stays close to its station: in testing the long loop took it about 36 km away for 9 minutes a lap, through most of the strike. Escorts, sweeps and the guard patrols keep their legs. A TARCAP you fly gets the shorter CAP2 too.

## v0.41.583, SEAD flights stay out of the S-300 they attack; cover on every attack axis
An AI SEAD flight sent against an SA-10 now fires from 40 nm instead of 35, outside the reach where the S-300 opened fire in testing, and it no longer flies toward a second SA-10 its HARMs cannot reach from there (it used to cross the first one to get to it). In a package whose JSOW flight comes in on its own axis, the TARCAP now covers the most exposed axis and the escort the other, instead of both guarding the HARM shooters. Your own SEAD route is unchanged; a TARCAP or escort you fly moves with the new station.

## v0.41.582, no cut-off blue company inside red's lines
New campaigns no longer start with a small blue force inside the first sector red holds. It showed up on the front map as a detached company beside a red column, 20 km past the line, and it would not have survived there. Red's first sector now starts fully red; saved campaigns keep what they have.

## v0.41.581, a jettisoned bomb is not a runway hit
A bomb an AI striker dumps far from its target (more than 20 km) is no longer followed for the runway-hit count, so it cannot help cut a field. Real releases count as before.

## v0.41.580, no "Bombs away" for a jettison
An AI striker that dumps its bombs far from its target (jumped by red on its run) no longer calls "Bombs away": the call needs the release to be within 20 km of the flight's target point. The state file's shot log now records how far from the target each bomb left.

## v0.41.579, two text fixes
A saved campaign planned before v0.41.435 shows its runway strike as "OCA: Runway Strike, <field>" in the briefing, kneeboard, debrief and history, not "Crater the runway at <field>". A great sortie's closing line no longer claims the enemy will feel it "for days" ("That one will hurt them.").

## v0.41.578, strikers wait for the SAM sites that cover their target
A strike or CAS package with its own SEAD flight now holds its AI strikers outside until the radars of the SAM sites covering the target are down, not just the target's own (an airfield or a depot has no radars, so the strikers used to go in at once). The hold, its time limit and the turn-back when the SEAD is lost are as before. Your own flight and your routes are unchanged.

## v0.41.577, a runway needs four bomb hits to be cut
A runway strike now closes the field only when 4 of its bombs land on the runway (it was 1). Fewer hits are damage the repair crews fix overnight, and the debrief says how many were needed. A two-jet flight of Vipers or Tomcats carries exactly 4 GBUs, so it has to land every one.

## v0.41.576, the Air Defense tab lists each side's sites on its own
The Overview's Air Defense tab now has a "Coalition Sites" table and a table for red's sites, the same columns and widths as on the Force Index tab, instead of one mixed list.

## v0.41.575, Lutorin Works: two rebuild teams
Red now has two teams rebuilding Lutorin Works at Level 2 and Level 3: two destroyed plants are mended at the same time (about a month each), and a third waits for a team to finish. Winning by destroying every plant at once is harder. Saved campaigns keep the days their one team had left.

## v0.41.574, Tactical Edge is switched off
The Tactical Edge (your sorties raising the odds of the AI's background jobs) and red's idle surge are off for every campaign, saved ones too, and hidden: no Tactical Edge tab on the Overview, no switches in New Campaign or Settings. The war runs on its own; skipping turns no longer makes red press harder, and flying no longer builds an edge.

## v0.41.573, an opened save shows its new SAM sites at once
A saved campaign that was missing a blue air-defence site (Hatay's Patriot in a Syria save, v0.41.572) now gets it the moment you open it, a finished war or a day already begun included, and a state note names what was added. Before, it appeared only when the next day was planned.

## v0.41.572, Hatay gets its Patriot
Syria's Hatay, red's objective and 57 nm from Incirlik, is a recovery field, and recovery fields had HAWK and AAA only. It now has a Patriot battery too, in new campaigns and in saved Syria campaigns (the site appears when you load). Red's raids bend round its 40 nm ring and its SEAD packages can target it. The Caucasus recovery field is unchanged.

## v0.41.571, Syria's bombers move from Tiyas to Bassel Al-Assad
DCS has no stand at Tiyas that fits a Tu-22M3, so the wing's second half only ever existed on paper and its raiders started from the runway. In new Syria campaigns the Tu-22M3 wing is based at Damascus and Bassel Al-Assad, and a field never holds more bombers than it has stands for: at Level 3, 14 Tu-22M3 at Damascus and 6 at Bassel Al-Assad, 6 Su-27 escorts at each. Tiyas stays an ordinary red field with its SA-5. Saved Syria campaigns keep the wings they have; the Caucasus is unchanged.

## v0.41.570, a detour takes the side away from red's fighters
When going round a SAM ring to the left or to the right is within 10 % of the same length, the route now takes the side farther from red's nearest patrol station or fighter field (the transit legs, the legs to a station and after it, a package's shared push-to-IP detour, yours included). Routes without that choice are unchanged.

## v0.41.569, a flight that would not fit its fuel tries going under the ring
Before a flight is left out for fuel (v0.41.568), its detour round a SAM ring can become a low leg straight under the ring where the ring cannot reach that low: an SA-5 (floor 1,000 ft) or SA-2 (1,500 ft) is passed 500 ft under its floor, a radar SAM whose halved low reach stays off the leg at 300 ft, never through a short-range site's ring, with a descent and a climb 20 nm either side and each low nm counted 1.5 times against the fuel. In the test runs no flight needed it yet.

## v0.41.568, a job out of safe reach is not offered
The planner now judges whether a target is in reach by the length of the safe route round the live SAM rings (to the IP or launch point, the attack leg after it goes in as before), not by the straight line, so a job that no flight can reach without too long a detour is not offered. In 24-turn test runs that changed 11 of 4,785 squadron-target pairs on Syria and 2 of 5,759 on the Caucasus. A built flight whose route (turn points, the way home and its time on station included) is longer than 2.4 times its jet's combat radius (1.5 times that with a tanker) first drops the margin round the rings, then a TARCAP or sweep holds 5 minutes instead of 15, then it is left out of the mission; a flight never goes straight through the rings, and your own flight always flies.

## v0.41.567, your own route goes round the SAM rings too
Your route now gets the same turn points as an AI flight in your seat: where a leg to the marshal, to the IP or station, or home would cut a live SAM ring, the card lists extra waypoints named AVD (the notes line says how many nm and minutes they add), your egress point and a scramble CAP's race-track are moved out of the rings, and a strike or SEAD IP that sat inside the target's rings moves out along the run-in to the first point clear of them (target unchanged). The plain F-14B holds three waypoints, so its AVD points are listed on page 2 as "ROUTE POINTS (enter by hand)". The attack legs themselves are unchanged.

## v0.41.566, AI egress points and CAP stations out of SAM rings; one detour for a package
An AI flight's egress point (strike, SEAD, escort) no longer sits inside a live SAM ring: it moves to the nearest point outside the rings, at most 40 nm. A scramble, raid or fleet CAP whose race-track has an end inside a ring moves that end out (the far end first, else the pair walked toward what it guards); a defended point inside a ring keeps its station. A sweep station is never inside a ring the routes keep out of. The strikers of a package share one detour from the push to the IP, each copy shifted by its lane. Your own flight is unchanged.

## v0.41.565, AI flights go round every live SAM ring on the way out, to their station and home
An AI flight's route (base to marshal to push, push to its IP or station, the way home) now bends round every live SAM ring, including the ring of the site its own package attacks and the rings a fighter used to ignore near its target; a TARCAP, escort or sweep has no ring of its own. A flight that starts or ends inside a ring (a base near the front, an IP inside the target's ring) takes the ring by its nearest edge when that cuts the time inside it. The map and the briefing now draw and quote the same ring the routes keep out of (SA-10 35 nm, SA-5 71, SA-2 26, SA-11 20, SA-6 16, SA-3 15). Your own flight's route is unchanged.

## v0.41.564, kneeboard: when to leave your CAP station; no more "You set standoff"
The CAP1 row of your kneeboard now says "leave hh:mm:ss": when your flight leaves its TARCAP, escort or sweep station, the same rule an AI flight in your seat follows (your time on station, extended to the last striker of your package and of the packages near it). The SEAD target line reads "SEAD site" and no longer says "You set standoff". Card text only: no route, task or time changes.

## v0.41.563, TARCAP and escort race-tracks point at the threat
A TARCAP or station escort now flies its race-track along red's line: CAP2 lies behind the station, away from red, so the cold leg runs back and the hot leg points at red, instead of both legs flying the beam across red's approach. Where that point is not clear of the SAM rings (after halving the leg to 5 nm) or red has no approach, CAP2 stays across the line as before. In the plain F-14B the DP point moves with CAP2. Not flown.

## v0.41.562, TARCAPs and station escorts hold on red's line into the package
In a strike, DEAD or CAS package a TARCAP or station escort now holds on red's straight line into the package, just behind the protect point nearest red, facing the threat, so it can shoot past the strikers instead of sitting beside or behind them. It stays outside every SAM ring and at most 20 nm behind that point (the F-14 a little further); where nothing is clear within that, it keeps its old station. In the plain F-14B and the other fighters the CAP1 and CAP2 points move with it. Not flown.

## v0.41.561, TARCAPs and station escorts are on station two minutes before the first striker reaches its IP
A TARCAP or station escort now pushes so that it reaches its station two minutes before the first ground-attack flight of its package reaches its first protect point (IP, HARM, JSOW or release point, or target), instead of two minutes ahead of the strikers' push whatever the distances. Before, a TARCAP reached its station about 37 s before the TOT and after it in 3 builds of 10. The cover is never pushed later than before, and at most 15 minutes earlier. An escort that flies with its strikers is unchanged.

## v0.41.560, AI routes go round SAM rings with as many turn points as they need
An AI strike, SEAD or CAS route, a raid scramble's way out, a support CAP's way home and the red raids' lanes now follow the shortest path round the SAM rings they must avoid, with as many turn points as it takes, instead of one point per ring (the two new legs often still cut the ring). A gap between two rings narrower than 4 nm counts as closed. A ring that holds a leg's start or end point no longer bends that leg.

## v0.41.559, F-14B: a station fighter's CAP1 is waypoint 3, CAP2 is DP, ST is the package target
In the plain F-14B a fighter job with a station (TARCAP, sweep, fleet-defence CAP, escort) now has CAP1 as waypoint 3 and CAP2 as the DP navigation point, which shows on the TID but cannot be selected. An escort whose route has an egress keeps waypoint 3 for the EGR and gets CAP1 as the IP point, flown before it. A TARCAP or escort of a strike, DEAD or CAS package also gets ST at the package's ground target, listed just above HA on the card. A BARCAP is unchanged (CAP1 and CAP2 are waypoints 1 and 2). The midway DP of v0.41.558 is gone. Strike jobs and fighters flying a strike-shaped route are unchanged. Not flown.

## v0.41.558, F-14B: a point is saved once, DP sits midway between CAP1 and CAP2
In the plain F-14B a point that is already waypoint 1, 2 or 3 is no longer written a second time as the IP or ST navigation target point (a BARCAP's CAP1 and CAP2 were both). When the player's route has both CAP1 and CAP2 the jet also gets a DP navigation target point midway between them, which shows on the TID, and the kneeboard lists it just above HA. The pilot still flies to the waypoints, IP and ST; DP and HA are markers. Not flown.

## v0.41.557, tools/release.py: one command to release main
`tools/release.py` releases main without hand-typed git: it checks the tree is clean, checks out main and pulls it (fast-forward only, main must equal origin/main), reads `__version__`, stops if the tag `vX.Y.Z` already exists here or on origin, stops if `docs/CHANGES.md` has no `## vX.Y.Z` entry, runs `python -m compileall -q sqe tools` and the full smoke test (it must print SMOKE TEST PASSED), then asks for `y` and tags that exact commit and pushes the tag, which starts the release build. Any problem stops it before the tag. `--dry-run` runs every check and the smoke test but does not tag or push. It never merges or pushes a branch. No game code changed. Not flown (a tool).

## v0.41.556, B3: red's raid kits follow the target
A Su-24M raid on a runway now carries four BetAB-500ShP (rocket-boosted concrete-piercing bombs, pylons 2, 3, 6, 7, the other pylons empty), on troops or a garrison four RBK-500U (126 OAB-2.5RT each), on a supply site the FAB kit as before. The planned KAB-500S for supply sites (a Lutorin pull-forward) is NOT carried: the pinned pydcs lists it on the Su-30 and Su-34 only, so `loadouts.STRIKE_KITS` finds no Su-24M pylon for it and the FAB kit stays; it switches on by itself if pydcs ever lists it. Syria's Su-17M4 carries four BetAB-500ShP on a runway, four RBK-500 (PTAB-1M) on troops, four FAB-500 on supply sites. `enemy_strike_loadout(cls, kind)` takes the target kind from the raid spawner and from red's front-line strike (troops). Kh-59M raids, the Su-25's kit and the Tu-22M3 (Kh-22 on the carrier raid, OFAB racks on a land strike; DCS cannot fire the Kh-22 at land) are unchanged. CAMPAIGN.md and GUIDE.md say what red carries. Not flown in DCS.

## v0.41.555, B2: red SEAD fires two missiles from two ranges, Level 3 packages are 8 jets
Red's SEAD raid packages now alternate: the first, and every second one, is a Kh-58U package that fires from 65 nm (`raid_spawns.ARM58_LAUNCH_NM`; the Kh-58U reaches 120 km from 10,000 m); the others are Kh-31P packages at 50 nm as before. Their launch times are set from the missile flight (Kh-58U Mach 3.6, Kh-31P about 1,000 m/s) so that every package's missiles reach the site together (within the 4 s between two groups). Same Attack Group task and the same air-defence-zone fallback. Level 3 SEAD packages are 8 jets (it was 6): a HAWK is 16 jets in two packages, and a full Patriot is 16 jets in two packages too, because a raid never flies more than 16 jets (`POOL_MAX_RAIDERS`). Syria's Su-17M4 flies SEAD packages (always Kh-58U on pylons 3 and 6); the Caucasus has none, so its SEAD is the Su-24M's. A Su-24M Kh-58U is on pylons 2 and 7 like the Kh-31P. The briefing line of a SEAD raid names the missiles and the ranges. The background war counts a Kh-58U package like a Kh-31P one. Human-flown routes are unchanged (checked on three campaigns). Not flown in DCS: whether the AI fires the Kh-58U at 65 nm, and the Su-17M4's Kh-58U.

## v0.41.554, B1: Syria's bomber wing is 20 over two fields, a closed bomber field is back in two turns
The Syria Level 3 Tu-22M3 wing is 20 (it was 16), split 10 and 10 between Damascus and Tiyas, with 12 escorts split 6 and 6; the Syria `max_raid` override is gone, so the carrier raid fields the default 16. The carrier raid and the Tu-22M3 land strike draw from both fields and skip one that is cut or destroyed. Any field holding a Tu-22M3 squadron (Mozdok too) now reopens two turns after a crater instead of six; every other field keeps six. The Syria Level 3 land strike is 4 Tu-22M3 (the Caucasus stays 2 + 2). New pack keys `bomber_bases` and `land_tu` (see THEATRES.md). Tiyas parks no Tu-22M3 in DCS, so it holds its half on the wing roster only; only Damascus parks bombers. Side effect: Syria's Damascus and Tiyas Tu-22M3 and escort squadrons are now part of each field's own wing (new squadron ids and names), and the wing's replacement timer is shared with the roster squadrons there. The Caucasus campaign state is identical on the same seed apart from the repair time (checked on five seeds).

## v0.41.553, S132: smaller waiting window, the dormant-sites log is for debugging only
The waiting window no longer shows the "This Sortie" table of friendly and enemy aircraft and ground units (the package objectives list shows how the sortie goes). The window is about 200 pixels shorter: the objectives table is five rows tall and scrolls when a mission has more. The wake and sleep lines and the 10-second tick that Dormant Ground Sites wrote to dcs.log are now written only when the environment variable `SQE_DEBUG` is set to `1` before SQE starts (a performance run); a normal install writes nothing.

## v0.41.552, S103f: the F-14B points are the ones Jester can select
The plain F-14B no longer gets a DP point, which Jester cannot select. WP 1 is the marshal point, 2 the push and 3 the egress when the route has one. A fighter's station (CAP1) is the IP and the other end of its racetrack (CAP2) is ST; a strike keeps IP and ST on the target. A BARCAP has CAP1 and CAP2 as waypoints 1 and 2. HA (the hostile area) stays.

## v0.41.551, S103e: the F-14B card reads in the order you fly it
In the plain F-14B, waypoint 1 is now always the marshal point and 2 the push; waypoint 3 is the IP of a strike or the station of a fighter job. A fighter's station is also the IP point, CAP2 is DP, the strike's target is ST and its egress is DP, and HA is the hostile area (the nearest SAM site). The kneeboard lists them in flight order and no longer shows the climb-out point.

## v0.41.550, S139b: Settings and the Missions list say what merging does now
The Merge Radius setting is now the Target Area Radius (the area round your target where supply sites and the ground war are built, earlier strikes show as ruins and packages are listed together); old settings files keep their value. Package Merging reads "On (Nearest First, Up to the Unit Limit)", Later Packages goes up to 240 minutes (one whole turn), and the hints and the Missions list notes say that every package in the time window flies with you as far as the unit limit allows, furthest dropped first. The list no longer stops at six packages.

## v0.41.549, S139a: a mission takes every package in the time window, nearest first, up to the unit limit
When you fly, the mission now folds in every package that starts inside the time windows (Settings: Earlier / Later Packages), wherever its target is, nearest to your target first, instead of only those inside the merge radius and at most six. If the mission is over the unit limit the furthest packages are left out first; your own package and the ground war round your target get the unit budget before them (a Fighter Sweep stays while a package it covers stays). Small maps still build in one pass; a crowded one builds up to three times, which takes longer.

## v0.41.548, S138b: an AI runway strike drops in one pass
AI runway strikers (and the AI wingmen of your runway strike) now put all their bombs on one aim point at the middle of the field and leave, instead of coming round for a second run over it. A live run lost all four jets on that second pass.

## v0.41.547, S138a: the escort of a strike flies with the strikers
The AI escort of a plain strike or CAS package now pushes with the strikers and flies alongside them (DCS Escort task, at the strikers' speed) instead of holding a race-track short of the target. It fights what comes within 15 to 25 nm of the strikers until their egress point, then goes home fighting what comes at it. Packages with a stand-off (JSOW / SLAM) flight keep the station escort. `ESCORT_FOLLOWS` in `mission_builder.py` turns it off.

## v0.41.546, S137: the fighters guarding a strike fight anything that comes at the strikers
The TARCAP and the escort of a strike or CAS package now centre their engage circle on what they protect (the strikers' run-in point, the target and the turn after it), at the fighter's full reach, so they go after any fighter that comes at the strikers, over the target too, and still never leave the package's area. Before, the circle was centred on the strikers' run-in and the fighters' station and could miss the fight over the target.

## v0.41.545, S136: a Tor-covered strike goes with a 4-jet SEAD escort
A strike with plain bombs (GBUs, not a stand-off weapon) whose target sits under a live fixed Tor now flies with a four-jet SEAD escort, eight HARMs to wear the Tor down, or a pair when only two SEAD jets are free; with none free the strike waits for another day. The escort aims its HARMs at the Tor. Stand-off jobs (EWR strikes, SLAM-ER strikes, the F-15E's JSOW-C runway crater) and Levels 1 and 2 (no Tors) are unchanged.

## v0.41.544, S135: stand-off weapons aim at the EWR truck itself
The JSOWs of an EWR strike are now all aimed at the radar vehicle's exact position instead of a random point within 100 m of it, so the weapons' bomblets land on the one truck (a run showed a hit EWR that survived).

## v0.41.543, S134: strike flights keep their run-in when a SAM fires
Strike flights that carry a jammer (the AI's, and your AI wingmen) now stay on the run-in when a SAM launches at them, from the push point to the egress point: they use their jammer and countermeasures but no longer break away, which had made a runway strike turn back 6 km short of its target without dropping. The jets can now take SAM hits they used to dodge. Their bomb tasks are also pinned to the route altitude.

## v0.41.542, S133: a wider After-Action Report with bulleted lines
The After-Action Report is wide enough that its result lines no longer wrap, and each line under a package is a bullet, so a line that does wrap stays under its own bullet.

## v0.41.541, S132: Overview tables tidied, "Suppressed", Lutorin Works named as the company
The Overview tables have a little more room in their cells, and the site tables on the Force Index and Air Defense tabs share their column widths so they line up. A site whose radars are down now says "Suppressed", not "Blinded". The Tactical Edge table lost its empty third column. Lutorin Works is called by its name everywhere (the victory line, the docs, this file), not "the works".

## v0.41.540, S131: Lutorin Works in the Force Index, tables with grids and bars
The five Lutorin Works now count as supply sites in red's Force Index, and red's supply at Syria Levels 2 and 3 is 25 sites in all (12 fixed sites, 8 road sites, the 5 Lutorin Works plants; it was 32 without them), so each strike on a supply site moves the Force Index more. Lutorin Works is still mended only by its own rebuild team. At Level 2 it is no longer hardened (a strike does what it does to a depot, as at Level 3). The plants are named "Lutorin Works" in Title Case, read "Operational" instead of "in production", and are pinned at the top of the Force Index tab (their own section, "4 of 5 Operational") and of the red assets list (type Depot). The Overview's Force Index and Air Defense tabs now show gridded tables with centred headers, health bars with the figure in the middle instead of coloured cells, and a short State word only when something is wrong (Struck, Repairing, Destroyed, Lost, Blinded); the Force Index sites are split into Coalition and Syrian-Russian Forces. The tab and task wording read "Air Defense" and "fleet defense". Campaigns saved earlier keep their old Force Index count.

## v0.41.539, S130: no neutral airfields on the Syria map
Every other airfield and helipad on the Syria map now takes a side from the 2001 politics: Cyprus, Turkey, Jordan and Israel are friendly; Syria, Lebanon and Iraq's H3 are enemy. A red jet can no longer land on a neutral Cyprus field next to an F-16.

## v0.41.538, S129: page and window headings in Title Case
The War Log and Sortie History pages, the Overview cards and the debrief and after-action windows now use Title Case headings. War-log entries are stamped "[Day 1, 12:00]" like the header (older saves are converted on load).

## v0.41.537, S128: Title Case headers and tabs, "Syrian-Russian Forces", names with "Al"
Table headers and tab titles throughout the app read in Title Case, and the Syrian side reads "Syrian-Russian Forces" everywhere, the odds line says "Forces'" correctly, and airfield names with a spaced "Al" (Al Qusayr, Wujah Al Hajar) keep their capital in asset names. Only the hyphen form reads "al-Duhur". Campaigns saved earlier keep names that were cut short before (e.g. "Near al").

## v0.41.535, S125: no "missile defeated" call
SQE's jammer still defeats radar missiles, but the AI flight no longer announces "missile defeated": a pilot cannot tell whether the jammer or the evasion beat the missile.

## v0.41.534, S127: asset names read in Title Case
Enemy and friendly asset names (Forces tables, war log, briefings) now read in Title Case, old saves included ("Tiyas SA-10 Site Garrison", "Supply Dump Near Abu al-Duhur"), the Forces table shows the type "EWR" and the depth labels read "T3 Central Syria". A supply dump named for Abu al-Duhur no longer loses "-Duhur".

## v0.41.531, S121: the escort of a SEAD or JSOW package covers the SEAD flights
The F-15 / F-16 escort of a package with SEAD or JSOW flights now stands behind the shooters closest to red's fighters (usually the SEAD flights) instead of behind the JSOW flight, which could be 40 km away. A red fighter pair that comes for the SEAD flights now meets the escort.

## v0.41.529, S120: the carrier no longer wanders so far from the front
The carrier's station was drawn from a band that ran round the whole front, so on some Syria campaigns it started 200 nm from the coast, north-west of Cyprus. The pick now stays within 80 km of the best spot and no more than 30 nm beyond the standoff from the nearest red airfield.

## v0.41.528, S119: the Caucasus gets a three-day grace before the first carrier raid
Red now stages no Tu-22M3 carrier raid in the first three days of a Caucasus campaign: the carrier has just arrived and red has to find it first. Syria keeps its week.

## v0.41.527, S118: a surprise opening on Syria, and the fleet sails out a little less far
On Syria red stages no carrier raid in the first week: blue opens the war by surprise, so there is no raid warning and the carrier sits on its station until day 8 at the earliest. When a raid is staged the fleet now sails out to 215 nm from the red airfields, not 230, and the warning banner no longer claims more than that.

## v0.41.526, S115 + S116: the carrier moves about, sails out of the raid's reach, and the bomber base is guarded
The carrier no longer sits on one fixed spot: every three days it takes a new station from a seeded pick among the spots near the best one. When a Tu-22M3 raid is staged (the day before launch) blue gets an intelligence pickup, a red banner above every page of the app plus a war-log line, and the fleet sails out to 230 nm from every red airfield (at most 250 km a day), so the raid must come out over water; it comes back to its station afterwards. No special restriction on the fleet's aircraft: the distance alone keeps them off inland targets. New pack keys `carrier_band_km` and `carrier_evade_nm`. Idle autoskip balance, Tactical Edge off: Caucasus L3 55% blue (20 runs), Syria L3 45% (24 runs). S116: on the staging day the bomber field flies no ordinary patrol and fighters from other fields cover it by day and night (2 pairs a turn at L3, 1 at L2; banner pill "Bomber base guarded"); a staged raid is called off when its bomber field is cut or destroyed before launch (banner, war-log line, fleet sails back). Caucasus L3 40% blue over 40 runs with the guard (50% on the same seeds without it, within the noise), Syria L3 54% over 24. The raid redesign (a scout, degrade rather than cancel, weather-dependent satellite) is not in this version.

## v0.41.525, S114: Syria's carrier sits closer, and the raid's line is looser
The carrier on Syria now keeps 130 nm from every red airfield, not 160, and starts south of Cyprus, not in the channel north of it. The Hornets can now reach the Lutorin Works plants at Palmyra without relying on a tanker (Palmyra was about 285 nm away, now about 235; the Latakia coast about 145). The Tu-22M3 raid still comes along the line from the carrier through Damascus, but scattered 12 degrees either side, not 4. Everything else is unchanged.

## v0.41.524, S113: Level 2 red has as many jets as Level 3, in the same big squadrons
Red's Level 2 air force is now as large as Level 3's on both maps, with Level 2's older, weaker types kept (Syria 238 jets, was 202; Caucasus about 241 with the Mozdok bombers, was 186; the same jets at each field as Level 3) and its squadrons are up to 14 jets, as at Level 3, not 12. Idle runs end the same way, but every flight meets more red fighters. The campaign guide's jet counts, field fill and squadron-size lines are updated.

## v0.41.523, S112: Caucasus Level 3 red reinforces harder
On the Caucasus at Level 3, red's daily ground reinforcement (`red_reinf`) is 24, not 7, a theatre `level_overrides` entry. Idle autoskips with Tactical Edge off used to be a blue win every time (20 of 20, about two months); with this the front can be pushed back and the outcome is roughly even. Syria and the other levels are unchanged. The Level 2 and Level 3 backgrounds get a line about Russia's fresh troops coming up the coast road.

## v0.41.522, S111: Lutorin Works, a way to win Syria that is not a conquest
Syria Levels 2 and 3 now have five special targets, Lutorin Works (two near Palmyra, two in the Homs gap, one at Latakia): the plants that make the wares that keep Syria's old Soviet arsenals alive and that back its claim on Hatay. Strikes on them come ahead of the ordinary supply strikes and go out as stand-off strikes (SLAM-ER Hornets, no SEAD gate), they are rebuilt one at a time and very slowly (about a month at both levels; at Level 2 the plants are hardened, so a series of strikes is needed), and the more of them stand the harder red pushes on the front. Destroying all of them wins the war (Hatay falling still loses it); the Overview has a line for them and the campaign guide and `docs/THEATRES.md` (new pack key `works`) cover it. Syria's Levels 2 and 3 also start with 20 red road supply sites, not 30 (a theatre `level_overrides` entry).

## v0.41.521, S110: four launch waves a turn, one an hour
A turn's packages now launch in four waves an hour apart (at the turn's start and 60, 120 and 180 minutes later), not two waves two hours apart, so the start times on the Missions tab are spread over the turn's four hours. Jets that finish their refit during the turn can fly in the wave that follows. The standing patrols follow it: the relief of a base or carrier BARCAP pair goes up in the first wave that opens as the first pair leaves (a long-legged pair is relieved in the third wave, a short-legged one in the second), and an AWACS or tanker guard flies in the last wave that opens before the asset arrives. The number of packages and sorties a day is about the same (a few percent more).

## v0.41.520, Syria is June 2001
The Syria campaign now starts on 12 June 2001 (it was 2000), so the JDAM, JSOW and SLAM-ER the Air Force and Navy jets carry there are in the right year. The guide and the map notes say 2001.

## v0.41.519, the campaign guide covers Syria
`docs/CAMPAIGN.md` has a new Syria 2000 section (the war, the three levels, blue's squadrons, the opening F-117A strike, winning and losing, the SA-5s) and a section on the F-117A night squadron. The rest of the guide was checked against the code for both maps and corrected: blue's 18 squadrons and 284 jets, how many jobs a turn plans, the package shapes, the Tu-22M3 raid rhythm, refit and replacement times, the start hour and night turns, Tactical Edge.

## v0.41.518, the Syria briefing matches the opening strike
The Level 2 and Level 3 briefings now say the Nighthawks also took out the deep early-warning radars (Level 3: and some SA-10 sites), as the war log does.

## v0.41.517, the opening headline names the other targets
The war-log line for the midnight strike now says the Nighthawks also hit some SA-10 sites and early-warning radars (only the kinds that were hit, no counts); the lines below it still name every site.

## v0.41.516, the Nighthawks that opened the war are on their way home
In Syria the whole F-117A squadron flies the midnight strike, six pairs: the SA-5 batteries, then the deepest SA-10 sites and early-warning radars. The jets start the war returning to Incirlik (the Overview shows them), land about 00:40 to 00:50, and refit 16 hours: none of them is ready for the first night. The war log names every site that was hit.

## v0.41.515, the Nighthawks fly through SAM belts
The F-117A no longer stops at a SAM belt in front of its target: a stealth jet flies through one. It still only goes where no red air can reach, so in Syria it now hits radars, SAM sites and runways on most nights instead of almost never.

## v0.41.514, the Nighthawks join the Syria campaign
Syria now has its F-117A squadron: 8th FS 'Black Sheep', 12 jets at Incirlik, listed with the Coalition squadrons. It flies the night strikes on red's radars, SAM sites and runways that the Syria briefing already promised.

## v0.41.513, the Overview shows the right operation name
The Overview's operation title now follows the campaign's theatre (Operation LEVANT HORIZON in Syria); it used to show the Caucasus's Operation IRON TIDE until the app was restarted.

## v0.41.512, the Damascus raid can field 12 bombers
Syria Level 3's escort wing at Damascus is 12 Su-27 (was 8), so the land strikes no longer leave too few escorts for a full 12-bomber raid.

## v0.41.511, Auto-Skip: a rule instead of a box
The Crew Rest frame is gone: a thin line above Crew Rest marks it and its hours field as their own group, and all the tick boxes start at the same left edge.

## v0.41.510, Auto-Skip tick boxes line up
The three Auto-Skip tick boxes now share one left edge, with Crew Rest and its hours still framed together.

## v0.41.509, percentages are back on the Overview
The Overview panes show figures again: the Force Index and Air Defense tiles and tables, the sites' health, the Tactical Edge per job kind and the Overview text lines. Debriefs, briefings, the war log and job titles keep the words.

## v0.41.508, Syria raids come out of the sea; a Crew Rest box; weather lists sorted
Syria's carrier now keeps 160 nm from red's fields (it sits north of Cyprus) and the Tu-22M3 raid arrives along the line from the carrier through Damascus, so the bombers have to launch over the sea and the interceptors get a lane clear of the SAM belt. The Auto-Skip card frames Crew Rest and its hours together. The weather lists (New Campaign and Settings) now read Procedural first, then Clear to Storm. The carrier search of a theatre with a map box stays inside it.

## v0.41.507, the Nighthawks never fly the same thing twice
An F-117A sortie now comes in on its own approach bearing (25 to 80 degrees off the straight line, drawn fresh each night, never through a SAM ring the plain route avoids), and the same target is not struck again for a week.

## v0.41.506, the Nighthawks strike runways
The F-117A squadron now also cuts red runways at night: on the first turn of the night, a red airfield with ready jets that no other red patrol or alert pair can reach is hit with GBU-27s, and its runway is closed like any other crater. At most one such strike a night.

## v0.41.505, Syria raids come from Syria; the campaign name follows the theatre
The Tu-22M3 carrier raid in Syria now arrives along the real line from Damascus over the Syrian coast (the interceptors and the SEAD prep plan around the SAM belt), and the full raid is 12 of the 16 bombers so a safe raid can happen. The New Campaign window proposes the theatre's own name (Iron Tide, Levant Horizon) until you type one.

## v0.41.504, the F-117A Nighthawk
Blue gets a small squadron of F-117A stealth fighter-bombers in the Caucasus (12 jets at Kutaisi). They are flown by the AI only, and only at night: a pair or a four-ship goes alone against a red early-warning radar or SAM site that no red fighter patrol or alert pair is close enough to reach, and drops laser-guided GBU-27s. They are the hardest airframe to keep: a 16-hour turnaround, and a lost one is replaced only after four days. The Syria 2000 pack does not have the squadron yet. Campaigns without it are unchanged.

## v0.41.503, the Syria bomber raids come from Damascus
At Level 3 in Syria the Tu-22M3 carrier raid is a setpiece out of Damascus: the fleet-defence briefing names the field, and the raid arrives out of the open sea south-west of the task force instead of over the Syrian coast. The land strikes fly from Damascus too. A theatre pack can now set the raid's bearing and the edge of its map. The Caucasus raid is unchanged.

## v0.41.502, Syria 2000: a second theatre
The New Campaign window now offers Syria (2000) next to the Caucasus: Operation LEVANT HORIZON. A US-led coalition flies from Incirlik, Akrotiri, Larnaca, Muwaffaq Salti and the carrier USS Dwight D. Eisenhower to hold the Hatay frontier against Syria; the war is fought along the coast road from Hatay to Bassel Al-Assad, Rene Mouawad and Shayrat. Level 1 (the Northern Coastal Command) is a short push to take Bassel Al-Assad; at Levels 2 and 3 (Syria, then Syria and its Russian backers with Tu-22M3s from Damascus) the war is won by breaking the enemy's supply. The campaign starts at midnight, with the F-117A strike on the SA-5 batteries already done, and flies the 2000 equipment by default (A-10A, F-14B, Link 16 off). The Caucasus is unchanged. A new campaign now starts in the theatre's own year.

## v0.41.501, a theatre can be won by the enemy's supply collapsing
A theatre pack can name a level that is won when the enemy's Force Index stays at or below a line for a few nights running (the Syria pack: Levels 2 and 3, where nobody marches to a final objective). The Overview shows how close the collapse is (distant, approaching, close, under way). The Caucasus has no such rule and is unchanged.

## v0.41.500, a theatre can start its campaign at another hour
A theatre pack can set the hour Day 1 starts (the Syria pack: midnight). The campaign remembers it, the war clock, the turn labels, the mission times and the night turns follow it, and an older save (or the Caucasus) still starts at 08:00 as before.

## v0.41.499, a scripted opening strike for a theatre
A theatre pack can now open the campaign with a strike that has already happened: every red site of one SAM type (the Syria pack: the SA-5 batteries at Levels 2 and 3) starts destroyed and shows in the war log, then comes back by the normal rebuild rule after about a week, at half strength. The Caucasus has none and is unchanged.

## v0.41.498, red raid types per theatre
Which red aircraft lead the raids on troops and supply sites, and which fly the field raids and the SEAD and stand-off raids, now comes from the theatre pack (the Caucasus keeps the Su-25 and the Su-24M). A theatre that names the Su-17M4 for the attack role sends it on the troop and supply raids with its bomb load, and never on a SEAD or stand-off raid it cannot carry. No Caucasus campaign changes.

## v0.41.497, theatre packs can set more of the war themselves
A theatre pack can now name its own red rosters, its bomber wings per level, which red fields form the air-superiority front, how many lost airfields end the campaign, the approach-aid text and ILS runways of its fields, its magnetic variation and fixed extra SAM sites. Every key is optional and its default is what the Caucasus used, so the Caucasus campaigns are unchanged. A red airfield without an air wing no longer breaks the planner.

## v0.41.496, road depots: a cap, no interleaving, and a depot the front cuts off can fall
The road depots (fuel points and supply dumps) of the two sides keep their distance now: none lies more than 100 km from its own side's nearest airfield, no depot of one side lies within 20 km of one of the other, and along a road the two sides' depots no longer alternate (all of one side, then all of the other). A side that cannot fill its quota that way gets fewer depots. When the front moves and re-assigns a road, a depot that would break these rules is destroyed for good instead of changing hands, and the war log says so. Campaigns where blue has no road depots (the Caucasus today) are unchanged.

## v0.41.495, SA-5 and SA-9 sites, and the long-range SAM tier as data
Two new red SAM site kinds are in the data: the SA-5 (S-200, long range: launchers plus its tracking and search radars) and the SA-9 (Strela-1). The SA-5 is planned with the reach XO's probe flights measured (about 66 nm against a high flyer). The planner's "long-range system" rules, which were wired to the SA-10, now read one table, and a theatre pack can name its own long-range systems. No Caucasus campaign changes: the SA-10 rules are as they were.

## v0.41.494, words instead of percentages
The war log, the debrief, the briefing and the Overview no longer print percentages or odds. A job's result reads "objective achieved", "partly achieved" or "not achieved, no effect observed"; a site or defence reads intact, reduced, heavily damaged or destroyed; the Force Index reads good, adequate, strained or critical; the briefing rates the chance of suppressing a site as good, fair or poor. The war itself is unchanged.

## v0.41.493, the A-10C II as an Era Equipment choice
The A-10 row of the New Campaign dialog now offers "A-10C II (late)" next to the A-10A and the A-10C. It flies the same DCS model and the same loadouts as the A-10C for now (the real A-10C II is about 2015 or later, so it is out of era for 2000 and 2006); the default A-10C campaigns are unchanged.

## v0.41.492, red types for Syria: MiG-25PD and Su-17M4
Two new red aircraft types are in the data (kits, combat radius, intercept reach, ECM, doctrine, briefing name, parking class): the MiG-25PD interceptor and the Su-17M4 strike jet, for the Syria 2000 theatre. No Caucasus campaign uses them: nothing changes in play.

## v0.41.491, the F-14B player's three waypoints
The plain F-14B has only three numbered waypoints, so your route in that jet now has the start point, waypoints 1 to 3 and the landing point (the Home Base); the surface target (ST), the IP when it is not waypoint 2, the defended point (DP) and the nearest SAM site (HA) are navigation target points you select in the jet. The kneeboard still lists every point of the route and marks which are waypoints and which are not; the tanker is found by its TACAN (shown in the briefing and on the card). The F-14B(U) and every other jet keep their routes.

## v0.41.490, the F-14B as an Era Equipment choice
The F-14 row of the Era Equipment group now offers the plain F-14B next to the F-14B(U). A campaign created with the F-14B has F-14B squadrons only: the same carrier, fleet-defence, TARCAP, escort and sweep jobs as the B(U), but its strikes carry laser-guided GBU-10 bombs with the LANTIRN pod and no JDAM (so a laser-guided strike is scrubbed in weather that rules the laser out, where a B(U) swaps to JDAM). The player waypoint scheme of the F-14B comes in a later version. Campaigns with the F-14B(U) are unchanged.

## v0.41.489, the A-10A as an Era Equipment choice
The New Campaign dialog's A-10 row now offers the A-10A (Flaming Cliffs level, so you need FC3 to fly it) next to the A-10C. A campaign created with the A-10A has A-10A squadrons only, with the A-10C's Maverick, cluster and Mk-82 loadouts but no targeting pod and no JDAM or wind-corrected bombs: a Hog attacking from a high floor flies Mavericks and cluster bombs. The "You fly" list follows the A-10 and F-14 chosen in Era Equipment. Campaigns with the A-10C are unchanged.

## v0.41.488, Era Equipment on the New Campaign dialog
New campaigns now carry three choices fixed at creation: the A-10 variant, the F-14 variant and Link 16 (enabled or disabled), set in an "Era Equipment" group with an Era Defaults button that follows the theatre's year. With Link 16 disabled no jet joins a package network: no station numbers, no Link 16 briefing text, no STN column on the kneeboard. Today each theatre offers the A-10C and F-14B(U); the other variants come next. Saved campaigns load as before (A-10C, F-14B(U), Link 16 on).

## Tools: Syria time zone and magnetic variation probe, SA-5 probe fixed
Development tools only, no change in play. A new probe mission logs the Syria runway data to find the magnetic variation, and the SA-5 probe now switches its flights on one at a time against a 16-launcher site.

## Tools: road net scan for any theatre pack, SA-5 range probe, road coverage report
Development tools only, no change in play. The road net scan takes a theatre pack (its airfields and long hops), there is a new SA-5 range probe mission, and `sqe_scan.py roads-report` lists the road coverage of a theatre's sectors and fields.

## v0.41.487, red SEAD fires from farther out, flying high
Red's Su-24M SEAD raids now fly at 30,000 ft and fire their Kh-31P from 50 nm out instead of 40 nm, outside a Patriot's reach. The fighter sweep ahead of them stops 70 nm out.

## v0.41.486, the Su-34 is replaced by the Su-24M
Red no longer flies the Su-34: at Level 3 its 80 Su-34s are 80 Su-24Ms, with the Su-24M's own loadout, range and radar warning gear. Saved campaigns that hold Su-34s load them as Su-24Ms, same numbers. Raids, SEAD and DEAD packages are otherwise unchanged. At Level 3 a Su-24M SEAD jet carries 2 Kh-31P, where a Su-34 carried 4.

## v0.41.485, Settings tidied
Splash Damage moved to the General tab; AI Landings, Ruins and Carcasses moved to Mission Build. The two hot-runway checkboxes are now one choice, Hot Starts on the Runway: Disabled, AI Flights at a Different Field, or AI Flights Including at My Own Field. All labels in Settings are in title case.

## v0.41.484, bomb-task code tidied
Internal: tidied the bomb-task code; no change in play.

## v0.41.483, site layout and spawning code tidied
Internal: tidied the site layout and site spawning code; no change in play.

## v0.41.482, CAS ground-fight code tidied
Internal: tidied the CAS ground-fight code; no change in play.

## v0.41.481, raid SEAD code tidied
Internal: tidied the raid SEAD code; no change in play.

## v0.41.480, dormant-sites code tidied
Internal: tidied the dormant-sites code; no change in play.

## v0.41.479, SEAD timing helpers moved
Internal: the SEAD timing helpers moved to their own file; no change in play.

## v0.41.478, package-merging rules moved
Internal: the package-merging rules moved to their own file; no change in play.

## v0.41.477, Tactical Edge is set per campaign
Tactical Edge and Tactical Edge Decay are now set per campaign: the Settings > Campaign rows change the campaign that is open (greyed out when none is), and the New Campaign dialog sets the starting value. Existing campaigns keep the value they had. The old name Pilot Influence is gone from the game.

## v0.41.476, mission options in their own file
Internal: mission option defaults and the settings-to-options mapping moved to their own file; no change in play.

## v0.41.475, ground-site and base-defence spawning moved
Internal: ground-site and base-defence spawning moved to its own file; no change in play.

## v0.41.474, site layout helpers moved
Internal: site layout helpers moved to their own file; no change in play.

## v0.41.473, CAS ground-fight code moved
Internal: CAS ground-fight code moved to its own file; no change in play.

## v0.41.472, raid SEAD code moved
Internal: raid SEAD code moved to its own file; no change in play.

## v0.41.471, dormant-sites code moved
Internal: the dormant-sites code moved to its own file; no change in play.

## v0.41.470, bombing code moved
Internal: bombing-task code moved to strike_tasks.py; no change in play.

## v0.41.469, hook Lua text in its own file
Internal: the mission hook's Lua text moved to its own file; no change in play.

## v0.41.468, setting names match the dialog
Internal: a few setting names now match the labels in the dialog; older settings files load as before.

## v0.41.467, settings tidied
Settings: AWACS tuned radio, damage calls, hot starts (ramp and runway), ILS in low visibility and dormant sites moved from the Experimental tab to Mission Build, and the empty Experimental tab is gone for now; the F-14B(U) special-point names are always on (the setting is gone).

## v0.41.465, switch for the dormant-sites log
The dcs.log lines for waking and sleeping sites can be switched off in the code; they will be off in releases.

## v0.41.464, Experimental: dormant-sites log in dcs.log
With the dormant-sites setting on, the mission writes a line to dcs.log whenever a site group wakes, goes back to sleep or wakes again, and a 10-second status line, so frame hitches can be matched to the event that caused them.

## v0.41.463, Experimental: the rest of red's air defence, asleep
With the dormant-sites setting on, every red early-warning radar still alive in the war is added to the mission (they never sleep), and every red SAM site that was not in it starts asleep and wakes when a radar or an enemy aircraft comes near. The mission itself is built exactly as before; these added sites are not counted against the unit limit or the ceiling in limits.json.

## v0.41.462, clearer text for the dormant-sites setting
The Experimental tab's hint now says what the setting is off: the same sites near your route and target, all live, and no defences on blue fields without flights.

## v0.41.461, dormant-sites setting moved to the Experimental tab
The checkbox was at the bottom of the Campaign tab; it now sits on the Experimental tab with the other features still being tried out, and its text describes what it does now.

## v0.41.460, Experimental: dormant sites go back to sleep
With the dormant-sites setting on, a site that woke up goes back to sleep once no enemy aircraft has been near it for 30 seconds, and wakes again when one returns.

## v0.41.459, Experimental: dormant airfield defences
With the dormant-sites setting on, the Patriot, HAWK and gun sites of every blue airfield that has no flight in the mission start asleep and wake when an enemy aircraft comes near; they count a tenth against the unit limit. Fields with your flights, the raided field and its covering neighbours stay awake.

## v0.41.458, Experimental: dormant soft sites
With the dormant-sites setting on, the Shilka guards of enemy fuel farms and depots near your route also start asleep and wake like the SAM sites do; they count a tenth against the unit limit.

## v0.41.457, Experimental: dormant ground sites
With the new setting on (off by default), SAM sites on your route start asleep and wake when a radar, a patrol or the longest-range SAM sees an enemy aircraft; sleeping sites count a tenth against the unit limit.

## v0.41.456, AI close air support goes home when its target is done
Once the column a CAS flight was sent against is destroyed (all but one of its vehicles, for a large column), the AI flight leaves for its egress point and home instead of hunting other targets nearby. A flight that strays more than 18 km from the target does the same.

## v0.41.455, the mission's unit count can weigh sleeping groups
The mission builder can now count a group tagged as dormant at a tenth of its units toward the unit limit (and whole toward the 500 ceiling). Nothing is tagged yet, so missions are unchanged.

## v0.41.454, AI close air support counts all the air defence around its target
The attack height now takes in the short-range air defence of neighbouring columns and of depot, fuel, command and field guards near the target and the run-in, not just the target column and the SAM sites.

## v0.41.453, the sortie window keeps its parts in place
The Sortie In Progress window now packs the title, mission card and package list at the top, with the loss totals, mission status and buttons anchored to the bottom. The package list starts empty until DCS answers, and the loss table no longer shows a scrollbar.

## v0.41.452, the marshal point sits near the closest base
Packages hold close to the nearest friendly field instead of a fixed 85 nm from the target, so the hold and the ingress are shorter and the jets burn less fuel before the fight.

## v0.41.451, the tanker flies at the Hogs' refuelling height and speed
When an A-10C is in the package, the boom tanker orbits at 15,000 ft and 270 kt instead of 22,000 ft and 350 kt, the numbers the A-10C's own route already uses for refuelling.

## v0.41.450, the marshal point stays near the fight
Packages no longer hold 200 nm away over the sea or off the map. The marshal is close to the target again, and an A-10C package gets no more than 120 nm, so the Hogs keep their fuel for the job.

## v0.41.449, the sortie window gives the package list more room
The Friendly / Enemy loss table on the Sortie In Progress window is only as tall as its two rows now, so the package list gets the space.

## v0.41.448, AI close air support handles escorting air defence
AI close air support flights hold Open Fire instead of Weapon Free. When the target column carries its own air defence (Shilka, Strela, Osa and the like), they attack from above its reach, Maverick first on the missile vehicles and cluster bombs on the guns, then the rest of the column.

## v0.41.447, the About box credits use XO's list markup
Help > About shows the creator line with the email under it, and the credits as a real bulleted list again.

## v0.41.446, the About box credits line up under their heading
The bullets in Help > About now start directly under "Credits" instead of being indented. A credit that wraps still indents under its own bullet.

## v0.41.445, the About box shows the creator and lists credits one per line
Help > About now shows the creator and contact line under the DCS notice. The credits are a bulleted list, one item each, so a long credit that wraps is clearly still one item. Natural Earth (coastlines and borders) is credited there too.

## v0.41.444, the waiting screen lists packages by TOT
The package table on the waiting screen is now in time-over-target order, earliest first. The package you fly is no longer pinned to the top.

## v0.41.444, the waiting screen fits: Notes button, scrolling package table
The build notes (units left out to stay under the limit, and so on) now sit behind a Notes button on the waiting screen and open in a small popup, so they no longer crowd the window. The package table gives way when the window is short and scrolls, so the later packages can always be reached, and the first row already reads "Mission Type: Target Name". The window opens taller, and its title is in Title Case.

## v0.41.444, the waiting screen's package table scrolls and reads "Mission Type: Target Name"
The package table on the waiting screen now scrolls when there are more packages than fit (before, the later ones were cut off). Each package reads "Standoff DEAD: Sukhumi-Babushara SA-6 Site": no package number, no percentages or counts. Both tables use Title Case, and a long name wraps from the top of its cell.

## v0.41.444, the campaign map hides garrisons in sectors a side does not hold
The campaign map no longer draws a side's forward garrison bar in a sector where that side has no organised force. Blue bars used to show among the red units in the first sectors, although the war counted them as nothing there. A garrison destroyed inside a held sector still shows grey.

## v0.41.444, the marshal no longer sits behind mountains
The marshal point now skips spots where the straight climb from the flight's base crosses ground above 8,000 ft, and takes the next one. In a test run four A-10Cs flew into the Lesser Caucasus on the way to a marshal point 138 km out.

## v0.41.444, full-map missions and the waiting screen
The full-map test mission no longer builds blue forward positions or columns in sectors Blue no longer holds. The package table on the waiting screen is tall enough to show its whole row.

## v0.41.444, the ground war is decided in the air and shows on the map
The marshal point now serves the package: with a target it sits 85 nm out toward the flight bases and the hold is 1 minute. A CAS battle is now decided by air support: a red column that is not at least 40% destroyed 10 minutes after contact overruns part of the blue company, a broken one halts, and the JTAC is a real vehicle that can die. Front battles show on the map under any flight, as "Blue Company N" against a real red column, and the stronger side creeps forward. The day's air strikes are real jets for both sides and fly over the battles, and a strike pair lands at its own field. Blue's and red's battle losses are scored by the same rule, and the debrief says who was pushing.
## v0.41.443, the waiting screen has a package status table
The top of the waiting window now has a table with one row per package: its job on the left, its status on the right. The status is never blank: "En Route, TOT 14:20", "On Target", "Returning" or "Complete", with the job's result in front once there is one ("Runway Cut, Field Closed, Returning"). Scrubbed and turned-back packages say so. Display only.
## v0.41.442, the SEAD is on the SAM site before the strikers reach its range
In a strike or CAS package, the escort SEAD flight now times its HARMs to land on the covering SAM site shortly before the strikers first come within that site's reach, not shortly before their time over target. Before, the strikers (a runway strike on Nalchik) could be engaged a few minutes before the HARMs arrived. The SEAD only ever goes earlier than it did; stand-off and DEAD packages are unchanged.
## v0.41.441, a closed runway reads "cut", and the AWACS says "this mission"
The runway job is now described as cutting the runway: the briefing says "Cut the runway", the debrief says "RUNWAY CUT, field closed", and "cratered" is gone from the text you read. The waiting screen shows no hit counts for a runway job, only "RUNWAY CUT, field closed" once it is done. The AWACS' last call now says "no further tasking this mission" (it said "today", which no longer fits a four-hour turn).
## v0.41.440, the waiting screen shows how the mission is going
While DCS runs, the waiting window now shows your objective with its live status (runway hits against the crater limit, SAM radars out, target units destroyed, enemy aircraft downed), one line per merged package (its TOT first, then its status), and one bold line: how many friendly combat aircraft are still airborne and the next TOT, or "ALL RECOVERED, safe to exit". The Landed row is gone from the table. Display only: the debrief you get on Accept is unchanged.
## v0.41.439, red bases are filled to their parking, Level 1 adds Gelendzhik
Red's fields now hold a set number of jets per level, sized to each field's parking: at Level 3 about 70% of the parking (the rest is room for squadrons that fall back), Level 2 has 75% of that, and Level 1 fills Sukhumi, Gudauta and Sochi to about 70% and Gelendzhik to about 60%. That is about 94 jets at Level 1 (four fields), 164 at Level 2 and 214 at Level 3, besides the Mozdok bombers. Squadrons are bigger, and no field has a two-jet fighter squadron. New campaigns only.
## v0.41.438, Level 1 gets Gudauta and a bigger sponsored air force
Level 1 red now holds three airfields (Sukhumi-Babushara, Gudauta, Sochi-Adler), with Gudauta's own SAM cluster, and flies 76 jets instead of 54: 18 MiG-21, 18 MiG-23, 28 Su-25 and 12 Su-24M. The strikers now also sit in fewer, fuller squadrons at all levels. New campaigns only.
## v0.41.437, red squadrons are fewer and fuller
A new campaign no longer gives every red field two or three jets of every fighter type. Each field keeps the same number of fighters, but they sit in fewer, bigger squadrons (a MiG-29A squadron of 5 to 8 instead of three of 2). The jets red has in total, and each field's fighter count, are unchanged. Saved campaigns keep their layout.
## v0.41.436, the enemy air wings list their squadrons by name
The Forces > enemy air wings tab now has a Squadron column with names like "Sochi-Adler MiG-21 Sqn #2". A squadron keeps its name when it withdraws to another field; the Based at column shows where it is now.
## v0.41.435, the runway job is called "OCA: Runway Strike"
The runway job now reads "OCA: Runway Strike" (Offensive Counter-Air) in the Missions list, the mission description, the briefing and the debrief. The F-15E stand-off version is "OCA: Standoff Runway Strike".
## v0.41.434, one bomb on the runway closes the field, and your wingmen get an attack task
A runway strike now closes the field with a single bomb on the runway (it was three), so your own hit is enough even if your wingmen drop nothing. Your flight's AI wingmen on a strike (runway, depot, EWR) now also carry the same attack task on the IP that the AI-only flights use. Your own route is unchanged.
## v0.41.433, the debrief of a runway strike tells the crater, not a damage percent
A runway strike that closed the field used to read "damage assessment puts the target at 0% destroyed" and a mixed day, right above the line saying the runway was cratered. The debrief now says the runway is cratered and the field is shut for 24 hours, grades the day as a win, and counts the job as done. A strike that hit the runway too few times, or missed it, says so.
## v0.41.432, Help > Campaign rules, and the docs ship with the release
The Help menu has a new "Campaign rules" item that opens the campaign page that came with your build; if it is not there (a trimmed install) it opens the online page. The release zip now carries a `docs` folder beside SQE.exe (the campaign page, the guide, the change log, the sample briefing and the images), so the README's screenshots and its links to the docs work from the extracted folder too.
## v0.41.431, jets need 3 hours to refit again
A jet that flew a sortie is ready to fly again 3 hours after it lands (it was 2 hours since the 4-hour turns). A jet from the first wave of a turn is now back for the next turn's second wave, not its first. Fewer jets are ready each turn, so the planner builds about 11% fewer packages a turn and a few more flights are left short; red's jets refit the same way. The A-10C and Su-25 keep their 2 hours.
## v0.41.430, a new page explains how the campaign works
Docs/CAMPAIGN.md describes the war and its rules in plain words: the three levels, the 4-hour turn, how packages are planned and crewed, how the ground war, supply and red's air and raids work, the standing cover (BARCAP, AWACS, tankers and their guards), and how the campaign is won or lost. It ends with a note that the mod is still evolving and where to report bugs. Docs/GUIDE.md links to it.
## v0.41.429, the tanker and the AWACS always fly with their guard
The pair of fighters that guards the tanker or the AWACS now stays on station for as long as that aircraft is up in the turn, so a package launching in the second half of a turn finds it there. Every package that carries the AWACS or the tanker gets the guard (sweeps and fleet-defence packages included), and the Navy's S-3B tanker, when it is a package's tanker, has a guard too. Before, only about four packages in ten had theirs.
## v0.41.428, AI runway strikers drop their bombs on the runway
The AI flights that crater a runway used to run in to the field and turn for home without releasing. They now bomb with the same plain bomb task as every other AI strike, with their bombs spread along the runway, and a flight held at the gate keeps its full attack window.
## v0.41.427, red sends a fighter sweep ahead of its SEAD raids
At Levels 2 and 3 a red SEAD raid now has a sweep of four fighters (eight when red has the jets) flying about a minute ahead of the SEAD jets and turning back 60 nm short of the SAM site, to draw blue's interceptors before the missile salvo. Level 1 has none, and red sends no sweep if it has fewer than four spare fighters. Level 2's SEAD escorts rise to one fighter for every SEAD jet, as at Level 3, and all of a SEAD raid's escort groups now stay with the bombers.
## v0.41.426, red raid escorts stay with their bombers through the attack
The Su-27 escorts of a red raid used to turn for home as the bombers began their attack run, leaving them to be shot down. They now stay until the bombers reach their egress point.
## v0.41.425, a player's EWR strike is a stand-off job too
A person flying an EWR strike now takes the stand-off kit of their own jet, as the AI does: the F-16C carries AGM-154A JSOWs and the Hornet SLAM-ERs, with the launch point outside the SAM rings. The plain GBU slot is gone; an airframe with no stand-off kit is not offered the EWR strike.
## v0.41.424, AI GBU strikes spread their bombs over a supply site's buildings
An AI strike flight with guided bombs on a fuel farm or depot now gives each bomb its own building instead of dropping every bomb on one point, so more of the site dies per strike. Flights a person flies, and every other kind of strike, are unchanged.
## v0.41.423, the mission hook records where bombs land
The in-mission hook now recognises a bomb in flight (GBU-31, GBU-38, Mk-82 and the rest), so the impact points reach the state file and bombs that land on a runway count toward cratering the field. Before, it only recognised the AGM-154.
## v0.41.422, red's SEAD raids go for a full-strength Patriot more often, and only when it can field the jets
When red picks a blue SAM site to hit, a Patriot at full strength now counts twice as much as a HAWK, so red no longer leaves it for the HAWK beside it. A Patriot is only in the draw while red has the jets for it (two packages, after pooling a second wing); otherwise red goes for the HAWK or another target instead of planning nothing.
## v0.41.421, the sample briefing is a real one from the current build
Docs/SAMPLE_BRIEFING.txt is replaced by a briefing the program wrote itself: a Level 2 F-16C flying the day-1 Standoff DEAD, with the situation, the package table, the timeline, the radio plan and the footer as they read today. The old text still described a counter-air strike and an older package layout. The README link to it is unchanged.
## v0.41.420, the theatre pack guide matches the real pack format
Docs/THEATRES.md now lists the keys a pack really has: `stories` instead of `background`, the `front` chain keys, `red_extra_airports`, `road_blue_airports`, the carrier stand-off, the squadron `role` and the wind keys. The old terrain-scan section is replaced by a note on the data files a pack folder can ship.
## v0.41.419, the setup guide is trimmed to what is current
Docs/GUIDE.md keeps the install, first run, build and troubleshooting steps and adds a short "how a turn works" (4-hour turns, Skip Turn, Auto-Skip). The old sections on tiers, raid popups, dice and the long list of version-by-version features are gone; CHANGES.md has the history.
## v0.41.418, in low cloud or visibility the ground wind keeps each field's ILS runway active
In low cloud, poor visibility or fog, the ground wind is turned to favour each blue field's ILS runway, so the ILS stays lit; the wind aloft follows the season's real direction. In good weather the wind is left as it is. The parked dummy aircraft is gone, and the briefing no longer quotes the wind. Settings > Experimental has a checkbox for it.
## v0.41.417, raids on a field's SAM site or fuel farm read Base Defense, on a depot Depot Defense
The intercept job for a red raid on a blue SAM site or fuel farm is now "Base Defense: Intercept", and one on the forward or rear supply depot is "Depot Defense: Intercept". Nothing reads "Supply Defense" any more.
## v0.41.416, EWR strikes wait for the SAMs to go down, then go out as stand-off jobs
An early-warning radar is no longer a target while a SAM site covers it: the covering sites get their SEAD and DEAD first. Once they are down the radar is struck from stand-off range by AI flights only, never with a GPS-bomb run: F-15Es with JSOW-C, F-16s with JSOW-A, or Hornets with SLAM-ER. A person who picks an EWR strike still flies it as before.
## v0.41.415, a full-strength Patriot draws three SEAD packages, a HAWK two
Red now sends three coordinated anti-radar packages at a Patriot site at full strength (two at a HAWK), and when one squadron cannot field them a second nearby squadron joins. Red will not send a single package at a full-strength Patriot: it waits and raids something softer.
## v0.41.414, debrief: no "you landed" line; a suppressed SAM is a win
The debrief no longer says you brought your jet home. A SEAD or DEAD job that knocks out a site's radars is now reported as a win (the site is "suppressed") instead of 0% destroyed.
## v0.41.413, red's anti-radar raids fire one coordinated salvo
Red's SEAD raids on a blue Patriot or HAWK site now launch their Kh-31P missiles all together, from several directions, instead of one group after another from a single line. The jets also no longer turn aside to attack other SAM sites on the way in: they fly to their launch point and fire at the site they were sent against.
## v0.41.412, the tanker guard reads HAVCAP
The flight that guards the tanker no longer reads TNKCAP in the package tables, radio, kneeboard or briefing; it says HAVCAP, like the AWACS guard. Old campaigns load as before.
## v0.41.411, BARCAP is the only name for base and carrier patrols
The base and carrier patrol flights no longer read BASECAP or CVCAP in the package tables, radio, kneeboard, briefing or guide; they say BARCAP, like the other patrols. HAVCAP and TNKCAP are unchanged. Old campaigns load as before.
## v0.41.410, F-15Es crater runways from stand-off range; JSOW hits now count
A runway strike is now flown by F-15Es when an F-15E squadron is in reach and has jets free: two AGM-154C JSOWs a jet (no wing tanks, so a shorter reach), released on the middle of the runway from about 30 nm out, then straight home; nobody crosses the airfield. With no F-15E free the strike is the plain bombing run it was. Standoff DEAD stays the Vipers' and Hornets'. The mission hook now also counts the AGM-154 JSOW as a runway hit (it saw none before): three JSOWs on the strip close the field like three bombs.
## v0.41.409, the F-14B(U) holds further out, the MiG-31 is a stand-off interceptor
The Tomcat is no longer treated like the F-15C. Its TARCAP and escort stations sit 12 nm further from the fight than before (yours too: only the station and the end of the racetrack move, the rest of your route is the same), and a hunting Tomcat TARCAP engages inside a 35 nm circle, the Phoenix's reach, not the Eagle's 25. A Fighter Sweep goes to an F-15C squadron first and to the Tomcat only when no Eagle squadron can fly it. On the red side the MiG-31 now counts 0.5, not the Su-27's 0.67, when red decides whether to commit to a fight; it engages inside a 40 nm circle and works only from inside its own SAM cover.
## v0.41.408, blue has no road supply sites; Level 1 red's supply follows its inner depots
New campaigns give blue no road supply sites on any level: it keeps only the fuel farms and depots it brought to each field, so every hit on them weighs more. Red keeps its road sites (15 / 30 / 30). On Level 1 red's supply is now 70% its depots near the fields and 30% its road sites, and it falls when you hit them, down to a 45% floor (insurgents supplied by night); it no longer sits on a fixed 70%. Old saves are unchanged.
## v0.41.407, red sends two SEAD packages against a HAWK site too
A HAWK site now draws the same SEAD raid as a full-strength Patriot: two packages in one raid (Level 3: 12 Su-24M / Su-34 with Kh-31P and 12 fighters, was 6 and 6; Levels 1 and 2: 8 and 4, was 4 and 2). A wing with fewer jets free sends what it has, never less than one package. A Patriot below full strength still draws one package.
## v0.41.406, raids folded into one mission no longer share unit and group names
When two or more red raids fly in the same mission their aircraft were both named RAID-B-1, RAID-E-1 and so on, and their groups Raid Bomber 1 and so on. A kill or a "got through" on one raid could be charged to the other raid's squadron, and DCS could drop a group. Each raid now continues the numbering of the one before it, so every name in the mission is unique. A mission with a single raid is named as before.
## v0.41.405, red's Su-34 and Su-24M raids on supply sites and garrisons fire Kh-59M cruise missiles from standoff
At Levels 2 and 3 about a third (Level 2) to a half (Level 3) of red's raids on an uncovered supply site or garrison are now flown by Su-24M or Su-34 carrying Kh-59M missiles, two a jet. They push, fire from about 50 nm out and turn for home instead of bombing over the target, and the site is hit a few minutes later. The briefing says so: "They will fire from about 50 nm out and turn for home; stop them before they launch." The Su-24M carries its APK-9 datalink pod on pylon 4, without which the AI does not fire. Level 1 and raids on fields are unchanged.
## v0.41.404, groundwork for red's Kh-59M standoff strikes (switched off)
Red's Su-34 and Su-24M can now be given Kh-59M missiles and a launch point about 50 nm from the target instead of bombing over it. Nothing changes in play yet: the switch is off until the DCS behaviour has been tested in a test mission.
## v0.41.403, Level 3 red raids on supply sites and garrisons come from two airfields
A raid on a supply site, a garrison or a field whose first airfield cannot field the size red asked for now takes a second airfield's jets too (within 150 nm), and its escorts come from a second wing the same way. The formation can mix types: Su-34s with Su-25s, an Su-27 and a MiG-29 as escorts. Each group flies its own aircraft with its own loadout and goes home to its own field; a raid with Su-25s in it flies low. The briefing lists the types ("2 Su-25 attack aircraft and 4 Su-34 bombers"). These raids were 2 to 4 jets against your 10 to 12; red now has at least your numbers in about 45% of them (was 33%). Levels 1 and 2 are practically unchanged (their raids are small enough for one wing).
## v0.41.402, Level 3 red's SEAD packages are bigger, and raids come from a wing that can fill them
At Level 3 red's SEAD package against a HAWK site is now 6 Su-24M / Su-34 with 6 fighters (was 4 with 2 to 4), and a full-strength Patriot gets twice that. Raids on fields, supply sites and garrisons are now drawn from the nearest wing that has the raid's size free, not just the nearest wing, and the escorts likewise. Red's raids are still outnumbered by blue's intercept package most of the time, but a good deal less often. Levels 1 and 2 are unchanged in size.

## v0.41.401, Level 3 red flies more Su-27 than MiG-29 and only a few Su-25
At Level 3 red's fighters are now 46 Su-27, 20 MiG-29S and 12 MiG-29A beside 8 MiG-31 (was 30 / 28 / 20), and its Su-25 fleet is 18, like your A-10Cs (was 130). With fewer cheap attack jets red raids less (about 4.6 raids a day, was 6.9) and the Su-25 pairs no longer carry most of the supply-site raids. Levels 1 and 2 are unchanged.
## v0.41.400, red keeps a bigger supply net, blue a thin one
New campaigns start with 5 road supply sites for blue on every level, and 15 for red on Level 1 and 30 on Levels 2 and 3 (was 42 / 70 / 70 sites split 65 / 35). Blue's supply is thin, so every hit on it is felt; red plays at home. Airfield fuel farms and depots are unchanged. Old saves keep the sites they have.
## v0.41.399, red's SEAD packages fire all their missiles at the site's radars, then leave
Red's Kh-31P SEAD flights now empty all their anti-radiation missiles at the Patriot or HAWK site they were sent against in one go (Open Fire), then turn for home. Before, each jet fired a single missile at whatever radar the AI picked, sometimes at another field's site.
## v0.41.398, raid intercepts fold into one mission, and the Missions list marks the ones that carry red's raids
Raid intercepts that start inside the time windows now fly in one mission, wherever the raids are going (new setting Merge raids on the Mission Build page, on by default). A raid also counts along its way in, from its airfield to its target: a blue package under that line folds into the raid's mission, and you flying a blue package get the raids that cross your area. Over the unit limit, a raid far from the fight goes first. In the Missions list a mission with only red's packages has a red border and one that mixes yours with red's has an amber border; in the right panel red's packages sit in a red frame.
## v0.41.397, red sends SEAD packages at your SAM sites, no more SEAD and DEAD in front of its bombers
At Levels 2 and 3 red no longer sends SEAD and DEAD groups with its bomber raids, and no longer raids a target that lies under a live Patriot or HAWK. Instead it sends escorted SEAD packages at the Patriot and HAWK sites themselves: four Su-24M or Su-34 with Kh-31P, fired from about 40 nm out, with a pair of fighters for every four (a full-strength Patriot gets two packages in one raid, a HAWK one). The missiles that get through cut the site's health, and once the cover over a field is down red's bombers raid it again; your repairs and rebuilds put the sites back. Level 1 is unchanged.
## v0.41.396, AI strike flights go for their assigned target
Strike flights flown by the AI now attack only their designated target (Open Fire) instead of anything nearby (Weapon Free). Before, they dropped on depots and SAM sites near the approach point and turned for home without reaching the target. CAS is unchanged.

## v0.41.395, the ILS dummy aircraft stands on the grass beside the runway
The small invisible aircraft that keeps each blue ILS runway active (Settings > ILS dummy) no longer sits on a far, covered parking slot. It stands on the grass beside the ILS end of the runway, 100 m off the centreline, past the hold-short line and turned across the runway like a parked aircraft, never on the pavement. Whether DCS lights the ILS for it is still to be checked in the game.

## v0.41.394, raid intercepts on land no longer talk about the fleet
The commander's intent for an intercept of a raid on a field, supply site, garrison or your troops now names what is attacked and talks about bombers and bomb release, not anti-ship missiles and the fleet (it read "Backfires are inbound with anti-ship missiles" for a raid on the Kutaisi refinery). The debrief says "the intercept" instead of "the patrol over the fleet". The carrier raid keeps its fleet text.

## v0.41.393, a Fighter Sweep you fly no longer fails to load in the Mission Editor
A sweep route with no marshal point put the PUSH time-lock straight after the locked takeoff, which the Mission Editor refuses. The PUSH speed is now left free. Waypoints, altitudes, speeds and times are unchanged. The smoke test now checks the waypoint locks on one mission of every kind of package, as your own flight and as the all-AI test.

## v0.41.392, a CAP mission no longer fails to load in the Mission Editor
A CAP or Fighter Sweep flight you fly could be refused by the Mission Editor ("All waypoints (2-2) have locked speed and surrounded by waypoints 1 and 2 with locked time"). The CAP station point is no longer time-locked, like the escort and sweep stations. Your waypoints, altitudes, speeds and times are unchanged.

## v0.41.391, S38: the SEAD stays on station while the strikers go in
In a STRIKE or CAS package the AI SEAD flight now times its HARM point to 90 seconds before the strikers' time over target (it used to arrive about 5 minutes ahead, find every radar switched off, and leave before the SAMs came up). It holds at the HARM point until the last striker's time over target plus 2 minutes, then goes home. Your own flights and DEAD packages are unchanged.

## v0.41.390, S37: red raids with a share of its free bombers each turn, not on a dice roll
Red no longer rolls one chance of a raid a turn. Each turn it earns raid credit equal to a share of its free attack jets (Su-24M, Su-25, Tu-22M3; half as much at night, more while you stand down) and builds raids while the credit lasts, up to four a turn, carrying the rest to the next turn. A strong red now raids turn after turn and a worn-down one less. At Level 3 red builds about 3.9 raids a day (before: 2.2), most of them on supply sites and fields; Level 1 stays at about 0.1 a day and Level 2 goes to about 0.5 (before: 0.35).

## v0.41.389, S35: red's bombers now raid your fields at Levels 2 and 3
A red bomber wing is now sent against an airfield when it can field a smaller raid and its SEAD groups together, instead of only when it could field the largest raid. The raid shrinks by pairs to fit the wing's free jets (never under the level's minimum). At Level 3 red now builds about 0.7 to 1.0 field raids a day (before: 0.3 to 0.4), with 6 to 8 bombers instead of 8. Level 1, Tu-22M3 strikes and raids on covered supply sites are unchanged.

## v0.41.388, S31a2: AI A-10 CAS flights carry guided bombs under the high floor
An AI A-10C CAS flight that now attacks from 24,000 or 12,000 ft (short-range air defence near the target) loads two GBU-31 JDAM, two GBU-54 laser JDAM and two CBU-103 wind-corrected cluster bombs instead of Mavericks and unguided cluster bombs. With no air defence near, the loadout is unchanged. Your own flight keeps its loadout.

## v0.41.387, S31a: AI CAS flights fly above short-range air defence
An AI CAS flight whose target or run-in lies within reach (plus 3 nm) of a live Tor, Osa or Tunguska now attacks from 24,000 ft, and from 12,000 ft when only guns or shoulder-fired missiles are near, instead of 9,000 ft or LOW. The attack order is given that height too. The kneeboard says why. Your own flight's route is unchanged.

## v0.41.386, S30: stand-off strike missiles go only at their target
The AI F/A-18C SLAM-ER flight of a Standoff Strike now fires with rules of engagement "Open Fire" (designated target only) instead of "Weapon Free", so its missiles stop picking radiating radars of opportunity on the way and go at the package's target.

## v0.41.385, S33: AI fighters fly home high over short-range air defence
An AI TARCAP, escort, sweep or fleet-defence flight whose way home passes a live Tor, Osa, Tunguska, gun or MANPAD site now stays above that system's ceiling (plus 4,000 ft) until it has passed it, and only then descends to its recovery point. Your own flight's route is unchanged.

## v0.41.384, S29: the blue CAS task force starts on land
The friendly task force and its JTAC, and the red column a CAS package moves, no longer start or stop in the sea. Their start, stop and patrol points now move onto land (150 m from the coast), and a garrison's task force picks another approach bearing if its straight leg would cross water.

## v0.41.383, S32: the ILS dummy is a small aircraft on the ramp
The aircraft that keeps each blue field's ILS runway active is now a small Christen Eagle parked on the ramp, far from the runway, instead of an F-16 beside the threshold. The ILS dummy setting is just On or Off (Beside and On are gone; an old Beside reads as On).

## v0.41.382, S28: low-level strikers descend late
AI low-level strikers whose approach point is close to the target used to drop to treetop height right after the push and fly the whole long leg at 150 m, burning most of their fuel before the target. They now cruise high and start the descent 30 nm before the approach point.

## v0.41.381, S27: runway strikers start their attack on the way in
AI runway-cratering flights now begin the runway bombing task on the approach point before the field, as other AI strikes do, instead of on the field itself, where they used to turn away short of it without dropping.

## v0.41.380, S26: red raid groups no longer collide at spawn
Red raid groups that waited together on one marshal point used to share one altitude and collided in the first seconds, taking out most of a raid before it flew. Each group now holds its own level, and the SEAD flights sit above the bombers.

## v0.41.379, S25: four-hour turns
A turn is now four hours (six a day, a night is three turns; it was two hours and twelve). Each turn offers about twice the packages and patrols, so the flights per day stay about nine tenths of before; refit is 2 hours for the standard jets (8 for the Tu-22M3 and E-3). Crew Rest goes in steps of four hours. Campaigns saved with two-hour turns will NOT open (a new campaign is needed).

## v0.41.378, S24: supply sites at 70%
New campaigns lay about 30% fewer supply sites (road_sites 42 / 70 / 70, was 60 / 100 / 100), so each supply strike moves the Force Index more; the war sim's own strikes bite harder too. Old saves keep their stored count.

## Tools, 2026-11-11 (no version change): the soak is part of the smoke test
The soak (three campaigns skipped to the end of the war, with fake sorties and save/reopen) now runs in the default smoke test instead of only on request. Tools only. XO runs the smoke test (about 70 s in all).

## v0.41.377, S23: Auto-Skip in the sidebar, Crew Rest after a sortie
The Auto-Skip options (Stand-Down Turns, Night Turns, Crew Rest) now sit in a box in the sidebar, seen on every page; Skip Turn stands alone again. Crew Rest replaces Duration: after a flown sortie the run skips until the hours are up, flights on offer or not, and the three options add up. One report per run, the night after a sortie included. Skip Turn itself never starts a crew rest.

## v0.41.376, S10: supply sites laid out in rows, the guard outside
A depot's warehouses now stand in a row with the ammunition bunkers dispersed 170 to 280 m out; a fuel farm is a row of tanks with the store at one end; refineries and factories are one row. The red guard group stands just outside the buildings, on the side of the nearest blue airfield.

## Docs, 2026-11-11 (no version change): CHANGES.md slimmed (S11)
This file now holds one short entry per version (what changed for the player or the war, flown or not). The full detail (constants, probes, file and line notes) moved to a file outside Git. Docs only.

## Tools, 2026-11-11 (no version change): smoke test soak (S12), skip to the end of the war
New opt-in smoke group `--only soak`: campaigns at all three levels are skipped to the end of the war with fake sorties and save/reopen along the way; the only check is no exception. Tools only, not in the default run. XO runs it (about 3 to 5 minutes).

## Tools, 2026-11-11 (no version change): smoke test Phase 3, the two missing checks
Two missing checks added to the smoke test: the main window builds and shows every page, and every stored package carries its required flight. Tools only. XO runs the smoke test.

## v0.41.375, S20 Phase 5: the belt that guards a northern runway ranks first in the mountain wave
A SAM belt that guards a northern runway now ranks first in the mountain wave of SAM jobs. It only reorders the wave; quotas and jets are unchanged.

## v0.41.374, S22: the air wings tables show the number of jets
The air wings tables show the jets on hand (including those refitting) against the authorized number, for your coalition and for red. Display only.

## v0.41.373, S21 follow-up: the after-action report is a plain list
The after-action report is a plain list shown all at once from the top: no animation, no blank gaps.

## v0.41.372, S21: Skip Turn layout and the after-action report
Skip Turn no longer shows a ticker; every skip ends in one after-action report that lists each turn in order.

## v0.41.371, S20 Phase 3: the depth tiers are gone
Depth tiers are gone: every job type is offered from day 1, gated only by the SAM belt rule, and the front no longer advances.

## v0.41.370, S13: the theatre-level background is gone
The theatre-level background text is removed (it was never shown); each level keeps its own story.

## v0.41.369, S19: one fixed safe AWACS station and its guard every turn
The AWACS sits at one fixed safe station behind the support field every turn, with its guard flight, instead of following the player.

## v0.41.368, S17: storms no longer scrub every package
Storms no longer scrub every package. Fog and low minimums still do; otherwise flights swap to GPS weapons and only a flight with nothing it can use scrubs.

## v0.41.367, S20 Phase 2: two-front SAM / EWR / runway waves
The planner adds a wave of SAM, EWR and runway-crater jobs on top of each turn's jobs, split between the sea front and the mountain front by level, ranked by nearness to blue's fields.

## v0.41.366, S18: drop the "Allow night sorties" field
The "Allow night sorties" checkbox is removed from New Campaign; night turns always plan and the Autoskip "Nighttime Sorties" box is the way past them.

## v0.41.365, campaign rules Phase 11: Autoskip UI
Autoskip under Skip Turn: stand-down days, nighttime sorties and a duration (2 to 24 hours) can be set; the skip steps turn by turn and stops on an available flight or the war's end.

## v0.41.364, attack fix Stage C: AI CAS attack tasks on the IP
AI CAS flights carry their attack tasks on the IP before the target point, so they engage a column they pass instead of only when overhead. Player flights unchanged.

## v0.41.363, attack fix Stage B1: pop the hold, stretch the attack stops
A held AI strike or CAS flight is released cleanly and its attack tasks run longer, so a long gate hold cannot expire them. A dev switch forces a 60 s hold for testing.

## v0.41.362, attack fix Stage A: wider SLAM-ER and JSOW launch windows
Wider SLAM-ER and JSOW launch windows (90 and 120 s up to 240 s), so a stand-off jet that leaves the marshal late still launches.

## v0.41.361, campaign rules Phase 10d: Level 3 red flies the Su-34
New Level 3 campaigns give red the Su-34 in place of the Su-24M for raids and SEAD / DEAD groups. Levels 1 and 2 and old saves unchanged.

## v0.41.360, campaign rules Phase 10c part 2: the A-10C flies clean supply strikes
The A-10C gets a clean STRIKE load, used only on plain supply strikes no live SAM ring or red fighter covers. Common at Level 1, rare at Levels 2 and 3.

## v0.41.359, campaign rules Phase 10c part 1: more Su-25s, Su-25 supply raids, L1 sponsor fighters
More red Su-25s (60 at L2, 130 at L3), Su-25 supply raids, and a Level 1 red with 24 relic fighters. New campaigns only.

## v0.41.358, the F-15E phase: two AI-only strike squadrons
Two AI-only F-15E strike squadrons (Vaziani and Tbilisi) replace two F-15C squadrons in new campaigns. Old saves unchanged.

## v0.41.357, campaign rules Phase 10b part 2: the flown carrier raid reads the prep's result
A flown carrier raid reads the prep's result: destroyed SAM sites are gone, suppressed ones blind, the rest live. Saves with no prep record keep the old behaviour.

## v0.41.356, campaign rules Phase 10b part 1: the carrier raid's SEAD prep goes in the turn before
The carrier raid's SEAD prep is planned in the turn before the raid, so you can fly both; the war sim reads the prep's sites.

## v0.41.355, campaign rules Phase 10a: the Mozdok wing gets work
The Mozdok Su-27 wing flies red's normal jobs, and a new Tu-22M3 land strike hits blue supply sites.

## v0.41.354, campaign rules Phase 9b part 2: Mineralnye Vody is a red field
Mineralnye Vody becomes a red airfield with an air wing, SAMs and an EWR at L2 and L3. Old saves untouched.

## v0.41.353, campaign rules Phase 9b part 1: the blue laydown
New campaigns start with 272 blue jets in 17 squadrons at every level; Vaziani and Tbilisi base squadrons and Batumi holds a HAVCAP F-15C squadron. Old saves keep their squadrons.

## v0.41.352, campaign rules Phase 9a: Kobuleti zone, divert fields, three-base defeat
Vaziani, Tbilisi and Soganlug become blue divert fields, Kobuleti a third fall point, and defeat is three fallen airfields (a sunk carrier no longer counts).

## v0.41.351, raids fold into flown missions (queue S8)
A land raid's intercept package now merges into a flown mission whose area holds its target; an unseen raid is built in but never named. The mission settles it.

## v0.41.350, support CAP legs (queue S9)
Longer race-track legs for the support CAPs where the ground is clear, and a forward tanker's CAP runs along the tanker's track.

## v0.41.349, campaign rules Phase 8: CAP1 and CAP2 on the TARCAP, escort and sweep station
The blue TARCAP, escort and sweep station is flown as a CAP1 / CAP2 race-track.

## v0.41.348, campaign rules Phase 7b: blue detection by AWACS and the AWACS loss
Blue detects red raids through its AWACS; a raid with no AWACS up may go unseen and is then not listed. An optional switch lets AWACS be lost (off by default).

## v0.41.347, EWR Strike priority
An EWR Strike now scores by how much of red's picture the radar covers, so key EWRs are hit sooner.

## v0.41.346, campaign rules Phase 7a: red detection by EWR and the EWR Strike job
Red detection by EWR: a target outside EWR cover may be answered by barcap only (no alert or reactive pairs), and a new EWR Strike job hunts live radars.

## v0.41.345, scaled tasking Phases B and C: packages from free pairs, front spread, raids from red's free attack pairs
Blue's packages per turn come from its free pairs and spread across the front sectors; red's raid rate follows its free attack pairs.

## v0.41.344, campaign rules Phase 6b: the war sim spends the reaction hold
The war sim draws a red pair from the reaction hold against each package it resolves and may shoot down some of it; blue raid intercepts are crewed from blue's hold.

## v0.41.343, campaign rules Phase 6a: scrambles draw from the reaction hold
Red's alert, relief, standby and reactive pairs come out of its reaction hold, and a scramble that got airborne goes to refit.

## v0.41.342, fix: sams.transfer_days NameError
Fix: `sams.transfer_days` could crash at the end of a day (a missing import). No other change.

## v0.41.341, campaign rules Phase 5b: red's raids per turn
Red's raids are drawn every turn and booked from the turn's free red jets, which then go to refit. Fixes a raid-intercept crash. Expect fewer raids at L3.

## v0.41.340, campaign rules Phase 5a: red plans per turn, the reaction reserve
Red plans its patrols and sweeps every turn from its ready fighters, both sides hold a 25 percent reaction reserve, and every red pair planned goes to refit.

## v0.41.339, campaign rules Phase 4b: standing cover per turn
Support assets, standing patrols and guards are planned per turn, AWACS and tankers have airframe clocks, and every planned patrol is committed to refit.

## v0.41.338, campaign rules Phase 4a: blue plans per turn, two launch waves
Blue plans every turn with two launch waves, package counts per turn, re-tasking holds and a three-turn SAM suppression. The daily planning is split into a day start and a turn plan.

## v0.41.337, campaign rules Phase 3: the 2-hour clock (Skip and Fly take one turn)
Every campaign flow goes through here.

## v0.41.336, campaign rules Phase 2b: ILS dummy aircraft, runway crater blasts, real regional wind
NOT TESTED IN DCS (the dummy, the blasts and the wind are all things only a DCS run can judge).

## v0.41.335, campaign rules Phase 2: Supplies is now Force Index (display only), and the land tankers are 8 KC-135 boom
Player-facing text where "Supply" meant a side's percentage now reads "Force Index": the Overview tab, its table header and note, the side cards (`FORCE INDEX | AIR DEFENSE`), and the briefing lines (`posture.supply_lines`).

## v0.41.334, campaign rules Phase 1: the refit clock, replacements, the runway queue, a new save format
The first step toward 2-hour turns: the clock itself arrives in Phase 3, so planning, Skip and the UI do not change yet.

## Tools, 2026-11-09 (no version change): smoke test Phase 2, rewritten to the fresh structure
Asserts check structure only (no constants, no `state.day` value, no waypoint, job or kit names, no game or hook text).

## Tools, 2026-11-09 (no version change): smoke test Phase 1, the doomed checks are deleted
Whole functions only; the survivors are unchanged.

## Build, 2026-11-09 (no version change): the release builds on Python 3.14
The `requirements-build.txt` comment and `docs/GUIDE.md` ("Python 3.13 or 3.14", was "3.12 or 3.13") follow.

## v0.41.333, no Counter-Air strike and no Standoff Counter-Air any more
The Fighter Sweep, also a COUNTER_AIR objective, is untouched.

## Rules, 2026-11-06 (CLAUDE.md only, no version change)
Crew Chief edits but does not run the smoke test; XO runs it before a release.

## v0.41.332, the hook logs where every bomb ended
The Lua hook now follows every bomb (category BOMB) to its last position plus a quarter second of its velocity and writes `imp` in `SQE_state.json`: `{t, w (type), by (shooter), x, y (height), z, g (ground height)}`, at most 80.

## v0.41.331, the ramp strike aims at the parked jet nearest the middle; the job text loses the count
After v0.41.329 the aim was exactly the middle of the nine parked jets, an empty spot between them; the run showed no jet destroyed (cause unknown: the hook does not follow CBU impacts).

## v0.41.330, the counter-air job text says "serviceable", not a parked count
The job text read "(N aircraft at the field)" with N the red wing's serviceable total (`w.available`), which is not what stands on the ramp (at most `PARKED_MAX` 8 in the mission).

## v0.41.329, the ramp strike is re-aimed at the real jets once they spawn
The strike flights are built before `_spawn_parked_jets`, so their counter-air Bombing tasks were made on an estimate (v0.41.328: the ramp slots' middle).

## v0.41.328, the ramp strike aims at the real ramp (the aim fell back to the airfield point)
The .miz showed the Bombing task 1.2 km short of the parked jets.

## v0.41.327, the Standoff Counter-Air JSOWs use Open Fire too
Same reasoning and same risk as v0.41.325: if DCS does not treat the Bombing points as designated, nothing is released; revert that one ROE line.

## v0.41.326, the ramp pass runs along the line of parked jets
The counter-air bomb task keeps its aim point (the ramp centre) and now also carries an attack heading: the bearing between the two parked jets furthest apart, when that line is longer than `RAMP_AXIS_MIN_M` 150 m (judgment call).

## v0.41.325, ramp strikers attack the designated point only (no hunting)
In his run one CBU jet dropped on the ramp, the other on the ammo depot, then both spent the rest on the depot.

## v0.41.324, the parked jets are real, untasked aircraft (v0.41.318's static watch is removed)
The ramp strike's result showed 0 parked jets counted (the debrief had only the 4 scrambled jets), and a destroyed static gives the hook no name to count.

## v0.41.323, the counter-air strikers bomb the ramp centre with the plain bomb task
Read: the carpet task (v0.41.316) was on the IP with the right aim point (the ramp, 800 m long), but the CBU-103 jets never crossed the ramp: they looped 6 to 20 km west and north of the field for about 3 minutes and dropped on the Shilka guards of `depot_nalchik`, about 13 km from the aim point ...

## v0.41.322, the AI striker's bomb task moves from the target to the IP
Read from his runs: the F-16s with GBU-31 / CBU-103 flew the whole route and crossed the target 2 km off at 6,100 m and about 530 kt, with the state's bomb count unchanged.

## v0.41.321, the bomb-push and ammo-log attempts are taken out
The JDAM no-release is still OPEN, cause unknown (queue item 18).

## v0.41.318, the debrief sees the parked jets die
Every 5 s from t=20 s the hook asks `StaticObject.getByName` for each: gone means dead, written to the `dead` table (and a `static_dead` entry in `deaths`) under its own name.

## v0.41.317, guided-bomb strikers are left alone; the AWACS watch includes the all-AI flight
Public sources: JDAM is released by the aircraft inside its own launch acceptable region ("up to approximately 15 miles", launch "from very low to very high altitude", GlobalSecurity); the CBU-103 is a CBU-87 with an INS/GPS wind-correction kit, no wings, medium to high altitude delivery (Wikipedia ...

## v0.41.316, counter-air strikers carpet-bomb the ramp
Cluster bombs are not aimed at single things, and the CBU-103 is a wind-corrected dispenser that the AI may treat like a JDAM (the release behaviour in DCS is unverified).

## v0.41.315, cover stays while the strikers sit at a gate
Cost of a wrong guess: cover flights in gated packages stay up to 12 to 15 min longer even when the strikers never hold (fuel).

## v0.41.314, sweep and escort: the hunt starts near the station, not at takeoff
Cause, from the run's mission and state file: the sweep flight's engage task (air targets within 40 nm of the target) was live from the spawn point, so Venom 1 ran down the Su-27s at about 880 kt from 250 km out (plan: 540 kt), killed all four by t=1000, and went home (most likely bingo fuel; the ...

## v0.41.313, counter-air strikes: the strike pair is required, CBU-103s on a quiet ramp, JSOW-As under air cover
The pure Fighter Sweep job has its own slots (`is_sweep`).

## v0.41.312, the AI JDAM strikers break to the side after the release point
The jet flew a U-turn about 10 km short of the release point and went home (first run to fly that shape; the SLAM-ER Hornet in the earlier run cut the same corner 7.5 km short and still fired, its reach is 130 nm).

## v0.41.311, the Missions list keeps your pick when you press FLY
Not seen in the real UI; the smoke test cannot see layout, compile check only.

## Housekeeping, the 72 tracked `.pyc` files are untracked (no version bump)
No `.gitignore` is added (XO keeps his own); XO's local ignore will keep them out.

## v0.41.310, the wind blows down the ILS runways
DCS picks the active runway by wind, so a wind from the wrong side puts the ILS on the departure end.

## v0.41.309, the Standoff Strike's SLAM-ERs aim at the site's buildings, one each
From his 12:31 run: the SLAM waypoint had weapons free and ONE Bombing task on the site's centre point; of four AGM-84H one hit the guard vehicles (Shilka, Strela) at the target and the other three went at the Sukhumi and Gudauta EWRs and an S-300 search radar (t=746 to 757), so the depot stood.

## v0.41.308, the counter-air text names the ramp (PR 2 of the parked jets)
The job reads "Counter-air at <field>: strike the jets on the ramp (N aircraft at the field)" (it said only "N aircraft"), and the briefing's target line of a counter-air strike (not the sweep) ends with the jets parked in THIS mission ("N aircraft stand parked on the ramp." or "No aircraft are ...

## v0.41.307, the dead dice code is gone (cleanup S3)
Since v0.41.304 red's planned raids are listed packages and nothing rolls an emergency any more; this removes the machinery that was left.

## v0.41.306, uniform Title Case job names
The raid jobs keep "<What> Defense: Intercept" and "Fleet Defense: SEAD / Standoff DEAD".

## v0.41.305, the fleet raid's SEAD / Standoff DEAD are their own packages ahead of it
Needs a NEW campaign day (a stored plan keeps its packages).

## v0.41.304, no more dice: red's planned raids are listed (red border), with plain names
PR B of the planned-scramble work; needs a NEW campaign (a stored day plan keeps its old packages).

## v0.41.303, raids on fields, supply sites and garrisons are player-flyable
PR A of the planned-scramble work (his decisions: red's planned raids become scrambles, no more dice; plan in `claude/sqe-queue.md` item S).

## v0.41.302, the Standoff Strike's SLAM-ER launch point asks for a cruise missile
Hornet 1 (the AI flew the player's seat) had full fuel and both AGM-84H, climbed to 30,000 ft at 500 kt as planned, passed 5.9 nm from the SLAM launch point at t=750 and fired nothing (no shot in the state file), then dropped to 5,000 ft and flew home.

## v0.41.301, the fleet-defence fight moves 25 nm further out
The fight sat 190 to 193 nm from the carrier (Tomcats fired from about 118 nm).

## v0.41.300, the scramble choice offers only the flight you clicked in your own package
No flight clicked (`flight_id` None): all you could fly, as before.

## v0.41.299, AI JDAM strikers release short of the target; the Standoff Strike builder (PR 2 of 2)
One commit: the two parts share the release-point code.

## v0.41.298, Standoff Strike: a supply strike under heavy fighter cover goes out as SLAM-ER Hornets (PR 1 of 2, the planner)
His point: "it's mostly jets that trouble our strikes" at L3.

## v0.41.297, a counter-air strike finds the field's jets parked on the ramp (PR 1 of 2)
His run: a counter-air strike on Sukhumi had nothing to hit (the target point was the garrison at the field's reference point; red jets exist in a mission only as flights that launch).

## v0.41.296, the fleet raid flies a formation: escorts ahead, bomber groups in a loose echelon
Fleet raid (edge-spawn setpiece) only; land raids and staged raids unchanged.

## v0.41.295, the buildings of a supply site no longer overlap
In his miz the three buildings stood 30 to 38 m apart, each on a ring of 18 to 30 m round the block's centre (`ROAD_BLOCK_M` 40 cap).

## v0.41.294, the scramble choice is a tall page like the Missions pane, with a FLY button on every flight of both packages
The scramble block is in a red frame, titled "SCRAMBLE:", with the emergency text; when your squadron cannot take it the reason shows and its buttons are greyed out.

## v0.41.293, the carrier raid's battle moves in another 50 nm; the raid SEAD seats are AI-only
In XO's v0.41.291 run the bombers died at 227 to 246 nm from the carrier, not at the 170 nm point: the F-14s fired their first Phoenixes at t=789 s from about 158 nm (still dashing) at Tu-22s 79 nm beyond, so the fight sits about 62 nm past the point.

## v0.41.292, the scramble has its own time and is offered on one package
Engine only; the scramble dialog redesign is the next PR.

## v0.41.291, the carrier-defence setpiece spawns every live red SAM site
It adds every live SAM site in the campaign (`AssetKind.SAM`, not destroyed, including the short-range SA-15/19/8 and field SAMs) to the sites whose ring touches the bombers' route.

## v0.41.290, the interceptors' dash no longer waits on a SEAD job
The intercept point worked out a few lines earlier was thrown away with it, so no interceptor got the dash and all of them held the carrier station 56 to 80 nm out, over the water, while the Tu-22M3s flew past 140 nm away.

## v0.41.289, the carrier raid's battle moves in to about 170 nm
Before, they picked the furthest point out from the route's outer point `w1` (220 nm).

## v0.41.288, the emergency/scramble choice is now its own dialog, not a QMessageBox
New `gui/dialogs.ScrambleChoiceDialog`, replacing `MainWindow._emergency_popup`.

## v0.41.287, every SAM threatening the carrier raid's intercept line gets its own SEAD/DEAD flight
New `threatmap.raid_inbound_sites`: every live, unsuppressed red SAM whose reach (`raid_avoid_nm`, the same `AVOID_NM` figures the lane-avoidance already uses, SA-11 bumped) touches the bombers' straight way in (target out to `w1`, 220 nm on the raid's bearing).

## Docs only: any Sonnet or any Opus version OK for builds (XO 2026-11-04)
Any Opus version is also fine.

## Docs only: builds allowed on any Opus version
The model rule in `CLAUDE.md` now reads "Sonnet 5.5 or higher, or any Opus version", in the standing rules and in the session-start model check.

## v0.41.286, more fields red in every mission; the raid CAP dashes at 500 kt
New theatre key `red_extra_airports` (Caucasus: Mineralnye Vody, Krasnodar-Center, Krasnodar-Pashkovsky, Anapa-Vityazevo, Novorossiysk): set red in every mission, no campaign asset, no new campaign needed.

## v0.41.285, every red SAM along the carrier raid's way in is live; the unit limit trims the furthest from the intercept point
The sites the raid SEAD goes for are built before and are never trimmed.

## v0.41.284, you can fly the raid SEAD: your route goes to a raid site; red's timer is 5 minutes
Before this the SEAD slot of the carrier raid could be picked, but a player SEAD flight flew a route to the package's own point, not a site.

## v0.41.283, the raid SEAD is already done when you fly the Tomcat (or any non-SEAD jet)
In the carrier raid setpiece, when the player does not fly the raid SEAD flight (`MissionBuilder._raid_scripted`): the SEAD flights are placed already past their HARM time (`RAID_SEAD_DONE_S` 150 s before the start), so they are homebound at second 0; the blocking sites' tracking radars and half of ...

## v0.41.282, the carrier raid is a scripted setpiece; red fields are red in every mission
The fleet raid's bombers and escorts no longer taxi, queue, assemble or gate.

## v0.41.281, a raid on a field is "raid defense", not "fleet defense"
New `Package.kind`: a raid intercept on a field, supply site or garrison (`extra["land"]`) reads RAID_DEFENSE; only the carrier raid keeps FLEET_DEFENSE.

## v0.41.280, the interceptors are timed to the raid
The raid's push time is now worked out BEFORE the interceptors are built (`raid_spawns._raid_clock_prep`: marshal, lane, launch point and assembly plan, no build; it draws the arrival jitter, and `_spawn_raid` uses that same number).

## v0.41.279, the fleet raid's bearing is random again (v0.41.275 undone)
Mozdok is about 213 nm from the carrier and the X-22 reaches 208 nm, so on that straight line only 30 to 50 nm of way in lay outside the missile ring, the SAM circles covered it, and no intercept point existed: the F-14s fell back to the old station shape and the F-15s and F-18s got no lane.

## v0.41.278, the interceptors launch before the mission starts; red takes longer to assemble
A player's flight is not moved (the player still leaves at the planned departure; an earlier takeoff is fine). 0 puts them back at their field.

## v0.41.277, the fleet raid starts hot on the ramp and waits for everybody
The plan adds `RAID_TAXI_S = 300` to the time it takes a batch to reach the marshal (judgment call; v0.40.10 measured 3 to 11 minutes for alert pairs).

## v0.41.276, the fleet-defence interceptors have no hold
They leave at the start, fly the SAM-bending lane (direct or bent over a blue field) at the dash speed and wait on the intercept point; their engage circle round it is on from the start (it was swapped in by the DASH flag).

## v0.41.275, the fleet raid arrives on the bearing of its own field
The bearing is now the one from the carrier to the bombers' field, plus or minus 10 degrees (the jitter is a judgment call).

## v0.41.274, the fleet raid starts with one bomber pair and four escorts airborne
Everything else takes off from the field: the remaining bomber pairs first, the rest of the escorts and sweeps last.

## v0.41.273, supply strikes outrank ordinary DEAD jobs in the daily plan
Side effect: strikes on other targets (runway strikes among them) drop (L3 10.3 to 3.9) because the strike type has a cap of 3 a day.

## v0.41.272, the one-scramble-per-sortie cap is off (a test)
A raid scramble can now be offered on every Fly click, not only when the last sortie had none (the quiet day before the carrier raid still blocks them).

## v0.41.271, the fleet-defence Tomcats carry 6 Phoenix
New `FLEET` loadout for the F-14BU in `loadouts.py`: the 4 belly AIM-54C of the heavy CAP preset, a shoulder AIM-54C on each side (stations 2 and 9, the `SHOULDER AIM_54C_Mk47 L` / `R` CLSIDs, both in pydcs) in place of the two Sparrows, 2 AIM-9M, 2 tanks.

## v0.41.270, the carrier raid folds into no mission
The fold-in block of v0.41.250 is out of `engine.merge_candidates`; the small bomber raids and every other package merge as before.

## v0.41.269, red no longer borrows SAM batteries from its rear
A destroyed red site is rebuilt in place by `sams.rebuild` after `ORDER_DAYS` 14 (unchanged).

## v0.41.268, fleet defence: when no lane is clear, the interceptors go by way of a blue field
Bent lane (`raid_spawns._raid_bent`): where neither a straight lane nor the SEAD on the blockers gives the interceptors a SAM-free dash (`_raid_blockers`), the dash goes hold point -> a blue airfield (not inside a SAM circle) -> the intercept point, each leg bent round the SAM circles.

## v0.41.267, fleet defence: the dash limit was too short; the raid SEAD goes for the sites that block the lane
Tracing XO's run found the real reason the interceptors held: at Level 3 the bombers' way in starts 160 to 165 nm from the hold point and `RAID_IP_MAX_NM` was 160, so no dash point was ever in range (not SAMs).

## v0.41.266, fleet defence: the interceptors dash to a point on the bombers' way in; anti-radiation-missile names renamed
In XO's run the Tomcats' dash went to the point they already held (HOLD, PUSH and TGT on one coordinate), and the Hornets and Eagles had no dash at all.

## v0.41.265, the build-time trim of v0.41.264 is taken out again
A new campaign plans raids at the cap already, so it did nothing there.

## v0.41.264, a fleet raid planned before the size cap is trimmed when the mission is built
The raid's size is stored in the saved day plan (`state.plan`), so a plan made before #329 kept its 24.

## v0.41.263, staged raid: every group keeps its own altitude the whole way (two bombers collided)
The run's tracks: the groups orbited the marshal stacked one above the other (0.1 to 0.4 km apart sideways, 150 to 300 m apart in height), then each climbed to one common cruise level at its own push, so group 4 climbed up into group 2 in the same column.

## v0.41.262, squadron tables show "(refitting, N)" for both sides
"Reconstitution" is the doctrinal word, "refit" the plain one.

## v0.41.261, staged fleet raid: half the bombers already on the marshal, the rest take off in batches, no "shoot at ships" order at the start
All figures are judgment calls; XO: "We'll tune on the way." Doctrine point (CIMSEC, "Kamikazes: The Legacy of Soviet Naval Aviation, Pt. 2", medium firmness): a regiment took about 30 minutes to get airborne and assemble, then went in together.

## v0.41.260, smaller bomber raids: Level 3 raid of 16 from a wing of 24, Level 2 raid of 8
Raid size (`bombers.MAX_RAID`): Level 3 24 to 16, Level 2 12 to 8.

## v0.41.259, a supply site's buildings stand beside the road
Cosmetic: placement only, nothing in the saved campaign changes, so no new campaign is needed.

## Docs only: CLAUDE.md, the go word and "untuned"
The go word for a code change is "fox 3" (with an optional effort).

## v0.41.258, road supply sites belong to the side their road connects to
The front is a cut across the roads at the line of sectors.

## v0.41.257, the fleet can be sunk
All numbers are judgment calls (no public figure applies to a game carrier); tune on XO's runs.

## v0.41.256, carrier raid, round 2: USAF share, SAMs along the bomber route, SEAD rush, the interceptors' gate
USAF share: half of the fleet raid's optional CAP flights are land-based (`Slot.land`, `packages.SETPIECE_LAND_SHARE` 0.5): a land squadron fills them, long-range fighters (F-15C) first, whatever the lead's service.

## v0.41.255, carrier raid: the CAP leash, SEAD on the launch-point SAMs, escorts on the bombers' clock
No source for any figure below: all judgment calls.

## v0.41.254, runway cratering: a field with 3 bomb hits on its runway is closed for 2-5 days
The whole field closes (one runway closes it all; XO).

## v0.41.253, runway probe: raiders immortal, victims on hold-fire (tool only)
Compile check; the .miz was rebuilt and its groups read back.

## v0.41.252, approach aids for the five fields we can take (kneeboard data only)
A taken field's mission now prints its recovery row like the four home fields.

## v0.41.251, runway probe (queue idea: disable runways; tool only, no campaign change)
A start script logs `SQERWY` lines to dcs.log (events of the RWY- aircraft, and every 20 s their position, speed, in-air flag and distance from the field), so the log shows whether a cratered runway grounds AI, whether AI can land on it, and when it reopens (forum threads say about 60 minutes ...

## v0.41.250, the carrier raid folds into missions at its time; blue CAP sized to the raiders (queue item o, part 3)
Nothing folds into the raid itself; merging off folds nothing.

## v0.41.249, the carrier raid is the full raid: 24 bombers at L3, 12 at L2, one escort per two bombers (queue item o, part 2)
A SAFE raid is the full raid or none (it needs `full` bombers and their escorts; the stop estimate uses the full raid); a DESPERATE one still sends whatever it can field (at least 4).

## v0.41.248, the carrier raid launches from stand-off and turns home (queue item o, part 1)
Its last waypoint ("LAUNCH") is on the raid's bearing, `RAID_LAUNCH_OUT_NM` 20 beyond the blue CAP station and never closer than `RAID_LAUNCH_MIN_NM` 100 to the carrier; the bombers reach it when the scramble's CAP is on station, carry the attack task there (the whole group, expend ALL: XO wants ...

## v0.41.247, a taken field gets a NEW squadron, F-16C by default or the airframe the planner is short of (queue item h part 1, PR 3 of 3)
Type: F-16C by default; A-10C when at least `NEED_MIN` 6 CAS slots, or F-15C when 6 TARCAP / SWEEP slots, went unfilled within `NEED_RADIUS_NM` 150 nm of the field over the last week.

## v0.41.246, the first squadron moves into a taken field; the player's squadron rests like any other (queue item h part 1, PR 2 of 3)
It keeps its name, counts as the field's squadron, remembers its home (`home_id`), sits out its move nights, and needs parking for its jets at the new field (tried again every night if not).

## v0.41.245, the map draws blue's supply sites and garrisons
The map window drew red assets only, so blue's depots, fuel points, road sites, refineries, factories and garrisons (58 on a fresh L3 campaign) never showed.

## v0.41.244, a field we take becomes a blue base with staged air defences (queue item h part 1, PR 1 of 3)
Before: a red field we took stayed a dead red asset and nothing ever filled it.

## v0.41.243, squadrons rest after a base-fall withdrawal and fly home on a retake (queue items h and h2)
Before: a squadron driven off a fallen field was flying again the next morning, and on a retake nobody went back.

## v0.41.242, L3 bomber raid can fire (queue item o, step 1)
A 30-day L3 sim on seeds 7, 8 and 9 held the wing all 90 days: red's estimate of blue stopping the raid sits at 0.25 to 0.28 (blue's carrier fighters always saturate the 8-jet cap), the safe window needed 0.12 or less, and the desperate test (score 1.0) never came.

## v0.41.241, supply sites along the roads, both sides (queue item i)
A NEW campaign now draws road supply sites from the 447 spots of the road net (v0.41.239): 60 at Level 1, 100 at Levels 2 and 3 (`Difficulty.road_sites`, one number per level), 65% red and 35% blue (judgment call).

## Docs only: CLAUDE.md smoke checkpoints
Adds when to run the smoke test (checkpoints only; targeted section plus a compile check for small changes; the compile check for any `.py` change, after the #297 tooltip slip).

## v0.41.240, red raids: bombers, sweep and escorts fly the clock instead of waiting at the gate (queue item n)
Now only the DEAD package (KAB-500Kr jets, `ex["dead"]`) waits at the gate; `_raid_gate_new` is built only for a raid with a DEAD package, and the bombers, `Raid Sweep` and `Raid Escort` groups are no longer gated (`build_group(gated=...)` unused by them; no `raid_gate_s` in their manifest, so the ...

## v0.41.239, the Caucasus road net: 69 routes and 447 road supply spots (queue item m, step 2 data)
Nothing in a campaign reads the new key yet: item i (quotas, defenders, which side owns a spot, ammo near bases, the #280 rule) is next.

## v0.41.238, road-net scan and road supply spots (queue item m, step 2)
Data side only: no campaign reads the new spots yet (that is item i).

## v0.41.237, road-path probe (queue item m, step 1)
A start script calls `land.findPathOnRoads` ('roads' and 'railroads') for 20 airfield pairs (short, medium, long, both coasts, the north side, the mountain gap, plus XO's Senaki-Vaziani / Tbilisi / Mineralnye Vody roads) and logs one `SQEROAD` line per call to dcs.log: point count, path length ...

## v0.41.236, a pulled-back SAM spends a travel day and cannot regenerate on it
Regen itself is rule-based (`sam_repair` 3 / 6 / 8% a night by level), unchanged.

## v0.41.235, strikers and CAS wait 15 minutes at the fighters-clear gate
Why: XO's runs showed packages barely waiting (6 and 4 min) while the air fight takes longer on every level, L1 included; he also overrides the old rule that CAS waits less because the troops are waiting.

## v0.41.234, smoke check_103: the F-15C hook no longer mentions the engine shutdown event
It now asserts the opposite (the text must NOT contain it).

## v0.41.233, fix: unescaped quotes in the ECM tooltip stopped the app starting
Cause on my side: the smoke run was skipped for #297 and nothing compiled the GUI.

## Docs only: CLAUDE.md smoke convention and learnings
Adds the smoke convention (tactical tunables are not smoked, strategic structure is) and a short learnings list to `CLAUDE.md`.

## v0.41.232, FC3 ECM: "Cockpit: ECM On / Off" messages; engine events unwired
The Settings tooltip is updated; the F-16C lamp message is unchanged.

## v0.41.231, ECM export script: the probe is removed
His F-15C flight with the v0.41.230 probe showed that `LoGetTWSInfo` (the RWR table) holds only `Mode` (0 all flight) and the other radars as `Emitters`; nothing in it followed six ECM presses (the probe rounded Power and Azimuth to whole numbers, but `Mode` is an integer and stayed 0).

## v0.41.230, ECM probes cleaned up; the Export probe now watches only the RWR table (LoGetTWSInfo)
His F-15C logs closed every route: `ECM_on`, the MCP flags, `LoGetActivityLevel` (missing), `list_indication(0)` (no ECM text), `GetDevice(0)` (nil), the external arguments and `list_cockpit_params` (212 flight-sensor names, no ECM or power entry; the watcher also merged the 134 ...

## v0.41.229, ECM probe: drop the ruled-out checks, dump and watch the F-15C's list_cockpit_params
His F-15C log of v0.41.228 answered the checks: `LoGetActivityLevel` is missing (the web snippet was wrong), `list_indication(0)` has no ECM text (315 characters of empty display slots), `GetDevice(0)` is nil.

## v0.41.228, ECM probe: does LoGetActivityLevel / list_indication / GetDevice(0) exist for the F-15C?
A web search gave XO a snippet that reads the F-15C's ECM from `LoGetActivityLevel()[104]` or from the text of `list_indication(0)`.

## v0.41.227, FC3 jets: "SQE ECM Switch" plus a "SQE ECM OFF" re-sync command
His F-15C probe log (v0.41.226) found no readable ECM or power state: LoGetSightingSystemInfo.ECM_on never moved, the failure flags never changed, no draw argument followed power.

## v0.41.226, FC3 ECM Switch: the item stays after a shutdown; the probe logs every event and samples the jet's external arguments
His dcs.log of the v0.41.225 test showed `S_EVENT_ENGINE_SHUTDOWN` firing for the F-15C but no startup line (the mission ended 57 s after the shutdown, so that proves little), and the build removed the menu item on shutdown and relied on a startup event to bring it back: if that event never comes ...

## v0.41.225, FC3 jets: one "ECM Switch" toggle; engine shutdown clears it; the player's events go to dcs.log
The F10 > Other ECM ON / ECM OFF pair is replaced by ONE "ECM Switch" that flips the jammer flag (starts off, the on-screen message still follows Settings > Experimental).

## v0.41.224, number boxes with their minus and plus buttons outside the field
At a display scale above 100% the up arrow of a Settings number box (the "60 s" Takeoff buffer) turned into a text cursor when clicked: Qt's own arrows sit inside the field and their click area drifts with scaling.

## v0.41.223, package scrub: the AI package goes home when it can no longer do its job; the AWACS calls ABORT
His run (Remarks): a 2-ship striker lost its leader, DCS sent the survivor home, but its escorts and TARCAPs went on to their stations.

## v0.41.222, blue's base air defences are always Excellent
Cause found in the code: under the default "level" Blue skill, blue's base Patriot / HAWK / AAA got no skill set, so pydcs left them at Average, while red's sites run at the level's skill (Good on L2, High on L3).

## v0.41.221, supply buildings count like wrecks toward the unit limit
A live static now counts `carcass_weight` of a unit, the same variable as a wreck (25% by default), so a 4-building site costs 1 unit; red's Shilka guard is still a whole unit.

## v0.41.220, a raid scramble builds the fields that cover the raid's target, and the sites round it
Cause, read from the code: a raid scramble built only the raided field plus the fields with flights in the package, though the war sim and the raid gate already count every field whose Patriot (40 nm) or HAWK (25 nm) covers the target (`raids.covering_fields`); and the supply circle (merge radius ...

## Docs, 2026-10-31: CLAUDE.md branch rule
CLAUDE.md now says to recreate it from `main` without asking.

## v0.41.219, the ECM script installs itself; quarter-second lamp reads; support-CAP names; About tidy-up
The script moved from `tools/` to `sqe/data/` so the exe ships it.

## v0.41.218, no CAS against a garrison north of the mountains
A CAS mission at the Nalchik SA-6 site garrison put a friendly task force and its JTAC deep behind red's lines ("Tom Cruise at Nalchik").

## v0.41.217, fix: the hook's event handler could not see DMGL ("attempt to index global 'DMGL'")
My bug: the damage-call tables (`DMGL`, `DMG_ON`, `AWUNIT`, `awdown`, `dmgCall`) were declared as locals far below the event handler that reads them, so the handler saw them as nil globals.

## v0.41.216, bold box headings on the Overview
SITUATION, THE FRONT, GROUND ODDS, COALITION, RUSSIA, TODAY'S TASKING, WARNINGS and THEATRE are bold (new `QLabel#head` style, same grey).

## v0.41.215, AWACS calls need a tuned radio; damage and mayday calls from the other aircraft
Two new top-level checkboxes in Settings > Experimental, both default ON, SQE-wide for now (refactor-day list).

## v0.41.214, the A-10C is CAS master again; strike / CAS flights hold 100 km out for the fighters-clear gate
AI-only sim (30 days x 3 seeds, player in an F-15C, AI's choice): L1 A-10C 28; L2 A-10C 162 / F/A-18C 23; L3 A-10C 175 (before, v0.41.189: L1 29/0/0, L2 60/67/19, L3 38/63/0 for A-10C / F-16C / F/A-18C).

## v0.41.213, "Show ECM status" setting
New checkbox Settings > Experimental > "Show ECM status", indented under the ECM script switch (greyed out while ECM script is off), default ON.

## v0.41.212, ECM: an on-screen message from the F-16C lamp
With the ECM script on and an F-16C player, the hook now shows "SQE sees your ECM lamp: on / off" the first time it reads the Export.lua flag file, then "ECM on" / "ECM off" whenever the lamp changes (checked every 2 s, message 6 s).

## v0.41.211, Overview readability: bar numbers outlined at the left edge, side cards top-aligned
Files: `sqe/gui/overview_view.py`, `sqe/gui/widgets.py`, `sqe/__init__.py`.

## v0.41.210, ECM hookup: your own jammer is read from the F-16C lamp, FC3 jets get F10 ECM ON / OFF
The F/A-18C (24), F-14B (2203) and A-10C (361) arguments are in the script but OFF until XO has flown them.

## v0.41.209, persistent objects: the carrier group is always in the mission, supply sites inside the merge radius are built
The carrier's scheduled CVCAP comes along whenever its window overlaps the sortie (`blue_barcap.attach` used to add it only when the package used the boat); a package that already brought its own carrier CAP gets no second one, and a day with no scheduled CVCAP in that window gets none (XO: the ...

## v0.41.208, UI pass 3: Tactical Edge Decay switch, plainer Tactical Edge text, scramble names, Russia's wings per airframe, a full skip result
Default OFF: the edge you build is kept; ON: it fades 3% a night as before (nothing fades on a stand-down night either way).

## v0.41.207, UI pass 2: the Overview restyle (coloured figures, bars, title case, notes fold away)
Colour cut-offs: supply red at 65% or less, amber 66 to 90, green above 90; every other 0 to 100 figure red under 40, amber 40 to 70, green above 70 (judgment call; the middle band is amber #E0A800).

## v0.41.206, UI pass 1: Help menu with About, Tactical Edge in its own tab, the terrain-scan UI is gone
The shore and river margins keep their saved values (no control).

## v0.41.205, the fighters-clear gate: no spend at spawn, watched on the way in, goes home instead of pushing
The distance trigger now waits until the lead is in the air and within `ARM_S` (240 s) of the gate's clock time, and after a clean check the flight is WATCHED until it is `WATCH_COMMIT_M` (25 km) from the target: red fighters that come up meanwhile hold it, once (`gs.watch`, `gs.rewatched`).

## v0.41.204, a dug-in garrison under one or two SA-11 / SA-10 sites goes in behind their SEAD (A-10s back earlier)
A garrison (a red SAM site's or field's ground guard) was never offered as CAS while any long-range site covered it (`ObjectivePlanner._garrison_cover`), so the A-10s waited for the site to be dead.

## v0.41.203, strikers wait for the air to clear (the fighters-clear gate); the bombing task drops the whole load
Radars down but fighters about: the AI flight holds outside (the same orbit hold as for radars), rechecks every 30 s (was 60), and goes in all the same after `acap` seconds, `AIR_HOLD_STRIKE_S` 240 for a strike, `AIR_HOLD_CAS_S` 150 for CAS (judgment calls: 240 is about what the Day-2 fight lasted ...

## v0.41.202, the shipped ground-height grid now comes from SRTM
Checked against XO's DCS scan, 97,500 cells: from E36 to E45.4 the average ground agrees to about 15 m on average (under 1% of cells in E36 to E44 are more than 150 m off); east of about E45.5 the DCS scan is empty (a flat 10 m, the edge of the DCS map) while SRTM has the real mountains, which is ...

## v0.41.201, the ground-height grid can be built from open SRTM data (tool); the Settings line names its source
Instead of shipping a grid made from DCS's own scan, the shipped grid can now be built from NASA / USGS SRTM (public domain) via the AWS open terrain tiles.

## v0.41.200, SQE ships its own ground-height grid
Measured against the 1 km grid on 300 random legs of 30 to 150 km (5 nm corridor): highest ground never lower, +38 ft on average, +361 ft at the 95th percentile (a leg over a narrow ridge gets flown a little higher, never lower), +1,083 ft worst; radar visibility share 0.02 different on average ...

## v0.41.199, the campaign draws its sites from the condensed site list; a transferred SAM needs a setup day
Step 2 of the terrain data condenser (step 1 is v0.41.198).

## v0.41.198, the terrain data condenser (step 1: the tool and the site list)
For each of the 13 sectors of the front chain it holds spots for ground units (on a scanned road point), SAM sites (off the road, flat ground) and supply (near a road, flat): 20 / 12 / 8 per sector (XO 2026-10-29, judgment call).

## v0.41.197, SAM transfers take 1 to 3 days again; an order from home takes two weeks; the SAM code names say what they do
The two weeks belong to the other path, the plain rebuild of a dead site, which is the order from home (the US for blue, the motherland for red).

## v0.41.196, SAM orders take two weeks; the replacement cost is built but priced at zero; "Pilot Influence" and "Air Tempo" become "Tactical Edge"
With a 1-week order and 1x debt red had a SAM on 53% of days. 2x and 3x debt were no better and pulled red's supply to 0.34-0.48.

## v0.41.195, JSOWs launch with the HARMs
His run: HARMs launched 545-682 s, JSOWs 752-904 s.

## v0.41.194, fighter stations keep 45 nm from a live SA-10
The station point was kept 35 nm out, but the racetrack's near end swings 5-9 nm closer.

## v0.41.193, CAS columns start out of gun range
Risk: a stall short of the meeting (6 km stalled on 10-28).

## v0.41.192, fuel farms and depots are buildings (both sides)
Fuel farm = three tanks and a store; depot = two warehouses and two ammo bunkers (pydcs `Warehouse` statics, the models blue's raid targets already used).

## v0.41.191, defensive pairs stay closer to their cover (both sides)
This shortens the chase, it does not end the long-range duel: the BARCAP circle (the leash) is still the cause of chases beyond cover, which is a bigger change not made here.

## v0.41.190, the CAS columns patrol first so they meet at the CAS TOT
In the F-16C CAS run (13:21) the T-80Bs fired at 362 s, the six Abrams were dead by 741 s and the Mavericks started at 841 s: both columns reached gun range about 8 minutes before the CAS flight (the red column crept from 30 s, the task force arrived at its stop point at about 5 minutes).

## v0.41.189, A-10Cs keep the quieter CAS jobs
Sim of #250 (30 days, 3 seeds a level): A-10Cs flew no CAS on L1 or L2 and only the overflow on L3, because "red fighters reach the target" (`n_fl` above 0) was true for almost every job.

## v0.41.188, Vipers and Hornets fly CAS (Mavericks), player-flyable
Planner (`packages._pick_squadron`): CAS goes to A-10C squadrons when no red fighter can reach the target (`n_fl` 0) and to jets when red fighters can (`CAS_JET_SWAY_NM` 400 is a soft preference, the other kind is still used when none is free).

## v0.41.187, road scan covers the ground-war sectors; supply sites reach roads as far as columns
Measured on nine new campaigns (L1 to L3, three seeds) against XO's road scan: after the snap 93% of columns and 100% of fuel farms were within 1.5 km of a road, but depots 91% (the 3 km limit left 9% out), and the columns and garrisons of the Gelendzhik - Sochi sectors were 45 to 54 km from the ...

## v0.41.186, front-line columns move onto roads up to 6 km away (older saves too)
Measured with XO's road scan (4101 points, 2 km grid) against the five CAS runs of that day: three had every column within 1.2 km of a scanned road, two (the kissing-distance runs) had them 3.4 to 5.2 km away, beyond the campaign's 3 km snap and the mission's 1.5 km snap, so the columns stayed in ...

## v0.41.185, TARCAP pull-back: it protects the package, it does not hunt
Risk: more bandits reach the package through the gap between the two circles.

## v0.41.184, ECM probe v2: air start, RWR / warning-panel / display logging, parser fix
Exercised against a stubbed DCS API (lupa); not in DCS.

## v0.41.183, ECM switch probe tools (tools only, no gameplay change)
NOT verified in DCS: these are the tools to find out.

## v0.41.182, Kneeboard page 1: the RECOVERY block moves to the bottom
At the top, with the task line under it in grey, the recovery data read as if the target belonged to it.

## v0.41.181, TARCAP holds back and chases less (CAS and strike)
All judgment calls; the cost may be a few more A-10s lost to bandits that reach them before the Eagles shoot.

## v0.41.180, CAS columns drive on roads
Both CAS columns were driven `OffRoad` in a straight line, so the blue task force cut cross-country through the forest and met red's column among trees (kissing distance, no fire).

## v0.41.179, The CAS task force stops 1.5 km short of the contact point
The 15:30 and 15:44 runs again ended with the blue task force and red's lead vehicles a few hundred metres apart in dense forest, neither side firing (the earlier run closed to 187 m).

## v0.41.178, Kneeboard RECOVERY block (ILS / TACAN / ICLS) and the BASECAP circle follows its orbit
The ILS is for the runway named; the other end has none.

## v0.41.177, CAS fighter cover stands within reach of the A-10s
A CAS TARCAP / escort under a covering SA-10 stood 35-40 nm from the A-10s (`profiles.station()` anchors to 0.85 x the SA-10's reach), out of engage range: Enfield 1 (4 F-15C) fired 3 AIM-9 and no AIM-120 in run 1 while red Su-27s killed the A-10s after TOT.

## v0.41.176, New Campaign: the Pilot Influence checkbox says only what it does
The checkbox still read "Pilot Influence: your sorties affect the war (you can lose it if you don't fly)": #238 fixed the Settings text and the tooltip but missed this label.

## v0.41.175, A fixed Tor site over a CAS target gets the HARM escort; the "behind the SEAD" wording and a briefing target line
Not counted: a Tor that travels with a column (`fsam_`, the A-10s' own job), strikes and the strike gate (`covering_sams` without `short` is unchanged).

## v0.41.174, The coalition's supply floor is 35%
With red CAS in (v0.41.172), L3 sims (6 seeds, 120 days, optimistic pilot, influence on): 0.30 made flying every 3rd day a coin flip (3 wins, 1 defeat, 2 open); 0.35 wins it 6 of 6 (78-110 days), flying daily wins in 58-85, idle skipping still loses 4 of 6; 0.40 barely punishes idle (1 loss in 6).

## v0.41.173, Pilot Influence text: off does not mean the war cannot be lost
With Pilot Influence off the war plays on its own and, since red CAS (v0.41.172), L3 is lost in about two runs in three (6 seeds, 120 days; the corrected sims never won).

## v0.41.172, Red close air support in the ground war
Each day red flies `RED_AI_CAS` strikes (L1 0, L2 1, L3 1) at the front-most blue sector facing it; one succeeds with chance `RED_CAS_P` 0.30 x red's surge, less half of blue's AIR tempo, less `RED_CAS_BARE` 0.15 when it has neither cover nor an escort; a success takes `RED_CAS_CUT` (10%) off that ...

## v0.41.171, Air tempo: credit for what the whole mission did; a bad sortie takes nothing back
A kind takes the larger of its grade step and its credit, not the sum.

## v0.41.170, The CAS task force starts closer
Cause of the stalls unknown (DCS ground pathing); this hides it for short trips.

## v0.41.169, State file: tracks of the CAS columns
Diagnosis only; no behaviour change.

## v0.41.168, The TARCAP stands further back
Smoke bound in check on the TARCAP distance 28 -> 38.

## v0.41.167, A strike's SEAD escort fires HARMs at the SAMs that cover the target
`strike_tasks._sead_attack_tasks`: the covering SA-2/3/6 (gate) sites get HARM tasks for a STRIKE package as well as a CAS one (same window as CAS).

## v0.41.166, The coalition's supply floor is 30%; air tempo runs 0 to +40%
Sims (L3 F-16C, 5 seeds, 120 days, red 0.55): idle 3 red wins of 5, flying stand-in 0 red wins (2 coalition wins, 3 still open); L2 unchanged (coalition wins in about a month either way).

## v0.41.165, Settings: Pilot Influence moved below the whole Weather block
The row and its description now come after the Weather block.

## v0.41.164, Nothing to fly keeps your Pilot Influence; a box when the war ends
The GUI shows one box, titled VICTORY or DEFEAT with the ending's name, with the same story line as the Overview, the moment the war ends (a flown sortie, a skipped day or the dev skip).

## v0.41.163, Fewer MiG-31s, and they sit deep
A MiG-31 is a big interceptor that works from rear bases under ground control, so:

## v0.41.162, Friendly errors for saves this version cannot open
Loading a save that this build cannot read no longer shows a traceback.

## v0.41.161, Pilot Influence also switches air tempo
With Pilot Influence off, `tempo.get` returns 0 and `tempo.record` moves nothing, on top of the red surge: your flying changes nothing in the war sim.

## v0.41.160, Pilot Influence
New setting `pilot_influence`, on by default, in New Campaign and Settings > Campaign (like Weather and AI Skill: an app setting, copied into the campaign when it is planned and simulated).

## v0.41.159, The carrier moves along the campaign
The fleet no longer sits at a fixed point 160 km west of Batumi.

## v0.41.158, Strikes and CAS go in behind the SEAD
On L2 and L3 most jobs for a Viper or Hornet were DEAD, because every strike and CAS target under an SA-11 or SA-10 was blocked until a DEAD cleared it.

## v0.41.157, CAS task force stops at the contact point
From his 15:38 run: the A-10s killed 11 of 19 red units in 3 minutes, but the friendly task force arrived about 12 minutes later (DCS ran its off-road column about 36% slower than planned) and then drove 2.5 km past the red column.

## v0.41.156, Red zerg, part 2: the mass raid in the mission
The mission side already built big raids in several groups with SEAD and DEAD groups ahead of them (part 1 made L3 raids 6 to 8 bombers, 12 on a wave day); this makes them proper zergs.

## v0.41.155, Red zerg, part 1: red can win (ground and war model)
This is the war-model half; the mass raids you fly come next (part 2).

## v0.41.154, L1 gets museum-piece SAMs; Ctrl+Space only in AI-Test
Story premise: a shadow sponsor keeps the insurgents properly funded and armed, so their old SAMs work at full health.

## v0.41.153, Story wording and Ctrl+Space everywhere
Merged #217 before this landed, so it is its own change.

## v0.41.152, Campaign Revamp Stage C4: polish
Overview: a "Today's tasking" card: the day's packages by kind (CAS, strike, SEAD / DEAD, counter-air, patrol, fleet defence), how many your squadron can fly, or why it has none (`overview_detail.tasking`).

## v0.41.151, Window size and position, and a developer shortcut
The window first opens at 90% of the usable screen (the taskbar is left out), at most 1700 x 960 and never under the 1100 x 700 minimum, centered on the screen it opens on.

## v0.41.150, Campaign Revamp Stage C3: the stories, and the ending
Levels 2 and 3 are Russia against Georgia and a US-led coalition; level 2 is level 3's story with a smaller Russian force, the victory at Sochi and a smaller counter-attack.

## v0.41.149, Campaign Revamp Stage C2: Situation panel, detail tabs, scramble fix
SITUATION PANEL (Overview, top left): the full Background text, scrollable, and the Intent, in a panel with a Hide / Show button; the posture label and one "Now" line (the posture's line; at the end of the campaign the ending text) stay pinned at the bottom open or closed.

## v0.41.148, Campaign Revamp Stage C1: the Overview figures
POSTURE replaces the three phases (`narrative.PHASES` is gone; `narrative.phase()` now returns the posture).

## v0.41.147, Air tempo
Four job kinds: CAS, STRIKE, DEAD (SEAD / DEAD / Standoff) and AIR (sweeps, patrols, intercepts).

## v0.41.146, Campaign Revamp Stage B4: Level 1 raids
Which rule blocked L1 raids: every airfield, depot and garrison of ours sits under a live Patriot / HAWK, and red raids a covered target only with a Su-24M wing that can field a SEAD group (v0.41.125).

## v0.41.145, Campaign Revamp Stage B3: detachments and the no-hunt thresholds
The detachments along the road already exist as the sectors of the push: each has a red and a blue force and a dug-in forward position (`rfwd_N` / `bfwd_N`, v0.41.102), so the red-side sectors are Sochi to Gelendzhik 4, Gelendzhik to Krymsk 1, Gudauta to Sochi 2, Sukhumi to Gudauta 1 (it was 2; XO ...

## v0.41.144, Campaign Revamp Stage B2: depots and the supply loop
Depots and fuel on both sides now matter: they feed the ground war, they can be struck, they mend on a timer, and they change hands with the bases.

## v0.41.143, Campaign Revamp Stage B1: the push
The ground war is now a march across red's airfields, and victory is by ground only.

## v0.41.142, Campaign Revamp Stage A3: red's air roster by type, not by dice
Red now starts each level with a fixed ROSTER of jets per type, placed by rules, instead of a total split over fields with a random type per field.

## v0.41.141, Campaign Revamp Stage A2: the Level 1 insurgents never drop below 70% supply
It reaches everything that reads red's supply: the daily ground fight and reinforcements, SAM rebuilds and SAM-order transit time (v0.41.140).

## v0.41.140, Campaign Revamp Stage A1: SAM orders are a fixed feature
Both sides' SAM orders (`sams.red_orders`, `sams.blue_orders`) now always run overnight, at every level.

## v0.41.139, engagement circles slice 2: the long-range TARCAP stands behind and aside of the short-range escort
Measured first on the identity set: no package has a short- and a long-range TARCAP together (one TARCAP flight per package, and the planner gives it a long-range jet first), so there was nothing to stagger there.

## v0.41.138, engagement circles slice 1: the TARCAP circle meets the BARCAP circle
Measured on the identity set first (84 missions, 120 TARCAP circles): matched inside each mission, every TARCAP has a BARCAP circle, and 9 of them left a strip of 0 to 9 nm between the two circles (my first count, 33 gaps up to 37 nm, paired circles from different missions and was wrong).

## v0.41.137, the CAS target column stays at the CAS point
The column is built at the CAS point and only creeps 1.2 km toward your side (at most 3.5 m/s); the friendly task force starts at most 6 km from the contact point (was up to 10 km).

## v0.41.136, Bug B: the war sim's red air cover counts fighters only
With the planned striker zerg that would have made every strike harder.

## v0.41.135, reactive dispatch and emergencies are always on
A settings file that had either off is set back on at load.

## v0.41.134, the Resume button looks like a button
It is now a solid Fly-blue button, "Resume sortie in progress" (same style as FLY; shown only while a sortie is waiting for results).

## v0.41.133, Settings and notice clean-up
Settings > Campaign: the Weather description now sits under the Weather dropdown (it had drifted below the AI Skill text).

## v0.41.132, no RCV point on the player's own carrier flight
It is now added to AI flights only (and to the player's flight when the AI flies it, the all-AI test), as the land-field recovery point already was.

## v0.41.131, the unit limit counts the whole mission again; merge radius 15; "later packages" setting
The 500 ceiling in `sqe/data/limits.json` stays in the code but is dormant (250 is lower).

## v0.41.130, Overview: ground-war text moved left, blue SAM rings, damage-aware rings
The ground-war sector lines, BARCAP cover lines and bomber lines moved from above the map to a "GROUND WAR AND PATROLS" card under the conflict text on the left.

## v0.41.129, red SEAD covers every battery that covers the target
In Georgia the fields are about 20 nm apart: Kutaisi is covered by Senaki's and Kobuleti's batteries too.

## v0.41.128, the raid gate sits clear of the neighbouring fields' SAMs too
The raid was on Kutaisi; the gate, 48 nm from Kutaisi, lay 28 nm from Senaki's Patriot, which killed RAID-B-3 at 90 s and RAID-D-2-1 at 354 s.

## v0.41.127, carrier flights keep their height until 30 nm from the boat
Hornets and Tomcats on every carrier return did the same.

## v0.41.126, red bombers wait outside the Patriot's reach until the radars are down
Hold the bombers at a gate, abort if the radars stay up.

## v0.41.125, red raids: SEAD first, no dice
Red raids on fields had a 60 % (L3) / 20 % (L2) roll for the SEAD group, so many raids flew straight into the Patriot / HAWK (XO's Senaki raid: 4 of 4 bombers shot down, no SEAD).

## v0.41.124, a scramble you do not take is folded in wherever it is
The mission is built around the package you picked (its circle and window); every unit of the scramble that started in its window comes along, rooted on that package's time.

## v0.41.123, alert pairs: the clock call is no longer dropped, and they dash to the station
Tracks: red alert pairs came within 19 to 28 nm of the F-14 TARCAP and nobody fired (ROE is the DCS default on both sides; not the cause).

## v0.41.122, state file: missiles left on the shooter
Read it as about one high: DCS may count the missile just fired.

## v0.41.121, a scramble you take brings along the packages that were hidden in your original
The scramble's own finds come first; six packages at most; the usual unit cap trims the furthest.

## v0.41.120, red alert pairs fight at their station and are called in time; the TARCAP circle reaches toward red
Tracks: two alert pairs (Su-27 Sochi, MiG-29A Gudauta) were called at 1040 / 950 s and airborne at 1248 / 1286 s, 140 to 175 s after the TOT (1111 s); they orbited at 22,000 ft 24 nm from the F-14 TARCAP (Uzi 1, 26,000 ft) for about 12 minutes.

## v0.41.119, contest: TARCAP on the threat axis, red guards fight for their sites, red's stations reach forward
TARCAP AXIS (`fighter_stations.axis_station`, used in `mission_builder`'s TARCAP branch after the v0.41.118 pull-in): the station is `TARCAP_NEAR_NM` (16) from the middle of the shooters' launch points on the bearing toward red's nearest planned patrol station or live fighter base ...

## v0.41.118, TARCAP in closer to the shooters; red site-guard call-in waits for the strike
TARCAP STATION (`mission_builder._plan_stations`, the TARCAP branch): after the step back it now moves toward the middle of the shooters' launch points, 1 nm at a time, until it is `TARCAP_NEAR_NM` (16) from it, never closer than `TARCAP_BEHIND_NM` (8) to the JSOW point and never into a SAM ring.

## v0.41.117, red's DEAD package: 4 + 4 Su-24M KAB-500Kr, gated on the battery's radars (step 2 of 2)
PLAN (`PackageBuilder._land_raid_plan`): behind a SEAD group of 4+ jets, `extra["dead"]` = 8 (behind 8 SEAD jets, if the wing has 8 more Su-24M beyond the bombers and the SEAD group), else 4 (if it has 4), else 0; `dead_cover` = 4 fighters of the raid's escort type.

## v0.41.116, red's SEAD package: 4 + 4 Kh-31P jets with an escort and a TARCAP (step 1 of 2: the DEAD package and its gate come next)
SIZE (`raids.arm_jets`): a full-strength Patriot AND a HAWK live: 8 Su-24M, two four-jet flights (16 Kh-31P); the first on the Patriot, the second on the HAWK.

## v0.41.115, red patrols called in at the right time and place; fighters in first and closer
Their circle (25 nm) did not reach the SEAD shooters 36 nm away.

## v0.41.114, blue defensive missions: stations up the raid's way in, a base CAP for the intercept, and a fix to the call-in script error
Also his mission-load error `attempt to call global 'SQE_CALLIN' (a nil value)`.

## v0.41.113, BARCAP stations pushed forward
The orbit centre moves out toward the threat so the two sides can snipe at long range while the defender is still inside its own SAM cover.

## v0.41.112, blue BASECAPs called in with the alert pairs (step 2 of 2, blue side) and a fix to red's stay time
BLUE CALL-IN (`RaidSpawns._blue_callins`): in a defensive mission (a raid scramble folded into yours, or a package that defends the fleet) every blue base CAP and carrier CAP (relief and standby pairs too) that can answer gets the same extended route as red's: after its home leg, HOTSPOT, BACK, the ...

## v0.41.111, red BASECAPs called in with the scramblers (step 2 of 2, red side)
The patrols should be called to the hotspot when the scramblers are called, and fly back to their station afterwards.

## Tools only (no version bump): call-in probe, fourth version
Problem with the flag route: a pair whose shift ends, or that bugs out, would also fly the hotspot leg.

## Tools only (no version bump): call-in probe, third version
What the run did show: a CAP pair goes about 40 nm out for a visible air target by itself, and the survivors turn back to their station afterwards.

## Tools only (no version bump): call-in probe, second version
The first run's hint: V3 (flag-released orbit, hotspot waypoint, waypoint back) did return; the pushed tasks were inconclusive.

## Tools only (no version bump): call-in probe
Step 2a is a test of the DCS mechanics, not the feature.

## v0.41.110, red patrols first (step 1 of 2)
PATROLS FIRST: `reactive.plan_red` now holds one pair per BARCAP area a wing flies today out of the reinforcement draw.

## Tools only (no version bump): AWACS tuning probe
Mission Editor "cockpit parameter" triggers try about 36 guessed parameter names in three units (MHz, kHz, Hz); each fires once as an on-screen message and a `SQEPROBE` line in dcs.log.

## v0.41.109, the quiet day, the carrier CAP on the setpiece, and the big hit (part 3 of 3)
QUIET DAY: red now STAGES the carrier raid (`bombers.decide` -> `stage`, `QUIET_DAYS` = 1).

## v0.41.108, the carrier raid in the mission: big raids are several groups (part 2 of 3)
A raid of more than 4 bombers (or escorts) is now several groups of nearly equal size (12 = 4+4+4, 6 = 3+3).

## v0.41.107, the carrier raid is a flyable setpiece (part 1 of 3: package, list and right pane)
The red bomber raid on the carrier (FLEET_DEFENSE aimed at the carrier) is no longer AI-only.

## v0.41.106, Mozdok's own escort squadron (bomber trump card, step 2)
Red's Mozdok wing now holds a second squadron: Su-27s flagged `role="escort"` (L1 none, L2 8, L3 16; `Difficulty.bomber_escort_wing`, a judgment call: 2 escorts per bomber for the biggest L2 raid, 8 bombers' worth at L3; no source for the size).

## v0.41.105, red's bombers are a trump card (step 1: background sim)
Red launches the Tu-22M3 carrier raid only (a) in a window it judges safe (estimated chance the raid is stopped under `bomber_safe_p`: L3 0.12, L2 0.06, L1 never), cooldown 8 days, or (b) when desperate (air/command losing, Mozdok under attack weighted 0.5, front in its last stage), cooldown 5 ...

## v0.41.104, the unit limit counts only the base mission; merged packages are bounded by the radius and a fixed ceiling
Settings > Mission Build "units max" (default 250) now counts the BASE mission only (your package, its support, its sites, the reliefs, standby and alert pairs, reinforcements).

## v0.41.103, the ground war on the Forces page
Forces > new tab "Ground war": one row per sector with the enemy and friendly force as bars and the forward garrison each side holds there (a dash where that side holds nothing in the sector).

## v0.41.102, forward garrisons (both sides, every sector)
Every sector now has a dug-in forward garrison for each side: red `rfwd_N` (state.assets) and blue `bfwd_N` (state.blue_assets), 3 km either side of the sector centre.

## v0.41.101, in-universe scramble text, and raid scrambles fold into your mission
An emergency you cannot take no longer says why ("the F-16 doesn't do CAS", "no free pair").

## v0.41.100, tankers and AWACS on the Forces page, blue air defences per site
Forces > new tab "Tankers and AWACS": each support asset (E-3A, E-2C, KC-135, KC-135 MPRS, S-3B; the red A-50 dimmed, "not flying yet"), its type, base, serviceable / authorized airframes, cycle (time on orbit and turnaround), hours of cover today (from `state.barcap["support_flights"]`) and a ...

## v0.41.99, hot runway starts at your own field become a sub-setting
Then the subsetting is the one where it does it even on same base ...

## Docs: audit of stale text (no version change)
`docs/GUIDE.md`: Settings now lists six tabs (Experimental, hot starts at the ramp in General); the Missions "All packages" line says the list is display-only (v0.41.93); the AI-only patrol line names all four support patrols.

## v0.41.98, hot runway starts move to Experimental
"Hot starts on the runway (AI flights)" moves from Settings > General to Settings > Experimental.

## v0.41.97, hot runway starts at your own field (phase 2)
With "Hot starts on the runway (AI flights)" on, AI flights from YOUR field start on the runway too, but only after you are rolling: the earliest release is your takeoff time + 60 s (the 60 s stagger), and the hook (existing `PRWY` rule) also waits until you have actually taken off.

## v0.41.96, hot starts on the runway for AI flights (phase 1)
New setting, Settings > General, "Hot starts on the runway (AI flights)", off by default.

## v0.41.95, hot-ramp setting moves to General
The hot-start checkbox moves from Settings > Experimental to Settings > General (next to the other "how a sortie runs" options) and is retitled "Hot starts at the ramp (scramble pairs)".

## Docs: CLAUDE.md code map (no version change)
The Project's `barcap-plan.md`, `red-arm-plan.md` and the design notes copy were refreshed.

## v0.41.94, red's SEAD group is sized like blue's salvo
Thresholds mirror blue's HARM salvo (v0.41.83) and are judgment calls; 2 Kh-31P per Su-24M is from Wikipedia (Kh-31).

## v0.41.93, "All packages" is display only; no "are you sure" on a stand-down day
The Missions page list choice (My squadron / All packages) now only decides what the list shows.

## v0.41.92, hot-ramp scramblers launch earlier; fuel lines in the debrief
Read from XO's 2026-10-21 runs (`alerts` called / airborne times): with hot ramp on, a pair took 324 to 566 s from the call to the air at Gudauta and 283 to 369 s at Nalchik; the hidden runway start is about 2 minutes (`ALERT_TAXI_S`).

## v0.41.91, scramblers take a station and fly a complete route
Read first (runs of 2026-10-21): red alert / reinforcement pairs had one `INTERCEPT` point ON the target with an orbit and nothing after it; red patrols (Bandit, Relief, Standby) ended at `CAP2`; blue alert pairs had a `CAP` point exactly on the raid's target (inside red SAM reach in the 2026-10-16 ...

## v0.41.90, red's base CAPs are spread through the day
Cause: each red patrol area flew its day's sorties back to back from the start of one 6-hour wave (`redair.plan`), so a field's whole day of patrols sat in one to three hours (Sukhumi 00:00 to 00:50, for example) and a morning mission found most areas empty.

## v0.41.89, BARCAP status line and shorter Experimental settings
The Overview's theatre summary now ends with "BARCAP cover today", one line per base or carrier (the share of today's 24 h each blue area, by direction, has a pair up, from the plan in `state.barcap["blue_cover"]`; the patrols fly 06:00 to 22:00, so 67 % is the most) and a line with the planned ...

## v0.41.88, HAVCAP and tanker CAP are planned chains of their own
Pairs stay two hours (the tanker-guard endurance); the number is the same patrol share by level as the BARCAP (10 / 20 / 40 % of full cover), at least one sortie per asset.

## v0.41.87, tankers and AWACS as assets (step 1: airframes, windows, losses)
Blue: E-3 "Overlord" 6 airframes (USAF has about 30 E-3s, 26 at Tinker over four squadrons; Wikipedia), E-2C "Magic" 4 on the carrier (a VAW squadron has four, globalsecurity.org), KC-135 "Arco" 8 (the 465th ARS operates eight KC-135Rs, globalsecurity.org), KC-135MPRS "Texaco" 8 (judgment call) ...

## v0.41.86, blue's patrols count in the background raids (BARCAP background sim, step 2)
A base patrol on station now matters to raids nobody flies.

## v0.41.85, blue's base CAP and carrier CAP are a daily plan (BARCAP in the background sim, step 1)
Each day plans, per blue field or boat that has a BARCAP area, a few sorties of a fighter pair through 06:00-22:00 (airframe endurance as in barcap.py: 30 min F-16 / Hornet, 2 h F-14 / F-15C).

## v0.41.84, red anti-radiation missiles, step 1: a Su-24M SEAD pair ahead of a field raid
A Su-24M raid on one of our airfields that has a live Patriot or HAWK may bring a pair of Su-24M with Kh-31P (`raid_arm`: Level 1 never, Level 2 20 %, Level 3 60 %; judgment calls).

## v0.41.83, SAM borrowing defaults to off
The Experimental tab's Red / Blue borrowing switches now start unticked; tick them to get SAM orders by need (v0.41.67 / .68).

## v0.41.82, HARM salvo scales with the SAM cluster (Standoff DEAD)
The Standoff DEAD package's HARM flights were always 2 + 2 jets whatever surrounded the target.

## v0.41.81, Experimental settings tab: borrowing per side
"Borrowing" = the SAM orders by need (`sams.red_orders` / `sams.blue_orders`: a battery is moved from the least-threatened site to a threatened one).

## v0.41.80, hot ramp scrambles at land fields (experimental, off by default)
New setting (Settings, "Hot ramp scrambles at land fields", off by default; `hot_ramp_scrambles`).

## v0.41.79, BARCAP as planned coverage, step 3 (third slice): a CAP pair that loses a jet, goes winchester or hits bingo is replaced
The hook watches every covered pair (`COVER` in `sqe/debrief.py`, checked every 10 s): a jet missing, all missiles gone (only once the pair was seen armed), or fuel under `BINGO_FUEL` (20 %, judgment call).

## v0.41.78, BARCAP as planned coverage, step 3 (second slice): blue base / carrier / HAVCAP / tanker CAPs rotate
Until now a base CAP, carrier CAP, HAVCAP or tanker CAP sat on station for the whole mission, however short its legs (a jet that could fly 3 hours on one load).

## v0.41.77, BARCAP as planned coverage, step 3 (first slice): red patrols get their relief in the mission
The planned chain (v0.41.73) has the next sortie of an area start 10 minutes before the one on station leaves.

## Smoke test step 2 (tools only, no version change): every section passes on its own
Campaign ids are random, so seeded checks could pass or fail by luck (`check_47` "no flyable SEAD flight", the HARM point 33.8 vs 35 nm).

## v0.41.76, red's patrol stations lose the old fixed keep-outs; the ships' reach is a SAM ring
Their stations are BARCAP stations (v0.41.73) that stay outside blue's SAM rings, and now outside the carrier group's real reach too: `barcap.FLEET_REACH_NM` 70 nm (measured: CAP pairs were killed 51 to 67 nm out) is a ring in the SAM-clear rule, and `CAP_FLEET_KEEPOUT_NM` (the boat's CURRENT ...

## v0.41.75, red patrols pushed behind the target by the keep-out are left out
Cause: `_plan_cap_stations` then pushes every station away from our marshal point, fields and the carrier (`RED_KEEP_NM`, 130 nm round the boat), and that push moved a station that was fine into the back of the target.

## v0.41.74, BARCAP as planned coverage, step 2: the mission side (the checkpoint)
Blue's carrier CAP and base CAP no longer face "the nearest enemy field": each takes the BARCAP area (v0.41.73) of its asset that faces the mission's target (the area whose direction is closest to the bearing from the asset to the target; with merged targets this is the main target's, a judgment ...

## v0.41.73, BARCAP as planned coverage, step 1: planning and state (red's patrols fly it)
Every defended asset gets BARCAP areas: red's fighter fields and blue's fields and carriers.

## v0.41.72, AI boat flights land for real; the hook removes them after the pattern
Now it gets the real Land waypoint tied to the ship (as when AI landings is off), so DCS homes on the moving boat itself.

## v0.41.71, Navy flights are recovered near the boat that has steamed on
The tracks show them joining the tanker Texaco 1 from about 1800 s and flying its racetrack with it; they never reached their RTB point.

## v0.41.70, AI Skill for Red and Blue
New "AI Skill, Red" and "AI Skill, Blue" settings (XO 2026-10-21: "DCS is kinda iffy when the AI is set pretty high, like they cheat"), on the New Campaign page and in Settings > Campaign (the same two settings, like Weather; they apply from the next mission).

## v0.41.69, blue Patriot and HAWK batteries stand apart
Cause: the battery was laid out by pydcs's star formation, 20 m between units.

## v0.41.68, red SAM orders by need
Red orders SAM batteries by the same rule as blue (XO 2026-10-21: "SAMs can be ordered by both sides").

## v0.41.67, blue SAM orders by need
Each night, at most one order: the most threatened field (nearest to an enemy fighter field) with a destroyed site asks for a battery of that kind; the sender is the field furthest from the front that has a standing one (health 0.6 or more) and sits at least 20 nm further back than the receiver ...

## Unreleased (tools only, no version bump), smoke test split into sections
Step 1, no change to what is checked: the 2,300-line function is cut at its version-tagged blocks; what a section borrows from an earlier one is listed at its top (`a, b = c.a, c.b`) and what it leaves for later at its bottom, through a shared `Ctx`.

## v0.41.66
A mission build can no longer freeze in pydcs's scattered formation (found 2026-10-21 through the smoke test, which stalled about one run in three; XO: "prioritize the smoke test"). pydcs's `VehicleGroup.formation_scattered` retries each vehicle's random point with `while True` and its ring is ...

## v0.41.65
Red's SAM clusters follow the same placement doctrine as blue's (PR 4 of the SAM build; XO 2026-10-21: "follow doctrine and adjust as I test").

## v0.41.64
Blue's air-defence sites sit at their own place, doctrinal with a seeded jitter (PR 3 of the blue SAM build; XO 2026-10-21: "doctrinal, but randomness on the exact positioning so no two campaigns will be exactly the same").

## v0.41.63
Blue's air-defence sites are damaged, repaired and rebuilt one by one, like red's (PR 2 of the blue SAM build; XO 2026-10-21).

## v0.41.62
Blue's air defence is three sites per airfield, in red's record (XO 2026-10-21: "I'd rather use red's because I think it's tested and it's not abstract").

## v0.41.61
The enemy and friendly 50 nm values are now fixed in the mission options (`enemy_cap_engage_nm`, `friendly_cap_engage_nm`, both 50), so missions are unchanged.

## Unreleased (tools only, no version bump), identity check covers AI-only packages
Baselines saved before this change must be saved again.

## Unreleased (tools only, no version bump)
Runs in a temp folder, nothing of yours is touched, about 40 s a run.

## v0.41.60
PR B: one name per job in the waypoint actions and the settings screen (XO 2026-10-21; no change to what flies).

## v0.41.59
Split step 6: the red air picture and the raid / reactive spawns moved to their own files (XO 2026-10-21; NO behaviour change).

## v0.41.58
Split step 5: the support-CAP code moved to its own file, `sqe/support_caps.py` (XO 2026-10-21; NO behaviour change).

## v0.41.57
Split step 4: the fighter-station rules moved to their own file, `sqe/fighter_stations.py` (XO 2026-10-21; NO behaviour change).

## v0.41.56
Split step 3: the strike / SEAD / DEAD / CAS tasking moved to its own file, `sqe/strike_tasks.py` (XO 2026-10-21; NO behaviour change).

## v0.41.55
Split step 2: the SEAD attack tasks moved out of `_attach_waypoints` (XO 2026-10-21; NO behaviour change).

## v0.41.54
The code inside is moved as written; only the inputs it needs became parameters and what later stages use is returned.

## v0.41.53
Red strength is tracked per squadron (XO 2026-10-21, step 2 of the typed red squadrons).

## v0.41.52
Red wings are cut into typed squadrons (XO 2026-10-20 / 21, step 1 of the same-rules build: data only).

## v0.41.51
Support-CAP pull-back removed (XO 2026-10-20 22:39: three runs in a row showed `pulls` empty).

## v0.41.50
Role rename: one name per job (XO 2026-10-20, PR A of the same-rules build).

## v0.41.49
AI flights fly home above the ridges (XO 2026-10-20 22:07 run: Venom 5-2, a lone F-16 TARCAP, went from 26,000 ft to 3,000 ft MSL about 50 nm out and flew level for 100 nm over rising ground, 914 to 1,127 m on its track, then died at 2574 s with 84% fuel and nobody shooting; every other flight went ...

## v0.41.48
Ground groups keep off the runways (XO 2026-10-20 20:53: a target AAA formation lay diagonally across a runway; it could block the side's own aircraft).

## v0.41.47
The JSOW flight stops hunting after its salvo (XO 2026-10-20 18:27: the Squids lingered, moved closer after launching; all eight were lost, seven to Sukhumi / Gudauta MiGs, one to the SA-11).

## v0.41.46
JSOWs are flung further out (XO 2026-10-20: the JSOWers were still massacred; SAMs target them and enemy scrambles jump them).

## v0.41.45
Default merge radius is 25 nm (XO 2026-10-20; was 50): fewer packages fold into yours, so fewer units, but nearby packages still merge.

## v0.41.44
DCS's default Race-Track orbit runs from its waypoint to the NEXT waypoint, which for a station is RTB.

## v0.41.43
The TARCAP overwatches from behind the JSOW flight (XO 2026-10-20: after the HARM shooters launch, the TARCAP turned round with them, then was out of position when red's second wave arrived; XO: that turn-round point should be the TARCAP's station).

## v0.41.42
The JSOW flight is no longer left alone (XO 2026-10-20: the run lost all five Standoff DEAD Hornets to Sukhumi / Gudauta MiG-29s after their JSOW release; the TARCAP and escort sat at the HARM point, 17-18 nm from the JSOW launch points, and the TARCAP's circle did not reach them).

## v0.41.41
Divert tower on COMM2 CH3 (XO 2026-10-20): it was COMM1 CH5.

## v0.41.40
Escorts stick to the last striker until it is out (XO 2026-10-20: the DEADers were left behind at the mercy of enemy air).

## v0.41.39
Ground units get explicit orders (XO 2026-10-20): every red garrison and armour column, every blue site (garrisons, sector forces) and the CAS task force now carry weapons free + alarm state red on their first waypoint (`_ground_orders` in `mission_builder.py`; `_drive` uses it too, so the CAS ...

## v0.41.38
TARCAP stays at least 15 minutes, then until the last striker is off target + 5 minutes (the 15-minute minimum is back: it had been halved to 7.5 min in `_hold_end`) (XO 2026-10-20: TARCAPs left as soon as the SEAD flight headed home).

## v0.41.37
Adjusted `STATION_FRAC` to 0.85 to provide better coverage from long-range SAMs.

## v0.41.36
(XO) Player SPAWN WP on Kneeboard Fixed the issue where player flights from land bases show SPAWN WP.

## v0.41.35
In all three of XO's runs of 2026-10-16/17 the chasing support CAP was the tanker CAP, the only one with an explicit weapons-free ROE (v0.41.26, to make it shoot first).

## v0.41.34
Support CAPs are pulled back when they chase out of their circle.

## v0.41.33
Fighter Sweep: hunts known enemy air out in the open, no more baiting (XO 2026-10-16).

## v0.41.32
Fixed: DCS refused to save a mission ("Viper 2: Waypoint 8 have both unlocked speed and time and not surrounded by waypoints with locked time!").

## v0.41.31
Red raids keep clear of the carrier group: a red raid's ingress and way home now bend round the fleet as well as round blue's Patriot fields, keeping 70 nm from the carrier unless the fleet is what it is raiding.

## v0.41.30
Blue air defence at doctrinal strength, every field alike (XO: "all bases are important"):

## v0.41.29
Red raids fly blue's shape and stop rushing in (red side): XO wants raids that stop rushing to their deaths like RTS units.

## v0.41.28
Removed the text 'untested in the cockpit' in the F-14B(U) setting.

## v0.41.27
Only the job types that have been tuned are offered to you; the rest stay in the war, flown by the AI.

## v0.41.26
From XO's Nalchik SA-6 run: the tanker was shot down in the middle of the fight, and the F-16s guarding it were timid.

## v0.41.25
From XO's second Sukhumi run (v0.41.24): 10 friendly jets lost, 4 of them the Gudauta SEAD flight to the Sukhumi S-300 again, and some Hornets never recovered at the boat.

## v0.41.24
From XO's Sukhumi SA-11 Standoff DEAD run (13 friendly jets lost: 5 to SAMs, 8 in the air).

## v0.41.23
Fight circles moved instead of shrunk, and preloaded flights placed right.

## v0.41.22
All blue flights stay away from SAMs they aren't sent against.

## v0.41.21
Carrier CAP pulled in: the F-14s orbit 12 nm from the boat (was 22) on a 10 nm leg, and engage within 30 nm of it (was 50).

## v0.41.20
No needless banzai: nobody flies into defences it can't survive unless the situation calls for it.

## v0.41.19
Strike gate: a strike or counter-air package is not planned while a live medium / long-range SAM (SA-2, SA-3, SA-6, SA-11, SA-10; partly destroyed sites count while above a quarter strength) covers its target, unless that SAM is suppressed.

## v0.41.18
Settings: AI landings, one for carriers and one for airfields:

## v0.41.17
An AI flight going home to the carrier is recovered at a point 10 nm from the boat: every jet still flying counts as landed (debrief and war sim) and the group leaves the mission.

## v0.41.16
The low-level run started at the IP, 70 nm from the target (the IP sits half way out on long routes); three F-16s flamed out (the wingmen queued at the tanker behind the lead until they were dry); the lead refuelled, bombed alone 30 min after its TOT and was shot down by a live SA-6.

## v0.41.15
The homeward fight stays over the way home: after the hold, a TARCAP / escort / sweep engages inside a fixed circle covering its station-to-home leg (plus 20 nm), not a circle that moves with the jet.

## v0.41.14
Support CAP stations use the measured SA-10 reach.

## v0.41.13
Its station sits inside the nearest enemy field's scramble circle (5 nm in), so the alert pairs launch into the sweep before the strikers arrive, while staying 35 nm from every live SA-10 and 15 nm outside every other SAM ring.

## v0.41.12
After take-off the first point is the marshal point, for you and for AI runway starts.

## v0.41.11
AI strike, SEAD and CAS routes bend around every live SA-10 that is not their target (or the umbrella their HARMs go for), keeping 35 nm, with a turn point where a leg would pass inside.

## v0.41.10
TARCAP and escort hold until the last package over their target area is off target (targets within 60 km), not only their own; at most 30 minutes longer.

## v0.41.9
A sweep plans no support CAP, and the packages folded into the mission had theirs dropped (support is shared), so the tanker, the AWACS and the boat flew unguarded.

## v0.41.8
Gudauta's scramble circle was 29 nm round the field.

## v0.41.7
The Patriot faces the nearest enemy fighter field.

## v0.41.6
HARM flights fire only at what they are tasked on (OPEN FIRE, was weapons free): their own site, the Tors that guard it and the SA-10 umbrella.

## v0.41.5
But after Springfield's (F-14 TARCAP) hold ended, a lone MiG-29 followed them home and fired four R-27s while they only defended: three F-14s lost with about 35 missiles still on board.

## v0.41.4
From the v0.41.3 Gudauta Standoff DEAD: the SA-10 next to the target stayed quiet while the first HARM flight was looking for it (one HARM went at it), lit up a minute later and shot down all four Squid JSOW Hornets and Hornet 2-1.

## v0.41.3
Their launch point sat 20 nm from the target, which put it 13-24 nm from a live SA-10, well inside its reach.

## v0.41.2
DCS refused a v0.41.1 player escort mission: "Viper 3: All waypoints (5-5) have locked speed and surrounded by waypoints 4 and 5 with locked time!"

## v0.41.1
Alert fields scramble on what their own radar sees.

## v0.41.0
TARCAP and escort stations against a long-range SAM (an SA-10 whose reach covers the target): 62% of its reach from it (about 30 nm), level with the HARM shooters, and 9 nm sideways toward the nearest enemy airfield, between the threat and the package.

## v0.40.10
With the script on, it used to count your jammer on for the whole mission (it cannot read your switch).

## v0.40.9
It treated the F-15C as having none (tier 0); it now has an internal self-protection set (tier 1, like the F-14 and F/A-18), for AI Eagles and for yours.

## v0.40.8
The state file now records each alert and scramble group (red alerts, red reinforcements, blue DCA): when it was called (its scramble trigger fired, or the runway queue released it), when its first jet got airborne, and "stuck" when it was called but still on the ground 5 minutes later (a taxi jam).

## v0.40.7
Alert and scramble jets wait hot on the ramp and taxi when called (red alerts, red reinforcements, blue DCA; on the carrier, hot on deck).

## v0.40.6
Alert groups that cannot fit a field start in the air instead of being left out.

## v0.40.5
COMM1 (UHF): CH1 AWACS, CH2 tanker, CH3 JTAC (when there is one), CH4 second tanker (when there is one), CH5 divert.

## v0.40.4
Splash damage (Settings: "Splash damage", off by default).

## v0.40.3
Return to base." Once you have landed: "...all flights accounted for.

## v0.40.2
Air-to-air rework, part 2: Fighter Sweep and Defensive Counter Air.

## v0.40.1
Air-to-air rework, part 1 (from the v0.39.24 remarks): fighters don't chase into danger, for blue and red.

## v0.40.0
Each DEAD job now gets one kind of DEAD flight, picked by the threat at the site.

## v0.39.25
Airborne flights no longer spawn on top of each other.

## v0.39.24
Every AI strike, DEAD, SEAD, JSOW and CAS flight now takes off with "restrict air-to-air attack" on.

## v0.39.23
Callsign numbers used to restart in every package, so the tasking order could list two Viper 1s in different packages.

## v0.39.22
Fixes from the v0.39.21 run (Sukhumi SA-6 SEAD, Day 1).

## v0.39.21
The JSOW flight now pushes with the HARM shooters (`JSOW_TRAIL_S = 0`) instead of 160 s ahead of them.

## v0.39.20
A Tor (SA-15) battery within 12 km (`TOR_COVER_KM`) of a SEAD or DEAD target, or of the strike leg into it, is now targeted with the site.

## v0.39.19
Every SEAD package now has an optional 4-ship JSOW flight alongside its HARM shooters: Hornets carry 4 AGM-154A JSOW CEB each (BRU-55 doubles on 2 and 8, tanks on 3, 5 and 7), Vipers carry 2 (pylons 3 and 7).

## v0.39.18
SEAD-stage packages go in 15 minutes later (`LATE_SEAD_MIN`), so each DEAD stage, normally 10 minutes behind its SEAD, now arrives about 5 minutes ahead of it.

## v0.39.17
Aborting DEAD flights go home, not back over the target.

## v0.39.16
The DEAD briefing now says the DEAD package follows the SEAD by the real gap (10 minutes, read from `DEAD_STAGE_GAP_MIN`; it said a hardcoded 25).

## v0.39.15
If every SEAD flight on a site is down or gone while its radars are still up, the DEAD flight calls "abort, RTB" straight away instead of holding until the timeout.

## v0.39.14
Your own DEAD flight holds too, the same way AI does.

## v0.39.13
SEAD packages whose targets lie within 60 km of each other are synchronised: each push is moved so that its estimated arrival lands on the latest arrival of the group, so the earlier flights wait rather than going in alone.

## v0.39.12
An AI DEAD flight holds instead of turning back when the radars are still up.

## v0.39.11
Every shot in `SQE_state.json` now carries the target's map position (`tx`, `tz`): its last known spot at the time of the shot or hit.

## v0.39.10
In the v0.39.9 run both Hornet SEAD flights (Hornet 1, Squid 1, four HARMs each) fought MiGs on the way in, drifted into Tor and SA-11 range (15-16 km from the site) and died 140 to 180 s before their HARM launch point without firing a HARM.

## v0.39.9
In the v0.39.7 run (AI test, Sukhumi SA-10) the player package's SEAD pair (Viper 1/2) never fired a HARM: its task was aimed at the site's S-300 track radar, which only radiates while it is tracking, so there was nothing to shoot at.

## v0.39.8
In the AI run, Viper 3-4 crashed at 596 s with nothing shooting at it.

## v0.39.7
In the AI-only run on the Sukhumi SA-10 the four SEAD F-16s fired no HARM at all and all four died (the site lost nothing).

## v0.39.6
HAVCAP and base CAP stay until the last flight is home.

## v0.39.5
The road scan only covers the places the war touches.

## v0.39.4
The DCS log of the v0.39.2 run showed `cpu_s=-1`: `os.clock` does not exist in DCS's mission environment, so every timer in the road pass had been silently off, the "0 ms" test results meant nothing, and the scan fell back to 50 calls per tick (hours for the map).

## v0.39.3
Road scan: 0.5 s slices and progress lines in dcs.log.

## v0.39.2
The road scan announces its first calls and skips the roads instead of freezing.

## v0.39.1
The road pass ran 40 map columns (about 15,600 `getClosestPointOnRoads` calls) in one tick; that call is a nearest-road search and far slower than the height calls, so DCS stalled.

## v0.39.0
Every live enemy site, column, garrison, support site and early-warning radar is built; every friendly airfield gets its defences, garrison and supply sites; every friendly sector with troops gets its column; every planned enemy patrol is airborne at its station.

## v0.38.2
New campaigns start in 2006 (June 12 by default, was 2004).

## v0.38.1
The FC3 F-15C no longer counts as having an internal jammer: its tier is 0 (no jamming rolls, no cover in the abstract war).

## v0.38.0
The Settings > Terrain scan page shows whether roads are loaded.

## v0.37.0
The altitude choice (HIGH / MED / LOW) now counts ground anti-aircraft.

## v0.36.0
Air wings that fall back to recover, the same rule for both sides.

## v0.35.0
DCS gives jammers almost no effect of their own, so SQE adds one, the same for both sides and for you.

## v0.34.0
SEAD wears the defence down, so a campaign against a strong air-defence network moves instead of stalling.

## v0.33.0
The number of vehicles in an enemy front-line column now follows its sector's strength: the base mix is multiplied by 0.5 + 1.5 x strength (2x at full strength, 1x at a third, as few as half at nearly nothing).

## v0.32.0
A long-range site (the kind SEAD / DEAD packages are sent to) at 35% health or less can pull back from the front to recover.

## v0.31.2
The empty Missions pane calls it a stand-down day ("Stand-down day for you.

## v0.31.1
When the Missions list has nothing you can fly, the right-hand pane now says so: "No flights for <squadron> today." with the reasons that apply (too few serviceable aircraft for a pair, nothing on the tasking order for your aircraft's roles, jobs given to other squadrons or out of reach) and a ...

## v0.31.0
A SEAD / DEAD job is now two packages for the same site: "SEAD: blind <site>" (SEAD flights, escorts, sweeps if the threat calls for them) and, 25 minutes later, "DEAD: destroy <site>, once its radars are blind" (strikers and their escorts).

## v0.30.0
Every friendly airfield now has a dug-in garrison next to it (`bgar_<field>`), the same kind of record as the enemy's.

## v0.29.0
Before, the enemy's fighters were invented around your package when the mission was built: the nearest wings, a CAP in front of each of their bases, always there.

## v0.28.3
The radar check now fires on distance, not on the clock.

## v0.28.2
In-world wording: the text you read in the game no longer says "Red" and "Blue".

## v0.28.1
Every DEAD gate is now written to `SQE_state.json` (`"gates"`), so an all-AI run shows what happened without watching: for each flight the site, the scheduled and actual check time, radars left, whether the turn-back command went through (`cmd`), and the flight's distance to the target when the ...

## v0.28.0
DEAD packages call themselves off when the radars are still up.

## v0.27.1
The all-AI test is a launch option now, not a setting.

## v0.27.0
Garrison CAS waits for the SAM cover to be cleared.

## v0.26.5
Its target is a defended cluster (the site's own AAA, Shilka and Strela, a garrison, Tunguskas next door), and LOW only helps against radar missiles, which are exactly what the package is there to destroy.

## v0.26.4
Stand-off bug: a SAM site that is nearly dead still counted as dead.

## v0.26.3
The "My flight is flown by the AI" tick (Settings > Mission build) now really does it.

## v0.26.2
The red and blue strength figures (R100, B18 ...) overlapped each other and the airfield names around Sukhumi and Senaki.

## v0.26.1
Red's known CAP no longer sits inside the fleet's missile range.

## v0.26.0
Air defence that rebuilds and moves (phase 3 of the ground war; sqe/sams.py).

## v0.25.1
AI fighters no longer chase to the far end of the map.

## v0.25.0
AI escorts and sweeps no longer fly head-on into live SAM cover.

## v0.24.1
Our alert pairs now have a dispatch range, like the enemy's reinforcements always had.

## v0.24.0
Red raids and emergencies (phase 2 of the ground war).

## v0.23.0
The front is no longer a few armor columns that only exist to be shot at: it is five sectors along the Sukhumi to Senaki axis (four plus one deep zone toward Kutaisi), and every sector holds a Red strength and a Blue strength (0 to 100).

## v0.22.0
The same scan mission, after the land and water pass, samples the ground on a 1 km grid (3 x 3 points per cell) and writes SQE_relief_<theatre>.json next to the old file: the highest and the average ground per cell, in units of 10 m (a few MB).

## v0.21.0
A package no longer flies one fixed altitude: the planner looks at which live SAM and AAA sites cover the route from the PUSH to the egress and picks HIGH (the role altitude, as before), MED (about 60% of it, at least 10,000 ft) or LOW (500 ft above the ground, 300 ft for the A-10C).

## v0.20.0
DEP (the climb-out point after takeoff) is now spaced out the way real departures are flown.

## v0.19.0
The kneeboard is now three pages laid out like a printed form: shaded section bands, ruled rows and exactly three type sizes (24 px title, 16 px values, 11 px labels).

## v0.18.0
Settings is now five tabs instead of one long page: General (takeoff buffer, marshal slack, AI fuel, F-14 waypoint names), Campaign (weather, reactive dispatch, ruins, carcasses), Mission build (package merging, radius, limits, CAP ranges), DCS integration (DCS and Saved Games folders, the ...

## v0.17.0
On top of the planned enemy air picture, a sortie can now see extra fighters launch while you fly.

## v0.16.0
Ground sites the war has damaged or destroyed now show burnt-out wrecks (SAM launchers, trucks, tanks) near your route, next to the smoking ruins.

## v0.15.0
Clear is still the default and is exactly what SQE always built.

## v0.14.0
Theatre packs: everything that is specific to the Caucasus (airfields, squadrons, depth tiers, carrier station, sun position and time zone, monthly temperatures, terrain scan area and file, operation text) now lives in `sqe/data/theatres/caucasus.json` instead of being spread through the code.

## v0.13.0
Merging by radius: packages whose target lies inside a circle (Settings > Merge radius, default 50 nm) around YOUR target fly in the same mission, within the same time windows as before (up to 30 min after yours, up to "Earlier packages" before).

## v0.12.8
The default merged-mission unit limit is now 250 (was 150).

## v0.12.7
A final pass now checks every ground group (armour columns, the friendly task force and its JTAC, base defences, sites) against the terrain scan and moves any group with a unit or driving destination in the water, as a whole and as little as possible.

## v0.12.6
Every sortie build now says in its warnings whether ground sites were placed with the DCS terrain scan or only with the rough built-in coastline, so it is clear which one produced a given mission.

## v0.12.5
Creating the terrain scan mission no longer prints pydcs's harmless 'Failed to parse Lua code ... description.lua' lines (a livery file in your DCS install that pydcs cannot read; it is skipped either way).

## v0.12.4
Fix: Settings crashed on opening (wrong import for the terrain scan status line).

## v0.12.3
River margin is now a setting (Settings > Shore margin, second box) and defaults to 100 m instead of 400 m: sites only keep out of the water and off the very bank, so batteries can sit near streams.

## v0.12.2
First campaign: if the terrain scan has not been done, SQE offers it once (create the scan mission now, or skip and do it later in Settings).

## v0.12.1
The terrain scan mission now uses the free Su-25T slot instead of the F-15C (part of the paid Flaming Cliffs 3 pack), so it runs on a DCS install with only the free aircraft and the free Caucasus map.

## v0.12.0
Terrain scan: Settings > "Create terrain scan mission" writes SQE_TerrainScan.miz into your DCS Missions folder.

## v0.11.1
SAM sites, garrisons, radars, depots and armour columns are now placed on land, at least 1.5 km from the coast, and garrisons and column air defence stay close to what they guard.

## v0.11.0
Ruins: an earlier package of the same day and area that has already struck by the time your mission starts leaves its target burning: up to three sites, a few smoke plumes each (a destroyed site gets three big fires, a failed attack one small fire).

## v0.10.0
Package merging now works in both directions: packages that started up to 15 minutes BEFORE yours (Settings > Earlier packages, 0-30) also fly, already airborne and underway when the mission starts (spawned along their route, or holding at the marshal point).

## v0.9.12
The player's TGT waypoint now sits on the ground target at 0 AGL (kneeboard shows "AGL 0"), so pods, weapons and Jester / the WSO can slave to it.

## v0.9.11
Carrier starts: the carrier and escort ships now get warehouse entries like the Mission Editor writes on save.

## v0.9.9
Flying from the carrier no longer lists the "LSO" and "Air Boss" stations as slots (the carrier is saved with allowLso / allowAirboss false).

## v0.9.8
F-14B(U) kneeboard: the start point is now 0 and DEP is 1, matching Jester.

## v0.9.7
Packaging only: release zips no longer contain `.gitignore` or the GitHub guide, so copying a zip over your repo folder keeps your own.

## v0.9.6
The sidebar no longer shows the file name or a second copy of the campaign title (the title is in the page header and the window title).

## v0.9.4
The Missions screen and the briefing now show the enemy fighter count for the whole mission, counting folded packages, the same number the mission is built with.

## v0.9.3
App icon (stencil SQE roundel): window and taskbar icon, and the built SQE.exe.

## v0.9.2
F-14B(U) CAP: 4 AIM-54C, 2 AIM-7P, 2 AIM-9M, 2 tanks (stock AAW05 with the LANTIRN pod on station 9 swapped for the second Sparrow).

## v0.9.1
Loadouts corrected from DCS's own stock presets (`loadouts.py`): the F-16C SEAD flight now carries 2 HARM + 2 AMRAAM + 2 AIM-9X + 2 tanks + ECM + Litening + HTS instead of 4 HARMs.

## v0.9.0
Enemy air with folded packages: enemy fighters = the biggest package's need + a share (Settings, default 100%) of every other folded package's need.

