from pathlib import Path
import re
import yt_dlp

class AudioProvider:
    """Interface for replaceable audio-acquisition providers."""

    name = "Base Provider"

    def download(self, song, output_dir: Path) -> Path:
        raise NotImplementedError


class YouTubeAudioProvider(AudioProvider):
    """Obtain an audio file from the YouTube URL represented by SongResult.

    Use this only for content you are permitted to download. This provider is
    deliberately isolated so it can be replaced later without changing search
    or game-import code.
    """

    name = "YouTube / yt-dlp"

    @staticmethod
    def _safe_name(name: str) -> str:
        name = re.sub(r'[<>:"/\\|?*]', "_", name)
        name = re.sub(r"\s+", " ", name).strip()
        return name[:180] or "download"

    def download(self, song, output_dir: Path) -> Path:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        if not song.video_id:
            raise ValueError(f"No video ID available for: {song.title}")

        url = f"https://www.youtube.com/watch?v={song.video_id}"
        safe_id = self._safe_name(str(song.video_id))

        # yt-dlp downloads the best available audio stream and lets FFmpeg
        # convert it to MP3. The existing importer will then make Audio.ogg.
        outtmpl = str(output_dir / f"{safe_id}.%(ext)s")

        options = {
            "cookiesfrombrowser": ("firefox",),
            # YouTube increasingly requires its player challenges to be
            # evaluated before all media formats are exposed. Node is already
            # a development prerequisite for the Electron application.
            "js_runtimes": {"node": {}},
            # Prefer an audio-only stream, but some music videos expose only
            # combined streams. FFmpeg extracts the audio in either case.
            "format": "bestaudio/best",
            "outtmpl": outtmpl,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": False,
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        }

        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([url])

        mp3 = output_dir / f"{safe_id}.mp3"
        if mp3.exists():
            return mp3

        # Some yt-dlp/FFmpeg combinations may retain another audio extension.
        candidates = sorted(
            output_dir.glob(f"{safe_id}.*"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for candidate in candidates:
            if candidate.suffix.lower() in {".mp3", ".m4a", ".webm", ".opus", ".wav", ".flac"}:
                return candidate

        raise FileNotFoundError(
            f"yt-dlp finished but no audio file was found for '{song.title}'."
        )
