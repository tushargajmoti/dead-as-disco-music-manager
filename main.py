import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import json
import threading

from search.youtube_music import YouTubeMusicSearch
from importer.game_importer import GameImporter
from download.provider import YouTubeAudioProvider

APP_DATA_DIR = Path(
    os.environ.get(
        "LOCALAPPDATA",
        Path.home() / "AppData" / "Local"
    )
) / "GameMusicManager"

DOWNLOADS_DIR = APP_DATA_DIR / "downloads"
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
APP_TITLE = "Game Music Manager"
CONFIG_FILE = Path("config.json")
DEFAULT_GAME_FOLDER = r"C:\Users\dk083\AppData\Local\Pagoda\Saved\ImportedSongs"

def load_config():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data
    except Exception:
        return {"imported_folder": DEFAULT_GAME_FOLDER}

def save_config(data):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

class App:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1050x600")
        self.root.minsize(850, 560)

        self.config = load_config()
        self.searcher = YouTubeMusicSearch()
        self.audio_provider = YouTubeAudioProvider()
        self.results = []
        self.queue = []
        self._import_running = False

        self.game_folder = tk.StringVar(
            value=self.config.get("imported_folder", DEFAULT_GAME_FOLDER)
        )
        self.query = tk.StringVar()
        self.status = tk.StringVar(value="Ready")
        self.count_text = tk.StringVar(value="0 songs in import queue")

        self.setup_style()
        self.build_ui()

    def setup_style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("App.TFrame", background="#151515")
        style.configure("Header.TLabel", background="#151515", foreground="#ffffff",
                        font=("Segoe UI", 20, "bold"))
        style.configure("Sub.TLabel", background="#151515", foreground="#a9a9a9",
                        font=("Segoe UI", 10))
        style.configure("Section.TLabel", background="#151515", foreground="#ffffff",
                        font=("Segoe UI", 11, "bold"))
        style.configure("Action.TButton", font=("Segoe UI", 10, "bold"), padding=8)
        style.configure("Treeview", rowheight=44, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))

    def build_ui(self):
        outer = ttk.Frame(self.root, style="App.TFrame", padding=22)
        outer.pack(fill="both", expand=True)

        header = ttk.Frame(outer, style="App.TFrame")
        header.pack(fill="x")

        ttk.Label(header, text="Game Music Manager", style="Header.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="Search music online, build an import queue, then install it into the game.",
            style="Sub.TLabel"
        ).pack(anchor="w", pady=(2, 14))

        folder_frame = ttk.Frame(outer, style="App.TFrame")
        folder_frame.pack(fill="x", pady=(0, 6))

        ttk.Label(folder_frame, text="Game ImportedSongs folder:", style="Sub.TLabel").pack(side="left")
        ttk.Entry(folder_frame, textvariable=self.game_folder).pack(
            side="left", fill="x", expand=True, padx=8
        )
        ttk.Button(folder_frame, text="Browse", command=self.browse_folder).pack(side="left")
        ttk.Button(folder_frame, text="Save", command=self.save_folder).pack(side="left", padx=(6, 0))

        search_frame = ttk.Frame(outer, style="App.TFrame")
        search_frame.pack(fill="x", pady=(2, 5))

        entry = ttk.Entry(search_frame, textvariable=self.query, font=("Segoe UI", 12))
        entry.pack(side="left", fill="x", expand=True, ipady=6)
        entry.bind("<Return>", lambda e: self.search())
        ttk.Button(
            search_frame, text="Search", style="Action.TButton",
            command=self.search
        ).pack(side="left", padx=(8, 0))

        ttk.Label(outer, text="Search results", style="Section.TLabel").pack(
            anchor="w", pady=(1, 2)
        )

        # Compact, scrollable results area. Keeping this height limited leaves
        # room for the queue and the action buttons on normal screens.
        results_frame = ttk.Frame(outer)
        results_frame.pack(fill="x", expand=False)

        self.results_tree = ttk.Treeview(
            results_frame,
            columns=("title", "artist", "album", "duration"),
            show="headings",
            selectmode="extended",
            height=5
        )
        self.results_tree.heading("title", text="Song")
        self.results_tree.heading("artist", text="Artist")
        self.results_tree.heading("album", text="Album")
        self.results_tree.heading("duration", text="Length")
        self.results_tree.column("title", width=330)
        self.results_tree.column("artist", width=220)
        self.results_tree.column("album", width=280)
        self.results_tree.column("duration", width=90, anchor="center")

        scroll = ttk.Scrollbar(
            results_frame, orient="vertical", command=self.results_tree.yview
        )
        self.results_tree.configure(yscrollcommand=scroll.set)
        self.results_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        result_buttons = ttk.Frame(outer, style="App.TFrame")
        result_buttons.pack(fill="x", pady=(3, 3))

        ttk.Button(
            result_buttons, text="+ Add Selected To Queue",
            style="Action.TButton", command=self.add_selected
        ).pack(side="left")

        ttk.Label(
            result_buttons,
            text="Select one or more results, then add them to the queue.",
            style="Sub.TLabel"
        ).pack(side="left", padx=12)

        ttk.Label(outer, text="Import queue", style="Section.TLabel").pack(
            anchor="w", pady=(2, 2)
        )

        queue_frame = ttk.Frame(outer)
        queue_frame.pack(fill="x", expand=False)

        self.queue_tree = ttk.Treeview(
            queue_frame,
            columns=("title", "artist", "source"),
            show="headings",
            height=2,
            selectmode="extended"
        )
        self.queue_tree.heading("title", text="Song")
        self.queue_tree.heading("artist", text="Artist")
        self.queue_tree.heading("source", text="Source")
        self.queue_tree.column("title", width=420)
        self.queue_tree.column("artist", width=300)
        self.queue_tree.column("source", width=150)
        self.queue_tree.pack(side="left", fill="x", expand=True)

        qscroll = ttk.Scrollbar(
            queue_frame, orient="vertical", command=self.queue_tree.yview
        )
        self.queue_tree.configure(yscrollcommand=qscroll.set)
        qscroll.pack(side="right", fill="y")

        queue_buttons = ttk.Frame(outer, style="App.TFrame")
        queue_buttons.pack(fill="x", pady=(3, 2))

        ttk.Button(
            queue_buttons, text="Remove Selected", command=self.remove_queue
        ).pack(side="left")

        ttk.Button(
            queue_buttons, text="Clear Queue", command=self.clear_queue
        ).pack(side="left", padx=6)

        ttk.Label(
            queue_buttons, textvariable=self.count_text, style="Sub.TLabel"
        ).pack(side="left", padx=8)

        # Main actions — deliberately kept immediately below the queue so
        # the import action is always visible.
        bottom = ttk.Frame(outer, style="App.TFrame")
        bottom.pack(fill="x", pady=(4, 0))

        ttk.Button(
            bottom,
            text="+ Add Local Music",
            command=self.add_local
        ).pack(side="left")

        self.import_button = ttk.Button(
            bottom,
            text="IMPORT QUEUE TO GAME",
            style="Action.TButton",
            command=self.import_queue
        )
        self.import_button.pack(side="right")

        ttk.Label(
            outer,
            textvariable=self.status,
            style="Sub.TLabel"
        ).pack(anchor="w", pady=(3, 0))

    def browse_folder(self):
        folder = filedialog.askdirectory(title="Select game ImportedSongs folder")
        if folder:
            self.game_folder.set(folder)
            self.save_folder()

    def save_folder(self):
        self.config["imported_folder"] = self.game_folder.get()
        save_config(self.config)
        self.status.set("Game folder saved.")

    def search(self):
        query = self.query.get().strip()
        if not query:
            self.status.set("Enter a song or artist.")
            return

        self.status.set("Searching YouTube Music...")
        self.root.update_idletasks()

        for item in self.results_tree.get_children():
            self.results_tree.delete(item)

        def worker():
            try:
                results = self.searcher.search(query, limit=20)
                self.root.after(0, lambda: self.show_results(results))
            except Exception as exc:
                msg = str(exc)
                self.root.after(0, lambda: self.search_error(msg))

        threading.Thread(target=worker, daemon=True).start()

    def show_results(self, results):
        self.results = results
        for i, song in enumerate(results):
            self.results_tree.insert(
                "", "end", iid=str(i),
                values=(
                    song.title,
                    song.artist,
                    song.album,
                    song.duration_text
                )
            )
        self.status.set(f"{len(results)} result(s) found.")

    def search_error(self, message):
        self.status.set("Search failed.")
        messagebox.showerror(
            "Search Error",
            message + "\n\nInstall the dependency with:\n"
            "python -m pip install ytmusicapi"
        )

    def add_selected(self):
        selections = self.results_tree.selection()
        if not selections:
            self.status.set("Select one or more search results.")
            return

        added = 0
        existing_ids = {x.video_id for x in self.queue}

        for iid in selections:
            song = self.results[int(iid)]
            if song.video_id not in existing_ids:
                self.queue.append(song)
                existing_ids.add(song.video_id)
                added += 1

        self.refresh_queue()
        self.status.set(f"Added {added} song(s) to the queue.")

    def refresh_queue(self):
        for item in self.queue_tree.get_children():
            self.queue_tree.delete(item)

        for i, song in enumerate(self.queue):
            self.queue_tree.insert(
                "", "end", iid=str(i),
                values=(song.title, song.artist, song.source)
            )

        self.count_text.set(f"{len(self.queue)} songs in import queue")

    def remove_queue(self):
        selections = self.queue_tree.selection()
        for iid in reversed(selections):
            del self.queue[int(iid)]
        self.refresh_queue()

    def clear_queue(self):
        self.queue.clear()
        self.refresh_queue()
        self.status.set("Queue cleared.")

    def add_local(self):
        files = filedialog.askopenfilenames(
            title="Select local audio",
            filetypes=[
                ("Audio files", "*.mp3 *.wav *.m4a *.flac *.ogg"),
                ("All files", "*.*")
            ]
        )
        if not files:
            return

        for file in files:
            self.queue.append(
                self.searcher.local_result(Path(file))
            )

        self.refresh_queue()
        self.status.set(f"Added {len(files)} local file(s) to the queue.")

    def import_queue(self):
        # Prevent a second import job from starting while one is already running.
        if getattr(self, "_import_running", False):
            return

        if not self.queue:
            messagebox.showwarning("Empty Queue", "Add songs to the queue first.")
            return

        folder = Path(self.game_folder.get())
        if not folder.exists():
            messagebox.showerror(
                "Invalid Folder",
                "Select the game's ImportedSongs folder first."
            )
            return

        queue_snapshot = list(self.queue)
        self._import_running = True
        self.import_button.config(
            state=tk.DISABLED,
            text="IMPORTING... PLEASE WAIT"
        )
        self.status.set(f"Preparing {len(queue_snapshot)} song(s)...")

        def worker():
            import_items = []
            downloaded_files = []
            failures = []
            skipped_precheck = []

            total = len(queue_snapshot)

            # -----------------------------
            # Step 1: Acquire all audio
            # -----------------------------
            for index, song in enumerate(queue_snapshot, start=1):
                try:
                    if song.local_path:
                        path = Path(song.local_path)
                        if not path.is_file():
                            raise FileNotFoundError(
                                f"Local file not found: {path}"
                            )
                    else:
                        self.root.after(
                            0,
                            lambda i=index, n=song.title:
                                self.status.set(
                                    f"Downloading {i}/{total}: {n}"
                                )
                        )

                        path = self.audio_provider.download(
                            song,
                            DOWNLOADS_DIR
                        )
                        downloaded_files.append(path)

                    import_items.append({
                        "path": str(path),
                        "title": song.title,
                        "artist": song.artist,
                        "album": song.album,
                        "duration_seconds": song.duration_seconds,
                    })

                except Exception as exc:
                    failures.append(
                        f"{song.title}: {exc}"
                    )

            if not import_items:
                self.root.after(
                    0,
                    lambda: self.finish_import_ui(
                        imported=0,
                        skipped=0,
                        failures=failures,
                        cleaned=0
                    )
                )
                return

            # -----------------------------
            # Step 2: Convert/import
            # -----------------------------
            try:
                self.root.after(
                    0,
                    lambda: self.status.set(
                        f"Converting/importing {len(import_items)} song(s)..."
                    )
                )

                importer = GameImporter(
                    folder,
                    Path("template"),
                    Path("output")
                )

                imported, skipped = importer.import_files(import_items)

                # -----------------------------
                # Step 3: Cleanup ONLY files
                #         downloaded by us
                #         and ONLY after
                #         successful import
                # -----------------------------
                cleaned = 0

                if imported > 0:
                    for path in downloaded_files:
                        try:
                            path.unlink()
                            cleaned += 1
                        except OSError:
                            # Keep the file if Windows/another process has it
                            # locked. Do not turn cleanup into an import failure.
                            pass

                self.root.after(
                    0,
                    lambda: self.finish_import_ui(
                        imported=imported,
                        skipped=skipped,
                        failures=failures,
                        cleaned=cleaned
                    )
                )

            except Exception as exc:
                # Keep downloaded files when the import itself fails.
                failures.append(f"Import process: {exc}")

                self.root.after(
                    0,
                    lambda: self.finish_import_ui(
                        imported=0,
                        skipped=0,
                        failures=failures,
                        cleaned=0
                    )
                )

        threading.Thread(
            target=worker,
            daemon=True,
            name="game-music-import-worker"
        ).start()

    def finish_import_ui(self, imported, skipped, failures, cleaned):
        """Runs on Tkinter's main thread after one complete queue operation."""
        self._import_running = False

        self.import_button.config(
            state=tk.NORMAL,
            text="IMPORT QUEUE TO GAME"
        )

        failed_count = len(failures)

        if failed_count == 0:
            self.status.set(
                f"Finished. Imported {imported}; skipped {skipped}."
            )
        else:
            self.status.set(
                f"Finished. Imported {imported}; skipped {skipped}; "
                f"failed {failed_count}."
            )

        lines = [
            "IMPORT COMPLETE",
            "",
            f"Successfully imported: {imported}",
            f"Skipped:               {skipped}",
            f"Failed:                {failed_count}",
            f"Temporary files cleaned: {cleaned}",
        ]

        if failures:
            lines.extend(["", "Failed songs:"])
            lines.extend(f"• {failure}" for failure in failures)

        messagebox.showinfo(
            "Import Complete",
            "\n".join(lines)
        )

if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
