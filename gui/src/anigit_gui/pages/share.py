"""I1 Sign-in (P0), I2 Publish (P0), I3 Push (P0), I4 Pull (P0), I5 Rejected-push help (P1),
I6 Progress & retry (P1), I7 Ahead/behind (P1), I8 Team members (P1), I9 Team activity (P2),
I10 Offline queue (P1), J5 Layer notes (P2).
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from anigit_gui.fake_backend import FakeBackend
from anigit_gui.dialogs.error_dialog import show_error_dialog
from anigit_gui.core.workers import TaskRunner


class SharingDialog(QDialog):
    """Unified Sharing & Team hub (I1–I10 + J5) reachable from the top bar."""

    state_changed = Signal()
    open_merge_requested = Signal()

    def __init__(
        self,
        backend: FakeBackend,
        runner: TaskRunner,
        initial_tab: int = 0,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.backend = backend
        self.runner = runner
        self.setWindowTitle("Sharing & Team — Backtrack")
        self.setMinimumSize(620, 520)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        hdr = QHBoxLayout()
        title = QLabel("Sharing & Team")
        title.setObjectName("PageTitle")
        hdr.addWidget(title)
        hdr.addStretch(1)
        self.lbl_ahead_behind = QLabel("")
        self.lbl_ahead_behind.setObjectName("InfoBox")
        hdr.addWidget(self.lbl_ahead_behind)
        root.addLayout(hdr)

        # Transfer progress bar (I6)
        self.lbl_prog = QLabel("")
        self.lbl_prog.setObjectName("MutedText")
        self.lbl_prog.setVisible(False)
        root.addWidget(self.lbl_prog)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        self.lbl_toast = QLabel("")
        self.lbl_toast.setWordWrap(True)
        self.lbl_toast.setVisible(False)
        root.addWidget(self.lbl_toast)

        self.tabs = QTabWidget()
        self._build_sync_tab()
        self._build_members_tab()
        self._build_activity_tab()
        self._build_notes_tab()
        root.addWidget(self.tabs, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        footer.addWidget(btn_close)
        root.addLayout(footer)

        self.tabs.setCurrentIndex(initial_tab)
        self.refresh_ui()

    # ------------------------------------------------------------------
    # Tab 0: I1 Sign-in, I2 Publish, I3 Push, I4 Pull, I10 Offline queue
    # ------------------------------------------------------------------
    def _build_sync_tab(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(12)

        # I1 Sign-in card
        si_card = QFrame()
        si_card.setObjectName("Card")
        sil = QVBoxLayout(si_card)
        sil.setContentsMargins(12, 12, 12, 12)
        sil.setSpacing(8)

        lbl_si = QLabel("Team server sign-in (I1)")
        lbl_si.setObjectName("SectionTitle")
        sil.addWidget(lbl_si)

        self.lbl_conn_status = QLabel("")
        self.lbl_conn_status.setWordWrap(True)
        sil.addWidget(self.lbl_conn_status)

        sil.addWidget(QLabel("Server address"))
        self.edit_server = QLineEdit(self.backend.team.get("server_url", ""))
        sil.addWidget(self.edit_server)

        creds = QHBoxLayout()
        u_col = QVBoxLayout()
        u_col.addWidget(QLabel("Username"))
        self.edit_user = QLineEdit(self.backend.team.get("username", "bob.ross"))
        u_col.addWidget(self.edit_user)
        creds.addLayout(u_col)

        p_col = QVBoxLayout()
        p_col.addWidget(QLabel("Password"))
        self.edit_pass = QLineEdit("••••••••")
        self.edit_pass.setEchoMode(QLineEdit.Password)
        p_col.addWidget(self.edit_pass)
        creds.addLayout(p_col)
        sil.addLayout(creds)

        si_btns = QHBoxLayout()
        self.btn_signin = QPushButton("Sign in")
        self.btn_signin.setObjectName("PrimaryButton")
        self.btn_signin.clicked.connect(self._do_signin)
        si_btns.addWidget(self.btn_signin)

        self.btn_signout = QPushButton("Sign out")
        self.btn_signout.clicked.connect(self._do_signout)
        si_btns.addWidget(self.btn_signout)
        si_btns.addStretch(1)
        sil.addLayout(si_btns)
        lay.addWidget(si_card)

        # I2 Publish + I3 Push + I4 Pull card
        sync_card = QFrame()
        sync_card.setObjectName("Card")
        scl = QVBoxLayout(sync_card)
        scl.setContentsMargins(12, 12, 12, 12)
        scl.setSpacing(8)

        lbl_sync = QLabel("Publish, Push & Pull (I2–I5)")
        lbl_sync.setObjectName("SectionTitle")
        scl.addWidget(lbl_sync)

        url_row = QHBoxLayout()
        self.edit_share_url = QLineEdit(self.backend.team.get("server_url", ""))
        self.edit_share_url.setReadOnly(True)
        url_row.addWidget(self.edit_share_url, 1)
        btn_copy = QPushButton("Copy address")
        btn_copy.clicked.connect(self._copy_url)
        url_row.addWidget(btn_copy)
        scl.addLayout(url_row)

        act_row = QHBoxLayout()
        self.btn_publish = QPushButton("Publish project")
        self.btn_publish.clicked.connect(self._do_publish)
        act_row.addWidget(self.btn_publish)

        self.btn_pull = QPushButton("Pull")
        self.btn_pull.clicked.connect(self._do_pull)
        act_row.addWidget(self.btn_pull)

        self.btn_push = QPushButton("Push")
        self.btn_push.setObjectName("PrimaryButton")
        self.btn_push.clicked.connect(self._do_push)
        act_row.addWidget(self.btn_push)
        act_row.addStretch(1)
        scl.addLayout(act_row)
        lay.addWidget(sync_card)

        # I10 Waiting to be pushed list
        q_card = QFrame()
        q_card.setObjectName("Card")
        ql = QVBoxLayout(q_card)
        ql.setContentsMargins(12, 12, 12, 12)
        self.lbl_queue_hdr = QLabel("Waiting to be pushed")
        self.lbl_queue_hdr.setObjectName("SectionTitle")
        ql.addWidget(self.lbl_queue_hdr)
        self.queue_list_layout = QVBoxLayout()
        self.queue_list_layout.setSpacing(6)
        ql.addLayout(self.queue_list_layout)
        lay.addWidget(q_card)

        lay.addStretch(1)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, "Sync & Sign-in")

    # ------------------------------------------------------------------
    # Tab 1: I8 Team Members
    # ------------------------------------------------------------------
    def _build_members_tab(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        lbl = QLabel("Team members (I8)")
        lbl.setObjectName("SectionTitle")
        lay.addWidget(lbl)

        sub = QLabel("Owners can invite or remove teammates and set Read or Write access.")
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        self.members_layout = QVBoxLayout()
        self.members_layout.setSpacing(6)
        lay.addLayout(self.members_layout)

        inv_row = QHBoxLayout()
        self.edit_invite = QLineEdit()
        self.edit_invite.setPlaceholderText("Invite by username or email (e.g. alex@studio.local)")
        inv_row.addWidget(self.edit_invite, 1)

        self.combo_role = QComboBox()
        self.combo_role.addItems(["Write", "Read"])
        inv_row.addWidget(self.combo_role)

        btn_inv = QPushButton("Invite")
        btn_inv.setObjectName("PrimaryButton")
        btn_inv.clicked.connect(self._do_invite)
        inv_row.addWidget(btn_inv)
        lay.addLayout(inv_row)

        lay.addStretch(1)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, "Team members")

    # ------------------------------------------------------------------
    # Tab 2: I9 Team Activity
    # ------------------------------------------------------------------
    def _build_activity_tab(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        lbl = QLabel("Team activity (I9)")
        lbl.setObjectName("SectionTitle")
        lay.addWidget(lbl)

        self.activity_layout = QVBoxLayout()
        self.activity_layout.setSpacing(6)
        lay.addLayout(self.activity_layout)
        lay.addStretch(1)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, "Activity")

    # ------------------------------------------------------------------
    # Tab 3: J5 Layer Notes (advisory, never locks)
    # ------------------------------------------------------------------
    def _build_notes_tab(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        lbl = QLabel("Layer notes (J5)")
        lbl.setObjectName("SectionTitle")
        lay.addWidget(lbl)

        sub = QLabel(
            'Optional "I\'m working on Hair-colour" labels stored on the server. '
            "They warn teammates before merging, but never lock anyone out of a file."
        )
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        self.notes_layout = QVBoxLayout()
        self.notes_layout.setSpacing(6)
        lay.addLayout(self.notes_layout)

        add_row = QHBoxLayout()
        self.combo_note_layer = QComboBox()
        self.combo_note_layer.addItems(self.backend.all_layers[:15])
        add_row.addWidget(self.combo_note_layer)

        self.edit_layer_note = QLineEdit()
        self.edit_layer_note.setPlaceholderText("e.g. I'm working on Hair-colour today")
        add_row.addWidget(self.edit_layer_note, 1)

        btn_add = QPushButton("Post note")
        btn_add.setObjectName("PrimaryButton")
        btn_add.clicked.connect(self._do_add_note)
        add_row.addWidget(btn_add)
        lay.addLayout(add_row)

        lay.addStretch(1)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, "Layer notes")

    # ------------------------------------------------------------------
    # Refresh & Actions
    # ------------------------------------------------------------------
    def _clear(self, lay: QVBoxLayout) -> None:
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def refresh_ui(self) -> None:
        st = self.backend.get_team_state()
        self.lbl_ahead_behind.setText(f"{st.get('ahead', 0)} to push · {st.get('behind', 0)} to pull")
        self.edit_share_url.setText(st.get("server_url", ""))

        if st.get("signed_in"):
            self.lbl_conn_status.setObjectName("SuccessBox")
            self.lbl_conn_status.setText(f"Connected as {st['username']} on {st['server_url']}")
            self.btn_signout.setEnabled(True)
        else:
            self.lbl_conn_status.setObjectName("WarningBox")
            self.lbl_conn_status.setText("Not connected. Sign in to publish, push, and pull. Local history works without it.")
            self.btn_signout.setEnabled(False)
        self.lbl_conn_status.style().unpolish(self.lbl_conn_status)
        self.lbl_conn_status.style().polish(self.lbl_conn_status)

        # Queued pushes
        self._clear(self.queue_list_layout)
        q = st.get("queued_pushes", [])
        self.lbl_queue_hdr.setText(f"Waiting to be pushed ({len(q)})")
        if not q:
            lbl = QLabel("All local versions are synced with the server.")
            lbl.setObjectName("MutedText")
            self.queue_list_layout.addWidget(lbl)
        else:
            for item in q:
                lbl = QLabel(f"• {item['id']} — {item['note']} ({item['author']}, {item['timestamp']})")
                lbl.setWordWrap(True)
                self.queue_list_layout.addWidget(lbl)

        # Members
        self._clear(self.members_layout)
        for m in st.get("members", []):
            card = QFrame()
            card.setObjectName("Card")
            row = QHBoxLayout(card)
            row.setContentsMargins(10, 8, 10, 8)
            row.addWidget(QLabel(f"{m['name']} ({m['username']})"), 1)

            role_box = QComboBox()
            role_box.addItems(["Owner", "Write", "Read"])
            role_box.setCurrentText(m["role"])
            uname = m["username"]
            role_box.currentTextChanged.connect(lambda r, u=uname: self._update_role(u, r))
            row.addWidget(role_box)

            if m["role"] != "Owner":
                btn_rm = QPushButton("Remove")
                btn_rm.clicked.connect(lambda _c=False, u=uname: self._remove_member(u))
                row.addWidget(btn_rm)
            self.members_layout.addWidget(card)

        # Activity
        self._clear(self.activity_layout)
        for act in st.get("activity", []):
            card = QFrame()
            card.setObjectName("Card")
            al = QVBoxLayout(card)
            al.setContentsMargins(10, 8, 10, 8)
            lbl_a = QLabel(f"{act['author']} {act['action']} — {act['timestamp']}")
            lbl_a.setObjectName("SubTitle")
            lbl_a.setWordWrap(True)
            al.addWidget(lbl_a)
            if act.get("note"):
                lbl_n = QLabel(f'Note: "{act["note"]}"')
                lbl_n.setObjectName("MutedText")
                lbl_n.setWordWrap(True)
                al.addWidget(lbl_n)
            self.activity_layout.addWidget(card)

        # Layer notes
        self._clear(self.notes_layout)
        for ln in st.get("layer_notes", []):
            card = QFrame()
            card.setObjectName("Card")
            nl = QVBoxLayout(card)
            nl.setContentsMargins(10, 8, 10, 8)
            lbl_l = QLabel(f"{ln['layer']} — {ln['author']} ({ln['updated']})")
            lbl_l.setObjectName("SubTitle")
            nl.addWidget(lbl_l)
            lbl_t = QLabel(ln["note"])
            lbl_t.setWordWrap(True)
            nl.addWidget(lbl_t)
            self.notes_layout.addWidget(card)

    def _set_busy(self, busy: bool, pct: int = 0, msg: str = "") -> None:
        self.progress.setVisible(busy)
        self.lbl_prog.setVisible(busy)
        self.progress.setValue(pct)
        self.lbl_prog.setText(msg)

    def _show_toast(self, text: str, kind: str = "SuccessBox") -> None:
        self.lbl_toast.setObjectName(kind)
        self.lbl_toast.setText(text)
        self.lbl_toast.style().unpolish(self.lbl_toast)
        self.lbl_toast.style().polish(self.lbl_toast)
        self.lbl_toast.setVisible(True)

    def _copy_url(self) -> None:
        QGuiApplication.clipboard().setText(self.edit_share_url.text())
        self._show_toast("Copied project server address to clipboard.", "InfoBox")

    def _do_signin(self) -> None:
        self._set_busy(True, 10, "Signing in...")
        self.runner.run(
            self.backend.sign_in,
            self.edit_server.text(),
            self.edit_user.text(),
            self.edit_pass.text(),
            label="Signing in...",
            on_progress=lambda p, m: self._set_busy(True, p, m),
            on_success=lambda _s: self._finish_op("Signed in to team server."),
            on_error=lambda exc: self._fail_op(exc, self._do_signin),
        )

    def _do_signout(self) -> None:
        self.backend.sign_out()
        self.refresh_ui()
        self.state_changed.emit()
        self._show_toast("Signed out. Local history still works offline.", "InfoBox")

    def _do_publish(self) -> None:
        self._set_busy(True, 10, "Publishing project...")
        self.runner.run(
            self.backend.publish_project,
            label="Publishing project...",
            on_progress=lambda p, m: self._set_busy(True, p, m),
            on_success=lambda res: self._finish_op(
                f"Project published! Share this address with teammates: {res['share_url']}"
            ),
            on_error=lambda exc: self._fail_op(exc, self._do_publish),
        )

    def _do_push(self) -> None:
        self._set_busy(True, 10, "Pushing versions...")
        self.runner.run(
            self.backend.push,
            label="Pushing to server...",
            on_progress=lambda p, m: self._set_busy(True, p, m),
            on_success=lambda res: self._finish_op(
                f"Push finished: {res['pushed_count']} version(s) sent to '{res['branch']}'. Your team can pull them now."
            ),
            on_error=lambda exc: self._fail_op(exc, self._do_push, on_pull_now=self._do_pull),
        )

    def _do_pull(self) -> None:
        self._set_busy(True, 10, "Pulling versions...")
        self.runner.run(
            self.backend.pull,
            label="Pulling from server...",
            on_progress=lambda p, m: self._set_busy(True, p, m),
            on_success=self._on_pull_done,
            on_error=lambda exc: self._fail_op(exc, self._do_pull),
        )

    def _on_pull_done(self, res: dict) -> None:
        self._set_busy(False)
        self.refresh_ui()
        self.state_changed.emit()
        kind = "WarningBox" if res["merge_needed"] else "SuccessBox"
        self._show_toast(res["message"], kind)
        if res["merge_needed"]:
            self.open_merge_requested.emit()

    def _do_invite(self) -> None:
        self.runner.run(
            self.backend.invite_member,
            self.edit_invite.text(),
            self.combo_role.currentText(),
            label="Inviting member...",
            on_success=lambda _m: (self.edit_invite.clear(), self._finish_op("Teammate invited.")),
            on_error=lambda exc: self._fail_op(exc, self._do_invite),
        )

    def _update_role(self, username: str, role: str) -> None:
        self.runner.run(
            self.backend.update_member_role,
            username,
            role,
            label="Updating permissions...",
            on_success=lambda _m: self._finish_op(f"Updated {username} to {role}."),
            on_error=lambda exc: self._fail_op(exc, lambda: self._update_role(username, role)),
        )

    def _remove_member(self, username: str) -> None:
        self.runner.run(
            self.backend.remove_member,
            username,
            label="Removing member...",
            on_success=lambda _m: self._finish_op(f"Removed {username}."),
            on_error=lambda exc: self._fail_op(exc, lambda: self._remove_member(username)),
        )

    def _do_add_note(self) -> None:
        txt = self.edit_layer_note.text().strip()
        if not txt:
            return
        self.runner.run(
            self.backend.add_layer_note,
            self.combo_note_layer.currentText(),
            txt,
            label="Saving layer note...",
            on_success=lambda _n: (self.edit_layer_note.clear(), self._finish_op("Layer note posted.")),
            on_error=lambda exc: self._fail_op(exc, self._do_add_note),
        )

    def _finish_op(self, msg: str) -> None:
        self._set_busy(False)
        self.refresh_ui()
        self.state_changed.emit()
        self._show_toast(msg, "SuccessBox")

    def _fail_op(self, exc: Exception, retry_fn, on_pull_now=None) -> None:
        self._set_busy(False)
        show_error_dialog(self, exc, on_retry=retry_fn, on_pull_now=on_pull_now)
