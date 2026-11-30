"""Simulated backend for Backtrack (Wizard of Oz prototype).

No real .kra parsing, no real AI embeddings, no real network.
Every screen calls methods on FakeBackend through the background worker runner
so progress indicators and unified error dialogs (K5) are exercised.
"""

from __future__ import annotations

import copy
import json
import os
import random
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional


def _get_data_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "anigit_gui" / "resources" / "fake_data"
    return Path(__file__).parent / "resources" / "fake_data"


def _get_settings_file() -> Path:
    if getattr(sys, "frozen", False):
        user_dir = Path.home() / ".backtrack_sim"
        user_dir.mkdir(parents=True, exist_ok=True)
        return user_dir / "sim_settings.json"
    return _get_data_dir() / ".sim_settings.json"


DATA_DIR = _get_data_dir()
SETTINGS_FILE = _get_settings_file()

ProgressCallback = Optional[Callable[[int, str], None]]


class BackendError(Exception):
    """Structured error surfaced through the unified K5 error dialog."""

    def __init__(
        self,
        title: str,
        what_went_wrong: str,
        what_to_do: str,
        retryable: bool = True,
        code: str = "BACKEND_ERROR",
        nearest_good_id: Optional[str] = None,
        extra: Optional[dict] = None,
    ) -> None:
        super().__init__(what_went_wrong)
        self.title = title
        self.what_went_wrong = what_went_wrong
        self.what_to_do = what_to_do
        self.retryable = retryable
        self.code = code
        self.nearest_good_id = nearest_good_id
        self.extra = extra or {}


@dataclass
class PendingChange:
    name: str
    change: str  # added | removed | redrawn | renamed | settings changed


class FakeBackend:
    """In-memory simulated Backtrack engine with latency and failure injection."""

    def __init__(self) -> None:
        self._rng = random.Random()
        self.call_count = 0
        self.random_failure_rate = 0.125  # ~1 in 8 calls
        self.random_failures_enabled = False
        self.fail_next_call = False

        # Network / facilitator simulation flags
        self.offline = False
        self.simulate_rejected_push = False
        self.woz_round: Optional[int] = None  # None = normal query matching; 1..5 = scripted WoZ round
        self.unsaved_krita_warning = True  # C3 banner
        self.local_ai_model = "all-MiniLM-L6-v2 (Local, 85 MB)"
        self.local_ai_ready = True

        # Project state
        self.project_name = "Mochi Cat Walk Cycle"
        self.project_folder = str(Path.home() / "Animations" / "MochiCatWalk")
        self.kra_file = "mochi-cat-walk.kra"
        self.kra_missing = False
        self.author_name = "Bob Ross"
        self.text_scale = 100  # 100..200
        self.ignore_rules = ["file.kra~", "*.tmp", "autosave/", ".DS_Store", "Thumbs.db"]
        self.recent_projects = [
            {
                "name": "Mochi Cat Walk Cycle",
                "kra_file": "mochi-cat-walk.kra",
                "folder": str(Path.home() / "Animations" / "MochiCatWalk"),
                "branch": "main",
                "last_opened": "Opened today",
            },
            {
                "name": "Intro Shot 04",
                "kra_file": "intro-shot-04.kra",
                "folder": str(Path.home() / "Animations" / "IntroShot04"),
                "branch": "main",
                "last_opened": "Opened 3 days ago",
            },
            {
                "name": "Background Loop",
                "kra_file": "bg-loop.kra",
                "folder": str(Path.home() / "Animations" / "BgLoop"),
                "branch": "sky-pass",
                "last_opened": "Opened 12 days ago",
            },
        ]

        # Seed working-tree changes (includes default Krita layer names to trigger commit-box tip)
        self.pending_changes: list[dict] = [
            {"name": "Hair-linework", "change": "redrawn"},
            {"name": "Shading", "change": "added"},
            {"name": "Layer 12", "change": "redrawn"},
            {"name": "Layer 13", "change": "settings changed"},
        ]
        self.queued_pushes: list[dict] = [
            {"id": "v18", "note": "Redrew the hair outline", "author": "Bob Ross", "timestamp": "Today, 09:20"},
            {"id": "v17", "note": "Longer hair, auburn colour", "author": "Mina (Teammate A)", "timestamp": "Yesterday, 16:45"},
        ]

        # All 28 layers in the simulated Mochi Cat Walk Cycle .kra file
        self.all_layers: list[str] = [
            "Hair-linework", "Hair-colour", "Hair-back", "Hair-highlights",
            "Eyes", "Eyes-blink", "Eyebrows", "Mouth",
            "Face-linework", "Face-colour", "Ears-linework", "Ears-colour",
            "Body-linework", "Body-colour", "Tail", "Paws", "Legs", "Walk-arc",
            "Scarf", "Shading", "Highlights", "Background-sky", "Background-clouds",
            "Background-hills", "Old-sketch", "Layer 12", "Layer 13", "Layer 14",
        ]

        self.commits: list[dict] = []
        self.branches: dict = {}
        self.team: dict = {}
        self.search_data: dict = {}

        self._load_seed_data()
        self._load_persisted_settings()

    # ------------------------------------------------------------------
    # Data loading & persistence (L2)
    # ------------------------------------------------------------------
    def _load_seed_data(self) -> None:
        with open(DATA_DIR / "commits.json", "r", encoding="utf-8") as f:
            self.commits = json.load(f)
        with open(DATA_DIR / "branches.json", "r", encoding="utf-8") as f:
            self.branches = json.load(f)
        with open(DATA_DIR / "team.json", "r", encoding="utf-8") as f:
            self.team = json.load(f)
        with open(DATA_DIR / "search_results.json", "r", encoding="utf-8") as f:
            self.search_data = json.load(f)

    def _load_persisted_settings(self) -> None:
        if not SETTINGS_FILE.exists():
            return
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            self.author_name = saved.get("author_name", self.author_name)
            self.text_scale = int(saved.get("text_scale", self.text_scale))
            if "server_url" in saved:
                self.team["server_url"] = saved["server_url"]
            if "ignore_rules" in saved:
                self.ignore_rules = saved["ignore_rules"]
            if "recent_projects" in saved:
                self.recent_projects = saved["recent_projects"]
        except Exception:
            pass

    def save_persisted_settings(self) -> None:
        payload = {
            "author_name": self.author_name,
            "text_scale": self.text_scale,
            "server_url": self.team.get("server_url", ""),
            "ignore_rules": self.ignore_rules,
            "recent_projects": self.recent_projects[:10],
        }
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except Exception:
            pass

    def reset_session(self) -> None:
        """Facilitator helper: reset simulated history back to initial seed."""
        self._load_seed_data()
        self.offline = False
        self.simulate_rejected_push = False
        self.fail_next_call = False
        self.woz_round = None
        self.unsaved_krita_warning = True
        self.pending_changes = [
            {"name": "Hair-linework", "change": "redrawn"},
            {"name": "Shading", "change": "added"},
            {"name": "Layer 12", "change": "redrawn"},
            {"name": "Layer 13", "change": "settings changed"},
        ]

    # ------------------------------------------------------------------
    # Latency & failure simulation
    # ------------------------------------------------------------------
    def _simulate_work(
        self,
        label: str,
        on_progress: ProgressCallback = None,
        min_s: float = 0.30,
        max_s: float = 0.75,
        allow_random_fail: bool = True,
        requires_network: bool = False,
    ) -> None:
        self.call_count += 1
        duration = self._rng.uniform(min_s, max_s)
        steps = 5
        for i in range(1, steps + 1):
            if on_progress:
                on_progress(int((i / steps) * 90), label)
            time.sleep(duration / steps)

        if requires_network and self.offline:
            raise BackendError(
                title="You are offline",
                what_went_wrong="Backtrack could not reach the team server because the connection is currently offline.",
                what_to_do="Your local work is safe on this computer. Reconnect to the internet and press Retry, or keep working offline.",
                retryable=True,
                code="OFFLINE",
            )

        if self.fail_next_call:
            self.fail_next_call = False
            raise BackendError(
                title="Operation could not finish",
                what_went_wrong=f"Simulated interruption while running: {label}.",
                what_to_do="Nothing was lost or overwritten. Press Retry to run the step again.",
                retryable=True,
                code="INJECTED_FAILURE",
            )

        if allow_random_fail and self.random_failures_enabled and self.woz_round is None:
            if self._rng.random() < self.random_failure_rate:
                raise BackendError(
                    title="Temporary busy error",
                    what_went_wrong=f"The project history was briefly locked while running: {label}.",
                    what_to_do="Wait a moment and press Retry. Your Krita file and history were not modified.",
                    retryable=True,
                    code="TRANSIENT_LOCK",
                )

        if on_progress:
            on_progress(100, "Done")

    # ------------------------------------------------------------------
    # A. Project Setup
    # ------------------------------------------------------------------
    def create_project(
        self,
        kra_path: str,
        author_name: str,
        on_progress: ProgressCallback = None,
    ) -> dict:
        self._simulate_work("Creating Backtrack project...", on_progress, 0.35, 0.7)
        p = Path(kra_path)
        self.kra_file = p.name if p.name else "untitled.kra"
        self.project_folder = str(p.parent) if str(p.parent) not in ("", ".") else self.project_folder
        self.project_name = p.stem.replace("-", " ").replace("_", " ").title() or "New Animation"
        self.author_name = author_name.strip() or self.author_name
        self.recent_projects.insert(
            0,
            {
                "name": self.project_name,
                "kra_file": self.kra_file,
                "folder": self.project_folder,
                "branch": "main",
                "last_opened": "Opened just now",
            },
        )
        self.save_persisted_settings()
        return {
            "project_name": self.project_name,
            "folder": self.project_folder,
            "kra_file": self.kra_file,
            "author": self.author_name,
        }

    def check_folder_has_project(self, folder_or_file: str) -> bool:
        lower = folder_or_file.lower()
        return "mochi" in lower or "existing" in lower or "walk" in lower

    def open_project(self, folder: str, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work("Opening project history...", on_progress, 0.3, 0.65)
        for proj in self.recent_projects:
            if proj["folder"] == folder or proj["name"] == folder:
                self.project_name = proj["name"]
                self.kra_file = proj["kra_file"]
                self.project_folder = proj["folder"]
                proj["last_opened"] = "Opened just now"
                self.save_persisted_settings()
                return copy.deepcopy(proj)
        self.project_folder = folder
        self.project_name = Path(folder).name or "Mochi Cat Walk Cycle"
        return {
            "name": self.project_name,
            "kra_file": self.kra_file,
            "folder": self.project_folder,
            "branch": self.branches.get("current_branch", "main"),
        }

    def clone_project(
        self,
        server_url: str,
        username: str,
        password: str,
        dest_folder: str,
        on_progress: ProgressCallback = None,
    ) -> dict:
        if not server_url.strip():
            raise BackendError(
                "Missing server address",
                "No project server address was entered.",
                "Paste the server address shared by your team lead and try again.",
                retryable=False,
            )
        self._simulate_work("Downloading project versions...", on_progress, 0.6, 1.0, requires_network=True)
        self.team["server_url"] = server_url.strip()
        self.team["signed_in"] = True
        self.team["username"] = username.strip() or self.team["username"]
        self.project_folder = dest_folder.strip() or self.project_folder
        self.save_persisted_settings()
        return {
            "folder": self.project_folder,
            "versions_downloaded": len(self.commits),
            "size_mb": 29,
        }

    def update_project_settings(
        self,
        folder: str,
        author_name: str,
        server_url: str,
        text_scale: int,
        on_progress: ProgressCallback = None,
    ) -> dict:
        self._simulate_work("Saving project settings...", on_progress, 0.25, 0.45, allow_random_fail=False)
        self.project_folder = folder.strip() or self.project_folder
        self.author_name = author_name.strip() or self.author_name
        self.team["server_url"] = server_url.strip()
        self.text_scale = max(100, min(200, int(text_scale)))
        self.save_persisted_settings()
        return self.get_project_settings()

    def get_project_settings(self) -> dict:
        return {
            "project_name": self.project_name,
            "folder": self.project_folder,
            "kra_file": self.kra_file,
            "author_name": self.author_name,
            "server_url": self.team.get("server_url", ""),
            "signed_in": self.team.get("signed_in", False),
            "username": self.team.get("username", ""),
            "text_scale": self.text_scale,
            "ignore_rules": list(self.ignore_rules),
            "local_ai_model": self.local_ai_model,
            "local_ai_ready": self.local_ai_ready,
        }

    def update_ignore_rules(self, rules: list[str], on_progress: ProgressCallback = None) -> list[str]:
        self._simulate_work("Updating ignore rules...", on_progress, 0.25, 0.45, allow_random_fail=False)
        self.ignore_rules = [r.strip() for r in rules if r.strip()]
        self.save_persisted_settings()
        return list(self.ignore_rules)

    def relink_kra(self, new_path: str, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work("Verifying .kra file...", on_progress, 0.3, 0.55)
        p = Path(new_path)
        self.kra_file = p.name or self.kra_file
        self.project_folder = str(p.parent) if str(p.parent) not in ("", ".") else self.project_folder
        self.kra_missing = False
        return {"kra_file": self.kra_file, "folder": self.project_folder}

    # ------------------------------------------------------------------
    # C. Commit & Changes
    # ------------------------------------------------------------------
    def get_pending_changes(self, on_progress: ProgressCallback = None) -> list[dict]:
        self._simulate_work("Checking Krita file for changes...", on_progress, 0.2, 0.45, allow_random_fail=False)
        return copy.deepcopy(self.pending_changes)

    def simulate_new_krita_edit(self) -> list[dict]:
        """Facilitator helper: make new unsaved/uncommitted layer changes appear."""
        self.pending_changes = [
            {"name": "Hair-colour", "change": "redrawn"},
            {"name": "Eyes", "change": "redrawn"},
            {"name": "Layer 12", "change": "added"},
            {"name": "Walk-arc", "change": "settings changed"},
        ]
        self.unsaved_krita_warning = False
        return copy.deepcopy(self.pending_changes)

    def create_commit(self, note: str, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work("Saving snapshot to Backtrack history...", on_progress, 0.35, 0.75)
        current_branch = self.branches["current_branch"]
        branch_obj = next(b for b in self.branches["local"] if b["name"] == current_branch)
        next_num = len(self.commits) + 1
        new_id = f"v{next_num}"
        short_id = f"{self._rng.randint(0x100000, 0xFFFFFF):06x}"
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

        layers = copy.deepcopy(self.pending_changes) if self.pending_changes else [
            {"name": "Hair-linework", "change": "redrawn"}
        ]
        parent_commit = self.get_commit_sync(branch_obj["head"])
        visual = copy.deepcopy(parent_commit["visual"]) if parent_commit else {
            "frame": 12,
            "hair_color": "#8B3A2B",
            "hair_style": "long",
            "bg_color": "#CFE8FF",
            "shading": True,
            "eyes_open": True,
            "walk_phase": 3,
            "outline_thick": True,
            "diff_regions": [[120, 45, 160, 110]],
        }
        visual["frame"] = (visual.get("frame", 12) % 24) + 1
        visual["walk_phase"] = (visual.get("walk_phase", 0) + 1) % 4

        new_commit = {
            "id": new_id,
            "short_id": short_id,
            "branch": current_branch,
            "parents": [branch_obj["head"]],
            "author": self.author_name,
            "timestamp": now_str,
            "days_ago": 0,
            "note": note.strip(),
            "damaged": False,
            "changed_layers": layers,
            "visual": visual,
            "alt_text": (
                f"Frame {visual['frame']} — committed by {self.author_name} on {current_branch}. "
                f"Changed layers: {', '.join(l['name'] for l in layers)}."
            ),
        }
        self.commits.insert(0, new_commit)
        branch_obj["head"] = new_id
        branch_obj["updated"] = "Just now"
        branch_obj["commit_count"] = branch_obj.get("commit_count", 0) + 1
        self.pending_changes = []
        self.unsaved_krita_warning = False
        self.team["ahead"] = self.team.get("ahead", 0) + 1
        self.queued_pushes.insert(
            0,
            {
                "id": new_id,
                "note": new_commit["note"] or "(No note)",
                "author": self.author_name,
                "timestamp": "Just now",
            },
        )
        return copy.deepcopy(new_commit)

    def edit_commit_note(self, commit_id: str, new_note: str, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work("Updating commit note and local search index...", on_progress, 0.3, 0.55)
        for c in self.commits:
            if c["id"] == commit_id:
                c["note"] = new_note.strip()
                return copy.deepcopy(c)
        raise BackendError("Version not found", f"Could not find version {commit_id}.", "Refresh the timeline and try again.")

    # ------------------------------------------------------------------
    # D. Timeline & Preview
    # ------------------------------------------------------------------
    def list_commits(
        self,
        branch: Optional[str] = None,
        author: Optional[str] = None,
        layer: Optional[str] = None,
        date_days: Optional[int] = None,
        on_progress: ProgressCallback = None,
    ) -> list[dict]:
        self._simulate_work("Loading timeline...", on_progress, 0.2, 0.4, allow_random_fail=False)
        results = []
        for c in self.commits:
            if branch and branch != "All branches" and c.get("branch") != branch:
                continue
            if author and author != "All authors" and c.get("author") != author:
                continue
            if layer and layer != "All layers":
                if not any(l["name"] == layer for l in c.get("changed_layers", [])):
                    continue
            if date_days is not None and c.get("days_ago", 0) > date_days:
                continue
            results.append(copy.deepcopy(c))
        return results

    def get_commit_sync(self, commit_id: str) -> Optional[dict]:
        for c in self.commits:
            if c["id"] == commit_id:
                return copy.deepcopy(c)
        return None

    def get_commit(self, commit_id: str, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work("Loading version preview...", on_progress, 0.2, 0.45, allow_random_fail=False)
        c = self.get_commit_sync(commit_id)
        if not c:
            raise BackendError("Version not found", f"Version {commit_id} does not exist.", "Choose another version from the timeline.")
        return c

    # ------------------------------------------------------------------
    # E. Compare
    # ------------------------------------------------------------------
    def compare_commits(self, id_a: str, id_b: str, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work("Comparing layer differences...", on_progress, 0.25, 0.55)
        ca = self.get_commit_sync(id_a)
        cb = self.get_commit_sync(id_b)
        if not ca or not cb:
            raise BackendError("Cannot compare", "One of the selected versions could not be loaded.", "Pick two valid versions from the dropdowns.")
        diffs = []
        seen = set()
        for l in cb.get("changed_layers", []):
            diffs.append({"name": l["name"], "change": l["change"]})
            seen.add(l["name"])
        for l in ca.get("changed_layers", []):
            if l["name"] not in seen:
                diffs.append({"name": l["name"], "change": "differs from A"})
        return {"commit_a": ca, "commit_b": cb, "layer_diffs": diffs}

    # ------------------------------------------------------------------
    # F. Restore
    # ------------------------------------------------------------------
    def restore_commit(self, commit_id: str, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work("Checking version integrity and writing restored .kra...", on_progress, 0.4, 0.85)
        c = self.get_commit_sync(commit_id)
        if not c:
            raise BackendError("Version not found", f"Could not find version {commit_id}.", "Pick another version from the timeline.")
        if c.get("damaged"):
            nearest_id = c.get("nearest_good_id", "v10")
            nearest = self.get_commit_sync(nearest_id)
            nearest_label = f"{nearest['id']} — {nearest['note'] or 'No note'} ({nearest['timestamp']})" if nearest else nearest_id
            raise BackendError(
                title="This version is damaged",
                what_went_wrong=f"Version {c['id']} could not be restored. {c.get('damage_reason', 'Some layer files are missing.')}",
                what_to_do=f"Your current file was not touched. You can restore the nearest good version ({nearest_label}) or run Check project.",
                retryable=False,
                code="DAMAGED_VERSION",
                nearest_good_id=nearest_id,
                extra={"nearest_label": nearest_label},
            )
        stem = Path(self.kra_file).stem
        out_name = f"{stem} (from {c['id']}).kra"
        out_path = str(Path(self.project_folder) / out_name)
        return {
            "commit": c,
            "output_path": out_path,
            "message": (
                f"Restored {c['id']} to a new file:\n{out_path}\n\n"
                "Your original file and current version stay safely in history. Nothing was deleted."
            ),
        }

    # ------------------------------------------------------------------
    # G. Branches
    # ------------------------------------------------------------------
    def get_branches(self, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work("Loading branches...", on_progress, 0.2, 0.4, allow_random_fail=False)
        return copy.deepcopy(self.branches)

    def create_branch(self, name: str, start_commit_id: str, on_progress: ProgressCallback = None) -> dict:
        clean = name.strip().replace(" ", "-")
        if not clean:
            raise BackendError("Branch name required", "Please enter a name for the new branch.", "Type a short name like hair-rework or sky-test.", retryable=False)
        if any(b["name"] == clean for b in self.branches["local"]):
            raise BackendError("Branch already exists", f"A branch named '{clean}' already exists.", "Choose a different branch name.", retryable=False)
        self._simulate_work(f"Creating branch '{clean}'...", on_progress, 0.3, 0.6)
        new_b = {
            "name": clean,
            "head": start_commit_id,
            "base": start_commit_id,
            "author": self.author_name,
            "updated": "Just now",
            "commit_count": 0,
            "description": f"Started from {start_commit_id}",
        }
        self.branches["local"].append(new_b)
        self.branches["current_branch"] = clean
        return copy.deepcopy(new_b)

    def switch_branch(self, name: str, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work(f"Switching to branch '{name}'...", on_progress, 0.3, 0.6)
        for b in self.branches["local"]:
            if b["name"] == name:
                self.branches["current_branch"] = name
                return copy.deepcopy(b)
        raise BackendError("Branch not found", f"Branch '{name}' does not exist locally.", "Refresh the branch list and try again.")

    def rename_branch(self, old_name: str, new_name: str, on_progress: ProgressCallback = None) -> dict:
        clean = new_name.strip().replace(" ", "-")
        if not clean or old_name == "main":
            raise BackendError("Cannot rename branch", "The 'main' branch cannot be renamed and the new name cannot be empty.", "Pick a feature branch and enter a new name.", retryable=False)
        self._simulate_work(f"Renaming branch '{old_name}'...", on_progress, 0.25, 0.5)
        for b in self.branches["local"]:
            if b["name"] == old_name:
                b["name"] = clean
                if self.branches["current_branch"] == old_name:
                    self.branches["current_branch"] = clean
                for c in self.commits:
                    if c.get("branch") == old_name:
                        c["branch"] = clean
                return copy.deepcopy(b)
        raise BackendError("Branch not found", f"Could not find '{old_name}'.", "Refresh branches.")

    def delete_branch(self, name: str, on_progress: ProgressCallback = None) -> str:
        if name == "main" or name == self.branches["current_branch"]:
            raise BackendError("Cannot delete branch", "You cannot delete 'main' or the branch you are currently on.", "Switch to another branch first.", retryable=False)
        self._simulate_work(f"Deleting branch '{name}'...", on_progress, 0.25, 0.5)
        self.branches["local"] = [b for b in self.branches["local"] if b["name"] != name]
        return name

    def fetch_remote_branch(self, remote_name: str, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work(f"Fetching remote branch '{remote_name}'...", on_progress, 0.45, 0.85, requires_network=True)
        remote = next((r for r in self.branches["remote"] if r["name"] == remote_name), None)
        if not remote:
            raise BackendError("Remote branch not found", f"'{remote_name}' was not found on the server.", "Press Refresh and try again.")
        if not any(b["name"] == remote_name for b in self.branches["local"]):
            self.branches["local"].append(
                {
                    "name": remote["name"],
                    "head": remote["head"],
                    "base": "v14",
                    "author": remote["author"],
                    "updated": remote["updated"],
                    "commit_count": max(1, remote.get("commits_not_local", 1)),
                    "description": f"Downloaded from server ({remote['author']})",
                }
            )
        remote["commits_not_local"] = 0
        return copy.deepcopy(remote)

    # ------------------------------------------------------------------
    # H. Search (AI — strictly READ-ONLY)
    # ------------------------------------------------------------------
    def search_commits(
        self,
        query: str,
        date_days: Optional[int] = None,
        on_progress: ProgressCallback = None,
    ) -> dict:
        """Simulated semantic search. Strictly read-only: never mutates project files or history."""
        self._simulate_work("Searching commit notes and layer names locally...", on_progress, 0.35, 0.75, allow_random_fail=False)
        q_clean = query.strip()
        q_lower = q_clean.lower()
        cutoff = self.search_data.get("cutoff", 0.42)

        # 1. Facilitator scripted WoZ round override (Report §6.4 / A5)
        if self.woz_round is not None:
            rd = self.search_data.get("woz_rounds", {}).get(str(self.woz_round))
            if rd:
                packed = []
                for item in rd["results"]:
                    c = self.get_commit_sync(item["commit_id"])
                    if c:
                        packed.append({**item, "commit": c})
                return {
                    "query": q_clean,
                    "results": packed,
                    "cutoff": cutoff,
                    "time_word_detected": any(w in q_lower for w in ("yesterday", "today", "last week", "before", "after", "earlier", "kemarin")),
                    "woz_round": self.woz_round,
                }

        time_words = ("yesterday", "today", "last week", "before", "after", "earlier", "kemarin")
        time_word_detected = any(w in q_lower for w in time_words)

        # 2. Pre-baked query lookup
        prebaked = self.search_data.get("queries", {})
        matched_list = None
        for key, items in prebaked.items():
            if key == q_lower or key in q_lower or (len(q_lower) >= 4 and q_lower in key):
                matched_list = items
                break

        results = []
        if matched_list is not None:
            for item in matched_list:
                c = self.get_commit_sync(item["commit_id"])
                if not c:
                    continue
                if date_days is not None and c.get("days_ago", 0) > date_days:
                    continue
                if item["score"] >= cutoff:
                    results.append({**item, "commit": c})
        else:
            # 3. Simple keyword fallback against notes & layer names (gibberish -> empty -> No relevant match found)
            tokens = [t for t in q_lower.replace(",", " ").split() if len(t) >= 3]
            scored = []
            for c in self.commits:
                if date_days is not None and c.get("days_ago", 0) > date_days:
                    continue
                note_l = c.get("note", "").lower()
                layer_names = [l["name"] for l in c.get("changed_layers", [])]
                layers_l = " ".join(layer_names).lower()
                hits = []
                score = 0.0
                for tok in tokens:
                    for ln in layer_names:
                        if tok in ln.lower():
                            score += 0.42
                            hits.append(f'layer "{ln}"')
                    if tok in note_l:
                        score += 0.35
                        hits.append(f'note "{c.get("note", "")}"')
                    if tok in c.get("author", "").lower():
                        score += 0.20
                        hits.append(f"author {c.get('author')}")
                score = min(0.92, round(score, 2))
                if score >= cutoff:
                    strength = "Strong" if score >= 0.78 else ("Medium" if score >= 0.60 else "Weak")
                    unique_hits = list(dict.fromkeys(hits))
                    scored.append(
                        {
                            "commit_id": c["id"],
                            "score": score,
                            "strength": strength,
                            "why_matched": ", ".join(unique_hits[:3]),
                            "commit": c,
                        }
                    )
            scored.sort(key=lambda x: x["score"], reverse=True)
            results = scored[:5]

        return {
            "query": q_clean,
            "results": results,
            "cutoff": cutoff,
            "time_word_detected": time_word_detected,
            "woz_round": None,
        }

    # ------------------------------------------------------------------
    # I. Sharing & Team
    # ------------------------------------------------------------------
    def get_team_state(self) -> dict:
        state = copy.deepcopy(self.team)
        state["offline"] = self.offline
        state["queued_pushes"] = copy.deepcopy(self.queued_pushes)
        return state

    def sign_in(
        self,
        server_url: str,
        username: str,
        password: str,
        on_progress: ProgressCallback = None,
    ) -> dict:
        if not server_url.strip() or not username.strip() or not password.strip():
            raise BackendError(
                "Sign-in details missing",
                "Server address, username, and password are all required to sign in.",
                "Fill in all three fields and press Sign in.",
                retryable=False,
            )
        self._simulate_work("Signing in to team server...", on_progress, 0.4, 0.75, requires_network=True)
        self.team["server_url"] = server_url.strip()
        self.team["username"] = username.strip()
        self.team["signed_in"] = True
        self.save_persisted_settings()
        return self.get_team_state()

    def sign_out(self) -> dict:
        self.team["signed_in"] = False
        return self.get_team_state()

    def publish_project(self, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work("Publishing project to team server...", on_progress, 0.55, 0.95, requires_network=True)
        self.team["published"] = True
        self.team["ahead"] = 0
        self.queued_pushes = []
        return {
            "share_url": self.team.get("server_url", "https://studio-server.local/mochi-cat-walk"),
            "username": self.team.get("username", "bob.ross"),
        }

    def push(self, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work("Uploading versions to team server...", on_progress, 0.55, 0.95, requires_network=True)
        if self.simulate_rejected_push:
            raise BackendError(
                title="Your push was not sent",
                what_went_wrong="Someone else added a new version to 'main' while you were working, so the server needs you to catch up first. Nothing is lost.",
                what_to_do="1. Pull to bring in your teammate's new version.\n2. Merge if needed (Backtrack will tell you).\n3. Push again.",
                retryable=False,
                code="PUSH_REJECTED",
            )
        pushed_count = max(1, self.team.get("ahead", 0))
        self.team["ahead"] = 0
        self.queued_pushes = []
        self.team["activity"].insert(
            0,
            {
                "author": self.author_name,
                "action": f"pushed {pushed_count} version(s) to {self.branches['current_branch']}",
                "note": self.commits[0]["note"] if self.commits else "",
                "timestamp": "Just now",
            },
        )
        return {"pushed_count": pushed_count, "branch": self.branches["current_branch"]}

    def pull(self, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work("Downloading new versions from team server...", on_progress, 0.5, 0.9, requires_network=True)
        merge_needed = self.simulate_rejected_push or self.team.get("behind", 0) > 0
        self.team["behind"] = 0
        if self.simulate_rejected_push:
            # Pulling clears the rejected-push block so the next push succeeds after merge
            self.simulate_rejected_push = False
        return {
            "pulled_count": 1 if merge_needed else 0,
            "merge_needed": merge_needed,
            "message": (
                "Downloaded 1 new version from David Bowie. A merge is needed before you push again."
                if merge_needed
                else "Your project is already up to date with the server."
            ),
        }

    def invite_member(self, name_or_email: str, role: str, on_progress: ProgressCallback = None) -> list[dict]:
        if not name_or_email.strip():
            raise BackendError("Enter a username or email", "No teammate username or email was typed.", "Type a username or email address and press Invite.", retryable=False)
        self._simulate_work("Sending team invitation...", on_progress, 0.3, 0.6, requires_network=True)
        self.team["members"].append(
            {"name": name_or_email.strip(), "username": name_or_email.strip().split("@")[0], "role": role}
        )
        return copy.deepcopy(self.team["members"])

    def update_member_role(self, username: str, role: str, on_progress: ProgressCallback = None) -> list[dict]:
        self._simulate_work("Updating member permissions...", on_progress, 0.25, 0.45, requires_network=True)
        for m in self.team["members"]:
            if m["username"] == username:
                m["role"] = role
        return copy.deepcopy(self.team["members"])

    def remove_member(self, username: str, on_progress: ProgressCallback = None) -> list[dict]:
        self._simulate_work("Removing team member...", on_progress, 0.25, 0.45, requires_network=True)
        self.team["members"] = [m for m in self.team["members"] if m["username"] != username]
        return copy.deepcopy(self.team["members"])

    def add_layer_note(self, layer: str, note: str, on_progress: ProgressCallback = None) -> list[dict]:
        self._simulate_work("Saving layer note...", on_progress, 0.25, 0.45, allow_random_fail=False)
        self.team["layer_notes"].insert(
            0,
            {"layer": layer, "author": self.author_name, "note": note.strip(), "updated": "Just now"},
        )
        return copy.deepcopy(self.team["layer_notes"])

    # ------------------------------------------------------------------
    # J. Merge & Conflict
    # ------------------------------------------------------------------
    def analyze_merge(self, source_branch: str, target_branch: str, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work(f"Checking layers between '{source_branch}' and '{target_branch}'...", on_progress, 0.35, 0.7)
        if source_branch == target_branch:
            raise BackendError("Same branch selected", "Please pick two different branches to merge.", "Choose another source or target branch.", retryable=False)

        src = next((b for b in self.branches["local"] if b["name"] == source_branch), None)
        tgt = next((b for b in self.branches["local"] if b["name"] == target_branch), None)
        src_commit = self.get_commit_sync(src["head"]) if src else self.commits[0]
        tgt_commit = self.get_commit_sync(tgt["head"]) if tgt else self.commits[0]

        # Conflict scenario: feature/hair-rework vs main both touched Hair-colour
        has_conflict = (
            ("hair" in source_branch.lower() and target_branch == "main")
            or ("hair" in target_branch.lower() and source_branch == "main")
        )

        if has_conflict:
            return {
                "source_branch": source_branch,
                "target_branch": target_branch,
                "source_commit": src_commit,
                "target_commit": tgt_commit,
                "has_conflict": True,
                "conflicts": [
                    {
                        "layer": "Hair-colour",
                        "target_author": tgt_commit["author"],
                        "target_time": tgt_commit["timestamp"],
                        "target_desc": "Auburn long hair colour on main",
                        "source_author": src_commit["author"],
                        "source_time": src_commit["timestamp"],
                        "source_desc": "Spiky indigo-blue hair colour on feature/hair-rework",
                    }
                ],
                "auto_from_source": [{"name": "Hair-highlights", "change": "added"}],
                "auto_from_target": [{"name": "Hair-linework", "change": "redrawn"}],
            }

        return {
            "source_branch": source_branch,
            "target_branch": target_branch,
            "source_commit": src_commit,
            "target_commit": tgt_commit,
            "has_conflict": False,
            "conflicts": [],
            "auto_from_source": src_commit.get("changed_layers", [{"name": "Background-sky", "change": "redrawn"}]),
            "auto_from_target": tgt_commit.get("changed_layers", [{"name": "Hair-linework", "change": "redrawn"}]),
        }

    def commit_merge(
        self,
        source_branch: str,
        target_branch: str,
        note: str,
        resolutions: Optional[dict] = None,
        on_progress: ProgressCallback = None,
    ) -> dict:
        self._simulate_work(f"Combining layers from '{source_branch}' into '{target_branch}'...", on_progress, 0.45, 0.85)
        tgt = next((b for b in self.branches["local"] if b["name"] == target_branch), self.branches["local"][0])
        src = next((b for b in self.branches["local"] if b["name"] == source_branch), self.branches["local"][0])
        resolutions = resolutions or {}

        merged_layers = []
        for layer_name, choice in resolutions.items():
            if choice == "both":
                merged_layers.append({"name": f"{layer_name} ({target_branch})", "change": "added"})
                merged_layers.append({"name": f"{layer_name} ({source_branch})", "change": "added"})
            elif choice == "source":
                merged_layers.append({"name": layer_name, "change": "redrawn"})
            else:
                merged_layers.append({"name": layer_name, "change": "settings changed"})

        if not merged_layers:
            merged_layers = [
                {"name": "Background-sky", "change": "redrawn"},
                {"name": "Background-hills", "change": "redrawn"},
                {"name": "Hair-linework", "change": "redrawn"},
            ]

        next_num = len(self.commits) + 1
        new_id = f"v{next_num}"
        tgt_c = self.get_commit_sync(tgt["head"]) or self.commits[0]
        src_c = self.get_commit_sync(src["head"]) or self.commits[0]
        visual = copy.deepcopy(tgt_c["visual"])
        if resolutions.get("Hair-colour") == "source":
            visual["hair_color"] = src_c["visual"].get("hair_color", visual["hair_color"])
            visual["hair_style"] = src_c["visual"].get("hair_style", visual["hair_style"])
        elif "bg" in source_branch.lower():
            visual["bg_color"] = src_c["visual"].get("bg_color", visual["bg_color"])

        merge_commit = {
            "id": new_id,
            "short_id": f"m{self._rng.randint(0x10000, 0xFFFFF):05x}",
            "branch": target_branch,
            "parents": [tgt["head"], src["head"]],
            "author": self.author_name,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "days_ago": 0,
            "note": note.strip() or f"Merged {source_branch} into {target_branch}",
            "damaged": False,
            "changed_layers": merged_layers,
            "visual": visual,
            "alt_text": (
                f"Merged version combining {source_branch} into {target_branch}. "
                f"Layers: {', '.join(l['name'] for l in merged_layers)}."
            ),
        }
        self.commits.insert(0, merge_commit)
        tgt["head"] = new_id
        tgt["updated"] = "Just now"
        tgt["commit_count"] = tgt.get("commit_count", 0) + 1
        self.branches["current_branch"] = target_branch
        self.team["ahead"] = self.team.get("ahead", 0) + 1
        self.queued_pushes.insert(
            0,
            {"id": new_id, "note": merge_commit["note"], "author": self.author_name, "timestamp": "Just now"},
        )
        return copy.deepcopy(merge_commit)

    # ------------------------------------------------------------------
    # L3. Check Project Health
    # ------------------------------------------------------------------
    def check_project_health(self, on_progress: ProgressCallback = None) -> dict:
        self._simulate_work("Checking project history and stored layer files...", on_progress, 0.5, 0.9, allow_random_fail=False)
        damaged = [c for c in self.commits if c.get("damaged")]
        default_named = [l for l in self.all_layers if l.startswith("Layer ")]
        issues = []
        if damaged:
            for c in damaged:
                issues.append(
                    f"Version {c['id']} (\"{c['note'] or 'No note'}\") is missing 2 layer tiles. "
                    f"You can still restore {c.get('nearest_good_id', 'v10')} safely."
                )
        if default_named:
            issues.append(
                f"{len(default_named)} layers still use default Krita names ({', '.join(default_named)}). "
                "Renaming them makes AI Search more accurate."
            )
        return {
            "total_versions": len(self.commits),
            "branches": len(self.branches["local"]),
            "damaged_count": len(damaged),
            "issues": issues,
            "summary": (
                f"Checked {len(self.commits)} versions across {len(self.branches['local'])} branches. "
                + (f"Found {len(issues)} item(s) to review." if issues else "Everything looks healthy!")
            ),
        }
