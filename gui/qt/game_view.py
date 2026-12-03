"""Game tab: the window as the game console + save slot buttons."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QFontDatabase, QTextCursor
from PyQt6.QtWidgets import (QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                             QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout,
                             QWidget)

from gui.viewmodels import GameViewModel


class CommandLine(QLineEdit):
    """QLineEdit with Up / Down command history from the ViewModel."""

    def __init__(self, vm: GameViewModel, parent=None) -> None:
        super().__init__(parent)
        self._vm = vm

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if event.key() == Qt.Key.Key_Up:
            self.setText(self._vm.previous())
        elif event.key() == Qt.Key.Key_Down:
            self.setText(self._vm.next())
        else:
            super().keyPressEvent(event)


class SavesPanel(QGroupBox):
    def __init__(self, vm: GameViewModel, parent=None) -> None:
        super().__init__("Сейви", parent)
        self._vm = vm
        self.list = QListWidget()
        self.list.setAlternatingRowColors(True)
        self.list.setSpacing(2)
        self.slot = QLineEdit()
        self.slot.setPlaceholderText("назва слота (main)")
        self.save = QPushButton("Зберегти")
        self.load = QPushButton("Завантажити")
        self.cont = QPushButton("Продовжити останній")
        self.delete = QPushButton("Видалити")
        self.folder = QLabel()
        self.folder.setWordWrap(True)
        self.folder.setStyleSheet("color: gray; font-size: 11px;")
        self.folder.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        buttons = QHBoxLayout()
        buttons.addWidget(self.load)
        buttons.addWidget(self.delete)
        save_row = QHBoxLayout()
        save_row.addWidget(self.slot, 1)
        save_row.addWidget(self.save)
        layout = QVBoxLayout(self)
        layout.addWidget(self.cont)
        layout.addWidget(self.list, 1)
        layout.addLayout(buttons)
        layout.addLayout(save_row)
        layout.addWidget(self.folder)

        self.save.clicked.connect(lambda: vm.save(self.slot.text()))
        self.load.clicked.connect(lambda: self._with_selected(vm.load))
        self.delete.clicked.connect(self._delete)
        self.cont.clicked.connect(vm.continue_game)
        self.list.itemDoubleClicked.connect(lambda item: vm.load(item.data(Qt.ItemDataRole.UserRole)))
        self.list.currentItemChanged.connect(self._selected)
        vm.saves_changed.subscribe(self.show_saves)
        vm.mode_changed.subscribe(lambda mode, prompt: self._mode(mode))

    def _with_selected(self, action) -> None:
        item = self.list.currentItem()
        if item is not None:
            action(item.data(Qt.ItemDataRole.UserRole))

    def _selected(self, item) -> None:
        if item is not None and item.data(Qt.ItemDataRole.UserRole) != "autosave":
            self.slot.setText(item.data(Qt.ItemDataRole.UserRole))

    def _delete(self) -> None:
        item = self.list.currentItem()
        if item is None:
            return
        slot = item.data(Qt.ItemDataRole.UserRole)
        if QMessageBox.question(self, "Видалити сейв", f"Видалити сейв '{slot}'?") == \
                QMessageBox.StandardButton.Yes:
            self._vm.delete(slot)

    def _mode(self, mode: str) -> None:
        battle = mode == "battle"
        self.load.setEnabled(not battle)
        self.cont.setEnabled(not battle)
        self.save.setText("Зберегти бій" if battle else "Зберегти")

    def show_saves(self, infos) -> None:
        current = self.list.currentItem().data(Qt.ItemDataRole.UserRole) if self.list.currentItem() else None
        self.list.clear()
        for info in infos:
            kind = {"auto": "автосейв", "manual": "ручний"}.get(info.kind, info.kind)
            text = f"{info.slot}  ·  {kind}\n{info.when}  ·  персонажів: {info.characters}"
            if info.battle:
                text += f"\n⚔ {info.battle}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, info.slot)
            item.setToolTip(str(info.path))
            self.list.addItem(item)
            if info.slot == current:
                self.list.setCurrentItem(item)
        self.folder.setText(f"Тека: {self._vm.ctx.saves.root}")
        self.load.setEnabled(bool(infos) and not self._vm.in_battle)
        self.cont.setEnabled(bool(infos) and not self._vm.in_battle)
        self.delete.setEnabled(bool(infos))


class GameView(QWidget):
    def __init__(self, vm: GameViewModel, parent=None) -> None:
        super().__init__(parent)
        self.vm = vm
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        font.setFamilies(["Menlo", "Consolas", "DejaVu Sans Mono", "Courier New", font.family()])
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.output.setFont(font)
        self.output.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.output.setMaximumBlockCount(5000)
        self.prompt = QLabel(vm.prompt)
        self.input = CommandLine(vm)
        self.input.setPlaceholderText("команда, напр. game start --team c1 --enemies c2")
        self.run = QPushButton("Виконати")
        self.mode = QLabel()
        self.actions = QHBoxLayout()

        line = QHBoxLayout()
        line.addWidget(self.prompt)
        line.addWidget(self.input, 1)
        line.addWidget(self.run)
        console = QWidget()
        left = QVBoxLayout(console)
        left.setContentsMargins(0, 0, 0, 0)
        left.addWidget(self.mode)
        left.addWidget(self.output, 1)
        left.addLayout(self.actions)
        left.addLayout(line)

        self.saves = SavesPanel(vm)
        self.saves.setMinimumWidth(300)
        split = QSplitter()
        split.addWidget(console)
        split.addWidget(self.saves)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        split.setSizes([800, 340])
        self._actions_mode: str | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(split)

        # ViewModel -> View
        vm.console.line_written.subscribe(self.append)
        vm.console.line_replaced.subscribe(self.replace_last)
        vm.console.ask = self.ask
        vm.mode_changed.subscribe(self.show_mode)
        # View -> ViewModel
        self.run.clicked.connect(self.submit)
        self.input.returnPressed.connect(self.submit)

    def submit(self) -> None:
        text = self.input.text()
        self.input.clear()
        self.vm.execute(text)
        self.input.setFocus()

    def append(self, text: str) -> None:
        self.output.appendPlainText(text)
        self.output.moveCursor(QTextCursor.MoveOperation.End)

    def replace_last(self, text: str) -> None:
        cursor = self.output.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.select(QTextCursor.SelectionType.BlockUnderCursor)
        cursor.removeSelectedText()
        self.append(text)

    def ask(self, prompt: str) -> str | None:
        text, ok = QInputDialog.getText(self, "Питання", prompt)
        return text if ok else None

    def show_mode(self, mode: str, prompt: str) -> None:
        self.prompt.setText(prompt)
        battle = mode == "battle"
        self.mode.setText("<b style='color:#c0392b'>⚔ Бій</b> — оберіть дію кнопкою або командою"
                          if battle else "<b>Головне меню</b> — каталог, бій, сейви")
        if mode == self._actions_mode:
            return
        self._actions_mode = mode
        while self.actions.count():
            widget = self.actions.takeAt(0).widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        for action in self.vm.actions:
            button = QPushButton(action.label)
            button.setToolTip(action.command)
            button.clicked.connect(lambda _=False, cmd=action.command: self.vm.execute(cmd))
            self.actions.addWidget(button)
