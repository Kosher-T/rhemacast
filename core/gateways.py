"""Item-type gateways: one place that decides where an item is sent.

A verse goes through the scripture gateway (outputs 1-3); a slide goes
through the deck gateway (outputs 4-6). The tab, queue, list or button an
item was published from never selects the gateway.

An item with an explicit unknown type is refused with a logged error. A
legacy schedule item saved before item types were stored has no item_type;
its shape identifies it and ScheduleModel stamps the type on add/load.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

ITEM_TYPES = ("verse", "slide")
ITEM_GATEWAY = {"verse": "SCRIPTURE", "slide": "SLIDES"}
GATEWAY_ITEM = {"SCRIPTURE": "verse", "SLIDES": "slide"}
CONTENT_AWARE_SETTING_KEY = "display.content_aware_transition"


def content_aware_transition_enabled() -> bool:
    """Whether the General content-aware transition toggle is on."""
    try:
        from core.database import get_setting
        raw = get_setting(CONTENT_AWARE_SETTING_KEY, "0")
    except Exception:
        return False
    return str(raw or "") == "1"

_SCRIPTURE_MARKERS = (
    "book", "chapter", "verse", "verse_num", "translation", "version",
)


def _infer_from_mapping(data) -> str | None:
    """Type inferred from an item's shape (legacy items without item_type)."""
    if not isinstance(data, dict):
        return None
    if data.get("slides") is not None or data.get("deck_id") is not None:
        return "slide"
    if any(key in data for key in _SCRIPTURE_MARKERS) or "text" in data:
        return "verse"
    return None


def _infer_from_payload(payload) -> str | None:
    if not isinstance(payload, dict):
        return None
    content = payload.get("content")
    kind = payload.get("kind")
    if content == "slide" or kind == "freeform":
        return "slide"
    if content == "verse" or kind == "scripture":
        return "verse"
    return None


def resolve_item_type(data=None, payload=None) -> str | None:
    """Return 'verse' or 'slide', or None when the type is unknown.

    An explicit item_type must be a known type: anything else is refused,
    even when a payload is also present. Missing item_type is tolerated only
    for legacy-shaped items (or a payload that itself carries the type).
    """
    if isinstance(data, dict):
        explicit = data.get("item_type")
        if explicit is not None:
            if explicit in ITEM_TYPES:
                return explicit
            logger.error(
                "Unknown display item type %r; refusing to route to a gateway",
                explicit)
            return None
        inferred = _infer_from_mapping(data)
        if inferred in ITEM_TYPES:
            return inferred
    inferred = _infer_from_payload(payload)
    if inferred in ITEM_TYPES:
        return inferred
    logger.error(
        "Unknown display item type; refusing to route to a gateway (item=%r)",
        data if data is not None else payload)
    return None


def gateway_for_item(data=None, payload=None) -> str | None:
    """Gateway key ('SCRIPTURE' or 'SLIDES') for an item, or None if refused."""
    item_type = resolve_item_type(data, payload)
    if item_type is None:
        return None
    return ITEM_GATEWAY[item_type]


def stamp_item_type(item: dict) -> dict:
    """Stamp a legacy schedule item's missing type from its shape.

    Explicit types (including unknown ones) are left untouched so the
    gateway resolution can refuse them with a logged error.
    """
    if not isinstance(item, dict):
        return item
    if item.get("item_type") is not None:
        return item
    inferred = _infer_from_mapping(item)
    if inferred in ITEM_TYPES:
        item["item_type"] = inferred
    return item


def gateway_output_theme(gateway: str, output_id: str,
                         preferred: dict | None = None) -> str:
    """Theme name for one gateway output.

    The stored output setting is the canonical source (theme panels persist
    there). ``preferred`` is the owning tab's in-memory map, used as a
    fallback for tests or before a setting exists.
    """
    prefix = ("display.output" if gateway == "SCRIPTURE"
              else "display.slides_output")
    try:
        from core.database import get_setting
        stored = get_setting(f"{prefix}_{output_id}_theme", None)
    except Exception:
        stored = None
    if stored:
        return str(stored)
    if preferred and preferred.get(output_id):
        return str(preferred[output_id])
    return "template"


def resolve_gateway_theme(gateway: str, output_id: str,
                          preferred: dict | None = None) -> tuple[str, dict]:
    """Resolve one gateway output's theme with the gateway's own kind."""
    from core.theme_loader import resolve_theme, SCRIPTURE, FREEFORM
    name = gateway_output_theme(gateway, output_id, preferred)
    kind = FREEFORM if gateway == "SLIDES" else SCRIPTURE
    return resolve_theme(name, fallback="template", kind=kind)


def _target_slot_key(container: dict) -> str:
    return str(container.get("slot") or "custom").strip() or "custom"


def _match_target_container(name: str, containers: list) -> dict | None:
    """SYNTAX16: a tag name matches a theme container by label, then
    id, then slot, ignoring case and outer spaces."""
    wanted = str(name or "").strip().lower()
    if not wanted:
        return None
    for key in ("label", "id", "slot"):
        for container in containers:
            if isinstance(container, dict) and \
                    str(container.get(key) or "").strip().lower() == wanted:
                return container
    return None


def resolve_slide_targets(text: str, targets: dict,
                          theme_data: dict | None) -> tuple[dict, list]:
    """Route tagged slide text for one output theme (SYNTAX16 Item 2).

    Only Custom containers receive text, under their slot key. A
    missing name or a non-Custom container hides its text and is
    listed in the warnings; text is never moved to another
    container. Every other Custom slot is explicitly emptied so the
    renderer's default-slot fallback cannot leak text into it.
    """
    containers = [c for c in ((theme_data or {}).get("containers") or [])
                  if isinstance(c, dict)]
    slots: dict[str, str] = {"custom": text or ""}
    warnings: list[str] = []
    for name, target_text in (targets or {}).items():
        container = _match_target_container(name, containers)
        if container is not None and container.get("type") == "custom":
            slots[_target_slot_key(container)] = target_text or ""
        else:
            warnings.append(str(name))
    for container in containers:
        if container.get("type") == "custom":
            slots.setdefault(_target_slot_key(container), "")
    return slots, warnings


def unresolved_target_names(slides: list, theme_data: dict | None) -> list:
    """Tag names in a deck that this theme cannot show (import warnings)."""
    containers = [c for c in ((theme_data or {}).get("containers") or [])
                  if isinstance(c, dict)]
    names: list[str] = []
    seen: set[str] = set()
    for slide in slides or []:
        for name in ((slide or {}).get("targets") or {}):
            key = str(name).strip().lower()
            if not key or key in seen:
                continue
            seen.add(key)
            container = _match_target_container(name, containers)
            if container is None or container.get("type") != "custom":
                names.append(str(name))
    return names


def build_display_payload(*, text: str, ref: str, version: str = "",
                          book: str = "", chapter: str = "", verse: str = "",
                          content: str = "verse",
                          slide_format: dict | None = None,
                          deck_id: int | None = None,
                          deck_title: str | None = None,
                          theme_name: str = "template",
                          theme_data: dict | None = None,
                          targets: dict | None = None) -> dict:
    """The one display payload shape for both item types.

    Both tabs call this, so the same item published from either tab has
    the same payload fields for the same gateway output and theme.
    """
    from core import content_types
    from core.bible_service import get_display_name
    is_slide = content == "slide"
    reference = (ref if is_slide or not (book and chapter and verse)
                 else f"{book} {chapter}:{verse}")
    target_warnings: list[str] = []
    if is_slide and targets is not None:
        slots, target_warnings = resolve_slide_targets(
            text, targets, theme_data)
    else:
        slots = {"custom": text} if is_slide else {}
    parts = {
        "text": text,
        "reference": reference,
        "translation": get_display_name(version) if version else "",
        "slots": slots,
        "deck_title": ((ref if deck_title is None else deck_title)
                       if is_slide else ""),
    }
    payload = {
        "action": "display",
        "ref": ref,
        "content": content,
        "kind": ("scripture" if content == "verse"
                 else "freeform" if is_slide else "other"),
        "content_aware_transition": content_aware_transition_enabled(),
        "theme": theme_name,
        "theme_data": theme_data if theme_data is not None else {},
        "content_types": content_types.renderer_registry(),
        **content_types.content_fields(
            content_types.DECKS if is_slide else content_types.SCRIPTURE,
            parts),
    }
    if targets is not None:
        payload["targets"] = targets
    if target_warnings:
        payload["target_warnings"] = target_warnings
    if not is_slide:
        payload.update({"book": book, "chapter": str(chapter),
                        "verse": str(verse)})
    if slide_format is not None:
        payload["slide_format"] = slide_format
    if deck_id is not None:
        payload["deck_id"] = deck_id
    return payload


def retheme_payload(payload: dict, data: dict | None, item_type: str,
                    theme_name: str, theme_data: dict) -> dict:
    """Rebuild a display payload for one output with its gateway theme."""
    payload = payload if isinstance(payload, dict) else {}
    data = data if isinstance(data, dict) else {}
    if item_type == "slide":
        slots = payload.get("slots") or {}
        text = slots.get("custom")
        if text is None:
            text = data.get("text", "")
        ref = payload.get("ref") or data.get("ref") or ""
        deck_title = payload.get("deck_title")
        if deck_title is None:
            deck_title = data.get("deck_title") or ""
        from core.theme_loader import slide_title_visible
        if not slide_title_visible(theme_data):
            ref = ""
            deck_title = ""
        slide_format = payload.get("slide_format")
        if slide_format is None:
            slide_format = data.get("slide_format", data.get("format"))
        deck_id = payload.get("deck_id")
        if deck_id is None:
            deck_id = data.get("deck_id")
        return build_display_payload(
            text=text, ref=ref, version="", content="slide",
            slide_format=slide_format, deck_id=deck_id,
            deck_title=deck_title, theme_name=theme_name,
            theme_data=theme_data, targets=payload.get("targets"),
        )

    text = payload.get("text")
    if text is None:
        text = data.get("text", "")
    ref = payload.get("ref") or data.get("ref", "")
    book = payload.get("book") or data.get("book", "") or ""
    chapter = payload.get("chapter")
    if chapter in (None, ""):
        chapter = data.get("chapter", "") or ""
    verse = payload.get("verse")
    if verse in (None, ""):
        verse = data.get("verse_num") or data.get("verse") or ""
    version = payload.get("translation")
    if not version:
        version = data.get("version") or data.get("translation") or ""
    return build_display_payload(
        text=text, ref=ref, version=version, book=book, chapter=chapter,
        verse=verse, content="verse",
        slide_format=payload.get("slide_format"),
        deck_id=payload.get("deck_id"),
        theme_name=theme_name, theme_data=theme_data,
    )


def scripture_parts_from_item(item: dict) -> dict:
    """Normalized scripture fields from a schedule/display item.

    Prefers stored book/chapter/verse fields and parses a legacy reference
    only when a part is missing. Both tabs use the same extraction so the
    same item builds the same payload from either one.
    """
    item = item if isinstance(item, dict) else {}
    ref = str(item.get("ref", "") or "")
    book = str(item.get("book", "") or "")
    chapter = str(item.get("chapter", "") or "")
    verse = str(item.get("verse_num") or item.get("verse") or "")
    version = str(item.get("version") or item.get("translation") or "")

    if not (book and chapter and verse):
        reference = ref.split("] ", 1)[1] if "] " in ref else ref
        parts = reference.rsplit(":", 1)
        book_chapter = parts[0] if len(parts) == 2 else reference
        parsed_verse = parts[1] if len(parts) == 2 else ""
        parsed_book = (book_chapter.rsplit(" ", 1)[0]
                       if " " in book_chapter else book_chapter)
        parsed_chapter = (book_chapter.rsplit(" ", 1)[1]
                          if " " in book_chapter else "")
        book = book or parsed_book
        chapter = chapter or parsed_chapter
        verse = verse or parsed_verse

    return {
        "ref": ref,
        "book": book,
        "chapter": chapter,
        "verse": verse,
        "verse_num": verse,
        "version": version,
        "translation": version,
    }


def gateway_outputs(gateway: str) -> tuple:
    """Active outputs for one gateway."""
    from core.outputs import active_outputs
    return active_outputs(gateway)
