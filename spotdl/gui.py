"""Windows desktop interface for checking and downloading Spotify playlists."""

import json
import os
import re
import subprocess
import sys
import tkinter as tk
from collections import Counter
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, Optional, Set
from urllib.parse import urlsplit

BACKGROUND = "#111827"
PANEL = "#1b2638"
INPUT = "#0d1523"
TEXT = "#edf2f7"
MUTED = "#a9b8cb"
ACCENT = "#60e1ad"
WARNING = "#ffc777"
FONT = "Segoe UI"
REVIEW_STATUSES = (
    "No match",
    "Source unavailable",
    "Check failed",
    "Filename conflict",
    "Failed",
)


def playlist_url(value: str) -> str:
    """Return the canonical Spotify URL for the supplied playlist link."""
    value = value.strip()
    uri = re.fullmatch(r"spotify:playlist:([0-9A-Za-z]{22})", value)
    if uri:
        return f"https://open.spotify.com/playlist/{uri.group(1)}"

    parts = urlsplit(value)
    path = re.fullmatch(
        r"/(?:(?:intl-[a-z-]+|embed)/)?playlist/([0-9A-Za-z]{22})/?", parts.path
    )
    if parts.scheme == "https" and parts.netloc == "open.spotify.com" and path:
        return f"https://open.spotify.com/playlist/{path.group(1)}"
    raise ValueError(
        "Paste a Spotify playlist link from Share > Copy link to playlist."
    )


class PlaylistWindow:
    """Display a local folder check, audio availability, and download progress."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.process: Optional[subprocess.Popen[str]] = None
        self.events: "Queue[Dict[str, Any]]" = Queue()
        self.phase = "idle"
        self.finished = False
        self.closing = False
        self.stop_requested = False
        self.playlist_folder: Optional[Path] = None
        self.total_tracks = 0
        self.checked_count = 0
        self.downloaded_count = 0
        self.check_done = False
        self.downloading_active = False
        self.streaming_mode = False
        self.ready_keys: Set[str] = set()
        self.download_total = 0
        self.download_progress: Dict[str, int] = {}
        self.track_progress: Dict[str, int] = {}
        self.track_rows: Dict[str, str] = {}
        self.track_titles: Dict[str, str] = {}
        self.auto_download = tk.BooleanVar(value=True)
        self.review_only = tk.BooleanVar()
        self.review_summary = tk.StringVar()
        self.link = tk.StringVar()
        self.folder = tk.StringVar(value=str(Path.cwd() / "downloads"))
        self.status = tk.StringVar(
            value="Paste a playlist link and choose a download folder."
        )
        self.counts = tk.StringVar()
        self.playlist_title = tk.StringVar(value="Tracks")

        root.title("SpotDL Playlist Downloader")
        root.geometry("1010x760")
        root.minsize(740, 620)
        root.configure(background=BACKGROUND)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        self.configure_style()
        self.build()
        root.after(60, self.poll_events)

    def configure_style(self) -> None:
        """Configure the ttk color palette and widget styles."""
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background=BACKGROUND)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure(
            "TLabel", background=BACKGROUND, foreground=TEXT, font=(FONT, 10)
        )
        style.configure("Muted.TLabel", foreground=MUTED)
        style.configure("Title.TLabel", font=(FONT, 25, "bold"))
        style.configure("Section.TLabel", font=(FONT, 12, "bold"))
        style.configure("Panel.TLabel", background=PANEL)
        style.configure("PanelMuted.TLabel", background=PANEL, foreground=MUTED)
        style.configure(
            "Panel.TCheckbutton",
            background=PANEL,
            foreground=TEXT,
            font=(FONT, 10),
        )
        style.configure(
            "Review.TCheckbutton",
            background=BACKGROUND,
            foreground=TEXT,
            font=(FONT, 10),
        )
        style.configure(
            "TEntry",
            fieldbackground=INPUT,
            foreground=TEXT,
            insertcolor=TEXT,
            bordercolor="#34445b",
            lightcolor="#34445b",
            darkcolor="#34445b",
            padding=8,
        )
        style.map(
            "TEntry",
            fieldbackground=[("disabled", PANEL)],
            foreground=[("disabled", MUTED)],
        )
        style.configure(
            "TButton",
            background="#304157",
            foreground=TEXT,
            bordercolor="#304157",
            lightcolor="#304157",
            darkcolor="#304157",
            padding=(13, 8),
            font=(FONT, 10, "bold"),
        )
        style.map(
            "TButton",
            background=[("active", "#435772")],
            foreground=[("disabled", MUTED)],
        )
        style.configure(
            "Primary.TButton",
            background=ACCENT,
            foreground="#102c24",
            bordercolor=ACCENT,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
        )
        style.map(
            "Primary.TButton",
            background=[("disabled", "#304157"), ("active", "#9bf0ce")],
            foreground=[("disabled", MUTED), ("!disabled", "#102c24")],
        )
        style.configure(
            "TProgressbar",
            background=ACCENT,
            troughcolor=INPUT,
            bordercolor=INPUT,
            thickness=13,
        )
        style.configure(
            "Treeview",
            background=INPUT,
            fieldbackground=INPUT,
            foreground=TEXT,
            bordercolor="#34445b",
            rowheight=28,
            font=(FONT, 10),
        )
        style.configure(
            "Treeview.Heading",
            background=PANEL,
            foreground=TEXT,
            font=(FONT, 10, "bold"),
        )
        style.map(
            "Treeview",
            background=[("selected", "#344966")],
            foreground=[("selected", TEXT)],
        )
        style.configure(
            "Vertical.TScrollbar",
            background="#34445b",
            troughcolor=INPUT,
            arrowcolor=TEXT,
        )

    def build(self) -> None:
        """Create and lay out the playlist form, progress bar, and track list."""
        container = ttk.Frame(self.root, padding=(22, 16))
        container.grid(sticky="nsew")
        container.columnconfigure(0, weight=1)
        container.rowconfigure(4, weight=1)

        ttk.Label(
            container, text="SpotDL Playlist Downloader", style="Title.TLabel"
        ).grid(sticky="w")
        form = ttk.Frame(container, style="Panel.TFrame", padding=14)
        form.grid(row=1, column=0, sticky="ew", pady=(13, 12))
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text="Spotify playlist", style="Panel.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 12)
        )
        self.link_entry = ttk.Entry(form, textvariable=self.link, font=(FONT, 11))
        self.link_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        self.paste_button = ttk.Button(form, text="Paste", command=self.paste)
        self.paste_button.grid(row=0, column=2, sticky="ew")
        ttk.Label(form, text="Download folder", style="Panel.TLabel").grid(
            row=1, column=0, sticky="w", padx=(0, 12), pady=(9, 0)
        )
        self.folder_entry = ttk.Entry(form, textvariable=self.folder, font=(FONT, 11))
        self.folder_entry.grid(row=1, column=1, sticky="ew", padx=(0, 8), pady=(9, 0))
        self.browse_button = ttk.Button(form, text="Browse…", command=self.browse)
        self.browse_button.grid(row=1, column=2, sticky="ew", pady=(9, 0))
        ttk.Label(
            form,
            text="SpotDL creates a subfolder for the playlist.",
            style="PanelMuted.TLabel",
        ).grid(row=2, column=1, sticky="w", pady=(6, 0))
        self.auto_download_toggle = ttk.Checkbutton(
            form,
            text="Download ready tracks in parallel while checking",
            style="Panel.TCheckbutton",
            variable=self.auto_download,
            command=self.update_check_label,
        )
        self.auto_download_toggle.grid(row=3, column=1, sticky="w", pady=(6, 0))

        controls = ttk.Frame(container)
        controls.grid(row=2, sticky="ew")
        self.check_button = ttk.Button(
            controls,
            text="Check & download",
            style="Primary.TButton",
            command=self.check,
        )
        self.check_button.pack(side="left")
        self.download_button = ttk.Button(
            controls,
            text="Download available",
            style="Primary.TButton",
            command=self.download,
            state="disabled",
        )
        self.download_button.pack(side="left", padx=8)
        self.stop_button = ttk.Button(
            controls, text="Stop", command=self.stop, state="disabled"
        )
        self.stop_button.pack(side="left")
        ttk.Button(controls, text="Open folder", command=self.open_folder).pack(
            side="right"
        )

        progress = ttk.Frame(container)
        progress.grid(row=3, sticky="ew", pady=(12, 9))
        progress.columnconfigure(0, weight=1)
        ttk.Label(progress, textvariable=self.status).grid(row=0, column=0, sticky="w")
        ttk.Label(progress, textvariable=self.counts, style="Muted.TLabel").grid(
            row=0, column=1, sticky="e", padx=(12, 0)
        )
        self.progress_bar = ttk.Progressbar(progress, mode="determinate")
        self.progress_bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 10))
        ttk.Label(
            progress, textvariable=self.review_summary, style="Muted.TLabel"
        ).grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Label(
            progress, textvariable=self.playlist_title, style="Section.TLabel"
        ).grid(row=3, column=0, sticky="w", pady=(4, 0))
        self.review_filter = ttk.Checkbutton(
            progress,
            text="Needs review only",
            style="Review.TCheckbutton",
            variable=self.review_only,
            command=self.filter_tracks,
            state="disabled",
        )
        self.review_filter.grid(row=3, column=1, sticky="e", pady=(4, 0))

        track_list = ttk.Frame(container)
        track_list.grid(row=4, sticky="nsew")
        track_list.columnconfigure(0, weight=1)
        track_list.rowconfigure(0, weight=1)
        self.tracks = ttk.Treeview(
            track_list,
            columns=("number", "title", "status", "progress"),
            show="headings",
            selectmode="browse",
        )
        for column, title, width, minimum, stretch in (
            ("number", "#", 46, 35, False),
            ("title", "Track", 540, 200, True),
            ("status", "Status", 164, 134, False),
            ("progress", "Progress", 84, 75, False),
        ):
            self.tracks.heading(column, text=title)
            self.tracks.column(column, width=width, minwidth=minimum, stretch=stretch)
        self.tracks.tag_configure("success", foreground=ACCENT)
        self.tracks.tag_configure("warning", foreground=WARNING)
        self.tracks.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(track_list, command=self.tracks.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tracks.configure(yscrollcommand=scrollbar.set)

        ttk.Label(container, text="Activity", style="Section.TLabel").grid(
            row=5, sticky="w", pady=(10, 5)
        )
        activity = ttk.Frame(container)
        activity.grid(row=6, sticky="ew")
        activity.columnconfigure(0, weight=1)
        self.activity = tk.Text(
            activity,
            height=6,
            wrap="word",
            background=INPUT,
            foreground=MUTED,
            relief="flat",
            padx=9,
            pady=6,
            state="disabled",
            font=(FONT, 10),
        )
        self.activity.grid(row=0, column=0, sticky="ew")
        scroll_activity = ttk.Scrollbar(activity, command=self.activity.yview)
        scroll_activity.grid(row=0, column=1, sticky="ns")
        self.activity.configure(yscrollcommand=scroll_activity.set)
        self.activity.tag_configure("error", foreground=WARNING)
        self.link_entry.focus_set()
        self.link_entry.bind("<Return>", lambda _: self.check())

    def paste(self) -> None:
        """Paste a playlist URL from the system clipboard."""
        try:
            self.link.set(self.root.clipboard_get().strip())
        except tk.TclError:
            messagebox.showinfo(
                "Paste playlist",
                "Copy a Spotify playlist link first.",
                parent=self.root,
            )

    def browse(self) -> None:
        """Prompt the user to pick the destination folder."""
        initial = Path(self.folder.get()).expanduser()
        path = filedialog.askdirectory(
            parent=self.root,
            title="Choose a download folder",
            initialdir=str(initial if initial.is_dir() else Path.home()),
        )
        if path:
            self.folder.set(path)

    def open_folder(self) -> None:
        """Open the selected playlist or download folder in the file manager."""
        try:
            folder = Path(self.folder.get()).expanduser().resolve()
            if (
                self.playlist_folder
                and self.playlist_folder.parent == folder
                and self.playlist_folder.is_dir()
            ):
                folder = self.playlist_folder
            if sys.platform == "win32":
                os.startfile(folder)
            else:
                opener = "open" if sys.platform == "darwin" else "xdg-open"
                subprocess.Popen(
                    [opener, str(folder)]
                )  # pylint: disable=consider-using-with
        except OSError as error:
            messagebox.showerror("Open folder", str(error), parent=self.root)

    def append_log(self, message: str, error: bool = False) -> None:
        """Append a line to the scrollable activity log."""
        should_scroll = self.activity.yview()[1] >= 0.99
        self.activity.configure(state="normal")
        self.activity.insert("end", message.rstrip() + "\n", "error" if error else "")
        overflow = int(self.activity.index("end-1c").split(".", maxsplit=1)[0]) - 1000
        if overflow > 0:
            self.activity.delete("1.0", f"{overflow + 1}.0")
        self.activity.configure(state="disabled")
        if should_scroll:
            self.activity.see("end")

    def update_check_label(self) -> None:
        """Keep the primary action button label aligned with auto-download mode."""
        self.check_button.configure(
            text="Check & download" if self.auto_download.get() else "Check playlist"
        )

    def set_inputs(self, state: str) -> None:
        """Enable or disable the playlist form controls."""
        for widget in (
            self.link_entry,
            self.folder_entry,
            self.paste_button,
            self.browse_button,
            self.check_button,
            self.auto_download_toggle,
        ):
            widget.configure(state=state)

    def check(self) -> None:
        """Launch the background worker to verify saved tracks and available sources."""
        if self.process is not None:
            return
        try:
            link = playlist_url(self.link.get())
            if not self.folder.get().strip():
                raise ValueError("Choose a download folder.")
            folder = Path(self.folder.get().strip()).expanduser().resolve()
            folder.mkdir(parents=True, exist_ok=True)
            python = Path(sys.executable)
            if sys.platform == "win32" and python.name.lower() == "pythonw.exe":
                python = python.with_name("python.exe")
            cmd = [str(python), "-u", "-m", "spotdl.gui_worker", link]
            if self.auto_download.get():
                cmd.append("--auto-download")
            self.process = subprocess.Popen(  # pylint: disable=consider-using-with
                cmd,
                cwd=folder,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
                errors="replace",
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, ValueError) as error:
            messagebox.showerror("Check playlist", str(error), parent=self.root)
            return

        self.set_inputs("disabled")
        self.stop_button.configure(state="normal")
        self.download_button.configure(state="disabled")
        self.finished = self.stop_requested = False
        self.phase = "checking"
        self.playlist_folder = None
        self.total_tracks = 0
        self.checked_count = 0
        self.downloaded_count = 0
        self.check_done = False
        self.downloading_active = False
        self.streaming_mode = self.auto_download.get()
        self.ready_keys.clear()
        self.download_progress.clear()
        self.track_progress.clear()
        self.tracks.delete(*self.track_rows.values())
        self.track_rows.clear()
        self.track_titles.clear()
        self.review_only.set(False)
        self.review_summary.set("")
        self.review_filter.configure(state="disabled")
        self.activity.configure(state="normal")
        self.activity.delete("1.0", "end")
        self.activity.configure(state="disabled")
        self.playlist_title.set("Tracks")
        self.status.set("Reading the Spotify playlist…")
        self.counts.set("")
        self.progress_bar.configure(mode="indeterminate", value=0)
        self.progress_bar.start(12)
        Thread(target=self.read_worker, args=(self.process,), daemon=True).start()

    def read_worker(self, process: subprocess.Popen[str]) -> None:
        """Read JSON events emitted by the worker subprocess."""
        if process.stdout is not None:
            with process.stdout:
                for line in process.stdout:
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        event = None
                    if not isinstance(event, dict) or "event" not in event:
                        event = {"event": "log", "message": line, "level": "INFO"}
                    self.events.put(event)
        self.events.put({"event": "exit", "code": process.wait()})

    def send(self, action: str) -> None:
        """Send a control command to the worker subprocess."""
        if self.process is None or self.process.stdin is None:
            return
        try:
            self.process.stdin.write(action + "\n")
            self.process.stdin.flush()
        except (OSError, ValueError):
            self.append_log("The download worker has already exited.", error=True)

    def download(self) -> None:
        """Tell the worker to download ready tracks immediately."""
        if (
            self.process is not None
            and self.phase in {"checking", "ready"}
            and self.ready_keys
            and not self.downloading_active
            and not self.stop_requested
        ):
            self.download_button.configure(state="disabled")
            self.send("download")

    def stop(self) -> None:
        """Request cooperative cancellation of the active worker job."""
        if self.process is not None and not self.stop_requested:
            self.stop_requested = True
            self.stop_button.configure(state="disabled")
            self.download_button.configure(state="disabled")
            self.status.set("Stopping after the active tracks finish…")
            self.send("stop")

    def close(self) -> None:
        """Close the window cleanly or stop the active job first."""
        if self.process is None:
            self.root.destroy()
        elif (
            self.phase == "ready"
            or self.stop_requested
            or messagebox.askyesno(
                "Close SpotDL",
                "Stop the current job and close after the active tracks finish?",
                parent=self.root,
            )
        ):
            self.closing = True
            self.stop()

    def _update_progress_bar(self) -> None:
        """Refresh the overall determinate progress bar from active phase state."""
        if self.streaming_mode and self.downloading_active:
            maximum = max(1, self.total_tracks) * 100
            self.progress_bar.configure(
                maximum=maximum, value=sum(self.track_progress.values())
            )
        elif self.phase == "downloading":
            maximum = max(1, self.download_total) * 100
            self.progress_bar.configure(
                maximum=maximum, value=sum(self.download_progress.values())
            )
        elif self.phase == "checking" and self.total_tracks:
            self.progress_bar.configure(
                maximum=self.total_tracks, value=self.checked_count
            )

    def _refresh_counts(self) -> None:
        """Keep the progress counter summary accurate across sequential and parallel runs."""
        if not self.check_done:
            if self.downloading_active:
                self.counts.set(
                    f"{self.checked_count} / {self.total_tracks} checked  ·  "
                    f"{self.downloaded_count} / {len(self.ready_keys)} downloaded"
                )
            elif self.ready_keys:
                self.counts.set(
                    f"{self.checked_count} / {self.total_tracks} checked  ·  "
                    f"{len(self.ready_keys)} ready"
                )
            else:
                self.counts.set(f"{self.checked_count} / {self.total_tracks} checked")
        elif self.downloading_active:
            if self.streaming_mode:
                self.counts.set(
                    f"{self.downloaded_count} / {len(self.ready_keys)} downloaded"
                )
            else:
                self.counts.set(
                    f"{self.downloaded_count} / {self.download_total} processed"
                )

    def update_track(self, event: dict) -> None:
        """Update one row's status, progress bar contribution, and log."""
        key, status = event["key"], event["status"]
        row = self.track_rows.get(key)
        if row is None:
            return
        progress = event.get("progress")
        terminal = {
            "Downloaded",
            "Failed",
            "Stopped",
            "Already saved",
            "Filename conflict",
            "Excluded",
        }
        terminal_all = terminal | {"No match", "Source unavailable", "Check failed"}
        if status == "Ready":
            self.ready_keys.add(key)
            if (
                self.phase == "checking"
                and not self.downloading_active
                and not self.auto_download.get()
                and not self.stop_requested
            ):
                self.download_button.configure(
                    state="normal", text=f"Download {len(self.ready_keys)} ready"
                )
                self._refresh_counts()
        track_value = self.track_progress.get(key, 0)
        if status == "Checking source":
            track_value = max(track_value, 10)
        elif status == "Ready":
            track_value = max(track_value, 25)
        elif status in {
            "Preparing download",
            "Downloading",
            "Converting",
            "Embedding metadata",
        }:
            pct = 0 if progress is None else progress
            track_value = max(track_value, 25 + int(pct * 0.75))
        elif status in terminal_all:
            track_value = 100
        self.track_progress[key] = track_value
        if self.phase == "downloading" or (
            self.streaming_mode and self.downloading_active
        ):
            if status in terminal:
                self.download_progress[key] = 100
            elif progress is not None:
                self.download_progress[key] = progress
        self._update_progress_bar()
        self.tracks.set(row, "status", status)
        self.tracks.set(row, "progress", "" if progress is None else f"{progress}%")
        tag = "success" if status in {"Ready", "Already saved", "Downloaded"} else ""
        if status in REVIEW_STATUSES:
            tag = "warning"
        self.tracks.item(row, tags=(tag,) if tag else ())
        if self.review_only.get():
            if status in REVIEW_STATUSES:
                if row not in self.tracks.get_children(""):
                    self.filter_tracks()
            else:
                self.tracks.detach(row)
        if event.get("detail"):
            self.append_log(
                f"{self.track_titles[key]} · {event['detail']}", error=tag == "warning"
            )

    def filter_tracks(self) -> None:
        """Show all tracks or only those requiring user review."""
        for row in self.track_rows.values():
            if (
                not self.review_only.get()
                or self.tracks.set(row, "status") in REVIEW_STATUSES
            ):
                self.tracks.move(row, "", "end")
            else:
                self.tracks.detach(row)

    def show_review_reasons(self) -> int:
        """Update the review summary counts and filter toggle state."""
        counts = Counter(
            self.tracks.set(row, "status") for row in self.track_rows.values()
        )
        reasons = [
            f"{counts[state]} {state.lower()}"
            for state in REVIEW_STATUSES
            if counts[state]
        ]
        if counts["Excluded"]:
            reasons.append(f"{counts['Excluded']} excluded by settings")
        self.review_summary.set("  ·  ".join(reasons))
        review = sum(counts[state] for state in REVIEW_STATUSES)
        self.review_filter.configure(state="normal" if review else "disabled")
        return review

    def handle_event(self, event: dict) -> None:
        """Dispatch a worker JSON event to update the UI."""
        kind = event["event"]
        if kind == "playlist":
            self.playlist_folder = Path(event["folder"])
            tracks = event["tracks"]
            self.total_tracks = len(tracks)
            self.playlist_title.set(event["name"] or "Tracks")
            for number, track in enumerate(tracks, 1):
                self.track_rows[track["key"]] = self.tracks.insert(
                    "", "end", values=(number, track["title"], "Waiting", "")
                )
                self.track_titles[track["key"]] = track["title"]
            self.progress_bar.stop()
            self.progress_bar.configure(
                mode="determinate",
                maximum=(
                    len(tracks) * 100 if self.streaming_mode else max(1, len(tracks))
                ),
                value=0,
            )
            if not self.stop_requested:
                self.status.set("Checking the folder and looking for playable sources…")
            if event["repeats"]:
                self.append_log(f"Playlist contains {event['repeats']} repeat entries.")
        elif kind == "track":
            self.update_track(event)
        elif kind == "checked":
            self.checked_count = event["count"]
            self._update_progress_bar()
            self._refresh_counts()
        elif kind == "check_finished":
            self.check_done = True
            counts = event["counts"]
            ready = counts.get("Ready", 0)
            saved = counts.get("Already saved", 0)
            other = self.show_review_reasons()
            if self.downloading_active:
                self.phase = "downloading"
                if not self.stop_requested:
                    self.status.set("Check complete. Finishing active downloads…")
                self._refresh_counts()
                return
            self.counts.set(
                f"{ready} ready  ·  {saved} already saved  ·  {other} need review"
            )
            if not self.stop_requested:
                self.phase = "ready"
                self.status.set(
                    "Check complete. Choose Download available."
                    if ready
                    else "Check complete. No new tracks are ready."
                )
                if ready:
                    self.download_button.configure(
                        state="normal", text=f"Download {ready} available"
                    )
        elif kind == "download_started":
            self.downloading_active = True
            self.streaming_mode = bool(event.get("streaming")) or not self.check_done
            if self.check_done:
                self.phase = "downloading"
            self.download_total = event["total"]
            self.download_button.configure(state="disabled")
            self._update_progress_bar()
            if not self.stop_requested:
                self.status.set(
                    "Checking playlist and downloading ready tracks…"
                    if not self.check_done
                    else "Downloading and tagging your playlist…"
                )
            self._refresh_counts()
        elif kind == "downloaded":
            self.downloaded_count = event["count"]
            if "total" in event:
                self.download_total = event["total"]
            self._refresh_counts()
        elif kind == "log":
            self.append_log(
                event["message"], error=event["level"] in {"ERROR", "CRITICAL"}
            )
        elif kind == "finished":
            self.finished = True
            counts = event["counts"]
            self.show_review_reasons()
            if event["stopped"] or counts:
                self.status.set(
                    "Stopped." if event["stopped"] else "Download finished."
                )
                self.counts.set(
                    "  ·  ".join(
                        f"{count} {state.lower()}" for state, count in counts.items()
                    )
                )
        elif kind == "error":
            self.finished = True
            self.status.set("The job could not finish. See Activity for details.")
            self.append_log(event["message"], error=True)
        elif kind == "exit":
            if not self.finished:
                self.status.set(f"The download worker exited ({event['code']}).")
            if self.process is not None and self.process.stdin is not None:
                try:
                    self.process.stdin.close()
                except OSError:
                    pass
            self.process = None
            self.phase = "idle"
            self.progress_bar.stop()
            self.set_inputs("normal")
            self.stop_button.configure(state="disabled")
            self.download_button.configure(state="disabled", text="Download available")

    def poll_events(self) -> None:
        """Drain queued worker events on the Tk main thread."""
        for _ in range(200):
            try:
                self.handle_event(self.events.get_nowait())
            except Empty:
                break
        if self.closing and self.process is None:
            self.root.destroy()
        else:
            self.root.after(60, self.poll_events)


def main() -> None:
    """Run the SpotDL desktop playlist window."""
    root = tk.Tk()
    PlaylistWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
