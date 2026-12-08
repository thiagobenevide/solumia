"""Full-screen code window for `capture.latency screen`: the phone camera films it.

Redrawn on every frame of the GTK frame clock with the time of the draw; Esc or Q closes it.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from .latency import BORDER, COLUMNS, ROWS, cell_box, encode, now_ms  # noqa: E402

# code size relative to the screen height; the dark margin lets the reader find the white frame
CODE_HEIGHT = 0.8
CODE_ASPECT = 16 / 9


def code_rect(width: int, height: int) -> tuple[float, float, float, float]:
    code_height = height * CODE_HEIGHT
    code_width = min(width * 0.9, code_height * CODE_ASPECT)
    return (width - code_width) / 2, (height - code_height) / 2, code_width, code_height


def paint(context, x: float, y: float, width: float, height: float, bits: list[int]) -> None:
    edge_x = width * BORDER
    edge_y = height * BORDER
    context.set_source_rgb(1, 1, 1)
    context.rectangle(x, y, width, edge_y)
    context.rectangle(x, y + height - edge_y, width, edge_y)
    context.rectangle(x, y, edge_x, height)
    context.rectangle(x + width - edge_x, y, edge_x, height)
    for row in range(ROWS):
        for column in range(COLUMNS):
            if bits[row * COLUMNS + column]:
                left, top, cell_width, cell_height = cell_box(column, row)
                context.rectangle(x + left * width, y + top * height, cell_width * width,
                                  cell_height * height)
    context.fill()


def on_draw(widget, context) -> bool:
    width = widget.get_allocated_width()
    height = widget.get_allocated_height()
    context.set_source_rgb(0, 0, 0)
    context.paint()
    x, y, code_width, code_height = code_rect(width, height)
    paint(context, x, y, code_width, code_height, encode(now_ms()))
    return False


def on_tick(widget, _clock) -> bool:
    widget.queue_draw()
    return True


def on_key(_window, event) -> bool:
    if event.keyval in (Gdk.KEY_Escape, Gdk.KEY_q, Gdk.KEY_Q):
        Gtk.main_quit()
    return False


def show() -> None:
    window = Gtk.Window(title="capture latency")
    area = Gtk.DrawingArea()
    area.connect("draw", on_draw)
    area.add_tick_callback(on_tick)
    window.add(area)
    window.connect("key-press-event", on_key)
    window.connect("destroy", Gtk.main_quit)
    window.fullscreen()
    window.show_all()
    Gtk.main()
