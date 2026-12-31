import json
import logging
from pathlib import Path

from core.animation_registry import runtime_defaults_js
from PyQt6.QtCore import QTimer, QUrl, Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings

logger = logging.getLogger(__name__)

_DISPLAY_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>RhemaCast</title>
<script>window.__RC_PREVIEW = true;</script>
<!-- All display fonts are bundled in display/fonts/ (themes.css). -->
<style>
/* Local Nunito (offline-first): variable weight 200-1000, bundled in
   display/fonts/. The Google Fonts <link> in display.html stays as a
   fallback for subsets not bundled here. */
@font-face {
    font-family: 'Nunito';
    font-style: normal;
    font-weight: 200 1000;
    font-display: swap;
    src: url('./fonts/nunito-latin.woff2') format('woff2'),
         url('./fonts/nunito-latin-ext.woff2') format('woff2');
}

/* Local DM Sans (offline-first): variable weight, bundled in display/fonts/
   with its OFL. The reference line uses it, so every surface must load the
   same file. */
@font-face {
    font-family: 'DM Sans';
    font-style: normal;
    font-weight: 100 1000;
    font-display: swap;
    src: url('./fonts/dm-sans-latin.woff2') format('woff2'),
         url('./fonts/dm-sans-latin-ext.woff2') format('woff2');
}

/* Base Reset & Transparency for OBS */
* {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
}

body, html {
    width: 100vw;
    height: 100vh;
    overflow: hidden;
    background: transparent !important; /* MUST be transparent for OBS overlay */
    font-family: var(--rc-text-font-family, 'Nunito'), sans-serif;
    display: flex;
    align-items: var(--rc-vertical-align, flex-end); /* Align to bottom for lower-thirds, center for reference */
    justify-content: center;
    padding-bottom: var(--rc-padding-bottom, 80px);
}

/* Mirrors display/display.html's inline rule: the multi-container number
   inherits the text size (the per-number style is authored on the span). */
.rc-container .verse-num { font-size: inherit; opacity: 0.6; margin-right: 0.3em; }

#stage {
    position: absolute;
    top: 0;
    left: 0;
    width: 1920px;
    height: 1080px;
    overflow: hidden;
    transform-origin: 0 0;
    /* Own stacking context: an overlap clone sits at z-index -1 so incoming
       content paints above it, while the clone stays above the stage
       background and canvas. */
    isolation: isolate;
}

/* Container — the assigned rectangle, nothing more.
   `width`/`height` come from the theme and `box-sizing: border-box` (global
   reset) plus `margin: 0` make them exact. This element paints the square
   container background and owns the content padding; the border ring, the
   border fill and the radius live on `.rc-border-layer` inside it. The old
   rule's `min-width: 60%` / `max-width: 80%` silently resized authored
   panels (a 1920x1080 container rendered 1536x1080) and pushed them off the
   canvas. */
#container, .rc-container {
    width: var(--rc-width, auto);
    height: var(--rc-height, auto);
    margin: 0;
    padding: var(--rc-padding, 40px);
    background: var(--rc-container-bg, transparent);
    backdrop-filter: var(--rc-backdrop-filter, blur(16px));
    -webkit-backdrop-filter: var(--rc-backdrop-filter, blur(16px));
    border: 0;
    border-radius: 0;
    box-shadow: var(--rc-container-shadow, 0 25px 50px -12px rgba(0, 0, 0, 0.5), 0 0 0 1px rgba(255, 255, 255, 0.05) inset);

    display: var(--rc-container-display, block);
    flex-direction: var(--rc-container-flex-direction, column);
    justify-content: var(--rc-container-justify-content, flex-start);
    align-items: var(--rc-container-align-items, stretch);

    position: relative;
    /* Own stacking context so the border layer's negative z-index paints
       above this element's background and below its content, instead of
       falling behind the canvas. */
    isolation: isolate;
    transition: none;
    opacity: 1;
    transform: translateY(0) scale(1);
}

/* Border layer — the border shape only.

   A real child element rather than a pseudo-element: per-side borders, string
   shorthands and the `border-draw` SVG overlay all write to it directly.
   `inset` is set by the renderer to `border_padding` minus the content
   padding (a layer's containing block is the container's padding box), so
   with border padding 0 the ring's outer edge is exactly the container edge
   and the border is drawn inside it — `border-box` keeps the ring from
   changing the rectangle. */
.rc-border-layer {
    position: absolute;
    top: 0;
    right: 0;
    bottom: 0;
    left: 0;
    box-sizing: border-box;
    z-index: -1;
    pointer-events: none;
    border: var(--rc-container-border, 1px solid rgba(255, 255, 255, 0.1));
    border-radius: var(--rc-border-radius, 24px);
    background: var(--rc-border-fill, rgba(15, 23, 42, 0.6));
}

/* Border shadow — the shadow of the border layer's shape, painted on the
   canvas.

   The host is a *sibling* of the container, not a child: `overflow: hidden`
   clips every descendant, so a child's shadow could never paint outside the
   container's bounds. It carries no paint of its own — only the shadow of the
   rectangle inset by `border_padding` and shaped by `border_radius`, which
   the renderer writes inline. It is inserted before the container, so DOM
   order paints it under the container and above the stage background. */
.rc-border-shadow {
    position: absolute;
    box-sizing: border-box;
    background: transparent;
    border: 0;
    pointer-events: none;
}

/* Legacy v1 absolute panels (#ct-text/#ct-reference/#ct-translation) place
   their text by canvas coordinates and have no layer of their own, so they
   keep the ring and fill on the element itself. */
#ct-text, #ct-reference, #ct-translation {
    border: var(--rc-container-border, 1px solid rgba(255, 255, 255, 0.1));
    border-radius: var(--rc-border-radius, 24px);
    background: var(--rc-border-fill, rgba(15, 23, 42, 0.6));
}

#container.hidden, .rc-container.hidden {
    opacity: 0 !important;
    visibility: hidden;
    transform: none;
    pointer-events: none;
}

/* Typography — defaults, overridden by theme via JS */
/* True outward outline.
   -webkit-text-stroke straddles the glyph outline, so half of it grows
   INWARD and eats the letterform (at 25px the word is unreadable). Painting
   a stroke-only copy BEHIND an opaque fill leaves only the outward half
   visible, and because fills always paint over the copies, a letter's
   outline ends up behind its neighbours' fills instead of over them.
   isolation:isolate keeps the copy from falling behind the page background
   (a bare z-index:-1 would paint it under the ancestor's background). */
.rc-oc {
    position: relative;
    isolation: isolate;
}
.rc-oc::before {
    content: attr(data-rc-oc);
    position: absolute;
    left: 0;
    top: 0;
    width: 100%;
    color: transparent;
    -webkit-text-fill-color: transparent;
    /* The fill layer carries the shadow; this transparent stroke copy
       inherits text-shadow otherwise and would cast a second, darker one. */
    text-shadow: none;
    /* --rc-oc-stroke carries its own units ("0.65em #000"). A single
       self-describing value means a JS/CSS version mix can only ever show
       NO stroke, never a mis-scaled blob. */
    -webkit-text-stroke: var(--rc-oc-stroke, 0 transparent);
    z-index: -1;
    white-space: pre-wrap;
}

#verse-text {
    font-family: var(--rc-text-font-family, 'Nunito'), sans-serif;
    font-size: var(--rc-text-size, 2.5rem);
    font-weight: var(--rc-text-weight, 700);
    font-style: var(--rc-text-font-style, normal);
    line-height: var(--rc-text-line-height, 1.2);
    color: var(--rc-text-color, #f8fafc);
    text-align: var(--rc-text-align, center);
    text-transform: var(--rc-text-transform, none);
    text-decoration: var(--rc-text-decoration, none);
    direction: var(--rc-text-direction, ltr);
    text-shadow: var(--rc-text-shadow, 0 4px 12px rgba(0, 0, 0, 0.4));
    margin-bottom: var(--rc-text-margin-bottom, 0px);
    letter-spacing: var(--rc-text-letter-spacing, -0.01em);
    min-font-size: var(--rc-text-min-size, 4px);
    max-font-size: var(--rc-text-max-size, 300px);
}

.verse-num {
    font-family: var(--rc-verse-num-font-family, inherit);
    color: var(--rc-verse-num-color, inherit);
    font-size: 0.6em;
    font-weight: 700;
    opacity: 0.7;
    vertical-align: top;
    margin-right: 0.15em;
    line-height: 1;
}

#verse-ref {
    font-family: var(--rc-ref-font-family, 'DM Sans'), sans-serif;
    font-size: var(--rc-ref-size, 1.5rem);
    font-weight: var(--rc-ref-weight, 500);
    color: var(--rc-ref-color, #94a3b8);
    text-align: center;
    text-transform: var(--rc-ref-text-transform, uppercase);
    letter-spacing: var(--rc-ref-letter-spacing, 0.1em);
}

#verse-ref-text {
    font-size: inherit;
    font-weight: inherit;
    color: inherit;
}

#verse-ref-translation {
    font-size: inherit;
    font-weight: inherit;
    color: var(--rc-translation-color, #64748b);
    margin-left: var(--rc-translation-margin-left, 8px);
}

</style>
</head>
<body>
<div id="stage">
    <div id="container" class="hidden" aria-live="polite" aria-atomic="true" role="status">
        <div class="rc-border-layer" aria-hidden="true"></div>
        <div id="verse-content">
            <h1 id="verse-text" aria-label="Verse text"></h1>
            <p id="verse-ref">
                <span id="verse-ref-text" aria-label="Verse reference"></span>
                <span id="verse-ref-translation" aria-label="Translation"></span>
            </p>
        </div>
        <div id="ct-text" class="rc-container" data-element="text" style="display:none;">
            <h1 id="verse-text-abs" aria-label="Verse text"></h1>
        </div>
        <div id="ct-reference" class="rc-container" data-element="reference" style="display:none;">
            <span id="verse-ref-text-abs" aria-label="Verse reference"></span>
        </div>
        <div id="ct-translation" class="rc-container" data-element="translation" style="display:none;">
            <span id="verse-ref-translation-abs" aria-label="Translation"></span>
        </div>
    </div>
</div>
<script>
let _fontsReady = false;
if (document.fonts && document.fonts.load) {
    document.fonts.load("700 16px Nunito").then(() => { _fontsReady = true; });
}
const WS_HOST = window.location.hostname || "127.0.0.1";
const OUTPUT_ID = new URLSearchParams(window.location.search).get("output") || "1";
const WS_URL = `ws://${WS_HOST}:8765?output=${OUTPUT_ID}&client=app`;
const RECONNECT_DELAY = 2000;

let socket = null;
let isConnecting = false;
let _prevPayload = null;
let _animStyleEl = null;

const stage = document.getElementById("stage");
const container = document.getElementById("container");
const verseText = document.getElementById("verse-text");
const verseRef = document.getElementById("verse-ref");
const verseRefText = document.getElementById("verse-ref-text");
const verseRefTranslation = document.getElementById("verse-ref-translation");

function connect() {
    if (isConnecting || (socket && socket.readyState === WebSocket.OPEN)) return;
    
    isConnecting = true;
    console.log("Attempting WebSocket connection...");
    
    socket = new WebSocket(WS_URL);
    
    socket.onopen = () => {
        console.log("WebSocket connected.");
        isConnecting = false;
    };
    
    socket.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            handlePayload(data, !!(data && data.silent));
        } catch (e) {
            console.error("Failed to parse WebSocket message:", e);
        }
    };
    
    socket.onclose = () => {
        console.log("WebSocket disconnected. Reconnecting in 2 seconds...");
        isConnecting = false;
        socket = null;
        setTimeout(connect, RECONNECT_DELAY);
    };
    
    socket.onerror = (err) => {
        console.error("WebSocket error observed:", err);
        socket.close();
    };
}

function resetTheme() {
    const root = document.documentElement;
    const props = [
        "--rc-container-bg", "--rc-border-fill", "--rc-container-border",
        "--rc-border-radius",
        "--rc-container-shadow", "--rc-backdrop-filter", "--rc-padding",
        "--rc-width", "--rc-height",
        "--rc-container-display", "--rc-container-flex-direction",
        "--rc-container-justify-content", "--rc-container-align-items",
        "--rc-vertical-align", "--rc-padding-bottom",
        "--rc-text-color", "--rc-text-size", "--rc-text-weight",
        "--rc-text-line-height", "--rc-text-shadow", "--rc-text-letter-spacing",
        "--rc-text-margin-bottom", "--rc-text-min-size",
        "--rc-text-font-family", "--rc-text-transform", "--rc-text-align",
        "--rc-text-font-style", "--rc-text-decoration", "--rc-text-direction",
        "--rc-text-outline", "--rc-text-outline-value",
        "--rc-oc-stroke",
        "--rc-ref-color", "--rc-ref-size", "--rc-ref-weight",
        "--rc-ref-text-transform", "--rc-ref-letter-spacing",
        "--rc-ref-font-family",
        "--rc-translation-color", "--rc-translation-margin-left",
        "--rc-verse-num-color", "--rc-verse-num-font-family"
    ];
    props.forEach(p => root.style.removeProperty(p));
    // The outline layer is DOM state, not just variables: drop it too.
    if (typeof applyOutlineLayers === "function") applyOutlineLayers();
    if (container) {
        container.style.position = "";
        container.style.left = "";
        container.style.top = "";
        container.style.width = "";
        container.style.height = "";
        container.style.minWidth = "";
        container.style.maxWidth = "";
        container.style.minHeight = "";
        container.style.maxHeight = "";
        container.style.zIndex = "";
        container.style.opacity = "";
        container.style.overflow = "";
        container.style.gap = "";
        container.style.display = "";
        container.style.background = "";
        container.style.border = "";
        container.style.borderRadius = "";
        container.style.boxShadow = "";
        container.style.backdropFilter = "";
        ["Top", "Right", "Bottom", "Left"].forEach(side => {
            container.style["border" + side + "Width"] = "";
            container.style["border" + side + "Style"] = "";
            container.style["border" + side + "Color"] = "";
        });
        // The ring and border fill live on the layer, so clearing only the
        // container would leave the old theme's paint on screen.
        const layer = _borderLayer(container);
        if (layer) {
            layer.removeAttribute("style");
            layer.innerHTML = "";
        }
        // Border shadow hosts are siblings of their container, so a reset
        // that only cleared the container would leave one painted on the
        // canvas.
        if (typeof document !== "undefined" && document.querySelectorAll) {
            document.querySelectorAll(".rc-border-shadow").forEach(
                el => el.remove());
            container.__rcBorderShadow = null;
        }
    }
    const verseContent = document.getElementById("verse-content");
    if (verseContent && verseRef && verseText) {
        verseContent.appendChild(verseRef);
    }
    if (verseRef && verseRefTranslation && verseRefText) {
        verseRef.style.display = "";
        verseRef.style.flexDirection = "";
        verseRef.style.alignItems = "";
        verseRef.appendChild(verseRefTranslation);
    }
    if (verseText) verseText.style.display = "";
    if (verseRefText) verseRefText.style.display = "";
    if (verseRefTranslation) verseRefTranslation.style.display = "";
    if (typeof document !== "undefined" && document.querySelectorAll) {
        document.querySelectorAll(".rc-dynamic-container").forEach(el => el.remove());
    }
}

function _resolveLength(val, canvasExtent) {
    if (val == null || val === "auto" || val === "none") return null;
    if (typeof val === "number") return val;
    const s = String(val).trim();
    if (s.endsWith("%")) {
        const num = parseFloat(s);
        return isNaN(num) ? null : (num / 100) * canvasExtent;
    }
    if (s.endsWith("px")) {
        const num = parseFloat(s);
        return isNaN(num) ? null : num;
    }
    const num = parseFloat(s);
    return isNaN(num) ? null : num;
}

function _authoredFontSizePx(el, t, canvasH, fallback) {
    // S7e: the fitter writes numeric px, so start from the authored CSS size
    // (saved when the content element was built) instead of treating the em
    // number as px. The browser resolves em against the authored parent.
    const h = el && el.querySelector ? el.querySelector(".verse-text") : null;
    const authored = h && h.dataset ? h.dataset.rcAuthoredSize : null;
    if (h && authored != null) {
        const saved = h.style.fontSize;
        h.style.fontSize = authored;
        const px = parseFloat(getComputedStyle(h).fontSize);
        h.style.fontSize = saved;
        if (!isNaN(px) && px > 0) return px;
    }
    const raw = t && t.size;
    const parsed = _resolveLength(raw, canvasH);
    return parsed == null ? fallback : parsed;
}

function _applyBorder(el, border) {
    // §4.2.1: the base border is one shorthand and each authored side
    // overrides it. Re-setting the shorthand every time also clears any
    // longhands a previous theme wrote, so nothing leaks between containers.
    if (!el || !el.style) return;
    if (border == null) {
        // No authored border means no ring at all: the stylesheet default is
        // a fallback for themes that never ran through applyTheme.
        el.style.border = "none";
        return;
    }
    if (border === "none") {
        el.style.border = "none";
        return;
    }
    if (typeof border === "string") {
        el.style.border = border;
        return;
    }
    if (typeof border !== "object") return;
    const baseWidth = border.width != null ? border.width : 1;
    const baseStyle = border.style || "solid";
    const baseColor = border.color != null ? border.color : "#ffffff";
    el.style.border = baseWidth + "px " + baseStyle + " " + baseColor;
    const sides = border.sides;
    if (!sides || typeof sides !== "object") return;
    ["Top", "Right", "Bottom", "Left"].forEach(side => {
        const spec = sides[side.toLowerCase()];
        if (!spec || typeof spec !== "object") return;
        const width = spec.width != null ? spec.width : baseWidth;
        const style = spec.style || baseStyle;
        const color = spec.color != null ? spec.color : baseColor;
        el.style["border" + side + "Width"] = width + "px";
        el.style["border" + side + "Style"] = style;
        el.style["border" + side + "Color"] = color;
    });
}

// ─── Container paint layers ─────────────────────────────────────────────
// A container paints two things, in order:
//   1. its own background — the full assigned rectangle, square corners,
//      painted first (`container_background`);
//   2. a border layer — the border shape alone, inset by `border_padding`,
//      carrying the border fill (`background`) and the radius.
// The layer is a real child element, not a pseudo-element, so per-side
// borders, string shorthands and the `border-draw` overlay can write to it
// directly. `z-index: -1` inside an isolated stacking context paints it
// above the container's own background and below the content.

function _borderLayer(el) {
    if (!el || typeof el.querySelector !== "function") return null;
    const layer = el.querySelector(".rc-border-layer");
    return layer && layer.parentElement === el ? layer : null;
}

function _ensureBorderLayer(el) {
    let layer = _borderLayer(el);
    if (layer) return layer;
    if (!el || typeof document === "undefined"
        || typeof document.createElement !== "function") return null;
    layer = document.createElement("div");
    layer.className = "rc-border-layer";
    layer.setAttribute("aria-hidden", "true");
    el.insertBefore(layer, el.firstChild || null);
    return layer;
}

function _containerRadius(c, canvasW) {
    let value = null;
    if (c && c.border_radius != null) {
        value = _resolveLength(c.border_radius, canvasW);
    } else if (c && typeof c.border === "object" && c.border
               && c.border.radius != null) {
        value = c.border.radius;
    }
    if (value == null) return "0px";
    return (typeof value === "number") ? (value + "px") : String(value);
}

function _paintLength(value, axis, fallback) {
    if (value == null) return fallback;
    const resolved = _resolveLength(value, axis);
    return resolved == null ? fallback : (resolved + "px");
}

function _boxShadowCss(value) {
    if (value == null) return "none";
    if (typeof value === "object") {
        return (value.inset ? "inset " : "") + (value.x || 0) + "px "
            + (value.y || 0) + "px " + (value.blur || 0) + "px "
            + (value.spread || 0) + "px " + (value.color || "rgba(0,0,0,0.5)");
    }
    const text = String(value).trim();
    if (!text || text === "none" || text === "off") return "none";
    return text;
}

// A container background with no paint at all: absent, "none", "transparent"
// or a colour whose alpha is 0. This is the same rule the Designer's paint
// field uses to show its "None" state, so the row that is visible is the
// shadow that paints.
function _backgroundIsNone(value) {
    if (value == null) return true;
    const text = String(value).trim().toLowerCase();
    if (!text || text === "none" || text === "transparent") return true;
    const fn = text.match(/^rgba?\(([^)]+)\)$/);
    if (fn) {
        const parts = fn[1].split(/[,/ ]+/).filter(p => p.length > 0);
        return parts.length > 3 && parseFloat(parts[3]) === 0;
    }
    const hex = text.match(/^#([0-9a-f]{4}|[0-9a-f]{8})$/);
    if (hex) {
        const digits = hex[1];
        const alpha = digits.length === 4 ? digits.slice(3) : digits.slice(6);
        return parseInt(alpha, 16) === 0;
    }
    return false;
}

function _borderShadowHost(el) {
    const host = el && el.__rcBorderShadow;
    if (host && host.parentElement === el.parentElement) return host;
    return null;
}

function _ensureBorderShadowHost(el) {
    let host = _borderShadowHost(el);
    if (host) return host;
    const parent = el ? el.parentElement : null;
    if (!parent || typeof document === "undefined"
        || typeof document.createElement !== "function") return null;
    host = document.createElement("div");
    host.className = "rc-border-shadow";
    host.setAttribute("aria-hidden", "true");
    // A sibling of the container, never a child: `overflow: hidden` clips
    // every descendant, so a child's shadow could never reach the canvas.
    parent.insertBefore(host, el);
    host.__rcOwner = el;
    el.__rcBorderShadow = host;
    return host;
}

function _syncBorderShadow(el, c, canvasW) {
    const host = _ensureBorderShadowHost(el);
    if (!host) return;
    // Exactly one shadow paints: the container's owns a filled rectangle, the
    // border's owns the border shape. A hidden shadow is never painted.
    const value = _backgroundIsNone(c.container_background)
        ? _boxShadowCss(c.border_shadow) : "none";
    if (value === "none" || !el.offsetWidth || !el.offsetHeight) {
        host.style.display = "none";
        host.style.boxShadow = "none";
        return;
    }
    host.style.display = "block";
    const bp = _resolveLength(c.border_padding, canvasW);
    const gap = (bp == null || bp < 0) ? 0 : bp;
    // Same rect as the border layer: inset by `border_padding`, shaped by the
    // radius. The shadow itself paints outside it, onto the canvas.
    host.style.position = "absolute";
    host.style.left = (el.offsetLeft + gap) + "px";
    host.style.top = (el.offsetTop + gap) + "px";
    host.style.width = Math.max(0, el.offsetWidth - gap * 2) + "px";
    host.style.height = Math.max(0, el.offsetHeight - gap * 2) + "px";
    host.style.borderRadius = _containerRadius(c, canvasW);
    host.style.boxShadow = value;
    host.style.visibility = el.classList.contains("hidden") ? "hidden" : "";
}

function _scheduleBorderShadowSync(el, c, canvasW) {
    if (typeof requestAnimationFrame !== "function") return;
    if (el.__rcShadowFrame) return;
    el.__rcShadowFrame = requestAnimationFrame(function () {
        el.__rcShadowFrame = null;
        _syncBorderShadow(el, c, canvasW);
    });
}

function _syncBorderShadowVisibility() {
    if (typeof document === "undefined" || !document.querySelectorAll) return;
    Array.prototype.forEach.call(
        document.querySelectorAll(".rc-border-shadow"), function (host) {
            const el = host.__rcOwner;
            const hidden = !el || !el.parentElement
                || el.classList.contains("hidden")
                || el.style.display === "none";
            if (hidden) {
                host.style.visibility = "hidden";
            } else if (host.style.display !== "none") {
                host.style.visibility = "";
            }
        });
}

function _applyContainerPaint(el, c, canvasW) {
    if (!el || !el.style || !c) return;
    // 1. Outer fill: exactly the assigned rectangle, square corners. When
    // the border shape is rounded, this is what shows in the corner gaps.
    el.style.background = resolveBackground(c.container_background);
    el.style.border = "0";
    el.style.borderRadius = "0";
    // Shadows follow what is visible. A filled container is a rectangle, so
    // the container shadow paints and the border shadow does not; with no
    // container background the border shape owns the shadow instead. Both
    // stay on the canvas: the container shadow on the element itself, the
    // border shadow on a sibling host (a descendant would be clipped).
    el.style.boxShadow = _backgroundIsNone(c.container_background)
        ? "none" : _boxShadowCss(c.box_shadow);
    if (c.backdrop_filter && c.backdrop_filter !== "none") {
        el.style.backdropFilter = c.backdrop_filter;
    } else {
        el.style.backdropFilter = "";
    }

    // 2. Border shape. An absolutely positioned child's containing block is
    // the container's padding box, i.e. its inner border edge — and the
    // container draws no border of its own, so the padding box IS the
    // assigned rectangle and `border_padding` is the whole inset. Content
    // padding does not move the layer: it sits inside the same box.
    const layer = _ensureBorderLayer(el);
    if (!layer) return;
    const bp = _resolveLength(c.border_padding, canvasW);
    const gap = (bp == null || bp < 0) ? 0 : bp;
    layer.style.top = gap + "px";
    layer.style.right = gap + "px";
    layer.style.bottom = gap + "px";
    layer.style.left = gap + "px";
    _applyBorder(layer, c.border);
    layer.style.background = resolveBackground(c.background);
    layer.style.borderRadius = _containerRadius(c, canvasW);
    _syncBorderShadow(el, c, canvasW);
    _scheduleBorderShadowSync(el, c, canvasW);
}

// ─── Pin model (round 4) ─────────────────────────────────────────────────
// A container picks one of nine points of its own box (the pin) and says where
// on the canvas that pin goes: an aligned canvas point, a free x/y, or a
// distance in from one canvas edge. Resizing then grows the box around the
// pin. Files that never used the model have no `canvas`/`edge` payload and
// keep the legacy arithmetic below, untouched (docs/theme_file_reference §5.3).
const _RC_POINT_FRACTIONS = {
    top_left: [0, 0], top: [0.5, 0], top_right: [1, 0],
    left: [0, 0.5], center: [0.5, 0.5], right: [1, 0.5],
    bottom_left: [0, 1], bottom: [0.5, 1], bottom_right: [1, 1],
};

function _pointFraction(point) {
    return _RC_POINT_FRACTIONS[point] || _RC_POINT_FRACTIONS.top_left;
}

// A positive offset points inward: +x on left/centre anchors, +y on
// top/centre anchors; the far edge flips the sign.
function _axisSign(fraction) {
    return fraction >= 1 ? -1 : 1;
}

function _edgeDistance(edge, canvasW, canvasH) {
    const axis = (edge.edge === "left" || edge.edge === "right")
        ? canvasW : canvasH;
    const raw = edge.d != null ? edge.d : 0;
    if (typeof raw === "number") {
        return (edge.unit || "px") === "percent" ? axis * raw / 100 : raw;
    }
    const resolved = _resolveLength(raw, axis);
    return resolved == null ? 0 : resolved;
}

// A Prompt O edge payload stores `canvasPoint` + `x`/`y`; an older one stores
// `edge` + `d`. The old four values map to that edge's midpoint with a free-axis
// offset that reproduces the exact same rectangle (no jump on load).
function _edgeCanvasValues(edge, canvasW, canvasH) {
    if (_RC_POINT_FRACTIONS[edge.canvasPoint]) {
        return { point: edge.canvasPoint,
                 x: Number(edge.x) || 0, y: Number(edge.y) || 0 };
    }
    const af = _pointFraction(edge.anchor || "top_left");
    const pinned = edge.edge || "left";
    const distance = _edgeDistance(edge, canvasW, canvasH);
    if (pinned === "top") {
        return { point: "top", x: (af[0] - 0.5) * canvasW, y: distance };
    }
    if (pinned === "bottom") {
        return { point: "bottom", x: (af[0] - 0.5) * canvasW, y: distance };
    }
    if (pinned === "left") {
        return { point: "left", x: distance, y: (af[1] - 0.5) * canvasH };
    }
    return { point: "right", x: distance, y: (af[1] - 0.5) * canvasH };
}

// One arithmetic for Canvas mode and Edge mode with a canvas target: the box's
// anchor point sits on the canvas point plus a signed offset (Prompt O).
function _canvasTargetOrigin(anchor, canvasPoint, offsetX, offsetY,
                             width, height, canvasW, canvasH) {
    const af = _pointFraction(anchor);
    const pf = _pointFraction(canvasPoint);
    const pinX = pf[0] * canvasW + _axisSign(pf[0]) * offsetX;
    const pinY = pf[1] * canvasH + _axisSign(pf[1]) * offsetY;
    return { left: pinX - af[0] * width, top: pinY - af[1] * height };
}

function _modelPosition(pos, width, height, canvasW, canvasH) {
    const canvas = pos.canvas || {};
    const edge = pos.edge || {};
    if ((pos.mode || "canvas") === "edge") {
        const anchor = edge.anchor || canvas.anchor || "top_left";
        const values = _edgeCanvasValues(edge, canvasW, canvasH);
        return _canvasTargetOrigin(anchor, values.point, values.x, values.y,
                                   width, height, canvasW, canvasH);
    }
    const anchor = canvas.anchor || "top_left";
    const aligned = _RC_POINT_FRACTIONS[canvas.aligned];
    if (aligned) {
        let offsetX = 0;
        let offsetY = 0;
        if (canvas.offsets) {
            // Prompt N: the anchor is the canvas point; x/y are signed
            // offsets from it, positive pointing inward from an edge anchor.
            offsetX = _resolveLength(
                canvas.x != null ? canvas.x : 0, canvasW) || 0;
            offsetY = _resolveLength(
                canvas.y != null ? canvas.y : 0, canvasH) || 0;
        }
        // Without `offsets`, the pin sits exactly on the canvas point and x/y
        // are ignored, so old files render as they always did.
        return _canvasTargetOrigin(anchor, canvas.aligned, offsetX, offsetY,
                                   width, height, canvasW, canvasH);
    }
    const pinX = canvas.x != null ? (Number(canvas.x) || 0) : 0;
    const pinY = canvas.y != null ? (Number(canvas.y) || 0) : 0;
    const af = _pointFraction(anchor);
    return { left: pinX - af[0] * width, top: pinY - af[1] * height };
}

function _computePosition(pos, width, height, canvasW, canvasH) {
    pos = pos || {};
    if (pos.canvas || pos.edge) {
        return _modelPosition(pos, width, height, canvasW, canvasH);
    }
    let anchor = pos.anchor || "center";
    if (!pos.anchor) {
        if (pos.top_left) anchor = "top_left";
        else if (pos.top_right) anchor = "top_right";
        else if (pos.bottom_left) anchor = "bottom_left";
        else if (pos.bottom_right) anchor = "bottom_right";
    }
    const hasX = pos.x != null;
    const hasY = pos.y != null;
    const x = _resolveLength(pos.x != null ? pos.x : 0, canvasW);
    const y = _resolveLength(pos.y != null ? pos.y : 0, canvasH);
    const centeredX = (canvasW - width) / 2;
    const centeredY = (canvasH - height) / 2;

    if (anchor === "top_left") return { left: x, top: y };
    if (anchor === "top_right") return { left: canvasW - width - x, top: y };
    if (anchor === "bottom_left") return { left: x, top: canvasH - height - y };
    if (anchor === "bottom_right") return { left: canvasW - width - x, top: canvasH - height - y };
    if (anchor === "center") return { left: centeredX + x, top: centeredY + y };
    if (anchor === "top") return { left: hasX ? x : centeredX, top: y };
    if (anchor === "bottom") return { left: hasX ? x : centeredX, top: canvasH - height - y };
    if (anchor === "left") return { left: x, top: hasY ? y : centeredY };
    if (anchor === "right") return { left: canvasW - width - x, top: hasY ? y : centeredY };
    if (anchor === "fill") return { left: 0, top: 0, width: canvasW, height: canvasH };
    return { left: centeredX + x, top: centeredY + y };
}

// ─── Scene pass: ties between containers (round 5) ───────────────────────
// One container can stick to a point of another: put B's anchor on point P of
// A's rectangle, then shift by d along one axis. B is not parented or clipped
// by A. Every container is resolved once, after its target, so chains work and
// a shared target costs nothing extra. A tie that cannot be applied (missing
// target, or a loop in the file) falls back to that container's own canvas
// arithmetic and is reported in `errors`; nothing is rewritten.
let _sceneRects = {};
let _paintedRects = {};
let _sceneErrors = {};

function _sceneRect(c) {
    if (!c || c.id == null) return null;
    return _sceneRects[String(c.id)] || null;
}

function reportGrownRects() {
    // S7a: the one JS-to-Python channel for painted geometry. Python asks
    // after a render; only scene rects that differ from the last push move
    // the overlay (keyed there). S8: the paint serial and the dirty flag let
    // Python tell "painted" from "still queued", so the overlay lands after
    // the frame that carries the change, never before it.
    const out = {};
    const all = (_currentAllContainers && _currentAllContainers.length)
        ? _currentAllContainers : _currentContainers;
    (all || []).forEach(function (c) {
        const r = _paintedRects[String(c.id)] || _sceneRect(c);
        if (r) out[String(c.id)] = {x: r.left, y: r.top,
                                    width: r.width, height: r.height};
    });
    return JSON.stringify({serial: _rcPaintSerial, dirty: _rcDirty,
                           rects: out, empty: _currentEmpty || {}});
}

function _containerSize(c, canvasW, canvasH) {
    let w = _resolveLength(c.width, canvasW);
    let h = _resolveLength(c.height, canvasH);
    if (w == null) w = canvasW;
    if (h == null) h = canvasH;
    if (c.position && (c.position.canvas || c.position.edge)) {
        // A pinned box is placed by the size it is painted at.
        const maxW = _resolveLength(c.max_width, canvasW);
        const maxH = _resolveLength(c.max_height, canvasH);
        if (maxW != null && w > maxW) w = maxW;
        if (maxH != null && h > maxH) h = maxH;
    }
    return { w: w, h: h };
}

function _tieEdge(position) {
    if (!position || (position.mode || "canvas") !== "edge") return null;
    const edge = position.edge;
    if (!edge || typeof edge !== "object") return null;
    if (String(edge.target || "canvas") === "canvas") return null;
    return edge;
}

function _tieDistance(edge, extent) {
    const raw = edge.d != null ? edge.d : 0;
    if (typeof raw !== "number") {
        const resolved = _resolveLength(raw, extent);
        return resolved == null ? 0 : resolved;
    }
    return (edge.unit || "px") === "percent" ? extent * raw / 100 : raw;
}

function _tieLen(value, extent) {
    if (value == null || typeof value === "boolean") return 0;
    if (typeof value === "number") return value;
    const resolved = _resolveLength(value, extent);
    return resolved == null ? 0 : resolved;
}
function _tieOffsets(edge, target) {
    if (edge.x != null || edge.y != null) {
        const percent = (edge.unit || "px") === "percent";
        return [_tieLen(edge.x, percent ? target.width : 0),
                _tieLen(edge.y, percent ? target.height : 0)];
    }
    const axis = edge.axis || "x";
    const extent = axis === "x" ? target.width : target.height;
    const shift = _tieDistance(edge, extent);
    return axis === "x" ? [shift, 0] : [0, shift];
}
function _tiePosition(edge, target, width, height) {
    const af = _pointFraction(edge.anchor || "top_left");
    const tf = _pointFraction(edge.targetPoint || edge.anchor || "top_left");
    const pointX = target.left + tf[0] * target.width;
    const pointY = target.top + tf[1] * target.height;
    const offsets = _tieOffsets(edge, target);
    return { left: pointX - af[0] * width + offsets[0],
             top: pointY - af[1] * height + offsets[1],
             width: width, height: height };
}

// ─── Container content types ─────────────────────────────────────────────
// What a container shows is its `type`, and the type definitions are data:
// core/content_types.py ships them in every payload as `content_types`.
// The id is a name only: no rendering path reads it to decide content
// (docs/theme_file_reference.md §4.2.1). An unknown id degrades to `none`.
function _contentSpec(c, data) {
    const specs = (data && data.content_types) || {};
    const value = (c && c.type != null) ? String(c.type) : "none";
    return specs[value] || specs.none || null;
}

function _payloadReference(data) {
    if (!data) return "";
    return data.reference || (data.book && data.chapter && data.verse
        ? data.book + " " + data.chapter + ":" + data.verse : "");
}

function _slotKey(c) {
    const slot = (c && c.slot != null) ? String(c.slot).trim() : "";
    return slot || "custom";
}

function _slotText(data, slot) {
    const slots = (data && data.slots && typeof data.slots === "object")
        ? data.slots : {};
    if (slots[slot] != null) return String(slots[slot]);
    // Same type, another named slot: the default one. Never another type's
    // field, so a verse payload cannot fill a custom container.
    if (slot !== "custom" && slots.custom != null) return String(slots.custom);
    return "";
}

function _contentFor(c, data, refText) {
    const spec = _contentSpec(c, data);
    if (!spec || spec.boxOnly) return "";
    if (spec.slot) return _slotText(data, _slotKey(c));
    if (spec.field === "reference") return refText || "";
    const value = data ? data[spec.field] : "";
    return value == null ? "" : String(value);
}

// Empty content paints nothing at all (no orphan box or border) and leaves the
// group's bounding box. `none` is a decision, not an absence: it paints its
// box and joins the group like any visible container.
function _contentIsEmpty(c, data, refText) {
    const spec = _contentSpec(c, data);
    if (!spec || spec.boxOnly) return false;
    return !String(_contentFor(c, data, refText) || "").trim();
}

// Group padding expands the union box on every side. The expanded box is what
// gets aligned, so the visible mat is what centres (the resolver below grows
// the box it places and insets the members by the same amount).
function _groupPaddingFor(c, style) {
    const own = (style && typeof style === "object") ? style.padding : null;
    if (own != null) {
        const parsed = _resolveLength(own, 0);
        if (parsed != null && parsed > 0) return parsed;
    }
    if (!c || c.group_background !== true || c.group_padding !== true) return 0;
    const value = _resolveLength(c.group_padding_px, 0);
    return (value == null || value < 0) ? 0 : value;
}

function _resolveScene(containers, canvasW, canvasH, hidden, styles) {
    const empty = (hidden && typeof hidden === "object") ? hidden : {};
    const styleMap = (styles && typeof styles === "object") ? styles : {};
    const rects = {};
    const errors = {};
    const byId = {};
    (containers || []).forEach(c => {
        if (c && typeof c === "object") byId[String(c.id)] = c;
    });
    const ids = Object.keys(byId);
    const sizes = {};
    const ties = {};
    ids.forEach(id => {
        sizes[id] = _containerSize(byId[id], canvasW, canvasH);
        ties[id] = _tieEdge(byId[id].position);
    });
    ids.forEach(id => {
        const edge = ties[id];
        if (edge && !byId[String(edge.target)]) {
            errors[id] = "Target container not found";
        }
    });
    ids.forEach(id => {
        if (errors[id] || !ties[id]) return;
        const seen = [];
        let node = id;
        while (node != null && byId[node] && seen.indexOf(node) < 0
               && !errors[node] && ties[node]) {
            seen.push(node);
            node = String(ties[node].target);
        }
        if (node != null && seen.indexOf(node) >= 0) {
            seen.slice(seen.indexOf(node)).forEach(m => {
                if (ties[m] && !errors[m]) errors[m] = "Tie would create a loop";
            });
        }
    });
    // Groups: every valid CONTAINER tie joins its target's group, so a
    // container walks up until it reaches one that is not container-tied —
    // that one is the trunk and places the whole group. A GROUP tie does
    // not join: the branch keeps its own root and is placed by its trunk
    // in place() from the target group's final box (ties absolute: the
    // painted offset from the group box must equal the stored x/y, so the
    // branch cannot also be a member of the box it measures from).
    // A tie that falls back (missing target, loop) leaves the group,
    // exactly as it renders without the tie.
    const roots = {};
    const rootOf = id => {
        if (roots[id] != null) return roots[id];
        const edge = ties[id];
        let root = id;
        if (edge && !errors[id]
                && (edge.targetKind || "container") !== "group") {
            root = rootOf(String(edge.target));
        }
        roots[id] = root;
        return root;
    };
    ids.forEach(rootOf);
    const groups = {};
    ids.forEach(id => {
        const root = roots[id];
        (groups[root] = groups[root] || []).push(id);
    });
    // Group-tie cycles between roots (A's trunk group-tied to group B and
    // B's back to A) cannot be ordered trunk-first: report and refuse
    // them like container loops instead of silently downgrading.
    const groupRootEdges = {};
    ids.forEach(id => {
        const edge = ties[id];
        if (edge && (edge.targetKind || "container") === "group"
                && !errors[id] && roots[id] === id) {
            groupRootEdges[id] = roots[String(edge.target)]
                || String(edge.target);
        }
    });
    const _rootState = {};
    const _rootStack = [];
    const _visitRoot = node => {
        _rootState[node] = 1;
        _rootStack.push(node);
        const nxt = groupRootEdges[node];
        if (nxt != null) {
            if (_rootState[nxt] === 1) {
                _rootStack.slice(_rootStack.indexOf(nxt)).forEach(m => {
                    errors[m] = "Tie would create a loop";
                });
            } else if (_rootState[nxt] == null && groupRootEdges[nxt] != null) {
                _visitRoot(nxt);
            }
        }
        _rootStack.pop();
        _rootState[node] = 2;
    };
    Object.keys(groupRootEdges).forEach(function (rootId) {
        if (_rootState[rootId] == null) _visitRoot(rootId);
    });
    const local = {};
    const localRect = id => {
        if (local[id]) return local[id];
        const size = sizes[id];
        const edge = ties[id];
        let rect;
        if (roots[id] === id) {
            rect = {left: 0, top: 0, width: size.w, height: size.h};
        } else {
            const targetName = String(edge.target);
            if (edge.targetKind === "group") {
                const troot = roots[targetName] || targetName;
                if (byId[targetName] && groups[troot] &&
                    groups[troot].length > 1 && troot !== roots[id] &&
                    !placing[troot]) {
                    place(troot);
                    const grect = _groupBoxRect(troot);
                    if (grect) {
                        rect = _tiePosition(edge, grect, size.w, size.h);
                        local[id] = rect;
                        return rect;
                    }
                }
            }
            rect = _tiePosition(edge, localRect(targetName), size.w, size.h);
        }
        local[id] = rect;
        return rect;
    };
    const placed = {};
    const placing = {};
    const styleOf = id => {
        const value = styleMap[id];
        return (value && typeof value === "object") ? value : {};
    };
    const isModel = position => !!(position && (position.canvas ||
                                                position.edge));
    const _groupBoxRect = root => {
        const memberIds = (groups[root] || [root]).filter(
            m => !empty[m] || true);
        const rs = memberIds.map(m => rects[m]).filter(Boolean);
        if (!rs.length) return null;
        const minX = Math.min.apply(null, rs.map(r => r.left));
        const minY = Math.min.apply(null, rs.map(r => r.top));
        const maxX = Math.max.apply(null, rs.map(r => r.left + r.width));
        const maxY = Math.max.apply(null, rs.map(r => r.top + r.height));
        const pad = _groupPaddingFor(byId[root], styleOf(root));
        return {left: minX - pad, top: minY - pad,
                width: (maxX - minX) + pad * 2, height: (maxY - minY) + pad * 2};
    };

    // Ties absolute: a group tie measures from the named container's
    // container-tie subtree box (final member rects plus padding), so
    // the branch is never inside the box it measures from.
    const _subtreeBox = targetId => {
        const children = {};
        ids.forEach(id => {
            const e = ties[id];
            if (e && !errors[id]
                    && (e.targetKind || "container") !== "group") {
                const t = String(e.target);
                (children[t] = children[t] || []).push(id);
            }
        });
        const memberIds = [];
        const seen = {};
        const stack = [String(targetId)];
        while (stack.length) {
            const node = stack.pop();
            if (seen[node]) continue;
            seen[node] = true;
            memberIds.push(node);
            (children[node] || []).forEach(function (child) {
                stack.push(child);
            });
        }
        const rs = memberIds.map(m => rects[m]).filter(Boolean);
        if (!rs.length) return null;
        const minX = Math.min.apply(null, rs.map(r => r.left));
        const minY = Math.min.apply(null, rs.map(r => r.top));
        const maxX = Math.max.apply(null, rs.map(r => r.left + r.width));
        const maxY = Math.max.apply(null, rs.map(r => r.top + r.height));
        const pad = _groupPaddingFor(byId[targetId], styleOf(targetId));
        return {left: minX - pad, top: minY - pad,
                width: (maxX - minX) + pad * 2, height: (maxY - minY) + pad * 2};
    };

    // Where a group that stores its own position puts its box. A `"group"`
    // driver still wins for old files so they do not jump on load. `null`
    // means the group is placed by its trunk (Prompt O): the trunk's own box
    // is resolved by its own position and the group box is derived around it.
    const groupOrigin = (root, boxW, boxH) => {
        const style = styleOf(root);
        const driver = style.positionDriver === "group" ? "group" : "trunk";
        const position = (style.position && typeof style.position === "object")
            ? style.position : {};
        if (driver === "group" && isModel(position)) {
            const edge = _tieEdge(position);
            if (!edge) return _computePosition(position, boxW, boxH,
                                               canvasW, canvasH);
            const targetId = String(edge.target);
            const targetRoot = roots[targetId];
            if (byId[targetId] && targetRoot != null && targetRoot !== root
                    && !placing[targetRoot]) {
                place(targetRoot);
                let targetRect = rects[targetId];
                if (edge.targetKind === "group") {
                    targetRect = _subtreeBox(targetId) || targetRect;
                }
                if (targetRect) {
                    const box = _tiePosition(edge, targetRect, boxW, boxH);
                    return {left: box.left, top: box.top};
                }
            }
            // A rejected group tie falls back to the trunk, as a container
            // tie falls back to the canvas.
        }
        return null;
    };
    const place = root => {
        if (placed[root] || placing[root]) return;
        placing[root] = true;
        const node = byId[root];
        const edge = ties[root];
        const memberIds = groups[root];
        const pad = _groupPaddingFor(node, styleOf(root));
        if (memberIds.length === 1) {
            // A lone container is its own group. A padded shared mat is
            // placed by its padded box, so the container sits `pad` inside it.
            const size = sizes[root];
            const groupEdge = ties[root];
            if (groupEdge
                    && (groupEdge.targetKind || "container") === "group"
                    && !errors[root]) {
                // Ties absolute: a group-tied root is placed from the
                // target group's final box (trunk groups first), never
                // clamped back on canvas; off-canvas results stand.
                const troot = roots[String(groupEdge.target)]
                    || String(groupEdge.target);
                place(troot);
                const grect = _subtreeBox(String(groupEdge.target));
                if (grect) {
                    if (pad && isModel(node.position)) {
                        const p = _tiePosition(groupEdge, grect,
                                               size.w + pad * 2,
                                               size.h + pad * 2);
                        rects[root] = {left: p.left + pad, top: p.top + pad,
                                       width: size.w, height: size.h};
                    } else {
                        rects[root] = _tiePosition(groupEdge, grect,
                                                   size.w, size.h);
                    }
                    delete placing[root];
                    placed[root] = true;
                    return;
                }
            }
            if (pad && isModel(node.position)) {
                const p = _computePosition(node.position, size.w + pad * 2,
                                           size.h + pad * 2, canvasW, canvasH);
                rects[root] = {left: p.left + pad, top: p.top + pad,
                               width: size.w, height: size.h};
            } else {
                const p = _computePosition(node.position, size.w, size.h,
                                           canvasW, canvasH);
                rects[root] = {left: p.left, top: p.top,
                               width: size.w, height: size.h};
            }
            delete placing[root];
            placed[root] = true;
            return;
        }
        // A container with no content paints nothing, so it does not grow the
        // group's box: the group re-centres around what is visible. It still
        // resolves a rectangle, so a tie to it holds.
        const painted = memberIds.filter(id => !empty[id]);
        const boxIds = painted.length ? painted : memberIds;
        const members = boxIds.map(localRect);
        let minX = Infinity;
        let minY = Infinity;
        let maxX = -Infinity;
        let maxY = -Infinity;
        members.forEach(r => {
            minX = Math.min(minX, r.left);
            minY = Math.min(minY, r.top);
            maxX = Math.max(maxX, r.left + r.width);
            maxY = Math.max(maxY, r.top + r.height);
        });
        const boxW = maxX - minX + pad * 2;
        const boxH = maxY - minY + pad * 2;
        let origin = groupOrigin(root, boxW, boxH);
        if (!origin) {
            // Prompt O: the trunk's own position places its own box; the group
            // box is the union derived around it. Ties absolute: a trunk
            // carrying a group tie is placed from the target group's
            // final box instead, so its painted offset holds at any size.
            const tsize = sizes[root];
            let tp = null;
            const groupEdge = ties[root];
            if (groupEdge
                    && (groupEdge.targetKind || "container") === "group"
                    && !errors[root]) {
                const troot = roots[String(groupEdge.target)]
                    || String(groupEdge.target);
                place(troot);
                const grect = _subtreeBox(String(groupEdge.target));
                if (grect) tp = _tiePosition(groupEdge, grect,
                                             tsize.w, tsize.h);
            }
            if (!tp) {
                tp = _computePosition(byId[root].position, tsize.w, tsize.h,
                                      canvasW, canvasH);
            }
            origin = {left: tp.left + minX - pad, top: tp.top + minY - pad};
        }
        memberIds.forEach(id => {
            const r = localRect(id);
            rects[id] = {left: origin.left + r.left - minX + pad,
                         top: origin.top + r.top - minY + pad,
                         width: r.width, height: r.height};
        });
        delete placing[root];
        placed[root] = true;
    };
    ids.forEach(id => place(roots[id]));
    return {rects: rects, errors: errors, groups: groups, byId: byId};
}

function _isNewContainers(ct) {
    if (!ct || typeof ct !== "object") return false;
    if (Array.isArray(ct)) {
        return ct.some(v => v && typeof v === "object" &&
            (v.blocks || typeof v.text === "object" || typeof v.body === "object"));
    }
    return Object.values(ct).some(v => v && typeof v === "object" &&
        (v.blocks || typeof v.text === "object" || typeof v.body === "object"));
}

function themeContainer(theme, name) {
    const ct = theme && theme.containers;
    if (Array.isArray(ct)) {
        if (!ct.length) return {};
        if (name) {
            const found = ct.find(c => c && c.id === name);
            if (found) return found;
            console.warn("Container '" + name + "' not found — using first.");
        }
        return ct[0] || {};
    }
    if (!_isNewContainers(ct)) return {};
    const keys = Object.keys(ct);
    if (name && ct[name] && typeof ct[name] === "object") return ct[name];
    if (name) console.warn("Container '" + name + "' not found — using first.");
    return (keys.length && typeof ct[keys[0]] === "object") ? ct[keys[0]] : {};
}

function _getContainerBlocks(c) {
    if (!c || typeof c !== "object") return {};
    const blocks = (c.blocks && typeof c.blocks === "object") ? c.blocks : {};
    return {
        body: blocks.body || c.body || {},
        text: blocks.text || c.text || {},
        reference: blocks.reference || blocks.title || c.reference || c.title || {},
        translation: blocks.translation || c.translation || {},
        verse_num: blocks.verse_num || c.verse_num || {},
    };
}

function _authoredBlock(c, name) {
    // Absence is meaningful once a theme splits into containers: a citation
    // panel that declares only `reference` must not inherit the verse.
    // `_getContainerBlocks` fills every key with `{}`, so presence has to be
    // read from the raw container rather than from the normalized map.
    if (!c || typeof c !== "object") return null;
    const blocks = (c.blocks && typeof c.blocks === "object") ? c.blocks : null;
    let b = blocks ? blocks[name] : null;
    if (b == null) b = c[name];
    if (b == null && name === "reference") {
        b = (blocks && blocks.title) || c.title;
    }
    return (b && typeof b === "object") ? b : null;
}

let _currentTheme = null;
let _currentContainers = [];
let _currentAllContainers = [];
let _currentEmpty = null;

// The one converter from a stored `canvas.background` value to a CSS paint.
// The Designer preview and the OBS renderer both come through here, so
// "none"/"transparent", plain colours and gradients can never diverge between
// what the operator edits and what OBS shows.
function resolveBackground(value) {
    if (value === null || value === undefined) return "transparent";
    const text = String(value).trim();
    if (!text) return "transparent";
    const low = text.toLowerCase();
    if (low === "none" || low === "transparent") return "transparent";
    return text;
}

// Sizes and paints the canvas, then scales the whole canvas uniformly into
// the surface it is shown on. `canvas.fit` no longer exists: the canvas always
// behaves the way "contain" used to (and the way the Designer preview always
// did) — centred with letter/pillarbox bars, never cropped.
function applyCanvas(canvas) {
    const stg = document.getElementById("stage");
    if (!stg) return;
    const cw = (canvas && canvas.width) || 1920;
    const ch = (canvas && canvas.height) || 1080;
    stg.style.width = cw + "px";
    stg.style.height = ch + "px";
    stg.style.background = resolveBackground(canvas && canvas.background);

    if (typeof window === "undefined" || !window.innerWidth || !window.innerHeight) return;

    // One rule on every surface: contain the whole canvas, letterbox or
    // pillarbox the rest. The surface's shape never reshapes the canvas, and
    // the Designer stage, the in-app panes and the external display all come
    // through here. (The panes are already 16:9 widgets; no special case.)
    const boxW = window.innerWidth;
    const boxH = window.innerHeight;
    const scale = Math.min(boxW / cw, boxH / ch);
    const left = (window.innerWidth - cw * scale) / 2;
    const top = (window.innerHeight - ch * scale) / 2;
    stg.style.transformOrigin = "0 0";
    stg.style.transform = "translate(" + left + "px, " + top + "px) scale(" + scale + ")";
}

if (typeof window !== "undefined" && window.addEventListener) {
    window.addEventListener("resize", function () {
        if (_currentTheme && _currentTheme.canvas) {
            applyCanvas(_currentTheme.canvas);
        }
    });
}

let _deckTextSize = null;
let _currentSlideFormat = null;

function applyTheme(theme, slideFormat) {
    if (!theme) return;
    // S4a2: the fit cache is cleared on a theme change, not on re-render.
    const _prevTheme = _currentTheme;
    _currentTheme = theme;
    if (_prevTheme !== theme) _clearFitCache();
    resetTheme();
    const root = document.documentElement;

    if (theme.canvas) {
        applyCanvas(theme.canvas);
    }

    let containers = [];
    if (Array.isArray(theme.containers)) {
        containers = theme.containers.filter(c => c && typeof c === "object" && c.visible !== false)
                                     .sort((a, b) => (a.layer || 0) - (b.layer || 0));
    } else if (theme.containers && typeof theme.containers === "object" && _isNewContainers(theme.containers)) {
        containers = Object.values(theme.containers).filter(c => c && typeof c === "object" && c.visible !== false);
    }
    // The scene pass needs every container, hidden ones included: a tie to a
    // hidden container still has geometry (only painting is skipped).
    let allContainers = [];
    if (Array.isArray(theme.containers)) {
        allContainers = theme.containers.filter(c => c && typeof c === "object");
    } else if (theme.containers && typeof theme.containers === "object") {
        allContainers = Object.values(theme.containers).filter(c => c && typeof c === "object");
    }
    const scene = _resolveScene(allContainers,
                                (theme.canvas && theme.canvas.width) || 1920,
                                (theme.canvas && theme.canvas.height) || 1080,
                                null, theme.groups);
    _sceneRects = scene.rects;
    _sceneErrors = scene.errors;
    _currentContainers = containers;
    _currentAllContainers = allContainers;

    const cont = themeContainer(theme);
    const blocks = _getContainerBlocks(cont);
    const isCont = cont && (cont.blocks || cont.position || cont.id || typeof cont.text === "object" || typeof cont.body === "object");
    const c = isCont ? cont : (theme.container || {});
    const t = (blocks.text && Object.keys(blocks.text).length > 0) ? blocks.text : (theme.text || {});
    const r = (blocks.reference && Object.keys(blocks.reference).length > 0) ? blocks.reference : (theme.reference || {});
    const tr = (blocks.translation && Object.keys(blocks.translation).length > 0) ? blocks.translation : (theme.translation || {});
    const b = (blocks.body && Object.keys(blocks.body).length > 0) ? blocks.body : (theme.body || {});

    const canvasW = (theme.canvas && theme.canvas.width) || 1920;
    const canvasH = (theme.canvas && theme.canvas.height) || 1080;

    // Container
    if (c.container_background) root.style.setProperty("--rc-container-bg", c.container_background);
    if (c.background)        root.style.setProperty("--rc-border-fill", c.background);
    if (c.border) {
        let bVal = c.border;
        if (typeof bVal === "object" && bVal) {
            const bw = bVal.width != null ? bVal.width : 1;
            bVal = bw + "px " + (bVal.style || "solid") + " " + (bVal.color || "#ffffff");
        }
        // "none" is a real value: leaving the variable unset would fall back
        // to the stylesheet's 1px glass border.
        if (bVal) root.style.setProperty("--rc-container-border", bVal);
    }
    // Per-side declarations cannot ride a single border custom property, so
    // the ring is painted by the container's border layer (see
    // `_applyContainerPaint`). The variables stay for the legacy absolute
    // `#ct-*` panels, which have no layer of their own.
    if (c.border_radius != null) {
        const br = _resolveLength(c.border_radius, canvasW);
        root.style.setProperty("--rc-border-radius", br != null ? (br + "px") : String(c.border_radius));
    } else if (typeof c.border === "object" && c.border && c.border.radius != null) {
        root.style.setProperty("--rc-border-radius", c.border.radius + "px");
    }
    if (c.box_shadow) {
        let bsVal = c.box_shadow;
        if (typeof bsVal === "object" && bsVal) {
            bsVal = (bsVal.inset ? "inset " : "") + (bsVal.x || 0) + "px " + (bsVal.y || 0) + "px " + (bsVal.blur || 0) + "px " + (bsVal.spread || 0) + "px " + (bsVal.color || "rgba(0,0,0,0.5)");
        }
        root.style.setProperty("--rc-container-shadow", bsVal);
    }
    if (c.backdrop_filter)   root.style.setProperty("--rc-backdrop-filter", c.backdrop_filter);
    if (c.padding)           root.style.setProperty("--rc-padding", c.padding);
    // The assigned rectangle is authoritative. The stylesheet used to cap a
    // container at 80 % of the canvas and raise it to 60 %, which silently
    // resized (and clipped) an authored 1920×1080 or a 600 px panel; min/max
    // now come only from the theme.
    container.style.maxWidth = _paintLength(c.max_width, canvasW, "none");
    if (c.width != null)     root.style.setProperty("--rc-width", typeof c.width === "number" ? (c.width + "px") : c.width);
    if (c.height != null)    root.style.setProperty("--rc-height", typeof c.height === "number" ? (c.height + "px") : c.height);
    if (c.display)           root.style.setProperty("--rc-container-display", c.display);
    if (c.flex_direction)    root.style.setProperty("--rc-container-flex-direction", c.flex_direction);
    if (c.justify_content)   root.style.setProperty("--rc-container-justify-content", c.justify_content);
    if (c.align_items)       root.style.setProperty("--rc-container-align-items", c.align_items);

    container.style.position = "";
    container.style.left = "";
    container.style.top = "";
    if (c.position || (typeof c.x === "number" && typeof c.y === "number")) {
        let w = _resolveLength(c.width, canvasW);
        let h = _resolveLength(c.height, canvasH);
        if (w == null) w = canvasW;
        if (h == null) h = canvasH;
        if (c.position && (c.position.canvas || c.position.edge)) {
            // A pinned box is placed by the size it is painted at.
            const maxW = _resolveLength(c.max_width, canvasW);
            const maxH = _resolveLength(c.max_height, canvasH);
            if (maxW != null && w > maxW) w = maxW;
            if (maxH != null && h > maxH) h = maxH;
        }

        if (c.position) {
            const p = _sceneRect(c)
                || _computePosition(c.position, w, h, canvasW, canvasH);
            container.style.position = "absolute";
            container.style.left = p.left + "px";
            container.style.top = p.top + "px";
            if (p.width) container.style.width = p.width + "px";
            if (p.height) container.style.height = p.height + "px";
        } else if (typeof c.x === "number" && typeof c.y === "number") {
            container.style.position = "absolute";
            container.style.left = c.x + "px";
            container.style.top = c.y + "px";
        }
    }
    if (c.layer != null) container.style.zIndex = c.layer;
    if (c.opacity != null) container.style.opacity = c.opacity;
    if (c.overflow) container.style.overflow = c.overflow;
    // `height` stays "auto" (spec §4.2). The stylesheet only reads
    // --rc-width/--rc-height, so without these inline writes the panel
    // collapses to its content height (360px instead of the authored 860px).
    if (c.max_height != null) {
        const mxh = _resolveLength(c.max_height, canvasH);
        container.style.maxHeight = mxh != null ? (mxh + "px") : "";
    } else {
        container.style.maxHeight = "";
    }

    // Body
    const valign = b.valign || (b.vertical_align ? (b.vertical_align.includes("start") ? "top" : b.vertical_align.includes("end") ? "bottom" : "center") : null);
    const jc = valign === "top" ? "flex-start" : valign === "bottom" ? "flex-end" : "center";
    if (valign) {
        root.style.setProperty("--rc-container-justify-content", jc);
        root.style.setProperty("--rc-vertical-align", jc);
    } else if (b.vertical_align) {
        root.style.setProperty("--rc-vertical-align", b.vertical_align);
    }
    if (b.gap != null) container.style.gap = b.gap + "px";
    // Both paints are applied last; Box padding is applied per rendered
    // container, not through Body Layout.
    _applyContainerPaint(container, c, canvasW);

    // Resolved v2 themes carry no `container.display`/flex keys (those were
    // v1-only): the content stack is the flex box (spec §4.4). Without this
    // the container falls back to `display:block`, body.valign does nothing,
    // and every migrated theme loses its vertical centering.
    const isV2 = theme.schema_version === 2 || theme.schema_version === 3
        || (Array.isArray(theme.containers) && theme.containers.some(
            c2 => c2 && typeof c2 === "object"
                && (c2.blocks || typeof c2.body === "object")));
    const verseContentEl = document.getElementById("verse-content");
    if (isV2) {
        container.style.display = "flex";
        container.style.flexDirection = "column";
        container.style.justifyContent = jc;
        container.style.alignItems = "stretch";
        if (verseContentEl) {
            verseContentEl.style.display = "flex";
            verseContentEl.style.flexDirection = "column";
            verseContentEl.style.alignItems = "stretch";
            if (b.gap != null) verseContentEl.style.gap = b.gap + "px";
        }
    }

    // Text
    if (t.color)        root.style.setProperty("--rc-text-color", t.color);
    if (t.size != null) root.style.setProperty("--rc-text-size", typeof t.size === "number" ? (t.size + "px") : t.size);
    if (t.weight != null) root.style.setProperty("--rc-text-weight", String(t.weight));
    if (t.line_height != null) root.style.setProperty("--rc-text-line-height", String(t.line_height));
    const tOutline = _themeOutline(t);
    if (tOutline) root.style.setProperty("--rc-text-outline", tOutline);
    const tShadowRaw = _textShadowCss(t.text_shadow);
    const shadowIsOutline = !!tOutline
        && _themeOutline({ text_shadow: tShadowRaw }) === tOutline;
    if (!shadowIsOutline) {
        if (tShadowRaw) {
            root.style.setProperty("--rc-text-shadow",
                _shadowIsNone(tShadowRaw) ? "none" : tShadowRaw);
        }
    }
    try { invalidateOutlines(); } catch (e) {}
    if (typeof applyOutlineLayers === "function") applyOutlineLayers();
    if (t.letter_spacing != null) root.style.setProperty("--rc-text-letter-spacing", typeof t.letter_spacing === "number" ? (t.letter_spacing + "px") : t.letter_spacing);
    if (t.margin_bottom != null) root.style.setProperty("--rc-text-margin-bottom", typeof t.margin_bottom === "number" ? (t.margin_bottom + "px") : t.margin_bottom);
    if (t.min_size != null)     root.style.setProperty("--rc-text-min-size", typeof t.min_size === "number" ? (t.min_size + "px") : t.min_size);
    if (t.font_family)  root.style.setProperty("--rc-text-font-family", t.font_family);
    if (t.font_style)   root.style.setProperty("--rc-text-font-style", t.font_style);
    if (t.text_decoration) root.style.setProperty("--rc-text-decoration", t.text_decoration);
    if (t.text_transform) root.style.setProperty("--rc-text-transform", t.text_transform);
    if (t.text_align)   root.style.setProperty("--rc-text-align", t.text_align);
    if (false && verseText) {  // S3: blocks.text.visible ignored
        verseText.style.display = "none";
    }

    // Deck-level slide format overrides (cascade: theme < deck).
    const f = slideFormat || {};
    if (slideFormat !== undefined) {
        _currentSlideFormat = slideFormat;
        _deckTextSize = (f.size_nominal != null) ? f.size_nominal : null;
    }
    if (f.color) root.style.setProperty("--rc-text-color", f.color);
    if (f.size_nominal != null) root.style.setProperty("--rc-text-size", f.size_nominal + "px");
    if (f.size_min != null) root.style.setProperty("--rc-text-min-size", f.size_min + "px");
    if (f.bold === true) root.style.setProperty("--rc-text-weight", "800");
    else if (f.bold === false) root.style.setProperty("--rc-text-weight", "400");
    if (f.italics === true) root.style.setProperty("--rc-text-font-style", "italic");
    else if (f.italics === false) root.style.setProperty("--rc-text-font-style", "normal");
    if (f.case === "upper") root.style.setProperty("--rc-text-transform", "uppercase");
    else if (f.case === "lower") root.style.setProperty("--rc-text-transform", "lowercase");
    else if (f.case === "origin") root.style.setProperty("--rc-text-transform", "none");
    const fdeco = [];
    if (f.underline === true) fdeco.push("underline");
    if (f.strike === true) fdeco.push("line-through");
    if (fdeco.length) root.style.setProperty("--rc-text-decoration", fdeco.join(" "));
    else if (f.underline === false || f.strike === false) root.style.setProperty("--rc-text-decoration", "none");
    if (f.align) root.style.setProperty("--rc-text-align", f.align);
    if (f.spacing != null) root.style.setProperty("--rc-text-line-height", String(f.spacing));
    if (f.dir) root.style.setProperty("--rc-text-direction", f.dir);
    const deckOutline = (f.outline && f.outline !== "none") ? f.outline
                        : (f.outline === "none" ? "none" : null);
    if (deckOutline) root.style.setProperty("--rc-text-outline-value", deckOutline);
    else root.style.removeProperty("--rc-text-outline-value");
    if (f.shadow === "none" || f.shadow === "off") {
        root.style.setProperty("--rc-text-shadow", "none");
    } else if (f.shadow) {
        const ds = _parseShadow(f.shadow);
        if (ds && ds !== "none") root.style.setProperty("--rc-text-shadow", _shadowRing(ds));
    }
    if (f.font) root.style.setProperty("--rc-text-font-family", "'" + String(f.font).replace(/'/g, "") + "'");

    // Reference
    if (r.color)        root.style.setProperty("--rc-ref-color", r.color);
    if (r.size != null) root.style.setProperty("--rc-ref-size", typeof r.size === "number" ? (r.size + "px") : r.size);
    if (r.weight != null) root.style.setProperty("--rc-ref-weight", String(r.weight));
    if (r.text_transform) root.style.setProperty("--rc-ref-text-transform", r.text_transform);
    if (r.letter_spacing != null) root.style.setProperty("--rc-ref-letter-spacing", typeof r.letter_spacing === "number" ? (r.letter_spacing + "px") : r.letter_spacing);
    if (r.font_family)  root.style.setProperty("--rc-ref-font-family", r.font_family);
    if (r.visible === false && verseRefText) {
        verseRefText.style.display = "none";
    }

    // Translation
    if (tr.color)       root.style.setProperty("--rc-translation-color", tr.color);
    if (tr.margin_left != null) root.style.setProperty("--rc-translation-margin-left", typeof tr.margin_left === "number" ? (tr.margin_left + "px") : tr.margin_left);
    if (tr.visible === false && verseRefTranslation) {
        verseRefTranslation.style.display = "none";
    }

    // Placement
    const verseContent = document.getElementById("verse-content");
    if (verseContent && verseRef && verseText) {
        if (r.position === "above_verse" && typeof verseContent.insertBefore === "function") {
            verseContent.insertBefore(verseRef, verseText);
        } else if (typeof verseContent.appendChild === "function") {
            verseContent.appendChild(verseRef);
        }
    }
    if (verseRef && verseRefTranslation && verseRefText) {
        if (tr.position === "left_of_reference" && typeof verseRef.insertBefore === "function") {
            verseRef.insertBefore(verseRefTranslation, verseRefText);
        } else if (tr.position === "above_reference") {
            verseRef.style.display = "flex";
            verseRef.style.flexDirection = "column-reverse";
            verseRef.style.alignItems = "center";
            if (typeof verseRef.appendChild === "function") verseRef.appendChild(verseRefTranslation);
        } else if (tr.position === "below_reference") {
            verseRef.style.display = "flex";
            verseRef.style.flexDirection = "column";
            verseRef.style.alignItems = "center";
            if (typeof verseRef.appendChild === "function") verseRef.appendChild(verseRefTranslation);
        } else {
            verseRef.style.display = "";
            verseRef.style.flexDirection = "";
            verseRef.style.alignItems = "";
            if (typeof verseRef.appendChild === "function") verseRef.appendChild(verseRefTranslation);
        }
    }

    // Verse number
    const vn = blocks.verse_num || theme.verse_num || {};
    if (vn.color)        root.style.setProperty("--rc-verse-num-color", vn.color);
    if (vn.font_family)  root.style.setProperty("--rc-verse-num-font-family", vn.font_family);


}

function extractVerseNumber(reference) {
    if (!reference) return null;
    const match = reference.match(/(\d+:\d+)$/);
    if (match) {
        return match[1].split(':').pop();
    }
    return null;
}

// WHAT: drop every cached fit result.
// WHY: a new theme object can change any input to the fit.
// RULES: called on theme identity change, not on a plain re-render.
// INVARIANT: the cache is empty after the call.
// PERF: clears one bounded object; no container traversal.
// SEE: tests/test_s4a2_fit_cache.py.
function _clearFitCache() { _fitCache = {}; }

// ─── Designer preview paint scheduler ──────────────────────────────────────
// Only the in-app preview (window.__RC_PREVIEW) runs through this; OBS still
// applies every payload synchronously. A left-panel edit hands the newest
// theme here: the scheduler paints it on the next animation frame, keeps a
// 60 Hz cadence while edits keep arriving and for a short grace window after
// the last one, then drops to a 1 Hz heartbeat that repaints the latest value
// as a safety net. The dirty flag is the coalescing point — there is no
// debounce, so the newest value always wins and is always painted.
const RC_PREVIEW_GRACE_MS = 500;
const RC_PREVIEW_IDLE_MS = 1000;
const RC_PREVIEW_FRAME_MS = 1000 / 60;

let _rcLiveTheme = null;
let _rcLiveFormat = undefined;
let _rcDirty = false;
let _rcRefreshContainers = false;
let _rcLastChange = 0;
let _rcLastPaint = -Infinity;
let _rcFrame = 0;
let _rcHeartbeat = 0;
let _rcActivePaints = 0;
let _rcIdlePaints = 0;
let _rcIdleTicks = 0;
let _rcPaintSerial = 0;

function _rcPreviewActive() {
    return typeof window !== "undefined" && !!window.__RC_PREVIEW;
}

function _rcClock() {
    return (typeof performance !== "undefined" && performance
        && performance.now) ? performance.now() : Date.now();
}

function _rcPaint() {
    if (_rcLiveTheme === null) return;
    _rcPaintSerial += 1;
    if (typeof window !== "undefined") window._rcPaintSerial = _rcPaintSerial;
    _rcDirty = false;
    _rcLastPaint = _rcClock();
    applyTheme(_rcLiveTheme, _rcLiveFormat);
    if (_rcRefreshContainers && _prevPayload) {
        _renderMultiContainers(_prevPayload);
    }
    _rcRefreshContainers = false;
}

function _rcHeartbeatTick() {
    _rcIdleTicks++;
    if (!_rcPreviewActive()) {
        if (_rcHeartbeat) clearInterval(_rcHeartbeat);
        _rcHeartbeat = 0;
        return;
    }
    // Safety net only: a value whose frame never ran (rAF paused, a dropped
    // tick) is dirty. An unchanged frame is left alone — a redundant
    // applyTheme rebuilds outline layers and would disturb a running
    // right-panel animation.
    if (!_rcDirty) return;
    _rcPaint();
    _rcIdlePaints++;
}

function _rcStartHeartbeat() {
    if (_rcHeartbeat) return;
    _rcHeartbeat = setInterval(_rcHeartbeatTick, RC_PREVIEW_IDLE_MS);
}

function _rcTick() {
    _rcFrame = 0;
    const now = _rcClock();
    // rAF can run at 120 Hz; one paint per 16.7 ms is the ceiling.
    if (_rcDirty && now - _rcLastPaint >= RC_PREVIEW_FRAME_MS - 0.5) {
        _rcPaint();
        _rcActivePaints++;
    }
    if (now - _rcLastChange < RC_PREVIEW_GRACE_MS) {
        _rcFrame = requestAnimationFrame(_rcTick);
        return;
    }
    _rcStartHeartbeat();
}

function _rcWake() {
    _rcLastChange = _rcClock();
    if (_rcHeartbeat) {
        clearInterval(_rcHeartbeat);
        _rcHeartbeat = 0;
    }
    if (!_rcFrame) _rcFrame = requestAnimationFrame(_rcTick);
}

function scheduleThemeApply(theme, slideFormat) {
    if (!theme) return;
    _rcLiveTheme = theme;
    _rcLiveFormat = slideFormat;
    _rcDirty = true;
    if (!_rcPreviewActive()) { _rcPaint(); return; }
    _rcWake();
}

function applyThemeNow(theme, slideFormat) {
    if (!theme) return;
    _rcLiveTheme = theme;
    _rcLiveFormat = slideFormat;
    _rcDirty = false;
    _rcRefreshContainers = true;
    _rcLastChange = _rcClock();
    _rcPaint();
    if (_rcPreviewActive() && !_rcFrame) {
        _rcFrame = requestAnimationFrame(_rcTick);
    }
}

function previewRenderStats() {
    return {
        mode: _rcFrame ? "active" : "idle",
        activePaints: _rcActivePaints,
        idlePaints: _rcIdlePaints,
        idleTicks: _rcIdleTicks,
        dirty: _rcDirty,
        frameMs: Math.round(RC_PREVIEW_FRAME_MS),
        graceMs: RC_PREVIEW_GRACE_MS,
        idleMs: RC_PREVIEW_IDLE_MS,
    };
}

function applyThemeInPlace(theme) {
    // Style/geometry-only Designer edits rebuild the one renderer's geometry
    // from the payload already on screen. When that paint lands is the
    // scheduler's decision: next frame, or now for a release.
    _rcRefreshContainers = true;
    scheduleThemeApply(theme);
}

// WHAT: render one container's content into .verse-text.
// WHY: every container type uses the same inline styles and renderer fitting.
// RULES: t.text_align maps to text-align; truthy slide_format.align wins.
//        justify sets text-align-last=justify; other values restore auto.
//        No stored value changes; content case + inline runs are separate.
// INVARIANT: justify never changes stored geometry or other alignments.
// SEE: tests/test_polish_justify_alignment.py; tests/test_refine_align_direction.py.
function _makeContentEl(c, spec, content, refText) {
    const t = _authoredBlock(c, "text") || {};
    const deck = _currentSlideFormat || {};
    const el = document.createElement(spec.element || "p");
    // INVARIANT: one starting point for every type. h1 and p carry different
    // UA defaults (weight, size, line height); inheriting makes the tag a
    // name only, so two types with the same authored settings measure and
    // fit identically. Authored styles below still win.
    el.style.font = "inherit";
    let textMode = t.text_transform;
    if (deck.case === "upper") textMode = "upper";
    else if (deck.case === "lower") textMode = "lower";
    else if (deck.case === "origin") textMode = "original";
    content = _applyTextCase(content, textMode);
    // One class for every content type: autosize, split animation and the
    // outline pass all target it, whatever the container carries.
    el.className = "verse-text";
    el.setAttribute("data-rc-content", spec.id);
    if (spec.verseNumbers) {
        let html = renderInlineColors(content);
        const vn = (t.verse_num && typeof t.verse_num === "object")
            ? t.verse_num : {};
        const num = (c.show_verse_numbers === false || vn.visible === false)
            ? "" : extractVerseNumber(refText);
        if (num && (vn.mode || "inline") === "inline") {
            html = '<span class="verse-num"' + _verseNumAttrs(vn, "#cccccc")
                + '>' + num + '</span> ' + html;
        }
        el.innerHTML = html;
    } else {
        // Newlines are breaks for every type, not just verse.
        _setPlainText(el, content);
    }
    if (t.color) el.style.color = t.color;
    if (t.size != null) {
        el.dataset.rcAuthoredSize = String(t.size);
        el.style.fontSize = typeof t.size === "number" ? (t.size + "px") : t.size;
    }
    if (t.weight != null) el.style.fontWeight = String(t.weight);
    if (t.font_family) el.style.fontFamily = t.font_family;
    if (t.line_height != null) el.style.lineHeight = String(t.line_height);
    if (t.letter_spacing != null) el.style.letterSpacing = typeof t.letter_spacing === "number" ? (t.letter_spacing + "px") : t.letter_spacing;
    if (t.text_align) el.style.textAlign = t.text_align;
    if (t.text_transform) el.style.textTransform = _textTransformCss(t.text_transform);
    const tShadow = _textShadowCss(t.text_shadow);
    if (tShadow && tShadow !== "none") el.style.textShadow = tShadow;
    if (t.word_spacing != null) el.style.wordSpacing = typeof t.word_spacing === "number" ? (t.word_spacing + "px") : t.word_spacing;
    if (t.font_style) el.style.fontStyle = t.font_style;
    if (t.text_decoration && t.text_decoration !== "none") el.style.textDecoration = t.text_decoration;
    if (t.direction) {
        el.style.direction = t.direction;
        if (t.direction === "rtl") el.style.unicodeBidi = "embed";
    }
    if (t.max_lines != null) {
        // §4.3: clamp rendered lines. -webkit-box is the only cross-Chromium
        // line clamp and OBS's renderer anyway.
        el.style.display = "-webkit-box";
        el.style.webkitBoxOrient = "vertical";
        el.style.webkitLineClamp = String(t.max_lines);
        el.style.overflow = "hidden";
    }

    // Deck-level slide_format overrides the same rendered text as theme
    // blocks.  These are renderer styles, never payload-content rewrites.
    if (deck.color) el.style.color = deck.color;
    if (deck.bold === true) el.style.fontWeight = "800";
    else if (deck.bold === false) el.style.fontWeight = "400";
    if (deck.italics === true) el.style.fontStyle = "italic";
    else if (deck.italics === false) el.style.fontStyle = "normal";
    if (deck.font) el.style.fontFamily = "'" + String(deck.font).replace(/'/g, "") + "'";
    if (deck.align) el.style.textAlign = deck.align;
    // INTENDED: Justify stretches wrapped lines only. The last line keeps its
    // normal start alignment (operator decision), so text-align-last is auto.
    // SEE: tests/test_polish_justify_alignment.py
    //      ::test_justify_last_line_is_not_stretched.
    el.style.textAlignLast = "auto";
    if (deck.spacing != null) el.style.lineHeight = String(deck.spacing);
    if (deck.dir) {
        el.style.direction = deck.dir;
        if (deck.dir === "rtl") el.style.unicodeBidi = "embed";
    }
    if (deck.case === "upper") el.style.textTransform = "uppercase";
    else if (deck.case === "lower") el.style.textTransform = "lowercase";
    else if (deck.case === "origin") el.style.textTransform = "none";
    const deckDecorations = [];
    if (deck.underline === true) deckDecorations.push("underline");
    if (deck.strike === true) deckDecorations.push("line-through");
    if (deckDecorations.length) el.style.textDecoration = deckDecorations.join(" ");
    else if (deck.underline === false || deck.strike === false) el.style.textDecoration = "none";
    if (deck.shadow === "none" || deck.shadow === "off") {
        el.style.textShadow = "none";
    } else if (deck.shadow) {
        const ds = _parseShadow(deck.shadow);
        if (ds && ds !== "none") el.style.textShadow = _shadowRing(ds);
    }
    return el;
}

// The shared mat: the smallest rectangle covering every visible member of the
// group (root included), grown by the optional group padding, painted once
// beneath them with the root's own Container bg / Border / Shadow / Backdrop.
function _paintGroupMat(root, memberIds, scene, canvasW) {
    const rects = scene.rects || {};
    const byId = scene.byId || {};
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;
    let layer = null;
    memberIds.forEach(id => {
        const rect = rects[id];
        if (!rect) return;
        minX = Math.min(minX, rect.left);
        minY = Math.min(minY, rect.top);
        maxX = Math.max(maxX, rect.left + rect.width);
        maxY = Math.max(maxY, rect.top + rect.height);
        const value = Number((byId[id] || {}).layer);
        if (!isNaN(value)) layer = (layer == null) ? value : Math.min(layer, value);
    });
    if (minX === Infinity) return null;
    const pad = _groupPaddingFor(root);
    const el = document.createElement("div");
    el.id = "rc-group-" + root.id;
    el.className = "rc-group-mat rc-container";
    el.setAttribute("aria-hidden", "true");
    el.style.display = "block";
    el.style.position = "absolute";
    el.style.left = (minX - pad) + "px";
    el.style.top = (minY - pad) + "px";
    el.style.width = (maxX - minX + pad * 2) + "px";
    el.style.height = (maxY - minY + pad * 2) + "px";
    // Directly below its group: half a layer under the lowest member, so it
    // stays under every member and above anything layered before the group.
    el.style.zIndex = String((layer == null ? 0 : layer) - 0.5);
    const stage = document.getElementById("stage") || document.body;
    stage.appendChild(el);
    _groupMats.push(el);
    _applyContainerPaint(el, root, canvasW);
    const shadow = el.__rcBorderShadow;
    if (shadow) shadow.style.zIndex = el.style.zIndex;
    return el;
}


// A group's own frame: fill, border, shadow and backdrop from groups.<trunk>.
// Frames are painted outer-first (lower z) so nested groups sit inside their
// parent and every member paints on top.
function _groupFrameStyle(rootId) {
    const all = (_currentTheme && _currentTheme.groups) || {};
    const value = all[rootId];
    return (value && typeof value === "object") ? value : {};
}

function _nestedGroups(scene) {
    const byId = scene.byId || {};
    const children = {};
    Object.keys(byId).forEach(function (id) {
        const edge = _tieEdge(byId[id].position);
        // Ties absolute: a group-tie branch is not a member of the
        // target group, so it never joins its frame or subtree here.
        if (edge && (edge.targetKind || "container") !== "group"
                && byId[String(edge.target)]) {
            const target = String(edge.target);
            (children[target] = children[target] || []).push(id);
        }
    });
    const found = {};
    Object.keys(byId).forEach(function (cid) {
        if (!(children[cid] || []).length) return;
        const members = [];
        const seen = {};
        const stack = [cid];
        while (stack.length) {
            const node = stack.pop();
            if (seen[node]) continue;
            seen[node] = true;
            members.push(node);
            (children[node] || []).forEach(function (child) {
                stack.push(child);
            });
        }
        found[cid] = members;
    });
    return found;
}

function _hasGroupPaint(style) {
    return !!(style.fill || style.border || style.shadow || style.backdrop);
}

function _paintGroupFrame(rootId, members, scene, canvasW, depth) {
    const rects = scene.rects || {};
    const byId = scene.byId || {};
    const style = _groupFrameStyle(rootId);
    const root = byId[rootId] || {};
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    let layer = null;
    members.forEach(function (id) {
        const rect = rects[id];
        if (!rect) return;
        minX = Math.min(minX, rect.left);
        minY = Math.min(minY, rect.top);
        maxX = Math.max(maxX, rect.left + rect.width);
        maxY = Math.max(maxY, rect.top + rect.height);
        const value = Number((byId[id] || {}).layer);
        if (!isNaN(value)) layer = (layer == null) ? value : Math.min(layer, value);
    });
    if (minX === Infinity) return null;
    const pad = _groupPaddingFor(root, style);
    const el = document.createElement("div");
    el.id = "rc-group-frame-" + rootId;
    el.className = "rc-group-frame rc-container";
    el.setAttribute("aria-hidden", "true");
    // display.html hides .rc-container by default; the frame is paint-only
    // and has no block content to re-enable it.
    el.style.display = "block";
    el.style.position = "absolute";
    el.style.left = (minX - pad) + "px";
    el.style.top = (minY - pad) + "px";
    el.style.width = (maxX - minX + pad * 2) + "px";
    el.style.height = (maxY - minY + pad * 2) + "px";
    el.style.zIndex = String((layer == null ? 0 : layer) - 2 + depth);
    const stage = document.getElementById("stage") || document.body;
    stage.appendChild(el);
    _groupMats.push(el);
    const fill = (style.fill == null) ? "transparent" : style.fill;
    _applyContainerPaint(el, {
        container_background: fill,
        background: fill,
        border: (style.border == null) ? "none" : style.border,
        box_shadow: (style.shadow == null) ? "none" : style.shadow,
        border_shadow: "none",
        backdrop_filter: (style.backdrop == null) ? "none" : style.backdrop,
        border_padding: 0,
        border_radius: 0,
        opacity: (style.opacity == null) ? 1 : style.opacity
    }, canvasW);
    return el;
}


// WHAT: write plain text into an element with real line breaks.
// WHY: textContent keeps newline characters but CSS collapses them to one
//      space, so a multi-line slide rendered as one line. The verse path
//      already turns them into <br/> (renderInlineColors); this gives every
//      other content type the same rendered result without parsing markup.
// RULES: split on \r\n, \n or \r; one <br> between parts; no HTML.
// INVARIANT: the visible characters are exactly the input, in order.
// SEE: docs/POLISH_newlines.md; tests/test_polish_newlines.py.
function _setPlainText(el, text) {
    const parts = String(text == null ? "" : text).split(/\r\n|\n|\r/);
    el.textContent = "";
    parts.forEach(function (part, index) {
        if (index) el.appendChild(document.createElement("br"));
        el.appendChild(document.createTextNode(part));
    });
}

// WHAT: lift the max_lines crop for the duration of a fit.
// WHY: autosize must see the whole text (grow the box, shrink the font)
//      before Max lines finally crops it. A clamp caps the measured height,
//      so a clamped element always looks like it fits.
// RULES: returns the exact inline styles to restore; no-op without a clamp.
// INVARIANT: restore writes back what lift read, so the visible crop is
//            unchanged by fitting.
// SEE: docs/POLISH_max_lines_autosize.md;
//      tests/test_polish_max_lines_autosize.py.
function _liftLinesClamp(el) {
    const saved = {display: el.style.display,
                   orient: el.style.webkitBoxOrient,
                   clamp: el.style.webkitLineClamp,
                   overflow: el.style.overflow};
    if (el.style.webkitLineClamp) {
        el.style.display = "";
        el.style.webkitBoxOrient = "";
        el.style.webkitLineClamp = "";
        el.style.overflow = "";
    }
    return saved;
}

// WHAT: put the max_lines crop back after a fit.
// WHY: the clamp is a rendering decision, not part of the measured need.
// RULES: restores all four inline styles exactly.
// INVARIANT: idempotent with the saved state from _liftLinesClamp.
// SEE: docs/POLISH_max_lines_autosize.md.
function _restoreLinesClamp(el, saved) {
    el.style.display = saved.display;
    el.style.webkitBoxOrient = saved.orient;
    el.style.webkitLineClamp = saved.clamp;
    el.style.overflow = saved.overflow;
}

// WHAT: horizontal text overflow of one element, in layout px.
// WHY: a run with no break opportunity overflows sideways without growing
//      the line box, so a height-only fit measure says it fits.
// RULES: union of the text's Range rects, normalized by the stage scale;
//        scrollWidth fallback; 0 when nothing can be measured.
// INVARIANT: pure read, no style writes, and no content type is consulted.
// PERF: one Range per measure, only while a fit is already running.
// SEE: docs/A4_autosize.md; tests/test_a4_autosize_types.py.
function _hOverflowPx(el) {
    if (!el) return 0;
    try {
        if (document.createRange) {
            const range = document.createRange();
            range.selectNodeContents(el);
            const boxes = range.getClientRects();
            if (boxes && boxes.length) {
                let min = Infinity, max = -Infinity;
                for (let i = 0; i < boxes.length; i++) {
                    min = Math.min(min, boxes[i].left);
                    max = Math.max(max, boxes[i].right);
                }
                const scale = _ocScale(el) || 1;
                return Math.max(0, (max - min) / scale - el.clientWidth);
            }
        }
    } catch (e) {}
    return Math.max(0, (el.scrollWidth || 0) - (el.clientWidth || 0));
}

// WHAT: the usable text height of a panel, excluding its vertical padding.
// WHY: autosize measures text against the space inside the box, not the border.
// RULES: never below 1 px, so a zero-height box cannot divide by zero.
// INVARIANT: a pure read of one element; same element gives the same target.
// PERF: one getComputedStyle read, no writes, no layout loop.
// SEE: tests/test_s4a1_height_growth.py.
function _panelFitTarget(el) {
    const cs = getComputedStyle(el);
    const pad = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
    return Math.max(1, el.clientHeight - pad);
}

// WHAT: true only when the container has an explicit autosize key set true.
// WHY: growth is opt-in and independent of font autosize (S6b, S7a).
// RULES: absent key means off; booleans are used as-is; string "true" is accepted.
// INVARIANT: no inference from max_width or max_height; no file rewrite.
// INTENDED: S7a growth ignores text Autosize (tests/test_s7a_growth_overlay.py).
// SEE: docs/theme_file_reference.md:1118; tests/test_s4a2_old_file_guard.py;
//       tests/test_polish_autosize_characterization.py::test_char_container_growth_is_independent.
function _containerAutosizeOn(c) {
    // S6b: container autosize is an explicit key. Absent means OFF. No
    // effective-from-max inference. (_effectiveContainerAutosize removed.)
    if (!c || typeof c !== "object") return false;
    if (!Object.prototype.hasOwnProperty.call(c, "autosize")) return false;
    const v = c.autosize;
    if (typeof v === "boolean") return v;
    if (typeof v === "string") return v.trim().toLowerCase() === "true";
    return !!v;
}

// WHAT: shrink the font just enough to fit, never below minPx.
// WHY: a long verse must stay readable at the shrink floor.
// RULES: at most 12 probes and 0.5 px tolerance; the final applied value is floored.
// INVARIANT: monotone non-increasing search; same inputs give the same font.
// PERF: bounded; reached only after a failed fit.
// SEE: docs/theme_file_reference.md:1146-1148.
function _fitFontDown(setFont, fits, minPx, nominalPx) {
    // S4a1: bounded font search. At most 12 probes, 0.5 px tolerance.
    setFont(minPx);
    if (!fits()) return minPx;
    let lo = minPx, hi = nominalPx, steps = 0;
    while (hi - lo > 0.5 && steps < 12) {
        const mid = (lo + hi) / 2;
        setFont(mid);
        if (fits()) lo = mid; else hi = mid;
        steps++;
    }
    setFont(Math.floor(lo));
    return lo;
}

// WHAT: the resolved max_width and max_height that cap container growth.
// WHY: an unset max means the canvas is the bound (S9).
// RULES: null or absent resolves to the canvas extent on that axis.
// INVARIANT: no stored value is modified.
// SEE: docs/theme_file_reference.md:1117.
function _containerGrowLimits(c, canvasW, canvasH) {
    // S9: a missing max is the canvas (the existing rule).
    let maxW = _resolveLength(c && c.max_width, canvasW);
    let maxH = _resolveLength(c && c.max_height, canvasH);
    if (maxW == null) maxW = canvasW;
    if (maxH == null) maxH = canvasH;
    return {maxW: maxW, maxH: maxH};
}

// WHAT: the container growth order, defaulting to height-first.
// WHY: the operator chooses which axis moves first at a given font size.
// RULES: only width-first and keep-ratio are accepted; anything else is height-first.
// INVARIANT: a derived read, never a file rewrite.
// SEE: tests/test_s9_container_keys.py; docs/theme_file_reference.md:1119.
function _containerGrowOrder(c) {
    const value = (c && c.grow_order != null) ? String(c.grow_order) : "";
    if (value === "width-first" || value === "keep-ratio") return value;
    return "height-first";
}

// WHAT: an authored length resolved to px, or the full extent when absent.
// WHY: a missing width or height means the natural full canvas span.
// RULES: falls back to the extent, not to a stored value.
// INVARIANT: pure function of value and extent.
function _nominalLength(value, extent) {
    const resolved = _resolveLength(value, extent);
    return resolved == null ? extent : resolved;
}


// WHAT: clamp a number to a closed range, treating invalid input as low.
// WHY: Box values, rendered insets and content sizes can never be negative
//       or exceed their declared pixel bound.
// RULES: non-finite values return low; endpoints are inclusive.
// INVARIANT: pure function; result is always between low and high.
// SEE: tests/test_refine_box.py.
function _clampPx(value, low, high) {
    const n = Number(value);
    if (!isFinite(n)) return low;
    return Math.max(low, Math.min(high, n));
}

// WHAT: the px-per-em reference for Box margins on one container.
// WHY: px or em margins must clamp after conversion to rendered px.
// RULES: numeric and px sizes are used directly; em uses authored size;
//       missing sizes use 40 px; result is at least 1 px.
// INVARIANT: pure read; stored size is never changed.
// SEE: docs/theme_file_reference.md:906.
function _boxEmRefPx(c, canvasH) {
    const t = _authoredBlock(c, "text") || {};
    const raw = t.size == null ? 40 : t.size;
    if (typeof raw === "number") return Math.max(1, raw);
    const text = String(raw).trim();
    const px = text.match(/^(-?\d+(?:\.\d+)?)px$/i);
    if (px) return Math.max(1, parseFloat(px[1]));
    const em = text.match(/^(-?\d+(?:\.\d+)?)em$/i);
    if (em) return Math.max(1, parseFloat(em[1]) * 16);
    const resolved = _resolveLength(raw, canvasH);
    return Math.max(1, resolved == null ? 40 : resolved);
}

// WHAT: one Box margin value converted to rendered px.
// WHY: per-side margins inset the painted rect without changing scene geometry.
// RULES: accepts px, em, bare numbers or blank; unknown values render 0;
//       output clamps to 0..200 px.
// INVARIANT: pure conversion; no DOM or stored value is written.
// SEE: tests/test_refine_box.py::test_margin_side_rect_at_values.
function _boxMarginPx(value, emRefPx) {
    // Box margins are authored in px or em; rendered inset is clamped 0..200 px.
    if (value == null || value === "" || value === "auto" || value === "none") return 0;
    if (typeof value === "number") return _clampPx(value, 0, 200);
    const text = String(value).trim();
    let n;
    const px = text.match(/^(-?\d+(?:\.\d+)?)px$/i);
    if (px) n = parseFloat(px[1]);
    else {
        const em = text.match(/^(-?\d+(?:\.\d+)?)em$/i);
        if (em) n = parseFloat(em[1]) * emRefPx;
        else {
            const bare = text.match(/^-?\d+(?:\.\d+)?$/);
            n = bare ? parseFloat(text) : 0;
        }
    }
    return _clampPx(n, 0, 200);
}

// WHAT: resolved top, right, bottom and left Box margins in px.
// WHY: renderer and autosize must subtract exactly the same inset on each side.
// RULES: per-side value wins; omitted per-side keys render 0; each side
//       clamps independently to 0..200 px.
// INVARIANT: omitted values render 0.
// SEE: tests/test_refine_box.py.
function _boxInsets(c, emRefPx) {
    const t = _authoredBlock(c, "text") || {};
    return {
        top: _boxMarginPx(t.margin_top, emRefPx),
        right: _boxMarginPx(t.margin_right, emRefPx),
        bottom: _boxMarginPx(t.margin_bottom, emRefPx),
        left: _boxMarginPx(t.margin_left, emRefPx),
    };
}

// WHAT: shrink and shift one outer rect by per-side insets.
// WHY: Box margins inset the drawn box inward without rewriting stored width.
// RULES: left and top move inward; width and height lose both opposite insets;
//       output size clamps at 0; inset values clamp to 0..200 px.
// INVARIANT: zero insets return an equal rect; stored geometry is untouched.
// SEE: tests/test_refine_box.py::test_margin_side_rect_at_values.
function _insetRect(rect, insets) {
    const left = _clampPx(insets.left, 0, 200);
    const top = _clampPx(insets.top, 0, 200);
    const right = _clampPx(insets.right, 0, 200);
    const bottom = _clampPx(insets.bottom, 0, 200);
    return {
        left: (rect.left || 0) + left,
        top: (rect.top || 0) + top,
        width: Math.max(0, (rect.width || 0) - left - right),
        height: Math.max(0, (rect.height || 0) - top - bottom),
    };
}

// WHAT: the painted rect for one container after Box margin insetting.
// WHY: overlay and group frames must read the rendered box, not stored width.
// RULES: returns null for a missing id or rect; no DOM fallback here.
// INVARIANT: `_paintedRects` mirrors the applied left/top/width/height styles.
// SEE: tests/test_refine_box.py::test_multiple_containers_and_content_size_clamps.
function _paintedRect(c) {
    if (!c || c.id == null) return null;
    return _paintedRects[String(c.id)] || null;
}

// WHAT: apply a grown rect to the painted boxes, then re-resolve the scene.
// WHY: growth must move anchors and dependents exactly like a manual resize.
// RULES: stored width and height are never written; every box grown in this
//        render stays grown, so one refit cannot reset another box.
// INVARIANT: the same grown sizes give the same scene rects.
// PERF: one scene resolve per changed box, and zero work while idle.
// SEE: docs/theme_file_reference.md:595,1125; tests/test_s4a2_pin_invariance.py;
//       tests/test_polish_autosize_characterization.py::test_char_growth_never_mutates_theme.
function _repositionAfterSize(c, newW, newH) {
    // S9: the grown rect is a real container size on both axes, so the scene
    // pass places it with the same anchor/tie rules as a manual resize (the
    // pinned edge or point stays put, dependents follow). Every box grown in
    // this render stays grown: _grownSizes holds them all, so one container's
    // re-fit cannot reset another container's width or height.
    // Box margins reduce the painted rect but never rewrite stored geometry.
    const canvasW = (_currentTheme && _currentTheme.canvas
        && _currentTheme.canvas.width) || 1920;
    const canvasH = (_currentTheme && _currentTheme.canvas
        && _currentTheme.canvas.height) || 1080;
    const insets = _boxInsets(c, _boxEmRefPx(c, canvasH));
    const outerW = Math.max(0, Number(newW) || 0)
        + insets.left + insets.right;
    const outerH = Math.max(0, Number(newH) || 0)
        + insets.top + insets.bottom;
    _grownSizes[String(c.id)] = {width: outerW, height: outerH};
    const all = (_currentAllContainers && _currentAllContainers.length)
        ? _currentAllContainers : _currentContainers;
    const list = all.map(function (x) {
        const grow = _grownSizes[String(x.id)];
        if (!grow) return x;
        const copy = Object.assign({}, x);
        copy.width = grow.width;
        copy.height = grow.height;
        return copy;
    });
    const scene = _resolveScene(list, canvasW, canvasH, _currentEmpty,
                                _currentTheme && _currentTheme.groups);
    _sceneRects = scene.rects;
    _sceneErrors = scene.errors;
    _paintedRects = {};
    list.forEach(function (x) {
        const rect = scene.rects[String(x.id)];
        if (!rect) return;
        const key = String(x.id);
        const boxInsets = _boxInsets(x, _boxEmRefPx(x, canvasH));
        const painted = _insetRect(rect, boxInsets);
        _paintedRects[key] = painted;
        const el = document.getElementById("rc-cont-" + x.id);
        if (!el) return;
        el.style.left = painted.left + "px";
        el.style.top = painted.top + "px";
        el.style.width = painted.width + "px";
        el.style.height = painted.height + "px";
    });
    return _paintedRects[String(c.id)] || null;
}

// WHAT: true when the painted scene rect already equals a cached grown size.
// WHY: a render can reset a box to nominal while the element is still grown.
// RULES: 0.5 px tolerance; compares the scene rect, not the element.
// INVARIANT: pure comparison of the cached size and the scene rect.
function _grownMatches(c, w, h) {
    // The element can already be the grown size while the last scene pass went
    // back to nominal (a render resets it). The painted rect is what the
    // overlay reads, so compare the scene, not the element.
    const rect = _paintedRect(c);
    return !!rect && Math.abs(rect.width - w) <= 0.5
        && Math.abs(rect.height - h) <= 0.5;
}

// WHAT: grow a container and shrink its font under the text order, using a cache.
// WHY: long text must fit without rewriting the stored box or losing an edit.
// RULES: keyed on text, painted nominal box, both limits, nominal font, min
//        font, both orders, textAutosize, transform, every computed text
//        style the fit measures with, max_lines, container id, resolved
//        padding and Box margins; cleared on theme change.
// INVARIANT: a cache hit re-applies the cached font and rect; no file change.
// PERF: one keyed lookup; bounded 12-probe searches only on a miss; zero idle work.
// SEE: tests/test_s4a2_fit_cache.py; tests/test_s4a1_height_growth.py;
//       tests/test_polish_autosize_characterization.py::test_char_fit_cache_does_no_repeat_work.
function _fitPanelTextGrow(el, c, t, h1, measure, canvasW, canvasH, minPx,
                           maxPx, maxH, textAutosize) {
    // S9: cached result; the key is the nominal box and both limits, never the
    // painted width, so a Grow order click or a Max width edit can never reuse
    // a stale size. A hit re-applies the font and both axes.
    let nominal = _authoredFontSizePx(el, t, canvasH, null);
    if (_deckTextSize != null && _deckTextSize > 0) nominal = _deckTextSize;
    if (nominal == null) {
        nominal = parseFloat(getComputedStyle(h1).fontSize) || maxPx;
    }
    nominal = Math.min(nominal, maxPx);
    const minFont = Math.min(minPx, nominal);
    const order = (t.autosize_order === "container-first")
        ? "container-first" : "font-first";
    const outerLimits = _containerGrowLimits(c, canvasW, canvasH);
    const canvasHForBox = canvasH;
    const insets = _boxInsets(c, _boxEmRefPx(c, canvasHForBox));
    const outerNominalW = _nominalLength(c && c.width, canvasW);
    const outerNominalH = _nominalLength(c && c.height, canvasH);
    // _fitPanelTextGrowCompute measures the painted rect after Box margins.
    const nominalW = Math.max(0, outerNominalW - insets.left - insets.right);
    const nominalH = Math.max(0, outerNominalH - insets.top - insets.bottom);
    const limits = {
        maxW: Math.max(0, outerLimits.maxW - insets.left - insets.right),
        maxH: Math.max(0, outerLimits.maxH - insets.top - insets.bottom),
    };
    const csFit = getComputedStyle(el);
    const key = [h1.textContent, nominalW, nominalH, limits.maxW, limits.maxH,
                 nominal, minFont, order, _containerGrowOrder(c),
                 textAutosize, t.text_transform, t.max_lines,
                 csFit.fontFamily, csFit.fontWeight, csFit.fontStyle,
                 csFit.lineHeight, csFit.letterSpacing, csFit.wordSpacing,
                 csFit.direction, csFit.textAlign, csFit.whiteSpace,
                 csFit.wordBreak,
                 String(c.id || ""),
                 csFit.paddingTop, csFit.paddingRight, csFit.paddingBottom,
                 csFit.paddingLeft, insets.top, insets.right, insets.bottom,
                 insets.left, h1.style.marginBottom]
        .join("\u0001");
    const cached = _fitCache[key];
    if (cached) {
        h1.style.fontSize = cached.font + "px";
        if (!_grownMatches(c, cached.width, cached.height)
                || Math.abs(el.offsetWidth - cached.width) > 0.5
                || Math.abs(el.offsetHeight - cached.height) > 0.5) {
            _repositionAfterSize(c, cached.width, cached.height);
        }
        return;
    }
    const size = _fitPanelTextGrowCompute(el, c, h1, measure, nominal, minFont,
        order, limits, nominalW, nominalH, textAutosize);
    _fitCache[key] = {
        font: parseFloat(getComputedStyle(h1).fontSize),
        width: size.width,
        height: size.height
    };
}

// WHAT: the smallest width in [w0, wMax] whose text needs no more than target.
// WHY: width growth stops at the first width that fits.
// RULES: bounded to 12 probes and 1 px tolerance; need(w) is non-increasing.
// INVARIANT: the result is inside [w0, wMax].
// PERF: bounded binary search.
function _smallestWidth(needAt, w0, wMax, target) {
    // S9: smallest width in [w0, wMax] whose text needs <= target. Bounded to
    // 12 probes and 1 px tolerance; need(w) is non-increasing in w.
    if (wMax <= w0) return w0;
    if (needAt(w0) <= target) return w0;
    if (needAt(wMax) > target) return wMax;
    let lo = w0, hi = wMax, steps = 0;
    while (hi - lo > 1 && steps < 12) {
        const mid = (lo + hi) / 2;
        if (needAt(mid) <= target) hi = mid; else lo = mid;
        steps++;
    }
    return Math.ceil(hi);
}

// WHAT: compute the grown rect for the container growth order.
// WHY: the operator chooses whether height, width or the ratio moves first.
// RULES: nominal W and H never change; axes clamp to [W,maxW] and [H,maxH];
//        keep-ratio uses limit min(maxW/W, maxH/H), so equal width and max
//        width cannot grow.
// INVARIANT: the result is never smaller than nominal.
// KOSHER-DECIDES: 4. keep-ratio at the limit may still overflow; see
//       docs/POLISH_autosize_interaction.md. Left untouched.
// SEE: docs/theme_file_reference.md:1125-1138;
//       tests/test_polish_autosize_characterization.py::test_char_max_lines_and_keep_ratio_limits.
function _growBox(order, W, H, maxW, maxH, needAt) {
    // S9 model: nominal W/H never change; only the resolved rect grows.
    const clampH = function (value) {
        return Math.max(H, Math.min(maxH, value));
    };
    if (order === "width-first") {
        const w = _smallestWidth(needAt, W, maxW, H);
        const need = needAt(w);
        return {width: w, height: need > H ? clampH(need) : H};
    }
    if (order === "keep-ratio") {
        // s >= 1, w = W*s, h = H*s; ratio derived, never stored.
        const byW = W > 0 ? maxW / W : 1;
        const byH = H > 0 ? maxH / H : 1;
        const limit = Math.max(1, Math.min(byW, byH));
        let s = 1;
        if (needAt(W) > H) {
            if (needAt(W * limit) > H * limit) {
                s = limit;  // at the limit the text overflows
            } else {
                let lo = 1, hi = limit, steps = 0;
                while (hi - lo > 0.0005 && steps < 12) {
                    const mid = (lo + hi) / 2;
                    if (needAt(W * mid) <= H * mid) hi = mid;
                    else lo = mid;
                    steps++;
                }
                s = hi;
            }
        }
        if (s <= 1) return {width: W, height: H};
        // Derive s once, then round one side and derive the other from the
        // exact ratio: independent rounding drifts past 1 px on extreme
        // ratios. The limiting side is floored so a max is never exceeded.
        let w = Math.round(W * s);
        let h = w * H / W;
        if (h > maxH) {
            h = Math.floor(H * s);
            w = h * W / H;
        }
        if (w > maxW) {
            w = Math.floor(W * s);
            h = w * H / W;
        }
        return {width: w, height: h};
    }
    let h = clampH(needAt(W));
    let w = W;
    if (needAt(W) > maxH) {
        w = _smallestWidth(needAt, W, maxW, maxH);
        h = clampH(needAt(w));
    }
    return {width: w, height: h};
}

// WHAT: perform the actual grow or font shrink starting from the nominal box.
// WHY: the search must start at nominal even if the last render left the box grown.
// RULES: the font only shrinks and the box only grows; with textAutosize false
//        the font stays nominal and only the box grows.
// INVARIANT: stored values never change; the same key gives the same result.
// PERF: bounded searches, counted in window._rcFitSearchCount for tests.
// SEE: tests/test_s7a_growth_overlay.py; tests/test_s4a1_height_growth.py;
//       tests/test_polish_autosize_characterization.py::test_char_resize_order_exact_numbers.
function _fitPanelTextGrowCompute(el, c, h1, measure, nominal, minFont,
                                  order, limits, nominalW, nominalH,
                                  textAutosize) {
    // S9: the font only shrinks, the box only grows, and the box grows on both
    // axes by the container's Grow order. The text order decides which moves
    // first; the font never grows back up. The search starts from the nominal
    // box even if the last render left the element grown.
    if (typeof window !== "undefined") {
        window._rcFitSearchCount = (window._rcFitSearchCount || 0) + 1;
    }
    const setFont = function (px) { h1.style.fontSize = px + "px"; };
    const fits = function () { return measure() <= _panelFitTarget(el); };
    if (Math.abs(el.offsetWidth - nominalW) > 0.001) {
        el.style.width = nominalW + "px";
    }
    if (Math.abs(el.offsetHeight - nominalH) > 0.001) {
        el.style.height = nominalH + "px";
    }
    setFont(nominal);
    const back = function () {
        if (!_grownMatches(c, nominalW, nominalH)
                || Math.abs(el.offsetWidth - nominalW) > 0.5
                || Math.abs(el.offsetHeight - nominalH) > 0.5) {
            _repositionAfterSize(c, nominalW, nominalH);
        }
        return {width: nominalW, height: nominalH};
    };
    if (fits()) return back();
    const pad = Math.max(0, el.clientHeight - _panelFitTarget(el));
    const needAt = function (width) {
        if (Math.abs(el.offsetWidth - width) > 0.001) {
            el.style.width = width + "px";
        }
        return measure() + pad;
    };
    const grow = function () {
        const box = _growBox(_containerGrowOrder(c), nominalW, nominalH,
                             limits.maxW, limits.maxH, needAt);
        const w = Math.max(nominalW, box.width);
        const h = Math.max(nominalH, Math.min(limits.maxH, box.height));
        if (!_grownMatches(c, w, h)
                || Math.abs(el.offsetWidth - w) > 0.5
                || Math.abs(el.offsetHeight - h) > 0.5) {
            _repositionAfterSize(c, w, h);
        }
        return {width: w, height: h};
    };
    if (textAutosize === false) return grow();
    if (order === "container-first") {
        grow();
        if (fits()) return {width: el.offsetWidth, height: el.offsetHeight};
        _fitFontDown(setFont, fits, minFont, nominal);
        return {width: el.offsetWidth, height: el.offsetHeight};
    }
    _fitFontDown(setFont, fits, minFont, nominal);
    if (fits()) return back();
    return grow();
}

// WHAT: fit one text block in its container, then hand growth to the grow path.
// WHY: without it a large verse measured far wider than its panel and clipped.
// RULES: text autosize off returns before any shrink; container growth is a
//        separate switch and still runs when text autosize is off; max_lines
//        is lifted for the fit and restored after it, so autosize runs on the
//        whole text and the clamp is only the final crop.
// INVARIANT: a block with no text or no usable target does nothing.
// KOSHER-DECIDES: 1. Two independent autosize switches; see
//       docs/POLISH_autosize_interaction.md. Left untouched.
// SEE: docs/theme_file_reference.md:908,1140-1148; tests/test_s7b_min_model.py;
//       tests/test_polish_autosize_characterization.py::test_char_font_autosize_off_keeps_nominal_font,
//       ::test_char_font_only_shrinks_when_container_autosize_off.
function _fitPanelText(el, c) {
    // §4.2: every panel owns its own autosize. Without this the text renders
    // at the authored size and overflow hides it (a 76px verse measured 1067px
    // in a 780px panel and clipped on both edges).
    const t = _authoredBlock(c, "text");
    if (!t) return;
    const h1 = el.querySelector(".verse-text");
    if (!h1 || !h1.textContent.trim()) return;
    const canvasH = (_currentTheme && _currentTheme.canvas
        && _currentTheme.canvas.height) || 1080;
    const canvasW = (_currentTheme && _currentTheme.canvas
        && _currentTheme.canvas.width) || 1920;
    const minPx = _resolveLength(t.min_size, canvasH) || 4;
    // S6b: the font is ALWAYS nominal Size unless it does not fit; it never
    // exceeds nominal. The legacy ceiling growth path is deleted.
    let maxPx = _authoredFontSizePx(el, t, canvasH, null);
    if (maxPx == null) maxPx = parseFloat(getComputedStyle(h1).fontSize) || 300;
    if (_deckTextSize != null && _deckTextSize > 0) maxPx = _deckTextSize;
    const target = _panelFitTarget(el);
    if (!target || target <= 0) return;
    const ref = el.querySelector(".verse-ref");
    const gap = parseFloat(getComputedStyle(el).rowGap) || 0;
    // S4a1: height growth is opt-in. S8: with Autosize on and no Max height,
    // the canvas is the bound, so a freshly created container grows without
    // the operator having to type a limit first.
    let maxH = _resolveLength(c && c.max_height, canvasH);
    if (maxH == null) maxH = canvasH;
    const measure = function () {
        const margin = parseInt(getComputedStyle(h1).marginBottom) || 0;
        const need = h1.offsetHeight + margin + (ref ? ref.offsetHeight : 0)
            + (ref ? gap : 0);
        // INTENDED: horizontal overflow counts as not fitting at this width.
        // A run with no break opportunity cannot wrap, so its line box never
        // grows and a height-only need would say it fits while it is cut off.
        // The font search then shrinks it and the grow search widens the box,
        // exactly as for wrapped text. No content type is consulted.
        // SEE: docs/A4_autosize.md; tests/test_a4_autosize_types.py.
        const overflow = _hOverflowPx(h1);
        return overflow > 1 ? Math.max(need, Math.max(target, maxH) + 1)
                            : need;
    };
    // Max lines is the FINAL crop, not the fit's input: lift the clamp while
    // the box grows and the font shrinks, then put it back so the operator
    // still sees exactly N lines. SEE: docs/POLISH_max_lines_autosize.md.
    const clamp = _liftLinesClamp(h1);
    try {
        if (_containerAutosizeOn(c)) {
            _fitPanelTextGrow(el, c, t, h1, measure, canvasW, canvasH,
                              t.autosize === false ? maxPx : minPx,
                              maxPx, maxH, t.autosize !== false);
            return;
        }
        if (t.autosize === false) return;
        // S6b: nominal is the cap. If nominal fits, render exactly nominal.
        h1.style.fontSize = maxPx + "px";
        if (measure() <= target) return;
        let lo = Math.min(minPx, maxPx), hi = maxPx;
        while (hi - lo > 0.5) {
            const mid = (lo + hi) / 2;
            h1.style.fontSize = mid + "px";
            if (measure() <= target) lo = mid; else hi = mid;
        }
        h1.style.fontSize = Math.floor(lo) + "px";
    } finally {
        _restoreLinesClamp(h1, clamp);
    }
}

function _invalidatePanelOutlines() {
    if (!_currentContainers) return;
    _currentContainers.forEach(function (c) {
        const root = document.getElementById("rc-cont-" + c.id);
        const h1 = (root && typeof root.querySelector === "function")
            ? root.querySelector(".verse-text") : null;
        if (h1 && h1.dataset && h1.dataset.rcOcSrc !== undefined) {
            h1.innerHTML = h1.dataset.rcOcSrc;
            if (h1.dataset.rcOcW0) {
                h1.classList.add("rc-oc");
                h1.setAttribute("data-rc-oc-w", h1.dataset.rcOcW0);
                h1.setAttribute("data-rc-oc-c", h1.dataset.rcOcC0 || "#000");
            }
            delete h1.dataset.rcOcDone;
        }
    });
}

function _splitConfig(owner) {
    // Accept either a block (`.animation`) or a bare assignment.
    const anim = owner && (owner.animation || owner);
    const split = anim && anim.split;
    if (!split || (split.by !== "line" && split.by !== "word")) return null;
    return split;
}

function _splitAssignment(base, split, index) {
    const extra = index === 0 ? split.first : split.rest;
    const out = Object.assign({}, base, extra || {});
    // `transition` is itself a phase map: merging it shallowly would let a
    // unit that overrides only `out` lose the parent's `in`, contradicting
    // "omitted phases inherit from the parent assignment".
    if (base.transition || (extra && extra.transition)) {
        out.transition = Object.assign({}, base.transition || {},
                                       (extra && extra.transition) || {});
    }
    delete out.split;
    return out;
}

function _splitLook(split, index) {
    const look = split.look || {};
    return index === 0 ? (look.first || null) : (look.rest || null);
}

function _applySplitLook(unit, split, index) {
    const look = _splitLook(split, index);
    if (!look) return;
    const nodes = [unit];
    if (unit.querySelectorAll) {
        unit.querySelectorAll(".rc-split-word").forEach(function (w) {
            nodes.push(w);
        });
    }
    nodes.forEach(function (node) {
        if (look.color) node.style.color = look.color;
        if (look.weight != null) node.style.fontWeight = String(look.weight);
        if (look.font_style) node.style.fontStyle = look.font_style;
        if (look.text_decoration) {
            node.style.textDecoration = look.text_decoration;
        }
        // Opacity multiplies down the tree: setting the line's look on its
        // words as well would paint 0.7 twice (0.49). The unit owns it.
        if (look.opacity != null && node === unit) {
            node.style.opacity = String(look.opacity);
        }
        if (look.letter_spacing != null) {
            node.style.letterSpacing = typeof look.letter_spacing === "number"
                ? look.letter_spacing + "px" : look.letter_spacing;
        }
    });
}

function _unitStyle(node) {
    const cs = getComputedStyle(node.nodeType === 1 ? node : node.parentNode);
    return {
        color: cs.color, fontFamily: cs.fontFamily, fontSize: cs.fontSize,
        fontWeight: cs.fontWeight, fontStyle: cs.fontStyle,
        letterSpacing: cs.letterSpacing,
        textDecoration: cs.textDecorationLine, textShadow: cs.textShadow,
        textTransform: cs.textTransform,
    };
}

function _applyUnitStyle(span, style) {
    span.style.color = style.color;
    span.style.fontFamily = style.fontFamily;
    span.style.fontSize = style.fontSize;
    span.style.fontWeight = style.fontWeight;
    span.style.fontStyle = style.fontStyle;
    span.style.letterSpacing = style.letterSpacing;
    if (style.textDecoration && style.textDecoration !== "none") {
        span.style.textDecoration = style.textDecoration;
    }
    if (style.textShadow && style.textShadow !== "none") {
        span.style.textShadow = style.textShadow;
    }
    if (style.textTransform && style.textTransform !== "none") {
        span.style.textTransform = style.textTransform;
    }
}

function _wrapSplitWords(el) {
    // Flatten the inline run styles onto each word: measured line groups are
    // moved out of their original colour spans, so inheritance must travel
    // with the unit or a two-colour verse would lose its second colour.
    const nodes = [];
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null);
    let n;
    while ((n = walker.nextNode())) nodes.push(n);
    const words = [];
    nodes.forEach(function (node) {
        if (node.parentElement
            && node.parentElement.closest && node.parentElement.closest(".verse-num")) {
            return;
        }
        const text = node.nodeValue || "";
        if (!text.trim()) return;
        const style = _unitStyle(node);
        const parts = text.split(/(\s+)/);
        const frag = document.createDocumentFragment();
        parts.forEach(function (part) {
            if (!part) return;
            if (/^\s+$/.test(part)) {
                frag.appendChild(document.createTextNode(part));
                return;
            }
            const span = document.createElement("span");
            span.className = "rc-split-word";
            span.textContent = part;
            span.style.display = "inline-block";
            _applyUnitStyle(span, style);
            frag.appendChild(span);
            words.push(span);
        });
        node.parentNode.replaceChild(frag, node);
    });
    return words;
}

function _splitLines(el, words) {
    // Group by the browser's own line boxes: autofit and wrapping have
    // already run, so this is the only line count that matches the render.
    const groups = [];
    let group = [];
    let top = null;
    words.forEach(function (w) {
        const t = w.getBoundingClientRect().top;
        if (top === null || Math.abs(t - top) <= 1) {
            group.push(w);
        } else {
            groups.push(group);
            group = [w];
        }
        top = t;
    });
    if (group.length) groups.push(group);

    const verseNum = el.querySelector(".verse-num");
    if (verseNum && verseNum.parentNode) verseNum.parentNode.removeChild(verseNum);
    const lines = groups.map(function (items) {
        const line = document.createElement("span");
        line.className = "rc-split-line";
        line.style.display = "block";
        line.style.textAlign = getComputedStyle(el).textAlign;
        line.setAttribute("data-rc-unit", "1");
        items.forEach(function (w, i) {
            if (i) line.appendChild(document.createTextNode(" "));
            line.appendChild(w);
        });
        return line;
    });
    el.innerHTML = "";
    lines.forEach(function (line) { el.appendChild(line); });
    if (verseNum && lines.length) {
        const first = lines[0];
        first.insertBefore(document.createTextNode(" "), first.firstChild);
        first.insertBefore(verseNum, first.firstChild);
    }
    return lines;
}

const _SPLIT_MAX_UNITS = 400;
const _SPLIT_MAX_DELAY = 2000;

function _splitBlocked(el, anim) {
    if (!el || !anim) return true;
    // Outlines rebuild the text as SVG; a line clamp pins the box; <br>,
    // <sup> and <sub> cannot be represented as uniform word boxes.
    if (el.dataset && (el.dataset.rcOcSrc !== undefined
        || el.dataset.rcOcDone)) return true;
    if (el.style && el.style.webkitLineClamp) return true;
    if (el.querySelector && el.querySelector("br, sup, sub")) return true;
    const anims = (_currentTheme && _currentTheme.animations) || {};
    const split = anim.split;
    const slots = [anim.entry, anim.transition && anim.transition.in];
    if (split) {
        [split.first, split.rest].forEach(function (part) {
            if (!part) return;
            slots.push(part.entry, part.transition && part.transition.in);
        });
    }
    return slots.some(function (slot) {
        const def = _resolveSlotDef(slot, anims, "in");
        return _definitionReveals(def);
    });
}

function _unsplitAll() {
    if (typeof document === "undefined" || !document.querySelectorAll) return;
    document.querySelectorAll("[data-rc-split]").forEach(function (el) {
        // The webfont refit must not tear down units that are mid-animation:
        // a new payload already clears these markers and re-lays out.
        if (el.dataset && el.dataset.rcSplitAnimated) return;
        if (el.dataset && el.dataset.rcSplitSrc !== undefined) {
            el.innerHTML = el.dataset.rcSplitSrc;
        }
        if (el.dataset) {
            delete el.dataset.rcSplit;
            delete el.dataset.rcSplitSrc;
            delete el.dataset.rcSplitUnits;
        }
    });
}

function _layoutSplitUnits(theme) {
    if (!theme || (theme.schema_version !== 2 && theme.schema_version !== 3)) {
        return;
    }
    _animationTargets(theme).forEach(function (t) {
        const split = _splitConfig(t.anim);
        if (!split || !t.el) return;
        const spec = _elementSpec(t.kind);
        if (!spec || !spec.split) return;
        const el = t.el;
        if (el.dataset && el.dataset.rcSplitAnimated) return;
        if (el.dataset && el.dataset.rcSplit
            && el.dataset.rcSplitSrc !== undefined) {
            el.innerHTML = el.dataset.rcSplitSrc;
        }
        if (el.dataset) {
            delete el.dataset.rcSplit;
            delete el.dataset.rcSplitUnits;
        }
        if (_splitBlocked(el, t.anim)) return;
        if (!(el.textContent || "").trim()) return;
        el.dataset.rcSplitSrc = el.innerHTML;
        const words = _wrapSplitWords(el);
        if (!words.length) return;
        if (words.length > _SPLIT_MAX_UNITS) {
            el.innerHTML = el.dataset.rcSplitSrc;
            delete el.dataset.rcSplitSrc;
            return;
        }
        let units = words;
        if (split.by === "line") {
            units = _splitLines(el, words);
        } else {
            units.forEach(function (w) { w.setAttribute("data-rc-unit", "1"); });
        }
        units.forEach(function (unit, index) {
            _applySplitLook(unit, split, index);
        });
        el.dataset.rcSplit = split.by;
        el.dataset.rcSplitUnits = String(units.length);
    });
}

function _runSplitAnimation(el, anim, phase, anims) {
    const split = _splitConfig(anim);
    if (!split) return false;
    const units = Array.from(el.querySelectorAll('[data-rc-unit="1"]'));
    if (!units.length) return false;
    el.dataset.rcSplitAnimated = "1";
    const stagger = split.stagger_ms != null ? split.stagger_ms : 70;
    units.forEach(function (unit, index) {
        const assignment = _splitAssignment(anim, split, index);
        const slot = phase === "entry"
            ? assignment.entry
            : (assignment.transition && assignment.transition.in);
        if (!slot) return;
        const def = _resolveSlotDef(slot, anims, "in");
        if (!def) return;
        // The whole split fits the Duration: a later unit starts later and
        // has only the rest of the time to run.
        const span = Math.max(0, def.duration_ms != null
            ? def.duration_ms : RC_ANIM_DEFAULTS.duration_ms);
        const delay = Math.min(
            span, Math.min(index * stagger, _SPLIT_MAX_DELAY));
        _playElementAnimation(unit, def, {
            kind: "text", phase: phase, start_ms: delay,
        });
    });
    return true;
}

// Live shared-group mats, rebuilt on every render.
let _groupMats = [];

function _autoFitPanels() {
    if (!_currentContainers) return;
    _invalidatePanelOutlines();
    _grownSizes = {};
    _currentContainers.forEach(function (c) {
        const el = document.getElementById("rc-cont-" + c.id);
        if (el && el.style.display !== "none") _fitPanelText(el, c);
    });
    _applyMultiBlockOutlines();
}

function _unpaintedContainer(c) {
    return Object.assign({}, c, {
        container_background: "transparent",
        background: "transparent",
        border: "none",
        border_shadow: "none",
        box_shadow: "none",
        backdrop_filter: "none",
    });
}

function _textTransformCss(mode) {
    if (mode === "upper") return "uppercase";
    if (mode === "lower") return "lowercase";
    if (mode === "title") return "capitalize";
    return "none";
}

// WHAT: apply original, upper, lower, title or sentence case before rendering.
// WHY: case must happen before measuring and fitting, not after.
// RULES: original and unknown modes return source text; case can change breaks.
// INVARIANT: pure function; stored source is never rewritten.
// SEE: tests/test_s7c_chips.py::test_transform_chips_are_exclusive.
function _applyTextCase(text, mode) {
    const raw = String(text == null ? "" : text);
    if (mode === "upper") return raw.toUpperCase();
    if (mode === "lower") return raw.toLowerCase();
    if (mode === "title") {
        return raw.toLowerCase().replace(/(^|\b)(\S)/g,
            function (_m, lead, ch) { return lead + ch.toUpperCase(); });
    }
    if (mode === "sentence") {
        return raw.toLowerCase().replace(/(^|[.!?]\s+)(\S)/g,
            function (_m, lead, ch) { return lead + ch.toUpperCase(); });
    }
    return raw;
}

// WHAT: render every container through one pipeline, then fit and report rects.
// WHY: one-renderer output must match overlay and groups for any container count.
// RULES: _resolveScene supplies outer rects; Box margins inset the painted
//        rect; Box padding adds inside padding; stored geometry is untouched;
//        rendered text alignment incl. justify lives on .verse-text.
// INVARIANT: _sceneRects and _paintedRects match scene and applied painted rects.
// PERF: one scene pass, one keyed render pass and one bounded fit per render.
// SEE: tests/test_s12b_one_pipeline.py; tests/test_refine_box.py.
function _renderMultiContainers(data) {
    const stg = document.getElementById("stage") || document.body;
    if (container) container.style.display = "none";
    _syncBorderShadowVisibility();
    const refText = _payloadReference(data);
    const canvasW = (_currentTheme && _currentTheme.canvas && _currentTheme.canvas.width) || 1920;
    const canvasH = (_currentTheme && _currentTheme.canvas && _currentTheme.canvas.height) || 1080;

    // Mats are rebuilt from scratch every render: deleting a member, deleting
    // the root, or a tie falling back to the canvas can never leave a stale
    // mat behind.
    _groupMats.forEach(function (mat) {
        if (mat && mat.parentElement) mat.parentElement.removeChild(mat);
    });
    _groupMats = [];

    const all = (_currentAllContainers && _currentAllContainers.length)
        ? _currentAllContainers : _currentContainers;
    const empty = {};
    all.forEach(c => {
        if (c.visible === false || _contentIsEmpty(c, data, refText)) {
            empty[String(c.id)] = true;
        }
    });
    _currentEmpty = empty;
    _grownSizes = {};
    _paintedRects = {};
    const scene = _resolveScene(all, canvasW, canvasH, empty,
                                _currentTheme && _currentTheme.groups);
    _sceneRects = scene.rects;
    _sceneErrors = scene.errors;

    const sharedRoot = {};
    const roots = _nestedGroups(scene);
    Object.keys(roots).forEach(rootId => {
        const root = (scene.byId || {})[rootId];
        const members = (roots[rootId] || []).filter(id => !empty[id]);
        if (members.length < 2) return;
        const style = _groupFrameStyle(rootId);
        // A group with its own paint replaces the old shared-background mat;
        // without one the round-7 toggle keeps exactly its old meaning.
        if (_hasGroupPaint(style)) {
            let depth = 0;
            Object.keys(roots).forEach(other => {
                if (other === rootId) return;
                const outer = roots[other] || [];
                if (outer.length > members.length &&
                        members.every(id => outer.indexOf(id) >= 0)) depth++;
            });
            _paintGroupFrame(rootId, members, scene, canvasW, depth);
        } else if (root && root.group_background === true) {
            _paintGroupMat(root, members, scene, canvasW);
            members.forEach(id => { sharedRoot[id] = rootId; });
        }
    });

    _currentContainers.forEach(c => {
        let el = document.getElementById("rc-cont-" + c.id);
        if (!el || !el.parentElement) {
            if (!el) el = document.createElement("div");
            el.id = "rc-cont-" + c.id;
            el.className = "rc-dynamic-container rc-container";
            stg.appendChild(el);
        }
        // Clear is a cloak, not a one-way trip: a container hidden by a
        // previous clear must come back when content renders again.
        el.classList.remove("hidden");
        let w = _resolveLength(c.width, canvasW);
        let h = _resolveLength(c.height, canvasH);
        if (w == null) w = canvasW;
        if (h == null) h = canvasH;
        if (c.position && (c.position.canvas || c.position.edge)) {
            // A pinned box is placed by the size it is painted at.
            const maxW = _resolveLength(c.max_width, canvasW);
            const maxH = _resolveLength(c.max_height, canvasH);
            if (maxW != null && w > maxW) w = maxW;
            if (maxH != null && h > maxH) h = maxH;
        }

        const scenePos = _sceneRect(c)
            || _computePosition(c.position, w, h, canvasW, canvasH);
        const pos = scenePos;
        const canvasWForBox = canvasW;
        const rect = {
            left: pos.left || 0,
            top: pos.top || 0,
            width: pos.width || w,
            height: pos.height || h,
        };
        const paintedPos = _insetRect(
            rect, _boxInsets(c, _boxEmRefPx(c, canvasH)));
        const boxInsets = _boxInsets(c, _boxEmRefPx(c, canvasH));
        el.style.position = "absolute";
        el.style.left = paintedPos.left + "px";
        el.style.top = paintedPos.top + "px";
        el.style.width = paintedPos.width + "px";
        el.style.height = paintedPos.height + "px";
        _paintedRects[String(c.id)] = paintedPos;
        if (c.max_width != null) {
            el.style.maxWidth = Math.max(0, _resolveLength(
                c.max_width, canvasWForBox) - boxInsets.left
                - boxInsets.right) + "px";
        }
        if (c.max_height != null) {
            el.style.maxHeight = Math.max(0, _resolveLength(
                c.max_height, canvasH) - boxInsets.top
                - boxInsets.bottom) + "px";
        }
        if (c.layer != null) el.style.zIndex = c.layer;
        if (c.opacity != null) el.style.opacity = c.opacity;
        if (c.overflow) el.style.overflow = c.overflow;

        // Rebuild from scratch: the border layer is recreated first and the
        // content follows it, so every re-render starts from one known DOM.
        el.innerHTML = "";

        const spec = _contentSpec(c, data);
        const content = _contentFor(c, data, refText);
        if (spec && !spec.boxOnly && !String(content || "").trim()) {
            // Empty content paints nothing at all: no box, no border, no
            // shadow. It is not in the group box either (see `empty` above).
            el.style.display = "none";
            return;
        }

        const b = _authoredBlock(c, "body") || {};
        el.style.display = "flex";
        el.style.flexDirection = "column";
        const valign = b.valign || "center";
        el.style.justifyContent = valign === "top" ? "flex-start" : valign === "bottom" ? "flex-end" : "center";
        if (b.gap != null) el.style.gap = b.gap + "px";
        // Box padding comes from blocks.text; Layout has no padding.
        const box = _authoredBlock(c, "text") || {};
        let boxPt = _clampPx(
            box.padding_top != null ? box.padding_top
                : (box.padding || 0), 0, 200);
        let boxPr = _clampPx(
            box.padding_right != null ? box.padding_right
                : (box.padding || 0), 0, 200);
        let boxPb = _clampPx(
            box.padding_bottom != null ? box.padding_bottom
                : (box.padding || 0), 0, 200);
        let boxPl = _clampPx(
            box.padding_left != null ? box.padding_left
                : (box.padding || 0), 0, 200);
        // border-box must not expand a margin-inset drawn rect. Scale only
        // rendered Box padding; stored per-side values are never rewritten.
        const roomW = Math.max(0, paintedPos.width);
        const roomH = Math.max(0, paintedPos.height);
        const usedW = boxPl + boxPr;
        const usedH = boxPt + boxPb;
        if (usedW > roomW) {
            const scaleW = usedW > 0 ? roomW / usedW : 0;
            boxPl *= scaleW; boxPr *= scaleW;
        }
        if (usedH > roomH) {
            const scaleH = usedH > 0 ? roomH / usedH : 0;
            boxPt *= scaleH; boxPb *= scaleH;
        }
        const pt = boxPt;
        const pr = boxPr;
        const pb = boxPb;
        const pl = boxPl;
        el.style.padding = `${pt}px ${pr}px ${pb}px ${pl}px`;

        _applyContainerPaint(el, sharedRoot[c.id] ? _unpaintedContainer(c) : c, canvasW);
        if (!spec || spec.boxOnly) return;  // an intentional pad or frame: box only
        el.appendChild(_makeContentEl(c, spec, content, refText));
    });
    _autoFitPanels();
    _repaintGroupFramesAfterFit(roots, scene, canvasW);
    _syncBorderShadowVisibility();
}

function _repaintGroupFramesAfterFit(roots, scene, canvasW) {
    // S10 B3: group frames are painted before fitting; re-emit them from the
    // rendered member rects after `_autoFitPanels` grew or shrank any member.
    const stage = document.getElementById("stage") || document.body;
    const sceneNow = Object.assign({}, scene, { rects: _paintedRects });
    const empty = _currentEmpty || {};
    document.querySelectorAll("[id^=rc-group-frame-]").forEach(el => {
        if (el.parentElement) el.parentElement.removeChild(el);
        _groupMats = _groupMats.filter(m => m !== el);
    });
    Object.keys(roots).forEach(rootId => {
        if (roots[rootId].length < 2) return;
        const members = (roots[rootId] || []).filter(id => !empty[id]);
        if (members.length < 2) return;
        const style = _groupFrameStyle(rootId);
        if (!_hasGroupPaint(style)) return;
        let depth = 0;
        Object.keys(roots).forEach(other => {
            if (other === rootId) return;
            const outer = roots[other] || [];
            if (outer.length > members.length &&
                    members.every(id => outer.indexOf(id) >= 0)) depth++;
        });
        _paintGroupFrame(rootId, members, sceneNow, canvasW, depth);
    });
}

// WHAT: apply text outline to rendered multi-container text.
// WHY: outline is paint-only and must not change alignment or measurement.
// RULES: disabled outline restores source; enabled outline preserves existing
//        inline styles, `text-align`, `text-align-last`, spans and line breaks.
// INVARIANT: outline + shadow compose; rendered geometry is unchanged.
// SEE: docs/theme_file_reference.md text_outline; tests/test_s10_text_outline.py.
function _applyMultiBlockOutlines() {
    // Block-level text_outline in a split theme. applyOutlineLayers() only
    // owns #verse-text, which is display:none once panels render, so each
    // panel converts its own h1. Failure leaves readable plain text.
    _currentContainers.forEach(c => {
        const t = _authoredBlock(c, "text");
        const rootStyle = document.documentElement.style;
        const rawDeckOutline = (rootStyle.getPropertyValue("--rc-text-outline-value") || "").trim();
        let outline = "";
        if (rawDeckOutline === "none") {
            outline = "";
        } else if (rawDeckOutline) {
            outline = rawDeckOutline;
        } else {
            outline = t ? _themeOutline(t) : "";
        }
        const root = document.getElementById("rc-cont-" + c.id);
        const h1 = (root && typeof root.querySelector === "function")
            ? root.querySelector(".verse-text") : null;
        if (!h1) return;
        const oc = outline ? _outlineParts(outline) : null;
        if (oc && oc.width > 0) convertOutlineScope(h1, oc.width, oc.color);
    });
}

// ─── Animation engine (schema v2 §4.9) ──────────────────────────────
// Python has already validated and resolved every definition: a slot carries
// its keyframes, or its reveal/cursor fields, or both. This engine only plays
// them. `"base"` is resolved here from the element's
// resting computed style, after any in-flight animation is cancelled.
//
// The @keyframes table below is a v1 raw-payload fallback only: a resolved
// v2 theme never reaches it, and v2 never injects CSS.

const ANIM_KEYFRAMES = {
    fade_up:      { from: "opacity:0;transform:translateY(20px)",     to: "opacity:1;transform:translateY(0)" },
    fade_in:      { from: "opacity:0",                                to: "opacity:1" },
    fade_down:    { from: "opacity:1;transform:translateY(0)",        to: "opacity:0;transform:translateY(20px)" },
    fade_out:     { from: "opacity:1",                                to: "opacity:0" },
    scale_up:     { from: "opacity:0;transform:scale(0.85)",         to: "opacity:1;transform:scale(1)" },
    scale_down:   { from: "opacity:1;transform:scale(1)",            to: "opacity:0;transform:scale(0.85)" },
    slide_up:     { from: "transform:translateY(100%)",              to: "transform:translateY(0)" },
    slide_down:   { from: "transform:translateY(0)",                 to: "transform:translateY(100%)" },
};


const ANIM_EASINGS = {
    "ease-out":     "cubic-bezier(0.16, 1, 0.3, 1)",
    "ease-in":      "cubic-bezier(0.55, 0.085, 0.68, 0.53)",
    "ease-in-out":  "cubic-bezier(0.65, 0, 0.35, 1)",
    "linear":       "linear",
    "spring":       "cubic-bezier(0.34, 1.56, 0.64, 1)",
    "smooth":       "cubic-bezier(0.25, 0.1, 0.25, 1)",
};

const _activeAnims = new WeakMap();
const _animatedEls = new Set();
const _activeReveals = new Set();
// AN10 rule 3: Sustain is the base layer. Its animation per element
// lives here, apart from _activeAnims, so a phase animation playing
// on top (Entry, Transition, Exit) stacks over it in the WAAPI stack
// instead of cancelling it. Only _stopSustain empties this map.
const _sustainAnims = new Map();
let _phaseTimer = null;
// Hides the screen once the last exit target has finished: an exit's held
// final frame is never the resting state.
let _exitHideTimer = null;
let _phaseToken = 0;

function _reducedMotion() {
    try {
        return typeof matchMedia === "function"
            && matchMedia("(prefers-reduced-motion: reduce)").matches === true;
    } catch (e) {
        return false;
    }
}

function _injectAnimStyle() {
    if (_animStyleEl) return;
    _animStyleEl = document.createElement("style");
    _animStyleEl.id = "rc-animations";
    let css = "";
    for (const [name, kf] of Object.entries(ANIM_KEYFRAMES)) {
        css += `@keyframes rc-${name} { from { ${kf.from}; } to { ${kf.to}; } }\n`;
    }
    _animStyleEl.textContent = css;
    document.head.appendChild(_animStyleEl);
}

function _applyAnimation(el, type, durationMs, easing) {
    if (!type || type === "none" || !el || _reducedMotion()) return;
    const kfName = `rc-${type}`;
    const dur = (durationMs != null ? durationMs : RC_ANIM_DEFAULTS.duration_ms) + "ms";
    const ease = ANIM_EASINGS[easing] || ANIM_EASINGS[RC_ANIM_DEFAULTS.easing] || RC_ANIM_DEFAULTS.easing;
    el.style.animation = `${kfName} ${dur} ${ease} forwards`;
    el.addEventListener("animationend", () => { el.style.animation = ""; }, { once: true });
}

function _cancelAnimations(el) {
    if (!el) return;
    _cancelPropertyAnimations(el);
    const anim = _activeAnims.get(el);
    if (anim) {
        try { anim.cancel(); } catch (e) {}
        _activeAnims.delete(el);
    }
    _animatedEls.delete(el);
}

function _cancelAllAnimations(keepSustain) {
    // AN10: keepSustain leaves the Sustain base layer running under
    // the phase that is about to play on top of it (Transition out,
    // Exit, an In replay). The pending-start timer is still dropped:
    // a kept layer needs no restart.
    if (keepSustain) {
        _sustainToken++;
        if (_sustainTimer) {
            clearTimeout(_sustainTimer);
            _sustainTimer = null;
        }
    } else {
        _stopSustain();
    }
    if (_phaseTimer) {
        clearTimeout(_phaseTimer);
        _phaseTimer = null;
    }
    if (_exitHideTimer) {
        clearTimeout(_exitHideTimer);
        _exitHideTimer = null;
    }
    _phaseToken++;
    _clearOverlapTimers();
    _removeOverlapLayer();
    Array.from(_activeReveals).forEach(tw => {
        try { tw.cancel(); } catch (e) {}
    });
    _activeReveals.clear();
    Array.from(_animatedEls).forEach(el => _cancelAnimations(el));
    _animatedEls.clear();
}

function _restingOpacity(el) {
    try {
        const inline = el && el.style ? el.style.opacity : "";
        if (inline !== "") {
            const own = parseFloat(inline);
            if (!isNaN(own)) return own;
        }
        // A running Sustain base layer is an animation, not the resting
        // value. Reading computed opacity here would freeze base at the
        // sustain sample and break every later phase that ends at base.
        if (typeof _sustainAnims !== "undefined" && _sustainAnims.has(el)) {
            return 1;
        }
        const v = parseFloat(getComputedStyle(el).opacity);
        return isNaN(v) ? 1 : v;
    } catch (e) {
        return 1;
    }
}

function _restingBlur(el) {
    try {
        const f = String(getComputedStyle(el).filter || "");
        const m = f.match(/blur\(([\d.]+)px\)/);
        return m ? parseFloat(m[1]) : 0;
    } catch (e) {
        return 0;
    }
}

function _lengthValue(v, fallback) {
    if (v == null) return fallback || "0px";
    if (typeof v === "number") return v + "px";
    const s = String(v).trim();
    if (!s) return fallback || "0px";
    if (/^-?[\d.]+(px|%|em|rem)$/.test(s)) return s;
    if (/^-?[\d.]+$/.test(s)) return s + "px";
    return fallback || "0px";
}

function _resolveSlotDef(slot, registry, phase) {
    const preset = (name) => (_definitionFor({ type: name })
        ? { type: name, duration_ms: RC_ANIM_DEFAULTS.duration_ms,
            easing: RC_ANIM_DEFAULTS.easing }
        : null);
    if (!slot || slot === "none") return null;
    if (typeof slot === "string") {
        if (registry && registry[slot]) return registry[slot];
        const known = preset(slot);
        if (known) return known;
        // Unknown names mean no animation. Never invent a phase fallback.
        return null;
    }
    if (typeof slot === "object") {
        if (slot.use) {
            const base = (registry && registry[slot.use])
                || preset(slot.use);
            if (!base) return null;
            const merged = Object.assign({}, base, slot);
            delete merged.use;
            return merged;
        }
        if (slot.type) return slot;
    }
    return null;
}

// One lookup for every animation, built-in or user made. The motion is data:
// a definition's tracks are the same key moments the legacy keyframes used.
function _definitionFor(def) {
    if (!def) return null;
    if (def.definition && typeof def.definition === "object") {
        return def.definition;
    }
    const all = (typeof RC_ANIM_DEFAULTS !== "undefined"
        && RC_ANIM_DEFAULTS.definitions) || {};
    return all[def.type] || null;
}

function _definitionHas(definition, primitive) {
    if (!definition || !Array.isArray(definition.tracks)) return false;
    return definition.tracks.some(track => track
        && Object.prototype.hasOwnProperty.call(track, primitive));
}

function _definitionReveals(def) {
    return _definitionHas(_definitionFor(def), "reveal");
}

function _definitionUnit(def) {
    const definition = _definitionFor(def) || {};
    const unit = definition.unit;
    if (!unit) return "whole";
    if (typeof unit === "string") return unit;
    const map = unit.map || {};
    return map[def[unit.param]] || "whole";
}

function _elementAllowed(definition, kind) {
    if (kind === "slide") {
        // AN13: slide scope offers only definitions that opted in. The
        // eligibility flag is real data, not a naming convention.
        return !!(definition && definition.slide_eligible === true);
    }
    if (!definition || !Array.isArray(definition.elements)) return true;
    return definition.elements.indexOf(kind) !== -1;
}

function _keyframeFrames(def, el) {
    if (!Array.isArray(def.keyframes)) return null;
    return def.keyframes.map(k => {
        const at = parseFloat(k.at);
        const f = { offset: Math.max(0, Math.min(1, isNaN(at) ? 0 : at / 100)) };
        if (k.opacity != null) {
            f.opacity = k.opacity === "base" ? _restingOpacity(el) : k.opacity;
        }
        const tr = [];
        if (k.translate_x != null || k.translate_y != null) {
            tr.push("translate(" + _lengthValue(k.translate_x) + ", "
                + _lengthValue(k.translate_y) + ")");
        }
        if (k.rotate != null) tr.push("rotate(" + k.rotate + "deg)");
        if (k.scale != null) tr.push("scale(" + k.scale + ")");
        if (tr.length) f.transform = tr.join(" ");
        if (k.blur != null) {
            const blur = k.blur === "base" ? _restingBlur(el) : parseFloat(_lengthValue(k.blur));
            f.filter = "blur(" + (isNaN(blur) ? 0 : blur) + "px)";
        }
        return f;
    });
}

function _framesForDefinition(def, el) {
    const authored = _keyframeFrames(def, el);
    if (authored) return authored;
    const definition = _definitionFor(def);
    if (!definition || !Array.isArray(definition.tracks)) return null;
    // The reveal primitive is driven by its own player, not by WAAPI.
    const tracks = definition.tracks.filter(track => !track.reveal);
    return tracks.length ? _keyframeFrames({ keyframes: tracks }, el) : null;
}

function _trackAnimation(el, anim, hold) {
    _animatedEls.add(el);
    _activeAnims.set(el, anim);
    const done = () => {
        if (!hold) {
            try { anim.cancel(); } catch (e) {}
            if (_activeAnims.get(el) === anim) {
                _activeAnims.delete(el);
                _animatedEls.delete(el);
            }
        }
        // `out` keeps its filled end state until the caller hides the element
        // or the next render cancels it; cancelling here would flash the old
        // content back for one frame.
    };
    try {
        if (anim.finished && typeof anim.finished.then === "function") {
            anim.finished.then(done, done);
        } else if (typeof anim.addEventListener === "function") {
            anim.addEventListener("finish", done, { once: true });
        }
    } catch (e) {
        done();
    }
}

function _graphemes(text) {
    try {
        if (typeof Intl !== "undefined" && Intl.Segmenter) {
            const seg = new Intl.Segmenter(undefined, { granularity: "grapheme" });
            return Array.from(seg.segment(text), s => s.segment);
        }
    } catch (e) {}
    return Array.from(text);
}

// Splits a text run into whitespace runs and word pieces. A piece ends
// after a hyphen or slash, where plain text also allows a line break;
// everywhere else the piece is one unbreakable word.
function _revealTokens(text) {
    const raw = String(text == null ? "" : text);
    const out = [];
    let i = 0;
    while (i < raw.length) {
        if (/\s/.test(raw[i])) {
            let j = i;
            while (j < raw.length && /\s/.test(raw[j])) j++;
            out.push({text: raw.slice(i, j), space: true});
            i = j;
            continue;
        }
        let j = i;
        while (j < raw.length && !/\s/.test(raw[j])) {
            j++;
            if (raw[j - 1] === "-" || raw[j - 1] === "/") break;
        }
        out.push({text: raw.slice(i, j), space: false});
        i = j;
    }
    return out;
}

function _outlineConflict(el) {
    try {
        if (el && typeof el.querySelector === "function" && el.querySelector(".rc-oc")) {
            return true;
        }
        if (el && el.dataset && el.dataset.rcOcDone) return true;
    } catch (e) {}
    return false;
}

// Splits every text node under `el` into per-unit spans at opacity 0.
// Layout first: the full text is in place before anything fades, and
// each word piece sits in one nowrap span, so splitting by letter can
// never break a word across lines and the wrapped layout is exactly
// the unsplit layout autosize already measured. Whitespace stays a
// plain text node between word pieces, as it was. Each original node
// is replaced by one wrapper span so `restore()` can put the exact
// same node back - no innerHTML round-trip, no loss of inline runs.
function _splitReveal(el, reveal) {
    if (!el || typeof document.createTreeWalker !== "function"
        || typeof document.createTextNode !== "function") return null;
    let walker;
    try {
        walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null);
    } catch (e) {
        return null;
    }
    if (!walker || typeof walker.nextNode !== "function") return null;
    const nodes = [];
    let node = walker.nextNode();
    while (node) {
        if (node.nodeValue) nodes.push(node);
        node = walker.nextNode();
    }
    if (!nodes.length) return null;

    const records = [];
    const spans = [];
    nodes.forEach(textNode => {
        const parent = textNode.parentNode;
        if (!parent || typeof parent.replaceChild !== "function") return;
        const tokens = _revealTokens(textNode.nodeValue);
        if (!tokens.length) return;
        const wrap = document.createElement("span");
        wrap.setAttribute("data-rc-tw", "1");
        wrap.style.display = "inline";
        tokens.forEach(token => {
            if (token.space) {
                wrap.appendChild(document.createTextNode(token.text));
                return;
            }
            const word = document.createElement("span");
            word.setAttribute("data-rc-tw-word", "1");
            word.style.whiteSpace = "nowrap";
            if (reveal === "word") {
                word.setAttribute("data-rc-tw-unit", "1");
                word.style.opacity = "0";
                word.textContent = token.text;
                spans.push(word);
            } else {
                _graphemes(token.text).forEach(g => {
                    const span = document.createElement("span");
                    span.setAttribute("data-rc-tw-unit", "1");
                    span.style.opacity = "0";
                    span.textContent = g;
                    word.appendChild(span);
                    spans.push(span);
                });
            }
            wrap.appendChild(word);
        });
        parent.replaceChild(wrap, textNode);
        records.push({ parent: parent, wrap: wrap, node: textNode });
    });

    if (!spans.length) {
        records.forEach(r => {
            try {
                if (r.wrap.parentNode) r.wrap.parentNode.replaceChild(r.node, r.wrap);
            } catch (e) {}
        });
        return null;
    }
    return {
        spans: spans,
        restore: function () {
            records.forEach(r => {
                try {
                    if (r.wrap.parentNode) r.wrap.parentNode.replaceChild(r.node, r.wrap);
                } catch (e) {}
            });
        },
    };
}

// Fade time (ms): how long one unit takes to fade in. The stored
// fade_ms key comes from the definition's Fade time parameter; slots
// written before it existed fade over the default. Clamped to the
// parameter range; an invalid value falls back to the default.
function _fadeMs(def) {
    const raw = def && def.fade_ms != null ? Number(def.fade_ms) : 120;
    if (!isFinite(raw)) return 120;
    return Math.min(1000, Math.max(0, raw));
}

function _revealTotal(def, units, definition) {
    // Speed-like mode: the real text's unit count decides the time,
    // uncapped by the Duration box. The mode id and its slot key come
    // from the definition's timing list, never from a type name (AN12);
    // a legacy "speed" key still reads. Every other mode uses Duration.
    const hasTiming = definition && Array.isArray(definition.timing);
    const timing = hasTiming ? definition.timing : [];
    let entry = timing.find(function (item) {
        return item && item.id === (def && def.timing_mode) && item.param;
    });
    if (!hasTiming && def && def.timing_mode === "speed") {
        // Definitions written before timing travelled in motion data
        // kept the one speed mode name; honour it as their entry.
        entry = {param: "speed"};
    }
    if (entry && units > 0) {
        let speed = Number(def[entry.param]);
        if (!(isFinite(speed) && speed > 0)) speed = Number(def.speed);
        if (isFinite(speed) && speed > 0) return (units / speed) * 1000;
    }
    return Math.max(0, def && def.duration_ms != null
        ? def.duration_ms : RC_ANIM_DEFAULTS.reveal_duration_ms);
}

function _revealGroups(spans, unit, definition) {
    // One group per unit: a span for letter/word, a line for line, or all.
    let groups = spans.map((_span, index) => [index]);
    if (unit === "line") {
        groups = [];
        let top = null;
        spans.forEach((span, index) => {
            const y = typeof span.offsetTop === "number" ? span.offsetTop : null;
            if (y === null) {
                groups.push([index]);
                return;
            }
            if (!groups.length || (top !== null && Math.abs(y - top) > 1)) {
                groups.push([]);
                top = y;
            }
            groups[groups.length - 1].push(index);
        });
    }
    if (definition && definition.order === "reverse") {
        groups = groups.slice().reverse();
    }
    return groups;
}

function _playReveal(el, def, definition) {
    // Layout first, opacity second: _splitReveal put the whole text in
    // place at opacity 0 inside unbreakable word units, so autosize,
    // line breaks and tie solving (already done for this render) stay
    // exact. From here only opacity changes; nothing moves or resizes.
    // There is no cursor: a stored cursor setting is simply ignored.
    if (!el || _reducedMotion()) return null;
    const unit = _definitionUnit(def);
    const split = _splitReveal(el, unit === "word" ? "word" : "char");
    if (!split) return null;

    const spans = split.spans;
    const groups = _revealGroups(spans, unit, definition);
    // Duration D spreads the unit starts; each unit then fades for F.
    // Unit i starts at i * D / (N - 1), so the total run is D + F: an
    // intended exception to "Duration is the total run time". One
    // unit starts at 0 and is full at F. Speed mode sets D from the
    // real unit count, exactly as _revealTotal already resolved it.
    const spread = _revealTotal(def, groups.length, definition);
    const fade = _fadeMs(def);
    const total = groups.length <= 1 ? fade : spread + fade;
    const starts = groups.map(function (_group, index) {
        return groups.length <= 1 ? 0
            : (index * spread) / (groups.length - 1);
    });
    const progress = groups.map(function () { return -1; });
    let rafId = null;
    let finishTimer = null;
    let cleanupTimer = null;
    let done = false;
    let cleaned = false;

    const now = () => (typeof performance !== "undefined" && performance.now)
        ? performance.now() : Date.now();

    function cleanup() {
        if (cleaned) return;
        cleaned = true;
        if (rafId != null && typeof cancelAnimationFrame === "function") {
            cancelAnimationFrame(rafId);
        }
        if (finishTimer != null) clearTimeout(finishTimer);
        if (cleanupTimer != null) clearTimeout(cleanupTimer);
        rafId = finishTimer = cleanupTimer = null;
        split.restore();
        _activeReveals.delete(handle);
    }

    function applyAt(elapsed) {
        // Only units inside their fade window (or just finished) are
        // written; settled units keep their last opacity untouched.
        for (let g = 0; g < groups.length; g++) {
            let p;
            if (fade <= 0) p = elapsed >= starts[g] ? 1 : 0;
            else {
                p = (elapsed - starts[g]) / fade;
                p = p < 0 ? 0 : (p > 1 ? 1 : p);
            }
            if (p === progress[g]) continue;
            progress[g] = p;
            const value = p >= 1 ? "1" : String(p);
            groups[g].forEach(index => {
                if (spans[index]) spans[index].style.opacity = value;
            });
        }
    }

    function finish() {
        if (done) return;
        done = true;
        applyAt(total);
        // Unwrap back to the plain text nodes shortly after the last
        // unit lands; the restored text is pixel-identical (opacity 1
        // spans), so nothing moves when it happens.
        cleanupTimer = setTimeout(cleanup, 50);
    }

    function tick(at) {
        if (done) return;
        const nowMs = typeof at === "number" ? at : now();
        const elapsed = Math.max(0, nowMs - started);
        if (total <= 0 || elapsed >= total) {
            finish();
            return;
        }
        applyAt(elapsed);
        rafId = requestAnimationFrame(tick);
    }

    const handle = {
        finished: Promise.resolve(),
        total: total,
        cancel: function () {
            if (done) return;
            done = true;
            cleanup();
        },
    };
    const started = now();
    _activeReveals.add(handle);

    // rAF drives the fade, but an occluded or throttled page may starve
    // it entirely (headless proves this). The hard finish timer keeps
    // the animation decoration-only: the text is complete by its
    // deadline even if no frame ever runs.
    if (total > 0) {
        finishTimer = setTimeout(finish, total);
    }
    if (total <= 0) {
        finish();
    } else {
        rafId = requestAnimationFrame(tick);
    }
    return handle;
}


function _playElementAnimation(el, def, opts) {
    opts = opts || {};
    if (!el || !def || def.type === "none" || _reducedMotion()) return null;
    const kind = opts.kind || "text";
    const phase = opts.phase || "in";
    const type = def.type;
    // A phase only plays the role that makes sense there: an entry never
    // fades out, an exit never fades in. The registry declares the role.
    const role = (RC_ANIM_DEFAULTS.roles || {})[type];
    const wanted = phase === "sustain" ? "sustain"
        : (phase === "out" ? "out" : "in");
    if (role && role !== wanted) return null;

    const definition = _definitionFor(def);
    if (!_elementAllowed(definition, kind)) return null;
    if (kind === "slide" && (_definitionHas(definition, "reveal")
            || _definitionHas(definition, "border"))) return null;
    if (_definitionHas(definition, "reveal")) {
        // A reveal only makes sense where content arrives, and never when the
        // block's text has been rebuilt as outlined SVG. An invalid context
        // means no animation, not a silent fade.
        if (phase === "out" || _outlineConflict(el)) return null;
        return _playReveal(el, def, definition);
    }
    if (_definitionHas(definition, "border")) {
        // The border primitive owns its overlay player, like reveal: the
        // slot is the only switch, so None here means nothing plays.
        return _playBorderDefinition(el, def, definition);
    }

    const duration = def.duration_ms != null ? def.duration_ms : RC_ANIM_DEFAULTS.duration_ms;
    // Internal start offset for a staggered split, never the removed Delay
    // parameter: it is part of the Duration, not added to it.
    const start = Math.max(0, Number(opts.start_ms) || 0);
    // AN10 rule 3: the Sustain base layer (opts.base) is never
    // cancelled by a phase playing over it; the newer animation
    // stacks above it and governs while it runs.
    if (!opts.base) _cancelAnimations(el);
    if (duration <= 0 || typeof el.animate !== "function") return null;

    const frames = _framesForDefinition(def, el);
    if (!frames) return null;
    let anim;
    try {
        anim = el.animate(frames, {
            duration: Math.max(0, duration - start),
            delay: start,
            easing: ANIM_EASINGS[def.easing] || def.easing || RC_ANIM_DEFAULTS.easing,
            fill: "both",
            iterations: opts.iterations || 1,
        });
    } catch (e) {
        return null;
    }
    if (opts.base) {
        _sustainAnims.set(el, anim);
        return anim;
    }
    _trackAnimation(el, anim, phase === "out");
    return anim;
}

function _phaseDuration(def, played) {
    // Duration is the whole run, first change to last: never Delay plus it.
    // A player that resolved its own total (a speed-timed reveal) reports it.
    // Exception: a reveal runs Duration plus its Fade time (the last
    // unit starts at Duration and still has to fade), so a duration
    // read without a played handle adds the fade. Speed-mode reveals
    // need their unit count, so only a played handle knows those.
    if (played && typeof played.total === "number") {
        return Math.max(0, played.total);
    }
    if (!def) return 0;
    let total = Math.max(0, def.duration_ms != null ? def.duration_ms : RC_ANIM_DEFAULTS.duration_ms);
    if (_definitionHas(_definitionFor(def), "reveal")) total += _fadeMs(def);
    return total;
}

// ─── Property tracks ───────────────────────────────────────────────
// A property track animates something the keyframe channels cannot reach.
// Each animator owns its element overlay and cleanup; unknown track ids are
// ignored so a newer theme still plays the tracks this renderer knows.
const _SVG_NS = "http://www.w3.org/2000/svg";
const _propertyCleanups = new WeakMap();

function _addPropertyCleanup(el, cleanup) {
    const list = _propertyCleanups.get(el);
    if (list) list.push(cleanup);
    else _propertyCleanups.set(el, [cleanup]);
    _animatedEls.add(el);
}

function _removePropertyCleanup(el, cleanup) {
    const list = _propertyCleanups.get(el);
    if (!list) return;
    const index = list.indexOf(cleanup);
    if (index !== -1) list.splice(index, 1);
    if (!list.length) {
        _propertyCleanups.delete(el);
        if (!_activeAnims.get(el)) _animatedEls.delete(el);
    }
}

function _cancelPropertyAnimations(el) {
    if (!el) return;
    const list = _propertyCleanups.get(el);
    if (!list) return;
    _propertyCleanups.delete(el);
    list.slice().forEach(cleanup => {
        try { cleanup(); } catch (e) {}
    });
}

function _clamp01(value, fallback) {
    const number = Number(value);
    if (!isFinite(number)) return fallback;
    return Math.max(0, Math.min(1, number));
}

function _borderDirection(raw) {
    let start = "top";
    let clockwise = true;
    if (raw && typeof raw === "object") {
        const side = String(raw.start || "").toLowerCase();
        if (["top", "right", "bottom", "left"].indexOf(side) !== -1) start = side;
        if (String(raw.direction || "").toLowerCase().indexOf("counter") === 0) {
            clockwise = false;
        }
        return { start: start, clockwise: clockwise };
    }
    const text = String(raw == null ? "clockwise" : raw).trim().toLowerCase();
    if (text.indexOf("counter") === 0) {
        return { start: "top", clockwise: false };
    }
    if (text.indexOf("start:") === 0) {
        const parts = text.split(/\s+/);
        const side = parts[0].slice(6);
        if (["top", "right", "bottom", "left"].indexOf(side) !== -1) start = side;
        if (parts.slice(1).some(part => part.indexOf("counter") === 0)) {
            clockwise = false;
        }
    }
    return { start: start, clockwise: clockwise };
}

// A rounded rectangle path in the four cardinal directions. Corner arcs use
// sweep 1 (clockwise); counterclockwise is the same geometry mirrored.
function _roundedRectPathData(w, h, radius, start) {
    w = Math.max(1, w);
    h = Math.max(1, h);
    const r = Math.max(0, Math.min(radius, w / 2, h / 2));
    if (!r) {
        if (start === "right") return "M " + w + " 0 V " + h + " H 0 V 0 H " + w + " Z";
        if (start === "bottom") return "M " + w + " " + h + " H 0 V 0 H " + w + " V " + h + " Z";
        if (start === "left") return "M 0 " + h + " V 0 H " + w + " V " + h + " H 0 Z";
        return "M 0 0 H " + w + " V " + h + " H 0 Z";
    }
    const arc = " A " + r + " " + r + " 0 0 1 ";
    if (start === "right") {
        return "M " + w + " " + r + " V " + (h - r) + arc + (w - r) + " " + h
            + " H " + r + arc + "0 " + (h - r) + " V " + r + arc + r + " 0"
            + " H " + (w - r) + arc + w + " " + r + " Z";
    }
    if (start === "bottom") {
        return "M " + (w - r) + " " + h + " H " + r + arc + "0 " + (h - r)
            + " V " + r + arc + r + " 0 H " + (w - r) + arc + w + " " + r
            + " V " + (h - r) + arc + (w - r) + " " + h + " Z";
    }
    if (start === "left") {
        return "M 0 " + (h - r) + " V " + r + arc + r + " 0 H " + (w - r)
            + arc + w + " " + r + " V " + (h - r) + arc + (w - r) + " " + h
            + " H " + r + arc + "0 " + (h - r) + " Z";
    }
    return "M " + r + " 0 H " + (w - r) + arc + w + " " + r + " V " + (h - r)
        + arc + (w - r) + " " + h + " H " + r + arc + "0 " + (h - r)
        + " V " + r + arc + r + " 0 Z";
}

function _borderDrawMetrics(el) {
    if (!el || typeof getComputedStyle !== "function") return null;
    let cs;
    try { cs = getComputedStyle(el); } catch (e) { return null; }
    if (!cs) return null;
    const widths = ["Top", "Right", "Bottom", "Left"].map(side => {
        const value = parseFloat(cs["border" + side + "Width"]);
        return isFinite(value) ? value : 0;
    });
    const border = Math.max.apply(null, widths);
    if (!(border > 0)) return null;
    const w = Math.max(0, el.clientWidth || 0);
    const h = Math.max(0, el.clientHeight || 0);
    if (!w || !h) return null;
    const radius = Math.max(0, (parseFloat(cs.borderTopLeftRadius) || 0) - border);
    // The container clips at its padding box, so the stroke sits inside it.
    const inset = Math.min(w / 2, Math.max(0.5, border / 2));
    const iw = Math.max(1, w - inset * 2);
    const ih = Math.max(1, h - inset * 2);
    const r = Math.min(radius, iw / 2, ih / 2);
    const perimeter = 2 * (iw - 2 * r) + 2 * (ih - 2 * r) + 2 * Math.PI * r;
    let colour = cs.borderTopColor || cs.borderRightColor || "#ffffff";
    const transparent = value => !value || value === "transparent"
        || /rgba\([^)]*,\s*0(?:\.0+)?\)$/.test(value);
    const opaque = ["borderTopColor", "borderRightColor", "borderBottomColor", "borderLeftColor"]
        .map(key => cs[key])
        .find(value => !transparent(value));
    if (opaque) colour = opaque;
    return {
        cs: cs, border: border, widths: widths, w: w, h: h,
        inset: inset, iw: iw, ih: ih, radius: r,
        perimeter: perimeter, colour: colour,
    };
}

function _borderDrawTiming(el, track) {
    const metrics = _borderDrawMetrics(el);
    if (!metrics) return null;
    let duration = Number(track.duration_ms);
    if (!isFinite(duration)) duration = 600;
    duration = Math.max(0, Math.min(5000, duration));
    return {
        metrics: metrics,
        duration: duration,
        from: _clamp01(track.from, 0),
        to: _clamp01(track.to, 1),
    };
}

function _playBorderDefinition(el, def, definition) {
    const track = {
        direction: def.direction,
        from: def.from,
        to: def.to,
        duration_ms: def.duration_ms,
        easing: def.easing,
    };
    const played = _playBorderDraw(el, track);
    return { total: played || 0, cancel: function () {} };
}

function _playBorderDraw(el, track) {
    // Containers paint their ring on the border layer, so the overlay has to
    // follow the border it is replacing: measuring the container itself would
    // read `border: 0` and draw nothing.
    const target = _borderLayer(el) || el;
    const timing = _borderDrawTiming(target, track);
    if (!timing) return 0;
    const animate = timing.duration > 0 && timing.from !== timing.to;
    // A full static border needs no overlay. A partial draw does, even when
    // it has no duration: the final state is part of the border.
    if (animate || timing.to < 1) {
        _applyBorderDrawOverlay(target, track, timing, animate);
    }
    return timing.duration;
}

function _applyBorderDrawOverlay(el, track, timing, animate) {
    if (typeof document.createElementNS !== "function") return 0;
    const metrics = timing.metrics;
    const direction = _borderDirection(track.direction);
    const start = direction.clockwise ? direction.start
        : ({ top: "top", bottom: "bottom", left: "right", right: "left" })[direction.start];
    const d = _roundedRectPathData(metrics.iw, metrics.ih,
                                   metrics.radius, start);
    const svg = document.createElementNS(_SVG_NS, "svg");
    svg.setAttribute("class", "rc-border-draw");
    svg.setAttribute("data-rc-border-draw", "1");
    svg.setAttribute("data-rc-direction", direction.start +
        (direction.clockwise ? " clockwise" : " counterclockwise"));
    svg.setAttribute("data-rc-perimeter", String(Math.round(metrics.perimeter)));
    svg.setAttribute("viewBox", "0 0 " + metrics.w + " " + metrics.h);
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");
    svg.style.position = "absolute";
    svg.style.inset = "0";
    svg.style.width = "100%";
    svg.style.height = "100%";
    svg.style.overflow = "visible";
    svg.style.pointerEvents = "none";
    svg.style.zIndex = "4";
    const group = document.createElementNS(_SVG_NS, "g");
    group.setAttribute("transform", "translate(" + metrics.inset + " "
        + metrics.inset + ")");
    const path = document.createElementNS(_SVG_NS, "path");
    path.setAttribute("d", d);
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", metrics.colour);
    path.setAttribute("stroke-width", String(metrics.border));
    path.setAttribute("stroke-linecap", metrics.cs.borderTopStyle === "dotted"
        ? "round" : "butt");
    path.setAttribute("pathLength", "1");
    path.setAttribute("stroke-dasharray", "1 1");
    path.setAttribute("stroke-dashoffset", String(1 - timing.from));
    if (!direction.clockwise) {
        path.setAttribute("transform", "translate(" + metrics.iw + ",0) scale(-1,1)");
    }
    group.appendChild(path);
    svg.appendChild(group);

    // Hide the static border while the overlay owns the ring. The width and
    // style stay, so hiding never reflows the container.
    const savedColor = el.style.borderColor;
    const savedPosition = el.style.position;
    if (metrics.cs.position === "static") el.style.position = "relative";
    el.style.borderColor = "transparent";
    el.appendChild(svg);

    let anim = null;
    if (animate) {
        try {
            anim = path.animate([
                { strokeDashoffset: 1 - timing.from },
                { strokeDashoffset: 1 - timing.to },
            ], {
                duration: timing.duration,
                easing: ANIM_EASINGS[track.easing] || track.easing || "ease-out",
                fill: "forwards",
            });
            svg.setAttribute("data-rc-duration-ms", String(Math.round(timing.duration)));
        } catch (e) { anim = null; }
    }

    let cleaned = false;
    const cleanup = function () {
        if (cleaned) return;
        cleaned = true;
        if (anim) { try { anim.cancel(); } catch (e) {} }
        if (svg.parentNode) svg.parentNode.removeChild(svg);
        el.style.borderColor = savedColor;
        el.style.position = savedPosition;
        _removePropertyCleanup(el, cleanup);
    };
    _addPropertyCleanup(el, cleanup);
    if (!anim && animate) {
        cleanup();
        return;
    }
    if (anim) {
        const finish = function () {
            if (timing.to >= 1) cleanup();
        };
        try {
            if (anim.finished && typeof anim.finished.then === "function") {
                anim.finished.then(finish, cleanup);
            } else {
                setTimeout(finish, timing.delay + timing.duration);
            }
        } catch (e) { finish(); }
    }
}

function _borderDrawDuration(el, track) {
    const timing = _borderDrawTiming(el, track);
    return timing ? timing.duration : 0;
}

function _containerElement(c) {
    if (!c) return container;
    return document.getElementById("rc-cont-" + c.id) || container;
}

function _elementSpecs() {
    return (typeof RC_ANIM_ELEMENTS !== "undefined" && RC_ANIM_ELEMENTS
        && Array.isArray(RC_ANIM_ELEMENTS.elements))
        ? RC_ANIM_ELEMENTS.elements : [];
}

function _elementSpec(id) {
    const specs = _elementSpecs();
    for (let i = 0; i < specs.length; i++) {
        if (specs[i] && specs[i].id === id) return specs[i];
    }
    return null;
}

function _elementSupports(id, animation) {
    const spec = _elementSpec(id);
    if (!spec || !Array.isArray(spec.animations)) return true;
    return spec.animations.indexOf(animation) !== -1;
}

// The Designer replays one element of one container at a time: set for the
// synchronous part of previewReplay and cleared on the next task.
let _previewElement = null;
let _previewContainer = null;

function _elementRelevant(id, changed) {
    if (!changed) return false;
    // A slide animation is relevant whenever any slide content changes.
    if (id === "slide") return !!changed.any;
    const spec = _elementSpec(id);
    if (spec && spec.relevance === "any") return !!changed.any;
    return !!changed[id];
}

function _blockElement(rootEl, name) {
    if (!rootEl || name !== "text") return null;
    if (rootEl === container || rootEl.id === "container") {
        return document.getElementById("verse-text");
    }
    if (typeof rootEl.querySelector !== "function") return null;
    return rootEl.querySelector(".verse-text");
}

function _elementTarget(rootEl, spec) {
    if (!spec) return null;
    if (spec.target === "border") {
        const layer = _borderLayer(rootEl);
        // A legacy page without a border layer keeps the old target; the real
        // renderer always creates one.
        if (!layer) return rootEl;
        // No painted border, no Border element: a stored animation stays in
        // the file but is not played.
        try {
            const cs = getComputedStyle(layer);
            const widths = ["Top", "Right", "Bottom", "Left"].map(
                side => cs["border" + side + "Width"]);
            // A stub without computed styles says nothing: keep the layer.
            if (widths.some(value => value != null && value !== "")
                    && !widths.some(value => (parseFloat(value) || 0) > 0)) {
                return null;
            }
        } catch (e) { return layer; }
        return layer;
    }
    if (spec.target === "text") {
        return _blockElement(rootEl, spec.block || "text");
    }
    return null;
}

function _elementAnimation(c, blocks, spec) {
    if (!spec) return null;
    if (spec.source === "block") {
        const block = spec.block ? blocks[spec.block] : null;
        return (block && block.animation) || null;
    }
    return c.animation || null;
}

function _slideStageElement() {
    if (typeof stage !== "undefined" && stage) return stage;
    if (typeof document !== "undefined") {
        return document.getElementById("stage") || document.body;
    }
    return null;
}

function _slideTarget(theme, rootEl) {
    // AN13: only a theme that declared slide scope gets a slide target.
    // A container-scope theme never reaches any slide-wide code path.
    if (!theme || theme.animation_scope !== "slide") return null;
    if (!theme.slide_animation || typeof theme.slide_animation !== "object") {
        return null;
    }
    const el = rootEl || _slideStageElement();
    if (!el) return null;
    return { el: el, kind: "slide", anim: theme.slide_animation,
             containerId: "" };
}

function _animationTargets(theme) {
    const out = [];
    if (!theme) return out;
    const containers = Array.isArray(theme.containers)
        ? theme.containers
        : (_currentContainers || [themeContainer(theme)]);
    const specs = _elementSpecs();
    containers.forEach(c => {
        if (!c || typeof c !== "object" || c.visible === false) return;
        const el = _containerElement(c);
        if (!el) return;
        const blocks = _getContainerBlocks(c);
        specs.forEach(spec => {
            const anim = _elementAnimation(c, blocks, spec);
            if (!anim) return;
            const target = _elementTarget(el, spec);
            if (target) {
                out.push({ el: target, kind: spec.id, anim: anim,
                           containerId: String(c.id || "") });
            }
        });
    });
    const slideTarget = (theme.animation_scope === "slide")
        ? _slideTarget(theme, null) : null;
    let targets = slideTarget ? [slideTarget].concat(out) : out;
    if (_previewElement) {
        targets = targets.filter(t => t.kind === _previewElement);
    }
    if (_previewContainer) {
        targets = targets.filter(t => t.containerId === _previewContainer);
    }
    return targets;
}

function _collectTransitionOut(theme, changed) {
    const plan = [];
    if (_reducedMotion()) return plan;
    if (!theme || !changed || !changed.any) return plan;
    const anims = theme.animations || {};
    _animationTargets(theme).forEach(t => {
        if (!t.anim) return;
        const trans = t.anim.transition;
        if (!trans || !trans.out) return;
        if (!_elementRelevant(t.kind, changed)) return;
        const def = _resolveSlotDef(trans.out, anims, "out");
        if (def) {
            plan.push({ el: t.el, def: def, kind: t.kind, anim: t.anim });
        }
    });
    return plan;
}

function _collectExit(theme) {
    const plan = [];
    if (!theme) return plan;
    const anims = theme.animations || {};
    if (theme.schema_version !== 2 && theme.schema_version !== 3
        && !Array.isArray(theme.containers)
        && anims.display_exit && anims.display_exit.type) {
        plan.push({ el: container, def: anims.display_exit, kind: "container" });
        return plan;
    }
    _animationTargets(theme).forEach(t => {
        if (!t.anim) return;
        if (!t.anim.out) return;
        const def = _resolveSlotDef(t.anim.out, anims, "out");
        if (def) {
            plan.push({ el: t.el, def: def, kind: t.kind, anim: t.anim });
        }
    });
    return plan;
}

function _runAnimation(phase, changed) {
    if (_reducedMotion()) return 0;
    const theme = _currentTheme;
    if (!theme) return 0;
    const anims = theme.animations || {};

    // Raw v1 payload that bypassed Python: keep the legacy phase names.
    if (theme.schema_version !== 2 && theme.schema_version !== 3
        && !Array.isArray(theme.containers)) {
        if (phase === "entry" && anims.display_enter) {
            _injectAnimStyle();
            _applyAnimation(container, anims.display_enter.type,
                anims.display_enter.duration_ms, anims.display_enter.easing);
        } else if (phase === "in" && anims.between_slides) {
            _injectAnimStyle();
            _applyAnimation(container, anims.between_slides.in_type,
                anims.between_slides.duration_ms, anims.between_slides.easing);
        }
        return 0;
    }

    let total = 0;
    _animationTargets(theme).forEach(t => {
        let slot = null;
        if (phase === "entry") {
            slot = t.anim.entry;
        } else if (phase === "in") {
            if (!_elementRelevant(t.kind, changed)) return;
            slot = t.anim.transition && t.anim.transition.in;
        }
        if (!slot) return;
        if (phase !== "out" && _splitConfig(t.anim)
            && _runSplitAnimation(t.el, t.anim, phase, anims)) return;
        const def = _resolveSlotDef(slot, anims, "in");
        if (def) {
            const played = _playElementAnimation(t.el, def, { kind: t.kind, phase: phase });
            total = Math.max(total, _phaseDuration(def, played));
        }
    });
    return total;
}

// ─── Overlap pair ───────────────────────────────────────────────────
// `motion.transition` / `motion.in_out` may select `overlap`: the outgoing
// content keeps playing while the incoming content starts an offset later,
// stacked above it. The incoming theme supplies
// motion.overlap_in_offset_ms; the generated constant is the fallback for a
// theme that does not set it.
let _overlapLayer = null;
let _overlapTimers = [];
let _overlapInfo = null;

function _overlapOffset(theme) {
    const fallback = (typeof RC_ANIM_DEFAULTS !== "undefined")
        ? RC_ANIM_DEFAULTS.overlap_in_offset_ms : 0;
    const motion = theme && theme.motion;
    const raw = (motion && motion.overlap_in_offset_ms != null)
        ? motion.overlap_in_offset_ms : fallback;
    const value = Number(raw);
    return isFinite(value) && value > 0 ? value : 0;
}

function _overlapSupported(theme) {
    // v2 themes render into container elements this clone can freeze; a v1
    // theme keeps the sequential path.
    return !!(theme && (theme.schema_version === 2
        || theme.schema_version === 3)
        && Array.isArray(theme.containers));
}

function _snapshotRootThemeVars() {
    // Theme custom properties live on :root. The clone inherits whatever the
    // new theme writes there, so the old values ride on the clone itself.
    const out = {};
    if (typeof document === "undefined" || !document.documentElement) {
        return out;
    }
    const style = document.documentElement.style;
    if (!style || typeof style.item !== "function") return out;
    for (let i = 0; i < style.length; i++) {
        const prop = style.item(i);
        if (prop && prop.indexOf("--rc-") === 0) {
            out[prop] = style.getPropertyValue(prop);
        }
    }
    return out;
}

function _captureOverlapLayer(plan, phase) {
    // Mark the outgoing targets in the live DOM, clone #stage once, then strip
    // the markers from the live DOM. The clone stays detached: the incoming
    // render must run first or resetTheme() would drop it.
    if (!plan || !plan.length || !stage
        || typeof stage.cloneNode !== "function") return null;
    const marks = [];
    plan.forEach(function (p, index) {
        if (!p.el || typeof p.el.setAttribute !== "function") return;
        const attr = "data-rc-overlap-" + index;
        try { p.el.setAttribute(attr, String(index)); } catch (e) { return; }
        marks.push({ el: p.el, attr: attr, def: p.def, kind: p.kind,
                     anim: p.anim });
    });
    let clone = null;
    try { clone = stage.cloneNode(true); } catch (e) { clone = null; }
    marks.forEach(function (m) {
        try { m.el.removeAttribute(m.attr); } catch (e) {}
    });
    if (!clone) return null;
    // The clone is positioned by CSS (.rc-overlap-layer), and it must not
    // shadow the live #stage for getElementById. Appending it last keeps the
    // duplicated inner ids from winning document-order lookups.
    clone.removeAttribute("id");
    clone.removeAttribute("aria-live");
    const targets = [];
    marks.forEach(function (m) {
        let el = null;
        if (m.kind === "slide") {
            // The slide target acts on the layer root: outgoing on the
            // cloned layer, incoming on the live stage.
            el = clone;
        } else if (typeof clone.querySelector === "function") {
            el = clone.querySelector("[" + m.attr + "]");
        }
        if (!el) return;
        try { el.removeAttribute(m.attr); } catch (e) {}
        targets.push({ el: el, def: m.def, kind: m.kind, anim: m.anim });
    });
    if (!targets.length) return null;
    return { el: clone, targets: targets, phase: phase };
}

function _attachOverlapLayer(layer, vars) {
    if (!layer || !layer.el || !stage) return false;
    const el = layer.el;
    Object.keys(vars || {}).forEach(function (prop) {
        try { el.style.setProperty(prop, vars[prop]); } catch (e) {}
    });
    // The cloned inline width/height/background stay. The live stage's fit
    // transform is already applied by the ancestor, so it must not repeat.
    el.style.transform = "none";
    el.style.transformOrigin = "0 0";
    el.style.position = "absolute";
    el.style.left = "0";
    el.style.top = "0";
    el.style.pointerEvents = "none";
    el.style.zIndex = "-1";
    el.classList.add("rc-overlap-layer");
    stage.appendChild(el);
    _overlapLayer = layer;
    return true;
}

function _removeOverlapLayer() {
    const active = !!_overlapLayer;
    if (_overlapLayer) {
        (_overlapLayer.targets || []).forEach(function (t) {
            if (t && t.el) _cancelAnimations(t.el);
        });
        if (_overlapLayer.el && _overlapLayer.el.parentNode) {
            _overlapLayer.el.parentNode.removeChild(_overlapLayer.el);
        }
        _overlapLayer = null;
    }
    _overlapInfo = null;
    // The incoming content is hidden while it waits for its offset. Any exit
    // from the overlap path (finish, interrupt, cloak, clear, out) restores
    // it before the caller sets its own visibility.
    if (active) _setContainersHidden(false);
}

function _clearOverlapTimers() {
    _overlapTimers.forEach(function (id) { clearTimeout(id); });
    _overlapTimers = [];
}

function _playOutPlan(plan) {
    let total = 0;
    (plan || []).forEach(function (p) {
        if (p.def) {
            const played = _playElementAnimation(p.el, p.def, { kind: p.kind, phase: "out" });
            total = Math.max(total, _phaseDuration(p.def, played));
        }
    });
    return total;
}

function _runIncomingOverlap(phase, changed) {
    // The offset timer starts this, so the authored phase duration is measured
    // from that moment. A later variable offset only changes the timer.
    return _runAnimation(phase, changed);
}

function _runOverlapPair(data, changed, phases, outPlan, offset, kind,
                         preview) {
    const vars = _snapshotRootThemeVars();
    const layer = _captureOverlapLayer(outPlan, phases[0]);
    // Render the incoming content now but silently: sustain and the shown
    // state must wait for the whole pair, and _renderDisplay's cancel must
    // not touch a layer that is not attached yet.
    _renderDisplay(data, true, changed, null);
    if (!preview) {
        _prevPayload = data;
        _currentKind = kind;
        _motionState = "transitioning";
    }

    let outTotal = 0;
    const incomingPhase = phases[1] === "transition_in" ? "in" : "entry";
    if (layer && _attachOverlapLayer(layer, vars)) {
        // The outgoing plan targets the clone, never the live DOM: the live
        // nodes now hold the incoming content.
        outTotal = _playOutPlan(layer.targets);
        _setContainersHidden(true);
        _overlapInfo = { offset_ms: offset, outgoing: layer.targets.length,
                         incoming: 0 };
    } else {
        // No outgoing DOM to freeze: incoming starts at 0 so the stage never
        // goes blank. No fallback animation is invented.
        offset = 0;
    }
    const token = _phaseToken;
    let inTotal = 0;

    const finish = function () {
        if (token !== _phaseToken) return;
        _removeOverlapLayer();
        if (!preview) {
            _motionState = "shown";
            _currentKind = kind;
            _publishMotion();
            _scheduleSustain(0);
        }
    };

    const startIncoming = function () {
        if (token !== _phaseToken) return;
        _setContainersHidden(false);
        const before = _animatedEls.size;
        inTotal = _runIncomingOverlap(incomingPhase, changed);
        if (_overlapInfo) {
            _overlapInfo.incoming = _animatedEls.size - before;
            if (!preview) _publishMotion();
        }
        const total = Math.max(outTotal, offset + inTotal);
        _overlapTimers.push(setTimeout(function () {
            finish();
        }, Math.max(0, total - offset)));
    };

    if (offset > 0) {
        _overlapTimers.push(setTimeout(startIncoming, offset));
    } else {
        startIncoming();
    }
    if (!preview) _publishMotion();
}

function _runExitAnimation(callback) {
    if (_reducedMotion()) {
        callback();
        return;
    }
    // The exit reads the CURRENTLY applied theme: cloak after a theme-only
    // restyle must play the new theme's `out`, not the payload's old one.
    const theme = _currentTheme || (_prevPayload && _prevPayload.theme_data);
    const plan = _collectExit(theme);
    if (!plan.length) {
        callback();
        return;
    }
    let total = 0;
    plan.forEach(p => {
        if (p.def) {
            const played = _playElementAnimation(p.el, p.def, { kind: p.kind, phase: "out" });
            total = Math.max(total, _phaseDuration(p.def, played));
        }
    });
    if (total <= 0) {
        callback();
        return;
    }
    _phaseTimer = setTimeout(() => {
        _phaseTimer = null;
        callback();
    }, total);
}

// ─── Inline run markup ───────────────────────────────────────────────
// Slide text may carry [words (k=v; k=v)] runs (legacy [words: (#hex)]
// still parses as color-only). The payload arrives HTML-escaped by
// sanitize_payload(); this converts runs to <span> elements and single
// newlines to <br/> at render time — the single conversion point; never
// pre-convert server-side or spans double-escape into text.
// A bracket whose final (...) group holds no valid params stays literal.
const _INLINE_TRUE = new Set(["true", "1", "yes"]);
const _INLINE_FALSE = new Set(["false", "0", "no"]);
const _INLINE_KEYS = new Set(["size", "bold", "color", "italics", "case",
    "underline", "strike", "align", "spacing", "super", "sub",
    "outline", "shadow", "dir", "hr", "font"]);


function _attrEscape(text) {
    return String(text == null ? "" : text)
        .replace(/&/g, "&amp;").replace(/"/g, "&quot;")
        .replace(/</g, "&lt;").replace(/>/g, "&gt;");
}


// One inline run with a true outward outline: a stroke-only copy behind the
// opaque glyphs. `inner` is the already-escaped run content (may hold <sup>,
// <sub>); `plain` is the text the copy repeats.
function _outlineRun(inner, plain, outline) {
    const oc = _outlineParts(outline);
    if (!oc) return inner;
    // Width/color ride as data attributes (no cross-file contract); the real
    // stroke value is computed in applyOutlineLayers() once the font size is
    // known, so a JS/CSS version mix degrades to no stroke, never a blob.
    return '<span class="rc-oc" data-rc-oc="' + plain + '"'
        + ' data-rc-oc-w="' + oc.width + '" data-rc-oc-c="' + oc.color + '">'
        + inner + "</span>";
}
// True outline, second half: per-line inline SVG.
//
// -webkit-text-stroke straddles the glyph path (half grows inward, miter
// joins spike at acute angles), and Chromium ignores stroke-linejoin for
// HTML text. SVG text with paint-order="stroke fill" + stroke-linejoin="round"
// is a genuine outward outline that follows every glyph. SVG text cannot wrap,
// so after layout each outlined scope is rebuilt as one inline <svg> per
// rendered line, measured from the browser's own line boxes. The original
// HTML stays as the fallback: without layout (tests, print) scopes are left
// untouched and no outline paints.
const _OC_SVG_NS = "http://www.w3.org/2000/svg";
let _ocCanvas = null;

function _ocMeasure(text, style) {
    // Advance + ink metrics for one fragment. letterSpacing is added by hand
    // (not via ctx.letterSpacing) so canvas and SVG use identical arithmetic.
    // Negative letter-spacing collapses spaces outright in SVG text, so the
    // attribute is NEVER set there: spacing rides explicit x positions, one
    // tspan per word (spaces become pure advances, never painted glyphs).
    try {
        if (!_ocCanvas) {
            _ocCanvas = document.createElement("canvas").getContext("2d");
        }
        _ocCanvas.font = style.fontStyle + " " + style.weight + " "
            + style.size + "px " + style.family;
        const m = _ocCanvas.measureText(text);
        const gaps = Math.max(0, text.length - 1);
        return {
            width: Math.max(0, m.width + style.letterSpacing * gaps),
            ascent: m.actualBoundingBoxAscent || 0,
            descent: m.actualBoundingBoxDescent || 0,
        };
    } catch (e) {
        return null;
    }
}

// One fragment -> word tokens with explicit advances. A word keeps its
// natural shaping (kerning, ligatures); spacing between words rides x.
// letterSpacing: with ls == 0 the word measures as one shaped unit; with
// ls != 0 layout breaks shaping (no ligatures, no kerning), so the word is
// summed per character to match exactly.
function _ocTokens(text, style) {
    const out = [];
    const parts = String(text).split(/(\s+)/);
    for (const part of parts) {
        if (!part) continue;
        if (/^\s+$/.test(part)) {
            let w = 0;
            try {
                w = _ocCanvas.measureText(" ").width;
            } catch (e) { w = style.size * 0.25; }
            out.push({ text: "", advance: w + (style.wordSpacing + style.letterSpacing) * part.length });
            continue;
        }
        let w;
        if (style.letterSpacing) {
            w = 0;
            for (const ch of part) {
                try { w += _ocCanvas.measureText(ch).width; }
                catch (e) { w += style.size * 0.5; }
            }
            w += style.letterSpacing * part.length;
        } else {
            try { w = _ocCanvas.measureText(part).width; }
            catch (e) { w = style.size * 0.5 * part.length; }
        }
        out.push({ text: part, advance: w });
    }
    return out;
}

function _ocSnapshot(node) {
    // The style that actually shaped this text node, as plain data.
    const cs = getComputedStyle(node.parentElement);
    const size = parseFloat(cs.fontSize) || 16;
    const ls = cs.letterSpacing === "normal" ? 0 : parseFloat(cs.letterSpacing) || 0;
    // Decoration: SVG text cannot do text-decoration, so underline and
    // strike ride along as data and are redrawn as <line> elements.
    let deco = "none";
    try {
        const td = String(cs.textDecorationLine || "");
        if (/\bunderline\b/.test(td)) deco = "underline";
        else if (/\bline-through\b/.test(td)) deco = "line-through";
    } catch (e) {}
    // Inline shadow: the conversion destroys the span carrying it, so it
    // must be re-applied per tspan on the fill layer ("none" inherits).
    let shadow = "none";
    try { shadow = cs.textShadow || "none"; } catch (e) {}
    // Nested run outline: innermost wins over the block conversion, so an
    // explicit run outline keeps rendering under a theme outline instead
    // of being silently swallowed by it.
    let ouW = 0, ouC = "";
    try {
        const pe = node.parentElement;
        const oc = (pe && typeof pe.closest === "function")
            ? pe.closest(".rc-oc") : null;
        if (oc) {
            ouW = parseFloat(oc.getAttribute("data-rc-oc-w")) || 0;
            ouC = oc.getAttribute("data-rc-oc-c") || "";
        }
    } catch (e) {}
    // Explicit offs (data-rc-no markers): the conversion replaces the
    // markup carrying text-shadow:none, so the opt-out must ride along
    // as data — otherwise a none-run inherits the block's stroke and
    // shadow inside the SVG.
    let noOutline = false, noShadow = false;
    try {
        const pe = node.parentElement;
        const tagged = (pe && typeof pe.closest === "function")
            ? pe.closest("[data-rc-no]") : null;
        if (tagged) {
            const flags = String(tagged.getAttribute("data-rc-no") || "").split(/\s+/);
            noOutline = flags.indexOf("outline") !== -1;
            noShadow = flags.indexOf("shadow") !== -1;
        }
    } catch (e) {}
    return {
        color: cs.color || "#fff",
        family: cs.fontFamily || "sans-serif",
        size: size,
        weight: String(cs.fontWeight || "400"),
        fontStyle: cs.fontStyle || "normal",
        letterSpacing: ls,
        wordSpacing: parseFloat(cs.wordSpacing) || 0,
        transform: cs.textTransform || "none",
        pre: /pre/.test(cs.whiteSpace || ""),
        deco: deco,
        shadow: shadow,
        ouW: ouW,
        ouC: ouC,
        noOutline: noOutline,
        noShadow: noShadow,
    };
}

function _ocApplyTransform(text, transform) {
    if (transform === "uppercase") return text.toUpperCase();
    if (transform === "lowercase") return text.toLowerCase();
    if (transform === "capitalize") {
        return text.replace(/(?:^|\s)\S/g, (c) => c.toUpperCase());
    }
    return text;
}

// The preview scales its whole DOM to fit the panel (body scale()),
// so getBoundingClientRect returns *scaled* px while canvas and computed
// styles speak unscaled px. Mixing them mis-measures everything (and trips
// the fidelity guard permanently). Normalize rects by the measured scale;
// 1.0 when nothing is transformed (the OBS display).
function _ocScale(el) {
    try {
        // Default to the static verse block, but multi-container themes
        // convert their own panel text while #verse-text is display:none —
        // measuring the hidden node would yield a zero scale and abort.
        const node = el || (typeof verseText !== "undefined" ? verseText : null);
        if (!node) return 0;
        const r = node.getBoundingClientRect();
        const w = node.offsetWidth || 0;
        if (r && r.width > 0 && w > 0) {
            const s = r.width / w;
            if (isFinite(s) && s > 0.05 && s < 20) return s;
        }
    } catch (e) {}
    return 0;
}

function convertOutlineScope(el, width, color) {
    // Rebuild one outlined scope (.rc-oc run, or #verse-text for a block
    // outline) as per-line inline SVGs. True when converted OR when the
    // cached conversion is still current; false leaves the HTML untouched.
    // Words keep their measured x positions, so Justify's stretched gaps and
    // word-spacing survive the conversion.
    if (!el || typeof document.createTreeWalker !== "function"
        || typeof document.createElementNS !== "function"
        || typeof document.createRange !== "function"
        || typeof NodeFilter !== "undefined" && !NodeFilter.SHOW_TEXT) return false;
    const fontSize = parseFloat(getComputedStyle(el).fontSize) || 0;
    const key = width + "|" + color + "|" + el.textContent + "|"
        + (el.offsetWidth || 0) + "|" + fontSize;
    if (el.dataset.rcOcDone === key) return true;
    // Pristine source: conversion destroys markup, so keep the original to
    // allow re-conversion (theme-only changes carry no fresh HTML).
    if (el.dataset.rcOcSrc === undefined) {
        el.dataset.rcOcSrc = el.innerHTML;
        el.dataset.rcOcW0 = el.getAttribute("data-rc-oc-w") || "";
        el.dataset.rcOcC0 = el.getAttribute("data-rc-oc-c") || "";
    }
    if (el.querySelector("sup, sub")) return false;   // flattening would drop the raise
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    const chars = [];   // {ch, style, rect|null} + {br:true}
    let node, exotic = false;
    while ((node = walker.nextNode())) {
        if (node.nodeType !== 3) {
            const tag = (node.tagName || "").toLowerCase();
            if (tag === "br") chars.push({ br: true });
            else {
                const d = getComputedStyle(node).display;
                if (d && d !== "inline") exotic = true;
            }
            continue;
        }
        const style = _ocSnapshot(node);
        const text = node.nodeValue || "";
        const inVerseNum = !!(node.parentElement && node.parentElement.closest
            && node.parentElement.closest(".verse-num"));
        const range = document.createRange();
        for (let i = 0; i < text.length; i++) {
            range.setStart(node, i);
            range.setEnd(node, i + 1);
            let rect = null;
            try {
                const r = range.getBoundingClientRect();
                if (r && (r.width > 0 || r.height > 0)) rect = r;
            } catch (e) { /* detached mid-rebuild: treat as collapsed */ }
            chars.push({ ch: text[i], style: style, rect: rect,
                         num: inVerseNum });
        }
    }
    if (exotic || !chars.length) return false;
    // Group chars into rendered lines (1px tolerance for subpixel jitter).
    // INTENDED: the verse number is folded into the first line, matching
    // _splitLines and docs/theme_file_reference.md. Its raised 0.6em box has a
    // different top, so grouping by top alone used to give it its own SVG line
    // and push the verse down by one full line.
    // INVARIANT: no character is dropped; with no text line the number stays.
    // SEE: tests/test_polish_verse_num_outline.py.
    const lines = [];
    const verseNumChars = [];
    let line = null;
    for (const c of chars) {
        if (c.br) { line = null; continue; }
        if (c.num) { verseNumChars.push(c); continue; }
        if (c.rect && (!line || Math.abs(line.top - c.rect.top) > 1)) {
            line = { top: c.rect.top, bottom: c.rect.bottom, chars: [] };
            lines.push(line);
        }
        if (!line) {
            line = { top: 0, bottom: 0, chars: [] };
            lines.push(line);
        }
        if (c.rect) {
            line.top = Math.min(line.top, c.rect.top);
            line.bottom = Math.max(line.bottom, c.rect.bottom);
        }
        line.chars.push(c);
    }
    if (verseNumChars.length) {
        if (lines.length) {
            lines[0].chars = verseNumChars.concat(lines[0].chars);
        } else {
            lines.push({ top: 0, bottom: 0, chars: verseNumChars });
        }
    }
    // Whitespace-only lines are collapsed gaps: no ink, no SVG.
    const ink = lines.filter((l) => l.chars.some((c) => c.rect && /\S/.test(c.ch || "")));
    if (!ink.length) return false;
    // Unscale rects to CSS px (see _ocScale): everything downstream meets
    // canvas metrics and computed styles in the same coordinate space.
    const scale = _ocScale(el);
    if (!scale) return false;
    if (scale !== 1) {
        for (const c of chars) {
            if (!c.rect) continue;
            c.rect = { left: c.rect.left / scale, right: c.rect.right / scale,
                       top: c.rect.top / scale, bottom: c.rect.bottom / scale,
                       width: c.rect.width / scale, height: c.rect.height / scale };
        }
    }

    // Plan every line first, validate, then build: conversion must never
    // render worse than plain text, so a line whose rebuilt advance wildly
    // disagrees with its laid-out ink aborts the whole scope (readable HTML
    // stays). Block scopes are full-width while ink is not, hence per-line.
    const plan = [];
    for (let li = 0; li < ink.length; li++) {
        const ln = ink[li];
        let seq = ln.chars.slice();
        while (seq.length && !seq[0].rect) seq.shift();
        while (seq.length && !seq[seq.length - 1].rect) seq.pop();
        while (seq.length && /\s/.test(seq[0].ch)) seq.shift();
        while (seq.length && /\s/.test(seq[seq.length - 1].ch)) seq.pop();
        if (!seq.length) continue;
        let inkL = Infinity, inkR = -Infinity;
        for (const c of seq) {
            if (!c.rect) continue;
            if (c.rect.left < inkL) inkL = c.rect.left;
            if (c.rect.right > inkR) inkR = c.rect.right;
        }
        const runs = [];
        for (const c of seq) {
            const k = JSON.stringify(c.style);
            const last = runs[runs.length - 1];
            if (last && last.key === k) last.chars.push(c);
            else runs.push({ key: k, style: c.style, chars: [c] });
        }
        const lineH = Math.max(1, ln.bottom - ln.top);
        let ascent = 0, descent = 0;
        const measured = [];
        let failed = false;
        // One cursor per line: each run continues where the previous run
        // stopped, so every token maps to its own characters.
        let cursor = 0;
        for (const r of runs) {
            let text = r.chars.map((c) => c.ch).join("");
            if (!r.style.pre) text = text.replace(/\s+/g, " ");
            if (!text) continue;
            // Bake the case transform into the SVG text itself: the
            // converted markup inherits the CSS transform, but advances
            // are measured here — measuring untransformed text while the
            // browser renders transformed text drifts every word apart.
            text = _ocApplyTransform(text, r.style.transform);
            // Whitespace-only runs carry no ink: canvas reports a zero
            // ascent for spaces in some fonts, which must never abort the
            // scope — their advances still lay out via tokens below, and
            // the line's ascent/descent come from the inked runs.
            if (!/\S/.test(text)) {
                measured.push({ style: r.style, tokens: _ocTokens(text, r.style) });
                continue;
            }
            const m = _ocMeasure(text, r.style);
            if (!m || !(m.ascent > 0)) { failed = true; break; }
            ascent = Math.max(ascent, m.ascent);
            descent = Math.max(descent, m.descent);
            const tokens = _ocTokens(text, r.style);
            // INTENDED: each token starts where the browser painted its first
            // char, so justify gaps (and word-spacing) survive conversion.
            // Sequential advances would re-render the line at natural spacing,
            // which made Justify look like Left whenever an outline is on.
            // INVARIANT: tokens consume their own chars in line order, so no
            // word overlaps its neighbor; a token with no measured char falls
            // back to the running advance.
            // SEE: tests/test_polish_justify_alignment.py
            //      ::test_justify_renders_under_block_outline;
            //      tests/test_polish_verse_num_outline.py.
            for (const tok of tokens) {
                tok.x = null;
                const spaced = !tok.text;
                while (cursor < seq.length) {
                    const c = seq[cursor];
                    if ((/\s/.test(c.ch || "")) !== spaced) break;
                    if (!spaced && tok.x == null && c.rect) {
                        tok.x = c.rect.left - inkL;
                    }
                    cursor++;
                }
            }
            measured.push({ style: r.style, tokens: tokens });
        }
        if (failed || !measured.length) return false;   // never drop text
        plan.push({ lineH: lineH, ascent: ascent, descent: descent,
                    measured: measured, runs: runs,
                    inkW: (inkR > inkL) ? (inkR - inkL) : 0,
                    builtW: measured.reduce(
                        (a, m) => a + m.tokens.reduce((b, k) => b + k.advance, 0), 0) });
    }
    if (!plan.length) return false;
    for (const p of plan) {
        if (p.inkW > 0 && p.builtW > 0
            && (p.builtW < p.inkW * 0.5 || p.builtW > p.inkW * 1.8)) {
            try { console.warn("outline: metric disagreement, leaving plain text"); }
            catch (e) {}
            return false;
        }
    }
    const frag = document.createDocumentFragment();
    for (let li = 0; li < plan.length; li++) {
        const lineH = plan[li].lineH, ascent = plan[li].ascent,
              descent = plan[li].descent, measured = plan[li].measured,
              runs = plan[li].runs;
        // Tight ink box: exactly as tall as the ink, dropped by the descent
        // so the drawn baseline lands on the parent baseline. A positive
        // vertical-align would RAISE the box and grow every line; this keeps
        // the original line rhythm (and the strut still owns the line box).
        const inkH = ascent + descent;
        const boxH = Math.max(1, Math.ceil(inkH));
        const totalW = plan[li].builtW !== undefined ? plan[li].builtW : 0;
        // The stroke reaches `width` px past the ink on every side. Keep a
        // padded paint viewport, but expose only the original unpadded line
        // to layout. `overflow=visible` carries the outline outside the SVG
        // without changing measurement, fitting, lines, or stored geometry.
        // A nested run with a WIDER outline than the block pads for itself.
        let pad = width;
        for (const m of measured) {
            if (m.style.ouW > pad) pad = m.style.ouW;
        }
        const svg = document.createElementNS(_OC_SVG_NS, "svg");
        const layoutW = Math.max(1, totalW);
        // The padded *paint* viewport never becomes layout space. CSS sizes
        // stay at the original unpadded line; SVG overflow carries the stroke.
        svg.setAttribute("width", String(Math.max(1, Math.ceil(totalW + 2 * pad))));
        svg.setAttribute("height", String(boxH + 2 * pad));
        svg.style.width = String(layoutW) + "px";
        svg.style.height = String(boxH) + "px";
        // Belt and braces: paint must never clip. A few px of raster
        // reality (hinting, rounding, font-metric gaps) can exceed the
        // measured ink box; overflow visible lets it paint without reflow.
        svg.style.overflow = "visible";
        svg.style.verticalAlign = String(-descent) + "px";
        // Two <text> layers: ALL strokes first, then ALL fills. Chromium
        // applies paint-order per tspan, so a single text element would let
        // each later word's stroke bury earlier words' fills wherever the
        // stroke reaches (at 200px: everything). Document order here gives
        // true stroke-then-fill semantics at any width or word count.
        const mkText = function (forStroke) {
            const t = document.createElementNS(_OC_SVG_NS, "text");
            t.setAttribute("y", (boxH - descent).toFixed(2));
            t.setAttribute("font-size", String(runs[0].style.size));
            if (forStroke) {
                t.setAttribute("fill", "none");
                t.setAttribute("stroke", color);
                t.setAttribute("stroke-width", String(2 * width));
                t.setAttribute("stroke-linejoin", "round");
                t.setAttribute("stroke-linecap", "round");
            } else {
                t.setAttribute("stroke", "none");
            }
            return t;
        };
        // The stroke layer is pure paint: hide it from assistive tech so
        // the words are read once, not twice (textContent still sees both;
        // that duplication is inherent to the two-layer technique).
        const strokeEl = mkText(true), fillEl = mkText(false);
        strokeEl.setAttribute("aria-hidden", "true");
        // Only the fill casts: the stroke copy is fatter than the glyphs
        // by the outline width, so its shadow would start further out and
        // land on top of the fill's own — the "shadow moved" double cast.
        strokeEl.style.textShadow = "none";
        let x = 0;
        const decos = [];
        const baseY = boxH - descent;
        for (const m of measured) {
            // SVG text cannot do text-decoration: redraw underline and
            // strike as lines over the fill, positioned from the font
            // size the way browsers place them.
            const runX0 = x;
            for (const k of m.tokens) {
                if (k.x != null) x = k.x;
                if (k.text) {
                    const ouW = (m.style.ouW > 0) ? m.style.ouW : width;
                    const ouC = m.style.ouC || color;
                    for (const layer of [0, 1]) {
                        if (layer === 0 && m.style.noOutline) continue;
                        const ts = document.createElementNS(_OC_SVG_NS, "tspan");
                        ts.setAttribute("x", x.toFixed(2));
                        ts.setAttribute("font-family", m.style.family);
                        ts.setAttribute("font-weight", m.style.weight);
                        ts.setAttribute("font-style", m.style.fontStyle);
                        // Per-run size: the verse number is 0.6em, and the
                        // line-level default would shrink every other word.
                        ts.setAttribute("font-size", String(m.style.size));
                        ts.textContent = k.text;
                        if (layer === 0) {
                            ts.setAttribute("fill", "none");
                            ts.setAttribute("stroke", ouC);
                            ts.setAttribute("stroke-width", String(2 * ouW));
                            ts.setAttribute("stroke-linejoin", "round");
                            ts.setAttribute("stroke-linecap", "round");
                            strokeEl.appendChild(ts);
                        } else {
                            ts.setAttribute("fill", m.style.color);
                            ts.setAttribute("stroke", "none");
                            if (m.style.shadow && m.style.shadow !== "none") {
                                ts.style.textShadow = m.style.shadow;
                            } else if (m.style.noShadow) {
                                ts.style.textShadow = "none";
                            }
                            fillEl.appendChild(ts);
                        }
                    }
                }
                x += k.advance;
            }
            if (m.style.deco === "underline" || m.style.deco === "line-through") {
                const size = m.style.size || 16;
                const dy = (m.style.deco === "underline") ? size * 0.10 : -size * 0.26;
                decos.push({ x0: runX0, x1: x, y: baseY + dy,
                             color: m.style.color,
                             w: Math.max(1.2, size * 0.055) });
            }
        }
        svg.appendChild(strokeEl);
        svg.appendChild(fillEl);
        for (const d of decos) {
            const ln = document.createElementNS(_OC_SVG_NS, "line");
            ln.setAttribute("x1", d.x0.toFixed(2));
            ln.setAttribute("x2", d.x1.toFixed(2));
            ln.setAttribute("y1", d.y.toFixed(2));
            ln.setAttribute("y2", d.y.toFixed(2));
            ln.setAttribute("stroke", d.color);
            ln.setAttribute("stroke-width", d.w.toFixed(2));
            ln.setAttribute("stroke-linecap", "round");
            svg.appendChild(ln);
        }
        frag.appendChild(svg);
        if (li < plan.length - 1) frag.appendChild(document.createElement("br"));
    }
    el.textContent = "";
    el.appendChild(frag);
    el.dataset.rcOcDone = key;
    return true;
}

// Restore pre-conversion markup so measuring and (re)conversion always
// start from pristine text. Per-payload innerHTML replacement already drops
// converted nodes, but auto-fit, theme-only changes and font arrival all
// re-enter conversion on the SAME nodes: without this they would measure
// padded SVGs (auto-fit over-shrinks) or find no markers left to convert.
function invalidateOutlines() {
    if (typeof verseText === "undefined" || !verseText) return;
    const restore = function (el) {
        el.innerHTML = el.dataset.rcOcSrc;
        if (el.dataset.rcOcW0) {
            el.classList.add("rc-oc");
            el.setAttribute("data-rc-oc-w", el.dataset.rcOcW0);
            el.setAttribute("data-rc-oc-c", el.dataset.rcOcC0 || "#000");
        }
        delete el.dataset.rcOcDone;
    };
    if (verseText.dataset.rcOcSrc !== undefined) {
        restore(verseText);
        return;
    }
    verseText.querySelectorAll("span").forEach(function (el) {
        if (el.dataset.rcOcSrc !== undefined) restore(el);
    });
}

function applyOutlineLayers() {
    const root = document.documentElement;
    const deck = (root.style.getPropertyValue("--rc-text-outline-value") || "").trim();
    const theme = (root.style.getPropertyValue("--rc-text-outline") || "").trim();
    if (!verseText) return;
    const block = _outlineParts(deck || theme);
    // Stale artifacts from older payloads must never survive: the block
    // element persists across payloads while its children do not.
    verseText.classList.remove("rc-oc");
    verseText.removeAttribute("data-rc-oc");
    verseText.style.removeProperty("--rc-oc-stroke");
    if (block && block !== "none") {
        // One conversion keeps every nested color, and the verseText stash
        // keeps nested run markers so a later invalidate can still restore
        // them. A nested run outline wins over the block for its own words
        // (innermost wins, like the cascade); the stroke layer carries it
        // per tspan. Runs marked data-rc-no opt out of the stroke and/or
        // the inherited shadow, so explicit offs survive the conversion.
        convertOutlineScope(verseText, block.width, block.color);
        return;
    }
    verseText.querySelectorAll(".rc-oc").forEach(function (el) {
        const w = parseFloat(el.getAttribute("data-rc-oc-w"));
        const c = el.getAttribute("data-rc-oc-c") || "#000";
        // Markers come off only on success, so a failed scope (exotic
        // content, no layout yet) is retried on the next pass.
        if (w > 0 && convertOutlineScope(el, w, c)) {
            el.classList.remove("rc-oc");
            el.removeAttribute("data-rc-oc");
            el.removeAttribute("data-rc-oc-w");
            el.removeAttribute("data-rc-oc-c");
        }
    });
}



function _outlineParts(value) {
    // A stored outline -> {width, color} for the layered outline, or null.
    const raw = String(value == null ? "" : value).trim();
    if (!raw || raw.toLowerCase() === "none" || raw.toLowerCase() === "off") return null;
    const m = /^(\d+(?:\.\d+)?)px\s+(#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?)$/i.exec(raw);
    const hex = (c) => { let d = String(c || "").replace("#", "");
                         if (d.length === 3) d = d.split("").map(x => x + x).join("");
                         return "#" + d.toLowerCase(); };
    // Bounds are OUTLINE_MIN_PX..OUTLINE_MAX_PX from core/constants.py (pinned by test_outline_width_bounds_match_core_constants).
    if (m) return { width: Math.max(1, Math.min(12, Math.round(parseFloat(m[1])))), color: hex(m[2]) };
    const c = _parseInlineColor(raw);
    return c ? { width: 1, color: c } : null;
}


function _colorA(color, alpha) {
    const d = color.replace("#", "");
    const r = parseInt(d.slice(0, 2), 16), g = parseInt(d.slice(2, 4), 16),
          b = parseInt(d.slice(4, 6), 16);
    return "rgba(" + r + ", " + g + ", " + b + ", " + alpha + ")";
}

// "none"/"off"/blank, or every numeric knob at zero (offsets, blur,
// opacity, distance, angle — hex colors stripped first so #000000 does
// not read as knobs). An all-zero shadow paints nothing, so say so
// explicitly instead of emitting invalid CSS the browser drops.
function _shadowIsNone(value) {
    const v = String(value == null ? "" : value).trim();
    if (!v || /^(none|off)$/i.test(v)) return true;
    const nums = v.replace(/#[0-9a-fA-F]{3,6}/g, " ").match(/-?[\d.]+/g) || [];
    return nums.length > 0 && nums.every(n => parseFloat(n) === 0);
}

// Convert a text_shadow value to CSS. Structured shadows omit `spread`:
// the text-shadow grammar has no spread component, and a fourth length
// would invalidate the whole declaration. A shared reference is left for
// core.theme_shared; block text shadows are not expanded there today, so
// it paints nothing rather than the literal "[object Object]".
function _textShadowCss(value) {
    if (value == null) return "";
    if (typeof value === "string") {
        const text = value.trim();
        return text ? (_shadowIsNone(text) ? "none" : text) : "";
    }
    if (typeof value === "object") {
        if ("shared" in value) return "";
        const length = (v) => {
            if (v == null || v === "") return "0px";
            return typeof v === "number" ? (v + "px") : String(v);
        };
        const inset = value.inset ? "inset " : "";
        return inset + length(value.x) + " " + length(value.y) + " "
            + length(value.blur) + " "
            + (value.color || "rgba(0,0,0,0.5)");
    }
    return "";
}

// Inline style for the verse number span. Authored values win over the
// stylesheet defaults in themes.css; absent values leave CSS in charge.
function _verseNumAttrs(vn, fallbackColor) {
    vn = vn || {};
    const parts = [];
    const add = (prop, value, unit) => {
        if (value == null || value === "") return;
        parts.push(prop + ":" + (typeof value === "number" ? value + unit : String(value)));
    };
    const color = vn.color || fallbackColor;
    if (color) parts.push("color:" + color);
    add("font-size", vn.size, "px");
    add("font-weight", vn.weight, "");
    add("opacity", vn.opacity, "");
    add("line-height", vn.line_height, "");
    add("vertical-align", vn.vertical_align, "");
    add("margin-right", vn.margin_right, "px");
    return parts.length ? ' style="' + parts.join(";") + '"' : "";
}

// "8px 40% 3px #000000" -> {size, opacity, distance, color} | null
function _parseShadow(value) {
    const v = String(value == null ? "" : value).trim();
    if (!v) return null;
    if (v.toLowerCase() === "none" || v.toLowerCase() === "off") return "none";
    const parts = v.split(/\s+/);
    // Trailing angle comes after the color ("... #hex 135"): a bare number
    // (or Ndeg) that is not a color. Defaults to 45 (down-right).
    let angle = 45;
    if (parts.length && parts[parts.length - 1].charAt(0) !== "#") {
        let tok = String(parts.pop()).toLowerCase();
        if (tok.endsWith("deg")) tok = tok.slice(0, -3);
        angle = Math.round(parseFloat(tok));
        if (isNaN(angle)) return null;
        angle = ((angle % 360) + 360) % 360;
    }
    let color = null;
    if (parts.length && parts[parts.length - 1].charAt(0) === "#") {
        color = _parseInlineColor(parts.pop());
        if (!color) return null;
    }
    const px = (tok) => {
        const s = String(tok).toLowerCase().endsWith("px")
            ? String(tok).slice(0, -2) : String(tok);
        const n = parseFloat(s);
        return isNaN(n) ? null : Math.round(n);
    };
    let size = null;
    if (parts.length) { size = px(parts.shift()); if (size === null) return null; }
    let opacity = 100;
    if (parts.length) {
        const tok = parts.shift();
        if (!/%$/.test(tok)) return null;
        opacity = Math.round(parseFloat(tok));
        if (isNaN(opacity)) return null;
    }
    let distance = 0;
    if (parts.length) { distance = px(parts.shift()); if (distance === null) return null; }
    if (parts.length) return null;                       // trailing junk
    if (!color || (size === null && opacity === 100 && distance === 0)) return null;
    if (size === null) size = 8;
    return {
        size: Math.max(1, Math.min(12, size)),
        opacity: Math.max(0, Math.min(100, opacity)),
        distance: Math.max(0, Math.min(12, distance)),
        color: color,
        angle: angle,
    };
}

// A hard text-shadow ring at a given thickness, opacity, distance and
// direction (degrees, 0 = east, 90 = south). distance 0 hugs the glyphs
// (an outline drawn in shadow).
function _shadowRing(sh) {
    // One blurred, offset shadow (classic text-shadow look). The old ring
    // stamped filled glyph copies, so stacked letter shapes showed instead
    // of a shadow. `size` is the blur radius here; distance/angle displace
    // the single copy (distance 0 reads as an outer glow).
    const alpha = Math.round(Math.max(0, Math.min(100, sh.opacity)) / 100 * 1000) / 1000;
    const rad = ((sh.angle === undefined ? 45 : sh.angle)) * Math.PI / 180;
    const dx = Math.round(sh.distance * Math.cos(rad));
    const dy = Math.round(sh.distance * Math.sin(rad));
    const blur = Math.max(0, sh.size);
    const paint = alpha >= 1 ? sh.color : _colorA(sh.color, alpha);
    return dx + "px " + dy + "px " + blur + "px " + paint;
}

function _shadowCss(value) {
    const sh = _parseShadow(value);
    if (!sh || sh === "none") return "";
    return "text-shadow:" + _shadowRing(sh);
}

function _themeOutline(t) {
    // A theme's outline is ONE property ("2px #000000"), the same knob a deck
    // run sets, so `outline=12` in the txt broadens it and `outline=none`
    // switches it off. Themes may declare `text_outline` directly, or keep
    // the legacy hard multi-direction `text_shadow`, which is an outline in
    // disguise (single color, zero blur) and is converted. Real drop shadows
    // (blur > 0, mixed colors) stay drop shadows.
    // Returns the canonical VALUE ("4px #000000"), never rendered CSS:
    // applyOutlineLayers() parses it with _outlineParts and builds the SVG.
    const explicit = String((t && t.text_outline) || "").trim();
    if (explicit) {
        // An explicit "none" is a decision, not an absence: outline off even
        // when a legacy hard text_shadow is present (it renders literally).
        if (explicit.toLowerCase() === "none" || explicit.toLowerCase() === "off") return "";
        const oc = _outlineParts(explicit);
        if (oc) return oc.width + "px " + oc.color;
    }
    const shadow = String((t && t.text_shadow) || "").trim();
    if (!shadow || shadow.toLowerCase() === "none") return "";
    let axis = 0, diagonal = 0;
    const colors = {};
    for (const part of shadow.split(",")) {
        const m = /^\s*(-?[\d.]+)(?:px)?\s+(-?[\d.]+)(?:px)?\s+(-?[\d.]+)(?:px)?\s+(#[0-9a-fA-F]{3,6})\s*$/i.exec(part);
        if (!m || parseFloat(m[3]) !== 0) return "";   // blur: a drop shadow
        const dx = parseFloat(m[1]), dy = parseFloat(m[2]);
        const mag = Math.sqrt(dx * dx + dy * dy);
        if (dy === 0) axis = Math.max(axis, Math.abs(dx));
        else if (dx === 0) axis = Math.max(axis, Math.abs(dy));
        else diagonal = Math.max(diagonal, mag);
        const c = _parseInlineColor(m[4]);
        if (!c) return "";
        colors[c] = true;
    }
    const keys = Object.keys(colors);
    if (keys.length !== 1) return "";
    // An 8-direction outline spells its thickness out on the axes; only fall
    // back to the corner magnitude when there are no axis offsets.
    const thickness = axis || diagonal;
    if (!(thickness > 0)) return "";
    return Math.min(12, Math.max(1, Math.round(thickness))) + "px " + keys[0];
}

function _outlineRing(value) {
    // The outline is a ring of hard text shadows, NOT -webkit-text-stroke:
    // a stroke straddles the glyph outline so half of it grows inwards and
    // eats the letterform (at 25px the word stops being readable). Shadows
    // only sit outside the glyph, and every shadow is painted before any
    // glyph fill, so a letter's outline ends up behind its neighbours'
    // fills instead of smearing over them. The ring resolution scales with
    // the thickness so the outer contour stays smooth, capped at 48.
    const raw = String(value == null ? "" : value).trim();
    let px = 1, color = null;
    const m = /^(\d+(?:\.\d+)?)px\s+(#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?)$/i.exec(raw);
    // Normalize 3-digit hex exactly like the Python parser does, so the three
    // renderers cannot drift on the same stored value.
    const hex = (c) => { let d = String(c || "").replace("#", "");
                         if (d.length === 3) d = d.split("").map(x => x + x).join("");
                         return "#" + d.toLowerCase(); };
    if (m) { px = parseFloat(m[1]); color = hex(m[2]); }
    else { color = _parseInlineColor(raw); }
    if (!color) return "";
    const r = Math.max(1, Math.min(12, Math.round(px)));
    const STEPS = Math.min(48, Math.max(12, Math.round(r * 1.9)));
    const parts = [], seen = {};
    for (let i = 0; i < STEPS; i++) {
        const a = (Math.PI * 2 * i) / STEPS;
        const dx = Math.round(Math.cos(a) * r);
        const dy = Math.round(Math.sin(a) * r);
        if (!dx && !dy) continue;   // dead-centre shadow would be invisible
        const key = dx + "," + dy;
        if (seen[key]) continue;    // small radii round several angles together
        seen[key] = true;
        parts.push(dx + "px " + dy + "px 0 " + color);
    }
    return parts.join(",");
}

function _outlineCss(value) {
    // The theme's own soft drop shadow rides along so an outlined run does
    // not lose the depth the un-outlined runs keep.
    const ring = _outlineRing(value);
    if (!ring) return "";
    return "text-shadow:" + ring
        + ",var(--rc-text-shadow,0 4px 12px rgba(0,0,0,0.4))";
}

function _parseInlineColor(value) {
    const m = /^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.exec((value || "").trim());
    if (!m) return null;
    let c = m[1];
    if (c.length === 3) c = c.split("").map(ch => ch + ch).join("");
    return "#" + c.toLowerCase();
}

function parseInlineParams(raw) {
    const params = {};
    let found = false;
    for (const seg of (raw || "").split(";")) {
        const s = seg.trim();
        if (!s) continue;
        const eq = s.indexOf("=");
        if (eq < 0) continue;
        const key = s.slice(0, eq).trim().toLowerCase();
        const value = s.slice(eq + 1);
        if (!_INLINE_KEYS.has(key)) continue;
        if (key === "size") {
            const n = parseInt(value, 10);
            if (!isNaN(n)) { params.size_nominal = n; found = true; }
        } else if (key === "bold" || key === "italics") {
            const v = value.trim().toLowerCase();
            if (_INLINE_TRUE.has(v)) { params[key] = true; found = true; }
            else if (_INLINE_FALSE.has(v)) { params[key] = false; found = true; }
        } else if (key === "color") {
            const c = _parseInlineColor(value);
            if (c) { params.color = c; found = true; }
        } else if (key === "case") {
            const v = value.trim().toLowerCase();
            if (v === "upper" || v === "lower" || v === "origin") {
                params.case = v; found = true;
            }
        } else if (key === "underline" || key === "strike" || key === "super" || key === "sub" || key === "hr") {
            const v = value.trim().toLowerCase();
            if (_INLINE_TRUE.has(v)) { params[key] = true; found = true; }
            else if (_INLINE_FALSE.has(v)) { params[key] = false; found = true; }
        } else if (key === "align") {
            const v = value.trim().toLowerCase();
            if (v === "left" || v === "center" || v === "right" || v === "justify") { params.align = v; found = true; }
        } else if (key === "dir") {
            const v = value.trim().toLowerCase();
            if (v === "rtl" || v === "ltr") { params.dir = v; found = true; }
        } else if (key === "spacing") {
            const n = parseFloat(value);
            if (!isNaN(n) && n >= 0.5 && n <= 3.0) { params.spacing = n; found = true; }
        } else if (key === "outline") {
            // legacy color-only ("#ff0000"), explicit thickness+color
            // ("2px #ff0000"), or an explicit off ("none"/"off").
            const v = String(value || "").trim();
            const low = v.toLowerCase();
            if (low === "none" || low === "off") {
                // Explicit off: the deck overrides an inherited outline.
                params.outline = "none"; found = true;
            } else if (_outlineRing(v)) {
                params.outline = v; found = true;
            }
        } else if (key === "shadow") {
            // "<size>px [opacity%] [distance px] #hex"; opacity/distance are
            // optional, "none" is an explicit off.
            const sh = _parseShadow(value);
            if (sh === "none") { params.shadow = "none"; found = true; }
            else if (sh) { params.shadow = value; found = true; }
        } else if (key === "font") {
            const v = (value || "").replace(/[;()\[\]"']/g, "").trim();
            if (v && v.length <= 60) { params.font = v; found = true; }
        }
    }
    return found ? params : null;
}

function spanStyle(p) {
    // Shared contract with core/slide_parser._span_style — keep in sync.
    const styles = [];
    if (p.color) styles.push("color:" + p.color);
    if (p.size_nominal != null) styles.push("font-size:" + p.size_nominal + "px");
    if (p.bold === true) styles.push("font-weight:700");
    else if (p.bold === false) styles.push("font-weight:400");
    if (p.italics === true) styles.push("font-style:italic");
    else if (p.italics === false) styles.push("font-style:normal");
    if (p.case === "upper") styles.push("text-transform:uppercase");
    else if (p.case === "lower") styles.push("text-transform:lowercase");
    else if (p.case === "origin") styles.push("text-transform:none");
    const deco = [];
    if (p.underline === true) deco.push("underline");
    if (p.strike === true) deco.push("line-through");
    if (deco.length) styles.push("text-decoration:" + deco.join(" "));
    else if (p.underline === false || p.strike === false) styles.push("text-decoration:none");
    if (p.align) styles.push("display:inline-block;width:100%;text-align:" + p.align);
    if (p.spacing != null) styles.push("line-height:" + p.spacing);
    // An outline needs a duplicated stroke layer (see .rc-oc in the
    // stylesheet), so it is NOT emitted here; _outlineRun() builds it from
    // p.outline once the run element exists.
    if (p.outline === "none") {
        // Explicit off: drop any inherited outline and shadow for this run.
        styles.push("text-shadow:none");
    }
    if (p.shadow === "none") {
        styles.push("text-shadow:none");
    } else if (p.shadow) {
        const sc = _shadowCss(p.shadow);
        if (sc) styles.push(sc);
    }
    if (p.dir) styles.push("direction:" + p.dir + ";unicode-bidi:embed");
    if (p.font) styles.push("font-family:'" + String(p.font).replace(/'/g, "") + "'");
    return styles.join(";");
}

// WHAT: render supported inline colored/styled runs as inline HTML spans.
// WHY: inline runs must not defeat block-level text alignment.
// RULES: unknown syntax stays literal; runs are not split per word; breaks are
//        separate; no style is applied to `text-align` or `text-align-last`.
// INVARIANT: rendered text content is preserved for supported inline runs.
// SEE: tests/test_display_js.py renderInlineColors tests.
function renderInlineColors(text) {
    const raw = text || "";
    const runRe = /\[([^\[\]]+?)(?:\s*\(([^()]*)\))?\]/g;
    let out = "", last = 0, m;
    while ((m = runRe.exec(raw)) !== null) {
        // Bare \n markers outside brackets convert straight to breaks.
        out += raw.slice(last, m.index).replace(/\\n/g, "<br/>");
        const runText = m[1], runParams = m[2];
        if (runParams === undefined) {
            if (runText.trim() === "\\n") {
                out += '<span style=""><br/></span>';  // bare [\n] gap
            } else {
                out += m[0];  // literal — keep brackets as typed
            }
        } else {
            const parsed = parseInlineParams(runParams);
            if (parsed) {
                if (parsed.hr === true) {
                    out += '<div style="border-top:2px solid currentColor;margin:8px 0"></div>';
                } else {
                    const disp = runText.trim();
                    let inner = disp;
                    if (parsed.super === true) inner = "<sup>" + disp + "</sup>";
                    else if (parsed.sub === true) inner = "<sub>" + disp + "</sub>";
                    if (disp === "" || disp === "\\n") {
                        out += '<span style="' + spanStyle(parsed) + '"><br/></span>';
                    } else {
                        // An outline becomes a duplicated stroke layer behind
                        // the glyphs; everything else rides the inline style.
                        // Explicit offs ride as data markers: the block SVG
                        // conversion destroys the inline text-shadow:none,
                        // so it must know which runs opted out of the
                        // stroke and of the inherited shadow.
                        const noAttrs = [];
                        if (parsed.outline === "none") noAttrs.push("outline");
                        if (parsed.shadow === "none") noAttrs.push("shadow");
                        const noStr = noAttrs.length
                            ? ' data-rc-no="' + noAttrs.join(" ") + '"' : "";
                        const body = (parsed.outline && parsed.outline !== "none")
                            ? _outlineRun(inner, _attrEscape(disp), parsed.outline)
                            : inner;
                        out += '<span' + noStr + ' style="' + spanStyle(parsed) + '">' + body + '</span>';
                    }
                }
            } else {
                const legacyText = /^(.*):\s*$/.exec(runText);
                const legacyHex = _parseInlineColor(runParams);
                if (legacyText && legacyHex) {
                    out += '<span style="color:' + legacyHex + '">' + legacyText[1] + '</span>';
                } else {
                    out += m[0];
                }
            }
        }
        last = m.index + m[0].length;
    }
    out += raw.slice(last).replace(/\\n/g, "<br/>");
    return out.replace(/\r?\n/g, "<br/>");
}

// Source fields compared per block for transition triggering. A re-broadcast
// with the same words (theme restyle, queue refresh) must stay silent.
function _payloadSources(payload) {
    const s = { text: "", reference: "", translation: "", title: "" };
    if (!payload || payload.action !== "display") return s;
    // Slides carry their body in slots, never payload.text, and
    // their ref embeds the section ("Title · Section"). A section
    // is invisible to the display: neither the ref nor the section
    // word in it may register as a content change. The slots body
    // (what the renderer actually paints) is the text source.
    const slots = payload.slots && typeof payload.slots === "object"
        ? payload.slots : null;
    if (payload.content === "slide" || slots) {
        if (slots) {
            s.text = Object.keys(slots).sort().map(
                key => slots[key] == null ? "" : String(slots[key])
            ).join("\n");
        } else if (payload.text != null) {
            s.text = String(payload.text);
        }
        return s;
    }
    s.text = payload.text == null ? "" : String(payload.text);
    s.title = payload.title == null ? "" : String(payload.title);
    if (payload.reference != null) {
        s.reference = String(payload.reference);
    } else if (payload.book && payload.chapter && payload.verse) {
        s.reference = payload.book + " " + payload.chapter + ":" + payload.verse;
    } else if (payload.ref != null) {
        const m = String(payload.ref).match(/^\[([^\]]+)\]\s*(.+)$/);
        if (m) {
            s.reference = m[2];
            if (payload.translation == null) s.translation = m[1];
        } else {
            s.reference = String(payload.ref);
        }
    }
    if (payload.translation != null) s.translation = String(payload.translation);
    return s;
}

function _changedSources(previous, current) {
    const a = _payloadSources(previous);
    const b = _payloadSources(current);
    const changed = {
        text: a.text !== b.text,
        reference: a.reference !== b.reference,
        translation: a.translation !== b.translation,
        title: a.title !== b.title,
    };
    changed.any = changed.text || changed.reference
        || changed.translation || changed.title;
    return changed;
}

function _paintDisplay(data) {
    resetTheme();
    if (data.theme_data) {
        applyTheme(data.theme_data, data.slide_format);
        document.body.className = "";
    } else if (data.theme) {
        document.body.className = "theme-" + data.theme;
    }

    // S12b: every container count uses the one renderer. Content adapters
    // feed _renderMultiContainers; no single-container renderer exists.
    _renderMultiContainers(data || {});
    _layoutSplitUnits(_currentTheme);
}

function _renderDisplay(data, silent, changed, phase) {
    _cancelAllAnimations();
    _paintDisplay(data);

    if (!silent) {
        const total = phase ? _runAnimation(phase, changed) : 0;
        _prevPayload = data;
        _motionState = "shown";
        _currentKind = data.kind || "other";
        _publishMotion();
        _scheduleSustain(total);
    }
}

// ─── Motion state ─────────────────────────────────────────────────
// Mirrors core/motion_state.py. The renderer only executes actions; the
// ordering/coverage policy comes from the Python state machine and the
// theme's `motion` object.
let _motionState = "empty";
let _motionCovered = "empty";
let _sustainTimer = null;
let _sustainToken = 0;
let _currentKind = "other";
let _lastPlan = null;
// A display payload that arrives without a content kind is treated as
// "other" (the OUT/IN path, never a silent scripture transition). The flag
// survives until the next labelled payload or a clear so the warning is not
// lost while that content is on screen.
let _kindUnlabelled = false;

// Page-side observable state (tests + the optional ?debug=1 readout).
window.__rcMotionState = {
    state: "empty", covered: "empty", kind: "other",
    unlabelled: false, plan: null
};

function _publishMotion() {
    if (typeof window === "undefined") return;
    window.__rcMotionState = {
        state: _motionState,
        covered: _motionCovered,
        kind: _currentKind,
        unlabelled: _kindUnlabelled,
        plan: _lastPlan ? {
            old: _lastPlan.old, new: _lastPlan.new,
            phases: _lastPlan.phases.slice(),
            order: _lastPlan.order || "sequential",
            offset_ms: _lastPlan.offset_ms || 0
        } : null
    };
    _updateDebug();
}

// ?debug=1 readout: last plan, kinds compared, phases and the overlap layers.
// Absent by default, so OBS and normal browser tabs are untouched.
let _debugEl = null;

function _debugEnabled() {
    try {
        return typeof location !== "undefined"
            && /(?:^|[?&])debug=1(?:&|$)/.test(location.search || "");
    } catch (e) {
        return false;
    }
}

function _updateDebug() {
    if (!_debugEnabled() || typeof document === "undefined"
        || !document.createElement || !document.body) return;
    if (!_debugEl) {
        _debugEl = document.createElement("div");
        _debugEl.id = "rc-motion-debug";
        _debugEl.style.cssText = "position:fixed;left:8px;bottom:8px;"
            + "z-index:2147483647;padding:4px 6px;background:rgba(0,0,0,.65);"
            + "color:#fff;font:11px/1.4 monospace;white-space:pre;"
            + "pointer-events:none;";
        document.body.appendChild(_debugEl);
    }
    const plan = _lastPlan;
    let text = "state " + _motionState + " | kind " + _currentKind
        + (_kindUnlabelled ? " | UNLABELLED" : "");
    if (plan) {
        text += "\n" + plan.old + " -> " + plan.new
            + "\n" + plan.phases.join(" -> ");
        if (plan.order === "overlap") {
            text += "\noverlap offset " + (plan.offset_ms || 0) + "ms";
        }
    }
    if (_overlapInfo) {
        text += "\noutgoing clone (" + _overlapInfo.outgoing
            + ") | incoming live (" + _overlapInfo.incoming + ")";
    }
    _debugEl.textContent = text;
}

// Cloak must blank the canvas background too, not just its containers.
function _setPageHidden(hidden) {
    if (typeof stage !== "undefined" && stage && stage.style) {
        stage.style.visibility = hidden ? "hidden" : "";
    }
}

function _themeMotion(theme) {
    const m = theme && theme.motion;
    return {
        in_out: (m && m.in_out) || "sequential",
        transition: (m && m.transition) || "sequential",
        sustain_when_cloaked: (m && m.sustain_when_cloaked) || "pause",
        deck_steps: (m && m.deck_steps) || "out_in"
    };
}

function _setContainersHidden(hidden) {
    if (typeof container !== "undefined" && container) {
        container.classList.toggle("hidden", !!hidden);
    }
    if (typeof document !== "undefined" && document.querySelectorAll) {
        document.querySelectorAll(".rc-dynamic-container").forEach(function (el) {
            // The frozen outgoing layer keeps its own copy visible.
            if (el.closest && el.closest(".rc-overlap-layer")) return;
            el.classList.toggle("hidden", !!hidden);
        });
    }
    // A cloaked container must take its border shadow with it.
    _syncBorderShadowVisibility();
}

function _sustainTargets(theme) {
    const plan = [];
    if (!theme || (theme.schema_version !== 2 && theme.schema_version !== 3)) {
        return plan;
    }
    _animationTargets(theme).forEach(function (t) {
        if (!t.anim) return;
        if (!t.anim.sustain) return;
        const def = _resolveSlotDef(t.anim.sustain, theme.animations || {}, "in");
        if (def) {
            plan.push({ el: t.el, def: def, kind: t.kind, anim: t.anim });
        }
    });
    return plan;
}

function _stopSustain() {
    _sustainToken++;
    if (_sustainTimer) {
        clearTimeout(_sustainTimer);
        _sustainTimer = null;
    }
    // AN10: stopping Sustain ends the base-layer animations too, not
    // only a delayed start.
    _sustainAnims.forEach(function (anim) {
        try { anim.cancel(); } catch (e) {}
    });
    _sustainAnims.clear();
}

function _sustainAllowed(theme) {
    if (_motionState === "shown") return true;
    return _motionState === "cloaked"
        && _motionCovered === "shown"
        && _themeMotion(theme).sustain_when_cloaked === "run";
}

function _startSustain(theme) {
    _stopSustain();
    theme = theme || _currentTheme;
    if (_reducedMotion() || !_sustainAllowed(theme)) return;
    const plan = _sustainTargets(theme);
    if (!plan.length) return;
    // One infinite animation per target: no timer loop, no frame gap
    // between iterations. _stopSustain() ends them.
    plan.forEach(function (p) {
        if (p.def) {
            _playElementAnimation(p.el, p.def, {
                kind: p.kind, phase: "sustain", iterations: Infinity,
                base: true
            });
        }
    });
}

function _scheduleSustain(delay) {
    // AN10 rule 3: a base layer already running underneath a phase
    // keeps its timeline when the phase finishes; scheduling a fresh
    // start is only for content whose Sustain has not begun yet
    // (after Entry, or after a pair's incoming phase).
    if (_sustainAnims.size) return;
    _stopSustain();
    if (delay > 0) {
        const token = _sustainToken;
        _sustainTimer = setTimeout(function () {
            _sustainTimer = null;
            if (token !== _sustainToken) return;
            _startSustain(_currentTheme);
        }, delay);
        return;
    }
    _startSustain(_currentTheme);
}

function _motionAllChanged() {
    return { any: true, text: true, border: true };
}

// ─── Deterministic sequencer ───────────────────────────────────────
// One sequencer owns every animation start and cancel for one surface.
// The live Display uses _displaySeq; Designer Play all gets a separate
// instance from the same factory so neither can read the other's state.
function _makeSequencer(name) {
    const seq = {
        name: name,
        token: 0,
        active: false,
        run: null,
        timers: new Set(),
        tickers: new Set()
    };
    seq.clearTimers = function () {
        seq.timers.forEach(function (id) { clearTimeout(id); });
        seq.timers.clear();
        seq.tickers.forEach(function (id) { clearInterval(id); });
        seq.tickers.clear();
    };
    // A scheduled callback is bound to the token at schedule time. Any
    // cancel or new action increments the token, so a stale callback can
    // never run, even if a platform fires a timer late.
    seq.schedule = function (delay, fn) {
        const token = seq.token;
        const wait = Math.max(0, Number(delay) || 0);
        if (wait <= 0) {
            if (token === seq.token) fn(token);
            return null;
        }
        let id = null;
        id = setTimeout(function () {
            seq.timers.delete(id);
            if (token === seq.token) fn(token);
        }, wait);
        seq.timers.add(id);
        return id;
    };
    seq.every = function (ms, fn) {
        const token = seq.token;
        const wait = Math.max(1, Number(ms) || 1);
        const id = setInterval(function () {
            if (token === seq.token) fn(token);
        }, wait);
        seq.tickers.add(id);
        return id;
    };
    seq.cancel = function (opts) {
        const run = seq.run;
        seq.token++;
        seq.clearTimers();
        seq.run = null;
        seq.active = false;
        if (seq.onCancel) seq.onCancel(run, opts || {});
        return run;
    };
    return seq;
}

// Sequential step runner shared with Designer Play all. Each step may
// delay before start, run synchronously, then wait its duration before
// the next step. All waits use the sequencer's token-guarded schedule.
function _runSequencerSteps(seq, steps, onDone) {
    let index = 0;
    function advance() {
        if (index >= steps.length) {
            seq.run = null;
            seq.active = false;
            if (onDone) onDone(seq.token);
            return;
        }
        const step = steps[index++];
        const token = seq.token;
        const begin = function (tok) {
            if (tok !== seq.token) return;
            if (step.run) step.run(tok);
            const duration = typeof step.duration === "function"
                ? Number(step.duration()) || 0
                : Number(step.duration) || 0;
            if (duration > 0) {
                seq.schedule(duration, function (nextTok) {
                    if (nextTok === token) advance();
                });
            } else {
                advance();
            }
        };
        const delay = typeof step.delay === "function"
            ? Number(step.delay()) || 0 : Number(step.delay) || 0;
        if (delay > 0) {
            seq.schedule(delay, begin);
        } else {
            begin(token);
        }
    }
    advance();
}

const _displaySeq = _makeSequencer("display");
_displaySeq.rawCancel = function (keepSustain) {
    _cancelAllAnimations(!!keepSustain);
};
_displaySeq.onCancel = function (run, opts) {
    // Cancel the running animation and apply its end state at once. The
    // caller then starts the new action on that settled state.
    _cancelAllAnimations(!!opts.keepSustain);
};

function _displaySequencerState() {
    return {
        name: _displaySeq.name,
        token: _displaySeq.token,
        active: _displaySeq.active,
        run: _displaySeq.run ? _displaySeq.run.kind : null
    };
}
if (typeof window !== "undefined") {
    window.__rcDisplaySequencerState = _displaySequencerState;
}

function _displayPlayPlan(plan, phase) {
    let total = 0;
    (plan || []).forEach(function (p) {
        if (!p || !p.def) return;
        const played = _playElementAnimation(p.el, p.def,
            { kind: p.kind, phase: phase });
        if (played) total = Math.max(total, _phaseDuration(p.def, played));
    });
    return total;
}

function _displayHideAll() {
    if (typeof container !== "undefined" && container) {
        container.classList.add("hidden");
        container.style.animation = "";
    }
    if (typeof document !== "undefined" && document.querySelectorAll) {
        document.querySelectorAll(".rc-dynamic-container").forEach(function (el) {
            el.classList.add("hidden");
        });
    }
    _syncBorderShadowVisibility();
}

function _displayCommitPair(run) {
    if (!run || run.renderedIncoming) return;
    _displaySeq.rawCancel(false);
    _paintDisplay(run.pending);
    run.renderedIncoming = true;
    _prevPayload = run.pending;
    _currentKind = run.newKind;
}

function _displayApplyRunEnd(run) {
    if (!run) return;
    if (run.kind === "pair") {
        _displayCommitPair(run);
        _setPageHidden(false);
        _setContainersHidden(false);
        _motionState = "shown";
        _startSustain(_currentTheme);
    } else if (run.kind === "entry" || run.kind === "in") {
        _setPageHidden(false);
        _setContainersHidden(false);
        _motionState = "shown";
        _scheduleSustain(0);
    } else if (run.kind === "exit") {
        _stopSustain();
        _setContainersHidden(true);
        _motionState = "out";
    } else if (run.kind === "clear") {
        _stopSustain();
        _displayHideAll();
        _motionState = "empty";
        _motionCovered = "empty";
        _prevPayload = null;
    }
}

// Latest action wins: stop the old run, settle its end state, clear the
// sequencer and hand control to the new action.
function _displayInterrupt() {
    const run = _displaySeq.run;
    _displaySeq.cancel({ keepSustain: true });
    _displayApplyRunEnd(run);
    _publishMotion();
}

function _displayStartEntry(data, changed, kind) {
    const seq = _displaySeq;
    const token = seq.token;
    seq.run = { kind: "entry", pending: data, changed: changed,
                newKind: kind, renderedIncoming: true };
    seq.active = true;
    _displaySeq.rawCancel(false);
    _paintDisplay(data);
    _prevPayload = data;
    _currentKind = kind;
    _setPageHidden(false);
    _setContainersHidden(false);
    _motionState = "shown";
    const total = _reducedMotion() ? 0
        : _runAnimation("entry", changed);
    _publishMotion();
    if (total > 0) {
        seq.schedule(total, function () {
            _displayFinishEntry(token, kind);
        });
    } else {
        _displayFinishEntry(token, kind);
    }
}

function _displayFinishEntry(token, kind) {
    const seq = _displaySeq;
    if (token !== seq.token) return;
    seq.run = null;
    seq.active = false;
    _currentKind = kind;
    _motionState = "shown";
    _setPageHidden(false);
    _setContainersHidden(false);
    _scheduleSustain(0);
    _publishMotion();
}

function _displayStartIn(kind) {
    const seq = _displaySeq;
    const token = seq.token;
    seq.run = { kind: "in", pending: _prevPayload,
                changed: _motionAllChanged(), newKind: kind,
                renderedIncoming: true };
    seq.active = true;
    _setContainersHidden(false);
    _setPageHidden(false);
    _motionState = "shown";
    const total = _reducedMotion() ? 0
        : _runAnimation("entry", _motionAllChanged());
    _publishMotion();
    if (total > 0) {
        seq.schedule(total, function () { _displayFinishEntry(token, kind); });
    } else {
        _displayFinishEntry(token, kind);
    }
}

function _displayStartExit() {
    const seq = _displaySeq;
    const theme = _currentTheme || (_prevPayload && _prevPayload.theme_data);
    const plan = _reducedMotion() ? [] : _collectExit(theme);
    const run = { kind: "exit", pending: _prevPayload,
                  newKind: _currentKind, renderedIncoming: true };
    seq.run = run;
    _motionState = "out";
    const total = _displayPlayPlan(plan, "out");
    _publishMotion();
    if (total <= 0) {
        seq.run = null;
        seq.active = false;
        _stopSustain();
        _setContainersHidden(true);
        _publishMotion();
        return;
    }
    const token = seq.token;
    seq.active = true;
    seq.schedule(total, function () {
        if (token !== seq.token || seq.run !== run) return;
        seq.run = null;
        seq.active = false;
        if (_motionState === "out") {
            _stopSustain();
            _setContainersHidden(true);
        }
        _publishMotion();
    });
}

function _displayStartOverlap(data, changed, phases, outPlan, offset, kind) {
    const seq = _displaySeq;
    const token = seq.token;
    const run = seq.run;
    const vars = _snapshotRootThemeVars();
    const layer = _captureOverlapLayer(outPlan, phases[0]);
    // Capture the old DOM first; then paint the target and start its
    // Sustain base layer before any incoming phase.
    _displaySeq.rawCancel(false);
    _paintDisplay(data);
    run.renderedIncoming = true;
    _prevPayload = data;
    _currentKind = kind;
    _setPageHidden(false);
    _setContainersHidden(false);
    _motionState = "shown";
    _startSustain(_currentTheme);

    let outTotal = 0;
    let actualOffset = offset;
    if (layer && _attachOverlapLayer(layer, vars)) {
        outTotal = _displayPlayPlan(layer.targets, "out");
        _setContainersHidden(true);
        _overlapInfo = { offset_ms: offset, outgoing: layer.targets.length,
                         incoming: 0 };
    } else {
        actualOffset = 0;
    }
    const incomingPhase = phases[1] === "transition_in" ? "in" : "entry";
    let inTotal = 0;

    function startIncoming() {
        if (token !== seq.token) return;
        _setContainersHidden(false);
        const before = _animatedEls.size;
        inTotal = _reducedMotion() ? 0
            : _runAnimation(incomingPhase, _motionAllChanged());
        if (_overlapInfo) {
            _overlapInfo.incoming = _animatedEls.size - before;
            _publishMotion();
        }
        const total = Math.max(outTotal, actualOffset + inTotal);
        const wait = Math.max(0, total - actualOffset);
        const finish = function () {
            if (token !== seq.token || seq.run !== run) return;
            _removeOverlapLayer();
            _displayFinishEntry(token, kind);
        };
        if (wait > 0) seq.schedule(wait, finish);
        else finish();
    }

    if (actualOffset > 0) {
        seq.schedule(actualOffset, startIncoming);
    } else {
        startIncoming();
    }
    _publishMotion();
}

function _displayStartPair(data, changed, phases, oldTheme, kind, motion, oldKind,
                           forceOverlap) {
    const seq = _displaySeq;
    const transitionPair = phases[0] === "transition_out";
    const pairMode = transitionPair ? motion.transition : motion.in_out;
    const overlap = (forceOverlap || pairMode === "overlap")
        && !_reducedMotion()
        && _overlapSupported(data.theme_data || _currentTheme)
        && _overlapSupported(oldTheme);
    const offset = overlap
        ? _overlapOffset(data.theme_data || _currentTheme) : 0;
    _lastPlan = { old: oldKind || "other", new: kind, phases: phases.slice(),
                  order: overlap ? "overlap" : "sequential",
                  offset_ms: offset };
    _motionState = "shown";
    const run = { kind: "pair", pending: data, changed: changed,
                  newKind: kind, phases: phases.slice(),
                  renderedIncoming: false };
    seq.run = run;
    seq.active = true;
    const outPlan = _reducedMotion() ? []
        : (phases[0] === "transition_out"
            ? _collectTransitionOut(oldTheme, changed)
            : _collectExit(oldTheme));
    _publishMotion();
    if (overlap && outPlan.length) {
        _displayStartOverlap(data, changed, phases, outPlan, offset, kind);
        return;
    }
    // Sequential: outgoing plays over the old content while its Sustain
    // base layer keeps running underneath.
    const outTotal = _displayPlayPlan(outPlan, "out");
    const token = seq.token;
    function startIncoming() {
        if (token !== seq.token) return;
        _displayCommitPair(run);
        _setPageHidden(false);
        _setContainersHidden(false);
        _motionState = "shown";
        _startSustain(_currentTheme);
        const incomingPhase = phases[1] === "transition_in" ? "in" : "entry";
        const inTotal = _reducedMotion() ? 0
            : _runAnimation(incomingPhase, _motionAllChanged());
        _publishMotion();
        if (inTotal > 0) {
            seq.schedule(inTotal, function () {
                _displayFinishEntry(token, kind);
            });
        } else {
            _displayFinishEntry(token, kind);
        }
    }
    if (outTotal > 0) seq.schedule(outTotal, startIncoming);
    else startIncoming();
}

function _displayStartClear(silent) {
    // FINAL RULE: Clear is NOTHING. No Exit phase plays; the screen
    // is hidden at once, exactly like a silent clear always was.
    _displayInterrupt();
    _stopSustain();
    _motionState = "empty";
    _motionCovered = "empty";
    _currentKind = "other";
    _kindUnlabelled = false;
    _publishMotion();
    _displayHideAll();
    _prevPayload = null;
    _displaySeq.rawCancel(false);
}

// ANIMATION TRIGGERS FINAL RULE: one decision decides Entry, Exit,
// Transition or NOTHING from what is visible on this output and what
// is coming in. A deck is one source; all scripture is one source; a
// section is never a source. Which button, key, tab or queue sent it
// does not matter, and no other code may start these three phases on
// the live path (the Out/In actions keep their own Exit/Entry replay,
// Clear is NOTHING, silent and cloak-staged sends paint silently).
//
//   same deck, any section        Transition
//   scripture to scripture        Transition
//   deck A to a different deck    awareness ON: Transition (overlap)
//                                 awareness OFF: Exit, then Entry
//   deck to scripture or reverse  Exit, then Entry
//   anything else                 NOTHING
function _triggerSource(payload, kindHint) {
    if (!payload) return {type: "none"};
    const kind = payload.kind || kindHint || "";
    const content = payload.content || "";
    if (kind === "scripture" || content === "verse") {
        return {type: "scripture"};
    }
    if (content === "slide" || kind === "freeform"
        || payload.deck_id != null || payload.deck_title != null
        || payload.slots) {
        return {
            type: "deck",
            id: payload.deck_id != null ? String(payload.deck_id) : null,
            title: payload.deck_title || "",
        };
    }
    return {type: "other"};
}

function _animationTrigger(previous, data, changed, oldKind, kind) {
    const transition = {kind: "pair",
                        phases: ["transition_out", "transition_in"],
                        overlap: false};
    if (!previous || previous.action !== "display") {
        return {kind: "entry"};
    }
    if (!changed || !changed.any) {
        return {kind: "nothing"};
    }
    const from = _triggerSource(previous, oldKind);
    const to = _triggerSource(data, kind);
    // CAT15 rule kept: awareness ON with the same item type forces
    // the overlap form of a Transition, whatever the theme's order.
    const awareSameType = data.content_aware_transition === true
        && previous.content === data.content
        && (data.content === "verse" || data.content === "slide");
    if (from.type === "scripture" && to.type === "scripture") {
        return {kind: "pair", phases: transition.phases,
                overlap: awareSameType};
    }
    if (to.type === "deck" && to.id == null) {
        // A deck payload must carry its deck_id (every sender in the
        // app now does). Titles are never identity: two decks can
        // share one. Log it and treat the deck as a different source.
        console.error("RhemaCast: deck payload without deck_id: ",
                      data.ref || data.deck_title || "");
    }
    if (from.type === "deck" && to.type === "deck") {
        const sameDeck = from.id != null && to.id != null
            && from.id === to.id;
        if (sameDeck) {
            return {kind: "pair", phases: transition.phases,
                    overlap: awareSameType};
        }
        if (awareSameType) {
            return {kind: "pair",
                    phases: ["transition_out", "transition_in"],
                    overlap: true};
        }
        return {kind: "pair", phases: ["out", "in"], overlap: false};
    }
    if ((from.type === "scripture" && to.type === "deck")
        || (from.type === "deck" && to.type === "scripture")) {
        return {kind: "pair", phases: ["out", "in"], overlap: false};
    }
    return {kind: "nothing"};
}

function handlePayload(data, silent) {
    if (data.action === "cloak") {
        _displayInterrupt();
        _stopSustain();
        _motionCovered = _motionState === "out" ? "out"
            : (_motionState === "empty" ? "empty" : "shown");
        _motionState = "cloaked";
        _setContainersHidden(true);
        _setPageHidden(true);
        _publishMotion();
        // `run` keeps sustain alive behind the cloak; the default `pause`
        // leaves it stopped until uncloak.
        if (_motionCovered === "shown"
            && _themeMotion(_currentTheme).sustain_when_cloaked === "run") {
            _startSustain(_currentTheme);
        }
        return;
    }

    if (data.action === "uncloak") {
        if (_motionState !== "cloaked") return;
        const reveal = data.reveal !== false;
        if (reveal) {
            _motionState = "shown";
            _setContainersHidden(false);
            _setPageHidden(false);
            _scheduleSustain(0);
        } else {
            // The operator commanded blank, possibly Out behind the cloak
            // (which never reached us). The screen is Out, so In can replay
            // the entry: blank is a state, not a one-way trip.
            _motionState = "out";
            _motionCovered = "out";
            _setContainersHidden(true);
            _setPageHidden(true);
        }
        _publishMotion();
        return;
    }

    if (data.action === "out") {
        if (_motionState === "cloaked" || _motionState === "out"
            || _motionState === "empty" || !_prevPayload) return;
        _displayInterrupt();
        if (_motionState !== "shown" || !_prevPayload) return;
        _displayStartExit();
        return;
    }

    if (data.action === "in") {
        if (_motionState === "cloaked" || _motionState === "empty"
            || !_prevPayload) return;
        _displayInterrupt();
        if (_motionState === "empty" || !_prevPayload) return;
        _displayStartIn(_currentKind);
        return;
    }

    if (data.action === "clear") {
        _displayStartClear(!!silent);
        return;
    }

    if (data.action !== "display") return;

    const previousKind = _currentKind;
    // Pairing rule: an unlabelled payload is "other", so it plays OUT/IN
    // instead of borrowing the scripture transition path. The warning makes
    // a sender that forgot to label visible in the console.
    const declaredKind = typeof data.kind === "string" ? data.kind.trim() : "";
    _kindUnlabelled = !declaredKind || !!data.kind_missing;
    if (_kindUnlabelled) {
        console.warn("RhemaCast display payload has no kind; "
            + "treating it as other (OUT/IN):", data.ref || data.reference || "");
    }
    _currentKind = declaredKind || "other";
    const kind = _currentKind;

    if (_motionState === "cloaked") {
        // Contents staged behind the cloak update silently so the eventual
        // uncloak reveals them with no entry. Cloak still wins.
        _displayInterrupt();
        _stopSustain();
        _displaySeq.rawCancel(false);
        _paintDisplay(data);
        _prevPayload = data;
        _motionCovered = "shown";
        _setContainersHidden(true);
        _setPageHidden(true);
        if (_themeMotion(_currentTheme).sustain_when_cloaked === "run") {
            _startSustain(_currentTheme);
        }
        _publishMotion();
        return;
    }

    // Latest action wins: settle any running animation first, then compare
    // against the settled content.
    _displayInterrupt();
    const previous = _prevPayload;
    const oldKind = previous ? (previous.kind || previousKind || "other")
                             : previousKind;
    _setPageHidden(false);
    const changed = _changedSources(previous, data);

    if (silent) {
        _displaySeq.rawCancel(false);
        _paintDisplay(data);
        _prevPayload = data;
        _motionState = "shown";
        _setPageHidden(false);
        _setContainersHidden(false);
        _scheduleSustain(0);
        _publishMotion();
        return;
    }

    const motion = _themeMotion(data.theme_data || _currentTheme);
    // FINAL RULE: the one trigger decision. Every live send path goes
    // through _animationTrigger; nothing else picks phases here.
    const decision = _animationTrigger(previous, data, changed, oldKind, kind);

    if (previous && previous.action === "display" && changed.any
        && _motionState !== "out") {
        if (decision.kind === "nothing") {
            // Anything else (and any unlisted pairing): the new
            // content paints at once, no phase plays.
            _lastPlan = null;
            _displaySeq.rawCancel(false);
            _paintDisplay(data);
            _prevPayload = data;
            _currentKind = kind;
            _motionState = "shown";
            _setContainersHidden(false);
            _scheduleSustain(0);
            _publishMotion();
            return;
        }
        const oldTheme = _currentTheme || previous.theme_data;
        _displayStartPair(data, changed, decision.phases, oldTheme, kind,
                          motion, oldKind, decision.overlap === true);
        return;
    }

    // First content, a re-broadcast of the same content, or resync.
    if (!previous || previous.action !== "display"
        || _motionState === "out") {
        _displayStartEntry(data, changed, kind);
        return;
    }
    // Same content: render silently, no phase animation, sustain stays live.
    _lastPlan = null;
    _displaySeq.rawCancel(false);
    _paintDisplay(data);
    _prevPayload = data;
    _currentKind = kind;
    _motionState = "shown";
    _setContainersHidden(false);
    _scheduleSustain(0);
    _publishMotion();
}

function refreshPayload(data) {
    return new Promise(function(resolve) {
        handlePayload(data, true);
        requestAnimationFrame(function() {
            requestAnimationFrame(function() { resolve(1); });
        });
    });
}

function refreshClear() {
    return new Promise(function(resolve) {
        handlePayload({action: "clear"}, true);
        requestAnimationFrame(function() {
            requestAnimationFrame(function() { resolve(1); });
        });
    });
}

// ─── Designer preview replay ────────────────────────────────────────────
// The live display still uses handlePayload().  These helpers are only used
// by the Theme Designer preview and its tests.  They deliberately reuse the
// normal render/animation functions instead of maintaining a second engine.
let _rcPreviewState = {
    phase: null, status: "idle", token: 0, animations: 0,
    targets: 0, started_at: 0, finished_at: 0, duration: 0
};

function previewState() {
    return Object.assign({}, _rcPreviewState);
}

function _previewPlan(plan) {
    let total = 0;
    (plan || []).forEach(p => {
        if (p.def) {
            const played = _playElementAnimation(p.el, p.def, { kind: p.kind, phase: "out" });
            total = Math.max(total, _phaseDuration(p.def, played));
        }
    });
    return total;
}

function _previewDuration(plan) {
    let total = 0;
    (plan || []).forEach(p => {
        total = Math.max(total, _phaseDuration(p.def));
    });
    return total;
}

function _previewStart(phase, plan) {
    const token = _phaseToken;
    Object.assign(_rcPreviewState, {
        phase: phase, status: "running", token: token,
        animations: plan.length, targets: plan.length,
        started_at: Date.now(), finished_at: 0
    });
    return token;
}

function _previewFinish(token, status) {
    if (token !== _rcPreviewState.token) return;
    _rcPreviewState.status = status || "finished";
    _rcPreviewState.finished_at = Date.now();
}

function _previewDoneAfter(token, total) {
    _rcPreviewState.duration = total || 0;
    if (total <= 0) {
        _previewFinish(token);
        return;
    }
    setTimeout(function() { _previewFinish(token); }, total);
}

function _collectTransitionIn(theme, changed) {
    const plan = [];
    if (_reducedMotion() || !theme || !changed || !changed.any) return plan;
    const anims = theme.animations || {};
    _animationTargets(theme).forEach(t => {
        if (!t.anim) return;
        const trans = t.anim.transition;
        if (!trans || !trans.in) return;
        if (!_elementRelevant(t.kind, changed)) return;
        const def = _resolveSlotDef(trans.in, anims, "in");
        if (def) {
            plan.push({ el: t.el, def: def, kind: t.kind, anim: t.anim });
        }
    });
    return plan;
}

function previewReplay(phase, current, alternate, element, containerId) {
    if (!current || !current.theme_data) return previewState();
    // Targets are collected synchronously below; the filter clears before
    // any later render so only the requested element and container replay.
    _previewElement = element || null;
    _previewContainer = containerId || null;
    setTimeout(function () {
        _previewElement = null;
        _previewContainer = null;
    }, 0);
    const theme = current.theme_data;
    const all = { any: true, text: true, reference: true, translation: true, title: true };
    const alternateTheme = (alternate && alternate.theme_data) || theme;
    const canOverlap = (theme.motion && theme.motion.transition === "overlap")
        && !_reducedMotion() && _overlapSupported(theme)
        && _overlapSupported(alternateTheme);

    if (phase === "entry") {
        _renderDisplay(current, true, all, null);
        const plan = _animationTargets(theme).filter(t => t.anim
            && t.anim.entry);
        const token = _previewStart("entry", plan);
        _runAnimation("entry", all);
        let total = 0;
        plan.forEach(p => {
            if (p.anim.entry) {
                const def = _resolveSlotDef(p.anim.entry, theme.animations || {}, "in");
                total = Math.max(total, _phaseDuration(def));
            }
        });
        _previewDoneAfter(token, total);
        return previewState();
    }

    if (phase === "transition_in") {
        _renderDisplay(alternate, true, all, null);
        if (canOverlap) {
            const outPlan = _collectTransitionOut(alternateTheme, all);
            if (outPlan.length) {
                const offset = _overlapOffset(theme);
                const token = _previewStart("transition_in", outPlan);
                _runOverlapPair(
                    current, all, ["transition_out", "transition_in"],
                    outPlan, offset, current.kind || "scripture", true);
                const inPlan = _collectTransitionIn(theme, all);
                _rcPreviewState.animations = outPlan.length + inPlan.length;
                _rcPreviewState.targets = _rcPreviewState.animations;
                const total = Math.max(
                    _previewDuration(outPlan, "transition_out"),
                    offset + _previewDuration(inPlan, "transition_in"));
                _previewDoneAfter(token, total);
                return previewState();
            }
        }
        _renderDisplay(current, true, all, null);
        const plan = _collectTransitionIn(theme, all);
        const token = _previewStart("transition_in", plan);
        _runAnimation("in", all);
        _previewDoneAfter(token, _previewDuration(plan, "transition_in"));
        return previewState();
    }

    if (phase === "transition_out") {
        _renderDisplay(current, true, all, null);
        const outPlan = _collectTransitionOut(theme, all);
        if (canOverlap && outPlan.length) {
            const offset = _overlapOffset(alternateTheme);
            const token = _previewStart("transition_out", outPlan);
            _runOverlapPair(
                alternate, all, ["transition_out", "transition_in"],
                outPlan, offset, alternate.kind || "scripture", true);
            const inPlan = _collectTransitionIn(alternateTheme, all);
            _rcPreviewState.animations = outPlan.length + inPlan.length;
            _rcPreviewState.targets = _rcPreviewState.animations;
            const total = Math.max(
                _previewDuration(outPlan, "transition_out"),
                offset + _previewDuration(inPlan, "transition_in"));
            setTimeout(function() {
                // The pair render advances _phaseToken; the preview token is
                // the stable guard for this replay.
                if (token !== _rcPreviewState.token) return;
                _previewFinish(token);
                _renderDisplay(current, true, all, null);
            }, Math.max(0, total));
            return previewState();
        }
        const plan = _collectTransitionOut(theme, all);
        const token = _previewStart("transition_out", plan);
        const total = _previewPlan(plan, "transition_out");
        _rcPreviewState.duration = total;
        setTimeout(function() {
            if (token !== _phaseToken) return;
            _previewFinish(token);
            _renderDisplay(alternate, true, all, null);
            _renderDisplay(current, true, all, null);
        }, Math.max(0, total));
        return previewState();
    }

    if (phase === "sustain") {
        _renderDisplay(current, true, all, null);
        const plan = _sustainTargets(theme);
        const token = _previewStart("sustain", plan);
        let total = 0;
        plan.forEach(p => {
            if (p.def) {
                const played = _playElementAnimation(p.el, p.def, { kind: p.kind, phase: "sustain" });
                total = Math.max(total, _phaseDuration(p.def, played));
            }
        });
        _previewDoneAfter(token, total);
        return previewState();
    }

    if (phase === "out") {
        _renderDisplay(current, true, all, null);
        const plan = _collectExit(theme);
        const token = _previewStart("out", plan);
        const total = _previewPlan(plan, "out");
        _rcPreviewState.duration = total;
        setTimeout(function() {
            if (token !== _phaseToken) return;
            _previewFinish(token);
            _renderDisplay(current, true, all, null);
        }, Math.max(0, total));
        return previewState();
    }
    return previewState();
}

window.__rcPreviewState = _rcPreviewState;
window.previewState = previewState;
// ─── Focused-phase loop (AN7 Part A, Theme Designer preview only) ─────────
// Loops one phase's previewReplay branch: play it, and at its own total
// start again from its start state, picking up refreshed payloads at each
// boundary. Sandboxed demonstration for the Designer preview; it never
// touches handlePayload's live motion handling.
let _rcPreviewLoop = {
    token: 0, active: false, started: false, phase: null, timer: null,
    current: null, alternate: null, element: null, container: null
};

function _previewLoopAll() {
    return { any: true, text: true, reference: true, translation: true,
             title: true };
}

function previewLoopState() {
    const loop = _rcPreviewLoop;
    return { active: loop.active, started: loop.started, phase: loop.phase,
             element: loop.element, container: loop.container,
             duration: _rcPreviewState.duration || 0,
             status: _rcPreviewState.status };
}

function previewLoopStop() {
    const loop = _rcPreviewLoop;
    loop.token++;
    loop.active = false;
    loop.started = false;
    if (loop.timer) { clearTimeout(loop.timer); loop.timer = null; }
    if (loop.current) {
        _cancelAllAnimations();
        _renderDisplay(loop.current, true, _previewLoopAll(), null);
        _setPageHidden(false);
    }
    return previewState();
}

function previewLoopTheme(current, alternate) {
    // Fresh payloads for the next iteration. A loop that went quiet
    // (nothing set) revives here once an edit gives it something to play;
    // a running iteration is never cut short by a refresh.
    const loop = _rcPreviewLoop;
    if (current) loop.current = current;
    if (alternate) loop.alternate = alternate;
    if (loop.started && !loop.active && loop.phase) {
        loop.active = true;
        _previewLoopStep(loop.token);
    }
    return previewLoopState();
}

function previewLoop(phase, current, alternate, element, containerId) {
    const loop = _rcPreviewLoop;
    loop.token++;
    if (loop.timer) { clearTimeout(loop.timer); loop.timer = null; }
    loop.phase = phase;
    loop.current = current || null;
    loop.alternate = alternate || current || null;
    loop.element = element || null;
    loop.container = containerId || null;
    loop.active = true;
    loop.started = true;
    _previewLoopStep(loop.token);
    return previewLoopState();
}

function _previewLoopStep(token) {
    const loop = _rcPreviewLoop;
    if (!loop.active || token !== loop.token || !loop.current) return;
    _previewElement = loop.element;
    _previewContainer = loop.container;
    setTimeout(function () {
        _previewElement = null;
        _previewContainer = null;
    }, 0);
    let duration = 0;
    if (loop.phase === "transition_in" || loop.phase === "transition_out") {
        duration = _previewLoopTransition(token);
    } else {
        const state = previewReplay(loop.phase, loop.current, loop.alternate,
                                    loop.element, loop.container);
        duration = state.duration || 0;
    }
    if (!loop.active || token !== loop.token) return;
    if (!(duration > 0)) {
        // Quiet state: nothing to play for this phase. Show its resting
        // state (blank for entry/transition_in, content otherwise) and
        // stop; previewLoopTheme revives the loop after an edit.
        loop.active = false;
        _cancelAllAnimations();
        _renderDisplay(loop.current, true, _previewLoopAll(), null);
        _setPageHidden(loop.phase === "entry"
                       || loop.phase === "transition_in");
        return;
    }
    loop.timer = setTimeout(function () { _previewLoopStep(token); }, duration);
}

function _previewLoopTransition(token) {
    // The pair, in the order motion.transition selects. Overlap and the
    // single-sided cases delegate to the existing previewReplay branches;
    // sequential with both sides set plays out on content 1, then in on
    // content 2, and the loop step snaps back to content 1.
    const loop = _rcPreviewLoop;
    const all = _previewLoopAll();
    const current = loop.current;
    const alternate = loop.alternate || current;
    const theme = current.theme_data;
    const altTheme = (alternate && alternate.theme_data) || theme;
    const canOverlap = (theme.motion && theme.motion.transition === "overlap")
        && !_reducedMotion() && _overlapSupported(theme)
        && _overlapSupported(altTheme);
    const outPlan = _collectTransitionOut(theme, all);
    const inPlan = _collectTransitionIn(theme, all);
    if (!outPlan.length && !inPlan.length) return 0;
    if (canOverlap && outPlan.length) {
        const state = previewReplay("transition_in", current, alternate,
                                    loop.element, loop.container);
        return state.duration || 0;
    }
    if (!outPlan.length) {
        const state = previewReplay("transition_in", current, alternate,
                                    loop.element, loop.container);
        return state.duration || 0;
    }
    if (!inPlan.length) {
        const state = previewReplay("transition_out", current, alternate,
                                    loop.element, loop.container);
        return state.duration || 0;
    }
    _renderDisplay(current, true, all, null);
    const ptoken = _previewStart(loop.phase, outPlan);
    const outTotal = _previewPlan(outPlan, "transition_out");
    const inTotal = _previewDuration(inPlan, "transition_in");
    _rcPreviewState.duration = outTotal + inTotal;
    _previewDoneAfter(ptoken, outTotal + inTotal);
    setTimeout(function () {
        if (token !== loop.token || !loop.active) return;
        _renderDisplay(alternate, true, all, null);
        _previewElement = loop.element;
        _previewContainer = loop.container;
        setTimeout(function () {
            _previewElement = null;
            _previewContainer = null;
        }, 0);
        _runAnimation("in", all);
    }, Math.max(0, outTotal));
    return outTotal + inTotal;
}

window.previewReplay = previewReplay;
window.previewLoop = previewLoop;
window.previewLoopStop = previewLoopStop;
window.previewLoopTheme = previewLoopTheme;
window.previewLoopState = previewLoopState;
// ─── Play All: the display sequence as a preview demonstration (AN14) ─────
// Designer-only demonstration for the Theme Designer preview. It uses its
// own sequencer instance built by the same factory and step runner as the
// live Display sequencer, and it never touches the Display sequencer, the
// payload handler, or the Display motion state. The preview helpers it
// drives are the same render primitives the Designer preview always used.
const _playAllSeq = _makeSequencer("playAll");

let _rcPlayAll = {
    token: 0, active: false, events: [], skipped: [], settings: null,
    current: null, alternate: null, b: null, c: null, d: null,
    element: null, container: null, scope: "container", step: null,
    displayed: null, priorPayload: null, priorPageHidden: false,
    priorHiddenContainers: [], sustains: [], timeline: [],
    startedAt: 0, _phaseTotal: 0, _steps: []
};

function _playAllSequencerState() {
    return {
        name: _playAllSeq.name,
        token: _playAllSeq.token,
        active: _playAllSeq.active,
        run: _playAllSeq.run ? _playAllSeq.run.kind : null
    };
}
if (typeof window !== "undefined") {
    window.__rcPlayAllSequencerState = _playAllSequencerState;
}

function previewPlayAllState() {
    const state = _rcPlayAll;
    return {
        active: state.active, step: state.step,
        events: state.events.slice(), skipped: state.skipped.slice(),
        settings: state.settings, scope: state.scope,
        timeline: state.timeline.slice(),
        sequencer: _playAllSequencerState()
    };
}

function _playAllNow() {
    if (typeof performance !== "undefined" && performance.now) {
        return performance.now();
    }
    return Date.now();
}

function _playAllRecord(state, name) {
    state.events.push(name);
    state.step = name;
    state.timeline.push({
        step: name,
        at_ms: Math.round(_playAllNow() - state.startedAt)
    });
}

function _playAllApplyFilter(state) {
    _previewElement = null;
    _previewContainer = state.scope === "slide" ? null : (state.container || null);
}

function _playAllClearFilter() {
    _previewElement = null;
    _previewContainer = null;
}

function _playAllHideFocused(state, hidden) {
    if (state.scope === "slide") {
        _setPageHidden(!!hidden);
        return;
    }
    _setPageHidden(false);
    if (!state.container) {
        _setContainersHidden(!!hidden);
        return;
    }
    const el = document.getElementById("rc-cont-" + state.container);
    if (el) el.classList.toggle("hidden", !!hidden);
    _syncBorderShadowVisibility();
}

function _playAllStopSustain(state) {
    (state.sustains || []).forEach(function (item) {
        try {
            if (item.anim && item.anim.cancel) item.anim.cancel();
        } catch (e) {}
        try {
            if (_sustainAnims.get(item.el) === item.anim) {
                _sustainAnims.delete(item.el);
            }
        } catch (e) {}
    });
    state.sustains = [];
}

function _playAllStartSustain(state, theme) {
    _playAllStopSustain(state);
    if (_reducedMotion()) return;
    _playAllApplyFilter(state);
    _sustainTargets(theme).forEach(function (p) {
        if (!p.def) return;
        const anim = _playElementAnimation(p.el, p.def, {
            kind: p.kind, phase: "sustain", iterations: Infinity, base: true
        });
        if (!anim) return;
        state.sustains.push({ el: p.el, anim: anim });
    });
}

function _playAllPlayPlan(plan, phase) {
    let total = 0;
    (plan || []).forEach(function (p) {
        if (!p || !p.def) return;
        const played = _playElementAnimation(p.el, p.def,
            { kind: p.kind, phase: phase });
        if (played) total = Math.max(total, _phaseDuration(p.def, played));
    });
    return total;
}

function _playAllRestorePrior(state) {
    _playAllStopSustain(state);
    _removeOverlapLayer();
    _playAllClearFilter();
    _cancelAllAnimations();
    if (state.priorPayload) {
        _renderDisplay(state.priorPayload, true, _previewLoopAll(), null);
        _setContainersHidden(false);
        _setPageHidden(!!state.priorPageHidden);
        (state.priorHiddenContainers || []).forEach(function (id) {
            if (!id) return;
            const el = document.getElementById(id);
            if (el) el.classList.add("hidden");
        });
        _syncBorderShadowVisibility();
    }
    _playAllClearFilter();
}

function _playAllThemeOf(state, payload) {
    return (payload && payload.theme_data)
        || (state.current && state.current.theme_data) || {};
}

function _playAllSteps(state) {
    const all = _previewLoopAll();
    const themeFor = function (payload) {
        return _playAllThemeOf(state, payload) || {};
    };
    const steps = [];

    function pairStep(target, eventName) {
        return {
            name: eventName,
            run: function () {
                _playAllRecord(state, eventName);
                const oldPayload = state.displayed || state.current;
                const oldTheme = themeFor(oldPayload);
                const newTheme = themeFor(target);
                _playAllApplyFilter(state);
                const outPlan = _reducedMotion() ? []
                    : _collectTransitionOut(oldTheme, all);
                const inPlan = _reducedMotion() ? []
                    : _collectTransitionIn(newTheme, all);
                if (!outPlan.length) state.skipped.push(eventName + "-out");
                if (!inPlan.length) state.skipped.push(eventName + "-in");
                const pairMode = state.settings.transition;
                const useOverlap = pairMode === "overlap" && outPlan.length > 0
                    && !_reducedMotion()
                    && _overlapSupported(oldTheme)
                    && _overlapSupported(newTheme);
                const plannedIn = _previewDuration(inPlan);
                if (useOverlap) {
                    const offset = _overlapOffset(newTheme);
                    const vars = _snapshotRootThemeVars();
                    const layer = _captureOverlapLayer(outPlan, "transition_out");
                    _renderDisplay(target, true, all, null);
                    state.displayed = target;
                    _playAllApplyFilter(state);
                    _playAllHideFocused(state, false);
                    _playAllStartSustain(state, newTheme);
                    let outTotal = 0;
                    let actualOffset = offset;
                    if (layer && _attachOverlapLayer(layer, vars)) {
                        outTotal = _playAllPlayPlan(layer.targets, "out");
                        if (state.scope === "slide") {
                            _setContainersHidden(true);
                        } else {
                            _playAllHideFocused(state, true);
                        }
                    } else {
                        actualOffset = 0;
                    }
                    let inTotal = 0;
                    const token = _playAllSeq.token;
                    const startIncoming = function (tok) {
                        if (tok !== _playAllSeq.token || tok !== token) return;
                        if (state.scope === "slide") {
                            _setContainersHidden(false);
                        } else {
                            _playAllHideFocused(state, false);
                        }
                        _playAllApplyFilter(state);
                        inTotal = _reducedMotion() ? 0
                            : (_runAnimation("in", all) || 0);
                        _playAllClearFilter();
                    };
                    if (actualOffset > 0) {
                        _playAllSeq.schedule(actualOffset, startIncoming);
                    } else {
                        startIncoming(token);
                    }
                    const phaseTotal = Math.max(outTotal,
                        actualOffset + (actualOffset > 0 ? plannedIn : inTotal));
                    state._phaseTotal = phaseTotal;
                    _playAllSeq.schedule(phaseTotal, function (tok) {
                        if (tok !== _playAllSeq.token) return;
                        _removeOverlapLayer();
                        _playAllHideFocused(state, false);
                        _playAllApplyFilter(state);
                    });
                } else {
                    _playAllHideFocused(state, false);
                    _playAllApplyFilter(state);
                    const outTotal = _playAllPlayPlan(outPlan, "out");
                    const token = _playAllSeq.token;
                    const startIncoming = function (tok) {
                        if (tok !== _playAllSeq.token || tok !== token) return;
                        _playAllApplyFilter(state);
                        _renderDisplay(target, true, all, null);
                        state.displayed = target;
                        _playAllApplyFilter(state);
                        _playAllHideFocused(state, false);
                        _playAllStartSustain(state, newTheme);
                        if (!_reducedMotion()) _runAnimation("in", all);
                        _playAllClearFilter();
                    };
                    if (outTotal > 0) {
                        _playAllSeq.schedule(outTotal, startIncoming);
                    } else {
                        startIncoming(token);
                    }
                    state._phaseTotal = outTotal + plannedIn;
                }
                _playAllClearFilter();
            },
            duration: function () {
                return (state._phaseTotal || 0) + 2000;
            }
        };
    }

    steps.push({
        name: "blank",
        run: function () {
            _playAllRecord(state, "blank");
            _playAllApplyFilter(state);
            _renderDisplay(state.current, true, all, null);
            _playAllHideFocused(state, true);
            _playAllClearFilter();
        },
        duration: 1000
    });
    steps.push({
        name: "entry",
        run: function () {
            _playAllRecord(state, "entry");
            state.displayed = state.current;
            _playAllApplyFilter(state);
            _playAllHideFocused(state, false);
            const theme = themeFor(state.current);
            _playAllStartSustain(state, theme);
            _playAllApplyFilter(state);
            const total = _reducedMotion() ? 0
                : (_runAnimation("entry", all) || 0);
            _playAllClearFilter();
            if (total <= 0) state.skipped.push("entry");
            state._phaseTotal = total;
        },
        duration: function () { return state._phaseTotal || 0; }
    });
    steps.push({
        name: "wait",
        run: function () {
            _playAllRecord(state, "wait");
        },
        duration: 2000
    });
    steps.push(pairStep(state.b, "transition-b"));
    steps.push(pairStep(state.c, "transition-c"));
    steps.push(pairStep(state.d, "transition-d"));
    steps.push({
        name: "exit",
        run: function () {
            _playAllRecord(state, "exit");
            const theme = themeFor(state.displayed || state.current);
            _playAllApplyFilter(state);
            const plan = _reducedMotion() ? [] : _collectExit(theme);
            if (!plan.length) state.skipped.push("exit");
            const outTotal = _playAllPlayPlan(plan, "out");
            const token = _playAllSeq.token;
            const finishExit = function (tok) {
                if (tok !== _playAllSeq.token || tok !== token) return;
                _playAllStopSustain(state);
                _playAllHideFocused(state, true);
                _playAllClearFilter();
            };
            if (outTotal > 0) {
                _playAllSeq.schedule(outTotal, finishExit);
            } else {
                finishExit(token);
            }
            state._phaseTotal = outTotal;
            _playAllClearFilter();
        },
        duration: function () {
            return (state._phaseTotal || 0) + 2000;
        }
    });
    steps.push({
        name: "restore",
        run: function () {
            _playAllRecord(state, "restore");
            _playAllRestorePrior(state);
            state.active = false;
            state.step = null;
        },
        duration: 0
    });
    return steps;
}

function previewPlayAll(current, contentB, contentC, contentD, element, containerId) {
    // Legacy four-argument calls (current, alternate, element, container)
    // keep working: an explicit payload is an object, never a string.
    if (arguments.length <= 4
            && (contentC === null || contentC === undefined
                || typeof contentC === "string")
            && (contentD === null || contentD === undefined
                || typeof contentD === "string")) {
        containerId = contentD;
        element = contentC;
        contentC = null;
        contentD = null;
    }
    const state = _rcPlayAll;
    if (state.active) previewPlayAllStop();
    _playAllSeq.cancel();
    _playAllClearFilter();
    _playAllStopSustain(state);
    _removeOverlapLayer();
    state.token++;
    state.active = false;
    state.events = [];
    state.skipped = [];
    state.timeline = [];
    state.step = null;
    state.current = current || null;
    state.alternate = contentB || contentC || contentD || current || null;
    state.b = contentB || state.alternate || current || null;
    state.c = contentC || state.b || current || null;
    state.d = contentD || state.c || state.b || current || null;
    state.element = element || null;
    state.container = containerId || null;
    const theme = (current && current.theme_data) || {};
    state.scope = (theme && theme.animation_scope === "slide")
        ? "slide" : "container";
    state.settings = Object.assign(_themeMotion(theme), {
        overlap_in_offset_ms: _overlapOffset(theme)
    });
    state.displayed = state.current;
    state.priorPayload = state.current;
    state.priorPageHidden = !!(typeof stage !== "undefined" && stage
        && stage.style && stage.style.visibility === "hidden");
    state.priorHiddenContainers = [];
    if (typeof document !== "undefined" && document.querySelectorAll) {
        document.querySelectorAll(".rc-container.hidden").forEach(function (el) {
            if (el.id) state.priorHiddenContainers.push(el.id);
        });
    }
    state.sustains = [];
    state.startedAt = _playAllNow();
    state._phaseTotal = 0;
    state.active = true;
    state._steps = _playAllSteps(state);
    _playAllSeq.active = true;
    _playAllSeq.run = { kind: "playAll" };
    _runSequencerSteps(_playAllSeq, state._steps, function (tok) {
        if (tok !== _playAllSeq.token) return;
        _playAllSeq.active = false;
        _playAllSeq.run = null;
    });
    return previewPlayAllState();
}

function previewPlayAllStop() {
    const state = _rcPlayAll;
    if (state.active) {
        _playAllSeq.cancel();
        _playAllRestorePrior(state);
        state.active = false;
        state.step = null;
    }
    _playAllClearFilter();
    return previewPlayAllState();
}

function previewPlayAllTheme(current, alternate) {
    const state = _rcPlayAll;
    if (current) state.current = current;
    if (alternate) state.alternate = alternate;
    return previewPlayAllState();
}
window.previewPlayAll = previewPlayAll;
window.previewPlayAllStop = previewPlayAllStop;
window.previewPlayAllTheme = previewPlayAllTheme;
window.previewPlayAllState = previewPlayAllState;

connect();

if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(() => {
        try {
            // Split markup changes measured height; lay the text back out
            // before refitting, then re-split at the final metrics.
            _unsplitAll();
            invalidateOutlines();
            // Bundled faces land after the first fit; re-fit v2 min_height
            // panels so autosized text matches the final metrics.
            if (_currentTheme && (_currentTheme.schema_version === 2
                    || _currentTheme.schema_version === 3)) {
                _autoFitPanels();
            }
            _layoutSplitUnits(_currentTheme);
        } catch (e) {}
    });
}
</script>
</body>
</html>"""

_DISPLAY_HTML = _DISPLAY_HTML.replace(
    "<script>window.__RC_PREVIEW = true;</script>",
    "<script>window.__RC_PREVIEW = true;</script>\n<script>"
    + runtime_defaults_js() + "</script>", 1)


class DisplayView(QWebEngineView):
    grown_rects = pyqtSignal(object)
    renderer_empty = pyqtSignal(object)

    """A web view that renders verses identically to the OBS display.

    live_mode=True:  connects to WebSocket (same data as OBS).
    live_mode=False: receives content via display_verse() / clear() calls.
    """

    def __init__(self, live_mode: bool = False, parent=None):
        super().__init__(parent)
        self._live_mode = live_mode
        self._page_ready = False
        self._pending_payload = None
        self._pending_cb = None
        self._pending_js = None  # (js, callback) silent-refresh queued pre-load
        # Render-only surface: must never steal keyboard focus (page
        # loads/flushes otherwise yank focus out of the editors mid-flow).
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        settings = self.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, False)

        # The preview is a black viewport. The page CSS is transparent for
        # OBS, so without an explicit page color QtWebEngine composites it
        # over white. The white-screen toggle paints over this on demand.
        self.page().setBackgroundColor(QColor("#000000"))

        # Relative resources (the bundled fonts in display/fonts/) must
        # resolve to the real display folder. With an http:// base URL the
        # pane silently fell back to system fonts while the external display
        # used the bundled ones, so the same theme measured differently.
        base = QUrl.fromLocalFile(
            str(Path(__file__).resolve().parents[2] / "display") + "/")
        self.setHtml(_DISPLAY_HTML, base)
        self.loadFinished.connect(self._on_load_finished)

    def _on_load_finished(self, ok: bool):
        self._page_ready = ok
        if ok and self._live_mode:
            self.page().runJavaScript("connect()")
        if ok and self._pending_payload is not None:
            payload = self._pending_payload
            cb = self._pending_cb
            self._pending_payload = None
            self._pending_cb = None
            self._run_payload(payload, cb)
        if ok and self._pending_js is not None:
            js, cb = self._pending_js
            self._pending_js = None
            self._run_js(js, cb)

    def display_verse(self, payload: dict):
        """Display a verse. payload matches the WS broadcast format:
        {action: "display", text, reference, translation, theme_data, ...}
        """
        self._run_payload(payload)
        # S8: content changes move a grown box too (a longer verse). Ask for
        # the painted rects after every payload; polling covers the paint.
        self.request_grown_rects()

    def clear(self):
        """Hide the verse container with animation."""
        self._run_payload({"action": "clear"})

    def cloak(self):
        """Blank instantly, remembering whether content was shown or Out."""
        self._run_payload({"action": "cloak"})

    def uncloak(self, reveal: bool = True):
        """Restore the covered state instantly (no entry)."""
        self._run_payload({"action": "uncloak", "reveal": bool(reveal)})

    def motion(self, action: str):
        """Run one motion action (``out`` or ``in``) on this view."""
        self._run_payload({"action": action})

    def set_screen_white(self, on: bool):
        """Preview-only canvas override: white screen behind the render, or
        back to the page default. Page-level inline style (important), so
        payloads, theme changes and resets never disturb it — and it is never
        sent anywhere, so OBS output is unaffected. Queued pre-load like any
        other JS injection."""
        self._screen_white = on
        # Both root and body: the page stylesheet paints body black, which
        # would otherwise cover a root-only override everywhere but a strip.
        if on:
            js = ("document.documentElement.style.setProperty("
                  "'background', '#ffffff', 'important');"
                  "document.body.style.setProperty("
                  "'background', '#ffffff', 'important');")
        else:
            js = ("document.documentElement.style.removeProperty("
                  "'background');"
                  "document.body.style.removeProperty('background');")
        self._run_js(js)

    def request_grown_rects(self) -> None:
        """Ask the page for painted scene rects; result comes via grown_rects.

        S8: an edit only schedules a paint, so the first read can be stale by
        one frame. Poll once per display frame until the paint serial stops
        moving and the page reports itself clean. Idle pages get no traffic:
        every poll is started by an edit, and the loop ends by itself.
        """
        if not self._page_ready:
            return
        token = getattr(self, "_grown_token", 0) + 1
        self._grown_token = token
        self._grown_last = None
        self._grown_attempt = 0
        self._poll_grown_rects(token)

    def _poll_grown_rects(self, token: int) -> None:
        if token != getattr(self, "_grown_token", 0) or not self._page_ready:
            return

        def _parse(raw):
            if token != getattr(self, "_grown_token", 0) or not raw:
                return
            try:
                data = json.loads(raw)
            except (TypeError, ValueError):
                return
            if isinstance(data, dict) and "rects" in data:
                serial = data.get("serial")
                dirty = bool(data.get("dirty"))
                rects = data.get("rects")
            else:  # a page without the S8 envelope
                serial, dirty, rects = None, False, data
            try:
                self.renderer_empty.emit(
                    (data.get("empty") or {})
                    if isinstance(data, dict) else {})
                self.grown_rects.emit(rects)
            except (TypeError, ValueError):
                return
            previous = getattr(self, "_grown_last", None)
            self._grown_last = (serial, json.dumps(rects, sort_keys=True))
            self._grown_attempt += 1
            settled = (not dirty and previous is not None
                       and previous[0] == serial)
            if not settled and self._grown_attempt < 8:
                QTimer.singleShot(int(1000 / 60),
                                  lambda: self._poll_grown_rects(token))

        self.page().runJavaScript("reportGrownRects()", _parse)

    def apply_theme(self, theme_data: dict, *, flush: bool = False):
        """Apply a theme without changing the displayed content.

        ``flush`` paints on this call (pointer release); otherwise the page's
        render scheduler coalesces the newest value into the next frame.
        """
        if not self._page_ready:
            return
        entry = "applyThemeNow" if flush else "applyThemeInPlace"
        js = entry + "(" + json.dumps(theme_data) + ")"
        self.page().runJavaScript(js)

    def replay_preview(self, phase: str, current: dict, alternate: dict,
                       element: str | None = None,
                       container: str | None = None):
        """Replay one Designer phase, optionally for one element and container."""
        if not self._page_ready:
            return
        js = ("previewReplay(" + json.dumps(phase) + ","
              + json.dumps(current) + "," + json.dumps(alternate) + ","
              + json.dumps(element) + "," + json.dumps(container) + ")")
        self.page().runJavaScript(js)

    def loop_preview(self, phase: str, current: dict, alternate: dict,
                     element: str | None = None,
                     container: str | None = None):
        """Loop one Designer phase in the page (AN7 Part A)."""
        if not self._page_ready:
            return
        js = ("previewLoop(" + json.dumps(phase) + ","
              + json.dumps(current) + "," + json.dumps(alternate) + ","
              + json.dumps(element) + "," + json.dumps(container) + ")")
        self.page().runJavaScript(js)

    def stop_loop_preview(self):
        """Stop the page-side focused-phase loop, leaving content shown."""
        if not self._page_ready:
            return
        self.page().runJavaScript("previewLoopStop()")

    def refresh_loop_preview(self, current: dict, alternate: dict):
        """Hand the running page loop fresh payloads for its next iteration."""
        if not self._page_ready:
            return
        js = ("previewLoopTheme(" + json.dumps(current) + ","
              + json.dumps(alternate) + ")")
        self.page().runJavaScript(js)

    def play_all_preview(self, current: dict, content_b: dict | None = None,
                         content_c: dict | None = None,
                         content_d: dict | None = None,
                         element: str | None = None,
                         container: str | None = None):
        """Run the AN14 Play all sequence in the page (Designer only)."""
        if not self._page_ready:
            return
        js = ("previewPlayAll(" + json.dumps(current) + ","
              + json.dumps(content_b) + "," + json.dumps(content_c) + ","
              + json.dumps(content_d) + "," + json.dumps(element) + ","
              + json.dumps(container) + ")")
        self.page().runJavaScript(js)

    def stop_play_all_preview(self):
        if not self._page_ready:
            return
        self.page().runJavaScript("previewPlayAllStop()")

    def refresh_play_all_preview(self, current: dict, alternate: dict):
        if not self._page_ready:
            return
        js = ("previewPlayAllTheme(" + json.dumps(current) + ","
              + json.dumps(alternate) + ")")
        self.page().runJavaScript(js)

    def preview_animation_state(self, callback):
        """Read the page-side Designer animation state."""
        self._run_js("previewState()", callback)

    @staticmethod
    def _with_content_types(payload: dict) -> dict:
        """Attach the one registry to a payload that does not carry it.

        The OBS page gets its type definitions from the broadcast payload;
        this preview widget belongs to the same app, so it can never
        disagree about what a type means. A payload that already carries a
        registry (a test registering a throwaway type) is left untouched.
        """
        if not isinstance(payload, dict) or "content_types" in payload:
            return payload
        from core import content_types
        return {**payload,
                "content_types": content_types.renderer_registry()}

    def _run_payload(self, payload: dict, callback=None):
        """Execute handlePayload() with the given payload in the page."""
        payload = self._with_content_types(payload)
        if not self._page_ready:
            self._pending_payload = payload
            self._pending_cb = callback
            return
        js = "handlePayload(" + json.dumps(payload) + ")"
        if callback is None:
            self.page().runJavaScript(js)
        else:
            self.page().runJavaScript(js, callback)

    def refresh(self, payload: dict, callback=None):
        """Silent re-push for tab-switch resync: full render, no
        animations, transition memory untouched. callback fires after
        2 presented frames carry the update (or on page load if the
        view wasn't ready)."""
        payload = self._with_content_types(payload)
        self._run_js("refreshPayload(" + json.dumps(payload) + ")", callback)
        if callback is None:
            self.request_grown_rects()

    def refresh_clear(self, callback=None):
        """Silent blank for tab-switch resync (same frame-ack contract)."""
        self._run_js("refreshClear()", callback)

    def _run_js(self, js: str, callback=None):
        if not self._page_ready:
            self._pending_js = (js, callback)
            return
        if callback is None:
            self.page().runJavaScript(js)
        else:
            self.page().runJavaScript(js, callback)
