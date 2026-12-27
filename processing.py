import os
import subprocess
import tempfile

CONSOLE_FILTERS = {
    "none": "",
    "sl9000j": "acompressor",
    "ssl4000": "acompressor",
    "neve8078": "acompressor",
    "tape": "alimiter",
}


def _detect_sample_rate(input_path: str) -> str | None:
    """Return the input stream sample rate via ffprobe, or None if unavailable."""
    result = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-select_streams", "a:0",
            "-show_entries", "stream=sample_rate",
            "-of", "default=noprint_wrappers=1:nokey=1",
            input_path,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if result.returncode != 0:
        return None
    rate = result.stdout.decode("utf-8", errors="replace").strip()
    return rate if rate.isdigit() and int(rate) > 0 else None


def process_track(input_bytes: bytes, console: str = "none") -> bytes:
    """Apply loudness normalization and optional console filter via ffmpeg."""
    if not input_bytes:
        raise ValueError("Input audio is empty")

    console_filter = CONSOLE_FILTERS.get(console, "")
    audio_filter = f"loudnorm=I=-14:TP=-1{',' + console_filter if console_filter else ''}"

    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = os.path.join(tmpdir, "input.wav")
        output_path = os.path.join(tmpdir, "output_mastered.wav")

        with open(input_path, "wb") as input_file:
            input_file.write(input_bytes)

        # ffmpeg's loudnorm internally upsamples to 192 kHz (emitting WAVE_FORMAT_EXTENSIBLE
        # and ~4x larger WAVs) unless we explicitly preserve the input sample rate.
        sample_rate = _detect_sample_rate(input_path)
        cmd = [
            "ffmpeg",
            "-y",
            "-i", input_path,
            "-af", audio_filter,
        ]
        if sample_rate:
            cmd.extend(["-ar", sample_rate])
        cmd.append(output_path)

        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode != 0:
            err = result.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"ffmpeg processing failed: {err[-500:]}")

        with open(output_path, "rb") as output_file:
            return output_file.read()
