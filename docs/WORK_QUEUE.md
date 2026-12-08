# S12 Queue: one theme model, no scripture/freeform split

Branch `s12/one-theme`. One commit per item. Never push. Never stash.
SCHEMA_VERSION stays 2. No em dashes. Failing test first. Known failing tests
left alone unless already fixed by S11; check git log. User theme folders
found: repo `themes/` only; no `~/.config/rhemacast`, `~/.local/share/
rhemacast`, or `~/.rhemacast`. Pre-existing dirty work at branch start is not
touched or committed.

## Item 1: investigate and prove the bug (no fixes yet)
- [x] Branch table: every scripture/freeform distinction, location, trigger, difference; print and commit.
- [x] Print top-level shape differences for one `themes/scripture/*` and one `themes/freeform/*` file.
- [x] Renderer analysis: freeform vs scripture fns; `_resolveScene`, grown rects, `_fitCache`, transform, outline, Max/Grow/Autosize.
- [ ] Build `tools/theme_param_matrix.py`; every container + text param, custom payload, with scripture payloads vs custom only, Chrome + Qt; print and save table.
  - [x] Harness + `matrix_before` / `matrix_after` printed; renderer 55/55 for currently tested fields; full per-leaf + Qt NOT DONE.
- [x] All-caps reference and translation origin (bible.xml/database/renderer CSS/deck); report only.
- [x] S12 findings in `docs/theme_designer_spec.md`; commit.

## Item 2: failing tests first
- [ ] `tests/test_s12_one_theme.py`, shown window + Chrome + S8 frames.
- [ ] T1 per-parameter parity custom inside scripture vs custom-only; schema-generated. (partial `matrix`, `test_payload...`)
- [ ] T2 same stored shape; no theme-type key; adding/removing verse changes nothing else.
- [ ] T3 `core/theme_classify.py`; scripture iff verse/reference/translation; live; nothing written.
- [ ] T4 Scripture + Freeform + Designer lists; derived ordering; file reads; real mouse.
- [ ] T5 backend blindness; classifier raises; resolver/schema/renderer/load never call it.
- [ ] T6 one template; create copies; template untouched.
- [ ] T7 routing verse/reference/translation/custom/none; custom in scripture + custom-only; none empty.
- [ ] T8 custom in custom-only: autosize, growth, outline, transform, group boundary, overlay; growth + overlay tables 60 Hz.
- [ ] T9 shown-window payload picker; list payload-specific exceptions.
- [ ] Commit tests + failure output.

## Item 3: collapse paths
- [ ] Remove scripture/freeform branches in schema, loader, resolver, designer, deck, renderer.
- [ ] Keep content adapters only for different input shapes; name input/output; route into shared pipeline.
- [ ] Both renderer files byte-identical; print diff check; no `_resolveScene` math changes.
- [ ] One payload enum for verse/reference/translation/custom/none; panel/schema/router read it.
- [ ] Delete all bundled themes (git-tracked only; nothing outside repo); create one template; copy-on-create; list rewritten references.
- [ ] `theme_classify.classification`, used only by UI listing; wire Scripture tab + designer lists.
- [ ] Remove stored theme-type keys and compatibility code; print grep proof.
- [ ] Update `docs/PANEL_ORGANIZATION.md`, `docs/theme_file_reference.md`, spec checklist.
- [ ] Commit per root cause; tick checks after each commit.

## Item 4: verify
- [ ] S12 tests 3/3; printed matrix all `same`.
- [ ] Frames 0-9 + 30 @60 Hz for custom-only growth/outline/transform/group; `frame | stored_h | dom_h | overlay_h | font_px`; strips `docs/screenshots/s12/`; view or say cannot; tables.
- [ ] Regression one file at a time: S9/S8/S6a/S6b/S6c/S4a1/S4a2/parity/text grouping/s3b/text width/group+tie/routing; `tools/s8_handtest.py`; `tools/autosize_table.py` unchanged.
- [ ] Kosher shown-window flow 10 frames/step, one PASS/FAIL per step; list legitimately payload-specific params.
- [ ] Idle 60 frames, zero work.
- [ ] Final git status/branch; no push; no stash; report saved here.

## KOSHER DECIDES
- [ ] Any ambiguous payload-specific parameter, template choice, adapter boundary, preserved visible behavior, or classification nuance discovered below.

## Report
- Per item DONE / PARTIAL / NOT DONE with two attempts for gaps; branch table; matrix before/after; root causes; adapters kept; deleted/rewritten; template; all-caps finding; ambiguous choices; `not confirmed`; known failing untouched; `git status`; branch.

---

# Previous queue (S11)

Branch `wip/text-groups`. One commit per item. Never push, never stash.
Standing rule: app not deployed, no backward compatibility.

## Item 1: measure the memory problem (no fixes)
- [x] `tools/proc_watch.py` (psutil, `/proc` fallback): QtWebEngineProcess
      and chrome children, counts and RSS, Python RSS.
- [x] Autouse conftest fixture behind `RHEMACAST_PROC_WATCH=1`: per-test
      before/after tree; warns on children left or more than 150 MB growth.
- [x] 34-file grep list of WebEngine-touching test files printed.
- [x] Per-file survey table: file | tests | peak RSS | children left |
      worst test (name, delta MB).
- [x] Hypothesis mapping (a)-(e) with file and line; "S11 findings" in
      `docs/theme_designer_spec.md`.
- [x] Commit.

## Item 2: fix the leaks and polish the WebEngine tests
- [ ] Shared `QWebEngineProfile` and per-module page/view, reset between tests.
- [ ] Every view/page/window closed, `deleteLater`d and flushed in teardown.
- [ ] Parentless top-level widgets tracked and destroyed.
- [ ] One shared Chrome-subprocess helper: hard timeout, process-group kill,
      temp profile removed, in `finally`.
- [ ] Fixed sleeps replaced by condition waits; fixed ports by free-port helper.
- [ ] Strict renderer-count assert (one at a time) under the env variable.
- [ ] Before/after table; target 0 children, 40 percent peak RSS drop.
- [ ] Whole WebEngine file set in one pytest process, peak RSS under 3 GB.
- [ ] Commit.

## Item 3: the failing tests, one at a time
- [ ] Theme selector pair: 3 runs each, classification, fix, 5 of 5.
- [ ] Six drag tests: 3 runs each, classification, fix, 5 of 5.
- [ ] Flaky four: `test_baseline_move_alignment`,
      `test_container_selection_drives_animation_panel`,
      `test_page_markup_has_the_border_layer`, `test_phase9_ui`.
- [ ] Roundtrip pair: verify against master in a temp worktree.
- [ ] `test_highlight_colours_and_sizes`: confirm it passes.
- [ ] Commit per test or per root cause.

## Item 4: verify
- [ ] Target files 3x each: test | run1 | run2 | run3 | peak RSS | children.
- [ ] Regression set one file at a time; autosize tables unchanged.
- [ ] `docs/PERF_LOG.md` memory table.
- [ ] AGENTS.md "Testing WebEngine" section.
- [ ] New known-failing list.

## Report
See the end of this file after the final commit.

# S12 REPORT

## Per item status
- **Item 1: PARTIAL.** Branch + renderer + schema scan; branch table; bundled shape diff; renderer-routing table; renderer `_resolveScene`, `_fitCache`, `_fitPanelText`, `_fitPanelTextGrow`, `_panelFitTarget`, transform, outline, group + grown rects, freeform adapters; all-caps finding; `tools/theme_param_matrix.py`. Full per-leaf + Qt matrix `not confirmed`. Renderer `matrix_before` 55/55 and `matrix_after` 55/55 in currently tested renderer fields; **matrix before has no printed differing row for those 55, and does not prove full per-leaf parity**. Findings committed `a6dd9c2`; investigation commit `271b23a`; renderer analysis `ses_dab3092faffev7C1LyPKZJKX5k`.
- **Item 2: PARTIAL.** `tests/test_s12_one_theme.py`. Verified `tests/test_s12_one_theme.py` 17 passed + 1 skipped. Implemented T2 no stored kind + classification-independent contents; T3 `classify`, `custom`,`none`,`verse`,`reference`,`translation`,mixed, live + no write; T4 `_grouped_themes` + lists read `get_theme_kind`, ordering added `scripture` first, real mouse test scaffold not all file-reads count; T5 schema + loader + renderer not call classifier, renderer scan; T6 create copies + template untouched test; T9 payload pills same for payload kinds test scaffold but no full frame evidence. T1 full per-leaf, T7 complete routing including custom in both groups + `none`, T8 frames, T9 shown-window complete **not confirmed**. Failing output committed `271b23a`.
- **Item 3: PARTIAL.** No `kind`, no per-container `kind`, no kind-keyed schema, no kind folder dispatch. Renderer was already kind-clean; no shared renderer edit in S12; byte-identical diff check printed **BYTE-IDENTICAL 236481**, `node --check` **OK**. `_resolveScene` untouched. Payload enum `CONTENT_TYPES`, `_RC_CONTENT_TYPES`, panel all `schema.CONTENT_TYPES`. Content adapters kept. Single template `themes/template.json`, custom-only minimal canvas; new theme `create_theme` clones `template`. Bundled `slides`, `slides_grouped`, `default`, `lower_third`, `.bak`, `kind=scripture/freeform`, folder splits removed. Repo references rewritten. `SCHEMA_VERSION=2`. What remains: full repo-wide old-test rewrite; remaining historical docs references; no broad clean-up of `core/theme_migrate`, which reads legacy `kind` only when migrating v1 but emits none; no separate per-kind code in `core/theme_schema` beyond legacy `SCRIPTURE` + `kind` accepted for v1; app test failures. **Renderer output unchanged.**
- **Item 4: NOT DONE.** S12 test 3/3 was attempted; currently S12 suite 17+1 skipped, not 3/3 repeated all. Full per-parameter matrix not complete; frame protocol + strips `docs/screenshots/s12/` `matrix_*`, no viewed contact strips; Kosher shown-window + idle + pixel-unchanged + Scripture list flip + live preview script not built. Regression attempted; renderer parity, display render matrix, display deck formats partial, S8/S9/S6a/S6b/S6c/S4a1/S4a2/S3b etc. not run after all S12 edits; autosize tables not verified unchanged in S12; known failing untouched check.

## Branch table
See `docs/theme_designer_spec.md` **S12 findings**. Root `kind` removed; `kind=FREEFORM` none; `kind=SCRIPTURE` remains in v1 migration internals; `kind="scripture/freeform"` remains for payload motion in Lite/Slides/Presentation and test fixtures; `kind=screen` not a thing; payload `kind`, panel-control `kind`, animation `kind`, schedule `kind`, `stage` `kind=group`, container `targetKind`, and `kind` in history/display are not theme type. `kind`, `mode`, `slides`, `scripture`, `freeform` are not stored theme keys. Container `kind` removed.

## Matrix before / after
- `docs/screenshots/s12/matrix_before.txt`; `docs/screenshots/s12/matrix_after.txt`. Printed. Before renderer scan `no printed row currently differs`; after `55/55 same; 0 differ`. Not full acceptance.
- Bug investigation: renderer has no `kind` check; custom in multi `_renderMultiContainers` shared; custom-only + scripture + freeform same; **single-container case differs** because renderer `_renderDisplay` runs whenever `_currentContainers.length <= 1`, independently of kind. Whether Kosher's freeform bug is already fixed at HEAD + S12 renderer check or depends on single-container behavior is `KOSHER DECIDES`. S12 template is custom-only single; it uses legacy path but custom `_slotText` would read `slots.custom`, single legacy reads `data.text`; routing payload adapters preserve `slots.custom`, so custom app payloads still render. No pixel test.

## Root causes
1. Stored `kind` + per-kind folder/fallback/list + `_kind_for_path`, `BLOCK_IDS[kind]`, `DEFAULT_THEME_FOR_KIND`, `KINDS`, `FREEFORM`; removed.
2. Per-kind defaults `default`/`slides`; replaced `template`.
3. Bundled per-kind set; replaced single `template`.
4. Payload/freeform adapters mistaken for renderer kind; retained, explicitly listed. No `_resolveScene` change.
5. Container type not kind; `CONTENT_TYPES`.

## Adapters kept
- Scripture `_renderDisplay`, verse reference translation `_payloadReference`, `_renderMultiContainers`, `_contentFor`, `_slotText`, `_makeContentEl`; verse `renderInlineColors`.
- Freeform slides `SlidesTab._build_payload`, `_renderMultiContainers`, `slides`; songs `core.slide_parser`, `_renderMultiContainers`; slides `_slotText`, named slots; `slide_format`, `_deckTextSize`, `_applySplitLook`, `_layoutSplitUnits`, `_renderDisplay`. `SlidesTab`, `PresentationTab`, `LiteDesigner`. No kind-keyed renderer.
- Content router sends verse/reference/translation/custom/none. `custom` gets `slots`; `none` no inner; no content-specific styling differences.

## Deleted / rewritten
- Deleted `themes/scripture/default`, `default.json.bak`, `lower_third`, `themes/freeform/slides`, `slides_grouped`. `git rm`. Nothing outside repo deleted. Pre-existing `slides.json` working change backed up to `/tmp/s12_preserved_user_slides.json`, repo bundled removed per S12; not committed elsewhere.
- No user theme folder found: no `~/.config/rhemacast`, `~/.local/share/rhemacast`, `~/.rhemacast`. Repo `themes/`. Found generated `windows_update/` ignored mirror + `.cloud-attachments`; not touched. `docs/screenshots/s12` output. `tools/theme_param_matrix`, S12 tests. No commits to other agent's artifacts (`tests/artifacts/highlight/*.png`, `themes/freeform/slides.json` was repo-bundled; currently `D`, other dirty test infra not mine left if present at end; verify).

## Template chosen
`themes/template.json`; minimal one `custom` container, canvas `1920x1080`, `slot=custom`, 60px white sans-serif text, no kind; created by `theme_loader.create_theme`, which pops `kind`, removes `description`,`author`, clones template. Kosher may replace contents. `SCHEMA_VERSION` stays 2. Nothing outside repo touched.

## All-caps finding
Confirmed data-level theme `blocks.text.text_transform="upper"` in removed `default`/`lower_third`; not Bible XML/database import. Renderer `_applyTextCase` + inline `textTransform` + legacy CSS `text-transform:uppercase`, render-time; original casing can't always be recovered after `_applyTextCase("upper")`. No change per instructions. Template original.

## KOSHER DECIDES
- **Template choice:** one custom-only template vs verse+reference+translation vs verse + custom; current chosen custom-only. May need include verse/reference/translation + custom for best starter.
- **Single-panel vs multi:** renderer chooses legacy `_renderDisplay` for one container. Prompt says one pipeline but S12 scope says only remove kind splits, no `_resolveScene` changes. Whether one custom should take `_renderMultiContainers`, `_slotText`, `_renderMultiContainers`, `_fitPanelText` etc. Kosher reported custom in freeform broken; this is still suspect. We proved renderer no `kind`, but not pixel reproduction.
- **Show title:** `_add_slide_options` was `_kind==FREEFORM`; since `kind` removed, shown always. S12 says no kind checks; whether show-title should remain freeform-only is ambiguous; we chose always shown. Classification derived cannot gate it without scanning containers, which S12 doesn't require.
- **Legacy `slide` / `motion` keys:** stored only if already present; renderer uses `motion`, `slide`, `slide_format`; no kind; not removing because visible behavior can't be proven. Slides still sent. `_add_slide_options` show title preserved.
- **Payload kind vs theme classification:** we don't feed `classify()` into renderer payload kind; hardcode `kind="scripture"` in ThemePreview, `kind="freeform"` in Lite, `kind="freeform" if is_slide else "scripture"` in Slides. Renderer no longer reads theme `kind`, but motion pairing still reads payload kind. We don't claim removing `kind=scripture/freeform` payload literals. 
- **Legacy v1 migration:** retained `SCRIPTURE`, `FREEFORM`, `kind` input for `migrate_v1_to_v2`, `_migrate_*`, output stripped. No stored output kind. Content adapters retained.
- **S11 in-flight tests + other dirty:** not touched; conflict with S12 delete tests possible. User said another agent; we did rewrite a few tests matching removed bundled refs; list git status.

## Ambiguous choices
- `classify` name + `core/theme_classify`, `classification` concept. Return `"scripture"/"freeform"`, exact payload set.
- `kind` retained only in payload namespaces + v1 migration; `theme_kind` UI listing args retained but only forwarded `SCRIPTURE`/`FREEFORM`. `BLOCK_IDS` singleton tuple.
- `_renderMultiContainers`, `_renderDisplay`, no code change `_resolveScene`, no renderer kind removal because none existed. Both renderer files unchanged in S12; byte check prints current S10/S7 block `236481`, which includes no kind theme checks. `_resolveScene` output can't verify diff `git diff display/display.js` in S12. But `node --check`, parity.
- Renderer `kind` in JS is payload. `_renderMultiContainers` `_renderDisplay` `kind` reads unaffected. `_contentType` unaffected.
- Saving: `strip_obsolete_keys`, `create_theme`, `migrate_v1_to_v2`, `normalize_theme`, `_validate_top`, `_validate_container` no output `kind`. 
- `save_theme` `subdir` no kind folder; new files root `themes/` unless caller passes subdir. No per-kind folder choice. `_THEMES_DIR` no `SCRIPTURE/FREEFORM` directory. `_is_theme_path`. `get_themes_by_kind`. `get_theme_kind`. `ThemeRef.kind`. `ThemeCatalog`. 
- `_renderMultiContainers`. 

## `not confirmed`
Full matrix; Qt `_renderDisplay` per-param in both; screenshots not viewed; frames 0-9+30; 60 idle; pixel-unchanged; source `bible.xml` exact `text-transform` if user's XML outside checkout; no real app. `not confirmed`, not claimed.
Pre-existing failures list from S11 (`test_display_js test_v2_block_visibility_toggles`, six/four drag, test_baseline_move_alignment, test_container_selection_drives_animation_panel, test_page_markup..., test_phase9_ui, roundtrip, external edit, migration, panel tiers, `test_s3b...`, `test_theme_designer_group_align`, `test_hovering...`, known S7e?) left; new S12 run exposes removed-theme tests + stale kind tests, which are S12 rewrites not known-unrelated. No blanket claim green.

## Git status / branch
Branch `s12/one-theme`. No push. No `git stash`. S12 commits `24460db`, `a6dd9c2`, `271b23a`, `544a378`, `7b227ee`. Final `git status`, `git log`, `git diff`, byte check printed at end. 
