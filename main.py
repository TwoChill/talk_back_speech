import sys
import math
import tempfile
import os
import importlib.metadata
import pathlib
import re

import numpy


def _check_requirements():
    req = pathlib.Path(__file__).parent / "requirements.txt"
    if not req.exists():
        return
    missing = []
    for line in req.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name = re.split(r"[><=!~\[\s]", line)[0]
        try:
            importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            missing.append(line)
    if missing:
        print("Missing packages:")
        for p in missing:
            print(f"  {p}")
        print("\nInstall with: pip install -r requirements.txt")
        input("\nPress Enter to exit...")
        sys.exit(1)


_check_requirements()

from gtts import gTTS


def compute_rms_envelope(samples, sample_rate, window_ms=50, hop_ms=25):
    window = int(sample_rate * window_ms / 1000)
    hop    = int(sample_rate * hop_ms   / 1000)
    n_frames = max(1, (len(samples) - window) // hop + 1)
    idx = numpy.arange(n_frames)[:, None] * hop + numpy.arange(window)[None, :]
    idx = numpy.clip(idx, 0, len(samples) - 1)
    chunks = samples[idx].astype(numpy.float64)
    env = numpy.sqrt(numpy.mean(chunks ** 2, axis=1)).astype(numpy.float32)
    peak = env.max()
    if peak > 0:
        env /= peak
    return env
import pygame
from PyQt5.QtWidgets import QApplication, QMainWindow, QWidget, QVBoxLayout, QLineEdit, QStatusBar
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt5.QtGui import QPainter, QColor, QPen, QFont


class TTSWorker(QThread):
    playback_started = pyqtSignal(object, int)  # envelope, hop_ms
    error = pyqtSignal(str)

    def __init__(self, text, lang="nl"):
        super().__init__()
        self.text = text
        self.lang = lang
        self._tmp_path = None

    def run(self):
        try:
            tts = gTTS(self.text, lang=self.lang)
            tmp = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
            self._tmp_path = tmp.name
            tmp.close()
            tts.save(self._tmp_path)

            sound = pygame.mixer.Sound(self._tmp_path)
            raw = pygame.sndarray.samples(sound).copy()
            if raw.ndim == 2:
                raw = raw.mean(axis=1).astype(numpy.int16)
            sample_rate = pygame.mixer.get_init()[0]
            del sound  # release file handle before music.load()

            pygame.mixer.music.load(self._tmp_path)
            pygame.mixer.music.play()

            envelope = compute_rms_envelope(raw, sample_rate)
            self.playback_started.emit(envelope, 25)
        except Exception as e:
            self.error.emit(str(e))

    def cleanup(self):
        if self._tmp_path and os.path.exists(self._tmp_path):
            try:
                os.remove(self._tmp_path)
            except OSError:
                pass


class WaveWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.speaking = False
        self.phase = 0.0
        self.amplitude_scale = 0.0
        self.setMinimumSize(700, 200)
        self.setStyleSheet("background-color: #0a0a0a;")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        cy = h / 2

        pen = QPen(QColor("#00ff41"))
        pen.setWidth(2)
        painter.setPen(pen)

        if not self.speaking or self.amplitude_scale < 0.005:
            painter.drawLine(int(w * 0.05), int(cy), int(w * 0.95), int(cy))
            return

        amplitude = (h * 0.35) * self.amplitude_scale
        points = []
        for x in range(w):
            t = x / w
            y = cy + amplitude * math.sin(2 * math.pi * 2.5 * t + self.phase)
            points.append((x, int(y)))

        for i in range(len(points) - 1):
            painter.drawLine(points[i][0], points[i][1], points[i + 1][0], points[i + 1][1])


class SpeechVisualizer(QMainWindow):
    def __init__(self):
        super().__init__()
        pygame.mixer.init()

        self.speaking = False
        self.worker = None
        self.envelope = None
        self._hop_ms = 25

        self.animation_timer = QTimer(self)
        self.animation_timer.setInterval(30)
        self.animation_timer.timeout.connect(self._advance_wave)

        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(150)
        self.poll_timer.timeout.connect(self._poll_playback)

        self._build_ui()

    def _build_ui(self):
        self.setWindowTitle("Talk Back AI")
        self.resize(720, 300)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(12, 12, 12, 4)
        layout.setSpacing(8)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Type something and press Enter…")
        self.input.setFont(QFont("Consolas", 12))
        self.input.setStyleSheet(
            "background: #111; color: #e0e0e0; border: 1px solid #333; padding: 6px;"
        )
        self.input.returnPressed.connect(self._on_submit)
        layout.addWidget(self.input)

        self.wave = WaveWidget()
        layout.addWidget(self.wave)

        self.status = QStatusBar()
        self.setStatusBar(self.status)

    def _on_submit(self):
        text = self.input.text().strip()
        if not text or self.speaking:
            return
        self.input.clear()
        self.status.showMessage("Speaking…")
        self.worker = TTSWorker(text)
        self.worker.playback_started.connect(self._on_playback_started)
        self.worker.error.connect(self._on_error)
        self.worker.start()

    def _on_playback_started(self, envelope, hop_ms):
        self.envelope = envelope
        self._hop_ms = hop_ms
        self.speaking = True
        self.wave.speaking = True
        self.animation_timer.start()
        self.poll_timer.start()

    def _advance_wave(self):
        self.wave.phase -= 0.18

        if self.envelope is not None:
            elapsed = pygame.mixer.music.get_pos()
            idx = min(int(max(elapsed, 0) / self._hop_ms), len(self.envelope) - 1)
            target = float(self.envelope[idx])
        else:
            target = 0.0

        cur = self.wave.amplitude_scale
        alpha = 0.40 if target > cur else 0.12
        self.wave.amplitude_scale = alpha * target + (1 - alpha) * cur

        self.wave.update()

    def _poll_playback(self):
        if not pygame.mixer.music.get_busy():
            self._stop_speaking()

    def _stop_speaking(self):
        self.animation_timer.stop()
        self.poll_timer.stop()
        self.speaking = False
        self.wave.speaking = False
        self.envelope = None
        self.wave.update()
        self.status.showMessage("Ready.")
        if self.worker:
            self.worker.cleanup()
            self.worker = None

    def _on_error(self, msg):
        self._stop_speaking()
        self.status.showMessage(f"Error: {msg}")

    def closeEvent(self, event):
        pygame.mixer.quit()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = SpeechVisualizer()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
