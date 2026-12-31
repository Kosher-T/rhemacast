# Section headers + deck ToC: Item 0 findings

## Where section headers are built

`ui/panels/slide_grid_panel.py`, `SlideGridPanel.set_deck` plan
pass: consecutive same-section slides form a run; between runs it
emits `_add_section_break` (6px spacer + 2px rule) and then
`_add_section_header` (a QLabel `SECTION · count`, blue, bold, with
a 3px left accent bar). This panel backs both queues in the Slides
tab (PREVIEW and LIVE grids). No other queue builds section
headers; the Lite Designer slide cards carry per-card section
textboxes (editor fields, not headers).

## Live queue card clicks, exactly

Cards are `SlideCard` (QFrame). Click-versus-double-click handling
already exists and is reused, not duplicated (addendum): there is
no disambiguation delay. `mousePressEvent` emits `clicked` at once
and accepts the event (so the base double-click re-press cannot
emit a phantom second click); `mouseDoubleClickEvent` separately
emits `double_clicked`. The grid's `_on_card_clicked` selects the
card (highlight + scroll into view, completing any unfinished lazy
build through that index) and emits `slide_clicked`; a following
double-click only adds the double-click action.

Slides tab wiring:

- Live card single click: `_on_live_slide_clicked(index)` ->
  `_show_slide(deck, index, live=True)` on the frozen live
  snapshot. Pushes the slide to live/preview/broadcast. It does
  NOT decloak and does not refresh the snapshot. Action tier: the
  everyday navigation tier (A1: outside the decloak privileges; it
  neither decloaks nor touches the In/Out button).
- Live card double click: `_on_live_slide_double_clicked` ->
  `_show_slide(..., live=True, uncloak=self._may_decloak("live_item"))`.
  `DECLOAK_GESTURES = {"live_item"}` for this tab, so this is the
  one decloak-allowed gesture tier: same push, plus uncloak.
- Preview card single click pushes to preview only; its double
  click pushes live with decloak refused for `preview_item`.

## Double Click hotkey (F1)

`MainWindow._hotkey_double_click` (default F1, rebindable in
Settings): finds the widget at the cursor (`QApplication.widgetAt`),
moves focus to its nearest focusable ancestor, then synthesizes
press/release/double-press/release on that widget. On a live card
that is exactly the card double-click above (decloak tier). So a
ToC click behaves like a card single click for the hotkey only if
afterwards focus/highlight sit on the card and the cursor-driven
double click reaches the card; the ToC click path therefore runs
the card's own single-click handler and puts focus on the card.

## Lazy queue loading

Both grids are `SlideGridPanel`. `set_deck` plans all rows
(headers included) immediately, builds the first screenful
(synchronous, 5 ms budget), then chains idle slices
(`QTimer.singleShot(0)`, 5 ms each) in queue order; a generation
counter cancels stale chains when a newer deck arrives.
`set_selected_index` completes the build through the target index
synchronously (`_build_through`), so a not-yet-built card can be
selected and scrolled into view on demand. The live grid's deck is
the frozen snapshot copy (`_live_deck()`), never the draft.

## ToC placement

`DeckListPanel` (Slides tab left column) already has a two-tab
text-tab row, Decks | Outputs, over a QStackedWidget; ToC becomes
the third tab beside them. The panel has no live-deck reference
today: the Slides tab pushes the live deck to it when the live
queue changes (same moments `_sync_grid` rebuilds the live grid),
and clears it when no live deck exists. Rows are built with the
same idle-slice pattern and generation cancellation as the grids.
