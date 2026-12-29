"""Draw the crafting diagrams from the recipes: docs/crafting/recipes.drawio.xml
(every recipe but the runes) and docs/crafting/runes.drawio.xml (the runes).

The rules are docs/crafting/crafting-agent.md's: every ingredient, tool and
blueprint is a fresh node with exactly one edge, into its recipe's output,
which sits centred below its inputs (interior inputs raised a little, so the
edges don't crowd); the quantity is the edge's label; colours by kind (raw
green, processed yellow, tool blue, blueprint purple, product red). "T1" stands
for every tier. Recipes run left to right and wrap into rows inside their
section, so a new recipe always finds room.

    python scripts/generate_crafting_diagram.py           # write both files
    python scripts/generate_crafting_diagram.py --check   # fail when out of date
"""

import json
import sys
from pathlib import Path
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "backend" / "data"
OUT = ROOT / "docs" / "crafting"

W, H = 130, 44                 # a node
STEP = 160                     # from one input to the next
RAISE = 22                     # interior inputs sit this much higher
DROP = 130                     # from the inputs' row to the output
BLOCK_GAP = 70                 # between two recipes in a row
ROW_GAP = 90                   # between two rows
MAX_WIDTH = 4200               # where a row wraps
LEFT = 40

_NODE = "rounded=1;whiteSpace=wrap;html=1;fontSize=11;"
STYLE = {
    "raw": _NODE + "fillColor=#d5e8d4;strokeColor=#82b366;",
    "processed": _NODE + "fillColor=#fff2cc;strokeColor=#d6b656;",
    "tool": _NODE + "fillColor=#dae8fc;strokeColor=#6c8ebf;fontStyle=1;",
    "blueprint": _NODE + "fillColor=#e1d5e7;strokeColor=#9673a6;",
    "product": _NODE + "fillColor=#f8cecc;strokeColor=#b85450;fontStyle=1;",
    "kept": _NODE + "fillColor=#f8cecc;strokeColor=#b85450;fontStyle=1;dashed=1;",
}
OUTPUT_STYLE = {"raw": STYLE["raw"] + "fontStyle=1;", "processed": STYLE["processed"] + "fontStyle=1;",
                "tool": STYLE["tool"], "product": STYLE["product"]}
EDGE = ("edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=auto;html=1;fontSize=10;"
        "exitX=0.5;exitY=1;exitDx=0;exitDy=0;entryX=0.5;entryY=0;entryDx=0;entryDy=0;"
        "defaultLabelBackgroundColor=page;labelPadding=0 4;")
TITLE = "text;html=1;align=left;verticalAlign=middle;fontSize=20;fontStyle=1;"
NOTE = "text;html=1;align=left;verticalAlign=top;whiteSpace=wrap;fontSize=12;"
HEADING = "text;html=1;align=left;verticalAlign=middle;fontSize=16;fontStyle=1;"

PRODUCT_GROUPS = [
    ("weapon", "Weapons and ammunition"), ("shield", "Shields"), ("armor", "Armour and cloaks"),
    ("adventuring_gear", "Adventuring gear"), ("essentials", "Essentials"), ("mount", "Mounts and riding gear"),
    ("companion", "Companions and charms"), ("food", "Food"), ("potion", "Potions"),
]


def load(name):
    return json.loads((DATA / name).read_text())


def kinds():
    return {row["familyId"]: row.get("kind", ["product"])[0] for row in load("item-inventory-properties.json")}


def display_name(family):
    return family.replace("_", " ").title()


class Sheet:
    def __init__(self):
        self.cells = []
        self.n = 0
        self.y = 40

    def _id(self):
        self.n += 1
        return f"c{self.n}"

    def text(self, value, style, x, y, w, h):
        cid = self._id()
        self.cells.append(f'<mxCell id="{cid}" parent="1" style="{style}" value={quoteattr(value)} vertex="1">'
                          f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry" /></mxCell>')
        return cid

    def node(self, value, style, x, y):
        return self.text(value, style, x, y, W, H)

    def edge(self, source, target, label):
        cid = self._id()
        self.cells.append(f'<mxCell id="{cid}" edge="1" parent="1" source="{source}" target="{target}" '
                          f'style="{EDGE}" value={quoteattr(label)}><mxGeometry relative="1" as="geometry" /></mxCell>')

    def section(self, title, blocks):
        """A heading, then the recipes, left to right, wrapping into rows."""
        if not blocks:
            return
        self.text(title, HEADING, LEFT, self.y, 1200, 30)
        self.y += 50
        x, row_top = LEFT, self.y
        for inputs, output in blocks:
            width = max(len(inputs), 1) * STEP - (STEP - W)
            if x > LEFT and x + width > MAX_WIDTH:
                x, row_top = LEFT, row_top + RAISE + H + DROP + H + ROW_GAP
            base = row_top + RAISE
            out_x = x + (width - W) / 2
            out_id = self.node(output[0], output[1], out_x, base + DROP)
            for i, (label, style, qty) in enumerate(inputs):
                interior = 0 < i < len(inputs) - 1
                in_id = self.node(label, style, x + i * STEP, base - (RAISE if interior else 0))
                self.edge(in_id, out_id, qty)
            x += width + BLOCK_GAP
        self.y = row_top + RAISE + H + DROP + H + ROW_GAP + 40

    def xml(self, name):
        body = "\n        ".join(self.cells)
        return ('<?xml version="1.0" encoding="UTF-8"?>\n<mxfile host="app.diagrams.net">\n'
                f'  <diagram id="{name}" name="{name}">\n'
                '    <mxGraphModel grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" '
                'page="0" pageScale="1" math="0" shadow="0">\n      <root>\n'
                '        <mxCell id="0" />\n        <mxCell id="1" parent="0" />\n        '
                f'{body}\n      </root>\n    </mxGraphModel>\n  </diagram>\n</mxfile>\n')


def legend(sheet, title, note):
    sheet.text(title, TITLE, LEFT, sheet.y, 1600, 36)
    sheet.y += 44
    sheet.text(note, NOTE, LEFT, sheet.y, 1600, 40)
    sheet.y += 54
    x = LEFT
    for label, style in (("Raw material", STYLE["raw"]), ("Processed material", STYLE["processed"]),
                         ("Tool", STYLE["tool"]), ("Blueprint", STYLE["blueprint"]),
                         ("Product", STYLE["product"]), ("Kept, not used up", STYLE["kept"])):
        sheet.node(label, style, x, sheet.y)
        x += STEP
    sheet.y += H + 50


def block(recipe, kind_of):
    """(inputs, output) of one recipe: inputs are (label, style, edge label)."""
    family = recipe["familyId"]
    inputs = []
    for ingredient in recipe["ingredients"]:
        options = ingredient.get("alternatives") or [ingredient]
        first = options[0]
        label = "T1 " + " or ".join(o["familyId"] for o in options)
        qtys = {o["qty"] for o in options}
        qty = str(qtys.pop()) if len(qtys) == 1 else "/".join(str(o["qty"]) for o in options)
        if not first.get("consumed", True):
            inputs.append((label + ", kept", STYLE["kept"], ""))
            continue
        category = first["category"]
        style = STYLE["raw"] if category == "raw" else STYLE["processed"] if category == "processed" else STYLE["product"]
        inputs.append((label, style, qty))
    tool = recipe.get("tool")
    if tool:
        tools = [tool] if isinstance(tool, str) else tool
        tool_style = STYLE["tool"] if all(kind_of.get(t) == "tool" for t in tools) else STYLE["product"]
        inputs.append(("T1 " + " or ".join(tools), tool_style, ""))
    if recipe.get("blueprintFamilyId"):
        inputs.append(("Blueprint: " + display_name(family), STYLE["blueprint"], ""))
    kind = kind_of.get(family, "product")
    out_kind = {"raw_resource": "raw", "processed": "processed", "tool": "tool"}.get(kind, "product")
    return inputs, ("T1 " + family, OUTPUT_STYLE[out_kind])


def build():
    recipes = load("craft-recipes.json")
    kind_of = kinds()
    checks = load("skill-checks.json")
    rune_ids = [r["id"] for r in checks["runes"] + checks["generalRunes"] + checks["scratchedRunes"]]
    by_family = {r["familyId"]: r for r in recipes}

    main = Sheet()
    legend(main, "Crafting recipes",
           "Made from backend/data/craft-recipes.json by scripts/generate_crafting_diagram.py: don't edit by hand. "
           "T1 stands for every tier. Every ingredient, tool and blueprint is drawn once per recipe; the number on "
           "an edge is how many. The runes are in runes.drawio.xml.")
    others = [r for r in recipes if r["familyId"] not in rune_ids]

    def order(rs):
        return sorted(rs, key=lambda r: (str(r.get("tool")), r["familyId"]))

    materials = [r for r in others if kind_of.get(r["familyId"]) in ("processed", "raw_resource")]
    stations = [r for r in others if kind_of.get(r["familyId"]) == "tool"]
    main.section("1. Materials: raw into processed", [block(r, kind_of) for r in order(materials)])
    main.section("2. Stations", [block(r, kind_of) for r in order(stations)])
    placed = {r["familyId"] for r in materials + stations}
    for kind, heading in PRODUCT_GROUPS:
        group = [r for r in others if r["familyId"] not in placed and kind_of.get(r["familyId"]) == kind]
        placed |= {r["familyId"] for r in group}
        main.section(f"3. Products: {heading}", [block(r, kind_of) for r in order(group)])
    rest = [r for r in others if r["familyId"] not in placed]
    main.section("3. Products: other", [block(r, kind_of) for r in order(rest)])

    runes = Sheet()
    legend(runes, f"The runes: {len(checks['runes'])} great, {len(checks['generalRunes'])} general, "
                  f"{len(checks['scratchedRunes'])} scratched",
           "Made from backend/data/craft-recipes.json by scripts/generate_crafting_diagram.py: don't edit by hand. "
           "T1 stands for every tier: great and general runes have six, scratched ones three. Their parts are "
           "made as in recipes.drawio.xml.")
    for title, group in (("Great runes", checks["runes"]), ("General runes", checks["generalRunes"]),
                         ("Scratched runes", checks["scratchedRunes"])):
        runes.section(title, [block(by_family[r["id"]], kind_of) for r in group if r["id"] in by_family])
    return {"recipes.drawio.xml": main.xml("Recipes"), "runes.drawio.xml": runes.xml("Runes")}


def main():
    files = build()
    if "--check" in sys.argv:
        stale = [name for name, text in files.items() if (OUT / name).read_text() != text]
        if stale:
            sys.exit(f"Out of date: {', '.join(stale)} - run python scripts/generate_crafting_diagram.py")
        print("The crafting diagrams are up to date")
        return
    for name, text in files.items():
        (OUT / name).write_text(text)
    print("Wrote", ", ".join(f"docs/crafting/{n}" for n in files))


if __name__ == "__main__":
    main()
