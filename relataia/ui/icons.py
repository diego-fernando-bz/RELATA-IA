from __future__ import annotations

from functools import lru_cache

import customtkinter as ctk
from PIL import Image, ImageDraw


class IconProvider:
    """Genera iconos vectoriales simples en runtime.

    No requiere archivos externos ni paquetes de iconos. Usa Pillow para
    dibujar iconos monocromos consistentes y `CTkImage` para CustomTkinter.
    """

    def __init__(self, default_color: str = "#9AA9BC", accent_color: str = "#00E5FF") -> None:
        self.default_color = default_color
        self.accent_color = accent_color
        self._cache: dict[tuple[str, int, str], ctk.CTkImage] = {}

    def icon(self, name: str, size: int = 20, color: str | None = None) -> ctk.CTkImage:
        chosen_color = color or self.default_color
        key = (name, size, chosen_color)
        if key in self._cache:
            return self._cache[key]

        image = self._draw(name, size, chosen_color)
        ctk_image = ctk.CTkImage(light_image=image, dark_image=image, size=(size, size))
        self._cache[key] = ctk_image
        return ctk_image

    def accent(self, name: str, size: int = 20) -> ctk.CTkImage:
        return self.icon(name, size=size, color=self.accent_color)

    def clear_cache(self) -> None:
        self._cache.clear()

    def _draw(self, name: str, size: int, color: str) -> Image.Image:
        scale = 4
        canvas_size = size * scale
        image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        stroke = max(2, int(size * 0.09 * scale))
        unit = canvas_size / 24.0

        def p(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
            return [(x * unit, y * unit) for x, y in points]

        def rect(x0: float, y0: float, x1: float, y1: float, radius: float = 2.0) -> None:
            draw.rounded_rectangle(
                (x0 * unit, y0 * unit, x1 * unit, y1 * unit),
                radius=radius * unit,
                outline=color,
                width=stroke,
            )

        def line(points: list[tuple[float, float]]) -> None:
            draw.line(p(points), fill=color, width=stroke, joint="curve")

        def ellipse(x0: float, y0: float, x1: float, y1: float) -> None:
            draw.ellipse(
                (x0 * unit, y0 * unit, x1 * unit, y1 * unit),
                outline=color,
                width=stroke,
            )

        def filled_ellipse(x0: float, y0: float, x1: float, y1: float) -> None:
            draw.ellipse((x0 * unit, y0 * unit, x1 * unit, y1 * unit), fill=color)

        name = name.lower().strip()

        if name in {"home", "inicio", "dashboard"}:
            line([(3, 11), (12, 3), (21, 11)])
            line([(5, 10), (5, 21), (19, 21), (19, 10)])
            rect(10, 14, 14, 21, 1)
        elif name in {"plus", "new", "nuevo", "add"}:
            line([(12, 5), (12, 19)])
            line([(5, 12), (19, 12)])
        elif name in {"film", "video", "clapper", "render", "montaje"}:
            rect(3, 6, 21, 19, 2)
            line([(3, 10), (21, 10)])
            line([(7, 6), (5, 10)])
            line([(11, 6), (9, 10)])
            line([(15, 6), (13, 10)])
            line([(19, 6), (17, 10)])
        elif name in {"script", "guion", "text", "file-text"}:
            rect(5, 3, 19, 21, 2)
            line([(8, 8), (16, 8)])
            line([(8, 12), (16, 12)])
            line([(8, 16), (13, 16)])
        elif name in {"image", "imagen", "storyboard", "picture"}:
            rect(3, 5, 21, 19, 2)
            ellipse(7, 8, 11, 12)
            line([(3, 17), (9, 11), (13, 14), (17, 10), (21, 15)])
        elif name in {"mic", "voice", "voz", "audio"}:
            rect(9, 3, 15, 14, 3)
            line([(6, 11), (6, 13), (9, 17), (15, 17), (18, 13), (18, 11)])
            line([(12, 17), (12, 21)])
            line([(9, 21), (15, 21)])
        elif name in {"settings", "config", "ajustes"}:
            ellipse(9, 9, 15, 15)
            line([(12, 2), (12, 5)])
            line([(12, 19), (12, 22)])
            line([(2, 12), (5, 12)])
            line([(19, 12), (22, 12)])
            line([(4, 4), (6, 6)])
            line([(18, 18), (20, 20)])
            line([(20, 4), (18, 6)])
            line([(6, 18), (4, 20)])
        elif name in {"play", "preview", "reproducir"}:
            draw.polygon(p([(8, 5), (19, 12), (8, 19)]), outline=color, width=stroke)
        elif name in {"folder", "carpeta"}:
            line([(3, 6), (9, 6), (11, 8), (21, 8), (21, 19), (3, 19), (3, 6)])
        elif name in {"export", "download", "save", "mp4"}:
            line([(12, 3), (12, 15)])
            line([(7, 10), (12, 15), (17, 10)])
            line([(4, 19), (4, 21), (20, 21), (20, 19)])
        elif name in {"sparkle", "ai", "magic", "auto"}:
            line([(12, 3), (12, 9)])
            line([(12, 15), (12, 21)])
            line([(3, 12), (9, 12)])
            line([(15, 12), (21, 12)])
            line([(6, 6), (8, 8)])
            line([(16, 16), (18, 18)])
            line([(18, 6), (16, 8)])
            line([(8, 16), (6, 18)])
        elif name in {"project", "projects", "proyectos", "layers"}:
            line([(12, 3), (21, 8), (12, 13), (3, 8), (12, 3)])
            line([(3, 12), (12, 17), (21, 12)])
            line([(3, 16), (12, 21), (21, 16)])
        elif name in {"chevron-right", "next", "forward"}:
            line([(9, 5), (16, 12), (9, 19)])
        elif name in {"chevron-left", "back", "previous"}:
            line([(15, 5), (8, 12), (15, 19)])
        elif name in {"check", "ok", "approve", "aprobar"}:
            line([(4, 12), (9, 17), (20, 6)])
        elif name in {"warning", "alert", "advertencia"}:
            line([(12, 3), (22, 21), (2, 21), (12, 3)])
            line([(12, 9), (12, 14)])
            filled_ellipse(11, 17, 13, 19)
        elif name in {"close", "cancel", "x"}:
            line([(6, 6), (18, 18)])
            line([(18, 6), (6, 18)])
        elif name in {"search", "buscar"}:
            ellipse(4, 4, 15, 15)
            line([(14, 14), (21, 21)])
        elif name in {"refresh", "regenerate", "repeat"}:
            line([(20, 12), (20, 17), (16, 20), (8, 20), (4, 16), (4, 10), (8, 6), (15, 6)])
            line([(15, 3), (19, 6), (15, 9)])
        elif name in {"music", "musica"}:
            ellipse(5, 15, 10, 20)
            ellipse(14, 13, 19, 18)
            line([(10, 17), (10, 4), (19, 3), (19, 15)])
        elif name in {"subtitle", "subtitles", "caption"}:
            rect(3, 5, 21, 19, 2)
            line([(7, 10), (17, 10)])
            line([(7, 14), (13, 14)])
        elif name in {"info", "about"}:
            ellipse(4, 4, 20, 20)
            line([(12, 11), (12, 16)])
            filled_ellipse(11, 7, 13, 9)
        else:
            rect(5, 5, 19, 19, 3)

        return image.resize((size, size), Image.Resampling.LANCZOS)


@lru_cache(maxsize=1)
def shared_icons() -> IconProvider:
    return IconProvider()
