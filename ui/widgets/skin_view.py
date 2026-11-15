import math
from PyQt5.QtWidgets import QWidget
from PyQt5.QtGui import (QPainter, QTransform, QPolygonF, QImage,
                         QPainterPath)
from PyQt5.QtCore import Qt, QPointF, QTimer


class SkinView(QWidget):
    """Простейший 3D-просмотрщик головы скина: куб с текстурами."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rot_x = -10
        self.rot_y = 25
        self.faces = {}
        self._last_mouse = None
        self.setMinimumSize(200, 300)
        self.setMouseTracking(True)

        self._auto = True
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._auto_rotate)
        self._timer.start(40)

    def _auto_rotate(self):
        if self._auto:
            self.rot_y = (self.rot_y + 0.4) % 360
            self.update()

    def set_skin(self, image: QImage):
        if image.isNull():
            return
        if image.width() not in (64, 128, 256):
            image = image.scaled(64, 64, Qt.IgnoreAspectRatio,
                                 Qt.SmoothTransformation)
        scale = max(1, image.width() // 64)
        image = image.convertToFormat(QImage.Format_ARGB32)

        def crop(x, y, s=8):
            return image.copy(x * scale, y * scale,
                              s * scale, s * scale)

        self.faces = {
            "front": crop(8, 8),
            "back": crop(24, 8),
            "right": crop(0, 8),
            "left": crop(16, 8),
            "top": crop(8, 0),
            "bottom": crop(16, 0),
        }
        self.update()

    def mousePressEvent(self, e):
        self._last_mouse = e.pos()
        self._auto = False

    def mouseMoveEvent(self, e):
        if self._last_mouse is not None:
            dx = e.x() - self._last_mouse.x()
            dy = e.y() - self._last_mouse.y()
            self.rot_y = (self.rot_y + dx) % 360
            self.rot_x = max(-89, min(89, self.rot_x + dy))
            self._last_mouse = e.pos()
            self.update()

    def mouseReleaseEvent(self, e):
        self._last_mouse = None

    def mouseDoubleClickEvent(self, e):
        self._auto = not self._auto

    def paintEvent(self, ev):
        if not self.faces:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)

        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        s = min(w, h) * 0.28

        # Куб: для каждой грани — 4 вершины в порядке TL, TR, BR, BL
        faces_3d = [
            ("front", [(-s,  s,  s), ( s,  s,  s), ( s, -s,  s), (-s, -s,  s)]),
            ("back",  [( s,  s, -s), (-s,  s, -s), (-s, -s, -s), ( s, -s, -s)]),
            ("right", [( s,  s,  s), ( s,  s, -s), ( s, -s, -s), ( s, -s,  s)]),
            ("left",  [(-s,  s, -s), (-s,  s,  s), (-s, -s,  s), (-s, -s, -s)]),
            ("top",   [(-s,  s, -s), ( s,  s, -s), ( s,  s,  s), (-s,  s,  s)]),
            ("bottom",[(-s, -s,  s), ( s, -s,  s), ( s, -s, -s), (-s, -s, -s)]),
        ]

        rx = math.radians(self.rot_x)
        ry = math.radians(self.rot_y)
        cxr, sxr = math.cos(rx), math.sin(rx)
        cyr, syr = math.cos(ry), math.sin(ry)

        def rotate(v):
            x, y, z = v
            x1 = x * cyr + z * syr
            z1 = -x * syr + z * cyr
            y2 = y * cxr - z1 * sxr
            z2 = y * sxr + z1 * cxr
            return (x1, y2, z2)

        projected = []
        for name, verts in faces_3d:
            rv = [rotate(v) for v in verts]
            avg_z = sum(v[2] for v in rv) / 4
            pts = [QPointF(cx + v[0], cy - v[1]) for v in rv]
            projected.append((name, avg_z, pts))

        projected.sort(key=lambda t: t[1])

        for name, _, pts in projected:
            if name not in self.faces:
                continue
            self._draw_face(p, self.faces[name], pts)

        p.end()

    def _draw_face(self, painter, image, pts):
        w = image.width()
        h = image.height()
        src = QPolygonF([QPointF(0, 0), QPointF(w, 0),
                         QPointF(w, h), QPointF(0, h)])
        dst = QPolygonF(pts)
        t = QTransform()
        if not QTransform.quadToQuad(src, dst, t):
            return
        path = QPainterPath()
        path.addPolygon(dst)
        path.closeSubpath()
        painter.save()
        painter.setClipPath(path)
        painter.setTransform(t, True)
        painter.drawImage(0, 0, image)
        painter.restore()