"""Headless core-function test (no DCS). Run:  python tools/smoke_test.py   (options: --list, --only a,b, --timeout SECONDS)
Isolated: a temporary folder for everything, APPDATA redirected, your real settings and campaigns are never touched; the temp data is deleted at the end.
Parallel (S124, XO 2026-11-20): the default run splits the checks over worker processes (one TMP / APPDATA each; the output is printed in the usual order); `--jobs N` sets the workers, `--jobs 1` is the old serial run. A single check runs in this process.
Scope (XO 2026-11-06, see .claude/smoke test plan.md): (1) loads, saves, campaigns, compatibility; (2) the dialogs and the main window build; (3) missions are generated;
(4) every package carries its required flight; (5) the .miz structure loads in DCS without errors. Assert STRUCTURE, never values: no constant, no state.day value, no waypoint, job, role or kit name, no
game or hook text. An assert that ends with us changing this file instead of fixing SQE is invalid: remove it, do not relax it.
The soak (skip to the end of the war, three campaigns, no assert but "no exception") is part of the default run (XO 2026-11-11); `--only soak` runs it alone, `--seeds N` adds seeds.
Five jets are built once (`builds()`, lazy) and read by the missions and .miz checks. 'SMOKE TEST PASSED' + exit code 0 = everything worked.
One exception to "structure, never values" (SMOKETGT, XO 2026-12-05): `check_strike_targets` (`--only targets`) checks that every stationary strike's TGT points sit on the
objects they name in the .miz, for every player strike jet; a correctness bound, not a tunable.
A second one (TIMEORDER, XO 2026-12-12): times run in ORDER, never checked for their values: routes never go backwards, MSHL <= PUSH <= IP <= TGT <= EGR,
the briefing's package table and kneeboard page 4 show no TOT before its push (and no EGR before its TOT, FLIGHTEGR). It rides on the waypoint-lock builds (`--only locks` runs it, line `[order]`)."""
import json
import os
import shutil
import sys
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="sqe_test_"))
os.environ["APPDATA"] = str(TMP / "appdata")                 # belt and braces: even a stray settings save stays in TMP
_FONTS = Path(os.environ.get("WINDIR", "")) / "Fonts"
if os.environ.get("WINDIR") and _FONTS.is_dir():
    os.environ.setdefault("QT_QPA_FONTDIR", str(_FONTS))      # S99: Qt's offscreen platform finds no font folder and prints a warning per GUI worker; the workers re-import this module, so it covers them
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(1, str(Path(__file__).resolve().parent))      # hook_lua_sim sits beside this file
import sqe
from dcs import lua
from sqe.engine import Session
from sqe.packages import NoPlayerSlot
from sqe.settings import AppSettings

mk = lambda: Session(AppSettings(dcs_saves=str(TMP / "saves"), persist=False))     # a new session on the test's temp folder
LUA_SKIPPED = []                                              # set when lupa is missing: the last line says so


def fresh_session(level=3, seed=7, ac="F-16C", theatre="caucasus"):
    """A new campaign of its own for a check that needs a session (S126: the soak also runs on Syria; the caller puts the Caucasus back with `theatres.use("caucasus")`)."""
    ses = mk()
    (TMP / "saves").mkdir(parents=True, exist_ok=True)
    ses.new("Smoke fresh", ac, level, seed=seed, a10_variant=ac if ac in ("A-10A", "A-10C2") else None, f14_variant=ac if ac == "F-14B" else None, theatre=theatre)      # S103b / S103c: the A-10A and the F-14B need a campaign created with them (Era Equipment)
    return ses


def clock(s):                                                 # survives the turn system
    return (s.state.day, getattr(s.state, "turn", 0))


def advance(s):
    (getattr(s, "skip_turn", None) or s.skip_day)()


def first_flyable(s, steps=24):
    """The first package this jet can fly, walking forward through turns. None if there is none. `steps` is a loop bound, not a game rule."""
    for _ in range(steps):
        p = next((p for p in s.packages() if s.flyable(p)), None)
        if p or s.state.status != "ACTIVE":
            return p
        advance(s)
    return None


def _fixed_ids(name: str) -> None:
    """Campaign ids are random (they seed the day plan and the site layouts), so a seeded check could pass or fail by luck. Each check gets
    the same run of ids every time, whatever ran before it."""
    import random as _r
    import uuid as _u
    rng = _r.Random(name)
    _u.uuid4 = lambda: _u.UUID(int=rng.getrandbits(128), version=4)


BUILD_CASES = [("F-16C", 3, 7), ("F-15C", 3, 3), ("FA-18C", 2, 11), ("A-10C", 1, 5), ("F-14BU", 2, 9), ("A-10A", 1, 5), ("F-14B", 2, 9), ("A-10C2", 1, 5)]
_built = None


def builds():
    """Lazy, runs once: [(aircraft, session, packages, miz_bytes)]. Every session writes the same SQE_Sortie.miz, so the bytes are read straight after each fly."""
    global _built
    if _built is None:
        _fixed_ids("build-set")
        _built = []
        for ac, lv, seed in BUILD_CASES:
            s = fresh_session(lv, seed, ac)
            pk = first_flyable(s)
            pkgs, miz = s.packages(), None
            if pk:
                s.fly(pk.number, s.flyable(pk)[0].id)
                miz = Path(s.state.pending["miz"]).read_bytes()
            else:
                print(f"[{ac}] nothing to fly in the first turns (not a failure)")
            _built.append((ac, s, pkgs, miz))
    return _built


def _mission(miz):
    z = zipfile.ZipFile(BytesIO(miz))
    return z, lua.loads(z.read("mission").decode("utf-8"))["mission"]


def _air_groups(M):
    """[(group, is_player_group)] for every plane and helicopter group of both coalitions."""
    out = []
    for coal in M["coalition"].values():
        for country in coal["country"].values():
            for kind in ("plane", "helicopter"):
                for g in ((country.get(kind) or {}).get("group") or {}).values():
                    out.append((g, any(u.get("skill") in ("Player", "Client") for u in g["units"].values())))
    return out


# ---- 1. loads, saves, campaigns, compatibility ---------------------------------------------------------------------------------------------------
def check_saves_round_trip():
    for level, seed in ((1, 1), (2, 2), (3, 3)):
        s = fresh_session(level, seed)
        s.save()
        r = mk()
        r.open(s.path)
        assert (r.state.campaign_id, r.state.level, clock(r)) == (s.state.campaign_id, s.state.level, clock(s)), "campaign id, level and clock survive a reload"
        assert sorted(r.state.squadrons) == sorted(s.state.squadrons), "squadrons survive a reload"
        assert [p.number for p in r.packages()] == [p.number for p in s.packages()], "packages survive a reload"
    s = fresh_session(2, 2)                                                  # S88 R3: Tactical Edge is per campaign; a save from before holds the two switches under their old names
    for k in ("tactical_edge", "tactical_edge_decay"):
        s.state.ground.pop(k, None)
    s.state.ground.update({"pilot_influence": False, "tempo_decay": True})
    s.save()
    r = mk()
    r.open(s.path)
    assert (r.state.ground.get("tactical_edge"), r.state.ground.get("tactical_edge_decay")) == (False, True), "an old save's two Tactical Edge switches load under their new names"
    assert "pilot_influence" not in r.state.ground and "tempo_decay" not in r.state.ground, "...and the old names are gone"
    s = fresh_session(2, 2)                                                  # S103a: Era Equipment is saved with the campaign; a save from before holds none of the three and loads as A-10C / F-14B(U) / Link 16 on
    assert (s.state.a10_variant, s.state.f14_variant, s.state.link16) == ("A-10C", "F-14BU", True), "a new Caucasus campaign has the 2006 era equipment"
    s.state.link16 = False
    s.save()
    r = mk()
    r.open(s.path)
    assert r.state.link16 is False, "the Link 16 switch survives a reload"
    d_ = json.loads(Path(s.path).read_text(encoding="utf-8"))
    for k in ("a10_variant", "f14_variant", "link16"):
        d_.pop(k)
    Path(s.path).write_text(json.dumps(d_), encoding="utf-8")
    r = mk()
    r.open(s.path)
    assert (r.state.a10_variant, r.state.f14_variant, r.state.link16) == ("A-10C", "F-14BU", True), "an old save without the era keys loads with today's equipment"
    s = fresh_session(3, 3)                                                  # S192: HAVCAP became HVAACAP; an old save holds the guard flights' tags, their task text and the guard squadrons' role under the old name
    s.skip_turn()
    s.save()
    saved_text = Path(s.path).read_text(encoding="utf-8")
    assert "HVAACAP" in saved_text, "a new save names the guard flights HVAACAP (the check needs a campaign that has guards planned)"
    old_text = saved_text.replace("TKR_HVAACAP", "TKR_HAVCAP").replace("HVAACAP", "HAVCAP").replace('"role": "hvaacap"', '"role": "havcap"')
    assert '"role": "havcap"' in old_text and "HVAACAP" not in old_text, "the test rewrote the save to the old names"
    Path(s.path).write_text(old_text, encoding="utf-8")
    r = mk()
    r.open(s.path)
    reopened_text = json.dumps(r.state.to_dict())
    assert "HAVCAP" not in reopened_text and "havcap" not in reopened_text, "an old save's HAVCAP tags, task text and squadron role are renamed on load"
    assert any(q.role == "hvaacap" for q in r.state.squadrons.values()), "...and the guard squadron keeps its role under the new name"
    (TMP / "appdata" / "SQE").mkdir(parents=True, exist_ok=True)           # an old settings.json with the two keys loads, and they are not kept
    (TMP / "appdata" / "SQE" / "settings.json").write_text('{"pilot_influence": false, "tempo_decay": true}')
    from sqe.settings import AppSettings as _AS
    assert not hasattr(_AS.load(), "pilot_influence"), "an old settings file's Tactical Edge keys are ignored"
    (TMP / "appdata" / "SQE" / "settings.json").unlink()
    print("[saves] levels 1 to 3: new campaign, save, reopen in a new session: the same campaign; an old save's Tactical Edge keys are renamed on load; Era Equipment saved, an old save gets the 2006 defaults")


def check_incompatible_saves():
    """A save this build cannot open raises SaveIncompatible (older / newer / damaged), never a raw traceback; the open campaign stays open;
    the backup copies the file and leaves the original alone; a good save loads with no fuss."""
    from sqe import COMPAT_ERA
    from sqe.state import SaveIncompatible
    s = fresh_session(2, 3)
    s.save()
    d = json.loads(Path(s.path).read_text(encoding="utf-8"))
    tmp = Path(tempfile.mkdtemp(dir=TMP))

    def put(name, dd):
        p = tmp / name
        p.write_text(dd if isinstance(dd, str) else json.dumps(dd), encoding="utf-8")
        return p
    cur = s.state
    cases = {"old_ground": ({**d, "ground": {**d["ground"], "v": 1}, "app_version": "0.41.150"}, "older"),
             "format3": ({**d, "format": 3}, "older"), "format6": ({**d, "format": 6, "compat": 1}, "older"),       # v0.41.334: the refit clock (format 7) refuses older saves
             "format6_unstamped": ({k: v for k, v in {**d, "format": 6}.items() if k != "compat"}, "older"), "newer_era": ({**d, "compat": COMPAT_ERA + 1, "app_version": "0.99.0"}, "newer"),
             "newer_fmt": ({**d, "format": 99}, "newer"), "broken": ({k: v for k, v in d.items() if k != "assets"}, "older"), "junk": ("not json {{", "damaged")}
    for nm, (dd, kind) in cases.items():
        try:
            s.open(put(nm + ".sqe", dd))
        except SaveIncompatible as e:
            assert e.kind == kind, (nm, e.kind, kind)
            e.info()
        else:
            raise AssertionError(f"{nm}: should not open")
        assert s.state is cur, "a refused save leaves the open campaign open"
    bad = put("bak.sqe", cases["old_ground"][0])
    before = bad.read_text(encoding="utf-8")
    dst = s.backup_incompatible(bad)
    assert dst.exists() and dst.read_text(encoding="utf-8") == before and bad.read_text(encoding="utf-8") == before, "the backup is a copy; the original is untouched"
    s.open(s.path)                                                       # a good save opens with no dialog
    print(f"[incompatible saves] {len(cases)} bad saves refused, the open campaign stayed open; backup copied")


def check_syria_theatre():
    """S90 J7: the Syria pack is a second theatre. A Syria campaign is created, saved and reopened at levels 1 to 3 (the reopened one is Syria again), one mission builds at each level and its package carries the
    flight of its first job, and the new-campaign dialog lists both theatres and follows the picked one (era defaults). The Caucasus is active again afterwards."""
    from sqe import theatres
    from sqe.packages import PackageBuilder
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from sqe.gui.dialogs import NewCampaignDialog
    _fixed_ids("syria-theatre")
    (TMP / "saves").mkdir(parents=True, exist_ok=True)
    try:
        assert "syria" in theatres.available() and "caucasus" in theatres.available(), "both theatre packs are listed"
        for level, seed in ((1, 5), (2, 5), (3, 7)):
            s = mk()
            s.new(f"Smoke Syria {level}", "F-16C", level, seed=seed, theatre="syria")
            s.save()
            theatres.use("caucasus")
            r = mk()
            r.open(s.path)
            assert theatres.active()["id"] == "syria" and r.state.theatre == "syria", "a reopened Syria campaign activates its theatre"
            assert r.state.campaign_id == s.state.campaign_id, "the same campaign after a reload"
            pk = first_flyable(r)
            assert pk is not None, f"level {level}: nothing to fly"
            r.fly(pk.number, r.flyable(pk)[0].id)
            assert Path(r.state.pending["miz"]).read_bytes()[:2] == b"PK", f"level {level}: the .miz is not a zip"
            job = PackageBuilder(r.state)._slots(pk.objective, False, 0, pk.extra)[0].role
            assert any(f.role == job and not f.tag for f in pk.flights), f"level {level}: the package has no flight for its first job"
        from PySide6.QtWidgets import QMessageBox
        from sqe.gui import theme
        from sqe.gui.app import MainWindow
        QMessageBox.information = staticmethod(lambda *a, **k: None)
        QMessageBox.warning = staticmethod(lambda *a, **k: None)
        QApplication.instance().setStyleSheet(theme.QSS)
        ses = mk()
        ses.new("Smoke Syria window", "F-16C", 3, seed=7, theatre="syria")
        w = MainWindow(ses)                                                      # the main window (map included) builds on a Syria campaign
        w.refresh_all()
        w.show()
        for i in range(w.stack.count()):
            w.stack.setCurrentIndex(i)
            QApplication.instance().processEvents()
        w.hide()
        theatres.use("caucasus")
        dlg = NewCampaignDialog(None, "rain")
        ids = [dlg.th.itemData(i) for i in range(dlg.th.count())]
        assert "syria" in ids and "caucasus" in ids, "the dialog lists both theatres"
        dlg.th.setCurrentIndex(ids.index("syria"))
        v = dlg.values()
        assert v["theatre"] == "syria" and v["start_date"].startswith(str(theatres.era("syria")["year"])), "the dialog follows the picked theatre"
    finally:
        theatres.use("caucasus")
    print("[syria] a Syria campaign is created, saved and reopened at levels 1 to 3; one mission builds at each; the main window shows on a Syria campaign; the dialog lists both theatres")


def check_ecm_install():
    """The ECM export script installs itself (copy + one marked line at the end of Export.lua), removes cleanly, never touches other lines or line
    endings, backs Export.lua up once. It writes to a file outside SQE, so XO keeps it as critical."""
    from sqe import settings as S
    with tempfile.TemporaryDirectory() as td:
        sv = str(Path(td) / "DCS")
        Path(sv).mkdir()
        assert S.ecm_script_state(sv) == "none" and S.ecm_script_state("") == "nofolder"
        ok, _m = S.install_ecm_script(sv)
        assert ok
        ex, sc = Path(sv, "Scripts", "Export.lua"), Path(sv, "Scripts", "sqe_ecm_export.lua")
        assert ex.read_text() == S.ECM_LINE + "\n" and sc.exists() and S.ecm_script_state(sv) == "ok", ex.read_text()
        S.install_ecm_script(sv)
        assert ex.read_text().count("sqe_ecm_export") == 1                   # twice = still one line
        assert S.remove_ecm_script(sv)[0] and not sc.exists() and S.ecm_script_state(sv) == "none"
        assert ex.read_text().strip() == "", repr(ex.read_text())
        orig = b"-- tacview\r\ndofile(lfs.writedir()..[[Scripts\\TacviewGameExport.lua]])"      # CRLF, no trailing newline
        ex.write_bytes(orig)
        S.install_ecm_script(sv)
        assert ex.read_bytes() == orig + b"\r\n" + S.ECM_LINE.encode() + b"\r\n", ex.read_bytes()
        assert Path(sv, "Scripts", "Export.lua.sqe.bak").read_bytes() == orig
        sc.write_text("-- old copy")
        assert S.ecm_script_state(sv) == "old"
        S.install_ecm_script(sv)
        assert S.ecm_script_state(sv) == "ok"
        S.remove_ecm_script(sv)
        assert ex.read_bytes() == orig + b"\r\n", ex.read_bytes()            # our line gone, theirs untouched
        ex.write_bytes(orig + b"\r\ndofile(lfs.writedir() .. [[Scripts\\sqe_ecm_export.lua]])\r\n")     # a hand-made line counts as installed
        S.install_ecm_script(sv)
        assert ex.read_bytes().count(b"sqe_ecm_export") == 1
    print("[ecm install] install / twice / remove / CRLF / backup / old copy / hand line")


def fake_debrief(s):
    """Write a fake state file for the pending sortie (a few dead, one kill) and poll it. -> (status, data) as `s.poll()` gives them; the caller applies."""
    man = s.manifest()
    prim = next((g for g in man.groups if g["kind"] == "asset" and g.get("primary")), None)
    dead = prim["units"][: int(len(prim["units"]) * 0.6)] if prim else []
    data = {"campaign": man.campaign_id, "sortie": man.sortie, "package": man.package_id, "mission_ended": True, "time": 2400, "dead": dead, "ejected": [],
            "landed": [man.player_unit], "player": {"takeoff": 300, "landed": 2300, "ka": 1, "kg": 2, "ks": 0},
            "kills": [{"k": man.player_unit, "kt": "Test", "v": (dead or ["x"])[0], "vt": "TargetType", "w": "AIM-120C", "t": 725}]}
    s.settings.state_file.write_text(json.dumps(data))
    status, got, _tl = s.poll()
    return status, got


def check_fly_debrief_advance():
    """The core loop on the first built jet: fake state file -> poll ok -> apply (clock moves, the pilot log counts the sortie) -> reload -> skip (clock moves)."""
    s = next((b[1] for b in builds() if b[3]), None)
    assert s is not None, "no jet built a mission"
    t0, sorties0 = clock(s), (s.state.pilot or {}).get("sorties", 0)
    status, got = fake_debrief(s)
    assert status == "ok", status
    s.apply(got)
    assert clock(s) != t0, "the campaign did not advance after the debrief"
    assert s.state.pilot["sorties"] > sorties0, "the pilot log did not count the sortie"
    r = mk()
    r.open(s.path)
    assert clock(r) == clock(s) and r.state.pilot["sorties"] == s.state.pilot["sorties"], "the reload differs from the saved campaign"
    t1 = clock(r)
    advance(r)
    assert clock(r) != t1, "skipping did not advance the campaign"
    print("[fly] fake sortie -> poll -> debrief -> reload -> skip: the clock moved each time")


def _file_hashes(folder):
    """{path inside `folder`: hash of its content}, every file in every folder."""
    import hashlib
    hashes = {}
    for path in sorted(Path(folder).rglob("*")):
        if path.is_file():
            hashes[str(path.relative_to(folder))] = hashlib.sha1(path.read_bytes()).hexdigest()
    return hashes


def check_campaign_files():
    """The campaign files (CAMPAIGNPAGE): SQE names them, no save is ever written over, listing writes nothing, and a save this build cannot open is listed as such."""
    import stat
    from sqe import COMPAT_ERA, campaign_files
    from sqe.state import SaveIncompatible
    home = Path(tempfile.mkdtemp(dir=TMP))
    settings = AppSettings(dcs_saves=str(home), persist=False)
    session = Session(settings)
    session.new("Iron Tide", "F-16C", 2, seed=7)
    first = session.path
    session.new("Iron Tide", "F-16C", 2, seed=7)
    second = session.path
    folder = settings.sqe_dir
    assert first != second and first.is_file() and second.is_file(), "two campaigns of one name are two files"
    assert first.name == f"Iron Tide_{campaign_files.read_row(first).campaign_id}.sqe", first.name
    assert json.loads(second.read_text(encoding="utf-8"))["created"], "a new campaign says when it was created"

    # backups belong to the file, six each; the older ones by campaign name stay, and a name that begins like another one is not its backup
    old_backups = settings.backups_dir
    for name in ("Iron_Tide_20250101_000000.sqe", "plain_20250101_000000.sqe", "plain 2~20250101_000000_000000.sqe"):
        (old_backups / name).write_text("kept", encoding="utf-8")
    plain = folder / "plain.sqe"
    shutil.copy2(first, plain)
    session.open(plain)
    for _ in range(8):
        session.save()
    session.open(second)
    for _ in range(8):
        session.save()
    names = [path.name for path in old_backups.iterdir()]
    for stem in ("plain", second.stem):
        own = [name for name in names if name.startswith(stem + "~")]
        assert len(own) == 6, (stem, own)
    for name in ("Iron_Tide_20250101_000000.sqe", "plain_20250101_000000.sqe", "plain 2~20250101_000000_000000.sqe"):
        assert (old_backups / name).read_text(encoding="utf-8") == "kept", name
    plain.unlink()

    # old files: the same id twice, no id, damaged, newer, era 1
    good = json.loads(first.read_text(encoding="utf-8"))
    old = dict(good)
    del old["created"]
    (folder / "Iron Tide.sqe").write_text(json.dumps(old, indent=1), encoding="utf-8")
    (folder / "Saved as.sqe").write_text(json.dumps(old, indent=1), encoding="utf-8")
    without_id = dict(old)
    del without_id["campaign_id"]
    (folder / "no id.sqe").write_text(json.dumps(without_id, indent=1), encoding="utf-8")
    (folder / "damaged.sqe").write_text("not a campaign {{", encoding="utf-8")
    (folder / "newer.sqe").write_text(json.dumps({**old, "compat": COMPAT_ERA + 1, "app_version": "0.99.0"}), encoding="utf-8")
    (folder / "era one.sqe").write_text(json.dumps({**old, "compat": 1, "format": 6, "app_version": "0.41.150"}), encoding="utf-8")
    (folder / "odd.sqe").write_text(json.dumps({"format": "x", "player": [1], "day": "soon"}), encoding="utf-8")
    before = _file_hashes(folder)
    listing = campaign_files.CampaignList()
    rows = {}
    for row in listing.rows(folder):
        rows[row.path.name] = row
    listing.rows(folder)
    assert _file_hashes(folder) == before, "listing writes nothing"
    assert len(rows) == 9 and listing.reads == 9, (sorted(rows), listing.reads)
    expected = {"damaged.sqe": "damaged", "newer.sqe": "newer", "era one.sqe": "older", "odd.sqe": "damaged", "Iron Tide.sqe": "", "no id.sqe": ""}
    for name, problem in expected.items():
        assert rows[name].problem == problem, (name, rows[name].problem)
    assert rows["newer.sqe"].saved_by == "0.99.0" and rows["era one.sqe"].saved_by == "0.41.150"
    assert rows["Iron Tide.sqe"].campaign_id == rows["Saved as.sqe"].campaign_id and rows["Iron Tide.sqe"].created > 0
    assert rows["Iron Tide.sqe"].jet and rows["Iron Tide.sqe"].squadron and rows["Iron Tide.sqe"].state == "running"

    # an old save gets no `created`; one without an id gets one at load and keeps it once saved
    session.open(folder / "no id.sqe")
    shown = campaign_files.read_row(folder / "no id.sqe").created
    session.save()
    assert abs(campaign_files.read_row(folder / "no id.sqe").created - shown) < 0.01, "an old save's shown creation date does not move when it is saved"
    given = json.loads((folder / "no id.sqe").read_text(encoding="utf-8"))
    assert given["campaign_id"] and "created" not in given
    session.open(folder / "no id.sqe")
    assert session.state.campaign_id == given["campaign_id"]
    session.open(second)

    # rename: only the name; refused for a save that cannot be opened, and nothing changes when the file cannot be written
    target = folder / "Saved as.sqe"
    campaign_files.rename_campaign(target, "  Second wing  ")
    assert json.loads(target.read_text(encoding="utf-8")) == {**old, "name": "Second wing"}, "rename changes the name and nothing else"
    before = _file_hashes(folder)
    for name in ("damaged.sqe", "newer.sqe", "era one.sqe", "odd.sqe"):
        try:
            campaign_files.rename_campaign(folder / name, "x")
        except campaign_files.CampaignFileError:
            pass
        else:
            raise AssertionError(f"{name}: rename should be refused")
        try:
            campaign_files.duplicate_campaign(folder / name, folder)
        except campaign_files.CampaignFileError:
            pass
        else:
            raise AssertionError(f"{name}: duplicate should be refused")
        try:
            session.open(folder / name)
        except SaveIncompatible as error:
            error.info()
        else:
            raise AssertionError(f"{name}: should not open")
    os.chmod(target, stat.S_IREAD)
    try:
        campaign_files.rename_campaign(target, "Locked")
    except OSError:
        pass
    else:
        assert os.name != "nt", "a read-only file is not written over"
    os.chmod(target, stat.S_IREAD | stat.S_IWRITE)
    if os.name == "nt":
        assert _file_hashes(folder) == before, "a refused or failed change leaves every file as it was"

    # duplicate: a new file with a new id; the original is untouched
    original = first.read_bytes()
    copy = campaign_files.duplicate_campaign(first, folder)
    twin = json.loads(copy.read_text(encoding="utf-8"))
    assert first.read_bytes() == original and copy != first
    assert twin["campaign_id"] != good["campaign_id"] and twin["name"] == "Iron Tide (copy)"
    session.open(copy)
    session.skip_turn()
    assert first.read_bytes() == original, "playing the copy leaves the original alone"

    # delete: into `deleted`, never over a file there, never the open campaign, never listed again
    try:
        campaign_files.delete_campaign(copy, folder, session.path)
    except campaign_files.CampaignFileError:
        pass
    else:
        raise AssertionError("the open campaign must not be deleted")
    victim = folder / "twice.sqe"
    victim.write_text("one", encoding="utf-8")
    one = campaign_files.delete_campaign(victim, folder, session.path)
    victim.write_text("two", encoding="utf-8")
    two = campaign_files.delete_campaign(victim, folder, session.path)
    assert one != two and one.read_text(encoding="utf-8") == "one" and two.read_text(encoding="utf-8") == "two" and one.parent.name == "deleted"
    for row in campaign_files.CampaignList().rows(folder):
        assert row.path.parent == folder, "deleted and backups are not listed"

    # a new save never writes over a file, and a failed new campaign leaves the open one open
    try:
        session.save(second, new=True)
    except FileExistsError:
        pass
    else:
        raise AssertionError("a first save must not write over a file")
    # a save with no id and twice the same id, opened and saved: each in its own file
    for name in ("no id.sqe", "Iron Tide.sqe"):
        session.open(folder / name)
        session.save()
        assert session.path == folder / name and session.moved_to is None

    # the PC's clock goes back: the backup of the save just made is kept, and the names still sort in the order of the saves
    session.open(second)
    ahead = settings.backups_dir / f"{second.stem}~29990101_000000_000000.sqe"
    ahead.write_text("from the future", encoding="utf-8")
    for _ in range(3):
        session.save()
    own = sorted(path.name for path in settings.backups_dir.glob(second.stem + "~*"))
    assert len(own) == 6 and own[-1] > ahead.name and (settings.backups_dir / own[-1]).read_bytes() == second.read_bytes(), own

    # another file of the same size and time in the place of a listed one is read again
    listed = folder / "Saved as.sqe"
    listing = campaign_files.CampaignList()
    status = listed.stat()
    assert "Second wing" in [row.name for row in listing.rows(folder)]
    swap = folder / "swap.tmp"
    swap.write_bytes(listed.read_bytes().replace(b"Second wing", b"Second ring"))
    os.utime(swap, ns=(status.st_atime_ns, status.st_mtime_ns))
    os.replace(swap, listed)
    assert listed.stat().st_size == status.st_size and "Second ring" in [row.name for row in listing.rows(folder)]
    print("[campaign files] two of one name, old files untouched by listing, same id, no id, damaged / newer / era 1, rename, duplicate, delete, backups per file")


def _campaign_window(name, answers=None):
    """A new campaign in a folder of its own and a window on it. -> (window, application, said): `said` gets one (kind, title, text) per message box;
    `answers` = {"leave": False} answers the "leave without the unsaved turns?" question with No."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox
    app = QApplication.instance() or QApplication([])
    from sqe.gui.app import MainWindow
    said = []
    if answers is None:
        answers = {"leave": True}

    def say(kind):
        def box(_parent, title, text, *_args):
            said.append((kind, title, text))
            if kind == "question" and title == "Not saved" and not answers["leave"]:
                return QMessageBox.No
            return QMessageBox.Yes
        return staticmethod(box)

    for kind in ("information", "warning", "critical", "question"):
        setattr(QMessageBox, kind, say(kind))
    home = Path(tempfile.mkdtemp(dir=TMP))
    session = Session(AppSettings(dcs_saves=str(home), persist=False))
    session.new(name, "F-16C", 3, seed=7)
    window = MainWindow(session)
    window.refresh_all()
    window.show()
    app.processEvents()
    return window, app, said


def _turn_on_disk(path):
    saved = json.loads(Path(path).read_text(encoding="utf-8"))
    return saved["day"], saved["turn"]


def _turn_in_memory(session):
    return session.state.day, session.state.turn


def _titles(said):
    titles = []
    for _kind, title, _text in said:
        titles.append(title)
    return titles


def _every_turn_skipped(window):
    """An automatic skip that runs on: both boxes ticked, nothing to fly."""
    def options():
        return True, True, None

    def nothing_to_fly(_package):
        return False

    window.p_miss.auto_options = options
    window.session.flyable = nothing_to_fly


def check_close_in_skip():
    """Closing the window while an automatic skip runs keeps its turns, and no step runs after."""
    window, app, said = _campaign_window("Closing")
    session = window.session
    path = session.path
    before = _turn_on_disk(path)
    _every_turn_skipped(window)
    window.skip_turn()
    for _ in range(8):
        app.processEvents()
    reached = _turn_in_memory(session)
    assert window._auto_busy and reached != before and _turn_on_disk(path) == before, "the run is under way and not saved yet"
    said.clear()
    window.close()
    for _ in range(5):
        app.processEvents()
    assert not window.isVisible() and not window._auto_busy and app.overrideCursor() is None
    assert _turn_on_disk(path) == reached and _turn_in_memory(session) == reached and said == [], (reached, _turn_on_disk(path), said)
    print("[close in skip] closing during an automatic skip saves the turns it made and ends the run")


def check_failed_save():
    """A save that cannot be written: one message, the turns stay, and the campaign is not left without the player's word."""
    import stat
    answers = {"leave": False}
    window, app, said = _campaign_window("Locked", answers)
    session = window.session
    path = session.path
    other = path.parent / "other.sqe"
    shutil.copy2(path, other)
    start = _turn_on_disk(path)
    if os.name != "nt":
        print("[failed save] not run: a read-only file stops a save on Windows only")
        return
    os.chmod(path, stat.S_IREAD)
    try:
        said.clear()
        window.skip_turn()                                       # one plain turn
        assert session.unsaved and _titles(said).count("Not saved") == 1 and _turn_on_disk(path) == start != _turn_in_memory(session), said
        said.clear()
        window.save()                                            # Ctrl+S
        assert _titles(said) == ["Not saved"], said
        _every_turn_skipped(window)
        said.clear()
        window.skip_turn()
        for _ in range(2000):
            app.processEvents()
            if not window._auto_busy:
                break
        assert not window._auto_busy and _titles(said).count("Not saved") == 1, _titles(said)
        reached = _turn_in_memory(session)
        said.clear()
        assert not window.open_path(other) and session.path == path and _turn_in_memory(session) == reached, "No = stay"
        window.new_campaign()
        window.close()
        assert window.isVisible() and session.path == path and _titles(said) == ["Not saved"] * 3, said
    finally:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    said.clear()
    window.save()
    assert not session.unsaved and said == [] and _turn_on_disk(path) == reached, "Save tries again"
    # accepted results that could not be saved: the debrief is there, and the companion program waits for the save that holds them
    from sqe.gui import drawer as D
    from sqe import companion_program
    del session.flyable
    started = []
    real_start = companion_program.start

    def note_start(_settings, event, _path):
        started.append(event)

    companion_program.start = note_start
    try:
        def no_options():
            return False, False, None

        window.p_miss.auto_options = no_options
        package = first_flyable(session)
        window.do_fly(package.number, session.flyable(package)[0].id)
        os.chmod(path, stat.S_IREAD)
        status, _got = fake_debrief(session)
        assert status == "ok", status
        window.drawer.panel._poll()
        said.clear()
        window.drawer.panel.b_ok.click()
        assert window.drawer.has(D.DebriefPanel) and _titles(said) == ["Not saved"] and started == [], (said, started)
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        window.save()
        assert started == [companion_program.RESULTS_ACCEPTED], started
        os.chmod(path, stat.S_IREAD)
        window.skip_turn()
        answers["leave"] = True
        assert window.open_path(other) and session.path == other and not session.unsaved, "Yes = leave"
    finally:
        companion_program.start = real_start
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    window.hide()
    print("[failed save] skip, automatic skip, Accept and Save each say it once; the turns stay; Open, New and closing ask; Save tries again")


def check_held_save():
    """A reader that holds the save for a moment does not cost the player a save; one that never lets go gives one OSError, the old file stays and no temporary file is left."""
    import threading
    import time
    from sqe.state import write_whole
    if os.name != "nt":
        print("[held save] not run: an open file stops a save on Windows only")
        return
    folder = TMP / "held"
    folder.mkdir()
    path = folder / "campaign.sqe"
    write_whole(path, "first")

    reader = open(path, "rb")

    def let_go():
        time.sleep(0.2)
        reader.close()

    thread = threading.Thread(target=let_go)
    thread.start()
    write_whole(path, "second")
    thread.join()
    assert path.read_text(encoding="utf-8") == "second"

    errors = 0
    with open(path, "rb"):
        try:
            write_whole(path, "third")
        except OSError:
            errors += 1
    assert errors == 1 and path.read_text(encoding="utf-8") == "second", (errors, path.read_text(encoding="utf-8"))

    # the one that holds it puts a newer version there: that one stays
    writer = open(path, "r+b")

    def write_and_let_go():
        time.sleep(0.15)
        writer.write(b"newer version")
        writer.close()

    thread = threading.Thread(target=write_and_let_go)
    thread.start()
    errors = 0
    try:
        write_whole(path, "fourth")
    except OSError:
        errors += 1
    thread.join()
    assert errors == 1 and path.read_text(encoding="utf-8") == "newer version", (errors, path.read_text(encoding="utf-8"))
    assert [item.name for item in folder.iterdir()] == ["campaign.sqe"], list(folder.iterdir())
    print("[held save] a save waits out a reader of 200 ms; one that stays gives one error, the old file is whole and no temporary file is left; a newer version put there meanwhile stays")


def check_kept_copies():
    """A file in `backups` or `deleted` is never played in: a copy of it in the campaign folder is opened."""
    window, app, said = _campaign_window("Kept")
    session = window.session
    folder = session.campaigns_dir()
    original = session.path
    for _ in range(3):
        session.skip_turn()
    backup = sorted(session.settings.backups_dir.glob("*.sqe"))[0]
    deeper = folder / "deleted" / "a" / "b"
    deeper.mkdir(parents=True)
    shutil.copy2(backup, deeper / "old one.sqe")
    campaign_id = session.state.campaign_id
    for source in (backup, deeper / "old one.sqe"):
        content = source.read_bytes()
        files = len(list(folder.glob("*.sqe")))
        said.clear()
        assert window.open_path(source)
        copy = session.path
        assert copy.parent == folder and copy != original and len(list(folder.glob("*.sqe"))) == files + 1, copy
        assert session.state.campaign_id == campaign_id and _titles(said) == ["Opened a copy"], said
        session.skip_turn()
        assert source.read_bytes() == content, "the kept file stays as it is"
    # the last campaign of the settings points there: the same at start
    again = Session(AppSettings(dcs_saves=session.settings.dcs_saves, persist=False, last_campaign=str(backup)))
    again.open(Path(again.settings.last_campaign))
    assert again.path.parent == folder and again.settings.last_campaign == str(again.path) and again.copied_from
    # a symbolic link to a kept file counts as one (where this PC allows links)
    link = folder.parent / "link.sqe"
    try:
        os.symlink(backup, link)
    except OSError:
        print("[kept copies] no symbolic links on this PC: that case was not run")
    else:
        again.open(link)
        assert again.path.parent == folder and backup.is_file()
    window.hide()
    print("[kept copies] a backup and a deleted campaign open as copies, at start too; the source is untouched")


def check_two_windows():
    """Two sessions on one file: the one that is behind never writes over the other's turns."""
    window, app, said = _campaign_window("Twice")
    session = window.session
    shared = session.path
    second = Session(AppSettings(dcs_saves=session.settings.dcs_saves, persist=False))
    second.open(shared)
    for _ in range(3):
        second.skip_turn()
    theirs = shared.read_bytes()
    said.clear()
    window.save()
    mine = session.path
    assert mine != shared and mine.parent == shared.parent and shared.read_bytes() == theirs, "their turns stay"
    assert session.settings.last_campaign == str(mine) and _titles(said) == ["Saved beside"], said
    said.clear()
    window.save()
    assert session.path == mine and said == [], "from now on it is this session's own file"
    os.utime(mine, ns=(1_000_000_000, 1_000_000_000))             # a sync tool touches the time only
    session.save()
    assert session.path == mine and session.moved_to is None
    mine.unlink()
    session.save()
    assert session.path == mine and mine.is_file(), "a file that is gone is written again"
    # Duplicate and Rename of the open row go the same way
    page = window.p_campaigns
    window.show_campaigns_page()
    for action in ("duplicate", "rename"):
        second.open(session.path)
        second.skip_turn()
        theirs = second.path.read_bytes()
        behind = session.path
        page.refresh()
        page.select(behind)
        if action == "duplicate":
            page.duplicate_selected()
        else:
            from PySide6.QtWidgets import QInputDialog

            def type_name(*_args, **_keywords):
                return "Mine", True

            QInputDialog.getText = staticmethod(type_name)
            page.rename_selected()
        assert session.path != behind and behind.read_bytes() == theirs, action
    window.hide()
    print("[two windows] a save, Duplicate and Rename in the window that is behind go to a new file; the other's turns stay")


def check_campaign_page():
    """The Campaigns page: 50 files listed (measured), open, rename, duplicate and delete through the page, and the open campaign stays when a new one fails."""
    import time
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
    app = QApplication.instance() or QApplication([])
    from sqe.gui.app import MainWindow
    from sqe import campaign_files
    def say_nothing(*_args, **_keywords):
        return None

    def say_yes(*_args, **_keywords):
        return QMessageBox.Yes

    def type_renamed(*_args, **_keywords):
        return "Renamed", True

    QMessageBox.information = staticmethod(say_nothing)                  # a message box would wait for a click
    QMessageBox.warning = staticmethod(say_nothing)
    QMessageBox.question = staticmethod(say_yes)
    home = Path(tempfile.mkdtemp(dir=TMP))
    settings = AppSettings(dcs_saves=str(home), persist=False)
    session = Session(settings)
    session.new("Page test", "F-16C", 2, seed=7)
    first = session.path
    content = first.read_text(encoding="utf-8")
    for number in range(49):
        (settings.sqe_dir / f"file {number:02d}.sqe").write_text(content.replace('"Page test"', f'"Page {number:02d}"'), encoding="utf-8")
    window = MainWindow(session)
    page = window.p_campaigns
    window.refresh_all()
    window.show()
    start = time.perf_counter()
    window.show_campaigns_page()
    app.processEvents()
    first_time = time.perf_counter() - start
    start = time.perf_counter()
    page.refresh()
    app.processEvents()
    second_time = time.perf_counter() - start
    assert page.table.rowCount() == 50 and page.library.reads == 50, (page.table.rowCount(), page.library.reads)
    assert page.selected().path == first, "the open campaign is selected"

    other = settings.sqe_dir / "file 00.sqe"
    page.select(other)
    QInputDialog.getText = staticmethod(type_renamed)
    page.rename_selected()
    assert campaign_files.read_row(other).name == "Renamed" and session.path == first
    page.select(first)
    page.rename_selected()
    assert session.state.name == "Renamed" and campaign_files.read_row(first).name == "Renamed"
    page.delete_selected()
    assert first.is_file(), "the open campaign is not deleted"
    page.select(other)
    page.duplicate_selected()
    assert page.table.rowCount() == 51 and page.selected().name == "Renamed (copy)"
    page.delete_selected()
    assert page.table.rowCount() == 50
    page.select(other)
    page.open_selected()
    assert session.path == other and window.stack.currentIndex() == 0, "Open opens the campaign and shows the Overview"

    state, path = session.state, session.path
    real_sqe = settings.dcs_saves
    blocked = home / "blocked"
    blocked.write_text("a file where the folder should be", encoding="utf-8")
    settings.dcs_saves = str(blocked)
    try:
        session.new("Cannot be written", "F-16C", 2, seed=7)
    except OSError:
        pass
    else:
        raise AssertionError("a new campaign with no folder must fail")
    assert session.state is state and session.path == path, "the open campaign stays open"
    settings.dcs_saves = real_sqe
    window._auto_busy = True
    assert not window.open_path(first) and session.path == path, "no other campaign while an automatic skip runs"
    window._auto_busy = False
    window.hide()
    print(f"[campaign page] 50 files listed in {first_time:.2f} s the first time, {second_time:.3f} s again; open, rename, duplicate, delete")


# ---- 2. the dialogs build -----------------------------------------------------------------------------------------------------------------------
def check_dialogs():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from sqe.gui.dialogs import NewCampaignDialog, SettingsDialog
    (TMP / "gsv").mkdir(exist_ok=True)
    QMessageBox.information = staticmethod(lambda *a, **k: None)         # a message box would wait for a click
    settings = AppSettings(dcs_saves=str(TMP / "gsv"), persist=False)
    dlg = SettingsDialog(settings)
    dlg._save()
    assert (settings.companion_program, settings.companion_arguments) == ("", ""), "no companion program unless the user sets one"
    dlg.companion.setText('"C:/Some Folder/tool.exe"')
    dlg.companion_args.setText(' "C:/a b/script.py" --fast ')
    dlg._save()
    assert (settings.companion_program, settings.companion_arguments) == (os.path.normpath("C:/Some Folder/tool.exe"), '"C:/a b/script.py" --fast'), "the companion program is kept"
    assert NewCampaignDialog(None, "rain").values(), "the new-campaign dialog gives its values"
    print("[gui] settings and new-campaign dialogs build; save and values run")


def check_crew_writing():
    """The card for a companion app that writes crew stories: what it says for every state of the file, "stopped" for a writer that went quiet, and nothing for a missing or broken
    file. SQE never touches the file."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from sqe import crew_writing
    from sqe.gui import theme
    from sqe.gui.app import CrewWritingCard
    app.setStyleSheet(theme.QSS)
    beat = 1700000000.0
    good = {"format": 1, "state": "writing", "what": "Stories for the crew", "now": "Viper 2", "done": 14, "total": 40, "seconds_left": 360, "beat": beat}
    path = TMP / "crew_writing.json"

    def look(changes, seconds_later=0.0):
        """A fresh reader looks at the file with these changes, so many seconds after its beat."""
        path.write_text(json.dumps({**good, **changes}), encoding="utf-8")
        return crew_writing.CrewWriting(path).look(beat + seconds_later)

    assert crew_writing.CrewWriting(TMP / "no_such_file.json").look(beat) is None, "no file, no card"
    shown = look({})
    assert (shown.status, shown.count, shown.percent, shown.note) == ("writing", "14 of 40", 35, "about 6 min left"), shown
    assert look({"seconds_left": None}).note == "" and look({"seconds_left": 20}).note == "under a minute", "the time left"
    assert look({"state": "paused"}).status == "paused" and look({"state": "failed"}).status == "stopped" and look({"state": "done"}) is None, "the states"
    assert look({}, 25).status == "writing" and look({}, 40).status == "stopped" and look({}, 700) is None, "a writer that went quiet"
    for wrong in ({"format": 2}, {"state": "?"}, {"done": 41}, {"total": 0}, {"done": True}, {"now": None}, {"beat": "now"}, {"beat": float("nan")}):
        assert look(wrong) is None, wrong
    for text in ("", "[]", json.dumps(good)[:40]):
        path.write_text(text, encoding="utf-8")
        assert crew_writing.CrewWriting(path).look(beat) is None and path.read_text(encoding="utf-8") == text, text

    # one reader over a whole run: it sees each change, says "stopped" for a minute and then leaves the player alone
    path.write_text(json.dumps(good), encoding="utf-8")
    reader = crew_writing.CrewWriting(path)
    assert reader.look(beat).count == "14 of 40"
    path.write_text(json.dumps({**good, "done": 15, "now": "a much longer name", "beat": beat + 5}), encoding="utf-8")
    assert reader.look(beat + 5).count == "15 of 40", "the next piece"
    assert reader.look(beat + 50).status == "stopped" and reader.look(beat + 105).status == "stopped" and reader.look(beat + 115) is None, "stopped, then gone"

    card = CrewWritingCard()
    height = card.height()
    assert card.isHidden(), "no card before there is something to show"
    card.show_state(look({"what": "<b>Stories</b>", "now": "a name that is far too long for the sidebar"}))
    assert not card.isHidden() and card.piece.text().endswith(", 14 of 40") and card.bar.value() == 35 and card.height() == height, card.piece.text()
    assert card.head.text().startswith("<b>") and "&lt;b&gt;" in card.toolTip(), "texts of the file are never read as HTML"
    card.show_state(None)
    assert card.isHidden(), "the card goes away"


def check_main_window():
    """The main window builds on a fresh campaign, refreshes and shows every page of its stack without an exception. No labels, tabs or row counts."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox
    app = QApplication.instance() or QApplication([])
    from sqe.gui import theme
    from sqe.gui.app import MainWindow
    QMessageBox.information = staticmethod(lambda *a, **k: None)         # a message box would wait for a click
    QMessageBox.warning = staticmethod(lambda *a, **k: None)
    app.setStyleSheet(theme.QSS)
    w = MainWindow(fresh_session(2, 3))
    w.refresh_all()
    w.show()
    for i in range(w.stack.count()):
        w.stack.setCurrentIndex(i)
        app.processEvents()
    # SORTIEDRAWER: a built sortie sits in the drawer; Accept Results applies it once and shows the debrief there; Continue empties the drawer
    from sqe.gui import drawer as D
    from sqe import companion_program
    started = []
    real_start = companion_program.start
    companion_program.start = lambda settings, event, path: started.append(event)
    s = w.session
    pk = first_flyable(s)
    assert pk is not None, "nothing to fly"
    assert w.p_miss.first_hint.isHidden(), "no first-flight line for a player who has flown before"
    s.settings.first_fly_hint = True                          # FIRSTFLIGHT: the line shows until the first FLY
    w.refresh_all()
    assert not w.p_miss.first_hint.isHidden(), "a new player sees the first-flight line"
    w.do_fly(pk.number, s.flyable(pk)[0].id)
    assert not s.settings.first_fly_hint and w.p_miss.first_hint.isHidden(), "FLY puts the first-flight line away"
    assert w.drawer.has(D.SortiePanel), "a built sortie is in the drawer"
    sorties0 = (s.state.pilot or {}).get("sorties", 0)
    status, _got = fake_debrief(s)
    assert status == "ok", status
    w.drawer.panel._poll()
    assert started == [], "building a sortie and reading its results starts no companion program"
    w.drawer.panel.b_ok.click()
    assert s.state.pending is None and s.state.pilot["sorties"] == sorties0 + 1, "Accept Results applied the sortie once"
    assert w.drawer.has(D.DebriefPanel), "the debrief is in the drawer"
    w.drawer.panel.b_continue.click()
    if w.drawer.has(D.ReportPanel):
        w.drawer.panel.b_continue.click()
    assert w.drawer.panel is None, "Continue empties the drawer"
    assert started == [companion_program.RESULTS_ACCEPTED], started
    companion_program.start = real_start
    w.hide()                                                  # not close(): a save prompt would wait for a click
    print(f"[gui] the main window refreshes and shows its {w.stack.count()} pages; a sortie goes through the drawer (accept, debrief, continue)")


# ---- 3. missions are generated ----------------------------------------------------------------------------------------------------------------
def check_missions_build():
    got = [(ac, miz) for ac, _s, _p, miz in builds() if miz]
    assert got, "no jet built a mission"
    for ac, miz in got:
        assert miz[:2] == b"PK", (ac, "the .miz is not a zip")
    print(f"[missions] built a .miz for {len(got)} of {len(BUILD_CASES)} jets: " + ", ".join(ac for ac, _ in got))


def check_required_flights():
    """Every stored package carries a flight for the job the planner lists first for its objective (a package with only support flights is broken)."""
    from sqe.packages import PackageBuilder
    n = 0
    for ac, s, pkgs, _miz in builds():
        for p in pkgs:
            job = PackageBuilder(s.state)._slots(p.objective, False, 0, p.extra)[0].role
            assert any(f.role == job and not f.tag for f in p.flights), (ac, p.number, p.objective.description, job)
            n += 1
    print(f"[packages] {n} stored packages each carry their first job's flight")


# ---- 5. the .miz structure loads in DCS without errors ------------------------------------------------------------------------------------------
def check_miz_parses():
    for ac, _s, _p, miz in builds():
        if not miz:
            continue
        z, M = _mission(miz)
        assert z.testzip() is None, (ac, "damaged zip")
        need = ["mission", "options", "warehouses", "theatre", "l10n/DEFAULT/dictionary", "l10n/DEFAULT/mapResource"]
        assert all(n in z.namelist() for n in need), (ac, [n for n in need if n not in z.namelist()])
        for n in need:
            if n == "theatre":
                assert z.read(n).strip(), (ac, "empty theatre")
            else:
                lua.loads(z.read(n).decode("utf-8"))                     # DCS reads these as Lua
        assert any(player for _g, player in _air_groups(M)), (ac, "no player slot")
    print("[miz] zip sound, members present, Lua parses, a player slot exists")


RADIO_REQUESTS = {
    "Tower": ("weather", "wind", "clouds", "visibility", "altimeter", "recovery"),
    "Awacs": ("tanker", "coverage", "briefed_threats"),
    "Jtac": ("target", "target_place", "coordinates", "friendlies", "laser_code", "air_defence"),
    "Tanker": ("position", "altitude", "speed", "tacan", "boom_or_basket", "numbers"),
}


def _player_presets(M):
    """Every preset frequency of the person's jet; empty for a jet without presets (its radios are set by hand)."""
    found = set()
    for group, player in _air_groups(M):
        if not player:
            continue
        for unit in group["units"].values():
            for radio in (unit.get("Radio") or {}).values():
                for mhz in (radio.get("channels") or {}).values():
                    found.add(round(float(mhz), 3))
    return found


# WARBLOCK: the keys SQE may send to a companion app. A man who ejected is always picked up: there is no key for anything worse.
WAR_KEYS = {"strike_done", "sortie_other_won", "sortie_other_lost", "jet_lost", "base_lost", "base_back", "base_taken", "base_retaken_by_enemy", "runway_shut", "runway_open",
            "front_holding", "front_losing", "front_moved_forward", "front_moved_back", "carrier_lost", "tanker_lost", "awacs_lost", "crew_picked_up", "next_objective", "campaign_won", "campaign_lost"}
STANDING_KEYS = ("front_holding", "front_losing", "next_objective")      # what holds now, whatever happened


def _check_war_block(war):
    """The shape of the `war` block: its fields, known keys, ids that differ, at most 12 facts, the newest first."""
    assert list(war) == ["campaign", "theatre", "level", "day", "turn", "status", "posture", "front", "next", "facts"], list(war)
    assert list(war["front"]) == ["word", "sector"], war["front"]
    assert war["front"]["word"] in ("holding", "even", "losing", None), war["front"]
    assert len(war["facts"]) <= 12, len(war["facts"])
    ids = set()
    last_day = 10 ** 6
    for fact in war["facts"]:
        assert list(fact) == ["id", "key", "day", "place", "who", "result", "slot", "group"], list(fact)
        assert fact["key"] in WAR_KEYS, fact["key"]
        assert (fact["result"] in ("destroyed", "damaged", "missed")) == (fact["key"] == "strike_done"), fact
        assert isinstance(fact["slot"], int), fact
        ids.add(fact["id"])
        day = fact["day"]
        if day is None:
            day = -1                                              # no day: behind all the others
        assert day <= last_day, "the newest fact comes first"
        last_day = day
    assert len(ids) == len(war["facts"]), "two facts with one id"


def _war_events(state):
    """[(key, day, place, who, slot, group)] of the block, without what merely holds now."""
    from sqe import war_facts
    war = war_facts.block(state)
    _check_war_block(war)
    events = []
    for fact in war["facts"]:
        if fact["key"] not in STANDING_KEYS:
            events.append((fact["key"], fact["day"], fact["place"], fact["who"], fact["slot"], fact["group"]))
    return events


def _quiet_day_three():
    """A campaign on day 3 with one of our fields fallen, nothing else to tell, and one flyable package of a flight with a wingman. -> (session, the field's name, the day it fell)."""
    from sqe import ground, war_facts
    s = fresh_session(2, 11, "FA-18C")
    while s.state.day < 3:
        s.skip_turn()
    package = first_flyable(s)
    state = s.state
    assert state.day == 3 and package is not None, "the check needs something to fly on day 3"
    state.war_events = []
    state.ground["craters"] = {}
    zone, field_id = list(state.ground["fall"].items())[0]
    state.ground["red"][int(zone)] = 60.0
    state.ground["blue"][int(zone)] = 0.0
    ground.check_falls(state)
    assert field_id in state.ground["fallen"], "the field fell"
    return s, war_facts.place_of(state, field_id), field_id


def _fly_with(s, dead, ejected, landings=None):
    """Fly one package alone, with these jets of the player's flight (by number) in the results. The other packages are taken out, so nothing else happens. -> the flight's callsign."""
    package = first_flyable(s)
    flight = None
    for candidate in s.flyable(package):
        if candidate.count > 1:
            flight = candidate
    assert flight is not None, "the check needs a flight with a wingman"
    s.state.plan = [entry for entry in s.state.plan if entry["number"] == package.number]
    s.fly(package.number, flight.id)
    manifest = s.manifest()
    data = {"campaign": manifest.campaign_id, "sortie": manifest.sortie, "package": manifest.package_id, "mission_ended": True, "time": 60,
            "dead": [f"{flight.callsign}-{number}" for number in dead], "ejected": [f"{flight.callsign}-{number}" for number in ejected],
            "landed": [manifest.player_unit], "player": {"takeoff": 10, "landed": 50, "ka": 0, "kg": 0, "ks": 0}, "kills": []}
    if landings:
        data["landings"] = {}
        for number, coalition in landings.items():
            data["landings"][f"{flight.callsign}-{number}"] = {"p": "Test Field", "c": coalition}
    s.settings.state_file.write_text(json.dumps(data))
    status, got, _tally = s.poll()
    assert status == "ok", status
    s.apply(got)
    return flight.callsign


def _check_flown_strike():
    """The player's own strike: destroyed when the target is gone, missed when nothing was hit, and no fact when the mission ended before the time on target."""
    s, _place, _field_id = _quiet_day_three()
    package = first_flyable(s)
    while package.objective.type.value not in ("STRIKE", "DEAD", "CAS") or package.objective.aim == "RUNWAY":
        s.skip_turn()
        package = first_flyable(s)
    s.state.plan = [entry for entry in s.state.plan if entry["number"] == package.number]
    s.state.war_events = []
    s.fly(package.number, s.flyable(package)[0].id)
    manifest = s.manifest()
    target_units = []
    for group in manifest.groups:
        if group["kind"] == "asset" and group.get("primary"):
            target_units = group["units"]
    assert target_units, "the strike has a target in the mission"
    built = Path(s.path).read_text(encoding="utf-8")
    path = Path(s.path).with_name("war_strike.sqe")
    for dead, seconds, wanted in ((target_units, 90000, ["destroyed"]), ([], 90000, ["missed"]), ([], 60, [])):
        path.write_text(built, encoding="utf-8")                  # accepting the results saves the campaign, so every case starts from the built sortie again
        again = mk()
        again.open(path)
        data = {"campaign": manifest.campaign_id, "sortie": manifest.sortie, "package": manifest.package_id, "mission_ended": True, "time": seconds, "dead": dead, "ejected": [],
                "landed": [manifest.player_unit], "player": {"takeoff": 10, "landed": 50, "ka": 0, "kg": 0, "ks": 0}, "kills": []}
        again.apply(data)
        results = [event["result"] for event in again.state.war_events if event["key"] == "strike_done"]
        assert results == wanted, (seconds, results, wanted)


def _check_unseen_raid():
    """A raid blue did not see: a jet lost to it is told, where it was is not. A few holes in a runway are no raid that did its job; enough to close it are."""
    from types import SimpleNamespace
    from sqe import war_facts
    from sqe.packages import Package
    s = fresh_session(2, 11, "FA-18C")
    state = s.state
    package = first_flyable(s)
    data = package.to_dict()
    data["objective"]["type"] = "FLEET_DEFENSE"
    data["extra"]["unseen_raid"] = True
    state.war_events = []
    war_facts.sortie_by_dice(state, Package.from_dict(data), {"success": True, "lost_by": {package.flights[0].id: 1}})
    assert [(event["key"], event["place"]) for event in state.war_events] == [("jet_lost", None)], state.war_events

    field_id = state.ground["rbases"][0]["id"]
    raid = {"id": "p-runway", "number": 77, "objective": {"type": "STRIKE", "aim": "RUNWAY", "target_id": field_id}, "flights": [], "extra": {}}
    state.plan = [raid]
    manifest = SimpleNamespace(merged=[{"id": "p-runway", "number": 77}], groups=[], player_unit="")
    for hits, wanted in ((1, []), (3, ["sortie_other_won"])):
        state.war_events = []
        war_facts.flown(state, {}, manifest, {"rwy": {field_id: hits}}, {"packages": [{"number": 77, "damage": 0.0}]}, {77})
        assert [event["key"] for event in state.war_events] == wanted, (hits, state.war_events)


def _check_rescues():
    """Every man of ours who ejected is picked up, once, and no lost jet is told beside him. Nothing about the player, about a jet that landed on a field that is not ours, or
    about the enemy."""
    from types import SimpleNamespace
    from sqe import war_facts
    from sqe.packages import Package
    s = fresh_session(2, 11, "FA-18C")
    state = s.state
    data = first_flyable(s).to_dict()
    data["objective"]["type"] = "STRIKE"
    data["objective"]["aim"] = ""
    package = Package.from_dict(data)
    callsign = package.flights[0].callsign
    groups = [{"kind": "friendly", "ref": "f1", "units": ["Own-1", "Own-2", "Own-3", "Own-4"], "callsign": "Own", "pkg": package.id},
              {"kind": "friendly", "ref": "f2", "units": [f"{callsign}-1", f"{callsign}-2"], "callsign": callsign, "pkg": package.id},
              {"kind": "support", "ref": "tanker", "units": ["Texaco 1"], "label": "Texaco"},
              {"kind": "enemy_air", "ref": "red", "units": ["Bandit-1"]}]
    manifest = SimpleNamespace(merged=[], groups=groups, player_unit="Own-1")
    results = {"dead": ["Own-1", "Own-2", "Own-3", "Bandit-1", "Texaco 1", f"{callsign}-1"],
               "ejected": ["Own-1", "Own-2", "Own-2", "Own-4", "Bandit-1", "Texaco 1", f"{callsign}-1", f"{callsign}-2"],
               "landings": {"Own-4": {"p": "Test Field", "c": 1}}}
    state.war_events = []
    war_facts.flown(state, {}, manifest, results, {}, set())
    told = [(event["key"], event["who"], event["slot"], event["group"]) for event in state.war_events]
    assert told == [("crew_picked_up", "Own", 2, "Own"), ("jet_lost", "Own", 3, "Own"), ("crew_picked_up", callsign, 1, callsign), ("crew_picked_up", callsign, 2, callsign),
                    ("crew_picked_up", "Texaco", 0, None)], told

    # the player left early, so the war sim decides that package again: its flight's loss is told already
    outcome = {"success": False, "lost_by": {package.flights[0].id: 2}}
    war_facts.sortie_by_dice(state, package, outcome)
    assert len(state.war_events) == len(told), state.war_events
    state.turn += 1                                               # the next turn it is a new loss
    war_facts.sortie_by_dice(state, package, outcome)
    assert state.war_events[-1]["key"] == "sortie_other_lost" and len(state.war_events) == len(told) + 1, state.war_events


def check_war_facts():
    """WARBLOCK: a day-3 save with one lost field and one ejected wingman gives the field and the rescue; a wingman who went down with his jet gives a lost jet; a fact that
    is no longer true leaves; a save from before the notebook, or with a damaged one, opens and still tells what the campaign shows."""
    from sqe import clock as campaign_clock, ground, war_facts
    s, place, field_id = _quiet_day_three()
    callsign = _fly_with(s, dead=[2], ejected=[2])
    r = mk()
    r.open(s.path)
    assert r.state.day == 3, r.state.day
    lost_field = ("base_lost", 3, place, None, 0, None)
    events = _war_events(r.state)
    rescues = [event for event in events if event[0] == "crew_picked_up"]
    assert len(events) == 2 and lost_field in events, events
    assert [(event[1], event[3], event[4], event[5]) for event in rescues] == [(3, callsign, 2, callsign)], events

    # an old save has no notebook, a damaged one has rubbish in it: the field is still lost, the day is not known
    saved = json.loads(Path(s.path).read_text(encoding="utf-8"))
    whole_event = saved["war_events"][0]
    assert whole_event["key"] == "base_lost", whole_event
    damaged = [None, 5, "text", {}, [], [None, 7, "x", {"key": "jet_lost"}, {**whole_event, "key": "unknown"}, {**whole_event, "day": "3"}, {**whole_event, "ref": None}]]
    for notebook in damaged:
        if notebook is None:
            saved.pop("war_events")
        else:
            saved["war_events"] = notebook
        path = Path(s.path).with_name("war_notebook.sqe")
        path.write_text(json.dumps(saved), encoding="utf-8")
        broken = mk()
        broken.open(path)
        assert _war_events(broken.state) == [("base_lost", None, place, None, 0, None)], (notebook, _war_events(broken.state))
    odd = war_facts.clean([{**whole_event, "place": 5, "slot": "two", "result": "boom"}])
    assert (odd[0]["place"], odd[0]["slot"], odd[0]["result"]) == (None, 0, None), "a wrong value inside an event is left out"
    assert war_facts.clean([{**whole_event, "day": whole_event["day"] + 1}]) == [], "a day that does not belong to its turn is no event"

    # a wingman who did not eject: a lost jet, with his place in the flight
    s, place, field_id = _quiet_day_three()
    callsign = _fly_with(s, dead=[2], ejected=[])
    events = _war_events(s.state)
    assert ("jet_lost", 3, callsign, 2, callsign) in [(e[0], e[1], e[3], e[4], e[5]) for e in events] and len(events) == 2, events

    # landed on an enemy field: no fact, also when he ejected there
    for ejected in ([], [2]):
        landed_away, place_away, _field_id = _quiet_day_three()
        _fly_with(landed_away, dead=[], ejected=ejected, landings={2: 1})
        assert _war_events(landed_away.state) == [("base_lost", 3, place_away, None, 0, None)], (ejected, _war_events(landed_away.state))

    # four days later the jet is old news, the field is still lost; back in our hands it is no longer lost
    state = s.state
    state.turn += 4 * campaign_clock.DAY_MIN // campaign_clock.TURN_MIN
    state.day = campaign_clock.day_of(state.turn)
    assert [event[0] for event in _war_events(state)] == ["base_lost"], _war_events(state)
    for zone, fallen_id in state.ground["fall"].items():
        if fallen_id == field_id:
            state.ground["red"][int(zone)] = 0.0
            state.ground["blue"][int(zone)] = 60.0
    ground.check_falls(state)
    assert [event[:3] for event in _war_events(state)] == [("base_back", state.day, place)], _war_events(state)
    for key, wanted in (("base_lost", []), ("base_back", ["base_back"])):
        war_facts.field_changed(state, key, field_id)             # lost and back again in one turn: only the last change counts (the state here says: ours)
        assert [event[0] for event in _war_events(state)] == wanted, (key, _war_events(state))

    # a cut runway of ours, then open again; the enemy's runways are not told
    enemy_field = state.ground["rbases"][0]["id"]
    state.ground["craters"] = {"batumi": {"turn": state.turn, "until": state.turn + 6, "hits": 3, "side": "blue"},
                               enemy_field: {"turn": state.turn, "until": state.turn + 6, "hits": 3, "side": "red"}}
    assert [event[0] for event in _war_events(state) if event[2] == "Batumi"] == ["runway_shut"], _war_events(state)
    state.turn += 6
    state.day = campaign_clock.day_of(state.turn)
    runway_events = [event[0] for event in _war_events(state) if event[0].startswith("runway_")]
    assert runway_events == ["runway_open"], runway_events

    # a busy turn: the newest few of a kind, never more than 12; what holds now and what the player's own mission did stay in
    war_facts.record(state, "strike_done", "own", place="Batumi", who="Test 4", result="missed", slot=1, group="Test 4")
    for number in range(40):
        war_facts.record(state, "sortie_other_won", f"x{number}", place="Batumi", who="Test 1")
        war_facts.record(state, "jet_lost", f"y{number}", who="Test 2")
        war_facts.record(state, "tanker_lost", f"z{number}", who="Test 3")
    busy = war_facts.block(state)
    _check_war_block(busy)
    keys = [fact["key"] for fact in busy["facts"]]
    assert len(keys) == 12 and "next_objective" in keys and "base_back" in keys and "strike_done" in keys and keys.count("jet_lost") <= 3, keys
    _check_flown_strike()
    _check_unseen_raid()
    _check_rescues()
    print("[war facts] day-3 save: the lost field and the rescued man; lost jet; every ejected man once, never the player or an enemy; old and damaged notebooks; facts leave when they are no longer true; at most 12; own strike destroyed, missed or not flown")


COMPANION_SCRIPT = """import sys, time
time.sleep(float(sys.argv[1]))
with open(sys.argv[2], "a", encoding="utf-8") as file:
    file.write("|".join(sys.argv[3:]) + chr(10))
sys.exit(int(sys.argv[1] == "0.01"))
"""


def _wait_for_lines(path, count):
    """The lines of a file another process writes, once there are `count` of them (or after 30 seconds)."""
    import time
    deadline = time.time() + 30
    lines = []
    while time.time() < deadline and len(lines) < count:
        time.sleep(0.05)
        if path.is_file():
            lines = path.read_text(encoding="utf-8").splitlines()
    return lines


def check_companion_program():
    """The program of the user's own: started once for a new campaign and once for accepted results, with the event and the save's path, and for nothing else. A missing or failing
    one gives one line in the log and the campaign goes on. It lives on when SQE closes."""
    import subprocess
    import time
    from sqe import companion_program
    folder = TMP / "companion & 100% saves"                     # signs a shell would read as commands
    folder.mkdir()
    script = folder / "my script.py"
    script.write_text(COMPANION_SCRIPT, encoding="utf-8")
    heard = folder / "heard.txt"
    settings = AppSettings(dcs_saves=str(folder), persist=False, companion_program=sys.executable, companion_arguments=f'"{script}" 0 "{heard}" "own one"')
    log = settings.sqe_dir / companion_program.LOG_NAME
    assert companion_program.split_arguments('a "b c" --x="d e" "" C:\\f\\') == ["a", "b c", "--x=d e", "", "C:\\f\\"], "arguments and quotes"

    s = Session(settings)
    s.new("Companion & test", "F-16C", 2, seed=7)
    created = f"own one|campaign-created|{s.path}"
    assert _wait_for_lines(heard, 1) == [created], heard.read_text(encoding="utf-8")
    s.skip_turn()
    package = first_flyable(s)
    s.fly(package.number, s.flyable(package)[0].id)
    s.abort()
    package = first_flyable(s)
    s.fly(package.number, s.flyable(package)[0].id)
    again = Session(settings)
    again.open(s.path)
    status, _got = fake_debrief(again)
    assert status == "ok", status
    status, got, _tally = again.load_manual(settings.state_file)          # Manually Submit goes the same way
    assert status == "ok", status
    before = again.state.pilot.get("sorties", 0) if again.state.pilot else 0
    again.apply(got)
    accepted = f"own one|results-accepted|{again.path}"
    _wait_for_lines(heard, 2)
    time.sleep(0.5)                                             # a start too many would show now
    assert heard.read_text(encoding="utf-8").splitlines() == [created, accepted], "skip, build, abort, open and save start nothing"
    assert not log.exists(), log.read_text(encoding="utf-8")

    # nothing set: nothing starts. Missing, no program at all, a batch file, an error at the end: one line each, and no exception
    settings.companion_program = ""
    companion_program.start(settings, companion_program.CAMPAIGN_CREATED, s.path)
    assert not log.exists(), "no program, no log"
    batch = folder / "tool.bat"
    batch.write_text("exit 1", encoding="utf-8")
    no_program = folder / "text.exe"
    no_program.write_text("no program", encoding="utf-8")
    for number, program in enumerate((folder / "missing.exe", folder, batch, no_program), start=1):
        settings.companion_program = str(program)
        companion_program.start(settings, companion_program.CAMPAIGN_CREATED, s.path)
        assert len(log.read_text(encoding="utf-8").splitlines()) == number, (program, log.read_text(encoding="utf-8"))
    settings.companion_program = sys.executable
    settings.companion_arguments = f'"{script}" 0.01 "{heard}"'
    s.new("Companion & test", "F-16C", 2, seed=7)
    lines = _wait_for_lines(log, 5)
    assert len(lines) == 5 and "ended with code 1" in lines[4], lines
    assert s.path.is_file() and again.state.pilot["sorties"] == before + 1, "the campaign went on"

    # SQE is gone at once, the program still does its work
    late = folder / "late.txt"
    code = ("import os, sys; from sqe import companion_program as c; from sqe.settings import AppSettings; "
            "c.start(AppSettings(dcs_saves=sys.argv[1], persist=False, companion_program=sys.executable, companion_arguments=sys.argv[2]), c.RESULTS_ACCEPTED, sys.argv[3]); os._exit(0)")
    subprocess.run([sys.executable, "-c", code, str(folder), f'"{script}" 1 "{late}"', str(s.path)], cwd=Path(__file__).resolve().parents[1], check=True, timeout=60)
    assert not late.exists(), "SQE did not wait"
    assert _wait_for_lines(late, 1) == [f"results-accepted|{s.path}"], "the program outlives SQE"
    print("[companion program] a new campaign and accepted results start it once each; skip, build, abort and open do not; missing, broken and failing ones: one log line; it outlives SQE")


# A stand-in companion app: it writes down its arguments, and a state file that names them.
STAND_IN_APP = """import json, sys, time
from datetime import datetime, timezone
from pathlib import Path
folder = Path(__file__ if "__file__" in globals() else sys.argv[0]).resolve().parent
with open(HEARD, "a", encoding="utf-8") as file:
    file.write("|".join(sys.argv[1:]) + chr(10))
for turn in range(TURNS):
    beat = datetime.now(timezone.utc).isoformat()
    Path(STATE).write_text(json.dumps({"app": "Stand In", "state": "on_air", "reason": "", "beat": beat}), encoding="utf-8")
    time.sleep(0.1)
"""


def _make_stand_in(program, heard, state, turns):
    """A real .exe from a script: pip's own launcher, a line that names this Python, and the script in a zip behind it."""
    import io
    import pip
    launcher = Path(pip.__file__).parent / "_vendor" / "distlib" / "t64.exe"
    script = f"HEARD = {str(heard)!r}\nSTATE = {str(state)!r}\nTURNS = {turns}\n" + STAND_IN_APP
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("__main__.py", script)
    first_line = f'#!"{sys.executable}"\r\n'.encode("utf-8")
    program.write_bytes(launcher.read_bytes() + first_line + archive.getvalue())


def check_companion_app():
    """A registered companion app: one switch and one sidebar line; started once, hidden; a click without --hidden; damaged files never raise. Nothing registered: nothing to see."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import time
    from datetime import datetime, timedelta, timezone
    from PySide6.QtCore import Qt, QPoint
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QMessageBox, QWidget
    app = QApplication.instance() or QApplication([])
    from sqe import companion_app, companion_program
    from sqe.gui import theme
    from sqe.gui.app import MainWindow
    from sqe.gui.companion_line import CompanionLine
    from sqe.gui.dialogs import SettingsDialog
    from sqe.settings import config_dir
    QMessageBox.information = staticmethod(lambda *a, **k: None)         # a message box would wait for a click
    QMessageBox.warning = staticmethod(lambda *a, **k: None)
    app.setStyleSheet(theme.QSS)
    assert TMP in config_dir().parents, "the test's own APPDATA"
    registration_file = config_dir() / companion_app.REGISTRATION_NAME
    state_file = config_dir() / companion_app.STATE_NAME
    registration_file.unlink(missing_ok=True)
    state_file.unlink(missing_ok=True)

    session = fresh_session(2, 3)
    settings = session.settings
    log = settings.sqe_dir / companion_program.LOG_NAME
    log.unlink(missing_ok=True)

    def log_lines():
        if not log.exists():
            return []
        return log.read_text(encoding="utf-8").splitlines()

    def shown(window_or_dialog):
        """Every text a user could see in a window or dialog, on any of its pages."""
        texts = []
        for widget in window_or_dialog.findChildren(QWidget):
            if isinstance(widget, (QLabel, QCheckBox)) and not widget.isHidden():
                parent = widget.parentWidget()
                is_shown = True
                while parent is not None and parent is not window_or_dialog:
                    if parent is getattr(window_or_dialog, "companion_box", None) and parent.isHidden():
                        is_shown = False
                    parent = parent.parentWidget()
                if is_shown:
                    texts.append(widget.text())
        return texts

    def companion_texts(window_or_dialog):
        found = []
        for text in shown(window_or_dialog):
            if "with SQE" in text or "Program to Start" in text or "companion program" in text or "Companion" in text:
                found.append(text)
        return found

    # nothing registered
    window = MainWindow(session)
    dialog = SettingsDialog(settings)
    assert window.companion_line is None and window.companion_timer is None and not window.findChildren(CompanionLine)
    assert dialog.companion_switch is None and dialog.companion_box.isHidden()
    assert companion_texts(dialog) == [] and companion_texts(window) == [], (companion_texts(dialog), companion_texts(window))
    window.start_companion()
    assert log_lines() == []
    # the user's own program set in the settings file: its two lines show, and no switch
    settings.companion_arguments = "--x"
    dialog = SettingsDialog(settings)
    assert not dialog.companion_box.isHidden() and dialog.companion_switch is None
    settings.companion_arguments = ""

    folder = TMP / "stand in & co"                              # a space and a sign a shell would read
    folder.mkdir()
    program = folder / "my app.exe"
    heard = folder / "heard.txt"
    _make_stand_in(program, heard, state_file, 100)

    def register(content):
        registration_file.write_text(content, encoding="utf-8")

    # registrations that count as none: one line each, however often they are read
    batch = folder / "tool.bat"
    batch.write_text("exit 1", encoding="utf-8")
    bad = ["", "{\"app\": ", "[1]", "[" * 5000, "x" * 100000, json.dumps({"app": "A"}), json.dumps({"program": 7}), json.dumps({"program": "my app.exe"}),
           json.dumps({"program": str(batch)}), json.dumps({"program": str(folder / "missing.exe")})]
    for content in bad:
        register(content)
        companion_app._logged.clear()
        before = len(log_lines())
        assert companion_app.read_registration(settings) is None, content[:40]
        assert companion_app.read_registration(settings) is None
        assert len(log_lines()) == before + 1, (content[:40], log_lines())
    registration_file.write_bytes(b"\xef\xbb\xbf" + json.dumps({"app": "  A very long name\nof an app indeed ", "program": str(program)}).encode("utf-8"))
    assert companion_app.read_registration(settings).name == "A very long name of an a"
    register(json.dumps({"program": str(program)}))
    assert companion_app.read_registration(settings).name == "Companion"

    # the state file
    now = datetime.now(timezone.utc)

    def state_of(content):
        state_file.write_bytes(content)
        return companion_app.read_state(now)

    def beat(**values):
        content = {"app": "Stand In", "state": "fault", "reason": "No microphone", "beat": now.strftime("%Y-%m-%dT%H:%M:%S.000Z")}
        content.update(values)
        return json.dumps(content).encode("utf-8")

    assert companion_app.read_state(now).state == companion_app.NOT_RUNNING, "no file"
    good = state_of(beat())
    assert (good.name, good.state, good.reason) == ("Stand In", "fault", "No microphone"), good
    old = (now - timedelta(seconds=11)).isoformat()
    doubtful = [b"", beat()[:30], b"\xff\xfe\x00", b"null", b"[" * 5000, b"1" * 6000, b"x" * 2000000, beat(beat=old), beat(beat=7), beat(beat="soon"), beat(beat="0001-01-01T00:00:00+14:00"),
                beat(state="dancing"), beat(state=["on_air"]), beat(state=None)]
    for content in doubtful:
        assert state_of(content).state == companion_app.NOT_RUNNING, content[:60]
    odd = state_of(beat(app=5, reason={"a": 1}))
    assert (odd.name, odd.state, odd.reason) == ("", "fault", ""), odd
    state_file.unlink()
    state_file.mkdir()
    assert companion_app.read_state(now).state == companion_app.NOT_RUNNING, "a folder in the file's place"
    state_file.rmdir()

    # registered, switch off: the line and the switch are there, nothing starts
    register(json.dumps({"app": "Stand In", "program": str(program)}))
    settings.companion_app_start = False
    window.read_companion()
    window.start_companion()
    time.sleep(1.0)
    assert not heard.exists(), "the switch is off"
    assert window.companion_line.text.text() == "Stand In: not running" and window.companion_timer.isActive()
    dialog = SettingsDialog(settings)
    assert dialog.companion_switch.text() == "Start Stand In with SQE" and not dialog.companion_switch.isChecked() and dialog.companion_box.isHidden()
    dialog.companion_switch.setChecked(True)
    dialog._save()
    assert settings.companion_app_start is True
    window.close()

    # switch on: started once, hidden, with SQE's process number; the line follows the state file; a click starts it without --hidden
    window = MainWindow(session)
    window.show()
    window.start_companion()
    window.start_companion()
    hidden = f"--hidden|--sqe|{os.getpid()}"
    assert _wait_for_lines(heard, 1) == [hidden], heard.read_text(encoding="utf-8")
    deadline = time.time() + 20
    while time.time() < deadline and window.companion_line.text.text() != "Stand In: on the air":
        app.processEvents()
        time.sleep(0.05)
    assert window.companion_line.text.text() == "Stand In: on the air", window.companion_line.text.text()
    QTest.mouseClick(window.companion_line, Qt.LeftButton, Qt.NoModifier, QPoint(20, 10))
    assert _wait_for_lines(heard, 2) == [hidden, f"--sqe|{os.getpid()}"], heard.read_text(encoding="utf-8")
    before = len(log_lines())

    # the smallest window holds the line and the crew stories card, and the Auto-Skip box keeps its height; without them the page buttons are as before
    from sqe import crew_writing
    from sqe.gui.app import WIN_MIN
    stories_file = config_dir() / crew_writing.FILE_NAME
    stories_file.write_text(json.dumps({"format": 1, "state": "writing", "what": "Stories", "now": "Two", "done": 1, "total": 4, "seconds_left": 60, "beat": time.time()}), encoding="utf-8")
    window._look_at_crew_writing()
    window.resize(*WIN_MIN)
    app.processEvents()
    auto_box = window.p_miss.auto_box
    assert window.crew_card.isVisible() and auto_box.height() >= auto_box.minimumSizeHint().height(), (auto_box.height(), auto_box.minimumSizeHint().height())
    low = window.nav_overview.height()
    stories_file.unlink()

    # a program that cannot start: one line, no exception, "not running"
    broken = folder / "broken.exe"
    broken.write_text("no program", encoding="utf-8")
    companion_app.start(settings, companion_app.Registration("B", str(broken)), True)
    companion_app.start(settings, companion_app.Registration("B", str(folder / "gone.exe")), True)
    assert len(log_lines()) == before + 2, log_lines()
    registration_file.unlink()
    window.read_companion()
    assert window.companion_line is None and window.companion_timer is None
    window._look_at_crew_writing()
    app.processEvents()
    assert window.nav_overview.height() > low, (window.nav_overview.height(), low)
    window.close()

    # SQE is gone at once, the app still does its work
    late_heard = folder / "late.txt"
    late_state = folder / "late_state.json"
    late_program = folder / "late app.exe"
    _make_stand_in(late_program, late_heard, late_state, 20)
    code = ("import os, sys; from sqe import companion_app as c; from sqe.settings import AppSettings; "
            "c.start(AppSettings(dcs_saves=sys.argv[1], persist=False), c.Registration('L', sys.argv[2]), True); os._exit(0)")
    import subprocess
    subprocess.run([sys.executable, "-c", code, str(folder), str(late_program)], cwd=Path(__file__).resolve().parents[1], check=True, timeout=60)
    assert len(_wait_for_lines(late_heard, 1)) == 1
    first = None
    deadline = time.time() + 20
    while time.time() < deadline and (first is None or late_state.read_text(encoding="utf-8") in ("", first)):
        time.sleep(0.05)
        if first is None and late_state.is_file():
            first = late_state.read_text(encoding="utf-8") or None
    assert first is not None and time.time() < deadline, "the app outlives SQE"
    time.sleep(2.5)                                             # the stand-ins end by themselves
    state_file.unlink(missing_ok=True)
    print("[companion app] nothing registered: nothing to see; registered: one switch, one line; started once and hidden, a click shows it; damaged files read as absent; it outlives SQE")


# Everything `sqe.companion_facts` may tell. A new key is a decision: only what our own people may know, nothing of the plan, the enemy, raids, posture or odds.
COMPANION_KEYS = {"": ["version", "campaign", "sorties", "built_at", "map", "start_date", "date", "hour", "day", "bases", "home", "last_result", "war"],
                  "bases": ["name", "kind"], "home": ["name", "kind", "town"], "last_result": ["day", "date", "hour", "player", "flight_min", "kills"],
                  "war": ["campaign", "theatre", "level", "day", "turn", "status", "front", "facts"], "war.front": ["word", "sector"],
                  "war.facts": ["id", "key", "day", "place", "who", "result", "slot", "group"]}


def _keys_of(value, name, found):
    """Every dict inside `value`: its place ("war.facts") and its keys go into `found`."""
    if isinstance(value, dict):
        found.append((name, list(value)))
        for key, inner in value.items():
            _keys_of(inner, f"{name}.{key}".strip("."), found)
    elif isinstance(value, list):
        for inner in value:
            _keys_of(inner, name, found)


def _companion_facts(path):
    """Run the module as a companion program does. -> its JSON. The save and the folder around it must stay as they are."""
    result = _run_companion_facts(path)
    assert result.returncode == 0 and result.stderr == b"", (result.returncode, result.stderr)
    facts = json.loads(result.stdout)
    found = []
    _keys_of(facts, "", found)
    for name, keys in found:
        assert keys == COMPANION_KEYS[name], (name, keys)
    for fact in facts["war"]["facts"]:
        assert fact["key"] in WAR_KEYS - {"next_objective"}, fact
    return facts


def _run_companion_facts(path):
    import subprocess
    folder = Path(path).parent
    before = {}
    for file in folder.rglob("*"):
        if file.is_file():
            before[file] = (file.read_bytes(), file.stat().st_mtime_ns)
    result = subprocess.run([sys.executable, "-m", "sqe.companion_facts", str(path)], cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=120)
    after = {}
    for file in folder.rglob("*"):
        if file.is_file():
            after[file] = (file.read_bytes(), file.stat().st_mtime_ns)
    assert after == before, "a reader changes nothing"
    return result


def check_companion_facts():
    """`python -m sqe.companion_facts`: a new campaign, a built and aborted sortie, accepted results, an old save; the keys are the listed ones; refused saves give an exit
    code and one line; the save keeps every byte; no window library is loaded."""
    import subprocess
    from sqe import companion_facts, theatres
    s = fresh_session(2, 11, "FA-18C", "syria")
    fresh = _companion_facts(s.path)
    assert (fresh["campaign"], fresh["sorties"], fresh["built_at"], fresh["last_result"]) == (s.state.campaign_id, 0, "", None), fresh
    assert (fresh["map"], fresh["day"], fresh["hour"], fresh["date"]) == ("Syria", s.state.day, clock_hour(s), str(s.state.campaign_date())), fresh
    assert fresh["home"]["name"] in [base["name"] for base in fresh["bases"]], fresh

    package = first_flyable(s)
    before = _companion_facts(s.path)
    s.fly(package.number, s.flyable(package)[0].id)
    built = _companion_facts(s.path)
    assert f'"built_at": {built["built_at"]},' in Path(s.path).read_text(encoding="utf-8"), "the digits of the save"
    assert {**built, "built_at": ""} == before, "a built sortie shows only that it waits"
    s.abort()
    assert _companion_facts(s.path) == before, "after an abort all is as it was"

    s.fly(package.number, s.flyable(package)[0].id)
    flown = (s.state.day, str(s.state.campaign_date()), clock_hour(s))
    _status, got = fake_debrief(s)
    s.apply(got)
    accepted = _companion_facts(s.path)
    last = accepted["last_result"]
    assert (accepted["sorties"], accepted["built_at"]) == (1, ""), accepted
    assert (last["day"], last["date"], last["hour"]) == flown and (last["player"], last["flight_min"], last["kills"]) == ("recovered", 33, 3), last

    # a lost field and a sunk ship are no longer ours, a taken field is; no word for a dead man
    state = s.state
    fallen_id = next(base.id for base in state.bases.values() if base.kind.value == "AIRFIELD")
    fallen_name = companion_facts.war_facts.place_of(state, fallen_id)
    taken = state.ground["rbases"][0]
    state.ground["fallen"].append(fallen_id)
    state.ground["taken"].append(taken["id"])
    state.fleet["sunk_day"] = state.day
    state.history[-1]["player"] = "lost"
    changed = companion_facts.facts_of(state)
    names = [base["name"] for base in changed["bases"]]
    assert fallen_name not in names and taken["name"] in names and "carrier" not in [base["kind"] for base in changed["bases"]], names
    assert changed["last_result"]["player"] == "ejected", changed["last_result"]
    # the campaign soon makes the taken field a base of ours: still one entry, by the name the war facts use, also when we fly from there
    from sqe import ground
    ground.taken_field_start(state, taken["id"])
    base_id = state.ground["taken_fields"][taken["id"]]["base"]
    assert base_id in state.bases, "the taken field is a base now"
    assert sorted(base["name"] for base in companion_facts.facts_of(state)["bases"]) == sorted(names), "a taken field is listed once"
    squadron = state.squadrons[state.player.squadron_id]
    old_base_id = squadron.base_id
    squadron.base_id = base_id
    assert companion_facts.facts_of(state)["home"]["name"] == companion_facts.war_facts.place_of(state, taken["id"]), "one name for home and base"
    squadron.base_id = old_base_id

    # saves of other versions, and broken ones
    saved = json.loads(Path(s.path).read_text(encoding="utf-8"))
    path = Path(s.path).with_name("companion_other.sqe")
    old = dict(saved)
    for key in ("war_events", "fleet", "blue_sams", "supercarrier", "link16"):
        old.pop(key)
    path.write_text(json.dumps(old), encoding="utf-8")
    assert _companion_facts(path)["sorties"] == 1, "an older save that still opens"
    refused = [json.dumps({**saved, "format": 6, "compat": 1}), json.dumps({**saved, "format": 99}), json.dumps({**saved, "status": "?"}), json.dumps({**saved, "theatre": "nowhere"}),
               json.dumps(saved)[:5000], "", "[]"]
    for text in refused:
        path.write_text(text, encoding="utf-8")
        result = _run_companion_facts(path)
        assert result.returncode == 1 and result.stdout == b"" and len(result.stderr.splitlines()) == 1, (text[:60], result)
    path.unlink()
    result = _run_companion_facts(path)
    assert result.returncode == 1 and len(result.stderr.splitlines()) == 1, "a missing save"
    code = "import sys; from sqe import companion_facts; code = companion_facts.main([sys.argv[1]]); sys.exit(code or any(name.startswith('PySide') for name in sys.modules))"
    subprocess.run([sys.executable, "-c", code, str(s.path)], cwd=Path(__file__).resolve().parents[1], check=True, capture_output=True, timeout=120)
    theatres.use("caucasus")                                    # the checks after this one expect it
    print(f"[companion facts] new, built, aborted, accepted and older save read, {len(refused) + 1} bad ones refused with one line; only the listed keys; the save untouched; no window library")


def clock_hour(s):
    from sqe import clock as campaign_clock
    return campaign_clock.hour(s.state.turn)


def check_radio_facts():
    """RADIOFACTS: `SQE/radio.json` is in every person's mission, parses, names known stations and requests, uses the jet's own presets, and every line can be spoken.
    Structure only: no wording and no value that may be tuned."""
    files = lines = 0
    for ac, _s, _p, miz in builds():
        if not miz:
            continue
        z, M = _mission(miz)
        assert z.namelist().count("SQE/radio.json") == 1, (ac, "radio.json missing or twice")
        facts = json.loads(z.read("SQE/radio.json").decode("utf-8"))
        assert facts["version"] == 1, (ac, facts["version"])
        assert facts["stations"], (ac, "no stations")
        presets = _player_presets(M)
        spoken = list(facts["sortie"]) + list(facts.get("last_turn", ["No record."]))
        for station in facts["stations"]:
            assert station["kind"] in RADIO_REQUESTS, (ac, station["kind"])
            if presets:
                assert round(station["mhz"], 3) in presets, (ac, station["call_sign"], station["mhz"], "is no preset of the jet")
            for request, said in station["facts"].items():
                assert request in RADIO_REQUESTS[station["kind"]], (ac, station["kind"], request)
                assert said, (ac, station["kind"], request, "has no lines")
                spoken += said
        for line in spoken:
            assert line.strip() and line.endswith("."), (ac, line)
            for unspeakable in (" nm", " ft", " kt", "~"):
                assert unspeakable not in line, (ac, line)
        _check_war_block(facts["war"])
        files += 1
        lines += len(spoken)
    print(f"[radio facts] {files} missions, {lines} lines: known stations and requests, the jet's presets, every line can be spoken")


def _lock_problems(M, label):
    """DESIGN_NOTES section 8: the Mission Editor refuses a route that breaks a lock rule. A: no run of speed-locked points between two time-locked ones, the
    second time-locked point INCLUDED (the Editor counts it: "(2-2) ... surrounded by 1 and 2"). B: every point after the last time-locked one is time- or
    speed-locked. C (player group only): a point with both free needs a time-locked point on each side. Returns [message] and the group count."""
    bad, n = [], 0
    for g, player in _air_groups(M):
        pts = ((g.get("route") or {}).get("points")) or {}
        seq = [pts[k] for k in sorted(pts)]
        names = [str(p.get("name", "")) for p in seq]
        L = [i for i, p in enumerate(seq) if p.get("ETA_locked")]
        for a, b in zip(L, L[1:]):
            mid = seq[a + 1:b + 1]                               # the second locked-time point is part of the run
            if mid and all(p.get("speed_locked") for p in mid):
                bad.append(f"{label} {g['name']}: A, locked speeds between locked times, points {a + 1}-{b + 1} of {names}")
        for i in range(L[-1] + 1 if L else 1, len(seq)):
            if not seq[i].get("ETA_locked") and not seq[i].get("speed_locked"):
                bad.append(f"{label} {g['name']}: B, free speed and time after the last locked time, point {i + 1} of {names}")
        if player:
            for i, p in enumerate(seq):
                if not p.get("ETA_locked") and not p.get("speed_locked"):
                    if not (any(j < i for j in L) and any(j > i for j in L)):
                        bad.append(f"{label} {g['name']}: C, free speed and time, not between locked times, point {i + 1} of {names}")
        n += 1
    return bad, n


# ---- time order (TIMEORDER, XO 2026-12-12: "Yes, order only") ----------------------------------------------------------------------------------------------------
# A second exception to "structure, never values", like SMOKETGT: the ORDER of times, never their values. TOTPUSH (v0.41.850): the briefing's package table showed
# CAP flights on station before their push in about 1 of 7 rows, and an AI sweep was timed to the wrong point; nothing caught either.
# The .miz carries times only for the person's own route (AI points have ETA 0), so the AI routes and kneeboard page 4 are read from the build itself:
# `_order_spy` records, without changing anything, each flight's final route (`_attach_waypoints`) and page 4's lines (`_other_packages`).
ORDER_ROUNDING_S = 2.0          # clock texts are whole seconds and route times floats: a difference this small is rounding, not a fault
ORDER_NAMES = ("MSHL", "PUSH", "IP", "TGT", "EGR")      # where two of these are on one route, they come in this order
_order_seen = {"routes": [], "page3": []}
_order_spy_on = False


def _order_spy():
    """Install, once per process, the read-only recorders on the mission builder (see the TIMEORDER note above)."""
    global _order_spy_on
    if _order_spy_on:
        return
    from sqe import mission_builder
    builder_class = mission_builder.MissionBuilder
    original_attach = builder_class._attach_waypoints
    original_others = builder_class._other_packages
    original_build = builder_class.build

    def build_and_reset(self, *args, **kwargs):
        # Session.fly can build up to three times (S139a budget): keep only the last build's records
        _order_seen["routes"] = []
        _order_seen["page3"] = []
        return original_build(self, *args, **kwargs)

    def attach_and_record(self, package, f, g, wps, *rest):
        points = []
        for w in wps:
            points.append((str(w.name), str(w.action), float(w.eta_s), float(w.x), float(w.y)))
        _order_seen["routes"].append((f.callsign, points))
        return original_attach(self, package, f, g, wps, *rest)

    def others_and_record(self, merged):
        lines = original_others(self, merged)
        _order_seen["page3"] = list(lines)
        return lines

    builder_class.build = build_and_reset
    builder_class._attach_waypoints = attach_and_record
    builder_class._other_packages = others_and_record
    _order_spy_on = True


def _clock_s(text):
    """'hh:mm:ss' -> seconds after midnight, or None for '-' and anything else."""
    parts = str(text).strip().split(":")
    if len(parts) != 3:
        return None
    for part in parts:
        if not part.isdigit():
            return None
    return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])


def _tot_before_push(push_text, tot_text):
    """True when a TOT clock text is before its push clock text (a mission can run past midnight: a TOT half a day 'before' is the next day)."""
    push_s = _clock_s(push_text)
    tot_s = _clock_s(tot_text)
    if push_s is None or tot_s is None:
        return False
    gap = tot_s - push_s
    if gap < -12 * 3600:
        gap += 24 * 3600
    return gap < -ORDER_ROUNDING_S


def _table_rows(z):
    """[(row text, push text, TOT text, EGR text)] of the briefing's package table, read from the .miz's own text (EGR is None on a row without one)."""
    rows = []
    for member in z.namelist():
        if not member.startswith("l10n/") or not member.endswith("dictionary"):
            continue
        for line in z.read(member).decode("utf-8", "replace").splitlines():
            words = line.replace("\\", " ").split()
            if "push" not in words or "TOT" not in words:
                continue
            push_at = words.index("push")
            tot_at = words.index("TOT")
            egr_text = None
            if "EGR" in words and words.index("EGR") + 1 < len(words):
                egr_text = words[words.index("EGR") + 1]
            if push_at + 1 < len(words) and tot_at + 1 < len(words):
                rows.append((" ".join(words[:2]), words[push_at + 1], words[tot_at + 1], egr_text))
    return rows


def _order_problems(z, routes, page3, label):
    """The time-order rules on one built mission. R: a flight's route times never go backwards. N: MSHL <= PUSH <= IP <= TGT <= EGR and CAP1 <= CAP2 where both
    are on one route. T: every package-table row with a push has its TOT at or after it. E: its EGR at or after its TOT. P: the same for kneeboard page 4's lines. -> ([message], routes checked)."""
    bad = []
    for callsign, points in routes:
        for i in range(1, len(points)):
            # Not a fault: a flight still orbiting its hold or station at 0:00 is spawned ON that point (routes.in_progress), which keeps the time it got there,
            # before the mission began
            previous = points[i - 1]
            if previous[0] == "SPAWN" and abs(points[i][3] - previous[3]) < 1.0 and abs(points[i][4] - previous[4]) < 1.0:
                continue
            if points[i][2] < points[i - 1][2] - ORDER_ROUNDING_S:
                bad.append(f"{label} {callsign}: R, {points[i][0] or points[i][1]} at {points[i][2]:.0f} s after {points[i - 1][0] or points[i - 1][1]} at {points[i - 1][2]:.0f} s")
        first_eta = {}
        for name, action, eta, _x, _y in points:
            key = name
            if action == "HOLD":
                key = "MSHL"
            if key not in first_eta:
                first_eta[key] = eta
        ordered = []
        for name in ORDER_NAMES:
            if name in first_eta:
                ordered.append(name)
        for a, b in zip(ordered, ordered[1:]):
            if first_eta[b] < first_eta[a] - ORDER_ROUNDING_S:
                bad.append(f"{label} {callsign}: N, {b} at {first_eta[b]:.0f} s before {a} at {first_eta[a]:.0f} s")
        if "CAP1" in first_eta and "CAP2" in first_eta and first_eta["CAP2"] < first_eta["CAP1"] - ORDER_ROUNDING_S:
            bad.append(f"{label} {callsign}: N, CAP2 before CAP1")
    for row, push_text, tot_text, egr_text in _table_rows(z):
        if _tot_before_push(push_text, tot_text):
            bad.append(f"{label} {row}: T, package table TOT {tot_text} before push {push_text}")
        # FLIGHTEGR: a flight's own egress is never before its own TOT (the same test: an earlier time before a later one)
        if egr_text is not None and _tot_before_push(tot_text, egr_text):
            bad.append(f"{label} {row}: E, package table EGR {egr_text} before TOT {tot_text}")
    for line in page3:
        if _tot_before_push(line.get("push"), line.get("tot")):
            bad.append(f"{label} {line.get('line')}: P, page 4 TOT {line.get('tot')} before push {line.get('push')}")
    return bad, len(routes)


LOCK_CASES = [("F-16C", 3, 7, False), ("F-16C", 3, 7, True), ("F-15C", 3, 3, True), ("FA-18C", 2, 11, False), ("F-14BU", 3, 9, True)]   # (jet, level, seed, SAMs zeroed): open skies brings out strikes, counter-air, escorts and sweeps
LOCK_TURNS = 6                                                # a plan is one turn's tasking: walk a few turns so every kind of package turns up


def lock_builds(cases=None):
    """Lazy, runs once: [(label, miz_bytes)] for one package of every kind the plan offers (objective type and aim), built as the player's own flight and as the
    all-AI test (your flight gets the full AI task set), plus the BARCAP / fleet-defence / sweep packages nobody can fly (the first flight stands in for yours).
    With `cases` (a subset of LOCK_CASES, S124: one case per worker) it builds just those, uncached."""
    global _lock_built
    if cases is not None or _lock_built is None:
        _fixed_ids("lock-sweep")
        _order_spy()
        import random
        keep = _lock_built
        _lock_built = []
        for ac, lv, seed, opened in (LOCK_CASES if cases is None else cases):
            s = fresh_session(lv, seed, ac)
            if opened:
                for a in s.state.assets.values():
                    if a.kind.value == "SAM":
                        a.health = 0.0
                s.plan_day()
            seen = set()
            for _t in range(LOCK_TURNS):
                if s.state.status != "ACTIVE":
                    break
                for p in s.packages():
                    kind = (p.objective.type, p.objective.aim)
                    fly = bool(s.flyable(p))
                    modes = (False, True) if fly else ((True,) if p.flights else ())
                    for ai in modes:
                        if (kind, ai, fly) in seen:
                            continue
                        seen.add((kind, ai, fly))
                        s.ai_test = ai
                        s.state.turn = s._turn_of(p)                  # the builder works from the package's own turn
                        random.seed(f"{ac}:{p.number}:{ai}")
                        _order_seen["routes"] = []
                        _order_seen["page3"] = []
                        try:
                            s.fly(p.number, (s.flyable(p)[0] if fly else p.flights[0]).id)
                            miz = Path(s.state.pending["miz"]).read_bytes()
                        except NoPlayerSlot:                             # a package no flight of which your jet can stand in for: nothing to build
                            continue
                        except Exception as e:                           # any other build that raises is a failure of its own, reported by the check
                            _lock_built.append((f"{ac} L{lv} {p.objective.type.value}/{p.objective.aim} {'all-AI' if ai else 'player'}", e, None))
                            continue
                        # TIMEORDER: the routes and page 4 lines of the build that made this .miz (the spy resets at each build)
                        seen_now = (list(_order_seen["routes"]), list(_order_seen["page3"]))
                        _lock_built.append((f"{ac} L{lv} {p.objective.type.value}/{p.objective.aim} {'all-AI' if ai else 'player'}", miz, seen_now))
                advance(s)
        if cases is not None:                                     # a subset is not cached
            part, _lock_built = _lock_built, keep
            return part
    return _lock_built


_lock_built = None


def lock_part(part):
    """The lock rules on one part of the sweep: part None = the jets' own missions (`builds()`), an int = that LOCK_CASES entry (S124: one part per worker).
    TIMEORDER: the time-order rules (`_order_problems`) on the same builds; the jets' own missions get the package-table rule only (nothing recorded for them).
    -> (lock problems, groups checked, package builds, order problems, routes checked)."""
    bad, n, m = [], 0, 0
    order_bad, routes = [], 0
    if part is None:
        for ac, _s, _p, miz in builds():
            if miz:
                z, M = _mission(miz)
                b, k = _lock_problems(M, ac)
                bad += b; n += k
                ob, _r = _order_problems(z, [], [], ac)
                order_bad += ob
        return bad, n, m, order_bad, routes
    for label, miz, seen_now in lock_builds([LOCK_CASES[part]]):
        assert not isinstance(miz, Exception), (label, "the build raised", repr(miz))
        z, M = _mission(miz)
        b, k = _lock_problems(M, label)
        bad += b; n += k; m += 1
        ob, r = _order_problems(z, seen_now[0], seen_now[1], label)
        order_bad += ob
        routes += r
    return bad, n, m, order_bad, routes


def lock_report(parts):
    """Assert and print for the merged results of `lock_part`."""
    bad = [x for p in parts for x in p[0]]
    n, m = sum(p[1] for p in parts), sum(p[2] for p in parts)
    assert not bad, "; ".join(bad[:12]) + (f"; ... {len(bad) - 12} more" if len(bad) > 12 else "")
    print(f"[locks] rules A, B (and C on the player's groups) on {n} plane and helicopter groups, {m} package builds (one per kind of package, player and all-AI)")
    order_bad = []
    routes = 0
    for p in parts:
        order_bad += p[3]
        routes += p[4]
    assert not order_bad, "time order: " + "; ".join(order_bad[:12]) + (f"; ... {len(order_bad) - 12} more" if len(order_bad) > 12 else "")
    print(f"[order] times run in order (TIMEORDER): {routes} flight routes, every package table and page 4 of the same builds; order only, no values")


def check_waypoint_locks():
    """The lock rules (see `_lock_problems`) on every plane and helicopter group of the five jets' missions and of one mission per kind of package, player and all-AI."""
    lock_report([lock_part(p) for p in [None] + list(range(len(LOCK_CASES)))])


# ---- target placement (SMOKETGT, XO 2026-12-05: "strike missions with stationary targets ... will always be checked per plane that does them") -------------------
# An exception to "structure, never values" (crew-chief-rules section 8): a strike's TGT points must sit on the objects they name in the built .miz. S272: a runway
# strike's TGT sat on the field's garrison and both JDAMs killed it; nothing caught it.
TGT_ON_OBJECT_M = 50.0          # a correctness bound, not a tunable: a TGT point farther than this from the building, radar or truck it names sends the pilot's bombs to empty ground
TARGET_KINDS = ("RUNWAY", "DEPOT", "FUEL", "EWR", "C2", "ARTILLERY", "RAMP")      # the strikes on things that stay put (not CAS columns, not DEAD / SEAD sites)
TARGET_TURNS = 12               # a loop bound: each campaign walks this many turns looking for strikes
# (theatre, level, seed, SAMs zeroed): every player strike jet runs each case it has a squadron for. Found with a probe (2026-12-05) so that every pair the planner can
# give comes up; zeroed SAMs bring out the runway and C2 strikes, Level 2 the EWR strikes, Syria the Hornet's stand-off fuel strike
TARGET_CASES = [("caucasus", 1, 3, False), ("caucasus", 1, 3, True), ("caucasus", 2, 3, False), ("caucasus", 3, 3, True), ("syria", 1, 3, True)]
TARGET_NEVER_KIND = {"RAMP": "counter-air strikes on the ramp are never planned now (the planner makes only Fighter Sweeps; S5 keeps that code on purpose)"}
TARGET_NEVER_HOG = "an A-10 flies STRIKE only on a plain supply strike (aircraft.STRIKE_CONDITIONAL, packages._a10_supply_strike)"
TARGET_NEVER_EWR = "EWR strikes are stand-off only (S60): a jet with no EWR kit (loadouts.EWR_KIT_ORDER) is never given one"


def target_jets():
    """Every player-flyable jet that flies strikes, read from the aircraft table."""
    from sqe.aircraft import AIRCRAFT, Role
    jets = []
    for key, spec in AIRCRAFT.items():
        if spec.player_flyable and Role.STRIKE in spec.roles:
            jets.append(key)
    return jets


def target_never():
    """{(jet, kind): reason} for every pair the planner can never give that jet. Listed, never skipped silently: the check prints them."""
    from sqe.aircraft import STRIKE_CONDITIONAL
    from sqe.loadouts import EWR_KIT_ORDER
    ewr_jets = []
    for jet, _kit in EWR_KIT_ORDER:
        ewr_jets.append(jet)
    never = {}
    for jet in target_jets():
        for kind, reason in TARGET_NEVER_KIND.items():
            never[(jet, kind)] = reason
        if jet in STRIKE_CONDITIONAL:
            for kind in ("RUNWAY", "EWR", "C2", "ARTILLERY"):
                never[(jet, kind)] = TARGET_NEVER_HOG
        elif jet not in ewr_jets:
            never[(jet, "EWR")] = TARGET_NEVER_EWR
    return never


def _target_kind(s, package):
    """The kind of a stationary strike ("RUNWAY", "DEPOT", ...), or None for a package that is not one (CAS, DEAD, a sweep, a fleet job)."""
    from sqe.models import ObjectiveType
    objective = package.objective
    if objective.type == ObjectiveType.COUNTER_AIR:
        if objective.aim == "SWEEP":
            return None
        return "RAMP"
    if objective.type != ObjectiveType.STRIKE:
        return None
    if objective.aim == "RUNWAY":
        return "RUNWAY"
    return s.state.assets[objective.target_id].kind.value


def _player_group(M):
    """The person's own plane group in a built mission (the one with the Player unit), or None."""
    for group, _is_player in _air_groups(M):
        for unit in group["units"].values():
            if unit.get("skill") == "Player":
                return group
    return None


def _is_target_name(name):
    """A target point of the person's route: TGT, the F-14B(U)'s TGTXST / TGTXSTL, or a lettered TGT A, TGT B..."""
    if name in ("TGT", "TGTXST", "TGTXSTL"):
        return True
    return len(name) == 5 and name.startswith("TGT ") and name[4].isupper()


def _target_points(group):
    """[(name, x, y, eta)] of the person's target points. The plain F-14B keeps a three-point route: its target is the ST Navigation Target Point instead."""
    points = []
    route = (group.get("route") or {}).get("points") or {}
    for key in sorted(route):
        point = route[key]
        name = str(point.get("name", ""))
        if _is_target_name(name):
            points.append((name, point["x"], point["y"], point.get("ETA")))
    if points:
        return points, False
    for nav_point in (group.get("NavTargetPoints") or {}).values():
        if nav_point.get("text_comment") == "ST":
            points.append(("ST", nav_point["x"], nav_point["y"], None))
    return points, True


def _site_objects(M, target_id):
    """[(name, dcs type, x, y)] of every static and ground unit the mission placed for this target (unit names `<target id>|...`)."""
    found = []
    prefix = target_id + "|"
    for coalition in M["coalition"].values():
        for country in coalition["country"].values():
            for kind in ("static", "vehicle"):
                for group in ((country.get(kind) or {}).get("group") or {}).values():
                    for unit in group["units"].values():
                        if str(unit.get("name", "")).startswith(prefix):
                            found.append((unit["name"], unit["type"], unit["x"], unit["y"]))
    return found


def _nearest(objects, x, y):
    """(object, metres) of the object nearest (x, y); (None, None) when there are none."""
    import math
    best, best_m = None, None
    for item in objects:
        gap = math.hypot(item[2] - x, item[3] - y)
        if best_m is None or gap < best_m:
            best, best_m = item, gap
    return best, best_m


def _first_type(kind):
    """The DCS type of the first vehicle of a soft site's list: the C2's command truck, the artillery's gun."""
    from sqe.mission_builder import SOFT, _vt
    from sqe.models import AssetKind
    name = SOFT[AssetKind(kind)][0][0]
    return _vt(name).id


def _target_problems(M, s, package, kind, label):
    """Where the person's target points sit against the objects placed in the same .miz. -> [problem]."""
    from sqe import runways, theatres
    from sqe.strike_tasks import SEARCH_RADARS
    target_id = package.objective.target_id
    group = _player_group(M)
    if group is None:
        return [f"{label}: no Player group in the mission"]
    points, plain_f14 = _target_points(group)
    if not points:
        return [f"{label}: the person's route has no TGT point"]
    bad = []
    objects = _site_objects(M, target_id)
    if kind == "RUNWAY":
        field = None
        for row in runways.fields_for_hook(s.state, theatres.terrain()):
            if row["id"] == target_id:
                field = row
        if field is None:
            return [f"{label}: the target field {target_id} has no runway data"]
        for name, x, y, _eta in points:
            on_strip = False
            for heading in field["h"]:
                if runways.inside(x - field["x"], y - field["z"], heading):
                    on_strip = True
            if not on_strip:
                import math
                bad.append(f"{label}: {name} is not on a runway of {target_id} ({math.hypot(x - field['x'], y - field['z']):.0f} m from the field point)")
        return bad
    if kind in ("DEPOT", "FUEL"):
        buildings = []
        for item in objects:
            if "|b" in item[0]:
                buildings.append(item)
        if not buildings:
            return [f"{label}: no building of {target_id} in the mission"]
        taken = {}
        for name, x, y, _eta in points:
            building, gap = _nearest(buildings, x, y)
            if gap > TGT_ON_OBJECT_M:
                bad.append(f"{label}: {name} is {gap:.0f} m from the nearest building of {target_id} ({building[0]})")
            elif building[0] in taken:
                bad.append(f"{label}: {name} and {taken[building[0]]} are on the same building {building[0]}")
            else:
                taken[building[0]] = name
        if len(buildings) >= 2:
            if plain_f14:                                       # its lettered targets are the RIO Targets zones, one per building
                zones = []
                for zone in ((M.get("triggers") or {}).get("zones") or {}).values():
                    if str(zone.get("name", "")).startswith("WaypointZone"):
                        zones.append((zone["name"], "", zone["x"], zone["y"]))
                for building in buildings:
                    zone, gap = _nearest(zones, building[2], building[3])
                    if zone is None or gap > TGT_ON_OBJECT_M:
                        bad.append(f"{label}: no RIO Targets zone on building {building[0]}")
            else:
                if len(points) != len(buildings):
                    bad.append(f"{label}: {len(points)} target points for the {len(buildings)} buildings of {target_id} (one lettered TGT per building)")
                times = set()
                for _name, _x, _y, eta in points:
                    times.add(eta)
                if len(times) > 1:
                    bad.append(f"{label}: the lettered TGT points have different times {sorted(times)} (one TOT)")
        return bad
    if kind == "EWR":
        aims = []
        for item in objects:
            if item[1] in SEARCH_RADARS:
                aims.append(item)
        what = "radar"
    elif kind == "C2":
        aims = []
        for item in objects:
            if item[1] == _first_type("C2"):
                aims.append(item)
        what = "command truck"
    elif kind == "ARTILLERY":
        aims = []
        for item in objects:
            if item[1] == _first_type("ARTILLERY"):
                aims.append(item)
        what = "gun"
    else:
        return [f"{label}: no placement rule for a {kind} strike: write one in tools/smoke_test.py `_target_problems`"]
    if not aims:
        return [f"{label}: no {what} of {target_id} in the mission"]
    for name, x, y, _eta in points:
        item, gap = _nearest(aims, x, y)
        if gap > TGT_ON_OBJECT_M:
            bad.append(f"{label}: {name} is {gap:.0f} m from the nearest {what} of {target_id} ({item[0]})")
    return bad


def target_part(case):
    """One jet in one campaign (S124: one task per worker): walk the turns and build, as the person's own flight, the first strike of every kind and aim the
    planner gives this jet, then measure its target points. -> (problems, [(jet, kind)] built, sorties built). RIO Enhancements is installed in the test's own saves
    folder for these builds (the plain F-14B's lettered targets are its RIO Targets zones, made only with it) and removed after; the Caucasus is put back, as the soak does."""
    from sqe import settings, theatres
    saves = str(TMP / "saves")
    Path(saves).mkdir(parents=True, exist_ok=True)
    _fixed_ids(f"targets:{case}")                            # the campaign ids follow the case itself, not its place in the list or the run (serial or parallel)
    try:
        settings.install_rio(saves)
        return _target_walk(*case)
    finally:
        settings.remove_rio(saves)
        theatres.use("caucasus")


def _target_walk(jet, theatre, level, seed, opened):
    """The body of `target_part`."""
    import random
    from sqe.aircraft import Role
    campaign = f"{jet} {theatre} L{level} s{seed}" + (" SAMs zeroed" if opened else "")
    try:
        s = fresh_session(level, seed, jet, theatre)
    except ValueError:                                          # no squadron of this jet in that theatre: nothing to build here (the coverage rule still counts)
        return [], [], 0
    if opened:
        for asset in s.state.assets.values():
            if asset.kind.value == "SAM":
                asset.health = 0.0
        s.plan_day()
    bad, built, seen, sorties = [], [], set(), 0
    for _turn in range(TARGET_TURNS):
        if s.state.status != "ACTIVE":
            break
        for package in s.packages():
            kind = _target_kind(s, package)
            if kind is None:
                continue
            objective = package.objective
            variant = (kind, objective.aim, bool(objective.after))
            if variant in seen:
                continue
            strike_flight = None
            for flight in s.flyable(package):
                if flight.role == Role.STRIKE and strike_flight is None:
                    strike_flight = flight
            if strike_flight is None:
                continue
            seen.add(variant)
            label = f"{campaign} day {s.state.day} package {package.number} {kind}/{objective.aim or '-'}{' after SEAD' if objective.after else ''} {objective.target_id}"
            s.ai_test = False
            s.state.turn = s._turn_of(package)                  # the builder works from the package's own turn
            random.seed(f"{jet}:{package.number}")
            try:
                s.fly(package.number, strike_flight.id)
                miz = Path(s.state.pending["miz"]).read_bytes()
            except NoPlayerSlot:
                continue
            except Exception as error:                          # a build that raises is a failure of its own
                bad.append(f"{label}: the build raised {error!r}")
                continue
            sorties += 1
            built.append((jet, kind))
            bad += _target_problems(_mission(miz)[1], s, package, kind, label)
        advance(s)
    return bad, built, sorties


def target_cases():
    """Every (jet, theatre, level, seed, SAMs zeroed) task of the check, jets in the aircraft table's order."""
    cases = []
    for jet in target_jets():
        for theatre, level, seed, opened in TARGET_CASES:
            cases.append((jet, theatre, level, seed, opened))
    return cases


def target_report(parts):
    """Assert and print for the merged results of `target_part`: every TGT on its target, and every (jet, kind) the planner can give was built (coverage is pass / fail)."""
    bad, built, sorties = [], set(), 0
    for part_bad, part_built, part_sorties in parts:
        bad += part_bad
        for pair in part_built:
            built.add(pair)
        sorties += part_sorties
    never = target_never()
    jets = target_jets()
    for jet in jets:
        for kind in TARGET_KINDS:
            if (jet, kind) in never:
                if (jet, kind) in built:
                    bad.append(f"{jet} {kind}: listed in target_never ({never[(jet, kind)]}) but the planner gave it: drop it from the list")
            elif (jet, kind) not in built:
                bad.append(f"{jet} {kind}: never built (find a case in TARGET_CASES that brings it up, or list it in target_never with the reason)")
    assert not bad, "; ".join(bad[:12]) + (f"; ... {len(bad) - 12} more" if len(bad) > 12 else "")
    kinds_used = set()
    for _jet, kind in built:
        kinds_used.add(kind)
    print(f"[targets] {len(jets)} jets x {len(kinds_used)} kinds, {sorties} sorties, every TGT on its target (within {TGT_ON_OBJECT_M:.0f} m; runways inside the strip)")
    reasons = {}
    for (jet, kind), reason in never.items():
        reasons.setdefault(reason, []).append(f"{jet} {kind}")
    for reason, pairs in reasons.items():
        print(f"[targets] not given: {', '.join(pairs)}: {reason}")


def check_strike_targets():
    """SMOKETGT: every stationary strike (runway, depot, fuel, EWR, C2, artillery) the planner gives each player strike jet is built as the person's own flight, and
    its TGT points (lettered TGTs, the F-14B(U)'s names, the plain F-14B's ST and RIO Targets zones) sit on the objects of the same .miz."""
    parts = []
    for case in target_cases():
        parts.append(target_part(case))
    target_report(parts)


def check_kneeboard_notes():
    """MAPSECOND: page 1's note on where the target's coordinates are names their page and gives no page number: the pages were moved once and the number stayed."""
    from sqe import kneeboard
    note = kneeboard._tgt_note({}, True)
    assert note and not any(letter.isdigit() for letter in note), f"page 1's target note points to a page by number: {note}"
    print("[kneeboard] the target note names its page without a number")


def check_hook_lua():
    """The real built hook compiles and survives hit / eject / dead events under the stub DCS (tools/hook_lua_sim.py). Catches a local declared after the
    code that reads it ("attempt to index global 'DMGL'"). Needs lupa (dev only)."""
    try:
        import lupa  # noqa: F401
    except ImportError:
        print("[hook] SKIPPED: lupa is not installed")
        LUA_SKIPPED.append(True)
        return
    import hook_lua_sim

    def find(o):
        if isinstance(o, dict):
            if o.get("predicate") == "a_do_script" and "SQE debrief hook" in str(o.get("text", "")):
                return o["text"]
            o = list(o.values())
        for v in (o if isinstance(o, list) else ()):
            r = find(v)
            if r:
                return r
    n = 0
    for ac, _s, _p, miz in builds():
        if not miz:
            continue
        hook = find(_mission(miz)[1]["trigrules"])
        assert hook, (ac, "hook script not found in the mission's triggers")
        assert not hook.startswith("DictKey_"), (ac, "the hook is embedded as a dictionary key, not as code")
        r = hook_lua_sim.run(hook)
        assert not r.startswith(("COMPILE:", "RUN:")), (ac, r[:300])
        first = r.split(" | ")[0]
        assert not (first.startswith("EVENT ERRORS") and "global '" in first), (ac, first[:300])
        n += 1
        # an unpatched MissionScripting.lua (no io / lfs): waypoint scripts still call SQE_PASSED and SQE_RECOVER, so the early return must define them
        sanitized = hook_lua_sim.run_sanitized(hook)
        assert sanitized == "SQE_PASSED=function SQE_RECOVER=function", (ac, sanitized[:300])
    print(f"[hook] {n} real hooks compile and run under the stub DCS, and define their stubs without io / lfs")


def _mission_scripts(node, found):
    """Every script text in a mission table: a trigger's "do script" action and a waypoint's "Script" command."""
    if isinstance(node, dict):
        if node.get("predicate") == "a_do_script":
            found.append(str(node.get("text", "")))
        if node.get("id") == "Script":
            command = (node.get("params") or {}).get("command")
            if command:
                found.append(str(command))
        for value in node.values():
            _mission_scripts(value, found)
    elif isinstance(node, list):
        for value in node:
            _mission_scripts(value, found)
    return found


def check_mission_lua():
    """Every script in every built mission compiles in Lua 5.1, the version DCS runs: a syntax error is an error popup in the game. Compile only,
    nothing is run. Needs lupa (dev only)."""
    try:
        from lupa import lua51
    except ImportError:
        print("[mission lua] SKIPPED: lupa (with Lua 5.1) is not installed")
        LUA_SKIPPED.append(True)
        return
    runtime = lua51.LuaRuntime()
    compile_error = runtime.eval("function(code) local chunk, problem = loadstring(code) if chunk then return '' end return problem end")
    total = 0
    for ac, _s, _p, miz in builds():
        if not miz:
            continue
        z, M = _mission(miz)
        dictionary_text = z.read("l10n/DEFAULT/dictionary").decode("utf-8")
        dictionary = lua.loads(dictionary_text)["dictionary"]
        scripts = _mission_scripts(M, [])
        assert scripts, (ac, "no scripts found in the mission")
        for script in scripts:
            if script.startswith("DictKey_"):                          # the text is kept in the dictionary
                script = dictionary[script]
            problem = compile_error(script)
            assert not problem, (ac, problem, script[:300])
            total += 1
    print(f"[mission lua] {total} mission scripts compile")


# ---- 6. soak (in the default run; `--only soak` alone) ------------------------------------------------------------------------------------------------------------
SOAK_CASES = [("caucasus", 1, 5), ("caucasus", 2, 3), ("caucasus", 3, 7), ("syria", 1, 2), ("syria", 2, 4), ("syria", 3, 6)]      # (theatre, level, seed); S126: Syria has paths the Caucasus never runs (works rebuild, grace week, opening strike, carrier evade)
SOAK_MAX_SKIPS = 300                                          # a loop bound, not a game rule
SOAK_FLY_EVERY = 20                                           # every N skips the player flies a fake sortie, if anything is flyable
SOAK_RELOAD_EVERY = 25                                        # every N skips: save, reopen, carry on with the reopened session
SOAK_SEEDS = 1                                                # `--seeds N`: each level runs N seeds (seed, seed+1, ...)


def soak_case(theatre, level, seed):
    """One soak campaign: skip to the end of the war."""
    from sqe import theatres
    s, n = fresh_session(level, seed, theatre=theatre), 0
    try:
        while n < SOAK_MAX_SKIPS and s.state.status == "ACTIVE":
            s.skip_turn()
            n += 1
            if n % SOAK_FLY_EVERY == 0:
                pk = first_flyable(s)
                if pk is not None:
                    s.fly(pk.number, s.flyable(pk)[0].id)
                    _status, got = fake_debrief(s)
                    s.apply(got)
            if n % SOAK_RELOAD_EVERY == 0 and s.state.status == "ACTIVE":
                s.save()
                r = mk()
                r.open(s.path)
                s = r
    except BaseException:
        print(f"[soak] FAILED: {theatre} level {level}, seed {seed}, skip {n + 1}  (replay: --only soak, {theatre} level {level} seed {seed})")
        raise
    finally:
        theatres.use("caucasus")
    print(f"[soak] {theatre} level {level} seed {seed}: {n} skips, final status {s.state.status}")


def check_soak():
    """Skip to the end of the war on five campaigns (three Caucasus, two Syria). The ONLY assert is "no exception": a failure prints theatre, level, seed and skip number, then re-raises."""
    for theatre, level, seed0 in SOAK_CASES:
        for seed in range(seed0, seed0 + SOAK_SEEDS):
            soak_case(theatre, level, seed)


OPT_IN = []                                                   # checks that run only when `--only` names them (none now)


CHECKS = [
    check_saves_round_trip,
    check_incompatible_saves,
    check_campaign_files,
    check_campaign_page,
    check_close_in_skip,
    check_failed_save,
    check_held_save,
    check_kept_copies,
    check_two_windows,
    check_syria_theatre,
    check_ecm_install,
    check_fly_debrief_advance,
    check_dialogs,
    check_crew_writing,
    check_main_window,
    check_missions_build,
    check_required_flights,
    check_miz_parses,
    check_radio_facts,
    check_war_facts,
    check_companion_program,
    check_companion_app,
    check_companion_facts,
    check_waypoint_locks,
    check_strike_targets,
    check_hook_lua,
    check_kneeboard_notes,
    check_mission_lua,
    check_soak,
]


# ---- parallel run (S124) ----------------------------------------------------------------------------------------------------------------------------
# Checks that share the five-jet build (`builds()`) stay together in one process (it is built once there); the rest run on their own, and the soak is one task per campaign.
GROUPS = [["check_saves_round_trip"], ["check_incompatible_saves"], ["check_campaign_files"], ["check_campaign_page"], ["check_close_in_skip"], ["check_failed_save"], ["check_held_save"], ["check_kept_copies"], ["check_two_windows"], ["check_syria_theatre"], ["check_ecm_install"], ["check_war_facts"], ["check_companion_program"], ["check_companion_app"], ["check_companion_facts"], ["check_dialogs", "check_crew_writing", "check_main_window"],
          ["check_fly_debrief_advance", "check_missions_build", "check_required_flights", "check_miz_parses", "check_radio_facts", "check_hook_lua", "check_kneeboard_notes", "check_mission_lua"]]
LOCK_PARTS = [None] + list(range(len(LOCK_CASES)))              # check_waypoint_locks: one task per part
SPLIT_CHECKS = ("check_waypoint_locks", "check_strike_targets", "check_soak")      # checks cut into parts: they go over the workers even when `--only` names one alone


def _timeout_for(name, override):
    """The watchdog for one check, in seconds. The soak and the waypoint-lock sweep (58 package builds) need longer ones of their own."""
    if override is not None:
        return override
    if name == "check_soak":
        return 900
    if name == "check_waypoint_locks":
        return 300
    if name == "check_strike_targets":
        return 900
    return 120


def _run_task(task):
    """In a worker (or the parent): run one task, print into a buffer, return {name: [text, seconds, error or None]} for each check (the soak: key "check_soak|theatre|level|seed"). A watchdog
    per check as in the serial run; a failed check stops its task and its traceback is returned."""
    import contextlib
    import faulthandler
    import io
    import time
    import traceback
    kind, names, args, timeout = task
    out = {}
    jobs = [(n, None) for n in names] if kind == "checks" else [({"soak": "check_soak", "lock": "check_waypoint_locks", "targets": "check_strike_targets"}[kind], args)]
    for name, soak in jobs:
        buf = io.StringIO()
        t0, err = time.time(), None
        to = _timeout_for(name, timeout)
        if to:
            faulthandler.dump_traceback_later(to, exit=True)
        payload = None
        key = name if soak is None else (f"{name}|{soak[0]}|{soak[1]}|{soak[2]}" if kind == "soak" else f"{name}|{-1 if soak[0] is None else soak[0]}")
        if kind == "targets":
            key = f"{name}|{target_cases().index(soak)}"           # the task's place in `target_cases()`: printed in that order
        try:
            with contextlib.redirect_stdout(buf):
                _fixed_ids(key)
                if soak is None:
                    globals()[name]()
                elif kind == "soak":
                    soak_case(*soak)
                elif kind == "targets":
                    payload = target_part(soak)
                else:
                    payload = lock_part(soak[0])
        except BaseException:
            err = traceback.format_exc()
        faulthandler.cancel_dump_traceback_later()
        out[key] = [buf.getvalue(), time.time() - t0, err, payload]
        if err:
            break
    out["_lua_skipped"] = [bool(LUA_SKIPPED), 0.0, None, None]
    return out


def _worker_init():
    import atexit
    atexit.register(shutil.rmtree, TMP, True)                 # a worker's own temp data goes with it


def _key_order(k):
    """Print order of a check's task keys: the soak's by SOAK_CASES order (theatre, then level, seed), the lock sweep's by part number."""
    parts = k.split("|")[1:]
    if parts and not parts[0].lstrip("-").isdigit():
        order = [c[0] for c in SOAK_CASES]
        return [order.index(parts[0]) if parts[0] in order else len(order)] + [int(x) for x in parts[1:]]
    return [int(x) for x in parts]


def run_parallel(selected, jobs, timeout):
    """Run the selected checks over worker processes and print their output in CHECKS order. -> True when every check passed."""
    import concurrent.futures
    import multiprocessing
    import time
    names = [fn.__name__ for fn in selected]
    tasks = [("checks", [n for n in g if n in names], None, timeout) for g in GROUPS if any(n in names for n in g)]
    if "check_soak" in names:
        tasks += [("soak", [], (theatre, level, seed), timeout) for theatre, level, seed0 in SOAK_CASES for seed in range(seed0, seed0 + SOAK_SEEDS)]
    if "check_waypoint_locks" in names:
        tasks = [("lock", [], (p,), timeout) for p in LOCK_PARTS] + tasks              # the longest check first, so its parts start at once
    if "check_strike_targets" in names:
        target_tasks = []
        for case in target_cases():
            target_tasks.append(("targets", [], case, timeout))
        tasks = target_tasks + tasks
    workers = max(1, min(jobs, len(tasks)))
    print(f"running {len(tasks)} tasks on {workers} worker(s)")
    t0 = time.time()
    results = {}
    try:
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"), initializer=_worker_init) as ex:
            for res in ex.map(_run_task, tasks):
                results.update(res)
    except concurrent.futures.process.BrokenProcessPool:
        print("a worker process died (a check hit its timeout or crashed the interpreter): run that check alone with --only to see the traceback")
        return False
    ok, times = True, []
    for n in names:
        keys = [k for k in results if k == n or k.startswith(n + "|")]
        parts = []
        for k in sorted(keys, key=_key_order):
            text, secs, err, payload = results[k]
            print(text, end="")
            times.append((secs, k))
            if err:
                print(err)
                ok = False
            if payload is not None:
                parts.append(payload)
        if n == "check_waypoint_locks" and parts and len(parts) == len(LOCK_PARTS):      # merge the parts and report as the serial check does
            import contextlib
            import io
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    lock_report(parts)
            except AssertionError:
                import traceback
                print(traceback.format_exc())
                ok = False
            print(buf.getvalue(), end="")
        if n == "check_strike_targets" and parts and len(parts) == len(target_cases()):      # the same for the target check
            import contextlib
            import io
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    target_report(parts)
            except AssertionError:
                import traceback
                print(traceback.format_exc())
                ok = False
            print(buf.getvalue(), end="")
        if not keys:
            print(f"[{n}] not run: an earlier check of its group failed")
    if results.get("_lua_skipped", [False])[0]:
        LUA_SKIPPED.append(True)
    print(f"{len(tasks)} tasks on {workers} worker(s), {time.time() - t0:.0f} s wall time; " + "slowest checks: " + ", ".join(f"{n} {t:.0f} s" for t, n in sorted(times, reverse=True)[:5]))
    return ok


def main(argv=None):
    """Run the checks in order. Options: `--list` (names only), `--only a,b` (the checks whose name contains a or b), `--timeout SECONDS` (a check that
    runs longer dumps every thread's traceback and stops the run; default 120, 300 for the waypoint locks, 900 for the soak and the strike targets, 0 = off), `--seeds N` (soak: N seeds per level),
    `--jobs N` (worker processes, default the cores minus two; 1 = everything in this process, the old serial run)."""
    import argparse
    import faulthandler
    import time
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--timeout", type=int, default=None)
    ap.add_argument("--seeds", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=None)
    args = ap.parse_args(argv)
    global SOAK_SEEDS
    SOAK_SEEDS = max(1, args.seeds)
    if args.list:
        print("\n".join([fn.__name__ for fn in CHECKS] + [fn.__name__ + " (opt-in)" for fn in OPT_IN]))
        return
    sys.stdout.reconfigure(line_buffering=True)                  # output reaches a log file at once, so a stall shows where it is
    print(f"SQE smoke test, version {sqe.__version__}  (isolated temp data: {TMP})")
    want = [w for w in args.only.split(",") if w]
    run = [fn for fn in CHECKS + OPT_IN if (want and any(w in fn.__name__ for w in want)) or (not want and fn in CHECKS)]
    jobs = args.jobs if args.jobs is not None else max(1, (os.cpu_count() or 2) - 2)
    split = False
    for fn in run:
        if fn.__name__ in SPLIT_CHECKS:
            split = True
    if jobs > 1 and (len(run) > 1 or split):                     # S124: the default run goes over the cores; SMOKETGT: so does a check cut into parts
        ok = run_parallel(run, jobs, args.timeout)
        if not ok:
            sys.exit(1)
        if not want:
            print("SMOKE TEST PASSED" + (" (Lua hook not run: lupa is not installed)" if LUA_SKIPPED else ""))
        return
    times = []
    for fn in run:
        timeout = _timeout_for(fn.__name__, args.timeout)
        if timeout:
            faulthandler.dump_traceback_later(timeout, exit=True)
        t0 = time.time()
        _fixed_ids(fn.__name__)
        fn()
        times.append((time.time() - t0, fn.__name__))
    faulthandler.cancel_dump_traceback_later()
    print("slowest checks: " + ", ".join(f"{n} {t:.0f} s" for t, n in sorted(times, reverse=True)[:5]))
    if not want:
        print("SMOKE TEST PASSED" + (" (Lua hook not run: lupa is not installed)" if LUA_SKIPPED else ""))


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
