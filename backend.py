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

DEFAULT_GAME_FOLDER = ""

searcher = YouTubeMusicSearch()
provider = YouTubeAudioProvider()

jobs = {}
jobs_lock = threading.Lock()
import_lock = threading.Lock()
_session_imported_folder = DEFAULT_GAME_FOLDER


def load_config():
    return {"imported_folder": _session_imported_folder}


def configured_import_folder():
    value = _session_imported_folder.strip()
    return Path(value) if value else None


def set_configured_import_folder(folder):
    global _session_imported_folder
    _session_imported_folder = str(folder).strip()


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


def acquire_import_audio(song):
    """Reuse cached preview audio or download and cache it for importing."""
    cached = preview_path(song.video_id)
    if cached.is_file():
        return cached, False

    downloaded = provider.download(song, DOWNLOADS_DIR)
    preview_destination = PREVIEW_DIR / downloaded.name
    shutil.copy2(downloaded, preview_destination)
    return downloaded, True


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


def _read_u32(data, offset):
    return int.from_bytes(data[offset:offset + 4], "little", signed=False)


def _locate_bjpl_songs(data):
    songs = data.find(b"Songs\x00")
    if songs < 0:
        raise ValueError("Base BJPL template is missing the Songs property.")
    array_prop = data.find(b"ArrayProperty\x00", songs)
    object_prop = data.find(b"ObjectProperty\x00", array_prop)
    if array_prop < 0 or object_prop < 0:
        raise ValueError("Base BJPL template has an invalid Songs structure.")
    header = object_prop + len(b"ObjectProperty\x00")
    song_start = header + 13
    none = data.find(b"None\x00", song_start)
    if none < 0:
        raise ValueError("Base BJPL template is missing the None marker.")
    return header, song_start, none


def _extract_bjpl_reference_prefix(data):
    start = data.find(b"/Engine/")
    if start < 0:
        raise ValueError("Base BJPL template has no song reference.")
    end = data.find(b"\x00", start)
    if end < 0:
        raise ValueError("Base BJPL song reference is not terminated.")
    reference = data[start:end].decode("utf-8")
    dot = reference.rfind(".")
    if dot < 0:
        raise ValueError("Could not determine the song reference prefix.")
    return reference[:dot + 1]


def _build_bjpl_song_entry(reference_prefix, song_name):
    reference = reference_prefix + str(song_name)
    raw = reference.encode("utf-8") + b"\x00"
    return _u32(len(raw)) + raw


def _build_bjpl_uid_tail(songs):
    out = bytearray()
    out += _u32(0)
    out += _u32(len(songs))
    for index, song in enumerate(songs):
        out += _u32(int(song["unique_id"]))
        out += _u32(index)
    return bytes(out)


def _replace_bjpl_playlist_name(data, playlist_name):
    """
    Replace the BJPL playlist Name with variable length.

    Verified game-generated layout:

        [4 bytes reserved/zero]
        [4 bytes PropertySize]
        [1 byte  ArrayIndex]
        [4 bytes FStringSize]
        [Name bytes]
        [00]

    For a 10-byte name:
        PropertySize = 15
        ArrayIndex   = 0
        FStringSize  = 11

    Both size fields are resized; the one-byte ArrayIndex is preserved.
    """
    import struct

    name_prop = data.find(b"Name\x00")
    if name_prop < 0:
        raise ValueError("Base BJPL template has no playlist Name property.")

    region_start = name_prop + len(b"Name\x00")

    # The base template's existing name is used to locate the real Songs
    # property. This avoids accidentally treating the word "Songs" inside
    # a new playlist name as the Songs property.
    search_end = data.find(b"Songs\x00", region_start)
    if search_end < 0:
        raise ValueError("Base BJPL template has no Songs property.")

    # Locate the existing playlist-name string in the Name-property region.
    region = data[region_start:search_end]
    candidates = []
    candidate_start = None

    for i, value in enumerate(region):
        if 32 <= value <= 126:
            if candidate_start is None:
                candidate_start = i
        elif candidate_start is not None:
            candidates.append(region[candidate_start:i])
            candidate_start = None

    if candidate_start is not None:
        candidates.append(region[candidate_start:])

    candidates = [item for item in candidates if item != b"StrProperty"]

    if not candidates:
        raise ValueError(
            "Could not locate the playlist name in the base BJPL template."
        )

    old_name = candidates[-1]
    position = data.find(old_name, region_start, search_end)

    if position < 0:
        raise ValueError("Could not locate the playlist name bytes.")

    # The actual Songs property begins after the old name in the template.
    songs_prop = data.find(
        b"Songs\x00",
        position + len(old_name) + 1,
    )
    if songs_prop < 0:
        raise ValueError("Could not locate the Songs property after playlist name.")

    try:
        new_name = str(playlist_name).encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError(
            "Playlist names currently support ASCII characters only."
        ) from exc

    if not 1 <= len(new_name) <= 255:
        raise ValueError(
            f"Playlist name must be 1-255 ASCII bytes. Received {len(new_name)}."
        )

    property_size_pos = position - 9
    array_index_pos = position - 5
    fstring_size_pos = position - 4

    if property_size_pos < region_start:
        raise ValueError("Invalid playlist Name property layout.")

    old_property_size = int.from_bytes(
        data[property_size_pos:property_size_pos + 4],
        "little",
        signed=False,
    )
    old_array_index = data[array_index_pos]
    old_fstring_size = int.from_bytes(
        data[fstring_size_pos:fstring_size_pos + 4],
        "little",
        signed=False,
    )

    expected_old_fstring_size = len(old_name) + 1
    expected_old_property_size = len(old_name) + 5

    if old_fstring_size != expected_old_fstring_size:
        raise ValueError(
            "Existing playlist Name FString is inconsistent: "
            f"stored={old_fstring_size}, expected={expected_old_fstring_size}."
        )

    if old_property_size != expected_old_property_size:
        raise ValueError(
            "Existing playlist Name property size is inconsistent: "
            f"stored={old_property_size}, expected={expected_old_property_size}."
        )

    new_fstring_size = len(new_name) + 1
    new_property_size = len(new_name) + 5

    replacement = (
        struct.pack("<I", new_property_size)
        + bytes([old_array_index])
        + struct.pack("<I", new_fstring_size)
        + new_name
        + b"\x00"
    )

    return (
        data[:property_size_pos]
        + replacement
        + data[position + len(old_name) + 1:]
    )


def build_bjpl(name, songs):
    """Build a game-compatible BJPL from song names + Unique IDs.

    The stable outer structure, playlist GUID, properties and reference prefix
    come from the game-generated three_songs.bjpl template. The Songs array and
    UID/index tail are rebuilt for the selected songs.
    """
    if not songs:
        raise ValueError("A playlist must contain at least one song.")

    template_path = RESOURCE_DIR / "playlist_research" / "references" / "three_songs.bjpl"
    if not template_path.is_file():
        template_path = RESOURCE_DIR / "template" / "three_songs.bjpl"
    if not template_path.is_file():
        raise FileNotFoundError(
            "Could not find the base BJPL template. Expected "
            "playlist_research/references/three_songs.bjpl or template/three_songs.bjpl."
        )

    template = template_path.read_bytes()
    header, song_start, none = _locate_bjpl_songs(template)
    reference_prefix = _extract_bjpl_reference_prefix(template)

    entries = [
        _build_bjpl_song_entry(reference_prefix, song["name"])
        for song in songs
    ]
    entry_blob = b"".join(entries)
    stored_array_size = 4 + len(entry_blob)
    count_field = len(entries) * 256
    array_section = (
        _u32(0)
        + _u32(stored_array_size)
        + _u32(count_field)
        + b"\x00"
        + entry_blob
    )

    old_array_size = _read_u32(template, header + 4)
    old_array_end = song_start + old_array_size - 4
    preserved_gap = template[old_array_end:none]
    if preserved_gap != b"\x05\x00\x00\x00":
        raise ValueError("Base BJPL template has unexpected bytes before None.")

    data = template[:header] + array_section + preserved_gap + template[none:]
    new_none = data.find(b"None\x00", header)
    if new_none < 0:
        raise ValueError("None marker disappeared while rebuilding the BJPL.")

    uid_tail = _build_bjpl_uid_tail(songs)
    data = data[:new_none + len(b"None\x00")] + uid_tail
    data = _replace_bjpl_playlist_name(data, name)
    return bytes(data)


def _metadata_for_playlist_song(folder_name):
    configured_folder = configured_import_folder()
    if configured_folder is None:
        raise ValueError("ImportedSongs folder is not configured.")
    root = configured_folder.resolve()
    folder = str(folder_name or "").strip()
    if not folder or folder in {".", ".."}:
        raise ValueError("Playlist contains a song without an imported game folder.")
    target = (root / folder).resolve()
    if root not in target.parents or target == root or not target.is_dir():
        raise ValueError(f"Imported song folder not found: {folder}")
    meta_path = target / "Meta.json"
    if not meta_path.is_file():
        raise ValueError(f"Meta.json not found for imported song: {folder}")
    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    if "uniqueId" not in metadata:
        raise ValueError(f"Meta.json has no uniqueId: {folder}")
    return {
        "name": str(metadata.get("songName") or target.name),
        "unique_id": int(metadata["uniqueId"]),
    }


def export_playlist(playlist):
    target_dir = game_playlists_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    songs = []
    for item in playlist.get("songs") or []:
        songs.append(_metadata_for_playlist_song(item.get("folder")))
    if not songs:
        raise ValueError("Playlist has no songs.")
    filename = f"Playlist_{str(playlist['id']).upper()}.bjpl"
    target = target_dir / filename
    target.write_bytes(build_bjpl(playlist["name"], songs))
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
            "uniqueId": metadata.get("uniqueId"),
            "artist": safe_artist(metadata),
            "tempo": metadata.get("tempo", 112),
            "beatOffset": metadata.get("beatOffset", 0),
            "folder": child.name,
            "previewId": folder_to_video.get(child.name),
        })

    return songs


def import_worker(job_id, songs):
    with import_lock:
        folder = configured_import_folder()

        if folder is None:
            set_job(
                job_id,
                state="failed",
                error="ImportedSongs folder is not configured.",
            )
            return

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
            downloaded_for_import = False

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

                downloaded_path, downloaded_for_import = acquire_import_audio(obj)
                preview_destination = preview_path(obj.video_id)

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
                    if downloaded_for_import:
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
                folder = configured_import_folder()
                songs = list_imported_songs(folder) if folder else []
                return self.send_json(200, {
                    "folder": cfg.get("imported_folder", DEFAULT_GAME_FOLDER),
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

                playlist_id = unquote(
                    self.path[len("/api/playlists/"):]
                ).strip()

                if not playlist_id:
                    return self.send_json(
                        400,
                        {"error": "Invalid playlist ID."},
                    )

                # Delete the app's local playlist definition.
                local_path = playlist_file(playlist_id)

                # Exported BJPL uses exactly this deterministic filename.
                game_path = game_playlists_dir() / (
                    f"Playlist_{playlist_id.upper()}.bjpl"
                )

                local_deleted = False
                game_deleted = False

                if local_path.is_file():
                    local_path.unlink()
                    local_deleted = True

                if game_path.is_file():
                    game_path.unlink()
                    game_deleted = True

                if not local_deleted and not game_deleted:
                    return self.send_json(
                        404,
                        {"error": "Playlist not found."},
                    )

                return self.send_json(
                    200,
                    {
                        "ok": True,
                        "local_deleted": local_deleted,
                        "game_deleted": game_deleted,
                    },
                )

            if not self.path.startswith("/api/library/"):
                return self.send_json(404, {"error": "Not found."})

            from urllib.parse import unquote

            folder_name = unquote(self.path[len("/api/library/"):])
            if not folder_name or folder_name in {".", ".."}:
                return self.send_json(400, {"error": "Invalid song folder."})

            configured_folder = configured_import_folder()
            if configured_folder is None:
                return self.send_json(400, {"error": "ImportedSongs folder is not configured."})
            root = configured_folder.resolve()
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

                set_configured_import_folder(folder)
                return self.send_json(200, load_config())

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

                try:
                    target = export_playlist(playlist)
                except Exception as exc:
                    import traceback
                    print("\n=== PLAYLIST EXPORT FAILED ===", flush=True)
                    traceback.print_exc()
                    print("=== END PLAYLIST EXPORT ERROR ===\n", flush=True)
                    return self.send_json(
                        500,
                        {"error": str(exc), "stage": "BJPL export"},
                    )

                return self.send_json(
                    200,
                    {"ok": True, "path": str(target), "file": target.name},
                )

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
