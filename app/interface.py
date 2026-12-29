"""The bar, notes, markers, the confirmation window and the icon next to the clock."""
import os, pathlib, re
import math
from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QCursor, QFont, QGuiApplication, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QSystemTrayIcon, QVBoxLayout, QWidget
import win
from paths import DATA, BUNDLED
from router import COLORS, CLICK_SPEEDS, wishes_file

STATE_COLORS = {"ready": "#8a94a0", "listening": "#37c871", "thinking": "#f2b233", "working": "#3d9bff", "waiting": "#ff5d5d", "paused": "#666c74", "starting": "#8a94a0", "muted": "#ff5d5d"}
STYLE = "QFrame#k{background:#262624;border:1px solid #4a463f;border-radius:12px} QLabel{color:#f0eee6;font-size:13px} QLineEdit{background:#35332f;color:#fff;border:1px solid #4a463f;border-radius:7px;padding:4px 8px;font-size:13px} QPushButton{background:transparent;color:#b8b2a7;border:none;font-size:14px;padding:2px 6px} QPushButton:hover{color:#fff}"
IN_TASKBAR = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Window
ON_TOP = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool


class Card(QWidget):
    """A window that never takes the keyboard focus by itself and does not show up in any recording."""

    def __init__(self, focus=False, kind=None):
        super().__init__(None, kind if kind is not None else ON_TOP if focus else ON_TOP | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating); self.setStyleSheet(STYLE)
        a = QVBoxLayout(self); a.setContentsMargins(0, 0, 0, 0); self.k = QFrame(objectName="k"); a.addWidget(self.k)

    def showEvent(self, e):
        super().showEvent(e); win.hide_from_capture(int(self.winId()))


def _logical(r, screen):
    """Physical pixels -> Qt points of this screen (Windows scaling)."""
    d = screen.devicePixelRatio(); return tuple(round(x / d) for x in r)


def mic_icon(muted):
    b = QPixmap(72, 72); b.fill(Qt.transparent); p = QPainter(b); p.setRenderHint(QPainter.Antialiasing); f = QColor("#ff5d5d" if muted else "#f0eee6")
    p.setPen(Qt.NoPen); p.setBrush(f); p.drawRoundedRect(QRectF(26, 6, 20, 36), 10, 10); p.setBrush(Qt.NoBrush); p.setPen(QPen(f, 5, Qt.SolidLine, Qt.RoundCap))
    p.drawArc(QRectF(16, 18, 40, 36), 180 * 16, 180 * 16); p.drawLine(36, 54, 36, 65); p.drawLine(25, 65, 47, 65)
    if muted:
        p.setPen(QPen(QColor("#262624"), 13)); p.drawLine(13, 9, 59, 63); p.setPen(QPen(f, 5, Qt.SolidLine, Qt.RoundCap)); p.drawLine(12, 8, 60, 64)
    p.end(); return QIcon(b)


class Bar(Card):
    """Small bar at the bottom: state, one sentence, X to quit. Clicking the bar opens the text field."""
    typed = Signal(str)
    quit_app = Signal()
    stop = Signal()
    mic_toggle = Signal()
    moved = Signal(str)
    finish = False; anchor = None; grip = None; dragging = False

    def __init__(self):
        super().__init__(kind=IN_TASKBAR); self.setWindowTitle("ClawMotion"); self.setWindowIcon(QIcon(str(BUNDLED / "app.ico"))); v = QVBoxLayout(self.k); v.setContentsMargins(12, 4, 6, 4); v.setSpacing(4); h = QHBoxLayout(); h.setSpacing(7); v.addLayout(h)
        self.dot = QLabel("●"); self.status_ = QLabel("starting"); self.text = QLabel(""); self.text.setStyleSheet("color:#b8b2a7;font-size:12px"); self.entry_field = QLineEdit(placeholderText="Type instead of talking, then Enter"); self.entry_field.setFixedWidth(260); self.entry_field.hide()
        self.token_label = QLabel(""); self.token_label.setStyleSheet("color:#d97757;font-size:11px"); self.token_label.hide()
        self.close_button = QPushButton("✕"); self.close_button.setCursor(Qt.PointingHandCursor); self.close_button.setToolTip("Quit ClawMotion"); self.close_button.setFocusPolicy(Qt.NoFocus); self.close_button.setStyleSheet("QPushButton:hover{color:#ff5d5d}"); self.close_button.clicked.connect(self.quit_app)
        self.stop_button = QPushButton("■"); self.stop_button.setToolTip("Stop right now, the app stays open"); self.stop_button.setStyleSheet("QPushButton{color:#ff5d5d}QPushButton:hover{color:#fff}"); self.stop_button.clicked.connect(self.stop); self.stop_button.hide()
        self.muted = False; self.z = "starting"; self.mic_button = QPushButton(); self.mic_button.clicked.connect(self.mic_toggle); self.mic_button.setIconSize(QSize(18, 18)); self.set_muted(False)
        for w in (self.stop_button, self.mic_button):
            w.setCursor(Qt.PointingHandCursor); w.setFocusPolicy(Qt.NoFocus)
        for w in (self.dot, self.status_, self.text, self.token_label, self.stop_button, self.mic_button, self.close_button):
            h.addWidget(w)
        h.setStretchFactor(self.text, 1)
        u = QHBoxLayout(); u.setSpacing(6); v.addLayout(u); u.addWidget(self.entry_field); self.entry_field.returnPressed.connect(self._submit); self.k.setToolTip("Click: type instead of talking. Drag: move the bar")

    def closeEvent(self, e):
        """Closing it from the taskbar or with Alt+F4 quits the app, just like the X."""
        super().closeEvent(e)
        if not self.finish:
            self.finish = True; self.quit_app.emit()

    def mousePressEvent(self, e):
        self.grip = (e.globalPosition().toPoint(), self.pos()); self.dragging = False

    def mouseMoveEvent(self, e):
        if self.grip:
            gone = e.globalPosition().toPoint() - self.grip[0]; self.dragging = self.dragging or gone.manhattanLength() > 8
            if self.dragging:
                self.move(self.grip[1] + gone)

    def mouseReleaseEvent(self, e):
        if self.dragging:
            self.anchor = (self.x() + self.width() // 2, self.y() + self.height()); self.place(); self.moved.emit("%d,%d" % self.anchor)
        elif self.grip:
            self._unfold(self.entry_field.isHidden())
            if self.entry_field.isVisible():
                self.activateWindow(); self.entry_field.setFocus()
        self.grip = None; self.dragging = False

    def _unfold(self, grabber):
        self.entry_field.setVisible(grabber); self.place()

    def _submit(self):
        t = self.entry_field.text().strip(); self.entry_field.clear(); self.entry_field.clearFocus(); self._unfold(False)
        if t:
            self.typed.emit(t)

    def set_muted(self, muted):
        """Microphone icon: crossed out and red when muted."""
        self.muted = muted; self.mic_button.setIcon(mic_icon(muted)); self.mic_button.setToolTip("Microphone is off. Click to turn it on" if muted else "Mute microphone")
        self.mic_button.setAccessibleName("Turn microphone on" if muted else "Mute microphone"); self.set_state(self.z)

    def set_state(self, z):
        self.z = z; z = "muted" if self.muted and z in ("ready", "listening") else z; self.status_.setText(z); self.dot.setStyleSheet(f"color:{STATE_COLORS.get(z, '#8a94a0')};font-size:15px"); self.stop_button.setVisible(z in ("thinking", "working", "waiting")); self.place()

    def sentence(self, t, elide=Qt.ElideRight):
        self.text.setText(self.text.fontMetrics().elidedText(t, elide, 280)); self.text.setToolTip(t); self.place()

    def sequence(self, lines_):
        if lines_:
            self.sentence(lines_[0])

    def tokens(self, v):
        """Usage since opening, always visible. Details are in the tooltip."""
        z = lambda n: f"{n:,}"
        self.token_label.setText(f"{z(v['since'])} tokens"); self.token_label.setToolTip(f"Since opening: {z(v['since'])} tokens\nSince the last task: {z(v['task'])}\nReused (counts much less): {z(v['cache'])}\nFor starting: {z(v['start'])}"); self.token_label.show(); self.place()

    def place(self):
        self.k.layout().activate(); self.layout().activate(); self.adjustSize()
        if self.dragging:
            return  # do not jump away from under the mouse
        s = QGuiApplication.screenAt(QPoint(self.anchor[0], self.anchor[1] - 5)) if self.anchor else None; r = (s or QGuiApplication.primaryScreen()).availableGeometry()
        x, down = self.anchor if s else (r.center().x(), r.bottom() - 6)
        self.move(max(r.left(), min(x - self.width() // 2, r.right() - self.width())), max(r.top(), min(down - self.height(), r.bottom() - self.height())))


def bounds(e):
    """The rectangle around a drawing (left, top, width, height) in physical pixels."""
    x, y, b, h, _, kind = e
    if kind == "arrow":
        return min(x, b), min(y, h), abs(b - x), abs(h - y)
    return (x, y, 160, 30) if kind == "label" else (x, y, b, h)


def best_place(size, target, screen, others=(), gap=14):
    """Finds the place right next to the target without covering it. Rectangles: (left, top, right, bottom).

    size: (width, height) of the window, free: other places that should stay visible."""
    b, h = size; zl, zo, zr, zb = target; left, top, right, bottom = screen; my = (zo + zb - h) // 2; mx = (zl + zr - b) // 2
    clamp = lambda x, y: (max(left, min(x, right - b)), max(top, min(y, bottom - h)))
    overlap = lambda x, y, r: max(0, min(x + b, r[2]) - max(x, r[0])) * max(0, min(y + h, r[3]) - max(y, r[1]))
    best = None
    for rank, (x, y) in enumerate(((zr + gap, my), (zl - gap - b, my), (mx, zb + gap), (mx, zo - gap - h), (right - b - 10, top + 10), (left + 10, top + 10), (right - b - 10, bottom - h - 10), (left + 10, bottom - h - 10))):
        x, y = clamp(x, y); value = (overlap(x, y, target) * 4 + sum(overlap(x, y, r) for r in others), rank)
        if best is None or value < best[0]:
            best = (value, (x, y))
    return best[1]


def reading_time(text, drawings=0):
    """Seconds until it has surely been read, even at a relaxed pace: short notes go quickly, numbers, steps and addresses take longer, and with drawings one has to find the spot first."""
    exact = len(re.findall(r"\d[\d.,:%']*|https?://\S+|\w+\+\w+", text)); lines_ = text.strip().count("\n")
    return min(180.0, max(6.0, 4 + len(text) / 11 + min(exact, 15) * 1.0 + lines_ * 0.7) + (6 + 2 * (drawings - 1) if drawings else 0))


class NoteCard(Card):
    def __init__(self):
        super().__init__(); v = QVBoxLayout(self.k); v.setContentsMargins(14, 8, 14, 12); h = QHBoxLayout(); v.addLayout(h); h.addStretch()
        k = QPushButton("Copy"); k.clicked.connect(lambda: QApplication.clipboard().setText(self.whole)); h.addWidget(k); z = QPushButton("✕"); z.clicked.connect(self.hide); h.addWidget(z)
        self.l = QLabel(wordWrap=True); self.l.setFixedWidth(340); self.l.setTextFormat(Qt.PlainText); self.l.setTextInteractionFlags(Qt.TextSelectableByMouse); v.addWidget(self.l); self.whole = ""; self.n = 0; self.t = QTimer(self); self.t.setInterval(16); self.t.timeout.connect(self._type_on); self.gone = QTimer(self); self.gone.setInterval(100); self.gone.timeout.connect(self._count_down)
        self.pinned = False; self.full = self.remaining = 0.0; self.strip = QFrame(self.k); self.strip.setStyleSheet("background:#d97757;border:none;border-radius:1px")

    hold = staticmethod(lambda: False)  # is the mouse on a drawing that belongs to this note?

    def deadline(self, seconds):
        self.full = self.remaining = seconds; self.gone.start(); self._draw_strip()

    def _draw_strip(self):
        """Thin strip at the bottom that gets shorter: it shows how long the text will stay."""
        self.strip.setVisible(self.full <= 180); b = self.k.width() - 24; self.strip.setGeometry(12, self.k.height() - 6, max(0, round(b * self.remaining / (self.full or 1))), 3)

    def _count_down(self):
        if not self.isVisible():
            self.gone.stop(); return
        if self.underMouse() or self.hold():
            self.remaining = max(self.remaining, min(3.0, self.full))  # whoever points at it is still reading
        else:
            self.remaining -= 0.1
        self._draw_strip()
        if self.remaining <= 0:
            self.gone.stop(); self.hide()

    def show_text(self, text, append_parts=False, seconds=0):
        """Goes away by itself after the reading time, but never while the mouse is on it."""
        fresh = not self.isVisible(); self.whole = self.whole + "\n" + text if append_parts and not fresh else text; self.n = self.n if append_parts and not fresh else 0; self.l.setText(self.whole); self.adjustSize()
        self.place(fresh)
        self.show(); self.t.start(); self.pinned = bool(seconds); self.deadline(seconds or reading_time(self.whole))

    def place(self, fresh=True):
        """Next to the marked spot. Without a marker next to the mouse if it is in the active program, otherwise in that program's corner."""
        markers = self.markers(); c = QCursor.pos()
        if markers:
            target, s = markers[0]; others = [r for r, _ in markers[1:]]
        elif not fresh:
            target = None; s = QGuiApplication.screenAt(self.pos()) or QGuiApplication.primaryScreen(); others = []
        else:
            s = QGuiApplication.screenAt(c) or QGuiApplication.primaryScreen(); target = (c.x() - 30, c.y() - 30, c.x() + 30, c.y() + 30); others = []; f = win.foreground()
            if f and f.pid != os.getpid():
                fs = next((x for x in QGuiApplication.screens() if x.geometry().contains(*_logical(f.rect, x)[:2])), s); r = _logical(f.rect, fs)
                if not (r[0] <= c.x() < r[2] and r[1] <= c.y() < r[3]):
                    s = fs; target = (r[2] - 40, r[1] + 60, r[2] - 20, r[1] + 80)
        g = s.availableGeometry(); screen = (g.left(), g.top(), g.right(), g.bottom())
        if target is None:  # the text has grown: only keep it on the screen, do not jump
            self.move(max(screen[0], min(self.x(), screen[2] - self.width())), max(screen[1], min(self.y(), screen[3] - self.height()))); return
        self.move(*best_place((self.width(), self.height()), target, screen, others))

    markers = staticmethod(lambda: [])

    def _type_on(self):
        self.n += 4; self.l.setText(self.whole[:self.n])
        if self.n >= len(self.whole):
            self.t.stop()


class QuestionCard(Card):
    def __init__(self):
        super().__init__(); self.k.setStyleSheet("QFrame#k{background:#2b1d1f;border:2px solid #ff5d5d;border-radius:12px}"); v = QVBoxLayout(self.k); v.setContentsMargins(18, 12, 18, 14); self.l = QLabel(wordWrap=True); self.l.setTextFormat(Qt.PlainText); self.l.setFixedWidth(420); v.addWidget(self.l)
        t = QLabel('Say "Yes" or "No"        (Ctrl+Enter / Esc)'); t.setStyleSheet("font-weight:bold;font-size:15px"); v.addWidget(t)

    def show_text(self, text):
        self.l.setText(text); self.adjustSize(); r = QGuiApplication.primaryScreen().availableGeometry(); self.move(r.center().x() - self.width() // 2, r.bottom() - self.height() - 120); self.show(); self.raise_()


class MarkerLayer(QWidget):
    """One transparent layer per screen, clicks go through it."""

    def __init__(self, screen):
        super().__init__(None, ON_TOP | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus); self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating); self.s = screen; self.r = []; self.color = COLORS["yellow"]; self.text_color = ""; self.setGeometry(screen.geometry())

    def showEvent(self, e):
        super().showEvent(e); win.hide_from_capture(int(self.winId()))

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); d = self.s.devicePixelRatio(); g = self.s.geometry(); p.setFont(QFont("Segoe UI", 11)); color = QColor(self.color); edge = QColor(0, 0, 0, 150)
        pt = lambda x, y: QPointF(x / d - g.x(), y / d - g.y())
        for e in self.r:
            x, y, b, h, t, kind = e
            if kind == "arrow":
                src, end = pt(x, y), pt(b, h); w = math.atan2(end.y() - src.y(), end.x() - src.x()); neck = QPointF(end.x() - 16 * math.cos(w), end.y() - 16 * math.sin(w))
                tip = QPolygonF([end, *(QPointF(end.x() - 22 * math.cos(w + s), end.y() - 22 * math.sin(w + s)) for s in (0.45, -0.45))])
                for f, width in ((edge, 8), (color, 5)):  # dark edge, so the arrow is visible on any background
                    p.setPen(QPen(f, width, Qt.SolidLine, Qt.RoundCap)); p.setBrush(f); p.drawLine(src, neck); p.setPen(QPen(f, width - 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.drawPolygon(tip)
                self._label(p, t, QRect(round(src.x()) - 1, round(src.y()) - 1, 2, 2), end.y() < src.y())
            elif kind == "label":
                self._label(p, t, QRect(pt(x, y).toPoint(), pt(x, y).toPoint()), True)
            else:
                r = QRect(pt(x, y).toPoint(), pt(x + b, y + h).toPoint()); p.setBrush(Qt.NoBrush)
                for f, width in ((edge, 6), (color, 3)):
                    p.setPen(QPen(f, width)); p.drawEllipse(r) if kind == "circle" else p.drawRoundedRect(r, 6, 6)
                self._label(p, t, r, True)

    def _label(self, p, t, r, down):
        """Text below or above a spot, always fully on the screen."""
        if not t:
            return
        m = p.fontMetrics().boundingRect(QRect(0, 0, 320, 400), Qt.TextWordWrap, t).adjusted(-7, -4, 7, 4); m.moveTopLeft(r.bottomLeft() + QPoint(0, 6)) if down else m.moveBottomLeft(r.topLeft() - QPoint(0, 6))
        if m.bottom() > self.height():
            m.moveBottom(r.top() - 6)
        m.moveTop(max(2, m.top())); m.moveLeft(max(2, min(m.left(), self.width() - m.width() - 2)))
        f = QColor(self.color); p.setPen(Qt.NoPen); p.setBrush(f); p.drawRoundedRect(m, 5, 5); p.setPen(QColor(self.text_color) if self.text_color and self.text_color != self.color else QColor("#1d2126" if f.lightness() > 125 or f.green() > 140 else "#ffffff")); p.drawText(m, Qt.AlignCenter | Qt.TextWordWrap, t)


class RemoveButton(Card):
    """Small X on a drawing. Only appears when the mouse points at it."""

    def __init__(self, gone):
        super().__init__(); a = QHBoxLayout(self.k); a.setContentsMargins(2, 0, 2, 0); k = QPushButton("✕"); k.setToolTip("Remove drawing"); k.setFocusPolicy(Qt.NoFocus); k.clicked.connect(lambda: gone(self.target)); a.addWidget(k); self.target = None


class UserInterface(QObject):
    """notify() may be called from any thread, drawing only happens in the main thread."""
    signal = Signal(str, object)

    def __init__(self, app, typed, pause, quit_app, bar=True, stop=lambda: None, mic_toggle=lambda: None, change_setting=lambda n, w: None, cfg=None, history=lambda gone: ""):
        super().__init__(); self.app = app; self.signal.connect(self._show); self.bar = Bar(); self.note = NoteCard(); self.ask = QuestionCard(); self.mark = []; self.note.markers = lambda: [(_logical((x - 8, y - 8, x + b + 8, y + h + 34), m.s), m.s) for m in self.mark for x, y, b, h in map(bounds, m.r) if m.s.geometry().contains(*_logical((x + b // 2, y + h // 2), m.s))]; self.bar.typed.connect(typed); self.bar.quit_app.connect(quit_app); self.paused = False
        display_cfg = (cfg or {}).get("display", {}); self.color = COLORS.get(display_cfg.get("color"), COLORS["yellow"]); self.text_color = COLORS.get(display_cfg.get("text_color"), ""); self.z = "starting"; self.bar.stop.connect(stop); self.bar.mic_toggle.connect(mic_toggle); self.bar.moved.connect(self._save_position)
        if (o := str(display_cfg.get("place", "")).split(",")) and len(o) == 2 and all(x.strip().lstrip("-").isdigit() for x in o):
            self.bar.anchor = (int(o[0]), int(o[1]))
        self.remove_button = RemoveButton(self._remove_one); self.look_timer = QTimer(self); self.look_timer.setInterval(120); self.look_timer.timeout.connect(self._show_remove_button); self.look_timer.timeout.connect(self._count_drawings); self.drawings_left = 0.0; self.note.hold = self.remove_button.isVisible
        self.menu_choices = {}; self.bar.set_state("starting"); self.bar.place(); self.bar.setVisible(bar)
        self.tray = QSystemTrayIcon(self._icon("starting"), self); self.tray.activated.connect(lambda g: g == QSystemTrayIcon.Trigger and self._toggle_bar()); self.tray.setToolTip("ClawMotion"); m = self.menu = QMenu(); self.p = QAction("Pause", m, checkable=True); self.p.toggled.connect(pause); m.addAction(self.p); m.addAction("Show or hide the bar", self._toggle_bar)
        for title, name, values, is_value in (("Clicking speed", "speed", CLICK_SPEEDS, (cfg or {}).get("acting", {}).get("speed", "normal")), ("Marker color", "color", COLORS, display_cfg.get("color", "yellow"))):
            submenu = m.addMenu(title); gr = QActionGroup(submenu)
            for w in values:
                ak = submenu.addAction(w, lambda n=name, w=w: change_setting(n, w)); ak.setCheckable(True); ak.setChecked(w == is_value); gr.addAction(ak); self.menu_choices[name, w] = ak
        m.addAction("Show history", lambda: self.note.show_text(history(False), seconds=60)); m.addAction("Clear history", lambda: (history(True), self.note.show_text("The history is empty.")))
        m.addAction("Open my wishes", lambda: os.startfile(wishes_file(), "edit"))
        m.addAction("Open settings", lambda: os.startfile(DATA / "config.toml", "edit")); m.addSeparator(); m.addAction("Quit", quit_app); self.tray.setContextMenu(m); self.tray.show()

    @staticmethod
    def _icon(status_):
        px = QIcon(str(BUNDLED / "app.ico")).pixmap(64, 64); p = QPainter(px); p.setRenderHint(QPainter.Antialiasing); p.setBrush(QColor(STATE_COLORS.get(status_, "#8a94a0"))); p.setPen(QPen(QColor("white"), 4)); p.drawEllipse(px.width() - 27, px.height() - 27, 24, 24); p.end(); return QIcon(px)

    @staticmethod
    def _save_position(position):
        from brain import change_setting
        change_setting("display", "place", position)

    def _show_remove_button(self):
        """Shows the X on the drawing under the mouse. Never during work, it could be in the way."""
        c = QCursor.pos(); k = self.remove_button; target = None
        if self.z in ("ready", "listening"):
            if k.isVisible() and k.geometry().adjusted(-8, -8, 8, 8).contains(c):
                return
            for m in self.mark:
                for e in m.r:
                    x, y, b, h = bounds(e); r = _logical((x, y, x + b, y + h), m.s)
                    if m.s.geometry().contains(c) and r[0] - 12 <= c.x() <= r[2] + 12 and r[1] - 12 <= c.y() <= r[3] + 12:
                        target = e; position = r
        if target is None:
            k.hide(); return
        if target != k.target or not k.isVisible():
            k.target = target; k.adjustSize(); k.move(position[0] - k.width() // 2, position[1] - k.height() // 2); k.show(); k.raise_()

    def _remove_one(self, e):
        for m in self.mark:
            m.r = [x for x in m.r if x != e]; m.update()
        if self.mark and not self.mark[0].r:
            self._clear_drawings()
        self.remove_button.hide()

    def _share_time(self):
        """Text and drawings of one explanation belong together: they stay equally long, depending on how much there is to read in total."""
        r = self.mark[0].r if self.mark else []
        if r:
            there = self.note.isVisible(); self.drawings_left = reading_time("\n".join([*([self.note.whole] if there else []), *(e[4] or "" for e in r)]), len(r))
            if there and self.note.remaining < self.drawings_left:
                self.note.deadline(self.drawings_left)

    def _on_user_click(self, position):
        """The user clicked something (physical pixels). On the marked spot: done, drawing and text go away at once."""
        c = QCursor.pos(); n = self.note
        if any(w.isVisible() and w.geometry().contains(c) for w in (n, self.remove_button, self.bar)):
            return
        def is_hit(e):
            x, y, b, h = (e[2] - 30, e[3] - 30, 60, 60) if e[5] == "arrow" else bounds(e)  # for an arrow the tip counts
            return x - 12 <= position[0] <= x + b + 12 and y - 12 <= position[1] <= y + h + 12
        everything = self.mark[0].r if self.mark else []; gone = [e for e in everything if is_hit(e)]
        if gone:
            for e in gone: self._remove_one(e)
            if not self.mark[0].r and not n.pinned: n.hide()  # with several steps the rest stays
        elif not everything and n.isVisible() and not n.pinned and n.remaining < n.full * 0.35:
            n.hide()  # most of the reading time is over and the user keeps working: it has been read

    def _count_drawings(self):
        if self.remove_button.isVisible() or self.note.isVisible() and self.note.underMouse():
            self.drawings_left = max(self.drawings_left, 3.0)
        else:
            self.drawings_left -= 0.12
        if self.drawings_left <= 0:
            self._clear_drawings()

    def _clear_drawings(self):
        for m in self.mark: m.r.clear(); m.hide()
        self.look_timer.stop(); self.remove_button.hide()

    def _toggle_bar(self):
        self.bar.setVisible(not self.bar.isVisible()); self.bar.place()

    def notify(self, kind, data=None):
        self.signal.emit(kind, data)

    def _show(self, kind, d):
        l = self.bar
        if kind == "state": self.z = d; l.set_state(d); self.tray.setIcon(self._icon(d)); self.tray.setToolTip(f"ClawMotion: {d}")
        elif kind == "text": l.sentence(d)
        elif kind == "live": l.sentence(d, Qt.ElideLeft)  # the newest words count
        elif kind == "sequence": l.sequence(d)
        elif kind == "tokens": l.tokens(d)
        elif kind == "note": self.note.show_text(d); self._share_time()
        elif kind == "hint": l.sentence(d) if l.isVisible() else self.note.show_text(d, seconds=5)
        elif kind == "note_stay": self.note.show_text(d, seconds=60)
        elif kind == "alert":  # should be noticed even if the user is busy elsewhere
            self.note.show_text(d, seconds=900); self.tray.showMessage("ClawMotion", d, QSystemTrayIcon.Information, 15000); win.u.MessageBeep(0x40)
        elif kind == "note_gone": self.note.hide()
        elif kind == "note_add": self.note.show_text(d, True); self._share_time()
        elif kind == "ask": self.ask.show_text(d) if d else self.ask.hide()
        elif kind == "frame":
            if not self.mark: self.mark = [MarkerLayer(s) for s in self.app.screens()]
            for m in self.mark: m.color, m.text_color = self.color, self.text_color; m.r.append(d); m.show(); m.raise_(); m.update()
            self.look_timer.start()
            if self.note.isVisible(): self.note.place(); self.note.raise_()
            self._share_time()
        elif kind == "clear_all":
            self._clear_drawings(); self.note.hide()
        elif kind in ("color", "text_color"):
            setattr(self, "color" if kind == "color" else "text_color", COLORS[d])
            for m in self.mark: m.color, m.text_color = self.color, self.text_color; m.update()
        elif kind == "user_clicked": self._on_user_click(d)
        elif kind == "muted": l.set_muted(d)
        if kind in ("color", "speed") and (kind, d) in self.menu_choices: self.menu_choices[kind, d].setChecked(True)
