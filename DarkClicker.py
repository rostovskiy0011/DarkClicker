import math
import sys
import threading
import time

from PySide6.QtCore import (
    QObject,
    QPointF,
    QPropertyAnimation,
    QEasingCurve,
    QThread,
    QTimer,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QCloseEvent,
    QLinearGradient,
    QPainter,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from pynput import keyboard, mouse


STYLE = """
QWidget {
    color: #edf0ff;
    font-family: "Segoe UI", "Arial";
    font-size: 14px;
}
QFrame#card {
    background: rgba(20, 24, 40, 235);
    border: 1px solid #303650;
    border-radius: 22px;
}
QLabel#eyebrow {
    color: #9b91ff;
    font-size: 12px;
    font-weight: 700;
}
QLabel#title {
    font-size: 36px;
    font-weight: 800;
}
QLabel#muted {
    color: #a4adc7;
}
QLabel#status {
    color: #78efc0;
    font-weight: 700;
}
QLabel#counter {
    font-size: 28px;
    font-weight: 700;
}
QComboBox, QSpinBox, QDoubleSpinBox {
    min-height: 42px;
    background: #101425;
    border: 1px solid #343c58;
    border-radius: 10px;
    padding: 0 12px;
    selection-background-color: #7662e8;
}
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {
    border: 1px solid #8b7aff;
}
QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    color: #68708c;
    background: #151929;
}
QComboBox QAbstractItemView {
    background: #191f33;
    color: #edf0ff;
    selection-background-color: #6553c9;
    outline: 0;
}
QPushButton {
    min-height: 48px;
    border-radius: 12px;
    font-weight: 700;
    padding: 0 18px;
}
QPushButton#primary {
    background: #8974ff;
    color: #ffffff;
    border: 1px solid #a394ff;
}
QPushButton#primary:hover {
    background: #9a88ff;
}
QPushButton#primary:pressed {
    background: #725bdf;
}
QPushButton#secondary {
    background: #252b42;
    color: #ffbdc8;
    border: 1px solid #4a3650;
}
QPushButton#secondary:hover {
    background: #3b2c43;
}
QPushButton:disabled {
    background: #252a3c;
    color: #6f7895;
    border: 1px solid #34394e;
}
"""


class AnimatedBackground(QWidget):
    """Ненавязчивый анимированный фон без внешних изображений."""

    def __init__(self):
        super().__init__()
        self.phase = 0.0

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.animate)
        self.timer.start(33)

    def animate(self):
        self.phase += 0.018
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        background = QLinearGradient(
            QPointF(0, 0),
            QPointF(self.width(), self.height()),
        )
        background.setColorAt(0, QColor("#0b0d18"))
        background.setColorAt(1, QColor("#141a2b"))
        painter.fillRect(self.rect(), background)

        glows = [
            (
                self.width() * 0.15 + math.sin(self.phase) * 55,
                self.height() * 0.18 + math.cos(self.phase * 0.7) * 35,
                QColor(119, 79, 255, 75),
            ),
            (
                self.width() * 0.88 + math.cos(self.phase * 0.8) * 40,
                self.height() * 0.78 + math.sin(self.phase) * 45,
                QColor(32, 210, 175, 48),
            ),
        ]

        for x, y, color in glows:
            glow = QRadialGradient(QPointF(x, y), 310)
            glow.setColorAt(0, color)
            glow.setColorAt(1, QColor(0, 0, 0, 0))
            painter.fillRect(self.rect(), glow)


class HotkeyBridge(QObject):
    toggle_requested = Signal()
    stop_requested = Signal()


class ClickWorker(QThread):
    count_changed = Signal(int)
    phase_changed = Signal(str)
    failed = Signal(str)

    def __init__(self, mode, button, interval_ms, delay_seconds, parent=None):
        super().__init__(parent)
        self.mode = mode
        self.button = button
        self.interval = interval_ms / 1000.0
        self.delay = delay_seconds
        self.stop_event = threading.Event()

    def request_stop(self):
        # Event.wait() немедленно просыпается при остановке.
        self.stop_event.set()

    def run(self):
        controller = None
        pressed = False

        try:
            controller = mouse.Controller()

            if self.delay > 0:
                self.phase_changed.emit("Ожидание запуска…")
                if self.stop_event.wait(self.delay):
                    return

            if self.stop_event.is_set():
                return

            if self.mode == "hold":
                self.phase_changed.emit("Кнопка мыши зажата")

                controller.press(self.button)
                pressed = True

                # Ожидаем остановку без загрузки процессора.
                self.stop_event.wait()
                return

            self.phase_changed.emit("Автокликер работает")
            count = 0

            while not self.stop_event.is_set():
                started = time.monotonic()

                controller.press(self.button)
                pressed = True

                # Небольшая длительность нажатия для обычных приложений.
                self.stop_event.wait(min(0.02, self.interval / 2))

                controller.release(self.button)
                pressed = False

                count += 1
                self.count_changed.emit(count)

                remaining = self.interval - (time.monotonic() - started)
                if remaining > 0:
                    self.stop_event.wait(remaining)

        except Exception as error:
            self.failed.emit(f"Ошибка управления мышью: {error}")

        finally:
            # Освобождаем кнопку и при остановке, и при исключении.
            if pressed and controller is not None:
                try:
                    controller.release(self.button)
                except Exception as error:
                    self.failed.emit(
                        "Не удалось освободить кнопку программно. "
                        f"Нажмите и отпустите её вручную. Подробности: {error}"
                    )


class DarkClicker(AnimatedBackground):
    def __init__(self):
        super().__init__()

        self.worker = None
        self.listener = None
        self.last_error = None
        self.hotkeys_ok = False

        self.setWindowTitle("DarkClicker")
        self.resize(700, 660)
        self.setMinimumSize(620, 620)
        self.setStyleSheet(STYLE)

        self.build_ui()

        self.bridge = HotkeyBridge(self)
        self.bridge.toggle_requested.connect(self.toggle)
        self.bridge.stop_requested.connect(self.stop_clicker)

        self.setup_hotkeys()
        self.animate_appearance()

    def build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 28)
        root.setSpacing(10)

        eyebrow = QLabel("DESKTOP AUTOMATION")
        eyebrow.setObjectName("eyebrow")
        root.addWidget(eyebrow)

        title = QLabel("DarkClicker")
        title.setObjectName("title")
        root.addWidget(title)

        subtitle = QLabel("Клики и удержание. Минимум действий — полный контроль.")
        subtitle.setObjectName("muted")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        root.addSpacing(16)

        self.card = QFrame()
        self.card.setObjectName("card")

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(26, 24, 26, 24)
        card_layout.setSpacing(18)

        status_row = QHBoxLayout()

        self.status = QLabel("●  Готов к запуску")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        status_row.addWidget(self.status, 1)

        badge = QLabel("F8 / F9")
        badge.setObjectName("muted")
        status_row.addWidget(badge)

        card_layout.addLayout(status_row)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(10)

        self.mode = QComboBox()
        self.mode.addItem("Повторяющиеся клики", "click")
        self.mode.addItem("Зажать кнопку", "hold")
        self.mode.currentIndexChanged.connect(self.update_controls)

        self.button_choice = QComboBox()
        self.button_choice.addItem("Левая кнопка", mouse.Button.left)
        self.button_choice.addItem("Правая кнопка", mouse.Button.right)
        self.button_choice.addItem("Средняя кнопка", mouse.Button.middle)

        self.interval = QSpinBox()
        self.interval.setRange(20, 3_600_000)
        self.interval.setValue(100)
        self.interval.setSuffix(" мс")
        self.interval.setToolTip(
            "Интервал между началами кликов. "
            "Фактическая точность зависит от операционной системы."
        )

        self.delay = QDoubleSpinBox()
        self.delay.setRange(0, 30)
        self.delay.setDecimals(1)
        self.delay.setSingleStep(0.5)
        self.delay.setValue(1.5)
        self.delay.setSuffix(" сек")

        fields = [
            ("Режим работы", self.mode, 0, 0),
            ("Кнопка мыши", self.button_choice, 0, 1),
            ("Интервал кликов", self.interval, 2, 0),
            ("Задержка запуска", self.delay, 2, 1),
        ]

        for text, widget, row, column in fields:
            label = QLabel(text)
            label.setObjectName("muted")
            grid.addWidget(label, row, column)
            grid.addWidget(widget, row + 1, column)

        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        card_layout.addLayout(grid)

        counter_title = QLabel("Кликов за текущий запуск")
        counter_title.setObjectName("muted")
        card_layout.addWidget(counter_title)

        self.counter = QLabel("0")
        self.counter.setObjectName("counter")
        card_layout.addWidget(self.counter)

        buttons = QHBoxLayout()
        buttons.setSpacing(12)

        self.start_button = QPushButton("Запустить · F8")
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(self.toggle)

        self.stop_button = QPushButton("Стоп · F9")
        self.stop_button.setObjectName("secondary")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_clicker)

        buttons.addWidget(self.start_button, 1)
        buttons.addWidget(self.stop_button, 1)
        card_layout.addLayout(buttons)

        root.addWidget(self.card)

        self.hint = QLabel(
            "Клики выполняются в текущей позиции курсора.\n"
            "Переведите курсор в нужное приложение и нажмите F8. "
            "Для остановки нажмите F9."
        )
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)

        root.addStretch()

    def animate_appearance(self):
        self.opacity = QGraphicsOpacityEffect(self.card)
        self.card.setGraphicsEffect(self.opacity)

        self.fade = QPropertyAnimation(self.opacity, b"opacity", self)
        self.fade.setDuration(650)
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade.start()

    def setup_hotkeys(self):
        # Защита от повторных событий при удерживании F8.
        held_keys = set()

        def on_press(key):
            if key in held_keys:
                return

            held_keys.add(key)

            if key == keyboard.Key.f8:
                self.bridge.toggle_requested.emit()
            elif key == keyboard.Key.f9:
                self.bridge.stop_requested.emit()

        def on_release(key):
            held_keys.discard(key)

        try:
            self.listener = keyboard.Listener(
                on_press=on_press,
                on_release=on_release,
            )
            self.listener.start()
            self.listener.wait()
            self.hotkeys_ok = True

        except Exception as error:
            if self.listener is not None:
                self.listener.stop()
                self.listener = None

            self.hotkeys_ok = False
            self.hint.setText(
                "Глобальные горячие клавиши недоступны. "
                "Управляйте кнопками окна. "
                f"Проверьте разрешения ОС: {error}"
            )

    def update_controls(self, *_):
        active = self.worker is not None

        self.mode.setEnabled(not active)
        self.button_choice.setEnabled(not active)
        self.delay.setEnabled(not active)
        self.interval.setEnabled(
            not active and self.mode.currentData() == "click"
        )

    def toggle(self):
        if self.worker is not None:
            self.stop_clicker()
            return

        self.last_error = None
        self.counter.setText("0")
        self.status.setText("●  Подготовка…")

        self.worker = ClickWorker(
            mode=self.mode.currentData(),
            button=self.button_choice.currentData(),
            interval_ms=self.interval.value(),
            delay_seconds=self.delay.value(),
            parent=self,
        )

        self.worker.count_changed.connect(
            lambda count: self.counter.setText(f"{count:,}".replace(",", " "))
        )
        self.worker.phase_changed.connect(self.show_phase)
        self.worker.failed.connect(self.show_error)
        self.worker.finished.connect(self.worker_finished)

        self.start_button.setText("Остановить · F8")
        self.stop_button.setEnabled(True)
        self.update_controls()

        self.worker.start()

    def show_phase(self, text):
        if self.worker is not None and not self.worker.stop_event.is_set():
            self.status.setText(f"●  {text}")

    def show_error(self, message):
        self.last_error = message
        self.status.setText("●  Ошибка")
        self.hint.setText(message)

    def stop_clicker(self):
        if self.worker is None:
            return

        self.worker.request_stop()
        self.status.setText("●  Остановка…")
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(False)

    def worker_finished(self):
        finished_worker = self.worker
        self.worker = None

        if finished_worker is not None:
            finished_worker.deleteLater()

        self.start_button.setText("Запустить · F8")
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)

        if self.last_error:
            self.status.setText("●  Остановлено с ошибкой")
        else:
            self.status.setText("●  Остановлено")

        self.update_controls()

    def closeEvent(self, event: QCloseEvent):
        if self.worker is not None:
            self.worker.request_stop()

            # Не уничтожаем работающий поток: сначала ждём отпускания мыши.
            if not self.worker.wait(2000):
                self.status.setText("●  Ожидание завершения…")
                event.ignore()
                return

        if self.listener is not None:
            self.listener.stop()

        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("DarkClicker")
    app.setStyle("Fusion")

    window = DarkClicker()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
