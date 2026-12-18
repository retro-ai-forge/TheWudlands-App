"""
The control layer's own cleaning of a scene's HTML, after the engine's
(ARCHITECTURE.md "Every click": distrust the engine; the engine's is
twinejs-integrated/engine/src/clean.js). It keeps only what the engine's
cleaning may leave, by allow-lists: so even an engine made to misbehave can't
send the player a script, an event attribute, a link out of the story or a
style beyond the hotspots' places.

- Tags: the text and table tags a story may write, and SugarCube's own
  (links, buttons, labels, radio buttons, checkboxes, drop-downs). Scripts,
  styles, frames, forms, media and the like go with everything inside them;
  any other tag goes, its text stays.
- Attributes: `class` (plain class names), `data-choice` and `data-input`
  (the places in `choices` and `inputs`), an image's `src` and `alt`, an
  input's `type` (radio or checkbox; other inputs go) and `checked`, an
  option's `selected`, and on hotspots only the style the engine writes
  (their place on the picture, in percent).
- Images: a story names its pictures (`cave.webp`, submission's
  _IMAGE_FILENAME_RE); each becomes the bucket address of the story's stage
  (`review` for test runs, `served` for live stories). Any other `src` drops
  the image.

Text is escaped again on the way out, so nothing the engine sends is passed
through as markup unread.
"""

from __future__ import annotations

import re
from html import escape
from html.parser import HTMLParser
from typing import Callable, List, Optional

MAX_HTML_CHARS = 256 * 1024

_TAGS = frozenset({
    "a", "abbr", "article", "aside", "b", "bdi", "bdo", "blockquote", "br", "button", "caption", "center",
    "cite", "code", "col", "colgroup", "dd", "del", "dfn", "div", "dl", "dt", "em", "figcaption", "figure",
    "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "i", "img", "input", "ins", "kbd", "label",
    "li", "mark", "ol", "optgroup", "option", "p", "pre", "q", "rp", "rt", "ruby", "s", "samp", "section",
    "select", "small", "span", "strong", "sub", "sup", "table", "tbody", "td", "tfoot", "th", "thead", "time",
    "tr", "u", "ul", "var", "wbr",
})
_VOID = frozenset({"br", "col", "hr", "img", "input", "wbr"})
# Gone with everything inside them (the engine's DROPPED, and more).
_DROPPED = frozenset({
    "script", "style", "noscript", "template", "iframe", "frame", "frameset", "object", "embed", "applet",
    "link", "meta", "base", "form", "textarea", "audio", "video", "source", "track", "canvas", "svg", "math",
    "picture", "title", "head", "xmp", "plaintext", "noembed", "noframes", "dialog", "portal",
})
_ATTRIBUTES = {
    "img": frozenset({"src", "alt"}),
    "input": frozenset({"type", "checked"}),
    "option": frozenset({"selected"}),
}
_CLASS = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
_PLACE = re.compile(r"\d{1,4}\Z")
_IMAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*\.(?:webp|png|jpg)\Z")
_PERCENT = re.compile(r"\d{1,3}(?:\.\d{1,6})?%\Z")
_HOTSPOTS_STYLE = "position:relative;display:inline-block;line-height:0"


class TooLarge(ValueError):
    """The scene's HTML is over MAX_HTML_CHARS."""


def _classes(value: Optional[str]) -> List[str]:
    return [name for name in (value or "").split() if _CLASS.match(name)][:32]


def _hotspot_style(value: Optional[str]) -> str:
    """The style the engine gives a hotspot, rebuilt from its percentages."""
    parts = ["position:absolute", "box-sizing:border-box"]
    found = {}
    for declaration in (value or "").split(";"):
        prop, _, val = declaration.partition(":")
        prop, val = prop.strip().lower(), val.strip()
        if prop in ("left", "top", "width", "height") and _PERCENT.match(val):
            found[prop] = val
    parts += [f"{side}:{found[side]}" for side in ("left", "top", "width", "height") if side in found]
    return ";".join(parts)


class _Cleaner(HTMLParser):
    def __init__(self, image_url: Callable[[str], Optional[str]]):
        super().__init__(convert_charrefs=True)
        self.image_url = image_url
        self.out: List[str] = []
        self.open: List[str] = []
        self.dropping: List[str] = []

    def _start(self, tag: str, attrs: list, closed: bool) -> None:
        tag = tag.lower()
        if self.dropping:
            if tag == self.dropping[-1] and not closed and tag not in _VOID:
                self.dropping.append(tag)
            return
        if tag in _DROPPED:
            if not closed and tag not in _VOID:
                self.dropping.append(tag)
            return
        if tag not in _TAGS:
            return
        given = {}
        for name, value in attrs:
            name = (name or "").lower()
            if name not in given:
                given[name] = value
        kept = []
        classes = _classes(given.get("class"))
        if classes:
            kept.append(("class", " ".join(classes)))
        for name in ("data-choice", "data-input"):
            if given.get(name) is not None and _PLACE.match(given[name]):
                kept.append((name, given[name]))
        allowed = _ATTRIBUTES.get(tag, frozenset())
        if tag == "img":
            name = given.get("src") or ""
            url = self.image_url(name) if _IMAGE_NAME.match(name) else None
            if not url:
                return
            kept.append(("src", url))
            if given.get("alt"):
                kept.append(("alt", given["alt"]))
        if tag == "input":
            kind = (given.get("type") or "").lower()
            if kind not in ("radio", "checkbox"):
                return
            kept.append(("type", kind))
        for flag in ("checked", "selected"):
            if flag in allowed and flag in given:
                kept.append((flag, None))
        if "wud-hotspots" in classes:
            kept.append(("style", _HOTSPOTS_STYLE))
        elif "wud-hotspot" in classes:
            kept.append(("style", _hotspot_style(given.get("style"))))
        text = "".join(
            f" {name}" if value is None else f' {name}="{escape(value, quote=True)}"' for name, value in kept
        )
        self.out.append(f"<{tag}{text}>")
        if tag not in _VOID:
            self.open.append(tag)

    def handle_starttag(self, tag, attrs):
        self._start(tag, attrs, closed=False)

    def handle_startendtag(self, tag, attrs):
        self._start(tag, attrs, closed=True)
        tag = tag.lower()
        if not self.dropping and tag in _TAGS and tag not in _VOID and self.open and self.open[-1] == tag:
            self.open.pop()
            self.out.append(f"</{tag}>")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self.dropping:
            if tag == self.dropping[-1]:
                self.dropping.pop()
            return
        if tag in self.open:
            while self.open:
                last = self.open.pop()
                self.out.append(f"</{last}>")
                if last == tag:
                    break

    def handle_data(self, data):
        if not self.dropping:
            self.out.append(escape(data, quote=False))

    def result(self) -> str:
        while self.open:
            self.out.append(f"</{self.open.pop()}>")
        return "".join(self.out)


def clean(html: str, image_url: Callable[[str], Optional[str]]) -> str:
    """The scene as the player may get it. `image_url(name)` gives a picture's
    address on the story's stage, or None to drop the picture."""
    if not isinstance(html, str):
        return ""
    if len(html) > MAX_HTML_CHARS:
        raise TooLarge(f"the scene's HTML holds {len(html)} characters, at most {MAX_HTML_CHARS}")
    cleaner = _Cleaner(image_url)
    cleaner.feed(html)
    cleaner.close()
    return cleaner.result()
