# Section identity bug: Item 1 trace

Reproduced by driving real sends on a shown SlidesTab (120-slide
deck, 3 sections) with spies on `_show_slide`, `publish_live`,
broadcast, clear and grid `set_deck`, then feeding the captured
real payloads into the CDP renderer with `_playElementAnimation`
call logging.

## Python send side: (a) and (b) already identical

Within-section (live card 0->1), across-section (0->4), Next within,
Next across (3->4), Previous across (4->3), preview double-click
across, deferred section hop (0->4) and schedule click all produce
exactly one `publish_live` + one broadcast, same `deck_id`, no
clear, no cloak change, no grid rebuild. The only payload
differences are the body text (in `slots.custom`) and `ref`
("Hymn · Verse" vs "Hymn · Chorus"). Leads checked and cleared:
no per-section deck/source id (one deck_id everywhere), no empty
lazy-load payload, no live-queue rebuild on section moves.

## Renderer side: the diff

Captured payloads fed to the renderer (before fix):

- within-section: plan `None`, zero animation calls (silent swap)
- across-section: plan `transition_out+transition_in/overlap`

Cause, `display/display.js` `_payloadSources` (pre-fix line 5479):
change detection reads the body from `payload.text`, but slide
payloads carry no `text` field at all (body is `slots.custom`), so
`changed.text` is always false for slides. The only source that
changes within a deck is `reference`, taken verbatim from `ref` —
which embeds the section name ("Title · Section"). Within a
section nothing changes, so `changed.any` is false and the move is
rendered silently; crossing a section flips `reference`, so the
full Transition pair plays. Section identity thus decides the
animation through the ref string, exactly the reported symptom.

## Fix shape (Item 2)

`_payloadSources` reads slide bodies from `slots` (the same source
the renderer paints from) and treats the ref/section text as no
content source at all for slides: source identity for animation
decisions is the slots body plus the trigger decision's deck_id,
never section, ref or title. Verse payloads keep their existing
text/reference handling.
