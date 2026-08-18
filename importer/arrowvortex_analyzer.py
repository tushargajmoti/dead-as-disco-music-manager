import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TempoAnalysis:
    bpm: float
    beat_offset_ms: float
    fitness: float


def get_arrowvortex_path() -> Path:
    """Locate the bundled ArrowVortex detector in dev and PyInstaller builds."""
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent

        # PyInstaller 6 onedir layout used by this project.
        internal_detector = base / "_internal" / "tools" / "arrowvortex_detector.exe"
        if internal_detector.exists():
            return internal_detector

        # Fallback for older/alternate layouts.
        detector = base / "tools" / "arrowvortex_detector.exe"
        if detector.exists():
            return detector

        return internal_detector

    return Path(__file__).resolve().parent.parent / "tools" / "arrowvortex_detector.exe"


def analyze_audio(audio_file: Path, timeout_seconds: int = 300) -> TempoAnalysis:
    """Run the standalone ArrowVortex detector and extract its final result.

    The current detector intentionally keeps its human-readable console output,
    so this bridge extracts the labeled Final BPM, Offset (ms), and Fitness lines.
    """
    audio_file = Path(audio_file).resolve()
    detector = get_arrowvortex_path()

    if not detector.is_file():
        raise FileNotFoundError(
            "ArrowVortex detector not found. Expected: "
            f"{detector}"
        )

    if not audio_file.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_file}")

    creationflags = 0
    if sys.platform == "win32":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    try:
        completed = subprocess.run(
            [str(detector), str(audio_file)],
            cwd=str(detector.parent),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            creationflags=creationflags,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"ArrowVortex analysis timed out after {timeout_seconds} seconds."
        ) from exc
    except OSError as exc:
        raise RuntimeError(
            f"Could not start ArrowVortex detector: {exc}"
        ) from exc

    output = completed.stdout or ""
    print("\n===== ARROWVORTEX RAW OUTPUT =====")
    print(output)
    print("===== END ARROWVORTEX RAW OUTPUT =====\n")

    if completed.returncode != 0:
        tail = output[-4000:].strip()
        raise RuntimeError(
            "ArrowVortex detector failed "
            f"with exit code {completed.returncode}.\n{tail}"
        )

    bpm_match = re.search(
        r"Final\s+BPM\s*:\s*([-+]?\d+(?:\.\d+)?)",
        output,
        flags=re.IGNORECASE,
    )
    offset_match = re.search(
        r"Offset\s*:\s*([-+]?\d+(?:\.\d+)?)\s*ms",
        output,
        flags=re.IGNORECASE,
    )
    fitness_match = re.search(
        r"Fitness\s*:\s*([-+]?\d+(?:\.\d+)?)",
        output,
        flags=re.IGNORECASE,
    )

    if not bpm_match or not offset_match:
        tail = output[-5000:].strip()
        raise RuntimeError(
            "ArrowVortex detector completed but did not return a usable "
            f"BPM/offset result.\n{tail}"
        )

    bpm = float(bpm_match.group(1))
    beat_offset_ms = float(offset_match.group(1))
    fitness = float(fitness_match.group(1)) if fitness_match else 0.0

    if not (bpm > 0.0):
        raise RuntimeError(f"ArrowVortex returned invalid BPM: {bpm}")

    return TempoAnalysis(
        bpm=bpm,
        beat_offset_ms=beat_offset_ms,
        fitness=fitness,
    )
