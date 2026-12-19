"""The tale page's frame wears the styles the editor publishes a story with
(app/tale/frameCss.generated.ts): SugarCube's own look and the editor's two
Wudlands layers, copied by scripts/generate_tale_frame_css.mjs. This fails
when SugarCube or the editor's runtime stylesheets changed and the copy was
not made again - a test run would no longer look like the editor's Play.

Skipped without node."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_the_frame_styles_are_the_editors():
    node = shutil.which("node")
    if not node:
        pytest.skip("needs node")
    result = subprocess.run(
        [node, "scripts/generate_tale_frame_css.mjs", "--check"],
        cwd=ROOT, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr or result.stdout
