"""The ONLY way the GUI talks to the local backend (commit, restore, merge, sync...).

Currently backed by FakeBackend for Wizard of Oz testing until the real backend is wired up.
"""

from anigit_gui.fake_backend import BackendError, FakeBackend, PendingChange

__all__ = ["BackendError", "FakeBackend", "PendingChange"]
