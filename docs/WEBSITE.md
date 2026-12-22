# The website: look, voice and pages

Decisions about how the website's pages look and speak, page by page. The rules every page follows are short and in `CLAUDE.md`; this is the detail behind them. The game screens after login (`app/main/welcome`) keep their own, earlier look (see "The game view").

## The look

- **Colours, corners and glow** come from the variables at the top of `app/globals.css`: the amber terminal look (`--c-bg`, `--c-text`, `--c-accent`, ..., each with an `-rgb` triple for tints written as `rgba(var(--c-accent-rgb), 0.3)` - not `color-mix`, which older iPhones lack), `--r-pill` / `--r-box` corners, `--glow` on headings, buttons and labels only. No new colours written directly in website CSS or inline styles. Colours with a meaning stay written in: death and busy statuses, genres, the Library's review states.
- **Headings** use `app/styles/headings.module.css` (`hero`, `pageTitle`, `section`, `sub` and modifiers), no page-local heading rules. One `<h1>` per page; where the header bar already names the page it is `visuallyHidden` (the Guide, the Library).
- **Fold-outs** (`<details>`) use `app/styles/fold.module.css` (`fold`, `summary`, `body`, `inner` for a fold inside a fold): the name left in capitals, ▾/▴ right, no brackets in the name. `fold.crimson` and `fold.ash` are its red and grey twins.
- **Reading boxes** (fold-outs, cards, contents lists, the roadmap) take `--bg-noble`: a fade from the surface brown into night blue (`--c-noble`, `#14224e`) and back. Its twins `--bg-ash` (grey) and `--bg-crimson` (red) have the same fade. Pictures beside a box get a light sepia so they don't look blue.
- **Good above, evil below:** nine pages take `--bg-sides` (`.sidesPage`, only these, not other pages sharing their CSS): night blue at the top, the page's own dark in the middle, deep blood red (`--c-blood-lo`) at the bottom, over the page's whole length - like the Legend's Honored, Grey, Feared. They are the Play page (`HomeClient`'s join view: the slideshow's box transparent, its darkening only over the picture, the sections' scrims off), the Guide, Origins (`/guide/origins`), Create, Creator Tools, the World page (`/create/world`, its Ancient Background ending in the red), the Library (`app/library/page.module.css` `.page`), Keep your heroes (`/guide/wallet`) and Developers (`/dev-section`, whose roadmap box fades from night blue through ash to crimson, its phases noble, ash, ash, crimson, decided 2026-12-17). On a computer it reaches up under `.pageContent`'s 2rem. Boxes take the colour of where they sit: noble high on the page, ash in the middle, crimson low.
- **Embers from below** (`app/main/embers/Embers.tsx`): quiet sparks rise in the lower half of the nine sides pages and under the soul slots after login (only while Souls is shown, never under the star map), densest at the bottom, gone by the middle (`FADE_TOP` 0.5); about 25 on a phone, 50 on a computer (`FEW` / `MANY`), a quarter deep red (`--c-ember-core-rgb`, `--c-ember-rgb`, `--c-blood-hi-rgb`). One screen-sized canvas fixed to the screen draws only the part of the lower half that is on screen (a canvas half a long page tall would cost tens of MB); each spark is one pre-drawn glow stamped with additive blending; nothing runs off screen, in a hidden tab or with reduced motion. To stay behind the content without making the page a layer of its own (its lightboxes must stay above the header), `<Embers />` is the page's first element and adds `embersHost`, whose top-level blocks get `position: relative` (`:where(.embersHost > *)` in `globals.css`). On a phone the boxes fill nearly the whole width, so few sparks show.
- **A large initial** may open a page's first paragraph: `initialParagraph` from `app/lib/initialFont.ts` on the `<p>` (CSS `::first-letter`, so the word stays whole for screen readers; IM Fell English, self-hosted in `app/fonts`; two lines tall on a phone, three from 900px). Used on the Guide, Origins, Create, the World page and Keep your heroes (the last 680px wide like the Guide, so three lines stand beside the initial). `bookFont` is only the font (`--font-initial`), for a line or a drawing in book type.
- **Gems** like the front page plaque's: glints in `app/styles/gem.module.css` and `app/main/GemGlints.tsx`, each gem with its own cycle; `--c-gem-1..4`, night blue to blood red.

## The voice

What players and writers read serves the goal, in a dark fantasy adventure voice wherever it doesn't hide what a rule means (decided 2026-12-13):

- **Give an experience:** the site is the first step onto the road, not a form to fill in.
- **Own your progress:** what a player earns is theirs: heroes, Legend, stars, badges, the stories they write.
- **Authors are dreamweavers:** they weave tales from threads, and players walk them.
- **Decisions are fatal:** what matters goes into the eternal ledger and follows a hero from story to story.

How to write it:

- **The picture first, the plain fact right after**, both short: "Every adventure has a way out. It may cost you something to reach it." Numbers, prices and limits stay exact (30 days, 80%, three runs); a picture never replaces them.
- **Speak to the player as you,** a wanderer on the road, in the present tense. Writers are storytellers and dreamweavers; their story is a tale.
- **Concrete things, not abstractions:** torchlight, a gate, a thread, the shelf, the ledger; not "user", "content", "feature", "process" or "item management".
- **The platform's actions are deeds:** Break the thread, Hold to unmake, cast into flames, taken from the shelf, written into the ledger, Keep your heroes.
- **Costs are said plainly,** never softened or hidden in the picture: "Decisions are fatal, and no one always chooses right."
- **Wry, dark humour** where a player waits (the loading lines: "The corridor knows what it did."), never in rules, money, death or the eternal ledger.
- **One picture per sentence,** and less of it the more a text explains: buttons are short verbs, the story check's messages and the legal pages (`/gtc`) stay plain, the guides keep the picture to the opening line of each part.
- **Badges and achievements** get names from the world, with the plain deed on the info under them: "Initiate of the Loom" (a quest set finished), "First Thread on the Shelf" (a first tale live), "Marked by the Sky" (a first star).

Our words, plain on the left:

| Plain | In the Wudlands |
|---|---|
| player | wanderer, you |
| author | storyteller, dreamweaver |
| story | tale, story (both fine) |
| tutorial | quest |
| published / approved | on the shelf, in the Library |
| removed | taken from the shelf |
| leave and report a problem | Break the thread |
| blockchain record | the eternal ledger |
| trial login, wallet | your key, Keep your heroes (a wallet stays a wallet) |
| reputation | Legend: honored or feared |
| achievement | badge, a mark on your soul |
| waiting time after submitting | Days of Grace |

## Pages

### The Guide

The first cards noble, cards 4-6 ash (`Topic tone="ash"`), Rules of the road, its fold-outs (`fold.crimson`) and the two calls crimson. Between the cards and the rules the living map of names (`fame.jpg`, see "Living pictures").

### Origins (`/guide/origins`)

The three panels noble; "What a hero is made of" (two in a row from 900px, `.heroFolds`) crimson, low on the page in the red. Below it "Your Legend" (`#legend`, the players' side of Create's Honored or feared): Honored and Feared in one crimson card styled like the Guide's Know the road (on a phone each picture across the card with its words below; from 700px the tower above the pit on the left and each side's words beside its picture, `.sidesCard`), then "The ten pairs" and "How far your name carries" as crimson fold-outs (texts from `app/lib/legend.ts` `LEGEND_STATS` / `LEGEND_LEVELS`, shared with Creator Tools and the quests).

### Create (`app/create/page.tsx`)

Layout at the end of `app/create/page.module.css`, shared with Tools and the help card. Phone first, in reading order; from 900px 1080px wide, 1280px from 1200px, like the Guide.

1. **The welcome**, alone and centred under the motto, with the initial. From 900px three full lines beside it (`text-wrap: pretty`; a longer text gives a short fourth line). On phones plain full lines, "Welcome, storyteller." on its own line (`.phoneBreak`) and "will&nbsp;remember." joined, so no word stands alone (balance and Chrome's pretty left a gap on the right at 340px).
2. **One card** like the Guide's first: the artists' picture (`share-writers-80percent.jpg`) left from 900px, "80% is yours" (`h.opening`) and `[ Tutorial ]` / `[ Creator Tools ]` in the Guide's bracket style (`.bracketCta`) right of it, side by side from 560px (at 900-1023px the picture takes a third of the card so they still fit) - the page's way in on the first screen.
3. **Two rows of three cards** (picture on top, words under it, `--bg-noble`): three in a row from 1100px; at 900-1099px the first across the top (picture left) or the middle one across under the other two. Go deeper (`tavern.jpg`), Remember (`wikings.jpg`), No way back (`ship.jpg`); then "Honored or feared" (`#honored-or-feared`): the tower (`honored-lvl.jpg`), the choice (`createstory.jpg`, the white lady and the black wizard, cropped square from 1100px; "Say which side you favour") and the pit (`feared-lvl.jpg`). The tower card stays noble, the choice ash, the pit crimson. Honored is the bright side of every Legend pair, Feared the dark side, both listed in full, each pair at the same depth: Fame at the top of the tower, Infamy at the bottom of the pit, Wildkin and Despoiler at ground level. Writers say in the description which side a story favours.
4. **The dungeon map** (at most 1000px), then the world cards without pictures (four in a row from 1100px, crimson) and the help card (crimson).

**The dungeon map** (`app/create/dungeon.ts` draws it, `DungeonMap.tsx` shows it): rooms are genres (`GENRES`), corridors the ways from story to story, each with the line shown while the hero walks it (`PASSAGES`, one secret door). The drawing is seeded, so it is the same for everyone - 5 x 4 rooms, 4 x 5 up to 640px - and only the ink changes per visit (`INKS`): old paper, night blue or blood red (`--c-paper...`, `--c-ink...`, `--c-noble-hi`/`-lo`, `--c-crimson`/`-hi`, `--c-blood-lo` in `globals.css`). Two SVG layers, so walking never repaints the drawing. A new line must fit one row on a 320px phone: the caption never wraps, so the page below never moves.

### Creator Tools

"Skills and gear" (after Image sets, `SkillsAndGear.tsx`, opened by `?section=skills` or `#skills-and-gear`): how a check's chance is made, then a small calculator (buttons for the story's tier, the best item and the hero; a table adds up the four levels step by step, marks a chance the 5%/95% cut and a failure that can kill), then every skill in a fold per group, its title naming the group's skills (a table from 750px, a card per skill on a phone), and the items that help, a fold per kind (the Handbook's kinds, `storyItems.ts`), each with the skills it helps. The last two fold-outs (Your Legend, Echoes of the Past, below the second engine picture) crimson. The Handbook, the six reference levels, sits at the end (`app/create/tools/Handbook.tsx`, styles `handbook.module.css`); a `#section` in the address opens its fold, and old `/create/tutorial#legend`-style links are forwarded there (`handbookAnchors.ts`). On a phone (below 750px) the page and its folds keep 8px at the sides (`.toolsPage` in `handbook.module.css`). It gets reworked with the page once every quest exists.

### The World page (`/create/world`)

Each "On this page" entry starts with a gem. From 900px (1080px wide, 1280px from 1200px) pairs stand side by side, each the other way round (`.pair`; `.pairFlip` puts the second part, in phone order, on the left): contents | opening words, then "Where it comes from" as the Guide's Know the road card (words | the four Wud Legends, `.originCard`), map | Minne words, Minne words | the lady. The 20 chapters are boxes two in a row: rows 1-3 noble, 4-7 ash, 8-10 crimson (`chapterTone`). A phone keeps one column.

### Living pictures

`app/main/picture/LivingPicture.tsx`, on the World page's Minne map and the Guide's map of names. Nothing runs off screen, in a hidden tab or with reduced motion (`seen.ts`); only transform and opacity change.

- **Sparks** (`PathSparks.tsx`), gold or dark red at random, travel the painted arrows one after another.
- **Glows** (`PictureGlows.tsx`): now and then one place lights up from within (colour-dodge in the place's own colour, sampled from the picture; the glow layer must not become a stacking context or the blend goes blind) - 11 on the Minne map (`app/create/world/affectionLights.ts`), 14 on the Guide's (`app/guide/fameLights.ts`). The flares flicker together, a new flicker each time: the magic in the girl's hand as fire, Vorlis's two hands as arcane violet (`--c-arcane`, `-lo`).
- **The arrows** are traced from each picture by `scripts/trace_picture_paths.py affection|fame` into `affectionPaths.ts` / `app/guide/famePaths.ts` (never edit by hand): after changing a picture, move the script's points and rerun it with `--check out.png` to see every path on its line. The places in the lights files are moved by hand.

### The Library (`app/library/page.tsx`, `/library`)

All four sections (Coming soon, On the shelf, Days of Grace, Before the Reviewers) are one mosaic of covers (`CoverMosaic.tsx`): a tap flies the cover to the middle and turns it to its details (`CardBack`); a tap on the card, anywhere outside it (2026-12-20) or Escape closes it, a tap on another cover opens that one instead; one card is open per page (`OpenCoverProvider`); buttons and links on a back don't close it (`data-keep-open`), `useHoldCard` keeps it while something on it waits for an answer. Coming soon draws three of its covers (`coming-soon.json`) at random per visit.

A writer's story is `StoryCover.tsx`: the picture its StoryInit names, the short wallet in the lower middle, the days-of-grace countdown in green in the top middle ("In review" after them), "Quest" across a practice story. No title on a picture: writers paint it on. Without a picture, a drawn 600 x 900 cover with the title and "[placeholder]", its muted colour (`--c-cloth-1` to `-8`) picked by the story's id. The notes are all 0.95rem, line height 1.7: the Guide's card text. The Story Tags box (`/library#story-tags`, `GenreList.tsx`) and its group fold-outs are ash wherever they sit: a genre is neither good nor evil. Reviewers' buttons and what they do: `docs/DEVELOPERS.md` "A story's way: editor, submit, review, live".

### Keep your heroes (`/guide/wallet`)

The device box noble, Moving your key crimson (`.textCard`, `.toneCrimson`; its tabs outlined like `.cta`, the open one lit).

### The quest page

`app/create/tutorial/TutorialWorkspace.tsx`; how quests work in `docs/QUESTS.md`. A button or menu item to press is written `btn("Skip")` (its name in a small glowing frame, `.btn` in `page.module.css`), a menu path `<span className={styles.menu}>{btn("Build")} › {btn("Test")}</span>`; scene names bold, Twine code in `code(...)`. Finish, Back and Next are outlined like Keep your heroes' buttons (`.stepButton`, Finish lit).

### The tale page (`app/tale/`, `/tale/test/{owner}/{storyId}`)

Built for test runs (2026-12-19); players get the same page with the control layer (ARCHITECTURE.md "The tale page"). Only the scene, full screen in its sealed frame, over the header (`TaleClient` sets `html[data-view="tale"]`: the page doesn't scroll, the frame does). The scene wears the story's look, not the website's: SugarCube's own, as in the editor's Play, with #111 behind a story that clears its background. Over it, in the website's colours: the triangle in the lower-left corner (a 44 px target; the frame keeps 76 px of room under the scene), the band under the scene with the waiting lines or what the last click came to (at the top once the run has ended), the menu as a sheet the whole height of the screen at the left (2026-12-20), and at the end a bar with how it ended that opens to the summary, whose one button is End (2026-12-20): the run is deleted and the Library opens, where Play on server starts a new one. Run away, Break the thread and Restart (in the menu of a run whose story was resubmitted) need a one-second hold (`HoldButton.tsx`, the fill grows by transform). The menu (2026-12-19) has a silver vine in each corner (`public/images/play`, 250 px): its frame never scrolls, only its body, inset by 0.37 of a vine's size at the top and bottom (the leaf clusters reach 0.308 into a corner) and 0.26 at the sides (the stems reach 0.204 left, 0.252 right), so no text ever runs under one; measure again when a picture changes. Its words are silver (`--c-silver`, `-hi`, `-lo` in `globals.css`) and its buttons night-blue plaques in silver frames with one word each, the plaque font and the gate plaque's frame: Gear, Remove and Add in the body, and the rest on one band at the bottom, like a compass's (`MenuDial.tsx`, 2026-12-20): Break | Flee | Close | Pause, with only the word in the plaque window in the middle acting and three quarters of each neighbouring button showing at the sides, dim. A tap on a neighbour brings it into the window without pressing it, and so does a swipe, one word per swipe; a mouse drag and the arrow keys too; the band slides by transform, and not at all with reduced motion. It opens with Close in the window. The title row and the band don't scroll, only the body between them, its scroll bar barely there (thin, a faint silver thumb, no track) and along the frame's right edge, the body's right padding keeping the words where they were; above the band, centred, one line: "Hold 2 seconds to Flee or Break free." - the two make the footer, which starts with a fine line (2026-12-21) (2026-12-20: it says 2, the hold takes 1, so a finger held for the time it reads is sure to get there) Flee and Break are held, and blood fills the window while they are; a finger that starts to swipe lets go of the hold. Who leads is a tick box before each name (a radio group), under the heads Lead, Name and a backpack. Under the scene's name a field to jump to a scene (2026-12-20): the scenes that match are listed under it while typing, plain lines to tap, and its Jump plaque stands in the Gear column; a refused jump shows its reason by the field, and the menu stays open. Under it two fields to set a story variable, its name and its value (a number, true or false, or "text"), with Set in the Gear column, and under them the story's variables in the site's fold-out, in silver ("Variables · n"): the latest changed first with a line at the left, the tester's own bold until the story changes them, each row a tap that fills the two fields. Under the title the story's details, with the Library's own marks (`app/library/StoryMarks.tsx`). Its parts are the site's fold-outs in silver (2026-12-21), all folded at first and each staying as the tester left it while the page is open: Story (those details), then the scene's name unfolded, Jump to, Change stats (the variable fields and the list of variables) and Characters (the party). Behind a login and kept out of search results (`robots: noindex`); a key login there stays on the page.

## The game view

`HomeClient` sets `html[data-view="game"]` while the game is open, and `globals.css` puts the earlier values back under it, so the header, the key popup and `app/page.module.css` (shared by the Play page and the soul slot screen) look as before in the game. A website-only change to a shared component goes under `:global(:root:not([data-view="game"]))`. After login the game view (soul slots, star map) takes `--bg-sides` on `.pageContent` itself (full width; `.welcomeScreen` transparent), its middle the game's own dark. The star map's look and sound: `ARCHITECTURE.md` "The sky of souls".

## New public pages

Set metadata with `pageMetadata()` from `app/lib/seo.ts` (client pages through a folder `layout.tsx`) and add the path to `PUBLIC_PAGES` there, which feeds `app/sitemap.ts`. `app/robots.ts` allows all crawlers, AI bots included, except `/api/` and `/twine/`.
