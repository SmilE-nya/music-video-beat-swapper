# 音乐视频拍子交换器

一个使用 Python 和 PySide6 编写的 Windows 桌面工具。它可以按 BPM 将视频和音频切成拍子，按交换序列重排，并同时交换画面区域。

## 功能

- 支持拖拽或点击选择 MP4、MOV、MKV、AVI、WebM 等视频
- 输入 BPM，按每分钟拍数计算每拍时长
- 使用 `3,2,1,4`、`1,4,3,2`、`2,1` 等完整排列重排拍子
- 竖向分割为左右区域，横向分割为上下区域
- 视频和音频使用相同序列重排
- 拍子边界加入短淡入淡出，减少咔嗒声
- 导出 H264 MP4，并在完成后自动打开
- 末尾不足一组的拍子保持原顺序

## 交换规则

交换序列从 1 开始，必须是完整排列：

```text
3,2,1,4  -> 第 1、3 拍互换
1,4,3,2  -> 第 2、4 拍互换
2,1      -> 每两拍一组，组内互换
1,2,3,4  -> 不交换
```

序列长度同时决定画面分割数量。例如 `3,2,1,4` 会把画面分成四个区域，并按第 3、2、1、4 区域拼接。

## 环境要求

- Windows 10 或 11
- Python 3.10 或更高版本
- FFmpeg，且包含 `libx264`
- `ffmpeg.exe` 和 `ffprobe.exe` 已加入 PATH

## 安装

```powershell
py -m pip install -r requirements.txt
```

## 启动

```powershell
py main.py
```

## 使用方法

1. 点击选择视频，或直接拖入视频文件。
2. 输入 BPM。
3. 输入交换序列。
4. 选择竖向或横向画面分割。
5. 点击“导出视频”并选择保存位置。
6. 导出完成后，系统会自动打开生成的视频。

## 测试

```powershell
py -m pytest -q
```

## 项目结构

```text
main.py              程序入口
main_window.py       PySide6 GUI 与后台导出线程
beat_sequence.py     序列解析和分组重排
video_processor.py   视频、画面和音频处理
tests/               单元测试与导出测试
requirements.txt     Python 依赖
```
