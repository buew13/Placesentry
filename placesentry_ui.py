"""Conservative UI/prompt checks on serialized Roblox XML; no runtime rendering."""
from __future__ import annotations

import math

_BUTTONS = {"ImageButton", "TextButton"}
_TEXT = {"TextBox", "TextLabel", "TextButton"}
_CONSTRAINTS = {"UISizeConstraint", "UITextSizeConstraint"}
_RELEVANT = _BUTTONS | _TEXT | _CONSTRAINTS
_LAYOUT = {"UIGridLayout", "UIListLayout", "UIPageLayout", "UITableLayout"}
_SIZE_MODIFIERS = {"UISizeConstraint", "UIAspectRatioConstraint", "UIFlexItem", "UIPadding"}
_FIXED_PARENTS = {"Frame", "CanvasGroup", "ImageLabel", "ImageButton", "TextButton",
                  "TextLabel", "TextBox", "ViewportFrame"}
_LAYER = {"ScreenGui", "SurfaceGui", "BillboardGui"}
_UDIM = ("XS", "XO", "YS", "YO")


def _num(value):
    try:
        x = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return x if math.isfinite(x) else None


def _vec(n, key, fields, absent=None):
    e = n.props.get(key)
    if e is None:
        return absent
    values = tuple(_num(e.findtext(k)) for k in fields)
    return values if all(v is not None for v in values) else None


def _prompt(n, report):
    if not n.bool("Enabled"):
        return
    distance = _num(n.prop("MaxActivationDistance", "10"))
    if distance is not None and distance <= 0:
        report("PROMPT001", "warning", n.path,
               "Enabled proximity prompt has no positive activation distance.", distance=distance)
    # A custom renderer can supply its own icon/label. Missing text alone proves nothing.
    if n.prop("Style", "0") in {"0", "Default"} and not n.prop("ActionText", "Interact"):
        report("PROMPT002", "warning", n.path,
               "Default-style prompt has no action text; inspect discoverability.")


def _bounds(n, report):
    # Only compare explicit bounds; defaults, invalid values and infinite maxima
    # do not establish a contradictory pair. A single unconstrained axis is fine.
    if n.cls == "UISizeConstraint":
        lo, hi = n.props.get("MinSize"), n.props.get("MaxSize")
        if lo is None or hi is None:
            return
        bad = {}
        for key in ("X", "Y"):
            a, b = _num(lo.findtext(key)), _num(hi.findtext(key))
            if a is not None and b is not None and a > b:
                bad[key] = [a, b]
    else:
        a, b = _num(n.prop("MinTextSize")), _num(n.prop("MaxTextSize"))
        bad = {"text": [a, b]} if a is not None and b is not None and a > b else {}
    if bad:
        report("UI003", "warning", n.path, "Serialized minimum exceeds its corresponding maximum.",
               inverted_bounds=bad)


def _clipped(n, child_size, report):
    p = n.parent
    if p is None or p.cls not in _FIXED_PARENTS or not p.bool("ClipsDescendants", False):
        return
    psize = _vec(p, "Size", _UDIM)
    pos = _vec(n, "Position", _UDIM, (0, 0, 0, 0))
    anchor = _vec(n, "AnchorPoint", ("X", "Y"), (0, 0))
    if (not psize or not pos or not anchor or not child_size or
            psize[0] or psize[2] or min(psize[1], psize[3]) <= 0 or
            n.prop("SizeConstraint", "0") not in {"0", "RelativeXY"}):
        return
    w, h = psize[1], psize[3]
    cw, ch = child_size[0] * w + child_size[1], child_size[2] * h + child_size[3]
    x, y = pos[0] * w + pos[1] - anchor[0] * cw, pos[2] * h + pos[3] - anchor[1] * ch
    edges = [x, y, x + cw, y + ch]
    if not all(math.isfinite(v) for v in [cw, ch, *edges]) or min(cw, ch) <= 0:
        return
    # Require a whole-pixel gap to avoid float jitter/edge-only contact claims.
    if x >= w + 1 or y >= h + 1 or x + cw <= -1 or y + ch <= -1:
        report("UI004", "warning", n.path,
               "Button rectangle is wholly outside its directly clipping parent in the serialized layout.",
               parent=p.path, parent_size_px=[w, h], button_rect_px=edges)


def scan_ui(nodes, config, report):
    """Emit static findings; accepts scoped Nodes in any order. No Roblox or CLI imports."""
    min_button = config.get("min_button_px", 36)
    min_text = config.get("min_text_px", 12)
    # Cache inherited evidence and direct modifier sets. Avoid O(N²) sibling scans
    # on menus with many controls and recursion on deeply nested XML.
    contexts, modifiers = {}, {}

    def mods(n):
        k = id(n)
        if k not in modifiers:
            modifiers[k] = {c.cls for c in n.children if c.cls.startswith(("UI", "Style"))}
        return modifiers[k]

    def context(n):
        stack = []
        cur = n
        while cur is not None and id(cur) not in contexts:
            stack.append(cur)
            cur = cur.parent
        # propagated: hidden, disabled interaction, dynamic rect, scaled/styled,
        # rotated/unknown rotation, world-space canvas, scroll container
        flags = contexts[id(cur)] if cur is not None else (False,) * 7
        while stack:
            cur = stack.pop()
            hidden, disabled, dynamic, scaled, rotated, world, scroll = flags
            own = mods(cur)
            parent_mod = mods(cur.parent) if cur.parent is not None else set()
            hidden |= (not cur.bool("Visible") or
                       (cur.cls in _LAYER and not cur.bool("Enabled")) or
                       (cur.cls == "CanvasGroup" and _num(cur.prop("GroupTransparency", "0")) == 1))
            disabled |= not cur.bool("Interactable")
            dynamic |= (bool(own & _SIZE_MODIFIERS) or bool(parent_mod & _LAYOUT) or
                        cur.prop("AutomaticSize", "0") not in {"0", "None"})
            scaled |= "UIScale" in own or "StyleLink" in own
            rotated |= _num(cur.prop("Rotation", "0")) != 0
            world |= cur.cls in {"SurfaceGui", "BillboardGui"}
            scroll |= cur.cls == "ScrollingFrame"
            flags = hidden, disabled, dynamic, scaled, rotated, world, scroll
            contexts[id(cur)] = flags
        return flags

    for n in nodes:
        if n.cls == "ProximityPrompt":
            _prompt(n, report)
            continue
        if n.cls not in _RELEVANT:
            continue
        hidden, disabled, dynamic, scaled, rotated, world, scroll = context(n)
        if hidden:
            continue
        if n.cls in _CONSTRAINTS:
            _bounds(n, report)
            continue
        if scaled or world:
            continue
        if n.cls in _BUTTONS and n.bool("Active") and not disabled and not dynamic:
            size = _vec(n, "Size", _UDIM)
            if size and size[0] == size[2] == 0 and min(size[1], size[3]) < min_button:
                report("UI001", "warning", n.path,
                       "Fixed-offset interactive button is smaller than the configured target.",
                       size_px=[size[1], size[3]], threshold_px=min_button)
            if not rotated and not scroll:
                _clipped(n, size, report)
        if n.cls in _TEXT and not n.bool("TextScaled", False) and not n.bool("RichText", False):
            text = n.prop("Text")
            if n.cls == "TextBox" and not text:
                text = n.prop("PlaceholderText")
            if (text and _num(n.prop("TextTransparency", "0")) != 1 and
                    "UITextSizeConstraint" not in mods(n)):
                sz = _num(n.prop("TextSize", "14"))
                if sz is not None and sz < min_text:
                    report("UI002", "warning", n.path,
                           "Serialized text size is below the configured minimum; check readable screen rendering.",
                           text_size=sz, threshold=min_text)
