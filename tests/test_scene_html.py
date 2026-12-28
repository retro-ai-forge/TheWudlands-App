"""The control layer's own cleaning of a scene's HTML (backend/scene_html.py):
what the engine's cleaning leaves passes unchanged in meaning, anything else
a misbehaving engine could send is dropped. No database needed."""

import pytest

from backend import scene_html


def _url(name):
    return f"https://storage.example/review/{name}"


def clean(html):
    return scene_html.clean(html, _url)


def test_a_scene_as_the_engine_sends_it_keeps_its_text_choices_and_inputs():
    html = (
        '<div class="passage"><p>The <em>wind</em> howls &amp; bites.</p>'
        '<a class="link-internal macro-link" data-choice="0">Walk the trail</a>'
        '<button class="macro-button link-internal" data-choice="1">Rest</button>'
        '<label><input type="radio" data-input="0" checked> North</label>'
        '<label><input type="checkbox" data-input="1"> Move carefully</label>'
        '<select class="macro-listbox" data-input="2"><option selected>Sword</option><option>Bow</option></select>'
        "</div>"
    )
    assert clean(html) == (
        '<div class="passage"><p>The <em>wind</em> howls &amp; bites.</p>'
        '<a class="link-internal macro-link" data-choice="0">Walk the trail</a>'
        '<button class="macro-button link-internal" data-choice="1">Rest</button>'
        '<label><input data-input="0" type="radio" checked> North</label>'
        '<label><input data-input="1" type="checkbox"> Move carefully</label>'
        '<select class="macro-listbox" data-input="2"><option selected>Sword</option><option>Bow</option></select>'
        "</div>"
    )


@pytest.mark.parametrize("html", [
    '<div><script>alert(1)</script></div>',
    '<div><style>body{display:none}</style></div>',
    '<div><iframe src="https://evil.example"></iframe></div>',
    '<div><svg><script>alert(1)</script></svg></div>',
    '<div><form action="https://evil.example"><button>Send</button></form></div>',
    '<div><template><img src="x.webp"></template></div>',
    '<div><object data="x"><object></object></object></div>',
    '<div><!-- a comment --></div>',
])
def test_scripts_styles_frames_forms_and_comments_go_with_everything_inside(html):
    assert clean(html) == "<div></div>"


def test_attributes_beyond_the_allow_list_go():
    html = (
        '<div id="x" onclick="alert(1)" style="color:red" data-passage="Secret" title="Secret" '
        'class="ok bad\'class"><a href="javascript:alert(1)" data-choice="0" onmouseover="x()">Go</a></div>'
    )
    assert clean(html) == '<div class="ok"><a data-choice="0">Go</a></div>'


def test_only_radio_buttons_and_checkboxes_stay_of_the_inputs():
    assert clean('<p><input type="text" value="x"><input type="hidden" name="a"><input type="radio"></p>') == (
        '<p><input type="radio"></p>'
    )


def test_places_are_numbers_only():
    assert clean('<a data-choice="0 onclick=x" data-input="x">Go</a>') == "<a>Go</a>"


def test_pictures_become_the_stage_address_and_anything_else_is_dropped():
    assert clean('<p><img src="cave.webp" alt="A cave"></p>') == (
        '<p><img src="https://storage.example/review/cave.webp" alt="A cave"></p>'
    )
    for src in ("https://evil.example/x.webp", "../x.webp", "javascript:alert(1)", "x.gif", "data:image/png;base64,x"):
        assert clean(f'<p><img src="{src}"></p>') == "<p></p>", src


def test_hotspots_keep_only_their_place_in_percent():
    html = (
        '<div class="wud-hotspots" style="background:url(https://evil.example)"><img src="map.webp">'
        '<a class="wud-hotspot" data-choice="0" style="position:absolute;box-sizing:border-box;'
        'left:10%;top:20.5%;width:30%;height:15%;background:url(https://evil.example)"></a></div>'
    )
    assert clean(html) == (
        '<div class="wud-hotspots" style="position:relative;display:inline-block;line-height:0">'
        '<img src="https://storage.example/review/map.webp">'
        '<a class="wud-hotspot" data-choice="0" style="position:absolute;box-sizing:border-box;'
        'left:10%;top:20.5%;width:30%;height:15%"></a></div>'
    )
    assert clean('<span class="other" style="left:10%">x</span>') == '<span class="other">x</span>'


def test_text_is_escaped_again_and_tags_are_balanced():
    assert clean("<p>1 &lt; 2 &amp;&amp; <b>bold</p>") == "<p>1 &lt; 2 &amp;&amp; <b>bold</b></p>"
    assert clean("<div><p>open</div>") == "<div><p>open</p></div>"
    assert clean("</p>stray end") == "stray end"


def test_unknown_tags_go_and_their_text_stays():
    assert clean("<p><blink>Now</blink> <marquee>here</marquee></p>") == "<p>Now here</p>"


def test_a_scene_over_the_size_limit_is_refused():
    with pytest.raises(scene_html.TooLarge):
        clean("<p>" + "x" * scene_html.MAX_HTML_CHARS + "</p>")


# -- What the second cleaning removes is reported --

def _found(html):
    findings = scene_html.Findings()
    scene_html.clean(html, _url, findings)
    return findings


def test_a_scene_as_the_engine_cleans_it_has_nothing_to_report():
    html = (
        '<div class="passage"><p>Text</p><a class="link-internal" data-choice="0">Go</a>'
        '<label><input type="radio" data-input="0" checked> North</label><img src="cave.webp" alt="A cave">'
        '<div class="wud-hotspots" style="position:relative;display:inline-block;line-height:0">'
        '<a class="wud-hotspot" data-choice="1" style="position:absolute;box-sizing:border-box;left:10%;top:20%">'
        "</a></div></div>"
    )
    assert not _found(html)


@pytest.mark.parametrize("html, what", [
    ("<div><script>alert(1)</script></div>", "<script>"),
    ('<div><iframe src="https://evil.example"></iframe></div>', "<iframe>"),
    ('<a data-choice="0" onclick="steal()">Go</a>', "onclick on <a>"),
    ('<a href="https://fake-wallet.example">Claim</a>', "href on <a>"),
    ('<div style="position:fixed;inset:0">Enter your 12 words</div>', "style on <div>"),
    ('<p><img src="https://tracker.example/pixel.png"></p>', "picture 'https://tracker.example/pixel.png'"),
    ('<p><input type="text"></p>', "input type text"),
    ('<a data-choice="0 onclick=x">Go</a>', "data-choice='0 onclick=x' on <a>"),
    ('<a class="wud-hotspot" style="left:10%;background:url(https://evil.example)"></a>',
     "hotspot style background:url(https://evil.example)"),
])
def test_what_the_engines_own_cleaning_removes_is_reported_as_unexpected(html, what):
    findings = _found(html)
    assert what in findings.unexpected and not findings.differences


def test_tags_only_this_cleaning_drops_and_comments_are_differences():
    findings = _found("<p><marquee>Now</marquee><!-- a note --></p>")
    assert findings.differences == ["<marquee>", "comment"] and not findings.unexpected
    assert findings.count == 2


def test_what_the_story_check_accepts_is_never_unexpected():
    # Class names of any length and number, as the check's class values allow.
    long_name = "a" * 100
    many = " ".join(f"c{i}" for i in range(50))
    findings = _found(f'<p class="{long_name} {many}">x</p>')
    assert not findings
    assert clean(f'<p class="{long_name}">x</p>') == f'<p class="{long_name}">x</p>'
    # Tags the check only notes: removed, but a difference, not a warning.
    findings = _found("<div><dialog>Hidden</dialog><title>T</title></div>")
    assert findings.differences == ["<dialog>", "<title>"] and not findings.unexpected
    # Tags the check refuses outright are unexpected.
    assert _found('<div><frame src="x"></div>').unexpected == ["<frame>"]


def test_tables_fold_outs_and_an_areas_own_class_reach_the_player():
    # Accepted since 2026-12-28: cell spans as whole numbers, <details> fold-outs,
    # and a class of the writer's own on a clickable area (its place stays rebuilt).
    html = (
        '<div class="passage"><table class="stats"><tr><th colspan="2">Pack</th></tr>'
        '<tr><td rowspan="2">Rope</td><td colspan="x" width="9">2</td></tr></table>'
        '<details><summary>The letter</summary>Meet me at the mill.</details>'
        '<span class="wud-hotspots" style="position:relative;display:inline-block;line-height:0">'
        '<img src="gate.webp"><a class="wud-hotspot glow" data-choice="0" '
        'style="position:absolute;box-sizing:border-box;left:10%;top:20%;width:30%;height:40%"></a></span></div>'
    )
    findings = scene_html.Findings()
    assert scene_html.clean(html, _url, findings) == (
        '<div class="passage"><table class="stats"><tr><th colspan="2">Pack</th></tr>'
        '<tr><td rowspan="2">Rope</td><td>2</td></tr></table>'
        '<details><summary>The letter</summary>Meet me at the mill.</details>'
        '<span class="wud-hotspots" style="position:relative;display:inline-block;line-height:0">'
        '<img src="https://storage.example/review/gate.webp"><a class="wud-hotspot glow" data-choice="0" '
        'style="position:absolute;box-sizing:border-box;left:10%;top:20%;width:30%;height:40%"></a></span></div>'
    )
