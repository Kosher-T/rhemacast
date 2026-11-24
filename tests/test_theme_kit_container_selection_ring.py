"""The selected container wears a ring on its exact bounds, in the theme accent.

The workspace canvas is a schematic: it paints boxes, not the rendered theme,
so a tinted fill alone made it hard to see where the container being edited
actually starts and ends while its size or position changed. The selected box
now also carries a 2px ring whose outer edge sits exactly on the container's
boundary, painted in the *active app theme's* accent role.

These are paint-level assertions on a real offscreen render: they read the
pixels back, so they prove the geometry and the colour rather than the code
that computes them. The eight resize handles sit on the ring, so the ring is
sampled everywhere *except* under them.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtGui import QColor  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui import app_theme  # noqa: E402
from ui.theme_kit.container_canvas import ContainerBox, ContainerCanvas  # noqa: E402

WIDTH, HEIGHT = 800, 600
HANDLE_PAD = 8        # the 7px handle plus its antialiasing
OUTSIDE = 6           # how far outside the box "not the ring" is sampled


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["test"])


@pytest.fixture(autouse=True)
def active_theme():
    """Every test starts on the shipped theme, whatever ran before it."""
    original = app_theme.active_name()
    yield
    app_theme.set_theme(original)


def _canvas() -> ContainerCanvas:
    canvas = ContainerCanvas((1920, 1080), show_readout=True)
    canvas.resize(WIDTH, HEIGHT)
    canvas.set_zoom(0.3)          # a fixed scale, so the rects are comparable
    canvas.show()
    return canvas


def _box(box_id="main", x=300, y=240, width=640, height=240, layer=0):
    return ContainerBox(id=box_id, label=box_id, x=x, y=y, width=width,
                        height=height, layer=layer, visible=True)


def _shot(canvas: ContainerCanvas):
    canvas.surface.repaint()
    return canvas.surface.grab().toImage()


def _accent() -> QColor:
    return QColor(app_theme.color("accent"))


def _distance(pixel: QColor, expected: QColor) -> int:
    return max(abs(pixel.red() - expected.red()),
               abs(pixel.green() - expected.green()),
               abs(pixel.blue() - expected.blue()))


def _handle_centres(rect) -> list[tuple[float, float]]:
    left, top = rect.left(), rect.top()
    right, bottom = rect.right(), rect.bottom()
    centre_x, centre_y = rect.center().x(), rect.center().y()
    return [(left, top), (centre_x, top), (right, top),
            (right, centre_y), (right, bottom), (centre_x, bottom),
            (left, bottom), (left, centre_y)]


def _clear_of_handles(rect, x, y) -> bool:
    return all(abs(x - hx) > HANDLE_PAD or abs(y - hy) > HANDLE_PAD
               for hx, hy in _handle_centres(rect))


def _edge_points(rect) -> list[tuple[int, int, int, int]]:
    """``(x, y, axis, direction)`` along the outline, handles excluded.

    ``axis``/``direction`` say which way "outside" is, so the same point can be
    checked for ring (inside the boundary) and for leak (outside it).
    """
    left, top = int(rect.left()), int(rect.top())
    right, bottom = int(rect.right()) - 1, int(rect.bottom()) - 1
    points = []
    for x in range(left, right + 1):
        for y, direction in ((top, -1), (bottom, 1)):
            if _clear_of_handles(rect, x, y):
                points.append((x, y, 1, direction))
    for y in range(top, bottom + 1):
        for x, direction in ((left, -1), (right, 1)):
            if _clear_of_handles(rect, x, y):
                points.append((x, y, 0, direction))
    return points


def _ring_band(image, x, y, axis, direction) -> list[QColor]:
    """The three pixels a 2px stroke can occupy, from the boundary inwards."""
    if axis == 1:                       # horizontal edge: vary y
        return [image.pixelColor(x, y + step * -direction) for step in range(3)]
    return [image.pixelColor(x + step * -direction, y) for step in range(3)]


def _rings(image, rect, expected: QColor, tolerance: int = 60) -> list:
    """Every outline point whose 3px band does *not* carry the accent."""
    misses = []
    for x, y, axis, direction in _edge_points(rect):
        band = _ring_band(image, x, y, axis, direction)
        if min(_distance(pixel, expected) for pixel in band) > tolerance:
            misses.append((x, y))
    return misses


def _leaks(image, rect, expected: QColor, tolerance: int = 120) -> list:
    """Outline points whose outside neighbour is accent: the ring left the box."""
    hits = []
    for x, y, axis, direction in _edge_points(rect):
        if axis == 1:
            pixel = image.pixelColor(x, y + direction * OUTSIDE)
        else:
            pixel = image.pixelColor(x + direction * OUTSIDE, y)
        if _distance(pixel, expected) <= tolerance:
            hits.append((x, y))
    return hits


def test_the_selected_box_is_outlined_on_its_exact_bounds(qapp):
    canvas = _canvas()
    box = _box()
    canvas.set_boxes([box], selected="main")
    image = _shot(canvas)
    rect = canvas.surface._box_rect(box)

    accent = _accent()
    misses = _rings(image, rect, accent)
    assert not misses, f"the ring is missing at {misses[:6]}"
    assert not _leaks(image, rect, accent), "the ring is painted outside the box"

    # Every side carries it all the way along, not only near the corners.
    for fraction in (0.2, 0.35, 0.65, 0.8):   # 0.5 is a handle
        x = int(rect.left() + rect.width() * fraction)
        y = int(rect.top() + rect.height() * fraction)
        for point in ((x, int(rect.top()), 1, -1), (x, int(rect.bottom()) - 1, 1, 1),
                      (int(rect.left()), y, 0, -1),
                      (int(rect.right()) - 1, y, 0, 1)):
            px, py, axis, direction = point
            band = _ring_band(image, px, py, axis, direction)
            assert min(_distance(p, accent) for p in band) <= 60, point


def test_the_fill_inside_the_ring_is_not_the_ring_colour(qapp):
    canvas = _canvas()
    box = _box()
    canvas.set_boxes([box], selected="main")
    image = _shot(canvas)
    rect = canvas.surface._box_rect(box)
    inside = image.pixelColor(int(rect.center().x()), int(rect.center().y()))
    assert _distance(inside, _accent()) > 120


def test_an_unselected_box_gets_no_ring(qapp):
    canvas = _canvas()
    idle = _box("idle", x=100, y=100, width=400, height=160, layer=0)
    chosen = _box("chosen", x=700, y=400, width=400, height=160, layer=1)
    canvas.set_boxes([idle, chosen], selected="chosen")
    image = _shot(canvas)

    idle_rect = canvas.surface._box_rect(idle)
    assert len(_rings(image, idle_rect, _accent())) == len(_edge_points(idle_rect))


def test_selecting_another_box_moves_the_ring(qapp):
    canvas = _canvas()
    first = _box("first", x=100, y=100, width=400, height=160, layer=0)
    second = _box("second", x=700, y=400, width=400, height=160, layer=1)
    canvas.set_boxes([first, second], selected="first")
    first_rect = canvas.surface._box_rect(first)
    assert not _rings(_shot(canvas), first_rect, _accent())

    canvas.set_selected("second")
    image = _shot(canvas)
    assert _rings(image, first_rect, _accent())
    assert not _rings(image, canvas.surface._box_rect(second), _accent())


def test_the_ring_follows_a_resize_and_a_move(qapp):
    canvas = _canvas()
    box = _box()
    canvas.set_boxes([box], selected="main")
    before = canvas.surface._box_rect(box)
    assert not _rings(_shot(canvas), before, _accent())

    # What a live width/height edit produces: new boxes, same selection.
    resized = _box(x=box.x, y=box.y, width=box.width + 200,
                   height=box.height + 80)
    canvas.set_boxes([resized], selected="main")
    image = _shot(canvas)
    wider = canvas.surface._box_rect(resized)
    assert wider.bottom() > before.bottom()
    assert not _rings(image, wider, _accent())
    # The old bottom edge is interior now, so it is fill, not ring.
    old_x = int(before.left() + before.width() * 0.3)
    assert _distance(image.pixelColor(old_x, int(before.bottom()) - 1),
                     _accent()) > 120

    # ...and a move: the ring leaves the old outline behind entirely.
    moved = _box(x=box.x + 160, y=box.y + 40, width=resized.width,
                 height=resized.height)
    canvas.set_boxes([moved], selected="main")
    image = _shot(canvas)
    assert not _rings(image, canvas.surface._box_rect(moved), _accent())
    assert _distance(image.pixelColor(old_x, int(wider.bottom()) - 1),
                     _accent()) > 120


def test_the_ring_uses_the_active_theme_accent_not_a_fixed_colour(qapp):
    original = app_theme.active_name()
    probe = dict(app_theme.THEMES[original])
    probe["accent"] = "#00ff88"
    app_theme.THEMES["ring_probe"] = probe
    try:
        app_theme.set_theme("ring_probe")
        canvas = _canvas()
        box = _box()
        canvas.set_boxes([box], selected="main")
        image = _shot(canvas)
        rect = canvas.surface._box_rect(box)

        assert not _rings(image, rect, QColor("#00ff88"))
        assert _rings(image, rect, QColor("#a855f7"))
    finally:
        app_theme.set_theme(original)
        app_theme.THEMES.pop("ring_probe", None)


def test_a_fill_box_is_ringed_on_the_canvas_edge(qapp):
    canvas = _canvas()
    box = ContainerBox(id="backdrop", label="Backdrop", fill=True)
    canvas.set_boxes([box], selected="backdrop")
    image = _shot(canvas)
    rect = canvas.surface._box_rect(box)
    assert not _rings(image, rect, _accent())


def test_a_document_edit_moves_the_ring_with_the_container(qapp):
    """The real path: a geometry edit on the shared document repaints the ring."""
    from ui.widgets.theme_designer.container_workspace import ContainerWorkspace
    from ui.widgets.theme_designer.document import ThemeDocument

    theme = {
        "canvas": {"width": 1920, "height": 1080},
        "containers": [{
            "id": "main", "label": "Main", "layer": 0,
            "position": {"mode": "canvas", "canvas": {
                "aligned": None, "anchor": "top_left",
                "x": 300, "y": 240, "width": 640, "height": 240}},
        }],
    }
    document = ThemeDocument(theme)
    workspace = ContainerWorkspace()
    workspace.resize(900, 640)
    workspace.bind_document(document, "main")
    workspace.show()
    qapp.processEvents()
    surface = workspace.canvas.surface
    assert surface.selected_id() == "main"

    # What dragging a width/height field writes to the document.
    document.set_container_rect("main", {"x": 300, "y": 240,
                                         "width": 900, "height": 340})
    qapp.processEvents()
    box = next(item for item in surface._boxes if item.id == "main")
    assert (box.width, box.height) == (900, 340)
    assert surface.selected_id() == "main"

    image = _shot(workspace.canvas)
    assert not _rings(image, surface._box_rect(box), _accent())
