<p align="center"><img src="docs/images/banner.png" alt="Squadron Campaign Engine" width="100%"></p>

<h1 align="center">Squadron Campaign Engine (SQE)</h1>

<p align="center"><b>A single-player campaign for DCS World. Fly your squadron's sortie while the war goes on around you.</b></p>

<p align="center">
  <a href="https://github.com/MarkuzJuniuz/SQE/releases/latest"><img src="https://img.shields.io/github/v/release/MarkuzJuniuz/SQE?style=flat-square&label=release&labelColor=1b2430&color=3ea6ff" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/DCS%20World-single%20player-3ddc97?style=flat-square&labelColor=1b2430" alt="DCS World, single player">
  <img src="https://img.shields.io/badge/platform-Windows-8b9bb0?style=flat-square&labelColor=1b2430" alt="Windows">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/MarkuzJuniuz/SQE?style=flat-square&labelColor=1b2430&color=ffb454" alt="MIT licence"></a>
</p>

<p align="center"><a href="https://github.com/MarkuzJuniuz/SQE/releases/latest"><img src="docs/images/readme/download.svg" alt="Download SQE: latest release, Windows, free" width="330"></a></p>

<p align="center">
  <a href="#whats-changed-since-then">What's new</a> ·
  <a href="#background">Background</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#get-started">Get started</a> ·
  <a href="#legal">Legal</a> ·
  <a href="docs/GUIDE.md">Guide</a> ·
  <a href="docs/CHANGES.md">Changes</a>
</p>

<p align="center"><img src="docs/images/readme/stats.svg" alt="8 flyable jets, 2 theatres (Caucasus and Syria), 3 difficulty levels, free and open source" width="100%"></p>

## What's changed since then

I wrote the background below back in October 2026. A LOT has changed since then. The newest stuff first:

**A map on the kneeboard.** I listen to bullseye calls from the AWACS, then I try to figure out where that is. Then I remember I don't even know where the bullseye is, so this fixes that issue.

**Knocked-out SAM sites stay out.** Suppressed SAM sites now really stay suppressed on the next mission when they're supposed to.

**Better mayday calls.** Before, it felt like every single pilot that got shot down got to radio out like they were still inside a burning jet. Now pilots can radio their distress from their chutes.

**The tanker comes back to its proper orbit.** This is a funny one, discovered while filming test runs. Before, when a tanker moved away because it sensed danger, it just kept doing circles on its last track waypoint. Tanking is already hard to do with Texaco going straight, so this had to be fixed.

**Start your way.** Runway, ramp with engines running, or ramp cold. On the boat: catapult, deck with engines running, or deck cold, then taxi to the cat yourself. The mission's times move with your start, so you still make your push.

**The Supercarrier.** If you own it, pick it when you start a new campaign. If not, you get the free Stennis like before.

**Talk to your wingmen.** F10 > Other > Wingmen. Tell them to shoot early, late or normal. On fighter jobs, send your wingman out to bracket left or right so the bandit ends up between you two, then call him back with Rejoin.

**A cleaner main screen.** Someone on r/hoggit said the main screen was a mess. They were right. The Overview now starts with this turn's tasking and a button to pick your mission. Red and yellow colors that take your eyes off the important things are now minimized.

**The war makes sense now.** You used to shoot down a bunch of MiGs, come back the next day, and the same number of MiGs scramble at you again. SAM sites healed overnight. Not anymore. Every jet is counted, and if you kill them they're gone until replacements arrive.

**Red fights back.** Red plans its own war now: bombers at your airfields and your carrier, SEAD at your Patriots, cruise missiles at your supply sites. Sometimes you're the one defending.

**Real strike plans.** Every building has a letter, and the kneeboard says how many bombs each one needs and who drops them. Call your wingmen just before the IP and they go for theirs.

**Syria and more jets.** Syria 2001 next to the Caucasus, and the F-14B, A-10A and A-10C II join the F-14B(U), A-10C, F-16C, F-15C and F/A-18C. That's 8 jets to fly.

**Why I keep going.** DCS is beautiful, but once you've learned a jet there's not much left to do. Buy another module, or go multiplayer, and multiplayer isn't really my thing. I want a reason to keep flying the jets I already have. I want SQE to feel like a real game inside DCS, one you actually want to come back to.

Everything else is in docs/CHANGES.md.

## Background

I think a lot of DCS World single-player flyers have been waiting for its dynamic campaign for years. I am one of those people. It’s a very beautiful looking game, very enjoyable flight physics and its full-fidelity modules make you really feel like you’re a pilot working on the planes’ cockpit switches.

My issue with it is after finishing a bunch of tutorials for the full fidelity aircraft and perhaps trying out the missions and stock campaigns (if the module even has them, looking at you DCS F-16C) the only thing left to do to “apply” what I learned is to… fly multiplayer? For an introverted gamer like me I can’t do that.

So what do I do? Fly Falcon BMS! It’s the gold standard for its dynamic campaign but it only has the F-16 (but lots of blocks though, but still) and just lately the F-15C. I love it.

But I want to fly the F/A-18C, the A-10C and, of course, the F-14 Tomcat! I have them on DCS World! So to get my Tomcat fix I tried some of its stock campaigns (which are GOOD but I’m not). I generate missions using DCS’ Fast Mission Generator but it only has the F-14A/B. I edit that mission using its mission editor and change it to an F-14B(U) and for some reason the waypoints are wrong. How am I gonna git gud with dropping LGBs and GBUs?

Good thing there’s DCS Briefing Room. I was able to learn to make Jester point the LANTIRN at the target and designate it. Then the explosions! Felt great! OK, time to repeat the same mission?

I tried Digital Crew Chief (DCC) and loved it too but updates come too slowly. I tried Liberation and Retribution. They’re the closest to BMS’ dynamic campaign I could get. My problem is once the “war” gets too big, so does the number of stutters per second.

So I remembered those Strike Fighters games. Simple randomly generated missions that can be flown each lasting the length of 1 cup of coffee. Following waypoints. Oh the triangle waypoint, targets are here. FPS through the roof.

That was my original inspiration for this mod. Yes, its code is written by AI. But I’m desperate. I just want “a game” inside DCS. After dozens of prompts I was able to make a… random mission generator BUT not too random. I got the background simulation to run a “war” that tracks enemy aircraft, bases and assets, along with my “squadron” and its coalition. Click FLY and I get waypoints on a kneeboard along with radio channels tuned the way I like it, similar to BMS.

<p align="center"><img src="docs/images/kneeboard/1-comms-times.png" alt="Kneeboard page 1: comms and times" width="24%"> <img src="docs/images/kneeboard/2-map.png" alt="Kneeboard page 2: map with route, bullseye and SAM rings" width="24%"> <img src="docs/images/kneeboard/2-fuel-codes-package.png" alt="Kneeboard page 3: fuel, codes, bomb plan per building and package" width="24%"> <img src="docs/images/kneeboard/3-other-threats-intel.png" alt="Kneeboard page 4: threats and intel" width="24%"></p>

At first OMG IT’S WORKING! Flies well with VR too! And the enemies are always where they should be! And I’m on a package of flights with a mission.

After a few more design changes I was able to end up with “package merging” where packages with targets geographically close to each other are also on the same mission. Even the TOTs for the targets are still there so not all packages fly at the same time!

<p align="center"><img src="docs/images/settings-mission-build.png" alt="Mission build settings: package merging" width="60%"></p>

<p align="center"><img src="docs/images/missions.png" alt="Missions: the day's tasking order" width="100%"></p>

So, yeah. I just wanted to share this with fellow DCS World flyers. I spent sleepless nights tuning the mission planner like playing an RTS game (was really fun seeing things work) to kinda eliminate banzai actions and herd hundreds of units to at least not die and have a somewhat positive debrief afterwards (it’s really hard to make the commanders happy).

<p align="center"><img src="docs/images/debrief.png" alt="Debrief" width="60%"></p>

This lets me play DCS the way I like it. I hope others get to enjoy it too. Download it, play it, fork it, etc. Have fun!

## Screenshots

<p align="center"><img src="docs/images/overview.png" alt="Overview" width="100%"><br><sub><b>Overview</b>: the front, both sides' forces and this turn's tasking</sub></p>

<p align="center"><img src="docs/images/new-campaign.png" alt="New campaign" width="50%"><br><sub><b>New Campaign</b>: theatre, level, squadron and era</sub></p>

<details>
<summary><b>Settings pages</b></summary>

<br>

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/settings-general.png" alt="Settings: general"><br><sub><b>Settings</b>: general</sub></td>
    <td width="50%" valign="top"><img src="docs/images/settings-campaign.png" alt="Settings: campaign"><br><sub><b>Settings</b>: campaign</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/images/settings-mission-build.png" alt="Settings: mission build"><br><sub><b>Settings</b>: mission build</sub></td>
    <td valign="top"><img src="docs/images/settings-dcs-integration.png" alt="Settings: DCS integration"><br><sub><b>Settings</b>: DCS integration</sub></td>
  </tr>
</table>

</details>

## Get started

<p align="center"><a href="https://github.com/MarkuzJuniuz/SQE/releases/latest"><img src="docs/images/readme/download.svg" alt="Download SQE: latest release, Windows, free" width="330"></a></p>

1. Download **`SQE_vX.Y.Z.zip`** from the [latest release](https://github.com/MarkuzJuniuz/SQE/releases/latest).
2. Extract the whole `SQE` folder anywhere (not inside DCS's own folders) and run **`SQE.exe`**. Keep the folder together; the .exe needs the files beside it.
3. Windows may show **"Windows protected your PC"** because SQE isn't code-signed. Click **More info → Run anyway**.
4. On first run, set the two folders in Settings (your DCS install and `Saved Games\DCS`) and answer the scripting-access question (see Legal below).

Needs Windows and DCS World with the Caucasus or Syria map. The Supercarrier is optional; without it SQE uses the free carrier. To update, extract the new zip over the old folder; campaigns are kept in `Saved Games\DCS\SQE`.

<details>
<summary><b>Running from source</b></summary>

<br>

Start here: **docs/GUIDE.md**   |   Sample briefing: docs/SAMPLE_BRIEFING.txt

    py -m venv .venv && .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    python tools/smoke_test.py      # headless self-test
    tools\smoke_test.bat           # the same in one command, any folder, no venv activation
    python -m sqe                   # the app

</details>

## Legal

**THIS MATERIAL IS NOT MADE OR SUPPORTED BY EAGLE DYNAMICS SA.**<br>
Creator: MarkuzJuniuz, markuzjuniuz@protonmail.com

* SQE is released under the **MIT licence** (`LICENSE`, copyright MarkuzJuniuz). It is **free of charge and non-commercial**, as DCS World's EULA requires of anything built on it. Debrief results need DCS's `MissionScripting.lua` opened up; SQE asks you on first run and does this **only if you agree** (default off, change it in Settings).
* It is **not made or supported by Eagle Dynamics SA**. It contains no DCS files; see `THIRD_PARTY_NOTICES.md` for the libraries it uses and their licences.
* **What the MissionScripting.lua option does**: DCS blocks `io` and `lfs` in mission scripts, which SQE needs to read your sortie results. With the setting on, SQE comments out
  those sanitizing lines in your own `MissionScripting.lua` when it starts (a backup is saved beside it) and restores the file when it closes. It changes nothing else. DCS updates and repairs can
  overwrite the file, which is why SQE re-applies the change at every start. If you play multiplayer, close SQE first so the file is unmodified.
* The experimental **Black VR Scene** setting (off by default) changes one more DCS file, `Scripts\DemoScenes\sceneVR.lua`, and puts the original back when that DCS or SQE closes.
* Use at your own risk; there is no warranty.

## Inspiration

Many of SQE's ideas are inspired by community campaign tools, especially DCS Liberation and DCS Retribution (a front line that moves as targets fall, packages with escorts and SEAD, the MissionScripting approach for results, AI fuel management). The procedural feel comes from Falcon BMS: the marshal, push and TOT timeline, other flights running to schedule whether you're there or not, and the radio chatter that lets you follow the package. The sense of flying your sortie while the war goes on around you comes from the Strike Fighters series. SQE contains no code from any of them and is not affiliated with them.
