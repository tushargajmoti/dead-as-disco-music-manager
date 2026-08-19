import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import backend


class ImportAudioCacheTests(unittest.TestCase):
    def test_import_reuses_cached_preview_without_downloading_again(self):
        song = SimpleNamespace(video_id="video-id", title="Shared Title")

        with tempfile.TemporaryDirectory() as directory:
            preview_dir = Path(directory)
            cached = preview_dir / "video-id.mp3"
            cached.touch()

            with (
                patch.object(backend, "PREVIEW_DIR", preview_dir),
                patch.object(backend.provider, "download") as download,
            ):
                result, was_downloaded = backend.acquire_import_audio(song)

        self.assertEqual(result, cached)
        self.assertFalse(was_downloaded)
        download.assert_not_called()


class ImportFolderConfigurationTests(unittest.TestCase):
    def test_process_starts_with_no_import_folder(self):
        with patch.object(backend, "_session_imported_folder", ""):
            self.assertEqual(backend.load_config()["imported_folder"], "")
            self.assertIsNone(backend.configured_import_folder())

    def test_selected_folder_is_kept_only_in_process_memory(self):
        with patch.object(backend, "_session_imported_folder", ""):
            backend.set_configured_import_folder("/games/ImportedSongs")

            self.assertEqual(
                backend.configured_import_folder(),
                Path("/games/ImportedSongs"),
            )


if __name__ == "__main__":
    unittest.main()
