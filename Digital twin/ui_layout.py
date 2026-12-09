import pygame
import math
from dataclasses import dataclass
from typing import List, Tuple, Optional

# -----------------------
# Theme tokens
# -----------------------
@dataclass
class Theme:
    bg0: Tuple[int, int, int] = (11, 17, 26)          # #0B111A
    surf1: Tuple[int, int, int] = (15, 23, 42)        # #0F172A
    surf2: Tuple[int, int, int] = (17, 24, 39)        # #111827
    text1: Tuple[int, int, int] = (229, 231, 235)    # #E5E7EB
    text2: Tuple[int, int, int] = (156, 163, 175)    # #9CA3AF
    border: Tuple[int, int, int] = (255, 255, 255)
    border_a: int = 20
    accent: Tuple[int, int, int] = (56, 189, 248)     # #38BDF8
    success: Tuple[int, int, int] = (34, 197, 94)
    warn: Tuple[int, int, int] = (245, 158, 11)
    danger: Tuple[int, int, int] = (239, 68, 68)
    radius: int = 8
    gap: int = 16
    pad: int = 16
    h1: int = 32
    h2: int = 20
    body: int = 16
    label: int = 12

THEME = Theme()

# -----------------------
# Utility drawing helpers
# -----------------------
def draw_rounded_rect(surf: pygame.Surface, rect: pygame.Rect, color: Tuple[int, int, int], radius: int):
    pygame.draw.rect(surf, color, rect, border_radius=radius)

def draw_panel(surf: pygame.Surface, rect: pygame.Rect, theme: Theme = THEME):
    # background
    draw_rounded_rect(surf, rect, theme.surf1, theme.radius)
    # subtle border
    border = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    pygame.draw.rect(border, (*theme.border, theme.border_a), border.get_rect(), width=1, border_radius=theme.radius)
    surf.blit(border, rect.topleft)

def clamp(n, lo, hi):
    return max(lo, min(n, hi))

# -----------------------
# Base widget system (retained mode)
# -----------------------
class Widget:
    def __init__(self):
        self.rect = pygame.Rect(0, 0, 0, 0)
        self.children: List[Widget] = []
        self.visible = True
        self.min_w = 0
        self.min_h = 0

    def add(self, child: 'Widget') -> 'Widget':
        self.children.append(child)
        return child

    def measure(self, avail_w: int, avail_h: int) -> Tuple[int, int]:
        return (self.min_w, self.min_h)

    def arrange(self, x: int, y: int, w: int, h: int):
        self.rect.update(x, y, w, h)

    def draw(self, surf: pygame.Surface):
        for c in self.children:
            if c.visible:
                c.draw(surf)

    def layout_and_draw(self, surf: pygame.Surface, x: int, y: int, w: int, h: int):
        self.arrange(x, y, w, h)
        self.draw(surf)

class Panel(Widget):
    def __init__(self, title: Optional[str] = None, theme: Theme = THEME):
        super().__init__()
        self.title = title
        self.theme = theme
        self.padding = theme.pad
        self.font_label = pygame.font.SysFont('Inter,Segoe UI,Arial', theme.label)
        self.font_body = pygame.font.SysFont('Inter,Segoe UI,Arial', theme.body)
        self.header_h = 0
        self.content_rect = pygame.Rect(0, 0, 0, 0)

    def arrange(self, x: int, y: int, w: int, h: int):
        super().arrange(x, y, w, h)
        self.header_h = 0
        if self.title:
            self.header_h = max(self.font_label.get_height() + 8, 24)
        self.content_rect = pygame.Rect(
            x + self.padding,
            y + self.padding + self.header_h,
            max(0, w - 2 * self.padding),
            max(0, h - 2 * self.padding - self.header_h)
        )

    def draw(self, surf: pygame.Surface):
        draw_panel(surf, self.rect, self.theme)
        if self.title:
            label = self.font_label.render(self.title.upper(), True, self.theme.text2)
            surf.blit(label, (self.rect.x + self.padding, self.rect.y + self.padding - 2))
        prev_clip = surf.get_clip()
        surf.set_clip(self.content_rect)
        for c in self.children:
            if c.visible:
                c.draw(surf)
        surf.set_clip(prev_clip)

class Text(Widget):
    def __init__(self, text: str, size: int = THEME.body, color: Tuple[int, int, int] = THEME.text1):
        super().__init__()
        self.text = text
        self.size = size
        self.color = color
        self.font = pygame.font.SysFont('JetBrainsMono,Consolas,Menlo,monospace', size)
        self.surf = None

    def arrange(self, x: int, y: int, w: int, h: int):
        super().arrange(x, y, w, h)
        self.surf = self.font.render(self.text, True, self.color)

    def draw(self, surf: pygame.Surface):
        if self.surf:
            surf.blit(self.surf, self.rect.topleft)

class ProgressBar(Widget):
    def __init__(self, value: float = 0.5, theme: Theme = THEME):
        super().__init__()
        self.value = clamp(value, 0, 1)
        self.theme = theme
        self.h = 8

    def arrange(self, x: int, y: int, w: int, h: int):
        super().arrange(x, y, w, self.h)

    def draw(self, surf: pygame.Surface):
        track = pygame.Rect(self.rect)
        pygame.draw.rect(surf, (255, 255, 255, 25), track, border_radius=4)
        bar = pygame.Rect(self.rect.x, self.rect.y, int(self.rect.w * self.value), self.rect.h)
        pygame.draw.rect(surf, self.theme.accent, bar, border_radius=4)

class VBox(Widget):
    def __init__(self, gap: int = THEME.gap):
        super().__init__()
        self.gap = gap
        self.rows: List[Tuple[Widget, Optional[int]]] = []

    def add_rows(self, rows: List[Tuple[Widget, Optional[int]]]):
        self.rows = rows
        return self

    def arrange(self, x: int, y: int, w: int, h: int):
        super().arrange(x, y, w, h)
        fixed = sum(r[1] or 0 for r in self.rows)
        flex_n = sum(1 for r in self.rows if r[1] is None)
        total_gaps = self.gap * (len(self.rows) - 1) if self.rows else 0
        remain = max(0, h - fixed - total_gaps)
        ycur = y
        for widget, fixed_h in self.rows:
            wh = fixed_h if fixed_h is not None else (remain // max(1, flex_n))
            widget.arrange(x, ycur, w, wh)
            ycur += wh + self.gap

    def draw(self, surf: pygame.Surface):
        for w, _ in self.rows:
            if w.visible:
                w.draw(surf)

class HBox(Widget):
    def __init__(self, gap: int = THEME.gap):
        super().__init__()
        self.gap = gap
        self.cols: List[Tuple[Widget, Optional[int]]] = []

    def add_cols(self, cols: List[Tuple[Widget, Optional[int]]]):
        self.cols = cols
        return self

    def arrange(self, x: int, y: int, w: int, h: int):
        super().arrange(x, y, w, h)
        fixed = sum(c[1] or 0 for c in self.cols)
        flex_n = sum(1 for c in self.cols if c[1] is None)
        total_gaps = self.gap * (len(self.cols) - 1) if self.cols else 0
        remain = max(0, w - fixed - total_gaps)
        xcur = x
        for widget, fixed_w in self.cols:
            ww = fixed_w if fixed_w is not None else (remain // max(1, flex_n))
            widget.arrange(xcur, y, ww, h)
            xcur += ww + self.gap

    def draw(self, surf: pygame.Surface):
        for w, _ in self.cols:
            if w.visible:
                w.draw(surf)

class Dock(Widget):
    def __init__(self, gap: int = THEME.gap, top: Optional[Widget] = None, bottom: Optional[Widget] = None,
                 left: Optional[Widget] = None, right: Optional[Widget] = None, center: Optional[Widget] = None):
        super().__init__()
        self.gap = gap
        self.top = top
        self.bottom = bottom
        self.left = left
        self.right = right
        self.center = center

    def arrange(self, x: int, y: int, w: int, h: int):
        super().arrange(x, y, w, h)
        top_h = self.top.min_h if self.top else 0
        bottom_h = self.bottom.min_h if self.bottom else 0
        ycur = y
        if self.top:
            self.top.arrange(x, ycur, w, top_h)
            ycur += top_h + self.gap
        content_h = h - top_h - bottom_h - (self.gap if self.top else 0) - (self.gap if self.bottom else 0)
        xcur = x
        left_w = self.left.min_w if self.left else 0
        right_w = self.right.min_w if self.right else 0
        if self.left:
            self.left.arrange(xcur, ycur, left_w, content_h)
            xcur += left_w + self.gap
        center_w = w - left_w - right_w - (self.gap if self.left else 0) - (self.gap if self.right else 0)
        if self.center:
            self.center.arrange(xcur, ycur, center_w, content_h)
        if self.right:
            self.right.arrange(x + w - right_w, ycur, right_w, content_h)
        if self.bottom:
            self.bottom.arrange(x, y + h - bottom_h, w, bottom_h)

    def draw(self, surf: pygame.Surface):
        for region in [self.top, self.left, self.center, self.right, self.bottom]:
            if region and region.visible:
                region.draw(surf)

# -----------------------
# Specific panels used in the app
# -----------------------
class Header(Panel):
    def __init__(self):
        super().__init__(title=None)
        self.min_h = 64
        self.font = pygame.font.SysFont('Inter,Segoe UI,Arial', THEME.h2)
        self.kpi_font = pygame.font.SysFont('JetBrains Mono,Consolas', THEME.h1, bold=True)
        self.title_pos = (0, 0)
        self.kpi_pos = (0, 0)

    def arrange(self, x: int, y: int, w: int, h: int):
        super().arrange(x, y, w, h)
        self.title_pos = (x + THEME.pad, y + THEME.pad)
        self.kpi_pos = (x + w - 220, y + THEME.pad)

    def draw(self, surf: pygame.Surface):
        draw_panel(surf, self.rect, THEME)
        title = self.font.render('IRIS — Digital Twin', True, THEME.text2)
        surf.blit(title, self.title_pos)
        kpil = pygame.font.SysFont('Inter', 12).render('SYSTEM HEALTH', True, THEME.text2)
        surf.blit(kpil, (self.kpi_pos[0], self.kpi_pos[1]))
        kpi = self.kpi_font.render('111.2', True, THEME.text1)
        surf.blit(kpi, (self.kpi_pos[0], self.kpi_pos[1] + 12))

class Canvas(Panel):
    def __init__(self, ui):
        super().__init__(title=None)
        self.ui = ui
        self.bg = THEME.surf2
        self.min_w = 200
        self.min_h = 200

    def draw(self, surf: pygame.Surface):
        draw_panel(surf, self.rect, THEME)
        inner = self.content_rect
        pygame.draw.rect(surf, self.bg, inner, border_radius=THEME.radius)
        # reuse existing drawing methods from the UI
        self.ui.draw_grid()
        self.ui.draw_track(0)  # dt not needed for static background
        self.ui.draw_anomalies_on_track()
        self.ui.draw_coach(0)

class TelemetryPanel(Panel):
    def __init__(self, ui):
        super().__init__(title='Sensor Telemetry')
        self.ui = ui
        self.min_w = 320
        self.font = pygame.font.SysFont('Inter', 14)

    def draw(self, surf: pygame.Surface):
        super().draw(surf)
        lines = [
            f'LiDAR: {self.ui.telemetry.lidar.scan_rate_hz:.0f} Hz',
            f'IMU: {self.ui.telemetry.imu_rate_hz:.0f} Hz',
            f'Camera: {self.ui.telemetry.camera.fps:.0f} FPS',
            f'GPS: ±{self.ui.telemetry_state.get("gps_error_m",0):.1f} m'
        ]
        y = self.content_rect.y
        for s in lines:
            surf.blit(self.font.render(s, True, THEME.text1), (self.content_rect.x, y))
            y += 22
        # simple progress bar for overall health
        pb = ProgressBar(0.72)
        pb.arrange(self.content_rect.x, y, self.content_rect.w, 10)
        pb.draw(surf)

class DynamicsPanel(Panel):
    def __init__(self, ui):
        super().__init__(title='Vehicle Dynamics')
        self.ui = ui
        self.min_w = 320
        self.font = pygame.font.SysFont('Inter', 14)

    def draw(self, surf: pygame.Surface):
        super().draw(surf)
        data = [
            f'Speed: {self.ui.speed * 3.6:.1f} km/h',
            f'Accel: {self.ui.physics_state.get("accel_mps2",0):.2f} m/s²',
            f'Grade: {self.ui.grade * 100:.1f}%',
            f'Curve: {self.ui.curvature_1pm:.1f} 1/m'
        ]
        y = self.content_rect.y
        for s in data:
            surf.blit(self.font.render(s, True, THEME.text1), (self.content_rect.x, y))
            y += 22

class AlertsPanel(Panel):
    def __init__(self, ui):
        super().__init__(title='Alerts & Dispatch')
        self.ui = ui
        self.min_w = 320
        self.font = pygame.font.SysFont('Inter', 14)

    def draw(self, surf: pygame.Surface):
        super().draw(surf)
        items = [
            ('Rail Wear', THEME.warn),
            ('Track Crack', THEME.danger),
            ('Gauge Drift', THEME.warn),
            ('Rolling Box Hot', THEME.danger)
        ]
        y = self.content_rect.y
        for txt, col in items:
            chip = pygame.Rect(self.content_rect.x, y, self.content_rect.w, 36)
            draw_rounded_rect(surf, chip, THEME.surf2, 6)
            pygame.draw.rect(surf, col, (chip.x + 10, chip.y + 14, 8, 8), border_radius=4)
            surf.blit(self.font.render(txt, True, THEME.text1), (chip.x + 28, chip.y + 9))
            y += 44

class Footer(Panel):
    def __init__(self, ui):
        super().__init__(title='Trip Control Center')
        self.ui = ui
        self.min_h = 160
        self.font = pygame.font.SysFont('Inter,Segoe UI,Arial', THEME.h2)

    def draw(self, surf: pygame.Surface):
        draw_panel(surf, self.rect, THEME)
        inner = self.content_rect
        pygame.draw.rect(surf, THEME.surf2, inner, border_radius=THEME.radius)
        # simple timeline placeholder (sparkline)
        pts = []
        for i in range(inner.w):
            t = i / 40.0
            y = inner.centery + int(30 * math.sin(t) + 10 * math.sin(3 * t))
            pts.append((inner.x + i, y))
        if len(pts) > 1:
            pygame.draw.lines(surf, THEME.accent, False, pts, 2)

# Build the full UI tree (call from the main UI class)
def build_ui(ui):
    header = Header()
    left = VBox().add_rows([
        (TelemetryPanel(ui), None),
        (DynamicsPanel(ui), None),
        (AlertsPanel(ui), None)
    ])
    center = Canvas(ui)
    right = Panel(title='Physics Monitor')
    # reuse the existing draw_physics_panel method for content
    right.min_w = 320
    right.draw = lambda surf: ui.draw_physics_panel()
    footer = Footer(ui)
    root = Dock(top=header, left=left, center=center, right=right, bottom=footer)
    # set minimum sizes to avoid collapse
    header.min_h = 72
    left.min_w = 320
    right.min_w = 320
    footer.min_h = 160
    return root
