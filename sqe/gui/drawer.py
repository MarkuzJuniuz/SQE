"""SORTIEDRAWER (XO 2026-12-09): the sortie, its debrief and the after-action report live in a fold-away drawer on the right of the main window, not in separate windows.

XO: "When I fly but I want to go back to the overview for info I have to click the X on the window ... then go to overview then click back to mission and click the back to sortie".
He picked the drawer from rendered options: no X, only "Fold away" (and Esc) and "Continue"; about 600 px wide, over the page (820 since v0.41.849).

Three panels (plain QWidgets with signals, like a JS component that emits events):
* SortiePanel: polls the results file once a second, shows the package table, Load Results File... / Abort Sortie / Accept Results.
* DebriefPanel: the story, your log, the results, the kill log, Meanwhile, Continue.
* ReportPanel: the after-action report of one or more turns, Continue.
SortieDrawer holds one panel at a time over the right side of the main window; folded, it is a narrow tab on the right edge (SideTab).
"""
from __future__ import annotations
import html
import time
from PySide6.QtCore import Qt, QEvent, QRectF, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QKeySequence, QShortcut
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
                               QTextBrowser, QVBoxLayout, QWidget)
from .. import debrief as DB
from . import theme
from .widgets import card


# The drawer's width in logical pixels (Qt scales it with the Windows display scale). XO 2026-12-09: "about 600 px", over the page.
# XO 2026-12-12: wider, 820, as wide as the old Debrief window (the old Sortie In Progress window started at 760).
DRAWER_WIDTH = 820
# The folded tab: its width, its height and how far below the window's top it starts (level with the cards under the header).
TAB_WIDTH = 40
TAB_HEIGHT = 300
TAB_TOP = 120
# The gap between the tab and the window's right edge.
TAB_GAP = 4

# The drawer's states: the word in its header line, the word on the folded tab, the colour of both (XO's mock-ups, 2026-12-09).
STATE_WAITING = "waiting"
STATE_IN_FLIGHT = "in_flight"
STATE_READY = "ready"
STATE_DEBRIEF = "debrief"
STATE_REPORT = "report"
HEADER_WORDS = {STATE_WAITING: "SORTIE · WAITING FOR DCS", STATE_IN_FLIGHT: "SORTIE · IN FLIGHT", STATE_READY: "SORTIE · RESULTS READY",
                STATE_DEBRIEF: "DEBRIEF", STATE_REPORT: "AFTER-ACTION REPORT"}
TAB_WORDS = {STATE_WAITING: "WAITING FOR DCS", STATE_IN_FLIGHT: "IN FLIGHT", STATE_READY: "RESULTS READY", STATE_DEBRIEF: "DEBRIEF", STATE_REPORT: "REPORT"}
TITLES = {STATE_WAITING: "Sortie · Waiting for DCS", STATE_IN_FLIGHT: "Sortie · In Flight", STATE_READY: "Sortie · Results Ready",
          STATE_DEBRIEF: "Sortie · Debrief", STATE_REPORT: "After-Action Report"}
COLOURS = {STATE_WAITING: theme.BLUE, STATE_IN_FLIGHT: theme.GREEN, STATE_READY: theme.AMBER, STATE_DEBRIEF: theme.BLUE, STATE_REPORT: theme.BLUE}
# The tab's fill behind its coloured border, a dark shade of the same colour.
TAB_FILLS = {theme.GREEN: "#13261d", theme.AMBER: "#2a2412", theme.BLUE: "#14243a"}


class SortiePanel(QWidget):
    """FLY puts this in the drawer. It polls the hook's results file (SQE_state.json) once a second and shows each package's phase and result.
    The poll runs while the drawer is folded too, so the folded tab shows the state. Accept Results hands the results to the main window (`accepted`), which applies them;
    Abort Sortie (after a confirm) asks the main window to throw the sortie away (`aborted`). Nothing here changes the campaign."""
    accepted = Signal(object)
    aborted = Signal()
    changed = Signal()

    # The package table is as tall as this many objectives; more scroll.
    PKG_ROWS = 5

    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.sess = session
        self.data = None
        self.manual = None
        self.state = STATE_WAITING
        self.figure = ""
        self.built_at = (session.state.pending or {}).get("built_at")
        self._dots = 0
        pending = session.state.pending
        timeline = pending["timeline"]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.title = QLabel(TITLES[STATE_WAITING])
        self.title.setObjectName("title")
        lay.addWidget(self.title)
        info = card()
        lay.addWidget(info)
        info_layout = info.layout()
        if pending.get("server"):
            # S161b: the sortie runs on the local DCS dedicated server
            how_to_join = QLabel("The sortie runs on your <b>local DCS server</b> and waits for you. Start DCS, <b>Multiplayer</b>, connect to <b>127.0.0.1:10308</b> "
                                 "(no password) and take the only client slot (your flight lead).")
        else:
            how_to_join = QLabel("Mission file: <b>SQE_Sortie.miz</b> in your DCS Missions folder. Start DCS, open it from the Missions list, and fly.")
        package_dict = pending.get("package_dict", {})
        counts = pending.get("counts") or {}
        start_line = QLabel(f"Mission start <b>{package_dict.get('start', '')}</b> local   |   {counts.get('groups', '?')} groups, {counts.get('units', '?')} units")
        times_line = QLabel(f"Launch {timeline['launch']}   |   Marshal {timeline['marshal']}   |   <b>PUSH {timeline['push']}</b>   |   <b>TOT {timeline['tot']}</b>   |   Egress {timeline['egress']}")
        # The drawer is narrow: every line wraps instead of being cut at the card's edge.
        for label in (how_to_join, start_line, times_line):
            label.setWordWrap(True)
            info_layout.addWidget(label)
        # XO 2026-11-15: the build notes sit behind a Notes button (a popup), not in the card
        self._notes = list(pending.get("warnings") or [])
        if self._notes:
            self.b_notes = QPushButton(f"Notes ({len(self._notes)})")
            self.b_notes.setStyleSheet(f"color:{theme.AMBER};")
            self.b_notes.clicked.connect(self._show_notes)
            info_layout.addWidget(self.b_notes, 0, Qt.AlignLeft)
        # S87: one row per package, its phase and result (filled by _status_lines); blank until DCS answers
        self.ptbl = QTableWidget(0, 2)
        self.ptbl.setHorizontalHeaderLabels(["Package", "Status"])
        self.ptbl.verticalHeader().setVisible(False)
        self.ptbl.setEditTriggers(QTableWidget.NoEditTriggers)
        self.ptbl.setSelectionMode(QTableWidget.NoSelection)
        self.ptbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.ptbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.ptbl.setWordWrap(True)
        self.ptbl.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.ptbl.setVerticalScrollMode(QTableWidget.ScrollPerPixel)
        self._fill_packages([])
        lay.addWidget(self.ptbl)
        self.status = QLabel("Waiting for DCS results...")
        self.status.setObjectName("h2")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        # S77: IN FLIGHT / ALL RECOVERED (set by _status_lines), hidden while empty
        self.overall = QLabel("")
        self.overall.setObjectName("h2")
        self.overall.setWordWrap(True)
        self.overall.setVisible(False)
        lay.addWidget(self.overall)
        self.last = QLabel("")
        self.last.setObjectName("small")
        lay.addWidget(self.last)
        # The buttons sit at the bottom of the drawer, the spare height above them.
        lay.addStretch(1)
        row = QHBoxLayout()
        self.b_man = QPushButton("Load Results File...")
        self.b_abort = QPushButton("Abort Sortie")
        self.b_abort.setObjectName("danger")
        self.b_ok = QPushButton("Accept Results")
        self.b_ok.setObjectName("good")
        self.b_ok.setEnabled(False)
        row.addWidget(self.b_man)
        row.addWidget(self.b_abort)
        row.addStretch(1)
        row.addWidget(self.b_ok)
        lay.addLayout(row)
        self.b_man.clicked.connect(self._manual)
        self.b_abort.clicked.connect(self._abort)
        self.b_ok.clicked.connect(self._accept)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.timer.start(1000)
        self._poll()

    def stop(self):
        """The panel leaves the drawer: no more polling."""
        self.timer.stop()

    def _set_state(self, state: str, figure: str = ""):
        if state == self.state and figure == self.figure:
            return
        self.state = state
        self.figure = figure
        self.title.setText(TITLES[state])
        self.changed.emit()

    def _show_notes(self):
        """The build notes in a popup under the Notes button; a click outside closes it. No layout change."""
        pop = QFrame(self, Qt.Popup)
        pop.setObjectName("card")
        pop_layout = QVBoxLayout(pop)
        for note in self._notes:
            label = QLabel(note)
            label.setWordWrap(True)
            label.setStyleSheet(f"color:{theme.AMBER};")
            label.setMaximumWidth(max(300, self.width() - 40))
            pop_layout.addWidget(label)
        pop.adjustSize()
        pop.move(self.b_notes.mapToGlobal(self.b_notes.rect().bottomLeft()))
        pop.show()
        self._pop = pop

    def _fill_packages(self, rows):
        self.ptbl.setRowCount(len(rows))
        row_index = 0
        for row in rows:
            column = 0
            for value in (row["name"], row["text"]):
                item = QTableWidgetItem(value)
                # XO 2026-11-15: text at the top of its cell when a row wraps
                item.setTextAlignment(Qt.AlignLeft | Qt.AlignTop)
                self.ptbl.setItem(row_index, column, item)
                column += 1
            row_index += 1
        self.ptbl.resizeRowsToContents()
        # exactly PKG_ROWS rows tall when there are more (the rest scroll); room for PKG_ROWS while fewer are listed
        need = self.ptbl.horizontalHeader().height()
        shown = min(len(rows), self.PKG_ROWS)
        for index in range(shown):
            need += self.ptbl.rowHeight(index)
        need += (self.PKG_ROWS - shown) * self.ptbl.verticalHeader().defaultSectionSize()
        if len(rows) > self.PKG_ROWS:
            need += 4
        else:
            need += 20
        if self.ptbl.height() != need:
            self.ptbl.setFixedHeight(need)

    def _status_lines(self, data):
        """S77: the package lines and the overall line, read-only from the hook's state file (nothing in the campaign changes; Accept stays the authority).
        The hook rewrites the file every 30 s and on every kill / loss / landing, so these change at most that often. -> (airborne, total) friendly aircraft."""
        st = self.sess.state
        manifest = self.sess.manifest()
        pending = st.pending or {}
        start = (pending.get("package_dict") or {}).get("start", "00:00")
        self._fill_packages(DB.package_rows(st, manifest, data, pending))
        status = DB.flight_status(st, manifest, data, pending)
        if status["total"] and status["airborne"] == 0:
            self.overall.setText("ALL RECOVERED, safe to exit")
            self.overall.setStyleSheet(f"color:{theme.GREEN}; font-weight:bold;")
        elif status["total"] and not data.get("mission_ended"):
            next_event = ""
            if status["next_tot_s"] is not None:
                next_event = f", next event TOT {DB._clock_hm(start, status['next_tot_s'])}"
            self.overall.setText(f"IN FLIGHT: {status['airborne']} of {status['total']} friendly aircraft airborne{next_event}")
            self.overall.setStyleSheet("font-weight:bold;")
        else:
            self.overall.setText("")
        self.overall.setVisible(bool(self.overall.text()))
        return status["airborne"], status["total"]

    def _poll(self):
        status, data, _tally = self.sess.poll(self.manual)
        self._dots = (self._dots + 1) % 4
        if status == "ok":
            self.data = data
            self.b_ok.setEnabled(True)
            figure = ""
            try:
                airborne, total = self._status_lines(data)
                if total:
                    figure = f"{airborne}/{total}"
            except Exception:
                # a status line must never break the sortie panel
                pass
            if data.get("mission_ended"):
                self.status.setText("Mission ended. Review the numbers, then Accept.")
                self.status.setStyleSheet(f"color:{theme.GREEN};")
                self._set_state(STATE_READY)
            else:
                self.status.setText("Sortie underway" + "." * self._dots)
                self._set_state(STATE_IN_FLIGHT, figure)
            self.last.setText(f"Last update from DCS: {time.strftime('%H:%M:%S')}  (mission time {int(data.get('time', 0)) // 60} min)")
        elif status == "mismatch":
            self.status.setText("Found a results file, but it belongs to a different sortie or campaign. Waiting...")
        else:
            self.status.setText("Waiting for DCS results" + "." * self._dots)

    def _manual(self):
        file_name, _filter = QFileDialog.getOpenFileName(self, "Select SQE_state.json", str(self.sess.settings.sqe_dir), "State (*.json)")
        if not file_name:
            return
        status, data, _tally = self.sess.load_manual(file_name)
        if status == "mismatch" and QMessageBox.question(self, "Different sortie",
                "That file is for a different sortie or campaign. Use it anyway?") != QMessageBox.Yes:
            return
        if status in ("none", "busy"):
            QMessageBox.warning(self, "Cannot read file", "That file could not be read.")
            return
        if status != "mismatch":
            self.manual = file_name
        self.timer.stop()
        self.data = data
        self.b_ok.setEnabled(True)
        self.status.setText("Using the file you selected. Press Accept.")
        try:
            self._status_lines(data)
        except Exception:
            pass
        self._set_state(STATE_READY)

    def _abort(self):
        if QMessageBox.question(self, "Abort Sortie", "Discard this sortie? The campaign stays unchanged.") == QMessageBox.Yes:
            self.timer.stop()
            self.aborted.emit()

    def _accept(self):
        # Once only: the button goes dark and the poll stops before the main window applies the results.
        if self.data is None or not self.b_ok.isEnabled():
            return
        self.b_ok.setEnabled(False)
        self.timer.stop()
        self.accepted.emit(self.data)


class DebriefPanel(QWidget):
    """After Accept Results: what your sortie did and what the rest of the war did meanwhile. Continue moves on (`continued`).
    `day` = the campaign day after the sortie (the War Log can reopen the debrief later, when the clock has moved on)."""
    continued = Signal()

    def __init__(self, out: dict, day: int, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        title = QLabel(TITLES[STATE_DEBRIEF])
        title.setObjectName("title")
        lay.addWidget(title)
        if out["status"] != "ACTIVE":
            ending = QLabel("CAMPAIGN VICTORY" if out["status"] == "VICTORY" else "CAMPAIGN LOST")
            ending.setObjectName("h2")
            ending_colour = theme.GREEN if out["status"] == "VICTORY" else theme.RED
            ending.setStyleSheet(f"color:{ending_colour}; font-size:15pt;")
            lay.addWidget(ending)
        story_card = card()
        lay.addWidget(story_card)
        story = QLabel(out["story"].replace("\n", "<br>"))
        story.setWordWrap(True)
        story.setStyleSheet("font-size:10.5pt;")
        story_card.layout().addWidget(story)
        pilot = out.get("pilot") or {}
        if pilot:
            pilot_line = QLabel(f"Your log: {pilot['flight_s'] // 60} min airborne, {pilot['ka']} air / {pilot['kg']} ground / {pilot['ks']} ship kills credited to you.")
            pilot_line.setObjectName("dim")
            pilot_line.setWordWrap(True)
            lay.addWidget(pilot_line)
        heading = QLabel("Results of Your Sortie")
        heading.setObjectName("h2")
        lay.addWidget(heading)
        results = QTextBrowser()
        results.setMaximumHeight(130)
        results_html = "<br>".join(out["lines"])
        if not out["ended"]:
            results_html += f"<br><span style='color:{theme.DIM}'>(Mission end event not seen: results are from the last checkpoint.)</span>"
        results.setHtml(results_html)
        lay.addWidget(results)
        if out.get("kill_log"):
            heading = QLabel("Kill Log")
            heading.setObjectName("h2")
            lay.addWidget(heading)
            kills = QTextBrowser()
            kills.setMaximumHeight(130)
            kill_lines = []
            for kill in out["kill_log"]:
                kill_lines.append(html.escape(kill, quote=False))
            kills.setHtml("<br>".join(kill_lines))
            lay.addWidget(kills)
        heading = QLabel("Meanwhile, Elsewhere in the Theatre")
        heading.setObjectName("h2")
        lay.addWidget(heading)
        meanwhile = QTextBrowser()
        meanwhile_lines = []
        for result in out["meanwhile"]:
            first = True
            for line in result["lines"]:
                if first:
                    meanwhile_lines.append("<b>" + line + "</b>")
                else:
                    meanwhile_lines.append(line)
                first = False
        meanwhile.setHtml("<br>".join(meanwhile_lines) or "Nothing else was tasked.")
        lay.addWidget(meanwhile, 1)
        day_line = QLabel(f"Day {day} begins. A new tasking order is ready.")
        day_line.setObjectName("dim")
        lay.addWidget(day_line)
        row = QHBoxLayout()
        row.addStretch(1)
        self.b_continue = QPushButton("Continue")
        self.b_continue.setObjectName("primary")
        self.b_continue.clicked.connect(self.continued)
        row.addWidget(self.b_continue)
        lay.addLayout(row)

    def stop(self):
        pass


def report_title(turns: list) -> str:
    """The report's heading: one turn, or the first to the last of several."""
    if len(turns) == 1:
        return f"{turns[0]['label']} resolved"
    return f"{turns[0]['label']} to {turns[-1]['label']}: {len(turns)} turns resolved"


class ReportPanel(QWidget):
    """v0.41.208 (XO): what Skip Turn did, fully described: one block per package (the war simulation's own result lines), scrollable.
    v0.41.337 (Phase 3): it is labelled by turn and takes several turns: `turns` is [{"label": "Day 1, 20:00", "results": [...]}, ...].
    S21 (XO 2026-11-11): the AFTER-ACTION REPORT of every skip, one per run. `reason` (why an auto-skip stopped) is its header line.
    The report is a plain list of every simulated event, all shown at once in one QTextBrowser (it scrolls by itself, starts at the top).
    SORTIEDRAWER: a panel, shown in the drawer or inside DayResolvedDialog. Continue moves on (`continued`)."""
    continued = Signal()

    def __init__(self, turns: list, parent=None, reason: str = ""):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        results = []
        for turn in turns:
            for result in turn.get("results", []):
                results.append(result)
        self.title = QLabel(report_title(turns))
        self.title.setObjectName("title")
        self.title.setWordWrap(True)
        lay.addWidget(self.title)
        if reason:
            reason_line = QLabel(html.escape(reason))
            reason_line.setObjectName("h2")
            reason_line.setWordWrap(True)
            lay.addWidget(reason_line)
        succeeded = 0
        scrubbed = 0
        held = 0
        for result in results:
            if result.get("success"):
                succeeded += 1
            if result.get("scrubbed"):
                scrubbed += 1
            if result.get("held"):
                held += 1
        bits = [f"{succeeded} succeeded", f"{len(results) - succeeded - scrubbed - held} failed"]
        if held:
            bits.append(f"{held} turned back at the SAM gate")
        if scrubbed:
            bits.append(f"{scrubbed} scrubbed for weather")
        plural = "s" if len(results) != 1 else ""
        sub = QLabel(f"The war simulation resolved {len(results)} package{plural}: " + ", ".join(bits) + ".")
        sub.setWordWrap(True)
        sub.setObjectName("dim")
        lay.addWidget(sub)
        self.body = QTextBrowser()
        lay.addWidget(self.body, 1)
        parts = []
        for turn in turns:
            # a run or a night: one header per turn, so the long log reads turn by turn
            if len(turns) > 1:
                parts.append(f"<h3 style='margin-bottom:2px'>{html.escape(turn['label'])}</h3>")
            if not turn.get("results"):
                parts.append(f"<p style='color:{theme.DIM}'>Nothing was tasked this turn.</p>")
            for result in turn.get("results", []):
                lines = result.get("lines") or [result.get("objective", "?")]
                if result.get("success"):
                    colour = theme.GREEN
                elif result.get("scrubbed") or result.get("held"):
                    colour = theme.AMBER
                else:
                    colour = theme.RED
                # S133: a bullet per detail line (the bullet carries the indent, a wrapped line stays under its own bullet); nothing when a result has no detail lines
                detail = ""
                if lines[1:]:
                    bullets = []
                    for line in lines[1:]:
                        bullets.append(f"<li style='margin:0 0 0 -30px;'>{html.escape(line.strip())}</li>")
                    detail = "<ul style='margin-top:2px;margin-bottom:0'>" + "".join(bullets) + "</ul>"
                parts.append(f"<p style='margin-bottom:0'><b style='color:{colour}'>{html.escape(lines[0])}</b></p>{detail}<p style='margin:0'></p>")
        self.body.setHtml("".join(parts) or "<p>Nothing was tasked.</p>")
        row = QHBoxLayout()
        row.addStretch(1)
        self.b_continue = QPushButton("Continue")
        self.b_continue.setObjectName("primary")
        self.b_continue.clicked.connect(self.continued)
        row.addWidget(self.b_continue)
        lay.addLayout(row)

    def stop(self):
        pass


class SideTab(QWidget):
    """The folded drawer: a narrow tab on the right edge with a dot, its state written upwards and a short figure ("10/10" airborne, "unread"). A click opens the drawer."""
    clicked = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.word = ""
        self.figure = ""
        self.colour = theme.BLUE
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Open the drawer")

    def set_state(self, word: str, figure: str, colour: str):
        self.word = word
        self.figure = figure
        self.colour = colour
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(self.colour), 2))
        painter.setBrush(QColor(TAB_FILLS.get(self.colour, theme.CARD)))
        painter.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 10, 10)
        # the dot at the top
        painter.setBrush(QColor(self.colour))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QRectF(self.width() / 2 - 5, 16, 10, 10))
        # the state, written upwards from above the figure
        word_font = QFont(self.font())
        word_font.setPointSizeF(9.75)
        word_font.setBold(True)
        painter.setFont(word_font)
        painter.setPen(QColor(self.colour))
        painter.save()
        painter.translate(self.width() / 2 + 6, self.height() - 70)
        painter.rotate(-90)
        painter.drawText(0, 0, self.word)
        painter.restore()
        figure_font = QFont(self.font())
        figure_font.setPointSizeF(8.25)
        painter.setFont(figure_font)
        painter.setPen(QColor(theme.TEXT))
        painter.drawText(QRectF(0, self.height() - 56, self.width(), 20), Qt.AlignCenter, self.figure)
        painter.drawText(QRectF(0, self.height() - 34, self.width(), 20), Qt.AlignCenter, "‹")


class SortieDrawer(QFrame):
    """A frame over the right side of the main window's central widget, full height, holding one panel (SortiePanel, DebriefPanel or ReportPanel).
    Open: the panel with a header line ("● STATE" + "Fold away ›"); Esc folds it. Folded: the SideTab on the right edge. Empty: nothing shows (the window looks as before).
    `tab_shown(bool)` tells the main window to keep a right margin as wide as the tab, so the tab never covers a card."""
    tab_shown = Signal(bool)
    # SORTIEDRAWER 2: the War Log can reopen the last debrief or report as a read-only `view` shown over the live panel (a sortie keeps polling under it);
    # its Continue takes the view away: back to the live panel, folded, or empty when there is none.

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.host = host
        self.panel = None
        self.view = None
        self.state = ""
        self.figure = ""
        self.unread = False
        self.setObjectName("drawer")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 12, 18, 16)
        lay.setSpacing(10)
        top = QHBoxLayout()
        self.header = QLabel("")
        top.addWidget(self.header)
        top.addStretch(1)
        self.b_fold = QPushButton("Fold away  ›")
        self.b_fold.setObjectName("link")
        self.b_fold.setCursor(Qt.PointingHandCursor)
        self.b_fold.clicked.connect(self.fold)
        top.addWidget(self.b_fold)
        lay.addLayout(top)
        self.body = QVBoxLayout()
        lay.addLayout(self.body, 1)
        self.tab = SideTab(host)
        self.tab.clicked.connect(self.open_drawer)
        self.tab.hide()
        self.hide()
        # Esc folds the open drawer from anywhere in the main window (a message box is its own window and keeps its own Esc).
        self.esc = QShortcut(QKeySequence(Qt.Key_Escape), host.window())
        self.esc.setContext(Qt.WindowShortcut)
        self.esc.activated.connect(self._esc)
        self.esc.setEnabled(False)
        host.installEventFilter(self)
        self._place()

    # ---- what it holds --------------------------------------------------------------------------------------------------------
    def set_panel(self, panel: QWidget, state: str, unread: bool = False):
        """Put `panel` in the drawer (the old one is stopped and deleted). The drawer keeps its open / folded look; the caller opens it when it should.
        `unread`: a debrief or report the player has not continued past yet; the folded tab says so until Continue empties the drawer."""
        self._drop_view()
        self._drop_panel()
        self.panel = panel
        self.unread = unread
        self.body.addWidget(panel, 1)
        panel.show()
        self.set_state(state)

    def set_state(self, state: str, figure: str = ""):
        """The live panel's state. While a read-only view shows, it is only kept (the header and the tab show it again when the view goes)."""
        self.state = state
        self.figure = figure
        if self.view is not None:
            return
        self._paint_state(state, figure, self.unread)

    def _paint_state(self, state: str, figure: str, unread: bool):
        colour = COLOURS[state]
        self.setStyleSheet(f"QFrame#drawer {{ background: {theme.BG}; border-left: 2px solid {colour}; }}")
        self.header.setText("●  " + HEADER_WORDS[state])
        self.header.setStyleSheet(f"color:{colour}; font-weight:700;")
        tab_figure = figure
        if unread:
            tab_figure = "unread"
        self.tab.set_state(TAB_WORDS[state], tab_figure, colour)

    def show_view(self, view: QWidget, state: str):
        """A read-only panel over the live one (which is hidden, not stopped), opened."""
        self._drop_view()
        if self.panel is not None:
            self.panel.hide()
        self.view = view
        self.body.addWidget(view, 1)
        view.show()
        self._paint_state(state, "", False)
        self.open_drawer()

    def close_view(self):
        """The read-only view goes: the live panel comes back, folded; with no live panel the drawer empties."""
        self._drop_view()
        if self.panel is None:
            self.clear()
            return
        self.panel.show()
        self._paint_state(self.state, self.figure, self.unread)
        self.fold()

    def _drop_view(self):
        if self.view is not None:
            self.body.removeWidget(self.view)
            self.view.hide()
            self.view.deleteLater()
            self.view = None

    def clear(self):
        """Empty: no panel, no tab, no margin."""
        self._drop_view()
        self._drop_panel()
        self.state = ""
        self.unread = False
        self.hide()
        self.esc.setEnabled(False)
        self._show_tab(False)

    def has(self, panel_class) -> bool:
        return isinstance(self.panel, panel_class)

    def is_open(self) -> bool:
        return not self.isHidden()

    def is_folded(self) -> bool:
        return not self.tab.isHidden()

    def _drop_panel(self):
        if self.panel is not None:
            self.panel.stop()
            self.body.removeWidget(self.panel)
            self.panel.hide()
            self.panel.deleteLater()
            self.panel = None

    # ---- open and fold --------------------------------------------------------------------------------------------------------
    def open_drawer(self):
        if self.panel is None and self.view is None:
            return
        self._show_tab(False)
        self._place()
        self.show()
        self.raise_()
        self.esc.setEnabled(True)

    def fold(self):
        if self.panel is None and self.view is None:
            return
        self.hide()
        self.esc.setEnabled(False)
        self._place()
        self._show_tab(True)

    def _esc(self):
        if not self.isHidden():
            self.fold()

    def _show_tab(self, on: bool):
        was = not self.tab.isHidden()
        self.tab.setVisible(on)
        if on:
            self.tab.raise_()
        if on != was:
            self.tab_shown.emit(on)

    # ---- geometry: follow the host's size --------------------------------------------------------------------------------------
    def _place(self):
        host_width = self.host.width()
        host_height = self.host.height()
        width = min(DRAWER_WIDTH, host_width)
        self.setGeometry(host_width - width, 0, width, host_height)
        self.tab.setGeometry(host_width - TAB_WIDTH - TAB_GAP, TAB_TOP, TAB_WIDTH, TAB_HEIGHT)

    def eventFilter(self, obj, event):
        if obj is self.host and event.type() == QEvent.Resize:
            self._place()
        return False
