import sys
import json
import re
import shutil
import subprocess
import secrets
from pathlib import Path

from importer.arrowvortex_analyzer import analyze_audio

def generate_unique_song_id(existing_ids: set[int]) -> int:
    """Generate a unique non-zero 32-bit ID for a game song."""
    while True:
        unique_id = secrets.randbits(32)

        # 0 is not useful as a song ID.
        if unique_id == 0:
            continue

        if unique_id not in existing_ids:
            return unique_id

        

def get_ffmpeg_path(platform=None, executable_lookup=None):
    """Resolve FFmpeg from the bundle on Windows or PATH on POSIX systems."""
    platform = platform or sys.platform
    executable_lookup = executable_lookup or shutil.which

    if platform == "win32" and getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent

        # PyInstaller 6 onedir layout
        internal_ffmpeg = base / "_internal" / "tools" / "ffmpeg.exe"
        if internal_ffmpeg.exists():
            return internal_ffmpeg

        # Fallback for older/alternate layouts
        return base / "tools" / "ffmpeg.exe"

    if platform == "win32":
        return Path(__file__).resolve().parent.parent / "tools" / "ffmpeg.exe"

    executable = executable_lookup("ffmpeg")
    if executable:
        return Path(executable)

    raise FileNotFoundError(
        "FFmpeg was not found on PATH. Install ffmpeg and restart the application."
    )

class GameImporter:
    """MP3/audio -> Audio.ogg + Meta.json -> game's ImportedSongs."""

    def __init__(self, game_folder: Path, template_folder: Path, output_folder: Path):
        self.game_folder = Path(game_folder)
        self.template_folder = Path(template_folder)
        self.output_folder = Path(output_folder)

    def import_files(self, items, replace_existing=True):
        self.game_folder.mkdir(parents=True, exist_ok=True)

        # Track IDs already present in ImportedSongs so every newly
        # imported song receives its own catalog identity.
        existing_ids: set[int] = set()
        if self.output_folder.exists():
            for existing_meta in self.output_folder.rglob("Meta.json"):
                try:
                    existing_data = json.loads(
                        existing_meta.read_text(encoding="utf-8-sig")
                    )
                    existing_id = existing_data.get("uniqueId")
                    if isinstance(existing_id, int) and 0 < existing_id <= 0xFFFFFFFF:
                        existing_ids.add(existing_id)
                except (OSError, json.JSONDecodeError):
                    continue

        imported = 0
        skipped = 0

        for raw_item in items:
            if isinstance(raw_item, dict):
                input_file = Path(raw_item["path"])
                title = raw_item.get("title") or input_file.stem
                artist = raw_item.get("artist") or ""
                album = raw_item.get("album") or ""
                duration = int(raw_item.get("duration_seconds") or 0)
            else:
                input_file = Path(raw_item)
                title = input_file.stem
                artist = ""
                album = ""
                duration = 0

            if not input_file.is_file():
                raise FileNotFoundError(
                    f"Audio file not found: {input_file}"
                )

            folder_name = re.sub(
                r'[<>:"/\\|?*]',
                "_",
                title,
            )
            folder_name = re.sub(
                r"\s+",
                " ",
                folder_name,
            ).strip()[:180] or input_file.stem

            destination = self.game_folder / folder_name

            if destination.exists():
                if replace_existing:
                    shutil.rmtree(destination)
                else:
                    skipped += 1
                    continue

            song_folder = self.output_folder / folder_name
            if song_folder.exists():
                shutil.rmtree(song_folder)
            song_folder.mkdir(parents=True, exist_ok=True)

            ogg_file = song_folder / "Audio.ogg"

            subprocess.run(
                [
                    str(get_ffmpeg_path()),
                    "-y",
                    "-i",
                    str(input_file),
                    "-c:a",
                    "libvorbis",
                    "-q:a",
                    "5",
                    str(ogg_file),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

            template = self.template_folder / "Meta.json"
            if not template.exists():
                raise FileNotFoundError(
                    f"Template Meta.json not found: {template}"
                )

            metadata = json.loads(
                template.read_text(encoding="utf-8")
            )

            metadata["songName"] = title

            # Give every imported song its own persistent catalog identity.
            # The previous template reused the same uniqueId for every song,
            # which caused conflicts when those songs were placed in playlists.
            metadata["uniqueId"] = generate_unique_song_id(existing_ids)
            existing_ids.add(metadata["uniqueId"])

            # Match the game's imported-song convention: the Unreal asset
            # name follows the song name rather than the template's "base".
            metadata["uEAssetName"] = title

            # Keep the game's existing schema. If performedBy exists,
            # populate it for the companion app and game UI.
            if "performedBy" in metadata and artist:
                metadata["performedBy"] = [artist]

            if "title" in metadata:
                metadata["title"] = title
            if "artist" in metadata:
                metadata["artist"] = artist
            if "album" in metadata:
                metadata["album"] = album
            if "duration" in metadata and duration:
                metadata["duration"] = duration
            if "durationSeconds" in metadata and duration:
                metadata["durationSeconds"] = duration

            # Analyze the source audio with our standalone ArrowVortex
            # implementation before writing the game metadata.
            # beatOffset is stored by the game in milliseconds.
            try:
                analysis = analyze_audio(input_file)
            except FileNotFoundError as exc:
                # The current ArrowVortex detector is Windows-only and is not
                # distributed with the repository. Import remains useful on
                # other platforms by retaining the template's defaults.
                print(f"WARNING: {exc} Using default tempo metadata.", flush=True)
            else:
                if "tempo" in metadata:
                    metadata["tempo"] = analysis.bpm
                if "beatOffset" in metadata:
                    metadata["beatOffset"] = int(round(analysis.beat_offset_ms))

                # Keep the game's analysis-result block synchronized too.
                analyse_result = metadata.get("analyseResult")
                if isinstance(analyse_result, dict):
                    analyse_result["bAnalyseSuccessful"] = True
                    analyse_result["bFoundTempo"] = True
                    analyse_result["bFoundOffset"] = True
                    analyse_result["tempo"] = analysis.bpm
                    analyse_result["beatOffset"] = int(round(analysis.beat_offset_ms))
                    analyse_result["fitQuality"] = analysis.fitness
                    analyse_result["errorCode"] = {
                        "code": 0,
                        "messageKey": "None",
                        "message": "",
                    }

            meta_file = song_folder / "Meta.json"
            meta_file.write_text(
                json.dumps(
                    metadata,
                    indent=4,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            shutil.copytree(
                song_folder,
                destination,
                dirs_exist_ok=True,
            )

            final_ogg = destination / "Audio.ogg"
            final_meta = destination / "Meta.json"

            if not final_ogg.is_file() or not final_meta.is_file():
                raise IOError(
                    f"Import verification failed for '{title}'."
                )

            imported += 1

        return imported, skipped
