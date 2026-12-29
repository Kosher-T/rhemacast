# Typewriter: payload API audit (Item 0)

Measured on this branch before any fade-reveal change, with the CDP
harness (both renderer copies share this code; probe ran on
display/display.js). Payload APIs are the content types in
core/content_types.py; "works" means a typewriter slot on the
container's text block actually splits and reveals that container's
text when the payload arrives.

| API (container type) | Payload field | Entry | Transition in | Before |
|---|---|---|---|---|
| verse | text | yes (41 letter spans for the probe verse, cursor shown) | yes (25 spans on the second scripture payload) | works |
| reference | reference | yes (10 spans) | via same path as verse (element relevance is per element, not per type) | works |
| translation | translation | yes (3 spans) | same path | works |
| custom | slots.custom | yes (24 spans) | same path | works |
| deck_title | deck_title | yes (13 spans) | same path | works |
| none | (box only, no field) | no text element exists | n/a | correctly nothing to reveal |

Roles and scopes, before:

- Role is "in" only: Entry and Transition in play; Transition out and
  Exit never play a reveal (the renderer refuses reveal in the out
  role, and the role table refuses it in the UI).
- Element is text only: a border slot cannot carry a typewriter.
- Scope is container only: slide-wide themes never reach the reveal
  player.
- The cursor renders on every API above (one per container), because
  the built-in definition defaults cursor.enabled on.

Layout defect behind the clipped screenshot: the current player
splits the text node into one inline span per grapheme after
autosize and tie solving have already run on the unsplit text. Inline
letter spans give the line breaker a soft break opportunity between
letters, so a word can wrap mid-word, the text takes more lines than
the measured layout allowed, and the overflow clips top and bottom
in the fixed-height box. It also means lines can move while the
reveal runs (jitter). Item 1 fixes this by keeping every word inside
one unbreakable unit, so the split layout is the unsplit layout, and
the reveal only changes opacity.

After (Items 1-3): same API table, same roles and scopes; the cursor
is gone everywhere and the reveal is a per-unit fade. Verification is
tests/test_typewriter_fade.py (all five text APIs, Entry and
Transition in, layout identity, no word broken across lines).
