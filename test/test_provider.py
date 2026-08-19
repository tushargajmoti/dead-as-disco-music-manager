import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from download.provider import YouTubeAudioProvider


class YouTubeAudioProviderTests(unittest.TestCase):
    @patch("download.provider.yt_dlp.YoutubeDL")
    def test_download_prefers_audio_and_falls_back_to_combined_media(self, youtube_dl):
        song = SimpleNamespace(video_id="video-id", title="Test Song")

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "video-id.mp3"

            def create_download(_urls):
                output.touch()

            youtube_dl.return_value.__enter__.return_value.download.side_effect = (
                create_download
            )

            result = YouTubeAudioProvider().download(song, Path(directory))

        options = youtube_dl.call_args.args[0]
        self.assertEqual(options["format"], "bestaudio/best")
        self.assertEqual(result, output)

    @patch("download.provider.yt_dlp.YoutubeDL")
    def test_download_enables_the_node_javascript_runtime(self, youtube_dl):
        song = SimpleNamespace(video_id="video-id", title="Test Song")

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "video-id.mp3"
            youtube_dl.return_value.__enter__.return_value.download.side_effect = (
                lambda _urls: output.touch()
            )

            YouTubeAudioProvider().download(song, Path(directory))

        options = youtube_dl.call_args.args[0]
        self.assertEqual(options["js_runtimes"], {"node": {}})

    @patch("download.provider.yt_dlp.YoutubeDL")
    def test_download_filename_uses_video_id_to_avoid_title_collisions(self, youtube_dl):
        song = SimpleNamespace(video_id="unique-video", title="Shared Title")

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "unique-video.mp3"
            youtube_dl.return_value.__enter__.return_value.download.side_effect = (
                lambda _urls: output.touch()
            )

            result = YouTubeAudioProvider().download(song, Path(directory))

        options = youtube_dl.call_args.args[0]
        self.assertTrue(options["outtmpl"].endswith("unique-video.%(ext)s"))
        self.assertEqual(result, output)


if __name__ == "__main__":
    unittest.main()
