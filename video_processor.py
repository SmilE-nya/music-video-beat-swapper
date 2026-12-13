import os
import shutil
import subprocess
import tempfile
import wave
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass

import cv2
import numpy as np

from beat_sequence import validate_sequence


class VideoProcessingError(RuntimeError):
    pass


@dataclass(frozen=True)
class VideoInfo:
    width: int
    height: int
    fps: float
    frame_count: int


def validate_bpm(bpm: float) -> float:
    try:
        value = float(bpm)
    except (TypeError, ValueError) as exc:
        raise VideoProcessingError("BPM 必须是数字") from exc
    if not np.isfinite(value) or value <= 0:
        raise VideoProcessingError("BPM 必须大于 0")
    return value


def probe_video(path: str) -> VideoInfo:
    if not path or not os.path.isfile(path):
        raise VideoProcessingError("找不到输入视频文件")

    capture = cv2.VideoCapture(path)
    if not capture.isOpened():
        capture.release()
        raise VideoProcessingError("无法打开输入视频")

    try:
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    finally:
        capture.release()

    if width <= 0 or height <= 0 or fps <= 0:
        raise VideoProcessingError("输入视频缺少有效的分辨率或帧率")
    if frame_count <= 0:
        raise VideoProcessingError("无法确定输入视频的帧数")
    return VideoInfo(width, height, fps, frame_count)


def _validate_processing(
    info: VideoInfo, bpm: float, sequence: Sequence[int], direction: str
) -> tuple[float, list[int], int, int]:
    bpm_value = validate_bpm(bpm)
    values = validate_sequence(sequence)
    beat_frame_count = info.fps * 60.0 / bpm_value
    if beat_frame_count < 1.0:
        raise VideoProcessingError(
            f"当前 BPM {bpm_value:g} 高于视频每帧可表示的拍速；请降低 BPM"
        )

    group_size = len(values)
    if direction == "vertical":
        output_width = info.width // group_size * group_size
        output_height = info.height
        if output_width < group_size:
            raise VideoProcessingError(
                f"竖向分割需要至少 {group_size} 像素宽度，当前视频宽度为 {info.width}"
            )
    elif direction == "horizontal":
        output_width = info.width
        output_height = info.height // group_size * group_size
        if output_height < group_size:
            raise VideoProcessingError(
                f"横向分割需要至少 {group_size} 像素高度，当前视频高度为 {info.height}"
            )
    else:
        raise VideoProcessingError("分割方向只能是 vertical 或 horizontal")

    return beat_frame_count, values, output_width, output_height


def transform_frame(
    frame: np.ndarray, sequence: Sequence[int], direction: str
) -> np.ndarray:
    values = validate_sequence(sequence)
    group_size = len(values)
    height, width = frame.shape[:2]

    if direction == "vertical":
        target_width = width // group_size * group_size
        if target_width < group_size:
            raise VideoProcessingError(
                f"竖向分割需要至少 {group_size} 像素宽度，当前帧宽度为 {width}"
            )
        cropped = frame[:, :target_width]
        regions = np.split(cropped, group_size, axis=1)
        return np.concatenate([regions[index - 1] for index in values], axis=1)

    if direction == "horizontal":
        target_height = height // group_size * group_size
        if target_height < group_size:
            raise VideoProcessingError(
                f"横向分割需要至少 {group_size} 像素高度，当前帧高度为 {height}"
            )
        cropped = frame[:target_height, :]
        regions = np.split(cropped, group_size, axis=0)
        return np.concatenate([regions[index - 1] for index in values], axis=0)

    raise VideoProcessingError("分割方向只能是 vertical 或 horizontal")


def _iter_output_frames(
    capture: cv2.VideoCapture,
    beat_frame_count: float,
    sequence: Sequence[int],
    direction: str,
) -> Iterator[np.ndarray]:
    group_size = len(sequence)
    current_group: list[list[np.ndarray]] = []
    current_beat: list[np.ndarray] = []
    current_beat_index = -1
    frame_index = 0

    while True:
        ok, frame = capture.read()
        if not ok:
            break

        beat_index = int(frame_index / beat_frame_count)
        if beat_index != current_beat_index:
            if current_beat_index >= 0:
                current_group.append(current_beat)
            current_beat = []
            current_beat_index = beat_index

        current_beat.append(transform_frame(frame, sequence, direction))
        frame_index += 1

        if len(current_group) == group_size:
            yield from _output_group(current_group, sequence, complete=True)
            current_group = []

    if current_beat:
        current_group.append(current_beat)
    if current_group:
        yield from _output_group(
            current_group,
            sequence,
            complete=len(current_group) == group_size,
        )


def _output_group(
    group: Sequence[Sequence[np.ndarray]],
    sequence: Sequence[int],
    complete: bool,
) -> Iterator[np.ndarray]:
    order = sequence if complete else list(range(1, len(group) + 1))
    for index in order:
        for frame in group[index - 1]:
            yield frame


def _check_ffmpeg() -> tuple[str, str]:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg:
        raise VideoProcessingError(
            "未找到 FFmpeg。请安装 FFmpeg，并将 ffmpeg.exe 加入 PATH"
        )
    if not ffprobe:
        raise VideoProcessingError(
            "未找到 ffprobe。请安装完整 FFmpeg，并将 ffprobe.exe 加入 PATH"
        )

    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-encoders"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0 or "libx264" not in result.stdout:
        raise VideoProcessingError(
            "FFmpeg 未提供 H264 编码器 libx264，无法导出 MP4"
        )
    return ffmpeg, ffprobe


def _probe_has_audio(ffprobe: str, path: str) -> bool:
    result = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            path,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or "无法读取音频流"
        raise VideoProcessingError(f"ffprobe 检测音频失败：{detail}")
    return bool(result.stdout.strip())


def _audio_output_order(
    beat_count: int, sequence: Sequence[int]
) -> list[int]:
    order: list[int] = []
    group_size = len(sequence)
    for offset in range(0, beat_count, group_size):
        group = list(range(offset, min(offset + group_size, beat_count)))
        if len(group) == group_size:
            order.extend(offset + index - 1 for index in sequence)
        else:
            order.extend(group)
    return order


def _decode_audio(ffmpeg: str, input_path: str, output_path: str) -> None:
    result = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            input_path,
            "-map",
            "0:a:0",
            "-vn",
            "-c:a",
            "pcm_s16le",
            output_path,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or "未知 FFmpeg 音频解码错误"
        raise VideoProcessingError(f"FFmpeg 音频解码失败：{detail}")


def _reorder_audio(
    input_path: str,
    output_path: str,
    sequence: Sequence[int],
    beat_frame_count: float,
    frame_count: int,
    fps: float,
    crossfade_ms: float = 10.0,
) -> None:
    with wave.open(input_path, "rb") as source:
        channels = source.getnchannels()
        sample_width = source.getsampwidth()
        sample_rate = source.getframerate()
        if channels <= 0 or sample_width <= 0 or sample_rate <= 0:
            raise VideoProcessingError("解码后的音频参数无效")

        beat_count = int(np.ceil(frame_count / beat_frame_count))
        output_order = _audio_output_order(beat_count, sequence)
        chunks: list[np.ndarray] = []

        for beat_index in output_order:
            start_frame = int(np.floor(beat_index * beat_frame_count))
            end_frame = min(
                frame_count,
                int(np.floor((beat_index + 1) * beat_frame_count)),
            )
            start_sample = int(np.floor(start_frame / fps * sample_rate))
            end_sample = int(np.floor(end_frame / fps * sample_rate))
            start_sample = min(start_sample, source.getnframes())
            source.setpos(start_sample)
            frame_samples = max(end_sample - start_sample, 0)
            data = source.readframes(
                min(frame_samples, source.getnframes() - start_sample)
            )
            chunk = np.frombuffer(data, dtype="<i2")
            chunk = chunk.reshape(-1, channels)
            chunks.append(chunk.copy())

        chunks = _crossfade_chunks(chunks, sample_rate, crossfade_ms)
        with wave.open(output_path, "wb") as target:
            target.setnchannels(channels)
            target.setsampwidth(sample_width)
            target.setframerate(sample_rate)
            target.writeframes(
                np.concatenate(chunks, axis=0).astype("<i2").tobytes()
            )


def _crossfade_chunks(
    chunks: list[np.ndarray],
    sample_rate: int,
    crossfade_ms: float,
) -> list[np.ndarray]:
    if len(chunks) < 2 or crossfade_ms <= 0:
        return chunks

    fade_samples = max(
        1,
        int(round(sample_rate * crossfade_ms / 2000.0)),
    )
    result = [chunks[0].copy()]
    for next_chunk in chunks[1:]:
        previous = result[-1]
        previous_fade = min(fade_samples, len(previous))
        next_fade = min(fade_samples, len(next_chunk))
        if previous_fade > 0:
            fade_out = np.linspace(
                1.0,
                0.0,
                previous_fade,
                endpoint=True,
            )[:, np.newaxis]
            previous[-previous_fade:] = np.rint(
                previous[-previous_fade:].astype(np.float32) * fade_out
            ).astype(np.int16)

        next_chunk = next_chunk.copy()
        if next_fade > 0:
            fade_in = np.linspace(
                0.0,
                1.0,
                next_fade,
                endpoint=True,
            )[:, np.newaxis]
            next_chunk[:next_fade] = np.rint(
                next_chunk[:next_fade].astype(np.float32) * fade_in
            ).astype(np.int16)

        result[-1] = previous
        result.append(next_chunk)
    return result


def export_video(
    input_path: str,
    output_path: str,
    bpm: float,
    sequence: Sequence[int],
    direction: str,
    progress_callback: Callable[[int], None] | None = None,
) -> None:
    if not output_path:
        raise VideoProcessingError("请选择输出路径")

    ffmpeg, ffprobe = _check_ffmpeg()
    info = probe_video(input_path)
    beat_frame_count, values, output_width, output_height = _validate_processing(
        info, bpm, sequence, direction
    )

    output_dir = os.path.dirname(os.path.abspath(output_path)) or "."
    if not os.path.isdir(output_dir):
        raise VideoProcessingError("输出目录不存在")

    has_audio = _probe_has_audio(ffprobe, input_path)
    final_temp = tempfile.NamedTemporaryFile(
        prefix="beat_swap_output_",
        suffix=".mp4",
        dir=output_dir,
        delete=False,
    )
    final_temp.close()
    decoded_audio_path = ""
    reordered_audio_path = ""

    try:
        command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{output_width}x{output_height}",
            "-r",
            str(info.fps),
            "-i",
            "pipe:0",
        ]

        if has_audio:
            decoded_file = tempfile.NamedTemporaryFile(
                prefix="beat_swap_decoded_",
                suffix=".wav",
                delete=False,
            )
            decoded_audio_path = decoded_file.name
            decoded_file.close()
            reordered_file = tempfile.NamedTemporaryFile(
                prefix="beat_swap_audio_",
                suffix=".wav",
                delete=False,
            )
            reordered_audio_path = reordered_file.name
            reordered_file.close()

            _decode_audio(ffmpeg, input_path, decoded_audio_path)
            _reorder_audio(
                decoded_audio_path,
                reordered_audio_path,
                values,
                beat_frame_count,
                info.frame_count,
                info.fps,
            )
            command.extend(["-i", reordered_audio_path])
            command.extend(["-map", "0:v:0", "-map", "1:a:0"])
        else:
            command.extend(["-map", "0:v:0"])

        command.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "28",
                "-pix_fmt",
                "yuv420p",
                "-profile:v",
                "high",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                "-movflags",
                "+faststart",
                final_temp.name,
            ]
        )

        stderr_file = tempfile.TemporaryFile(mode="w+b")
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=stderr_file,
        )
        output_count = 0
        pipe_error = ""

        capture = cv2.VideoCapture(input_path)
        if not capture.isOpened():
            capture.release()
            process.terminate()
            process.wait()
            raise VideoProcessingError("无法打开输入视频")

        try:
            for frame in _iter_output_frames(
                capture,
                beat_frame_count,
                values,
                direction,
            ):
                try:
                    process.stdin.write(frame.tobytes())
                except (BrokenPipeError, OSError):
                    pipe_error = "FFmpeg 提前结束"
                    break
                output_count += 1
                if progress_callback and output_count % 30 == 0:
                    progress_callback(
                        min(90, int(output_count / info.frame_count * 90))
                    )
        finally:
            capture.release()
            if process.stdin:
                try:
                    process.stdin.close()
                except (BrokenPipeError, OSError):
                    pipe_error = pipe_error or "FFmpeg 提前结束"

        process.wait()
        stderr_file.seek(0)
        error_detail = stderr_file.read().decode("utf-8", "replace").strip()
        stderr_file.close()

        if process.returncode != 0:
            detail = error_detail or pipe_error or "未知 FFmpeg 错误"
            raise VideoProcessingError(f"FFmpeg 导出失败：{detail}")
        if output_count == 0:
            raise VideoProcessingError("输入视频没有可处理的帧")

        os.replace(final_temp.name, output_path)
        if progress_callback:
            progress_callback(100)
    finally:
        if os.path.exists(final_temp.name):
            os.remove(final_temp.name)
        for temp_path in (decoded_audio_path, reordered_audio_path):
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)
