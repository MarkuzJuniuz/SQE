"""The Campaigns page: every campaign file in a table, and Open, New, Rename, Duplicate, Delete and "Open from file...". The files themselves are
handled in `sqe/campaign_files.py`; SQE names them."""
from __future__ import annotations
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import CAMPAIGN_EXT, campaign_files, theatres
from ..textcase import title_case as _tc
from . import theme
from .widgets import card

HEADERS = ("Name", "Map", "Jet", "Squadron", "Difficulty", "Day", "Sorties", "State", "Created", "Last played")
ROOMY = (0, 3)                     # Name and Squadron share the room that is left over
NAME_WIDTH_LIMIT = 320             # a very long name is cut off (its tooltip has the file), so it cannot push the other columns away
LAST_PLAYED_COLUMN = 9
STATE_COLOURS = {"won": theme.GREEN, "lost": theme.RED}
PROBLEM_CELLS = {"damaged": "damaged", "older": "older SQE", "newer": "newer SQE", "unreadable": "in use"}


class SortItem(QTableWidgetItem):
    """A cell that sorts by its own key (a number, a time, a lower-case text), not by the text on screen."""

    def __init__(self, text: str, key):
        super().__init__(text)
        self.key = key

    def __lt__(self, other):
        return self.key < other.key


def _day_text(row) -> str:
    if row.day <= 0:
        return ""
    if row.date is None:
        return str(row.day)
    return f"{row.day} ({row.date.strftime('%d %b %Y')})"


def _difficulty_text(row) -> str:
    """"Level 2 - Regional Power" is "Regional Power" in a narrow column."""
    return row.difficulty.split(" - ")[-1]


def _time_text(seconds: float, form: str) -> str:
    if seconds <= 0:
        return ""
    try:
        return datetime.fromtimestamp(seconds).strftime(form)
    except (OverflowError, OSError, ValueError):
        return ""


def problem_text(row) -> str:
    """Why a greyed campaign cannot be opened, in one sentence."""
    version = "an earlier SQE"
    if row.saved_by:
        version = f"SQE v{row.saved_by}"
    if row.problem == "newer":
        if not row.saved_by:
            version = "a newer SQE"
        return f"Saved by {version}, which is newer than this version. Update SQE to open it."
    if row.problem == "older":
        return f"Saved by {version}. This version cannot open it: the campaign format has changed."
    if row.problem == "unreadable":
        return "The file cannot be read just now (in use, or no permission)."
    return "The file cannot be read as a campaign (it may be damaged)."


def _state_text(row) -> str:
    if not row.problem:
        return row.state
    text = PROBLEM_CELLS.get(row.problem, row.problem)
    if row.saved_by and row.problem in ("older", "newer"):
        return f"{text} (v{row.saved_by})"
    return text


class CampaignsPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.library = campaign_files.CampaignList()
        self.rows = {}                          # path text -> CampaignRow, what the table shows
        self._list_error = ""                   # why the folder could not be listed
        self._waiting = []                      # files still to be read ahead
        self._map_names = None
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        box = card()
        root.addWidget(box)
        layout = box.layout()
        head = QLabel("CAMPAIGNS")
        head.setObjectName("head")
        layout.addWidget(head)

        self.table = QTableWidget(0, len(HEADERS))
        titles = []
        for title in HEADERS:
            titles.append(_tc(title, True))
        self.table.setHorizontalHeaderLabels(titles)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setWordWrap(False)
        header = self.table.horizontalHeader()
        header.setMinimumSectionSize(48)
        header.setSortIndicator(LAST_PLAYED_COLUMN, Qt.DescendingOrder)
        self.table.setSortingEnabled(True)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.itemActivated.connect(self._activated)                  # double click, or Enter
        layout.addWidget(self.table, 1)

        self.note = QLabel()
        self.note.setObjectName("small")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.open_button = self._button(bar, "Open", self.open_selected, "fly")
        self.new_button = self._button(bar, "New...", self.new_campaign)
        self.rename_button = self._button(bar, "Rename...", self.rename_selected)
        self.duplicate_button = self._button(bar, "Duplicate", self.duplicate_selected)
        self.delete_button = self._button(bar, "Delete...", self.delete_selected, "danger")
        bar.addStretch(1)
        self.file_button = self._button(bar, "Open from file...", self.open_from_file)
        self._selection_changed()

    def _button(self, bar, text: str, action, object_name: str = "") -> QPushButton:
        button = QPushButton(text)
        if object_name:
            button.setObjectName(object_name)

        def pressed(_checked=False):
            action()

        button.clicked.connect(pressed)
        bar.addWidget(button)
        return button

    # ---- reading ahead -----------------------------------------------------------------------------------------------------------------
    def read_ahead(self) -> None:
        """Read the files into the cache one at a time between the window's other work, so that opening the page is not felt even the first time."""
        if not self.win.session.settings.dcs_saves:
            return
        try:
            self._waiting = self.library.files(self._folder())
        except OSError:
            return
        self._map_names = theatres.available()
        QTimer.singleShot(0, self._read_next)

    def _read_next(self) -> None:
        if not self._waiting:
            return
        self.library.row(self._waiting.pop(), self._map_names)
        QTimer.singleShot(0, self._read_next)

    # ---- the table ---------------------------------------------------------------------------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def _folder(self):
        return self.win.session.campaigns_dir()

    def _is_open(self, row) -> bool:
        session = self.win.session
        return session.state is not None and campaign_files.same_file(row.path, session.path)

    def refresh(self):
        """Fill the table again; the selected campaign and the sorting stay."""
        selected = self.selected()
        session = self.win.session
        open_path = None
        if session.state is not None:
            open_path = session.path
        rows = []
        self._list_error = ""
        if session.settings.dcs_saves:
            try:
                rows = self.library.rows(self._folder(), also=open_path)
            except OSError as error:
                self._list_error = f"The campaign folder cannot be read: {error}"
        header = self.table.horizontalHeader()
        sort_column = header.sortIndicatorSection()
        sort_order = header.sortIndicatorOrder()
        self.table.setSortingEnabled(False)                   # rows must not move while they are filled
        self.table.clearContents()
        self.table.setRowCount(len(rows))
        self.rows = {}
        for index, row in enumerate(rows):
            self.rows[str(row.path)] = row
            self._fill(index, row)
        self.table.setSortingEnabled(True)
        self.table.sortItems(sort_column, sort_order)
        self._fit_columns()                                   # once, after the fill: fitting every cell as it comes is slow
        self.table.clearSelection()
        if selected is not None:
            self.select(selected.path)
        elif open_path is not None:
            self.select(open_path)
        self._selection_changed()

    def _fit_columns(self) -> None:
        """Every column as wide as its text; room that is left over goes to Name and Squadron. In a narrow window the table scrolls sideways."""
        self.table.resizeColumnsToContents()
        if self.table.columnWidth(0) > NAME_WIDTH_LIMIT:
            self.table.setColumnWidth(0, NAME_WIDTH_LIMIT)
        used = 0
        for column in range(len(HEADERS)):
            used += self.table.columnWidth(column)
        spare = self.table.viewport().width() - used
        if spare <= 0:
            return
        half = spare // 2
        self.table.setColumnWidth(ROOMY[0], self.table.columnWidth(ROOMY[0]) + half)
        self.table.setColumnWidth(ROOMY[1], self.table.columnWidth(ROOMY[1]) + spare - half)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.table.rowCount():
            self._fit_columns()

    def _fill(self, index: int, row) -> None:
        is_open = self._is_open(row)
        name = row.name
        if is_open:
            name = f"{row.name}  (open)"
        sorties = ""
        if not row.problem or row.sorties:
            sorties = str(row.sorties)
        date_key = 0
        if row.date is not None:
            date_key = row.date.toordinal()
        cells = (
            SortItem(name, row.name.lower()),
            SortItem(row.map_name, row.map_name.lower()),
            SortItem(row.jet, row.jet.lower()),
            SortItem(row.squadron, row.squadron.lower()),
            SortItem(_difficulty_text(row), row.difficulty.lower()),
            SortItem(_day_text(row), (row.day, date_key)),
            SortItem(sorties, row.sorties),
            SortItem(_state_text(row), _state_text(row)),
            SortItem(_time_text(row.created, "%d %b %Y"), row.created),
            SortItem(_time_text(row.last_played, "%d %b %Y %H:%M"), row.last_played),
        )
        tip = str(row.path)
        if row.problem:
            tip = f"{problem_text(row)}\n{row.path}"
        for column, item in enumerate(cells):
            item.setData(Qt.UserRole, str(row.path))
            item.setToolTip(tip)
            if row.problem:
                item.setForeground(QColor(theme.DIM))
            elif column == 7 and row.state in STATE_COLOURS:
                item.setForeground(QColor(STATE_COLOURS[row.state]))
            if is_open:
                font = QFont(item.font())
                font.setBold(True)
                item.setFont(font)
                if column == 0:
                    item.setForeground(QColor(theme.BLUE))
            self.table.setItem(index, column, item)

    def selected(self):
        """The CampaignRow of the selected line, or None."""
        items = self.table.selectedItems()
        if not items:
            return None
        return self.rows.get(items[0].data(Qt.UserRole))

    def select(self, path) -> None:
        for index in range(self.table.rowCount()):
            item = self.table.item(index, 0)
            if item is not None and campaign_files.same_file(item.data(Qt.UserRole), path):
                self.table.selectRow(index)
                return

    def _selection_changed(self):
        row = self.selected()
        chosen = row is not None
        openable = chosen and not row.problem
        self.open_button.setEnabled(chosen)
        self.rename_button.setEnabled(openable)
        self.duplicate_button.setEnabled(openable)
        self.delete_button.setEnabled(chosen)
        if self._list_error:
            self.note.setText(self._list_error)
        elif chosen and row.problem:
            self.note.setText(problem_text(row))
        elif not self.rows:
            self.note.setText("No campaigns yet. Press New to start one.")
        else:
            self.note.setText("Delete moves a campaign to the folder \"deleted\" in SQE's campaign folder.")

    def _activated(self, _item):
        self.open_selected()

    # ---- the buttons -------------------------------------------------------------------------------------------------------------------
    def open_selected(self):
        row = self.selected()
        if row is None:
            return
        if self._is_open(row):
            self.win.show_overview_page()                     # it is open already: nothing is read again
            return
        if self.win.open_path(row.path):
            self.win.show_overview_page()
        else:
            self.refresh()

    def open_from_file(self):
        chosen, _filter = QFileDialog.getOpenFileName(self, "Open campaign", str(self._folder()), f"SQE campaign (*{CAMPAIGN_EXT})")
        if chosen and self.win.open_path(chosen):
            self.win.show_overview_page()

    def new_campaign(self):
        self.win.new_campaign()
        self.refresh()

    def rename_selected(self):
        row = self.selected()
        if row is None or row.problem:
            return
        name, accepted = QInputDialog.getText(self, "Rename campaign", "Campaign name", text=row.name)
        name = name.strip()
        if not accepted or not name or name == row.name:
            return
        try:
            if self._is_open(row):
                self._rename_open(campaign_files.clean_name(name))
            else:
                campaign_files.rename_campaign(row.path, name)
        except (OSError, ValueError, campaign_files.CampaignFileError) as error:
            self._failed("Could not rename the campaign", error)
        self.library.forget(row.path)
        self.refresh()

    def _rename_open(self, name: str) -> None:
        """The open campaign is renamed in memory and saved, as every change to it is."""
        if self.win.skip_is_running():
            return
        session = self.win.session
        session.state.name = name
        try:
            session.save()
        except OSError:
            pass                        # the window says so; the new name waits in memory like any change that is not saved yet
        self.win.refresh_all()

    def duplicate_selected(self):
        row = self.selected()
        if row is None or row.problem:
            return
        source = row.path
        if self._is_open(row):
            if self.win.skip_is_running():
                return
            session = self.win.session
            try:
                session.save()                                # the copy is of the campaign as it is now
            except OSError:
                self.win.refresh_all()                        # says why; no copy
                return
            source = session.path                             # the save may have gone to a new file
            self.win.refresh_all()
        try:
            copy = campaign_files.duplicate_campaign(source, self._folder())
        except (OSError, ValueError, campaign_files.CampaignFileError) as error:
            self._failed("Could not duplicate the campaign", error)
            return
        self.refresh()
        self.select(copy)

    def delete_selected(self):
        row = self.selected()
        if row is None:
            return
        if self._is_open(row):
            QMessageBox.information(self, "Delete campaign", "The open campaign cannot be deleted. Open another one first.")
            return
        question = (f"Delete the campaign \"{row.name}\"?\n\nIts file {row.path.name} is moved to the folder \"deleted\" in SQE's campaign folder.")
        if QMessageBox.question(self, "Delete campaign", question, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        open_path = None
        if self.win.session.state is not None:
            open_path = self.win.session.path
        try:
            campaign_files.delete_campaign(row.path, self._folder(), open_path)
        except (OSError, campaign_files.CampaignFileError) as error:
            self._failed("Could not delete the campaign", error)
        self.library.forget(row.path)
        self.table.clearSelection()
        self.refresh()

    def _failed(self, title: str, error) -> None:
        QMessageBox.warning(self, title, f"{error}\n\nNothing was lost.")
