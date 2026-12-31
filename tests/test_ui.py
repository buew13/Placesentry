"""Synthetic XML-shaped nodes only; no place assets or Roblox runtime required."""
import unittest
import xml.etree.ElementTree as ET

from placesentry_ui import scan_ui


class Node:
    def __init__(self, cls, parent=None, **values):
        self.cls, self.parent, self.children, self.props = cls, parent, [], {}
        self.path = (parent.path if parent else "") + "/" + cls
        if parent:
            parent.children.append(self)
        for key, value in values.items():
            e = self.props[key] = ET.Element("p")
            if isinstance(value, dict):
                for name, v in value.items():
                    ET.SubElement(e, name).text = str(v)
            else:
                e.text = str(value)

    def prop(self, key, default=""):
        e = self.props.get(key)
        return (e.text or "").strip() if e is not None else default

    def bool(self, key, default=True):
        return self.prop(key, str(default)).lower() == "true"


def dims(xo, yo, xs=0, ys=0):
    return dict(XO=xo, YO=yo, XS=xs, YS=ys)


def results(nodes, **config):
    findings = []
    def report(rule, severity, path, message, **evidence):
        findings.append((rule, evidence))
    scan_ui(nodes, config, report)
    return findings


def ids(nodes, **config):
    return [r for r, _ in results(nodes, **config)]


def button(parent=None, **values):
    return Node("TextButton", parent, **dict(dict(Size=dims(12, 20), Text="Aç", TextSize=9), **values))


def panel(cls="Frame", **values):
    return Node(cls, **dict(dict(ClipsDescendants=True, Size=dims(100, 160)), **values))


class TestSerializedUI(unittest.TestCase):
    def test_default_buttons_and_prompt(self):
        prompt = Node("ProximityPrompt", MaxActivationDistance=0, ActionText=" ")
        self.assertCountEqual(ids([button(), prompt]), ["UI001", "UI002", "PROMPT001", "PROMPT002"])

    def test_prompt_style_and_disabled(self):
        for style in ("Custom", 1, "unknown"):
            self.assertEqual(ids([Node("ProximityPrompt", Style=style, ActionText="")]), [])
        self.assertEqual(ids([Node("ProximityPrompt", Enabled=False, MaxActivationDistance=0, ActionText="")]), [])
        self.assertEqual(ids([Node("ProximityPrompt", Style="Custom", MaxActivationDistance=-1)]), ["PROMPT001"])
        self.assertEqual(ids([Node("ProximityPrompt", MaxActivationDistance="NaN")]), [])

    def test_hidden_ancestors(self):
        roots = [Node("Frame", Visible=False), Node("CanvasGroup", GroupTransparency=1)]
        roots += [Node(c, Enabled=False) for c in ["ScreenGui", "SurfaceGui", "BillboardGui"]]
        for root in roots:
            with self.subTest(cls=root.cls):
                self.assertEqual(ids([button(Node("Frame", root))]), [])

    def test_suppressed_input_does_not_suppress_legible_caption_check(self):
        self.assertEqual(ids([button(Node("Frame", Interactable=False))]), ["UI002"])
        self.assertEqual(ids([button(Active=False)]), ["UI002"])
        self.assertCountEqual(ids([button(Node("Frame", Active=False))]), ["UI001", "UI002"])

    def test_units_are_not_screen_pixels_on_world_guis(self):
        for cls in ["SurfaceGui", "BillboardGui"]:
            self.assertEqual(ids([button(Node(cls))]), [])

    def test_modifiers_localized_and_inherited(self):
        root = Node("ScreenGui")
        branch = Node("Frame", root)
        target = button(branch)
        sibling = button(Node("Frame", root))
        Node("UIScale", branch)
        self.assertCountEqual(ids([target, sibling]), ["UI001", "UI002"])
        Node("StyleLink", root)
        self.assertEqual(ids([target, sibling]), [])

    def test_auto_layout_cannot_prove_physical_button_bounds(self):
        for kind in ["UIPageLayout", "UIGridLayout", "UIListLayout", "UITableLayout", "UIPadding"]:
            p = panel()
            Node(kind, p)
            b = button(p, Position=dims(200, 0), TextSize=18)
            self.assertEqual(ids([b]), [], kind)
        self.assertEqual(ids([button(AutomaticSize="XY", TextSize=18)]), [])
        for modifier in ["UISizeConstraint", "UIAspectRatioConstraint", "UIFlexItem"]:
            b = button(TextSize=18)
            Node(modifier, b)
            self.assertEqual(ids([b]), [])

    def test_rich_scaled_transparent_and_placeholder(self):
        for prop in [dict(RichText=True), dict(TextScaled=True), dict(TextTransparency=1), dict(Text="")]:
            self.assertEqual(ids([Node("TextLabel", **dict(dict(Text="X", TextSize=8), **prop))]), [])
        self.assertEqual(ids([Node("TextBox", PlaceholderText="Ara...", TextSize=8)]), ["UI002"])
        self.assertEqual(ids([button()], min_button_px=10, min_text_px=9), [])

    def test_bounds(self):
        c = Node("UISizeConstraint", MinSize={"X":100, "Y":10}, MaxSize={"X":20, "Y":100})
        self.assertEqual(results([c]), [("UI003", {"inverted_bounds":{"X":[100.0,20.0]}})])
        self.assertEqual(ids([Node("UITextSizeConstraint", MinTextSize=24, MaxTextSize=18)]), ["UI003"])
        self.assertEqual(ids([Node("UITextSizeConstraint", MinTextSize=18, MaxTextSize=18)]), [])
        self.assertEqual(ids([Node("UITextSizeConstraint", MinTextSize=64)]), [])
        self.assertEqual(ids([Node("UISizeConstraint", MinSize={"X":4,"Y":3}, MaxSize={"X":"INF","Y":2})]), ["UI003"])

    def test_clipping_anchor_and_scaled_position(self):
        p = panel()
        b = button(p, Size=dims(0, 40, xs=.4), Position=dims(42, 0, xs=1), AnchorPoint={"X":1,"Y":0})
        hits = results([b])
        self.assertEqual(hits[0], ("UI004", {"parent":"/Frame", "parent_size_px":[100,160],
                                             "button_rect_px":[102,0,142,40]}))
        self.assertEqual(hits[1][0], "UI002")

    def test_clipping_all_directions_and_partial_visibility(self):
        p = panel()
        for xy in [(101,0), (-41,0), (0,161), (0,-41)]:
            self.assertEqual(ids([button(p, Size=dims(40,40), Position=dims(*xy), TextSize=18)]), ["UI004"])
        for xy in [(99,0), (-39,0), (0,159), (0,-39), (100,0), (-40.2,0)]:
            self.assertEqual(ids([button(p, Size=dims(40,40), Position=dims(*xy), TextSize=18)]), [])

    def test_uncertain_geometry_skips_clip(self):
        roots = [panel("ScrollingFrame"), panel(ClipsDescendants=False), panel(Rotation=1),
                 panel(Size=dims(0,100,xs=.5)), panel(AutomaticSize=3), panel(Size=dims("nan",100))]
        for p in roots:
            self.assertEqual(ids([button(p, Size=dims(40,40), Position=dims(500,0), TextSize=18)]), [])
        for override in [dict(Rotation=20), dict(SizeConstraint="RelativeXX"), dict(Position={"XS":0}), dict(AnchorPoint={"X":"bad","Y":1})]:
            b = button(panel(), **dict(dict(Size=dims(40,40), Position=dims(500,0), TextSize=18), **override))
            self.assertEqual(ids([b]), [])

    def test_deep_context_is_iterative_and_input_order_independent(self):
        leaf = Node("ScreenGui", Enabled=False)
        for _ in range(1100):
            leaf = Node("Folder", leaf)
        self.assertEqual(ids([button(leaf), leaf]), [])
