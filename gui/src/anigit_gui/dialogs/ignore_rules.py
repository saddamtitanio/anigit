"""A5 — Ignore Rules Editor (P1)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.fake_backend import FakeBackend
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.core.workers import TaskRunner


class IgnoreRulesDialog(QDialog):
    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self.setWindowTitle("Ignored files — Backtrack")
        self.setMinimumSize(440, 380)

        root = QVBoxLayout(self)
        root.setSpacing(10)
        root.setContentsMargins(20, 20, 20, 20)

        title = QLabel("Ignored files")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        sub = QLabel("Backtrack skips these files when looking for changes (such as Krita backup files).")
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        root.addWidget(sub)

        self.list_rules = QListWidget()
        self.list_rules.setAccessibleName("Ignored file rules")
        for rule in backend.ignore_rules:
            self.list_rules.addItem(rule)
        root.addWidget(self.list_rules, 1)

        rem_row = QHBoxLayout()
        btn_remove = QPushButton("Remove selected rule")
        btn_remove.clicked.connect(self._remove_selected)
        rem_row.addWidget(btn_remove)
        rem_row.addStretch(1)
        root.addLayout(rem_row)

        root.addWidget(QLabel("Add a rule (use * to match any characters, e.g. *.bak)"))
        add_row = QHBoxLayout()
        self.edit_rule = QLineEdit()
        self.edit_rule.setPlaceholderText("e.g. *.bak or temp/")
        self.edit_rule.returnPressed.connect(self._add_rule)
        add_row.addWidget(self.edit_rule, 1)
        btn_add = QPushButton("Add")
        btn_add.clicked.connect(self._add_rule)
        add_row.addWidget(btn_add)
        root.addLayout(add_row)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        self.btn_save = QPushButton("Save rules")
        self.btn_save.setObjectName("PrimaryButton")
        self.btn_save.clicked.connect(self._save)
        btn_row.addWidget(self.btn_save)
        root.addLayout(btn_row)

    def _add_rule(self) -> None:
        txt = self.edit_rule.text().strip()
        if txt:
            self.list_rules.addItem(txt)
            self.edit_rule.clear()

    def _remove_selected(self) -> None:
        row = self.list_rules.currentRow()
        if row >= 0:
            self.list_rules.takeItem(row)

    def _save(self) -> None:
        rules = [self.list_rules.item(i).text() for i in range(self.list_rules.count())]
        self.btn_save.setEnabled(False)
        self.runner.run(
            self.backend.update_ignore_rules,
            rules,
            label="Saving ignore rules...",
            on_success=lambda _r: self.accept(),
            on_error=self._on_error,
        )

    def _on_error(self, exc: Exception) -> None:
        self.btn_save.setEnabled(True)
        show_error_dialog(self, exc, on_retry=self._save)
