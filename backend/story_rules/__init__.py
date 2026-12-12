"""The story check: docs/STORY-RULES.md applied to a story's scenes on submit.

SugarCube runs much of what an author writes as JavaScript: every <<set>>,
<<if>> and <<print>>, link setters, macro arguments in backquotes, and even a
link's text ([[alert(1)|Cave]] runs alert - Wikifier.helpers.evalText in
SugarCube 2.37.3). So this is an allow-list, not a search for bad words: each
scene is read the way SugarCube reads it, without running anything, and only
the forms the rules describe are accepted. A refusal names the scene, the
line and an accepted form.

Each finding has a weight (docs/STORY-RULES.md "How the check decides"):
BLOCK refuses the submit - only the worst cases (code or CSS in the wrong
place, anything that reaches outside the story, SugarCube's system names) and
the platform's and game's rules. Everything else is a warning stored with the
submission: CODE (program code, or something the check can't read - the story
is marked hasCode) and UNSUPPORTED (something the platform can't play yet)
make the story wait - it isn't approved until there are rules for it - and
NOTE leaves it to the reviewer. When in doubt a finding is CODE, so nothing
the check can't read goes live: the control layer couldn't follow where it
leads, and reviewers couldn't read what it shows players.

Used by submission._check_twine_syntax, which runs on submit, on a
reviewer's Save review and again on Approve. The structure rules (links lead to
real scenes, endings, Retreat, LastResort, StoryInit's metadata and cover) and
the image rules stay there; this module covers what a scene may contain, the
special scenes and tags, the stylesheet and the Legend focus.

Modules, each using only the ones before it: vocabulary, expression,
markup, scene, story (the stylesheet and check_story).
"""

from backend.story_rules.expression import (  # noqa: F401
    ANY,
    BOOL,
    CHAR,
    ENUM,
    EQUIP,
    LIST,
    MAP,
    NAME,
    NUM,
    PARTY,
    STR,
)
from backend.story_rules.markup import (  # noqa: F401
    GOTO_RANGE_MAX,
)
from backend.story_rules.scene import (  # noqa: F401
    AREA_SLACK,
)
from backend.story_rules.story import (  # noqa: F401
    PLATFORM_CSS,
    check_scene,
    check_story,
    format_error,
    macro_exits,
    scene_outline,
    script_blocks,
    stylesheet_errors,
)
from backend.story_rules.vocabulary import (  # noqa: F401
    ALLOWED_HTML_TAGS,
    BLOCK,
    CODE,
    ENDING_NAME_MAX,
    ENDING_PARTS_MAX,
    ENDINGS_EXAMPLE,
    ENDINGS_VARIABLE,
    EQUIPMENT_FIELD,
    EQUIPMENT_IDS,
    FAILURE,
    FORMAT_NAME,
    FORMAT_VERSION,
    GENRES_EXAMPLE,
    GENRES_MAX,
    GENRES_MIN,
    GENRES_VARIABLE,
    HOLDING_KINDS,
    ITEM_FAMILY_IDS,
    ITEM_IDS,
    LASTRESORT,
    LEGEND_CHANGE_MAX,
    LEGEND_FIELDS,
    LEGEND_PAIRS_MAX,
    LEGEND_POINTS_MAX,
    LIST_FIELDS,
    NAME_FIELDS,
    NON_SCENE_TAGS,
    NOTE,
    NUMBER_FIELDS,
    PARTY_MAX,
    PLATFORM_CLASS_RE,
    PLATFORM_HTML,
    PLATFORM_ID_RE,
    RECORDED_KINDS,
    REFUSED_MEDIA_TAGS,
    REFUSED_PASSAGES,
    REFUSED_TAGS,
    STORY_NAME_MAX,
    STORY_TITLE_MAX,
    SUCCESS,
    SYSTEM_MEMBERS,
    SYSTEM_WORDS,
    TEMPLATE_TITLE,
    UNSUPPORTED,
    StoryCheck,
    ending_kind,
    finding,
    finding_text,
    list_values,
    pair_key,
    plain_text_problem,
    story_name_problem,
    story_title_problem,
)
