"""Bounded reader for Studio place/model XML. Never resolves external resources."""
from __future__ import annotations

import codecs
from collections import Counter
from pathlib import Path
import re
from typing import TypeVar
from xml.etree import ElementTree as ET
from xml.parsers import expat

DEFAULT_MAX_BYTES = 64 * 1024 * 1024
MAX_DEPTH = 256                     # Includes property value and metadata elements.
MAX_INSTANCES = 100_000
MAX_ELEMENTS = 1_000_000
MAX_PATH_BYTES = 32_768             # UTF-8, after escaping.
MAX_TOTAL_PATH_BYTES = 64 * 1024 * 1024
_CLASS = re.compile(r"[A-Za-z][A-Za-z0-9_]*", re.ASCII)
_N = TypeVar("_N")


def _et_name(expanded: str) -> str:
    # Expat uses 'URI}local'; ElementTree callers expect '{URI}local'.
    return "{" + expanded if "}" in expanded else expanded


def _brief(s: str) -> str:
    return repr(s[:64] + ("…" if len(s) > 64 else ""))


def _tree(path: Path, max_bytes: int) -> ET.Element:
    tree = ET.TreeBuilder()
    tags: list[str] = []
    n_items = n_elems = 0
    parser = expat.ParserCreate("UTF-8", namespace_separator="}")
    referents: set[str] = set()

    def invalid(message: str) -> None:
        raise ValueError(f"{message} (line {parser.CurrentLineNumber})")

    def start(raw: str, attrs: dict[str, str]) -> None:
        nonlocal n_items, n_elems
        tag = _et_name(raw)
        parent = tags[-1] if tags else None
        n_elems += 1
        if len(tags) >= MAX_DEPTH:
            invalid(f"XML depth exceeds the {MAX_DEPTH}-element limit")
        if n_elems > MAX_ELEMENTS:
            invalid(f"XML exceeds the {MAX_ELEMENTS}-element limit")
        if parent is None and tag != "roblox":
            invalid("Expected a Roblox XML document with a <roblox> root")
        if tag == "roblox" and parent is not None:
            invalid("Unexpected nested <roblox> root")
        if tag == "Item":
            if parent not in ("roblox", "Item"):
                invalid("<Item> must be a direct child of <roblox> or <Item>")
            n_items += 1
            if n_items > MAX_INSTANCES:
                invalid(f"XML exceeds the {MAX_INSTANCES}-instance limit")
            cls = attrs.get("class", "")
            if not _CLASS.fullmatch(cls):
                invalid("Each <Item> needs a valid class identifier")
            ref = attrs.get("referent")
            if ref is not None:
                if not ref.strip() or ref in referents:
                    invalid("Empty or duplicate Item referent")
                referents.add(ref)
        if tag == "Properties" and parent != "Item":
            invalid("<Properties> must be a direct child of <Item>")
        tags.append(tag)
        tree.start(tag, {_et_name(k): v for k, v in attrs.items()})

    def end(raw: str) -> None:
        tree.end(_et_name(raw))
        tags.pop()

    def no_dtd(*_unused) -> None:
        invalid("DTD and entity declarations are not supported")

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = tree.data
    parser.StartDoctypeDeclHandler = no_dtd
    parser.ExternalEntityRefHandler = no_dtd
    parser.EntityDeclHandler = no_dtd

    used = 0
    decoder = codecs.getincrementaldecoder("utf-8-sig")("strict")
    try:
        with path.open("rb") as stream:
            while True:
                data = stream.read(min(64 * 1024, max_bytes - used + 1))
                used += len(data)
                if used > max_bytes:
                    raise ValueError(f"XML exceeds the {max_bytes:,}-byte input limit.")
                # Reject UTF-16/32 byte patterns even without a BOM. NUL is not XML text.
                if b"\x00" in data:
                    raise ValueError("Expected UTF-8 Roblox XML without NUL bytes.")
                parser.Parse(decoder.decode(data, final=not data), not data)
                if not data:
                    break
    except UnicodeDecodeError as exc:
        raise ValueError("Expected UTF-8 Roblox XML.") from exc
    except expat.ExpatError as exc:
        raise ValueError(f"Invalid XML: {exc}") from exc
    return tree.close()


def read_place(path: Path, Node: type[_N], max_bytes: int = DEFAULT_MAX_BYTES) -> list[_N]:
    """Parse an export using the caller's node type, in historical inspection order.

    Identity is name + same-name sibling ordinal. Literal '~' and '/' in names are
    escaped as '~0' and '~1'. Like v0.1, missing or empty Name falls back to class.
    Unknown property types and optional metadata are allowed; scripts are inert text.
    """
    path = Path(path)
    if path.suffix.lower() not in {".rbxlx", ".rbxmx", ".xml"}:
        raise ValueError("Use a Studio XML export (.rbxlx or .rbxmx), not binary .rbxl/.rbxm.")
    if type(max_bytes) is not int or max_bytes < 1:
        raise ValueError("max_bytes must be a positive integer.")
    root = _tree(path, max_bytes)
    nodes: list[_N] = []
    todo = [(root, None, "", 0)]
    total_path_bytes = 0
    while todo:
        element, parent, prefix, prefix_bytes = todo.pop()
        siblings = []
        seen = Counter()
        for item in element.iterfind("Item"):
            cls = item.attrib["class"]
            props = {}
            group = item.find("Properties")
            if group is not None:
                if len(item.findall("Properties")) > 1:
                    raise ValueError(f"Duplicate <Properties> on Item class {_brief(cls)}.")
                for prop in group:
                    key = prop.get("name")
                    if not key or not key.strip():
                        raise ValueError(f"Property without a name on Item class {_brief(cls)}.")
                    if key in props:
                        raise ValueError(f"Duplicate property {_brief(key)} on Item class {_brief(cls)}.")
                    props[key] = prop
            named = props.get("Name")
            if named is not None and len(named):
                raise ValueError(f"Name property must be plain text on Item class {_brief(cls)}.")
            name = (named.text or cls) if named is not None else cls
            if len(name) > MAX_PATH_BYTES:
                raise ValueError("Instance path exceeds the per-path byte limit.")
            escaped = name.replace("~", "~0").replace("/", "~1")
            seen[escaped] += 1
            segment = f"/{escaped}[{seen[escaped]}]"
            path_bytes = prefix_bytes + len(segment.encode("utf-8"))
            if path_bytes > MAX_PATH_BYTES:
                raise ValueError("Instance path exceeds the per-path byte limit.")
            total_path_bytes += path_bytes
            if total_path_bytes > MAX_TOTAL_PATH_BYTES:
                raise ValueError("Instance paths exceed the cumulative byte limit.")
            path_text = prefix + segment
            node = Node(cls, name, path_text, props, parent)
            if parent is not None:
                parent.children.append(node)
            nodes.append(node)
            siblings.append((item, node, path_text, path_bytes))
        todo.extend(reversed(siblings))
    if not nodes:
        raise ValueError("No Roblox instances found.")
    return nodes
