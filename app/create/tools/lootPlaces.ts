// The places a story's <<loot>> can name, for Creator Tools' Handbook (Loot.tsx).
// A copy of backend/data/loot-tables.json (`groups`, `places`), so the page doesn't
// load the tables themselves; tests/test_loot.py compares the two.

export const LOOT_PLACES: { group: string; places: string[] }[] = [
  {
    group: "Wild",
    places: [
      "forest", "swamp", "mountains", "cave", "desert", "ice_waste", "river", "farmland",
    ],
  },
  {
    group: "Sea",
    places: [
      "shipwreck", "harbour", "smugglers_cove", "sunken_temple", "beach", "pirate_ship",
    ],
  },
  {
    group: "Town",
    places: [
      "market", "tavern", "kitchen", "noble_house", "workshop", "smithy", "library", "alchemists_cellar",
      "sewer", "thieves_den",
    ],
  },
  {
    group: "War",
    places: [
      "battlefield", "bandit_camp", "army_camp", "quartermasters_store", "watchtower", "prison",
    ],
  },
  {
    group: "The dead",
    places: [
      "graveyard", "crypt", "catacombs", "plague_village", "haunted_house", "necromancers_lair",
    ],
  },
  {
    group: "Magic and ruins",
    places: [
      "ruined_temple", "wizards_tower", "rune_circle", "fairy_glade", "old_mine", "star_crater",
      "clockwork_vault",
    ],
  },
];
