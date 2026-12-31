"""Public, synthetic Studio XML reader contract fixtures (stdlib unittest)."""
from dataclasses import dataclass, field
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import placesentry_input as reader


@dataclass
class Record:
    cls: str
    name: str
    path: str
    props: dict
    parent: object = None
    children: list = field(default_factory=list)


class InputTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "sample.rbxlx"

    def load(self, xml, **opts):
        self.path.write_bytes(xml.encode("utf-8") if isinstance(xml, str) else xml)
        return reader.read_place(self.path, Record, **opts)

    def test_realistic_envelope_unicode_metadata_and_extended_property_types(self):
        xml = '''<?xml version="1.0" encoding="UTF-8"?>
<roblox version="4" xmlns:xmime="http://www.w3.org/2005/05/xmlmime" xmlns:v="urn:future">
  <External>null</External><External>nil</External><Meta name="ExplicitAutoJoints">true</Meta>
  <Item class="Model" referent="RBXa"><Properties>
    <string name="Name">İskele~/雷</string><v:Future name="Added" v:flag="yes"><v:Leaf>42</v:Leaf></v:Future>
  </Properties><Item class="Folder"/><Item class="Folder"/></Item>
  <Item class="Model"><Properties><string name="Name">İskele~/雷</string></Properties></Item>
  <SharedStrings><SharedString md5="test">YQ==</SharedString></SharedStrings>
</roblox>'''
        nodes = self.load(b"\xef\xbb\xbf" + xml.encode("utf-8"))
        self.assertEqual([n.path for n in nodes], [
            "/İskele~0~1雷[1]", "/İskele~0~1雷[2]", "/İskele~0~1雷[1]/Folder[1]",
            "/İskele~0~1雷[1]/Folder[2]",
        ])
        self.assertIs(nodes[3].parent, nodes[0])
        self.assertEqual(nodes[0].children, nodes[2:])
        added = nodes[0].props["Added"]
        self.assertEqual((added.tag, added.get("{urn:future}flag"), added[0].text),
                         ("{urn:future}Future", "yes", "42"))

    def test_paths_distinguish_same_name_and_escaped_segments(self):
        names = ["a/b", "a~1b", "a/b", "a[1]", "a"]
        xml = "".join('<Item class="Part"><Properties><string name="Name">'
                      + n + '</string></Properties></Item>' for n in names)
        self.assertEqual([n.path for n in self.load("<roblox>" + xml + "</roblox>")],
                         ["/a~1b[1]", "/a~01b[1]", "/a~1b[2]", "/a[1][1]", "/a[1]"])

    def test_source_and_comments_are_data(self):
        xml = '''<roblox><!-- <!DOCTYPE tag> --><Item class="ModuleScript"><Properties>
          <ProtectedString name="Source"><![CDATA[return "<!DOCTYPE html> <!ENTITY x>"]]></ProtectedString>
          <string name="Name">A &amp; B</string></Properties></Item></roblox>'''
        n = self.load(xml)[0]
        self.assertEqual(n.props["Source"].text, 'return "<!DOCTYPE html> <!ENTITY x>"')
        self.assertEqual(n.name, "A & B")

    def test_byte_limit_is_inclusive(self):
        data = b'<roblox><Item class="Part"/></roblox>'
        self.assertEqual(self.load(data, max_bytes=len(data))[0].name, "Part")
        with self.assertRaisesRegex(ValueError, "input limit"):
            self.load(data, max_bytes=len(data)-1)

    def test_incremental_unicode(self):
        prefix = '<roblox><Item class="Folder"><Properties><string name="Note">'
        xml = prefix + ('x' * (65535 - len(prefix))) + '雪' + '</string></Properties></Item></roblox>'
        self.assertTrue(self.load(xml)[0].props["Note"].text.endswith("雪"))

    def test_invalid_roots_classes_and_types(self):
        for xml, match in [
                ("<Part/>", "root"), ("<roblox/>", "No Roblox instances"),
                ("<roblox><roblox/></roblox>", "nested"), ("<roblox><Item/></roblox>", "class"),
                ('<roblox><Item class=""/></roblox>', "class"),
                ('<roblox><Item class=" Bad"/></roblox>', "class"),
                ('<roblox><Item class="Part!"/></roblox>', "class"),
                ('<roblox><External><Item class="Part"/></External></roblox>', "direct child"),
                ('<roblox><Item class="Part"><Properties/><Properties/></Item></roblox>', "Duplicate"),
                ('<roblox><Item class="Part"><Properties><bool/></Properties></Item></roblox>', "without a name"),
                ('<roblox><Item class="Part"><Properties><string name="Name"><X/>'
                 '</string></Properties></Item></roblox>', "plain text"),
                ('<roblox><Item class="Part" referent="x"/><Item class="Part" referent="x"/></roblox>',
                 "referent"),
                ('<roblox><Item class="Part"></roblox>', "Invalid XML")]:
            with self.subTest(xml=xml), self.assertRaisesRegex(ValueError, match):
                self.load(xml)

    def test_duplicate_property_rejected_even_if_different_type(self):
        with self.assertRaisesRegex(ValueError, "Duplicate property 'CanCollide'"):
            self.load('<roblox><Item class="Part"><Properties><bool name="CanCollide">true</bool>'
                      '<string name="CanCollide">false</string></Properties></Item></roblox>')

    def test_dtd_and_bad_encodings(self):
        for dtd in ["<!DOCTYPE roblox>", '<!DOCTYPE roblox [<!ENTITY sample "abc">]>']:
            with self.subTest(dtd=dtd), self.assertRaisesRegex(ValueError, "DTD"):
                self.load(dtd+'<roblox><Item class="Part"/></roblox>')
        for data in [b"\xff\xfe", '<roblox/>'.encode("utf-16-le"), b"<roblox>\xff</roblox>"]:
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, "UTF-8"):
                self.load(data)

    def test_configurable_resource_guards(self):
        cases = [
            ("MAX_DEPTH", 2, '<Item class="Part"><Properties/></Item>', "depth"),
            ("MAX_ELEMENTS", 2, '<Item class="Part"/><Item class="Part"/>', "element limit"),
            ("MAX_INSTANCES", 1, '<Item class="Part"/><Item class="Part"/>', "instance limit"),
            ("MAX_PATH_BYTES", 6, '<Item class="Part"/>', "per-path"),
            ("MAX_TOTAL_PATH_BYTES", 8, '<Item class="Part"/><Item class="Part"/>', "cumulative"),
        ]
        for attr, bound, body, match in cases:
            with self.subTest(attr=attr), patch.object(reader, attr, bound):
                with self.assertRaisesRegex(ValueError, match):
                    self.load("<roblox>" + body + "</roblox>")

    def test_only_expected_extensions_accepted(self):
        self.path = self.path.with_suffix(".rbxl")
        with self.assertRaisesRegex(ValueError, "not binary"):
            self.load("unused")


if __name__ == "__main__":
    unittest.main()
