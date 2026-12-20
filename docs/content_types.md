# Adding a content type

A container's content type is defined once, in `core/content_types.py`. The
schema validator, the Theme Designer pills, payload production, the renderer
lookup, theme eligibility and the built-in fallback themes all read that one
registry, so a new type is one entry and (if it needs new content) one payload
value.

## Steps

1. **Add the entry** to `_BUILTIN` in `core/content_types.py`:

   ```python
   ContentType("chorus", "Chorus", (DECKS,), "chorus_text",
               sample="Worthy is the Lamb")
   ```

   - `id`: the value stored in `containers[].type`. Never rename it.
   - `label`: the Theme Designer pill text.
   - `sources`: which payload sources provide it (`SCRIPTURE`, `DECKS`).
     A tab lists a theme when the theme has a container for one of the
     tab's types, so this also decides eligibility.
   - `field`: the payload field the renderer reads (`None` for a box-only
     type).
   - `sample`: what the Theme Designer preview shows for it.
   - `element`, `verse_numbers`, `slot`: renderer behavior specific to
     this type. Everything else about rendering is shared.

2. **Supply the value from a payload producer** (only if the value is new).
   A producer fills a `parts` dict and calls
   `content_types.content_fields(source, parts)`. For the Decks source that
   is `ui/tabs/slides_tab.py` (`_build_payload`); for Scripture it is
   `ui/tabs/presentation_tab.py`. The registry picks which types a source
   writes, so a new type for an existing source only needs its value added
   to `parts`:

   ```python
   parts = {..., "chorus_text": slide.get("chorus", "")}
   ```

3. **If the type comes from a new source**, add the source constant in
   `core/content_types.py` and map the tab kind in
   `core/theme_classify._KIND_SOURCE`.

4. **Nothing else.** Do not add it to:
   - `core/theme_schema.py`: `CONTENT_TYPES` is `content_types.ids()` and the
     validator asks the registry live.
   - the renderer (`display/display.js` and `ui/widgets/display_view.py`):
     every payload carries `content_types` and the renderer looks the type
     up there.
   - `ui/widgets/theme_designer/property_editor.py`: the pills and the
     type-specific rows read the registry.
   - `ui/widgets/theme_preview.py`: the designer sample is built from the
     registry.
   - the built-in fallback themes: their containers are generated from the
     registry.
   - `core/theme_classify.py`: eligibility comes from `sources`.

5. **Test it** the way `tests/test_content_type_registry.py` does: register a
   throwaway type inside the test, check the designer pill, the payload
   routing and both renderers, then unregister it in `finally`.

## Rules

- A container only ever shows content for its own type. Never fall back to
  another type's payload field to fill a gap; a blank container is correct.
- Unknown ids degrade to `none` (an intentional box), never to another type.
- The renderer must not name a type. If you need a behavior switch, add a
  flag to the registry entry and read it in the renderer.
