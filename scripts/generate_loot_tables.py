"""
Writes docs/balance/loot-tables.md, the readable form of the loot tables
(backend/data/loot-tables.json, ARCHITECTURE.md "Loot"): what each place and foe
gives, and what a find is worth.

Worth is counted in raw units: what a thing costs in raw materials down its whole
recipe chain, or what a hero gets out of it. The assumptions for that are the
constants below; they only compare the tables with each other and never touch the game.

Usage:  python scripts/generate_loot_tables.py           (writes the doc)
        python scripts/generate_loot_tables.py --check   (exit 1 if out of date)
"""

from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import item_condition, recycling  # noqa: E402
from backend.crafting import _RECIPES_BY_FAMILY  # noqa: E402
from scripts.generate_crafting_tables import family_name, raw_chain  # noqa: E402

DOC = ROOT / "docs" / "balance" / "loot-tables.md"
TABLES = json.loads((ROOT / "backend" / "data" / "loot-tables.json").read_text())
GRADES = ("common", "fine", "treasure")

# What a hero of middling skill gets out of a thing that is only salvaged.
SALVAGE_SHARE = 0.5
# What worn gear is worth of its raw cost: the salvage its condition leaves.
CONDITION_WORTH = {name: SALVAGE_SHARE * share / 100 for name, share in item_condition.SALVAGE_SHARE.items()}
# A blueprint can't be counted in raws; a fifth of one is set beside a worn suit piece.
CHIP_WORTH = 60
# A knowledge page is a quarter of a tome, which no raws can buy either: half a chip.
PAGE_WORTH = 30
# 100 coins melt into the ingot that takes 25 ore.
COIN_WORTH = 0.25
# Ten clockwork bits make one clockwork, which salvages into one ore.
BITS_WORTH = 0.1
# Containers stay shut now and then, and opening them can hurt.
OPENED_SHARE = 0.75


@lru_cache(maxsize=None)
def worn_worth(family_id: str, condition: str) -> float:
    """What a weapon, armour piece or cloak of this condition is worth: its salvage,
    without the wood burned in the making, which no salvage brings back."""
    recoverable = sum(b.total_units for b in recycling._accumulate_recovery(family_id, "processed", 1).values())
    return recoverable * CONDITION_WORTH[condition]


@lru_cache(maxsize=None)
def unit_worth(goods_id: str, family_id: str, level_id: str | None = None) -> float:
    """What one piece is worth in raw units, found at a level of a place or on a foe."""
    if goods_id == "raws":
        return 1
    if goods_id == "chips":
        return CHIP_WORTH
    if goods_id == "pages":
        return PAGE_WORTH
    if family_id == "coin_pouch":
        return sum(TABLES["containers"]["coinPouch"]) / 2 * COIN_WORTH
    if goods_id == "containers":
        return container_worth(family_id) * OPENED_SHARE
    if family_id not in _RECIPES_BY_FAMILY:
        return sum(recycling.SALVAGE_YIELDS[family_id].values()) * SALVAGE_SHARE
    goods = TABLES["goods"][goods_id]
    condition = goods.get("condition")
    if not condition or goods["grade"] == "common":
        return sum(raw_chain(family_id).values())  # used up, or a tool cheap enough that its use is the point
    if level_id and (goods.get("fromEnemies") or goods.get("salvageOnly")):
        condition = TABLES["levels"][level_id]["wear"]
    return sum(worn_worth(family_id, name) * percent for name, percent in condition.items()) / 100


def families(place: dict, goods_id: str) -> dict[str, list[int]]:
    """The families of a goods list that fit the place, with their amounts."""
    all_families = TABLES["goods"][goods_id]["families"]
    return {f: all_families[f] for f in place["only"].get(goods_id, all_families)}


def goods_worth(place: dict, goods_id: str, amount: float = 1, level_id: str | None = None) -> float:
    fitting = families(place, goods_id)
    return sum(max(1, sum(span) / 2 * amount) * unit_worth(goods_id, f, level_id) for f, span in fitting.items()) / len(fitting)


def grade_worth(place: dict, grade: str, amount: float = 1, level_id: str | None = None) -> float:
    """One thing of this grade, on average."""
    weights = place[grade]
    return sum(w * goods_worth(place, g, amount, level_id) for g, w in weights.items()) / sum(weights.values())


@lru_cache(maxsize=None)
def container_worth(kind: str) -> float:
    box = TABLES["containers"]
    things = sum(percent * box["things"][lock] for lock, percent in box["locks"].items()) / 100
    coins = sum(TABLES["coins"]["perPoint"]) / 2 * COIN_WORTH
    return things * (coins + sum(p * grade_worth(box["kinds"][kind], g) for g, p in box["grades"].items()) / 100)


def beside_found(place: dict, level_id: str, step: dict, what: str = "coins") -> float:
    """How many old coins (or clockwork bits, `what`) lie beside a find, on average."""
    per_point = sum(TABLES[what]["perPoint"]) / 2 * step["amount"] / 100
    return place.get(what, 0) / 100 * TABLES["levels"][level_id]["points"] * max(1, per_point)


def find_worth(place: dict, level_id: str, step: dict | None = None) -> float:
    """A whole find of this level, coins and clockwork bits included, on a step of the ladder."""
    step = step or TABLES["steps"][0]
    total = 0.0
    for i, grades in enumerate(TABLES["levels"][level_id]["gives"]):
        sure = level_id == "epic" and i == 0 and TABLES["epic"]["sure"] and step["treasure"] > 0
        treasure = grades.get("treasure", 0) * (1 if sure else step["treasure"] / 100)
        fine_before = grades.get("fine", 0) + grades.get("treasure", 0) - treasure
        fine = fine_before * step["fine"] / 100
        chances = {"treasure": treasure, "fine": fine, "common": 100 - treasure - fine}
        total += sum(p / 100 * grade_worth(place, g, step["amount"] / 100, level_id) for g, p in chances.items() if p)
    rare = TABLES["levels"][level_id]["rare"] / 100 * step["treasure"] / 100
    total += rare * (grade_worth(place, "rare", step["amount"] / 100, level_id) - total)
    return (total * (1 - step["nothing"] / 100) + beside_found(place, level_id, step) * COIN_WORTH
            + beside_found(place, level_id, step, "bits") * BITS_WORTH)


def average(values) -> float:
    values = list(values)
    return sum(values) / len(values)


def _names(goods_id: str, fitting: list[str]) -> str:
    if goods_id == "armour":  # three pieces of a material read as the material
        fitting = list(dict.fromkeys(f.rsplit("_", 2)[0] if f.endswith("_armor") else f for f in fitting))
    return ", ".join(family_name(f.removeprefix("chip_")).lower() for f in fitting)


def _cell(place: dict, grade: str) -> str:
    total = sum(place[grade].values())
    parts = []
    for goods_id, weight in sorted(place[grade].items(), key=lambda kv: -kv[1]):
        goods = TABLES["goods"][goods_id]
        names = f" ({_names(goods_id, place['only'][goods_id])})" if goods_id in place["only"] else ""
        parts.append(f"{goods['name']}{names} {round(100 * weight / total)}%")
    return "; ".join(parts)


def _beside(place: dict) -> str:
    """The chances of old coins and clockwork bits beside a find."""
    return f"coins {place['coins']}%" + (f", bits {place['bits']}%" if place.get("bits") else "")


def render() -> str:
    places, levels, steps = TABLES["places"], TABLES["levels"], TABLES["steps"]
    lines = [
        "# Loot tables",
        "",
        "Generated by `python scripts/generate_loot_tables.py` from `backend/data/loot-tables.json`: change the data, never this file. "
        "How loot works and why: `ARCHITECTURE.md` \"Loot\". **Drafted 2026-12-30; since 2026-12-31 `backend/loot.py` rolls the places in test runs (Play on server), real adventures come later.**",
        "",
        "Worth is in raw units, an average that only compares the tables (the assumptions stand in the script). "
        "For scale: an adventure uses up about 70 raw units (`raw-material-markets.md`).",
        "",
        "## Levels",
        "",
        f"The writer picks the level. A run has {TABLES['pointsPerRun']} loot points, and a find takes some of them; epic comes on top, in a success ending. "
        "Small finds bring the most raws for their points, big ones the better things. Killed monsters will drop loot of their own later (\"Foes\" below).",
        "",
        "| Level | Loot points | What is found | A rare find instead | Weapons, armour and clothes are | Old coins | Worth | Worth per point |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for level_id, level in levels.items():
        things = "; ".join(" or ".join(f"{g} {p}%" if p < 100 else g for g, p in thing.items()) for thing in level["gives"])
        wear = ", ".join(f"{name} {percent}%" for name, percent in level["wear"].items())
        worth = average(find_worth(p, level_id) for p in places.values())
        low, high = (n * level["points"] for n in TABLES["coins"]["perPoint"])
        lines.append(f"| {level_id} | {level['points']} | {things} | {level['rare']}% | {wear} | {low}-{high} | {worth:.0f} | {worth / level['points']:.1f} |")
    lines += ["", "## The ladder", "", "| Loot points so far | Step | Tier lower / same / higher | " + " | ".join(levels) + f" | A run of {TABLES['pointsPerRun']} points, without epic |",
              "|---|---|---|" + "---|" * (len(levels) + 1)]
    for i, step in enumerate(steps):
        span = f"{step['from']}-{steps[i + 1]['from'] - 1}" if i + 1 < len(steps) else f"{step['from']} and more"
        worths = {lv: average(find_worth(p, lv, step) for p in places.values()) for lv in levels}
        per_point = average(worths[lv] / levels[lv]["points"] for lv in ("low", "medium", "high"))
        tiers = " / ".join(f"{p}%" for p in step["tiers"])
        lines.append(f"| {span} | {step['name']} | {tiers} | " + " | ".join(f"{w:.0f}" for w in worths.values()) + f" | {per_point * TABLES['pointsPerRun']:.0f} |")
    bits = TABLES["bits"]["perPoint"]
    lines += ["", "Epic has a count of its own: the first epic of a story is untouched, the second picked over, and so on. "
              "A find is of the story's tier or one beside it, never further off; the worth counts raws of any tier the same.", "",
              "**Beside the find**, by one roll: old coins, or in a few places clockwork bits instead "
              f"({bits[0]}-{bits[1]} for each loot point; ten make one clockwork at the wrench), or nothing.", ""]
    for group in TABLES["groups"]:
        lines += [f"## {group['name']}", "", "| Name in the story | Common | Fine | Treasure | Rare find | Beside | Worth low / medium / high / epic |", "|---|---|---|---|---|---|---|"]
        for place_id, place in places.items():
            if place["group"] == group["id"]:
                worth = " / ".join(f"{find_worth(place, lv):.0f}" for lv in levels)
                lines.append(f"| `{place_id}` | {_cell(place, 'common')} | {_cell(place, 'fine')} | {_cell(place, 'treasure')} | {_cell(place, 'rare')} | {_beside(place)} | {worth} |")
        lines.append("")
    lines += ["## Foes", "", "Kinds of enemies, not single ones: the story calls its enemy what it likes, and the kind says what it carries. "
              "Weapons, armour, clothes and potions come from beaten enemies; a place holds one only as its rare find. "
              "These tables are rolled when a fight is won (not built yet), never by `<<loot>>`; how much a foe drops is settled with the fights.", ""]
    foes = {name: foe for name, foe in TABLES["foes"].items() if name != "_comment"}
    for group in TABLES["foeGroups"]:
        lines += [f"### {group['name']}", "", "| Kind | Such as | Common | Fine | Treasure | Coins | Worth of one thing, common / fine / treasure |", "|---|---|---|---|---|---|---|"]
        for foe_id, foe in foes.items():
            if foe["group"] == group["id"]:
                worth = " / ".join(f"{grade_worth(foe, g):.0f}" for g in GRADES)
                lines.append(f"| `{foe_id}` | {', '.join(foe['examples'])} | {_cell(foe, 'common')} | {_cell(foe, 'fine')} | {_cell(foe, 'treasure')} | {foe['coins']}% | {worth} |")
        lines.append("")
    box = TABLES["containers"]
    lines += ["## Containers", "", "Opening one isn't built yet. Each thing inside: "
              + ", ".join(f"{g} {p}%" for g, p in box["grades"].items())
              + f". A coin pouch holds {box['coinPouch'][0]} to {box['coinPouch'][1]} coins.", "",
              "| Lock | How often | Things inside |", "|---|---|---|"]
    lines += [f"| {lock} | {percent}% | {box['things'][lock]} |" for lock, percent in box["locks"].items()]
    lines += ["", "| Container | Common | Fine | Treasure | Worth |", "|---|---|---|---|---|"]
    lines += [f"| `{kind}` | {_cell(row, 'common')} | {_cell(row, 'fine')} | {_cell(row, 'treasure')} | {container_worth(kind):.0f} |"
              for kind, row in box["kinds"].items()]
    return "\n".join(lines) + "\n"


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        if not DOC.exists() or DOC.read_text() != text:
            print("docs/balance/loot-tables.md is out of date - run scripts/generate_loot_tables.py")
            return 1
        print("docs/balance/loot-tables.md is up to date")
        return 0
    DOC.write_text(text)
    print(f"wrote {DOC.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
