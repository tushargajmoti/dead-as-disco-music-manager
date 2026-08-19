import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from importer.game_importer import GameImporter, get_ffmpeg_path


class FfmpegPathTests(unittest.TestCase):
    def test_linux_resolves_ffmpeg_from_path(self):
        result = get_ffmpeg_path(
            platform="linux",
            executable_lookup=lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None,
        )

        self.assertEqual(result, Path("/usr/bin/ffmpeg"))

    def test_linux_reports_when_ffmpeg_is_missing(self):
        with self.assertRaisesRegex(FileNotFoundError, "FFmpeg was not found on PATH"):
            get_ffmpeg_path(platform="linux", executable_lookup=lambda _name: None)

    def test_windows_uses_the_bundled_development_executable(self):
        expected = Path(__file__).resolve().parent.parent / "tools" / "ffmpeg.exe"

        self.assertEqual(get_ffmpeg_path(platform="win32"), expected)


class GameImporterTests(unittest.TestCase):
    @patch("importer.game_importer.generate_unique_song_id", return_value=1234)
    @patch("importer.game_importer.analyze_audio")
    @patch("importer.game_importer.subprocess.run")
    def test_missing_optional_detector_still_imports_song(
        self, run_process, analyze_audio, _generate_id
    ):
        analyze_audio.side_effect = FileNotFoundError("Detector unavailable.")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "song.mp3"
            source.touch()
            template = root / "template"
            template.mkdir()
            (template / "Meta.json").write_text(
                json.dumps({"songName": "base", "tempo": 112, "beatOffset": 0}),
                encoding="utf-8",
            )
            game_folder = root / "ImportedSongs"
            output_folder = root / "output"

            def create_converted_audio(command, **_kwargs):
                Path(command[-1]).touch()
                return SimpleNamespace(returncode=0)

            run_process.side_effect = create_converted_audio
            importer = GameImporter(game_folder, template, output_folder)

            imported, skipped = importer.import_files(
                [{"path": str(source), "title": "Test Song"}]
            )

            metadata = json.loads(
                (game_folder / "Test Song" / "Meta.json").read_text(encoding="utf-8")
            )

        self.assertEqual((imported, skipped), (1, 0))
        self.assertEqual(metadata["tempo"], 112)
        self.assertEqual(metadata["beatOffset"], 0)


if __name__ == "__main__":
    unittest.main()
