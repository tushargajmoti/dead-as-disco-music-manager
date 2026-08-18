from dataclasses import dataclass
from pathlib import Path


@dataclass
class SongResult:
    title: str
    artist: str
    album: str
    duration_seconds: int
    video_id: str
    source: str = "YouTube Music"
    local_path: str | None = None
    thumbnail: str = ""

    @property
    def duration_text(self):
        s = int(self.duration_seconds or 0)
        return f"{s // 60}:{s % 60:02d}"


class YouTubeMusicSearch:
    def __init__(self):
        try:
            from ytmusicapi import YTMusic
        except ImportError:
            raise RuntimeError(
                "ytmusicapi is not installed.\n"
                "Run: python -m pip install ytmusicapi"
            )
        self.yt = YTMusic()

    def search(self, query, limit=20):
        raw = self.yt.search(query, filter="songs", limit=limit)
        results = []

        for item in raw:
            video_id = item.get("videoId")
            if not video_id:
                continue

            artists = item.get("artists") or []
            artist = ", ".join(
                a.get("name", "")
                for a in artists
                if a.get("name")
            )

            album = (item.get("album") or {}).get("name", "")

            thumbnails = item.get("thumbnails") or []
            thumbnail = ""
            if thumbnails:
                thumbnail = thumbnails[-1].get("url", "")

            results.append(
                SongResult(
                    title=item.get("title", "Unknown"),
                    artist=artist or "Unknown",
                    album=album or "",
                    duration_seconds=int(
                        item.get("duration_seconds") or 0
                    ),
                    video_id=video_id,
                    thumbnail=thumbnail,
                )
            )

        return results

    def local_result(self, path: Path):
        return SongResult(
            title=path.stem,
            artist="Local file",
            album="",
            duration_seconds=0,
            video_id=f"local:{path.resolve()}",
            source="Local",
            local_path=str(path.resolve()),
        )
