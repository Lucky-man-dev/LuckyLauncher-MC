"""3D-просмотрщик скина Minecraft: полное тело (classic / slim)."""
import math
from PyQt5.QtWidgets import QWidget
from PyQt5.QtGui import (QPainter, QTransform, QPolygonF, QImage,
                         QPainterPath, QColor, QPen)
from PyQt5.QtCore import Qt, QPointF, QTimer

from core.i18n import I18n


def _box_quads(x0, y0, z0, x1, y1, z1):
    """6 граней box'а как квады в порядке TL,TR,BR,BL (извне).
    'right' = -X (персонаж смотрит +Z, его правая сторона — это -X)."""
    return {
        "front":  [(x0, y1, z1), (x1, y1, z1), (x1, y0, z1), (x0, y0, z1)],
        "back":   [(x1, y1, z0), (x0, y1, z0), (x0, y0, z0), (x1, y0, z0)],
        "right":  [(x0, y1, z0), (x0, y1, z1), (x0, y0, z1), (x0, y0, z0)],
        "left":   [(x1, y1, z1), (x1, y1, z0), (x1, y0, z0), (x1, y0, z1)],
        "top":    [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)],
        "bottom": [(x0, y0, z1), (x1, y0, z1), (x1, y0, z0), (x0, y0, z0)],
    }


class SkinView(QWidget):
    """Полнотелый 3D-просмотрщик скина. Вращение мышью, авто-вращение по таймеру."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rot_x = -10
        self.rot_y = 25
        self._faces = []  # [(QImage, [(x,y,z)*4])]
        self._last_mouse = None
        self.setMinimumSize(200, 300)
        self.setMouseTracking(True)

        self._auto = True
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._auto_rotate)
        self._timer.start(40)

    # ---------- public ----------
    def set_skin(self, image: QImage, model: str = "classic"):
        if image is None or image.isNull():
            self._faces = []
            self.update()
            return
        if image.width() not in (64, 128, 256):
            image = image.scaled(64, 64, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        image = image.convertToFormat(QImage.Format_ARGB32)
        self._faces = self._build_faces(image, model)
        self.update()

    def clear(self):
        self._faces = []
        self.update()

    # ---------- построение граней ----------
    def _build_faces(self, image, model):
        scale = max(1, image.width() // 64)

        def crop(x, y, w, h):
            return image.copy(x * scale, y * scale, w * scale, h * scale)

        is_slim = (model == "slim")
        faces = []

        def add_box(x0, y0, z0, x1, y1, z1, uv):
            quads = _box_quads(x0, y0, z0, x1, y1, z1)
            for name, verts in quads.items():
                tex = crop(*uv[name])
                faces.append((tex, verts))

        # Голова: 8×8×8
        add_box(-4, 6, -4, 4, 14, 4, {
            "front":  (8, 8, 8, 8),
            "back":   (24, 8, 8, 8),
            "right":  (0, 8, 8, 8),
            "left":   (16, 8, 8, 8),
            "top":    (8, 0, 8, 8),
            "bottom": (16, 0, 8, 8),
        })

        # Тело: 8×12×4
        add_box(-4, -6, -2, 4, 6, 2, {
            "front":  (20, 20, 8, 12),
            "back":   (32, 20, 8, 12),
            "right":  (16, 20, 4, 12),
            "left":   (28, 20, 4, 12),
            "top":    (20, 16, 8, 4),
            "bottom": (28, 16, 8, 4),
        })

        # Правая нога (-X), 4×12×4
        add_box(-4, -18, -2, 0, -6, 2, {
            "front":  (4, 20, 4, 12),
            "back":   (12, 20, 4, 12),
            "right":  (0, 20, 4, 12),
            "left":   (8, 20, 4, 12),
            "top":    (4, 16, 4, 4),
            "bottom": (8, 16, 4, 4),
        })

        # Левая нога (+X), 4×12×4
        add_box(0, -18, -2, 4, -6, 2, {
            "front":  (20, 52, 4, 12),
            "back":   (28, 52, 4, 12),
            "right":  (16, 52, 4, 12),
            "left":   (24, 52, 4, 12),
            "top":    (20, 48, 4, 4),
            "bottom": (24, 48, 4, 4),
        })

        # Правая рука (-X). Classic 4w, slim 3w.
        if is_slim:
            add_box(-7, -6, -2, -4, 6, 2, {
                "front":  (44, 20, 3, 12),
                "back":   (51, 20, 3, 12),
                "right":  (40, 20, 4, 12),
                "left":   (47, 20, 4, 12),
                "top":    (44, 16, 3, 4),
                "bottom": (47, 16, 3, 4),
            })
        else:
            add_box(-8, -6, -2, -4, 6, 2, {
                "front":  (44, 20, 4, 12),
                "back":   (52, 20, 4, 12),
                "right":  (40, 20, 4, 12),
                "left":   (48, 20, 4, 12),
                "top":    (44, 16, 4, 4),
                "bottom": (48, 16, 4, 4),
            })

        # Левая рука (+X). Classic 4w, slim 3w.
        if is_slim:
            add_box(4, -6, -2, 7, 6, 2, {
                "front":  (36, 52, 3, 12),
                "back":   (43, 52, 3, 12),
                "right":  (32, 52, 4, 12),
                "left":   (39, 52, 4, 12),
                "top":    (36, 48, 3, 4),
                "bottom": (39, 48, 3, 4),
            })
        else:
            add_box(4, -6, -2, 8, 6, 2, {
                "front":  (36, 52, 4, 12),
                "back":   (44, 52, 4, 12),
                "right":  (32, 52, 4, 12),
                "left":   (40, 52, 4, 12),
                "top":    (36, 48, 4, 4),
                "bottom": (40, 48, 4, 4),
            })

        return faces

    # ---------- события ----------
    def _auto_rotate(self):
        if self._auto:
            self.rot_y = (self.rot_y + 0.4) % 360
            self.update()

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def showEvent(self, e):
        self._timer.start(40)
        super().showEvent(e)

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

    # ---------- рендер ----------
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # ВАЖНО: SmoothPixmapTransform отключён, чтобы пиксели скина оставались чёткими.
        p.setRenderHint(QPainter.SmoothPixmapTransform, False)

        if not self._faces:
            p.setPen(QPen(QColor(150, 150, 160)))
            font = p.font()
            font.setPointSize(12)
            p.setFont(font)
            p.drawText(self.rect(), Qt.AlignCenter, I18n.tr("skin_view_empty", "Нет скина"))
            p.end()
            return

        w, h = self.width(), self.height()
        unit = min(w, h) * 0.022
        cx = w / 2
        cy = h / 2 - 2 * unit

        rx = math.radians(self.rot_x)
        ry = math.radians(self.rot_y)
        cxr, sxr = math.cos(rx), math.sin(rx)
        cyr, syr = math.cos(ry), math.sin(ry)

        def project(v):
            x, y, z = v
            x1 = x * cyr + z * syr
            z1 = -x * syr + z * cyr
            y2 = y * cxr - z1 * sxr
            z2 = y * sxr + z1 * cxr
            return (cx + x1 * unit, cy - y2 * unit, z2 * unit)

        projected = []
        for tex, verts in self._faces:
            rv = [project(v) for v in verts]
            avg_z = sum(v[2] for v in rv) / 4
            pts = [QPointF(v[0], v[1]) for v in rv]
            projected.append((avg_z, tex, pts))

        projected.sort(key=lambda t: t[0])

        for _, tex, pts in projected:
            self._draw_face(p, tex, pts)

        p.end()

    def _draw_face(self, painter, image, pts):
        w = image.width()
        h = image.height()
        if w <= 0 or h <= 0:
            return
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
        # Отключаем сглаживание для самого изображения (пиксель-арт должен быть чётким)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, False)
        painter.drawImage(0, 0, image)
        painter.restore()