import shutil
import subprocess
import struct
import wave

import cv2
import numpy as np
import pytest

from video_processor import (
    _crossfade_chunks,
    _reorder_audio,
    export_video,
    transform_frame,
)


def test_transform_frame_reorders_vertical_regions():
    frame = np.zeros((40, 40, 3), dtype=np.uint8)
    frame[:, 0:10] = (10, 10, 10)
    frame[:, 10:20] = (20, 20, 20)
    frame[:, 20:30] = (30, 30, 30)
    frame[:, 30:40] = (40, 40, 40)

    output = transform_frame(frame, [3, 2, 1, 4], "vertical")

    assert np.mean(output[:, 0:10]) == 30
    assert np.mean(output[:, 10:20]) == 20
    assert np.mean(output[:, 20:30]) == 10
    assert np.mean(output[:, 30:40]) == 40


def test_transform_frame_reorders_horizontal_regions():
    frame = np.zeros((40, 40, 3), dtype=np.uint8)
    frame[0:10, :] = (10, 10, 10)
    frame[10:20, :] = (20, 20, 20)
    frame[20:30, :] = (30, 30, 30)
    frame[30:40, :] = (40, 40, 40)

    output = transform_frame(frame, [3, 2, 1, 4], "horizontal")

    assert np.mean(output[0:10, :]) == 30
    assert np.mean(output[10:20, :]) == 20
    assert np.mean(output[20:30, :]) == 10
    assert np.mean(output[30:40, :]) == 40


def test_audio_reorders_full_groups_and_keeps_tail(tmp_path):
    input_path = tmp_path / "input.wav"
    output_path = tmp_path / "output.wav"
    with wave.open(str(input_path), "wb") as source:
        source.setnchannels(1)
        source.setsampwidth(2)
        source.setframerate(10)
        source.writeframes(
            b"".join(
                struct.pack("<h", value)
                for value in [0] * 10
                + [1] * 10
                + [2] * 10
                + [3] * 10
                + [4] * 10
            )
        )

    _reorder_audio(
        str(input_path),
        str(output_path),
        sequence=[2, 1],
        beat_frame_count=1,
        frame_count=5,
        fps=1,
        crossfade_ms=0,
    )

    with wave.open(str(output_path), "rb") as output:
        samples = struct.unpack("<" + "h" * output.getnframes(), output.readframes(output.getnframes()))
    assert samples[:10] == (1,) * 10
    assert samples[10:20] == (0,) * 10
    assert samples[20:30] == (3,) * 10
    assert samples[30:40] == (2,) * 10
    assert samples[40:50] == (4,) * 10


def test_crossfade_smooths_boundary():
    first = np.full((10, 1), 1000, dtype=np.int16)
    second = np.full((10, 1), -1000, dtype=np.int16)

    output = _crossfade_chunks([first, second], sample_rate=100, crossfade_ms=60)
    samples = np.concatenate(output, axis=0).reshape(-1)

    assert len(samples) == 20
    assert samples[4] == 1000
    assert samples[8] == 500
    assert samples[9] == 0
    assert samples[10] == 0
    assert samples[11] == -500
    assert samples[14] == -1000


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="requires FFmpeg and ffprobe",
)
def test_export_preserves_audio_stream(tmp_path):
    input_path = tmp_path / "input.avi"
    output_path = tmp_path / "output.mp4"
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    assert ffmpeg and ffprobe

    result = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=40x40:r=3:d=4",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1000:duration=4",
            "-shortest",
            "-c:v",
            "mjpeg",
            "-q:v",
            "2",
            "-c:a",
            "pcm_s16le",
            str(input_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr

    export_video(
        str(input_path),
        str(output_path),
        bpm=60,
        sequence=[2, 1],
        direction="vertical",
    )

    probe = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,pix_fmt",
            "-of",
            "csv=p=0",
            str(output_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert probe.returncode == 0
    assert "video" in probe.stdout
    assert "audio" in probe.stdout
    assert "yuv420p" in probe.stdout
