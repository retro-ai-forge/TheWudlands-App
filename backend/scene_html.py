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
- Attributes: `class` (plain class names), `data-choice`, `data-input`,
  `data-check` and `data-check-who` (the places in `choices`, `inputs` and
  `checks`), an image's `src` and `alt`, an
  input's `type` (radio or checkbox; other inputs go) and `checked`, an
  option's `selected`, and on hotspots only the style the engine writes
  (their place on the picture, in percent).
- Images: a story names its pictures (`cave.webp`, submission's
  _IMAGE_FILENAME_RE); each becomes the bucket address of the story's stage
  (`review` for test runs, `served` for live stories). Any other `src` drops
  the image.

Text is escaped again on the way out, so nothing the engine sends is passed
through as markup unread.

**What it removes is reported** (`Findings`, logged by the caller): on a
healthy engine the second cleaning finds nothing. `unexpected` is what the
engine's own cleaning removes or never writes (a script, an event attribute,
a picture from outside, a text field, a style beyond the hotspots'): an engine
bug, or a story that got out of its page in the engine. `differences` is
harmless but tells the two cleanings apart: a tag the engine passes and this
one doesn't (the story check only notes such tags), a comment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser
from typing import Callable, List, Optional

MAX_HTML_CHARS = 256 * 1024

_TAGS = frozenset({
    "a", "abbr", "article", "aside", "b", "bdi", "bdo", "blockquote", "br", "button", "caption", "center",
    "cite", "code", "col", "colgroup", "dd", "del", "details", "dfn", "div", "dl", "dt", "em", "figcaption", "figure",
    "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "i", "img", "input", "ins", "kbd", "label",
    "li", "mark", "ol", "optgroup", "option", "p", "pre", "q", "rp", "rt", "ruby", "s", "samp", "section",
    "select", "small", "span", "strong", "sub", "summary", "sup", "table", "tbody", "td", "tfoot", "th", "thead", "time",
    "tr", "u", "ul", "var", "wbr",
})
_VOID = frozenset({"br", "col", "hr", "img", "input", "wbr"})
# Gone with everything inside them (the engine's DROPPED, and more).
_DROPPED = frozenset({
    "script", "style", "noscript", "template", "iframe", "frame", "frameset", "object", "embed", "applet",
    "link", "meta", "base", "form", "textarea", "audio", "video", "source", "track", "canvas", "svg", "math",
    "picture", "title", "head", "xmp", "plaintext", "noembed", "noframes", "dialog", "portal",
})
# Of those, what the engine's own cleaning drops (engine/src/clean.js DROPPED)
# and what the story check refuses outright: finding one means the engine's
# cleaning or the check was got past. The rest the check only notes (a story
# with <dialog> can be submitted), so a healthy engine may pass them on.
_DROPPED_UNEXPECTED = frozenset({
    "script", "style", "noscript", "template", "iframe", "object", "embed", "link", "meta", "base", "form",
    "textarea", "audio", "video", "source", "track", "canvas", "svg", "math", "picture",
    "frame", "frameset", "applet", "portal",
})
_ATTRIBUTES = {
    "img": frozenset({"src", "alt"}),
    "input": frozenset({"type", "checked"}),
    "option": frozenset({"selected"}),
    # A table cell spanning columns or rows (accepted since 2026-12-28): whole numbers only.
    "td": frozenset({"colspan", "rowspan"}),
    "th": frozenset({"colspan", "rowspan"}),
}
_SPAN = re.compile(r"[1-9][0-9]?\Z")
_PLACES = ("data-choice", "data-input", "data-check", "data-check-who")
_EVERY_TAG = frozenset({"class", *_PLACES})
_CLASS = re.compile(r"[A-Za-z0-9_-]+\Z")
_PLACE = re.compile(r"\d{1,4}\Z")
_IMAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*\.(?:webp|png|jpg)\Z")
_PERCENT = re.compile(r"\d{1,3}(?:\.\d{1,6})?%\Z")
_HOTSPOTS_STYLE = "position:relative;display:inline-block;line-height:0"
_HOTSPOT_FIXED = {("position", "absolute"), ("box-sizing", "border-box")}
_FINDINGS_KEPT = 20
_DETAIL_MAX = 80


class TooLarge(ValueError):
    """The scene's HTML is over MAX_HTML_CHARS."""


@dataclass
class Findings:
    """What the cleaning removed: the first few of each kind, and how many."""

    unexpected: List[str] = field(default_factory=list)
    differences: List[str] = field(default_factory=list)
    count: int = 0

    def add(self, unexpected: bool, what: str) -> None:
        self.count += 1
        found = self.unexpected if unexpected else self.differences
        if len(found) < _FINDINGS_KEPT and what not in found:
            found.append(what[:_DETAIL_MAX])

    def __bool__(self) -> bool:
        return self.count > 0


def _classes(value: Optional[str], findings: Findings) -> List[str]:
    kept = []
    for name in (value or "").split():
        if _CLASS.match(name):
            kept.append(name)
        else:
            findings.add(True, f"class {name!r}")
    return kept


def _declarations(value: Optional[str]) -> List[tuple]:
    out = []
    for declaration in (value or "").split(";"):
        prop, sep, val = declaration.partition(":")
        if prop.strip() or val.strip():
            out.append((prop.strip().lower(), val.strip().lower() if sep else None))
    return out


def _hotspot_style(value: Optional[str], findings: Findings) -> str:
    """The style the engine gives a hotspot, rebuilt from its percentages."""
    found = {}
    for prop, val in _declarations(value):
        if prop in ("left", "top", "width", "height") and val is not None and _PERCENT.match(val):
            found[prop] = val
        elif (prop, val) not in _HOTSPOT_FIXED:
            findings.add(True, f"hotspot style {prop}:{val}")
    parts = ["position:absolute", "box-sizing:border-box"]
    parts += [f"{side}:{found[side]}" for side in ("left", "top", "width", "height") if side in found]
    return ";".join(parts)


class _Cleaner(HTMLParser):
    def __init__(self, image_url: Callable[[str], Optional[str]], findings: Findings):
        super().__init__(convert_charrefs=True)
        self.image_url = image_url
        self.findings = findings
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
            self.findings.add(tag in _DROPPED_UNEXPECTED, f"<{tag}>")
            if not closed and tag not in _VOID:
                self.dropping.append(tag)
            return
        if tag not in _TAGS:
            self.findings.add(False, f"<{tag}>")
            return
        given = {}
        for name, value in attrs:
            name = (name or "").lower()
            if name not in given:
                given[name] = value
        allowed = _EVERY_TAG | _ATTRIBUTES.get(tag, frozenset())
        classes = _classes(given.get("class"), self.findings)
        hotspot = "wud-hotspots" if "wud-hotspots" in classes else "wud-hotspot" if "wud-hotspot" in classes else None
        for name in given:
            if name not in allowed and not (name == "style" and hotspot):
                self.findings.add(True, f"{name} on <{tag}>")
        kept = []
        if classes:
            kept.append(("class", " ".join(classes)))
        for name in _PLACES:
            if given.get(name) is None and name not in given:
                continue
            if given.get(name) is not None and _PLACE.match(given[name]):
                kept.append((name, given[name]))
            else:
                self.findings.add(True, f"{name}={given.get(name)!r} on <{tag}>")
        if tag == "img":
            name = given.get("src") or ""
            url = self.image_url(name) if _IMAGE_NAME.match(name) else None
            if not url:
                self.findings.add(True, f"picture {name!r}")
                return
            kept.append(("src", url))
            if given.get("alt"):
                kept.append(("alt", given["alt"]))
        if tag == "input":
            kind = (given.get("type") or "").lower()
            if kind not in ("radio", "checkbox"):
                self.findings.add(True, f"input type {kind or 'text'}")
                return
            kept.append(("type", kind))
        for span in ("colspan", "rowspan"):
            if span in allowed and given.get(span) is not None:
                if _SPAN.match(given[span]):
                    kept.append((span, given[span]))
                else:
                    self.findings.add(True, f"{span}={given[span]!r} on <{tag}>")
        for flag in ("checked", "selected"):
            if flag in allowed and flag in given:
                kept.append((flag, None))
        if hotspot == "wud-hotspots":
            if "style" in given and _declarations(given["style"]) != _declarations(_HOTSPOTS_STYLE):
                self.findings.add(True, f"hotspots style {given['style']}")
            kept.append(("style", _HOTSPOTS_STYLE))
        elif hotspot == "wud-hotspot":
            kept.append(("style", _hotspot_style(given.get("style"), self.findings)))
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

    def handle_comment(self, data):
        if not self.dropping:
            self.findings.add(False, "comment")

    def handle_decl(self, decl):
        self.findings.add(False, "declaration")

    def handle_pi(self, data):
        self.findings.add(False, "processing instruction")

    def unknown_decl(self, data):
        self.findings.add(False, "declaration")

    def result(self) -> str:
        while self.open:
            self.out.append(f"</{self.open.pop()}>")
        return "".join(self.out)


def clean(html: str, image_url: Callable[[str], Optional[str]], findings: Optional[Findings] = None) -> str:
    """The scene as the player may get it. `image_url(name)` gives a picture's
    address on the story's stage, or None to drop the picture. What is removed
    goes into `findings` when given."""
    findings = findings if findings is not None else Findings()
    if not isinstance(html, str):
        return ""
    if len(html) > MAX_HTML_CHARS:
        raise TooLarge(f"the scene's HTML holds {len(html)} characters, at most {MAX_HTML_CHARS}")
    cleaner = _Cleaner(image_url, findings)
    cleaner.feed(html)
    cleaner.close()
    return cleaner.result()
