// After `next build`: compile every browser script in .next/static without
// running it. A file the browser can't parse fails as a whole (one bad escape
// broke the key login in every browser on 2026-11-30, while dev, which isn't
// minified, worked), so the build stops here instead of shipping it.

import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { Script } from "node:vm";

const root = join(process.cwd(), ".next", "static");

function* scripts(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) yield* scripts(path);
    else if (entry.name.endsWith(".js")) yield path;
  }
}

let checked = 0;
const broken = [];
for (const path of scripts(root)) {
  checked++;
  try {
    new Script(readFileSync(path, "utf8"), { filename: path });
  } catch (error) {
    broken.push(`${path}: ${error.message}`);
  }
}

if (checked === 0) {
  console.error(`check-chunks: no scripts found under ${root}`);
  process.exit(1);
}
if (broken.length) {
  console.error(`check-chunks: ${broken.length} of ${checked} browser scripts would not load:`);
  for (const line of broken) console.error(`  ${line}`);
  process.exit(1);
}
console.log(`check-chunks: all ${checked} browser scripts parse`);
