import json
import shutil
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from search.youtube_music import YouTubeMusicSearch
from download.provider import YouTubeAudioProvider
from importer.game_importer import GameImporter

HOST = "127.0.0.1"
PORT = 8765
API_BASE = f"http://{HOST}:{PORT}/api"
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# Files bundled with the application are read from BASE_DIR.
RESOURCE_DIR = BASE_DIR

# Writable application data must NOT be stored inside Program Files.
if getattr(sys, "frozen", False):
    DATA_DIR = Path(
        os.environ.get(
            "LOCALAPPDATA",
            Path.home() / "AppData" / "Local"
        )
    ) / "GameMusicManager"
else:
    DATA_DIR = BASE_DIR

DATA_DIR.mkdir(parents=True, exist_ok=True)

CONFIG_FILE = DATA_DIR / "config.json"

DOWNLOADS_DIR = DATA_DIR / "downloads"
OUTPUT_DIR = DATA_DIR / "output"
PREVIEW_DIR = DATA_DIR / "preview"
PREVIEW_MANIFEST = PREVIEW_DIR / "manifest.json"
PLAYLISTS_DIR = DATA_DIR / "playlists"

# The game stores its playlists separately from ImportedSongs.
# Keep this path independent of the user-selected ImportedSongs folder.
GAME_PLAYLISTS_DIR = Path(
    os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))
) / "Pagoda" / "Saved" / "Playlists"

PLAYLISTS_DIR.mkdir(parents=True, exist_ok=True)

DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

TEMPLATE_DIR = RESOURCE_DIR / "template"

DEFAULT_GAME_FOLDER = (
    r"C:\Users\dk083\AppData\Local\Pagoda\Saved\ImportedSongs"
)

searcher = YouTubeMusicSearch()
provider = YouTubeAudioProvider()

jobs = {}
jobs_lock = threading.Lock()
import_lock = threading.Lock()


def load_config():
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        if not data.get("imported_folder"):
            data["imported_folder"] = DEFAULT_GAME_FOLDER
        return data
    except Exception:
        return {"imported_folder": DEFAULT_GAME_FOLDER}


def save_config(data):
    CONFIG_FILE.write_text(
        json.dumps(data, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )


def song_to_dict(song):
    return {
        "title": song.title,
        "artist": song.artist,
        "album": song.album,
        "durationSeconds": song.duration_seconds,
        "duration": song.duration_text,
        "videoId": song.video_id,
        "source": song.source,
        "thumbnail": getattr(song, "thumbnail", ""),
    }


def set_job(job_id, **updates):
    with jobs_lock:
        if job_id not in jobs:
            return

        item_updates = updates.pop("items_update", None)
        jobs[job_id].update(updates)

        if item_updates:
            items = jobs[job_id].setdefault("items", [])
            for key, value in item_updates.items():
                index = int(key)
                while len(items) <= index:
                    items.append({
                        "title": "Unknown",
                        "artist": "",
                        "status": "waiting",
                        "error": "",
                    })
                items[index] = value


def get_job(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        return dict(job) if job else None


def safe_artist(metadata):
    for key in ("performedBy", "writtenBy"):
        value = metadata.get(key)
        if isinstance(value, list) and value:
            names = []
            for item in value:
                if isinstance(item, str):
                    names.append(item)
                elif isinstance(item, dict):
                    name = item.get("name") or item.get("title")
                    if name:
                        names.append(str(name))
            if names:
                return ", ".join(names)
        elif isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def load_preview_manifest():
    try:
        data = json.loads(PREVIEW_MANIFEST.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_preview_manifest(data):
    PREVIEW_MANIFEST.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def preview_path(video_id):
    safe_id = "".join(ch for ch in str(video_id) if ch.isalnum() or ch in "-_ .")
    safe_id = safe_id.strip().replace(" ", "_")
    if not safe_id:
        raise ValueError("Invalid preview video ID.")
    for ext in (".mp3", ".m4a", ".webm", ".opus", ".ogg"):
        candidate = PREVIEW_DIR / f"{safe_id}{ext}"
        if candidate.is_file():
            return candidate
    return PREVIEW_DIR / f"{safe_id}.mp3"


def cache_preview(song):
    video_id = str(song.get("videoId") or "").strip()
    if not video_id:
        raise ValueError("Song has no videoId.")

    existing = preview_path(video_id)
    if existing.is_file():
        return existing

    from types import SimpleNamespace
    obj = SimpleNamespace(
        title=song.get("title", "Unknown"),
        artist=song.get("artist", ""),
        album=song.get("album", ""),
        duration_seconds=int(song.get("durationSeconds", 0) or 0),
        video_id=video_id,
        source=song.get("source", "YouTube Music"),
        local_path=None,
    )
    downloaded = provider.download(obj, DOWNLOADS_DIR)

    # The provider's filename is based on the song title, not necessarily the
    # YouTube videoId. The playback URL, however, addresses the cache by
    # videoId, so the cached file must use the videoId as its filename.
    suffix = downloaded.suffix.lower()
    if suffix not in {".mp3", ".m4a", ".webm", ".opus", ".ogg"}:
        suffix = ".mp3"
    safe_id = "".join(ch for ch in video_id if ch.isalnum() or ch in "-_")
    destination = PREVIEW_DIR / f"{safe_id}{suffix}"

    if destination.resolve() != downloaded.resolve():
        shutil.copy2(downloaded, destination)
    try:
        downloaded.unlink()
    except OSError:
        pass

    manifest = load_preview_manifest()
    manifest[video_id] = {
        "title": obj.title,
        "artist": obj.artist,
        "folder": "",
        "file": destination.name,
    }
    save_preview_manifest(manifest)
    return destination


def playlist_file(playlist_id):
    safe = "".join(ch for ch in str(playlist_id) if ch.isalnum() or ch in "-_ ")
    safe = safe.strip().replace(" ", "_")
    if not safe:
        raise ValueError("Invalid playlist ID.")
    return PLAYLISTS_DIR / f"{safe}.json"


def load_playlists():
    playlists = []
    for path in sorted(PLAYLISTS_DIR.glob("*.json"), key=lambda p: p.name.lower()):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("id") and data.get("name"):
                data.setdefault("songs", [])
                playlists.append(data)
        except Exception:
            continue
    return playlists


def save_playlist(data):
    playlist_file(data["id"]).write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def game_playlists_dir():
    return GAME_PLAYLISTS_DIR


def _u32(value):
    return int(value).to_bytes(4, "little", signed=False)


def _ue_string(value):
    raw = str(value).encode("utf-8") + b"\x00"
    return _u32(len(raw)) + raw


def build_bjpl(name, song_names):
    """Serialize the UE-style .bjpl structure observed in the supplied game file.

    The custom-song playlist sample stores each song as an ObjectProperty string
    pointing at the transient Pagoda song catalog subsystem. We reproduce that
    structure for imported custom songs.
    """
    import uuid as _uuid
    out = bytearray()
    out += _u32(2)
    out += b"\x00"
    out += _ue_string("UniqueID")
    out += _ue_string("StructProperty")
    out += _u32(1)
    out += _ue_string("Guid")
    out += _u32(1)
    out += _ue_string("/Script/CoreUObject")
    out += _u32(0)
    out += _u32(0x10)
    out += _uuid.uuid4().bytes_le + b"\x31"

    out += _ue_string("Name")
    out += _ue_string("StrProperty")
    out += _u32(0)
    out += _u32(12)
    out += b"\x00"
    out += _ue_string(name)

    out += _ue_string("Songs")
    out += _ue_string("ArrayProperty")
    out += _u32(1)
    out += _ue_string("ObjectProperty")
    element_bytes = []
    # This is the path form used by the custom playlist supplied by the user.
    prefix = (
        "/Engine/Transient.GameEngine_2147482571:"
        "GI_PagodaGameInstance_C_2147482509."
        "PagodaSongCatalogSubsystem_2147482331."
    )
    for song_name in song_names:
        element_bytes.append(_ue_string(prefix + str(song_name)))
    payload = _u32(len(song_names)) + b"".join(element_bytes)
    out += _u32(0)
    out += _u32(len(payload))
    out += b"\x00"
    out += payload

    out += _ue_string("None")
    out += _u32(0)
    out += _u32(1)
    out += _u32(4269266416)
    out += _u32(4)
    return bytes(out)


def export_playlist(playlist):
    target_dir = game_playlists_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"Playlist_{str(playlist['id']).upper()}.bjpl"
    target = target_dir / filename
    songs = playlist.get("songs") or []
    song_names = [s.get("name") or s.get("title") or "Unknown" for s in songs]
    target.write_bytes(build_bjpl(playlist["name"], song_names))
    return target


def list_imported_songs(folder):
    folder = Path(folder)
    if not folder.is_dir():
        return []

    songs = []
    manifest = load_preview_manifest()
    folder_to_video = {
        str(item.get("folder")): video_id
        for video_id, item in manifest.items()
        if isinstance(item, dict) and item.get("folder")
    }
    for child in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir():
            continue

        meta_path = child / "Meta.json"
        audio_path = child / "Audio.ogg"
        if not meta_path.is_file() or not audio_path.is_file():
            continue

        try:
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            metadata = {}

        songs.append({
            "name": metadata.get("songName") or child.name,
            "artist": safe_artist(metadata),
            "tempo": metadata.get("tempo", 112),
            "beatOffset": metadata.get("beatOffset", 0),
            "folder": child.name,
            "previewId": folder_to_video.get(child.name),
        })

    return songs


def import_worker(job_id, songs):
    with import_lock:
        folder = Path(load_config().get("imported_folder", DEFAULT_GAME_FOLDER))

        if not folder.exists():
            set_job(
                job_id,
                state="failed",
                error=f"ImportedSongs folder does not exist: {folder}",
            )
            return

        imported_count = 0
        skipped_count = 0
        failures = []
        importer = GameImporter(
            folder,
            TEMPLATE_DIR,
            OUTPUT_DIR,
        )

        for index, song in enumerate(songs):
            title = song.get("title") or "Unknown"
            item_state = {
                "title": title,
                "artist": song.get("artist", ""),
                "status": "downloading",
                "error": "",
            }

            set_job(
                job_id,
                current=index,
                items_update={str(index): item_state},
            )

            downloaded_path = None

            try:
                from types import SimpleNamespace

                obj = SimpleNamespace(
                    title=title,
                    artist=song.get("artist", ""),
                    album=song.get("album", ""),
                    duration_seconds=int(song.get("durationSeconds", 0) or 0),
                    video_id=song.get("videoId"),
                    source=song.get("source", "YouTube Music"),
                    local_path=None,
                )

                downloaded_path = provider.download(
                    obj,
                    DOWNLOADS_DIR,
                )

                # Keep a copy for the in-app player. The game still receives
                # its normal Audio.ogg; the preview cache lives outside the
                # game folder and does not change Meta.json.
                preview_destination = PREVIEW_DIR / downloaded_path.name
                shutil.copy2(downloaded_path, preview_destination)

                item_state["status"] = "analyzing"
                set_job(
                    job_id,
                    current=index,
                    items_update={str(index): dict(item_state)},
                )

                imported, skipped = importer.import_files(
                    [{
                        "path": str(downloaded_path),
                        "title": obj.title,
                        "artist": obj.artist,
                        "album": obj.album,
                        "duration_seconds": obj.duration_seconds,
                    }],
                    replace_existing=True,
                )

                if imported:
                    imported_count += imported
                    item_state["status"] = "imported"

                    manifest = load_preview_manifest()
                    for imported_child in folder.iterdir():
                        if not imported_child.is_dir():
                            continue
                        meta_path = imported_child / "Meta.json"
                        if not meta_path.is_file():
                            continue
                        try:
                            meta = json.loads(meta_path.read_text(encoding="utf-8"))
                        except Exception:
                            continue
                        if str(meta.get("songName", "")).strip() == title.strip():
                            entry = manifest.get(str(obj.video_id), {})
                            entry.update({"title": title, "artist": obj.artist, "folder": imported_child.name, "file": preview_destination.name})
                            manifest[str(obj.video_id)] = entry
                            save_preview_manifest(manifest)
                            break

                    # Only remove the temporary online download after the
                    # importer verified Audio.ogg + Meta.json in the game folder.
                    try:
                        downloaded_path.unlink()
                    except OSError:
                        pass
                else:
                    skipped_count += skipped
                    item_state["status"] = "skipped"

            except Exception as exc:
                message = str(exc)
                failures.append(f"{title}: {message}")
                item_state["status"] = "failed"
                item_state["error"] = message
                # Keep the downloaded file on an import failure so it can be
                # inspected/retried instead of silently deleting it.

            set_job(
                job_id,
                current=index + 1,
                imported=imported_count,
                skipped=skipped_count,
                failed=len(failures),
                failures=list(failures),
                items_update={str(index): dict(item_state)},
            )

        set_job(
            job_id,
            state="complete",
            current=len(songs),
            imported=imported_count,
            skipped=skipped_count,
            failed=len(failures),
            failures=failures,
        )


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(fmt % args)

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header(
            "Access-Control-Allow-Methods",
            "GET,POST,DELETE,OPTIONS",
        )
        self.end_headers()
        self.wfile.write(body)

    def send_audio_file(self, path):
        import mimetypes
        from urllib.parse import unquote
        file_size = path.stat().st_size
        range_header = self.headers.get("Range")
        start = 0
        end = file_size - 1
        status = 200
        if range_header and range_header.startswith("bytes="):
            try:
                spec = range_header[6:].split(",", 1)[0].strip()
                left, right = spec.split("-", 1)
                if left:
                    start = int(left)
                if right:
                    end = int(right)
                else:
                    end = file_size - 1
                if start > end or start >= file_size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{file_size}")
                    self.end_headers()
                    return
                end = min(end, file_size - 1)
                status = 206
            except (ValueError, TypeError):
                start, end, status = 0, file_size - 1, 200

        mime = mimetypes.guess_type(path.name)[0] or "audio/mpeg"
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("Access-Control-Allow-Origin", "*")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        self.end_headers()

        with path.open("rb") as fh:
            fh.seek(start)
            remaining = length
            while remaining:
                chunk = fh.read(min(1024 * 1024, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    break
                remaining -= len(chunk)

    def do_OPTIONS(self):
        self.send_json(204, {})

    def _serve_preview(self, video_id):
        from urllib.parse import unquote
        import mimetypes

        video_id = unquote(str(video_id or "")).strip()
        if not video_id:
            return self.send_json(400, {"error": "Missing videoId."})

        path = preview_path(video_id)
        if not path.is_file():
            return self.send_json(404, {"error": "Preview audio not found."})

        size = path.stat().st_size
        mime = mimetypes.guess_type(path.name)[0] or "audio/mpeg"
        range_header = self.headers.get("Range")

        start = 0
        end = size - 1
        status = 200

        if range_header and range_header.startswith("bytes="):
            try:
                value = range_header[6:].split(",", 1)[0].strip()
                if "-" not in value:
                    raise ValueError
                start_text, end_text = value.split("-", 1)
                if start_text:
                    start = int(start_text)
                else:
                    suffix = int(end_text)
                    start = max(0, size - suffix)
                if end_text and start_text:
                    end = min(size - 1, int(end_text))
                if start < 0 or start >= size or end < start:
                    raise ValueError
                status = 206
            except (ValueError, TypeError):
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                return

        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-cache")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()

        with path.open("rb") as f:
            f.seek(start)
            remaining = length
            while remaining:
                chunk = f.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    break
                remaining -= len(chunk)

    def do_GET(self):
        try:
            if self.path.startswith("/api/preview/file"):
                from urllib.parse import urlparse, parse_qs
                query = parse_qs(urlparse(self.path).query)
                video_id = (query.get("videoId") or [""])[0]
                return self._serve_preview(video_id)

            if self.path == "/api/health":
                return self.send_json(200, {"ok": True})

            if self.path == "/api/config":
                config = load_config()
                config["game_playlists_folder"] = str(GAME_PLAYLISTS_DIR)
                return self.send_json(200, config)

            if self.path.startswith("/api/preview/file"):
                from urllib.parse import urlparse, parse_qs
                query = parse_qs(urlparse(self.path).query)
                video_id = (query.get("videoId") or [""])[0]
                path = preview_path(video_id)
                if not path.is_file():
                    return self.send_json(404, {"error": "Preview audio not cached."})
                return self.send_audio_file(path)

            if self.path == "/api/library":
                cfg = load_config()
                songs = list_imported_songs(
                    cfg.get("imported_folder", DEFAULT_GAME_FOLDER)
                )
                return self.send_json(200, {
                    "folder": cfg.get(
                        "imported_folder",
                        DEFAULT_GAME_FOLDER,
                    ),
                    "songs": songs,
                })

            if self.path == "/api/playlists":
                return self.send_json(200, {"playlists": load_playlists()})

            if self.path.startswith("/api/playlists/"):
                from urllib.parse import unquote
                playlist_id = unquote(self.path[len("/api/playlists/"):])
                path = playlist_file(playlist_id)
                if not path.is_file():
                    return self.send_json(404, {"error": "Playlist not found."})
                try:
                    return self.send_json(200, json.loads(path.read_text(encoding="utf-8")))
                except Exception:
                    return self.send_json(500, {"error": "Playlist file is invalid."})

            if self.path.startswith("/api/import/status"):
                from urllib.parse import urlparse, parse_qs

                query = parse_qs(urlparse(self.path).query)
                job_id = (query.get("job") or [""])[0]
                job = get_job(job_id)
                if not job:
                    return self.send_json(404, {"error": "Import job not found."})
                return self.send_json(200, job)

            return self.send_json(404, {"error": "Not found"})
        except Exception as exc:
            return self.send_json(500, {"error": str(exc)})

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8")) if raw else {}

    def do_DELETE(self):
        try:
            if self.path.startswith("/api/playlists/"):
                from urllib.parse import unquote
                playlist_id = unquote(self.path[len("/api/playlists/"):])
                path = playlist_file(playlist_id)
                if not path.is_file():
                    return self.send_json(404, {"error": "Playlist not found."})
                path.unlink()
                return self.send_json(200, {"ok": True})

            if not self.path.startswith("/api/library/"):
                return self.send_json(404, {"error": "Not found."})

            from urllib.parse import unquote

            folder_name = unquote(self.path[len("/api/library/"):])
            if not folder_name or folder_name in {".", ".."}:
                return self.send_json(400, {"error": "Invalid song folder."})

            cfg = load_config()
            root = Path(cfg.get("imported_folder", DEFAULT_GAME_FOLDER)).resolve()
            target = (root / folder_name).resolve()

            # Never allow deleting outside ImportedSongs.
            if root not in target.parents or target == root:
                return self.send_json(400, {"error": "Invalid song path."})

            if not target.is_dir():
                return self.send_json(404, {"error": "Song not found."})

            import shutil
            shutil.rmtree(target)
            return self.send_json(200, {"ok": True})
        except Exception as exc:
            return self.send_json(500, {"error": str(exc)})

    def do_POST(self):
        try:
            if self.path == "/api/search":
                data = self.read_json()
                query = str(data.get("query", "")).strip()
                limit = max(1, min(int(data.get("limit", 20)), 50))

                if not query:
                    return self.send_json(
                        400,
                        {"error": "Search query is empty."},
                    )

                results = searcher.search(query, limit=limit)
                return self.send_json(
                    200,
                    {"results": [song_to_dict(x) for x in results]},
                )

            if self.path == "/api/config":
                data = self.read_json()
                folder = str(data.get("imported_folder", "")).strip()

                if not folder:
                    return self.send_json(
                        400,
                        {"error": "ImportedSongs folder is empty."},
                    )

                cfg = load_config()
                cfg["imported_folder"] = folder
                save_config(cfg)
                return self.send_json(200, cfg)

            if self.path == "/api/preview":
                data = self.read_json()
                song = data.get("song") or {}
                try:
                    path = cache_preview(song)
                except Exception as exc:
                    return self.send_json(500, {"error": str(exc)})
                return self.send_json(200, {"url": f"{API_BASE}/preview/file?videoId={song.get('videoId', '')}", "file": path.name})

            if self.path == "/api/playlists":
                data = self.read_json()
                name = str(data.get("name", "")).strip()
                if not name:
                    return self.send_json(400, {"error": "Playlist name is empty."})
                songs = data.get("songs") or []
                playlist = {
                    "id": uuid.uuid4().hex,
                    "name": name,
                    "songs": songs,
                }
                save_playlist(playlist)
                return self.send_json(201, playlist)

            if self.path == "/api/playlists/export":
                data = self.read_json()
                playlist_id = str(data.get("id", "")).strip()
                path = playlist_file(playlist_id)
                if not path.is_file():
                    return self.send_json(404, {"error": "Playlist not found."})
                playlist = json.loads(path.read_text(encoding="utf-8"))
                target = export_playlist(playlist)
                return self.send_json(200, {"ok": True, "path": str(target), "file": target.name})

            if self.path.startswith("/api/playlists/"):
                from urllib.parse import unquote
                playlist_id = unquote(self.path[len("/api/playlists/"):])
                data = self.read_json()
                name = str(data.get("name", "")).strip()
                if not name:
                    return self.send_json(400, {"error": "Playlist name is empty."})
                playlist = {
                    "id": playlist_id,
                    "name": name,
                    "songs": data.get("songs") or [],
                }
                save_playlist(playlist)
                return self.send_json(200, playlist)

            if self.path == "/api/import/start":
                data = self.read_json()
                songs = data.get("songs") or []

                if not songs:
                    return self.send_json(
                        400,
                        {"error": "Queue is empty."},
                    )

                job_id = uuid.uuid4().hex
                jobs[job_id] = {
                    "state": "queued",
                    "current": 0,
                    "total": len(songs),
                    "imported": 0,
                    "skipped": 0,
                    "failed": 0,
                    "failures": [],
                    "items": [
                        {
                            "title": s.get("title", "Unknown"),
                            "artist": s.get("artist", ""),
                            "status": "waiting",
                            "error": "",
                        }
                        for s in songs
                    ],
                }

                # Start only one actual import job at a time.
                threading.Thread(
                    target=import_worker,
                    args=(job_id, songs),
                    daemon=True,
                    name=f"import-{job_id[:8]}",
                ).start()

                return self.send_json(202, {"job": job_id})

            return self.send_json(404, {"error": "Not found"})
        except Exception as exc:
            return self.send_json(500, {"error": str(exc)})


if __name__ == "__main__":
    print(f"Game Music Manager backend: http://{HOST}:{PORT}")
    print("Keep this terminal open while using the React UI.")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
