import io
import json
import math
import os
import struct
import unittest
import urllib.error
import urllib.request
import wave

from processing import CONSOLE_FILTERS, process_track


def make_test_wav(duration_s: float = 0.5, sample_rate: int = 44100, freq_hz: float = 440.0) -> bytes:
    """Generate a simple mono 16-bit PCM sine wave WAV in memory."""
    buf = io.BytesIO()
    n_frames = int(duration_s * sample_rate)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_frames):
            sample = int(8000 * math.sin(2.0 * math.pi * freq_hz * i / sample_rate))
            frames += struct.pack("<h", sample)
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def build_multipart(file_bytes: bytes, filename: str, console: str | None = None) -> tuple[bytes, str]:
    boundary = "----HeadroomTestBoundary"
    parts: list[bytes] = []
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: audio/wav\r\n\r\n"
        ).encode("utf-8")
        + file_bytes
        + b"\r\n"
    )
    if console is not None:
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="console"\r\n\r\n'
                f"{console}\r\n"
            ).encode("utf-8")
        )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class TestProcessing(unittest.TestCase):
    def test_all_consoles_return_valid_wav(self) -> None:
        wav_in = make_test_wav()
        for console in CONSOLE_FILTERS:
            with self.subTest(console=console):
                out = process_track(wav_in, console)
                self.assertTrue(out.startswith(b"RIFF"))
                self.assertGreater(len(out), 44)
                with wave.open(io.BytesIO(out), "rb") as wf:
                    self.assertGreater(wf.getnframes(), 0)
                    self.assertEqual(wf.getframerate(), 44100)

    def test_unknown_console_falls_back(self) -> None:
        wav_in = make_test_wav()
        out = process_track(wav_in, "unknown_console")
        self.assertTrue(out.startswith(b"RIFF"))
        with wave.open(io.BytesIO(out), "rb") as wf:
            self.assertEqual(wf.getframerate(), 44100)

    def test_empty_input_raises(self) -> None:
        with self.assertRaises(ValueError):
            process_track(b"", "none")

    def test_invalid_audio_raises(self) -> None:
        with self.assertRaises(RuntimeError):
            process_track(b"not a valid wav file", "neve8078")


class TestLiveAPI(unittest.TestCase):
    base_url: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.base_url = os.environ.get("TEST_BASE_URL", "").rstrip("/")
        if not cls.base_url:
            raise unittest.SkipTest("TEST_BASE_URL not set; skipping live HTTP tests")

    def test_health(self) -> None:
        with urllib.request.urlopen(f"{self.base_url}/health") as resp:
            self.assertEqual(resp.status, 200)
            body = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(body, {"status": "ok"})

    def test_master_endpoint_neve8078(self) -> None:
        wav_in = make_test_wav()
        body, content_type = build_multipart(wav_in, "track.wav", "neve8078")
        req = urllib.request.Request(
            f"{self.base_url}/master",
            data=body,
            headers={"Content-Type": content_type},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get_content_type(), "audio/wav")
            out = resp.read()
            self.assertTrue(out.startswith(b"RIFF"))
            with wave.open(io.BytesIO(out), "rb") as wf:
                self.assertGreater(wf.getnframes(), 0)

    def test_master_endpoint_empty_returns_400(self) -> None:
        body, content_type = build_multipart(b"", "empty.wav", "none")
        req = urllib.request.Request(
            f"{self.base_url}/master",
            data=body,
            headers={"Content-Type": content_type},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req)
        self.assertEqual(ctx.exception.code, 400)

    def test_master_endpoint_invalid_returns_422(self) -> None:
        body, content_type = build_multipart(b"garbage", "bad.wav", "tape")
        req = urllib.request.Request(
            f"{self.base_url}/master",
            data=body,
            headers={"Content-Type": content_type},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req)
        self.assertEqual(ctx.exception.code, 422)


if __name__ == "__main__":
    unittest.main(verbosity=2)
