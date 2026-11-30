// The dungeon map on the Create page (DungeonMap.tsx): its rooms, its passages and
// the drawing worked out from them. Twenty rooms in five columns and four rows; on a
// phone columns and rows change places, so every passage stays between neighbours.

// ── What is in it ───────────────────────────────────────────────────────────

// The genres in their places, row by row: a gamebook's number, then the name in lines.
const GENRES = {
  travel: [1, "Travel"],
  exploration: [37, "Exploration"],
  ruins: [212, "Ancient", "ruins"],
  history: [88, "Uncovering", "old history"],
  kingdoms: [340, "Fallen", "kingdoms"],

  quests: [15, "Quests"],
  creatures: [154, "Legendary", "creatures"],
  mythology: [271, "Greek", "mythology"],
  artefacts: [112, "Cursed", "artefacts"],
  betrayal: [299, "Betrayal", "& intrigue"],

  combat: [62, "Combat"],
  dragons: [400, "Dragons"],
  lycanthropy: [183, "Lycanthropy"],
  magic: [66, "Forbidden", "magic"],
  cults: [245, "Secret", "cults"],

  revolutions: [128, "Revolutions", "& uprisings"],
  plague: [201, "Plague", "& disease"],
  vampires: [333, "Vampires"],
  ghosts: [13, "Ghosts &", "hauntings"],
  necromancy: [99, "Necromancy"],
} satisfies Record<string, [number, ...string[]]>;

export type GenreId = keyof typeof GENRES;
const IDS = Object.keys(GENRES) as GenreId[];
export const START: GenreId = "travel";
export const GENRE_NAMES = IDS.map((id) => GENRES[id].slice(1).join(" "));

// The passages, each with the line shown while the hero walks it: what one story
// leaves for the next. It has to read well in both directions.
const PASSAGES: [GenreId, GenreId, string, "secret"?][] = [
  ["travel", "exploration", "The road ends. The map doesn't."],
  ["exploration", "ruins", "Something older lies under the ivy."],
  ["ruins", "history", "The walls can be read."],
  ["history", "kingdoms", "Who wore the crown last?"],
  ["travel", "quests", "A stranger asks a favour."],
  ["exploration", "creatures", "The tracks are too large."],
  ["ruins", "mythology", "A temple without a roof."],
  ["history", "artefacts", "Found in the wrong tomb."],
  ["kingdoms", "betrayal", "It fell from the inside."],
  ["quests", "creatures", "The prize has teeth."],
  ["artefacts", "betrayal", "Somebody wanted you to find it.", "secret"],
  ["quests", "combat", "Someone stands in the way."],
  ["creatures", "dragons", "The largest of them sleeps on gold."],
  ["mythology", "lycanthropy", "The first wolf was a king."],
  ["artefacts", "magic", "A curse looks for its cure."],
  ["betrayal", "cults", "The chancellor owns a second robe."],
  ["combat", "dragons", "Bring more than a sword."],
  ["lycanthropy", "magic", "There is a cure. It has a price."],
  ["magic", "cults", "They meet when the moon is gone."],
  ["combat", "revolutions", "The soldiers change sides."],
  ["lycanthropy", "vampires", "Old blood keeps old feuds."],
  ["cults", "necromancy", "The altar needs a body."],
  ["revolutions", "plague", "Sick cities rise first."],
  ["plague", "vampires", "Not every pale face is ill."],
  ["vampires", "ghosts", "Same castle, other guests."],
  ["ghosts", "necromancy", "You called. They came."],
];

// ── How it is drawn ─────────────────────────────────────────────────────────

// Each room in its field: shift across and down, width, height (shares of the field),
// and its shape.
type Shape = "square" | "eight" | "round" | "cave";
const ROOMS: Record<GenreId, [number, number, number, number, Shape]> = {
  travel: [-0.04, 0.04, 0.66, 0.52, "square"],
  exploration: [0.02, -0.06, 0.78, 0.5, "cave"],
  ruins: [0, 0.05, 0.8, 0.62, "square"],
  history: [0.03, -0.05, 0.8, 0.5, "square"],
  kingdoms: [0, 0.04, 0.8, 0.64, "eight"],
  quests: [-0.02, -0.04, 0.66, 0.5, "square"],
  creatures: [0.02, 0.05, 0.84, 0.64, "cave"],
  mythology: [-0.03, -0.02, 0.78, 0.62, "round"],
  artefacts: [0.03, 0.04, 0.72, 0.54, "square"],
  betrayal: [0.02, -0.03, 0.76, 0.54, "square"],
  combat: [-0.03, 0.05, 0.7, 0.62, "eight"],
  dragons: [0.02, -0.02, 0.84, 0.66, "cave"],
  lycanthropy: [-0.02, 0.04, 0.8, 0.56, "cave"],
  magic: [0.02, -0.05, 0.74, 0.6, "round"],
  cults: [0, 0.03, 0.72, 0.62, "eight"],
  revolutions: [0, -0.04, 0.82, 0.54, "square"],
  plague: [0.02, 0.02, 0.76, 0.54, "square"],
  vampires: [-0.03, -0.03, 0.72, 0.58, "square"],
  ghosts: [0.02, 0.02, 0.78, 0.52, "square"],
  necromancy: [-0.01, -0.04, 0.8, 0.6, "square"],
};

// Small things on the floor, as map makers draw them (lines in a field of 16 around 0,0).
const THINGS: Partial<Record<GenreId, string>> = {
  quests: "M-5 -5a3.6 3.6 0 1 0 .1 0M-1.5 -1.5H9M6 -1.5V2M9 -1.5V2", // a key
  kingdoms: "M-8 6V-5L-4 0L0 -7L4 0L8 -5V6Z", // a crown
  creatures:
    "M-6 4a4 3 0 1 0 8 0a4 3 0 1 0 -8 0M-8 -2a1.6 2 0 1 0 3 0a1.6 2 0 1 0 -3 0M-3.5 -5a1.6 2 0 1 0 3 0a1.6 2 0 1 0 -3 0M1 -2a1.6 2 0 1 0 3 0a1.6 2 0 1 0 -3 0", // a paw print
  betrayal: "M-2 -8H2V3L0 9L-2 3ZM-5 -8H5", // a dagger
  combat: "M-7 -7L7 7M7 -7L-7 7M-8 4L-4 8M8 4L4 8", // crossed swords
  dragons:
    "M-9 5a2.4 2.4 0 1 0 .1 0M-4 6a2.4 2.4 0 1 0 .1 0M1 5a2.4 2.4 0 1 0 .1 0M6 6a2.4 2.4 0 1 0 .1 0M-6 1a2.4 2.4 0 1 0 .1 0M-1 1a2.4 2.4 0 1 0 .1 0M4 1a2.4 2.4 0 1 0 .1 0M-3 -4a2.4 2.4 0 1 0 .1 0M2 -4a2.4 2.4 0 1 0 .1 0", // a heap of coins
  lycanthropy: "M-7 -6C-5 0 -5 3 -7 8M-1 -7C1 -1 1 3 -1 9M5 -6C7 0 7 3 5 8", // claw marks
  magic: "M-8 -5C-5 -7 -2 -6 0 -4C2 -6 5 -7 8 -5V6C5 4 2 5 0 7C-2 5 -5 4 -8 6ZM0 -4V7", // an open book
  cults: "M0 -8a8 8 0 1 0 .1 0M0 -7L4.2 5.6L-6.7 -2.2H6.7L-4.2 5.6Z", // a star in a ring
  plague: "M-7 -7L7 7M7 -7L-7 7", // the cross on the door
  vampires: "M-9 -8h6l2 5l-2 11h-6l-2 -11ZM3 -8h6l2 5l-2 11h-6l-2 -11Z", // two coffins
  necromancy: "M-6 -1a6 6 0 1 1 12 0v3h-2v4h-8v-4h-2ZM-3 -1v1M3 -1v1M-1 6v-2M1 6v-2", // a skull
};

export type Point = [number, number];

export interface Room {
  id: GenreId;
  number: number;
  lines: string[];
  x: number;
  y: number;
  column: number;
  row: number;
  outline: string;
  thing: { d: string; x: number; y: number } | null;
}

export interface Passage {
  a: GenreId;
  b: GenreId;
  line: string;
  /** The hero's way from the one spot to the other. */
  walk: string;
  walkBack: string;
}

export interface Dungeon {
  narrow: boolean;
  width: number;
  height: number;
  corridor: number;
  wall: number;
  square: number;
  rooms: Room[];
  passages: Passage[];
  start: Point;
  hatch: string;
  floors: string;
  corridors: string;
  secret: string;
  /** Where the S of the secret door stands, at both its ends. */
  secretDoors: Point[];
  pillars: Point[];
  stairs: string;
}

const round = (v: number) => Math.round(v * 10) / 10;
const path = (points: Point[], closed = false) =>
  "M" + points.map(([x, y]) => `${round(x)} ${round(y)}`).join("L") + (closed ? "Z" : "");

/** The whole drawing. The same every time: its chance is seeded. */
export function drawDungeon(narrow: boolean): Dungeon {
  let seed = 23;
  const chance = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const sway = (by: number) => (chance() - 0.5) * 2 * by;

  const columns = narrow ? 4 : 5;
  const rows = narrow ? 5 : 4;
  const width = narrow ? 360 : 800;
  const side = narrow ? 8 : 24;
  const head = narrow ? 52 : 62;
  const fieldW = (width - 2 * side) / columns;
  const fieldH = narrow ? 106 : 128;
  const height = head + rows * fieldH + (narrow ? 10 : 16);
  const corridor = narrow ? 10 : 14;
  const wall = narrow ? 1.7 : 2.5;

  // A line as a steady hand draws it: a point every few pixels, a little off.
  const byHand = (points: Point[], closed: boolean, off = narrow ? 0.45 : 0.7): Point[] => {
    const out: Point[] = [];
    const ends = closed ? points.length : points.length - 1;
    for (let i = 0; i < ends; i++) {
      const [ax, ay] = points[i];
      const [bx, by] = points[(i + 1) % points.length];
      const length = Math.hypot(bx - ax, by - ay);
      const steps = Math.max(1, Math.round(length / 9));
      for (let s = 0; s < steps; s++) {
        out.push([ax + ((bx - ax) * s) / steps + sway(off), ay + ((by - ay) * s) / steps + sway(off)]);
      }
    }
    if (!closed) out.push(points[points.length - 1]);
    return out;
  };

  // ── Rooms ──
  const outlines = {} as Record<GenreId, Point[]>;
  const spots = {} as Record<GenreId, Point>;
  const sizes = {} as Record<GenreId, Point>;
  const rooms: Room[] = IDS.map((id, i) => {
    const [dx, dy, shareW, shareH, shape] = ROOMS[id];
    const column = narrow ? Math.floor(i / 5) : i % 5;
    const row = narrow ? i % 5 : Math.floor(i / 5);
    const x = side + (column + 0.5) * fieldW + dx * fieldW * (narrow ? 0.3 : 1);
    const y = head + (row + 0.5) * fieldH + dy * fieldH;
    const w = (narrow ? Math.max(0.89, shareW) : shareW) * fieldW;
    const h = shareH * fieldH;

    let corners: Point[];
    if (shape === "square") {
      corners = [[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]];
    } else if (shape === "eight") {
      const cut = Math.min(w, h) * 0.26;
      corners = [
        [-w / 2 + cut, -h / 2], [w / 2 - cut, -h / 2], [w / 2, -h / 2 + cut], [w / 2, h / 2 - cut],
        [w / 2 - cut, h / 2], [-w / 2 + cut, h / 2], [-w / 2, h / 2 - cut], [-w / 2, -h / 2 + cut],
      ];
    } else {
      // Fuller than an ellipse, so the name fits; a cave is rougher.
      const cave = shape === "cave";
      const count = cave ? 22 : 36;
      const full = (v: number) => Math.sign(v) * Math.abs(v) ** (cave ? 0.7 : 0.82);
      corners = Array.from({ length: count }, (_, n): Point => {
        const turn = (n / count) * 2 * Math.PI;
        const out = cave ? 1 + sway(0.07) : 1;
        return [full(Math.cos(turn)) * (w / 2) * out, full(Math.sin(turn)) * (h / 2) * out];
      });
    }
    const placed = corners.map(([cx, cy]): Point => [x + cx, y + cy]);
    outlines[id] = shape === "cave" ? placed : byHand(placed, true);
    sizes[id] = [w, h];
    // The hero stands beside the name; a thing lies on the other side.
    const square = shape === "square";
    spots[id] = [x + w * (square ? 0.37 : 0.29), y + h * (square ? 0.35 : 0.31)];
    const [number, ...lines] = GENRES[id] as [number, ...string[]];
    const thing = THINGS[id];
    return {
      id, number, lines, x, y, column, row,
      outline: path(outlines[id], true),
      // On a phone only where the name leaves room.
      thing: thing && (!narrow || lines.length === 1)
        ? { d: thing, x: round(x - w * (square ? 0.36 : 0.29)), y: round(y + h * (square ? 0.29 : 0.27)) }
        : null,
    };
  });
  const byId = Object.fromEntries(rooms.map((r) => [r.id, r])) as Record<GenreId, Room>;

  // ── Passages: straight from middle to middle, with one step where those don't meet ──
  const ways = PASSAGES.map(([a, b]) => {
    const p = byId[a];
    const q = byId[b];
    const level = p.row === q.row;
    const mx = (p.x + q.x) / 2;
    const my = (p.y + q.y) / 2;
    const way: Point[] = level
      ? [[p.x, p.y], [mx, p.y], [mx, q.y], [q.x, q.y]]
      : [[p.x, p.y], [p.x, my], [q.x, my], [q.x, q.y]];
    return { level, way };
  });
  const passages: Passage[] = PASSAGES.map(([a, b, line], i) => {
    const { level, way } = ways[i];
    const s = spots[a];
    const t = spots[b];
    const walk = byHand(
      level
        ? [s, [s[0], way[0][1]], way[1], way[2], [t[0], way[3][1]], t]
        : [s, [way[0][0], s[1]], way[1], way[2], [way[3][0], t[1]], t],
      false,
      0.5,
    );
    return { a, b, line, walk: path(walk), walkBack: path([...walk].reverse()) };
  });

  // ── Rock: short strokes in threes all along the walls ──
  let hatch = "";
  const tuft = (x: number, y: number) => {
    const turn = chance() * Math.PI;
    const cos = Math.cos(turn);
    const sin = Math.sin(turn);
    const gap = narrow ? 2.3 : 3;
    for (let i = -1; i < 2; i++) {
      const half = (narrow ? 4 : 5.6) * (0.8 + chance() * 0.4);
      const px = x - sin * gap * i;
      const py = y + cos * gap * i;
      hatch += `M${round(px - cos * half)} ${round(py - sin * half)}L${round(px + cos * half)} ${round(py + sin * half)}`;
    }
  };
  const along = ([ax, ay]: Point, [bx, by]: Point, out: number) => {
    const length = Math.hypot(bx - ax, by - ay);
    if (length < 1) return;
    for (let d = 0; d < length; d += narrow ? 6.5 : 8) {
      const far = out + 2 + chance() * (narrow ? 6 : 10);
      tuft(ax + ((bx - ax) * d) / length + ((by - ay) / length) * far, ay + ((by - ay) * d) / length - ((bx - ax) / length) * far);
    }
  };
  IDS.forEach((id) => {
    // Every other point of a hand-drawn line is enough to follow it.
    const points = outlines[id].filter((_, i) => ROOMS[id][4] === "cave" || i % 2 === 0);
    points.forEach((p, i) => along(p, points[(i + 1) % points.length], 0));
  });
  ways.forEach(({ way }, i) => {
    if (PASSAGES[i][3]) return;
    for (let k = 0; k < 3; k++) {
      along(way[k], way[k + 1], corridor / 2);
      along(way[k + 1], way[k], corridor / 2);
    }
  });

  // ── The secret passage, the stairs at the entrance, the pillars ──
  const secretAt = PASSAGES.findIndex((p) => p[3]);
  const secretDoors = [PASSAGES[secretAt][0], PASSAGES[secretAt][1]].map((id, end): Point => {
    const to = end ? -1 : 1;
    const { x, y } = byId[id];
    return ways[secretAt].level ? [x + (to * sizes[id][0]) / 2, y] : [x, y + (to * sizes[id][1]) / 2];
  });
  const pillars = (["ruins", "mythology"] as const).flatMap((id) => {
    const acrossBy = fieldW * (id === "ruins" ? 0.33 : narrow ? 0.3 : 0.24);
    const downBy = fieldH * (id === "ruins" ? 0.22 : 0.2);
    return [[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([a, b]): Point => [round(byId[id].x + a * acrossBy), round(byId[id].y + b * downBy)]);
  });
  const stairs = Array.from({ length: 6 }, (_, i) =>
    `M${round(byId[START].x - fieldW * 0.3 + i * (narrow ? 4 : 5))} ${round(byId[START].y + fieldH * 0.19 - i * 1.2)}v${narrow ? 7 : round(11 - i * 0.6)}`,
  ).join("");

  return {
    narrow, width, height, corridor, wall, square: narrow ? 8 : 10, rooms, passages,
    start: spots[START],
    hatch,
    floors: rooms.map((r) => r.outline).join(""),
    corridors: ways.filter((_, i) => !PASSAGES[i][3]).map(({ way }) => path(byHand(way, false))).join(""),
    secret: path(ways[secretAt].way),
    secretDoors, pillars, stairs,
  };
}

/** Whom each room leads to, and by which passage. */
export function neighbours(passages: Passage[]): Record<GenreId, { to: GenreId; by: number }[]> {
  const near = Object.fromEntries(IDS.map((id) => [id, []])) as unknown as Record<GenreId, { to: GenreId; by: number }[]>;
  passages.forEach(({ a, b }, by) => {
    near[a].push({ to: b, by });
    near[b].push({ to: a, by });
  });
  return near;
}

/** The shortest way from one room to another, without the room it starts in. */
export function shortestWay(near: ReturnType<typeof neighbours>, from: GenreId, to: GenreId): GenreId[] {
  const cameFrom = new Map<GenreId, GenreId | null>([[from, null]]);
  const queue = [from];
  for (let at = queue.shift(); at && at !== to; at = queue.shift()) {
    for (const next of near[at]) {
      if (!cameFrom.has(next.to)) {
        cameFrom.set(next.to, at);
        queue.push(next.to);
      }
    }
  }
  const way: GenreId[] = [];
  for (let at: GenreId | null | undefined = to; at && at !== from; at = cameFrom.get(at)) way.unshift(at);
  return way;
}
