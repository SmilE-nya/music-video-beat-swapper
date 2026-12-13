import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal, QObject
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QFrame,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QComboBox,
    QVBoxLayout,
    QWidget,
)

from beat_sequence import SequenceError, parse_sequence
from video_processor import VideoProcessingError, export_video


def open_output_file(path: str) -> None:
    if sys.platform == "win32":
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


class VideoDropLabel(QLabel):
    clicked = Signal()
    file_dropped = Signal(str)

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event) -> None:
        self.clicked.emit()

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        urls = event.mimeData().urls()
        if urls:
            path = urls[0].toLocalFile()
            if path:
                self.file_dropped.emit(path)


class ProcessingWorker(QObject):
    progress = Signal(int)
    finished = Signal()
    error = Signal(str)

    def __init__(
        self,
        input_path: str,
        bpm: float,
        sequence: list[int],
        direction: str,
        output_path: str,
    ) -> None:
        super().__init__()
        self.input_path = input_path
        self.bpm = bpm
        self.sequence = sequence
        self.direction = direction
        self.output_path = output_path

    def run(self) -> None:
        try:
            export_video(
                self.input_path,
                self.output_path,
                self.bpm,
                self.sequence,
                self.direction,
                progress_callback=self.progress.emit,
            )
        except (VideoProcessingError, SequenceError, OSError) as exc:
            self.error.emit(str(exc))
        finally:
            self.finished.emit()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("音乐视频拍子交换器")
        self.resize(820, 520)

        self.input_path = ""
        self._thread: QThread | None = None
        self._worker: ProcessingWorker | None = None
        self._processing_error = ""

        self._build_ui()

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(18)

        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 24, 24, 24)
        card_layout.setSpacing(18)

        self.drop_label = VideoDropLabel(
            "选择视频\n点击或拖拽视频文件到这里"
        )
        self.drop_label.setObjectName("dropLabel")
        self.drop_label.setMinimumHeight(126)
        self.drop_label.setAlignment(Qt.AlignCenter)
        self.drop_label.clicked.connect(self._browse_input)
        self.drop_label.file_dropped.connect(self._set_input_path)
        card_layout.addWidget(self.drop_label)

        self.file_label = QLabel("未选择视频")
        self.file_label.setObjectName("fileLabel")
        card_layout.addWidget(self.file_label)

        controls = QHBoxLayout()
        controls.setSpacing(12)
        bpm_label = QLabel("BPM")
        bpm_label.setObjectName("fieldLabel")
        controls.addWidget(bpm_label)
        self.bpm_edit = QLineEdit("120")
        controls.addWidget(self.bpm_edit)
        sequence_label = QLabel("交换序列")
        sequence_label.setObjectName("fieldLabel")
        controls.addWidget(sequence_label)
        self.sequence_edit = QLineEdit("3,2,1,4")
        controls.addWidget(self.sequence_edit)
        direction_label = QLabel("画面分割")
        direction_label.setObjectName("fieldLabel")
        controls.addWidget(direction_label)
        self.direction_combo = QComboBox()
        self.direction_combo.addItem("竖向（左右）", "vertical")
        self.direction_combo.addItem("横向（上下）", "horizontal")
        controls.addWidget(self.direction_combo)
        card_layout.addLayout(controls)

        self.export_button = QPushButton("导出视频")
        self.export_button.setObjectName("exportButton")
        self.export_button.clicked.connect(self._start_export)
        card_layout.addWidget(self.export_button)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        card_layout.addWidget(self.progress)

        self.status_label = QLabel("请点击或拖入视频文件")
        self.status_label.setObjectName("statusLabel")
        card_layout.addWidget(self.status_label)

        layout.addWidget(card)
        layout.addStretch()

        self.setCentralWidget(root)
        self.setStyleSheet(
            """
            QWidget#root {
                background: #fafafa;
                color: #09090b;
                font-family: "Segoe UI";
            }
            QFrame#card {
                background: #ffffff;
                border: 1px solid #e4e4e7;
                border-radius: 10px;
            }
            QLabel#dropLabel {
                border: 1px dashed #d4d4d8;
                border-radius: 8px;
                background: #fafafa;
                color: #18181b;
                font-size: 14px;
                font-weight: 500;
            }
            QLabel#dropLabel:hover {
                border-color: #a1a1aa;
                background: #f4f4f5;
            }
            QLabel#fileLabel {
                color: #71717a;
                font-size: 12px;
            }
            QLabel#fieldLabel {
                color: #52525b;
                font-size: 12px;
                font-weight: 600;
            }
            QLabel#statusLabel {
                color: #71717a;
                font-size: 12px;
            }
            QLineEdit, QComboBox {
                background: #ffffff;
                border: 1px solid #d4d4d8;
                border-radius: 6px;
                padding: 8px 10px;
                color: #09090b;
                selection-background-color: #18181b;
            }
            QLineEdit:focus, QComboBox:focus {
                border: 1px solid #18181b;
            }
            QComboBox::drop-down {
                border: none;
                width: 28px;
            }
            QComboBox QAbstractItemView {
                background: #ffffff;
                border: 1px solid #e4e4e7;
                selection-background-color: #f4f4f5;
                selection-color: #09090b;
                padding: 4px;
            }
            QPushButton#exportButton {
                background: #18181b;
                border: 1px solid #18181b;
                border-radius: 6px;
                padding: 10px 16px;
                color: #ffffff;
                font-size: 14px;
                font-weight: 600;
            }
            QPushButton#exportButton:hover {
                background: #27272a;
                border-color: #27272a;
            }
            QPushButton#exportButton:pressed {
                background: #09090b;
            }
            QPushButton#exportButton:disabled {
                background: #e4e4e7;
                border-color: #e4e4e7;
                color: #a1a1aa;
            }
            QProgressBar {
                background: #f4f4f5;
                border: none;
                border-radius: 8px;
                min-height: 16px;
                max-height: 16px;
                text-align: center;
            }
            QProgressBar::chunk {
                background: #18181b;
                border-radius: 8px;
            }
            """
        )

    def _browse_input(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择视频",
            "",
            "视频文件 (*.mp4 *.mov *.mkv *.avi *.webm);;全部文件 (*.*)",
        )
        if path:
            self._set_input_path(path)

    def _set_input_path(self, path: str) -> None:
        if not Path(path).is_file():
            QMessageBox.warning(self, "文件错误", "请选择有效的视频文件")
            return
        self.input_path = path
        self.file_label.setText(path)
        self.status_label.setText("视频已选择，填写 BPM 和交换序列后导出")

    def _validate_inputs(self) -> tuple[float, list[int], str] | None:
        if not self.input_path:
            QMessageBox.warning(self, "缺少视频", "请先点击或拖入视频文件")
            return None
        try:
            bpm = float(self.bpm_edit.text())
            if bpm <= 0:
                raise ValueError
        except ValueError:
            QMessageBox.warning(self, "BPM 错误", "BPM 必须是大于 0 的数字")
            return None
        try:
            sequence = parse_sequence(self.sequence_edit.text())
        except SequenceError as exc:
            QMessageBox.warning(self, "序列错误", str(exc))
            return None
        return bpm, sequence, self.direction_combo.currentData()

    def _start_export(self) -> None:
        values = self._validate_inputs()
        if values is None:
            return
        bpm, sequence, direction = values
        input_path = Path(self.input_path)
        default_name = f"{input_path.stem}_拍子交换.mp4"
        output_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出视频",
            str(input_path.with_name(default_name)),
            "MP4 视频 (*.mp4)",
        )
        if not output_path:
            return
        if not output_path.lower().endswith(".mp4"):
            output_path += ".mp4"
        self._start_worker(bpm, sequence, direction, output_path)

    def _start_worker(
        self,
        bpm: float,
        sequence: list[int],
        direction: str,
        output_path: str,
    ) -> None:
        if self._thread is not None:
            return

        self._processing_error = ""
        self._set_processing(True)
        self.progress.setValue(0)
        self.status_label.setText("正在导出...")
        self._thread = QThread(self)
        self._worker = ProcessingWorker(
            self.input_path,
            bpm,
            sequence,
            direction,
            output_path,
        )
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.progress.setValue)
        self._worker.error.connect(self._on_worker_error)
        self._worker.finished.connect(self._thread.quit)
        self._thread.finished.connect(self._on_thread_finished)
        self._thread.start()

    def _on_worker_error(self, message: str) -> None:
        self._processing_error = message
        QMessageBox.warning(self, "导出失败", message)

    def _on_thread_finished(self) -> None:
        output_path = self._worker.output_path if self._worker else ""
        self._worker = None
        self._thread = None
        self._set_processing(False)

        if self._processing_error:
            self.status_label.setText("导出失败")
            return

        try:
            open_output_file(output_path)
            self.status_label.setText("导出完成，已自动打开视频")
        except OSError as exc:
            self.status_label.setText("导出完成，但无法自动打开视频")
            QMessageBox.warning(
                self,
                "无法打开视频",
                f"已保存到：\n{output_path}\n\n自动打开失败：{exc}",
            )

    def _set_processing(self, active: bool) -> None:
        self.export_button.setEnabled(not active)
        self.bpm_edit.setEnabled(not active)
        self.sequence_edit.setEnabled(not active)
        self.direction_combo.setEnabled(not active)
        self.drop_label.setEnabled(not active)


def create_window() -> MainWindow:
    return MainWindow()
