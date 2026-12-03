"""Catalog tab: a scrolling list of character cards + a details panel."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar,
                             QPushButton,
                             QScrollArea, QSplitter, QVBoxLayout, QWidget)

from gui.viewmodels import CardItem, CatalogViewModel
from gui.viewmodels.catalog import SORTS, SOURCES

from . import worker
from .widgets import CardWidget, portrait_pixmap


class DetailsPanel(QFrame):
    def __init__(self, vm: CatalogViewModel, parent=None) -> None:
        super().__init__(parent)
        self._vm = vm
        self._item: CardItem | None = None
        self.setMinimumWidth(300)
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text = QLabel("Оберіть картку зліва.")
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.add = QPushButton("Додати до моїх персонажів")
        self.add.setEnabled(False)
        self.add.clicked.connect(self._add)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self.text)
        layout = QVBoxLayout(self)
        layout.addWidget(self.picture)
        layout.addWidget(scroll, 1)
        layout.addWidget(self.add)

    def show_item(self, item: CardItem | None) -> None:
        self._item = item
        if item is None:
            self.picture.clear()
            self.text.setText("Оберіть картку зліва.")
            self.add.setEnabled(False)
            return
        self.picture.setPixmap(portrait_pixmap(item, 160))
        rows = "".join(f"<tr><td style='color:gray;padding-right:8px'>{k}</td><td>{v}</td></tr>"
                       for k, v in self._vm.details(item)[1:])
        description = f"<p>{item.card.description}</p>" if item.card.description else ""
        self.text.setText(f"<h2 style='color:{item.card.element_color}'>{item.name}</h2>"
                          f"<table>{rows}</table>{description}")
        self.add.setEnabled(item.source == "database" and not self._vm.busy)

    def _add(self) -> None:
        if self._item is not None:
            self._vm.add_to_catalog(self._item)


class CatalogView(QWidget):
    def __init__(self, vm: CatalogViewModel, parent=None) -> None:
        super().__init__(parent)
        self.vm = vm
        self._cards: list[CardWidget] = []
        self._selected: CardItem | None = None
        self._task = None

        self.source = QComboBox()
        for key, label in SOURCES.items():
            self.source.addItem(label, key)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Пошук: ім'я, стихія, зброя, регіон…")
        self.search.setClearButtonEnabled(True)
        self.sort = QComboBox()
        for key, label in SORTS.items():
            self.sort.addItem(label, key)
        self.reload = QPushButton("Оновити")
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(220)
        self.progress.hide()

        top = QHBoxLayout()
        top.addWidget(self.source)
        top.addWidget(self.search, 1)
        top.addWidget(self.sort)
        top.addWidget(self.reload)
        top.addWidget(self.progress)

        self.list_host = QWidget()
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setSpacing(8)
        self.list_layout.addStretch(1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.list_host)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setMinimumWidth(420)

        self.details = DetailsPanel(vm)
        split = QSplitter()
        split.addWidget(self.scroll)
        split.addWidget(self.details)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([680, 460])

        self.status = QLabel()
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(split, 1)
        layout.addWidget(self.status)

        # View -> ViewModel
        self.source.currentIndexChanged.connect(lambda: self._source_changed())
        self.search.textChanged.connect(vm.set_filter)
        self.sort.currentIndexChanged.connect(lambda: vm.set_sort(self.sort.currentData()))
        self.reload.clicked.connect(self.load)
        # ViewModel -> View
        vm.cards_changed.subscribe(self.show_cards)
        vm.status_changed.subscribe(self.status.setText)
        vm.busy_changed.subscribe(self._busy)
        vm.offline_offered.subscribe(self._offer_offline)

    def _offer_offline(self, error) -> None:
        answer = QMessageBox.question(
            self, "База недоступна",
            f"Не вдалося завантажити базу персонажів:\n{error}\n\n"
            "Перейти в офлайн-режим із вбудованими зразками?")
        if answer == QMessageBox.StandardButton.Yes:
            self.vm.go_offline()
            self.load()

    def _source_changed(self) -> None:
        source = self.source.currentData()
        self.vm.set_source(source)
        if source == "database" and not self.vm.visible and not self.vm.busy:
            self.load()

    def load(self) -> None:
        if self.vm.source == "mine":
            self.vm.reload_mine()
            return
        if self.vm.busy:
            return
        self.vm.begin_load()
        self._task = worker.Task(self.vm.fetch_database)
        self._task.signals.progress.connect(self._progress)
        self._task.signals.done.connect(self.vm.show)
        self._task.signals.failed.connect(self.vm.fail)
        worker.start(self._task)

    def _progress(self, index: int, total: int, slug: str) -> None:
        self.progress.setMaximum(total)
        self.progress.setValue(index)
        self.progress.setFormat(f"{slug} %v/%m")

    def _busy(self, busy: bool) -> None:
        self.progress.setVisible(busy)
        self.reload.setEnabled(not busy)
        self.details.add.setEnabled(not busy and self._selected is not None
                                    and self._selected.source == "database")

    def show_cards(self, items: list[CardItem]) -> None:
        for card in self._cards:
            card.setParent(None)
            card.deleteLater()
        self._cards = []
        for item in items:
            card = CardWidget(item)
            card.clicked.connect(self.select)
            self.list_layout.insertWidget(self.list_layout.count() - 1, card)
            self._cards.append(card)
        keep = next((i for i in items if self._selected and i.key == self._selected.key), None)
        self.select(keep or (items[0] if items else None))

    def select(self, item: CardItem | None) -> None:
        self._selected = item
        for card in self._cards:
            card.set_selected(item is not None and card.item.key == item.key)
        self.details.show_item(item)
