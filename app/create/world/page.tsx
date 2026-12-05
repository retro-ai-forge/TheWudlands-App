import type { Metadata } from "next";
import { pageMetadata } from "../../lib/seo";
import Image from "next/image";
import Link from "next/link";
import { PageVersionTag } from "../../main/PageVersionTag";
import { GemGlints } from "../../main/GemGlints";
import PathSparks from "./PathSparks";
import { AFFECTION_PATHS, AFFECTION_SIZE } from "./affectionPaths";
import PictureGlows from "./PictureGlows";
import { AFFECTION_DOORS, AFFECTION_FIRE } from "./affectionLights";
import styles from "./page.module.css";
import h from "@/app/styles/headings.module.css";

export const metadata: Metadata = pageMetadata({
  title: "The World",
  description: "The world behind the stories of the Wudlands: the Wud Legends, the books it grew from, the art of Minne, and the ancient history that still shapes every road.",
  path: "/create/world",
});

const SECTIONS = [
  {
    title: "1. The First Rising of the World",
    text: "Before road or crown, before river or name, it was Za-Ruth the Chain-Lord, a titan of iron will, who hauled the world from the abyss. His chains dragged up continents and ripped wounds in the heavens, and from those sky-holes spilled both poison and blessing from the dark beyond. Beneath the world-chains, the Slumbering Thing waited in half-dream—vast, ancient, and neither truly male nor female—its true name lost before memory began. When the land at last took shape, the Elder came to gather star-metal that had fallen from the torn firmament, and with those pure fragments Binder-Queen Ith bound spells, oaths, and destinies into law. Even now, those who uncover star-metal often suffer strange dreams and waking visions, as though the old wound still remembers the hand that opened it.",
  },
  {
    title: "2. Drowned Thrones Below",
    text: "Far beneath silt and shipwreck lay the empire of Queen Thaula the Deep-Minded, a kraken sovereign whose many arms could cradle, build, or crush. She forged her thrones from the bones of sunken ships and bound oath-memory into golden rings. Her rule was love and terror joined together, and the sea itself seemed to answer her song. Those who opposed her drowned in hymn or were held as coral-decorated ghosts within her courts below. Even now, coins found on the shore and rings cut from fishing nets are treated with suspicion, for the sea is believed to remember every old bargain. Coastal villages still make secret prayers to Thaula, even when they deny it in daylight.",
  },
  {
    title: "3. The Occupied Woods",
    text: "In the deep green dark, where the branches made a roof of shadow, ruled Nylneth the Hunger-Mother, first matron of the wild things. Her beauty was made of longing; her children were hunger given shape. She spun not from silk but from absence, filling the woods with false paths, whispered regrets, and hollow places where the lost might vanish. Against her came Ilveros the Silver Lord, swift, cold, and merciless in his justice. Some said he was a spurned suitor; others that he was a champion sent to preserve mortal will. His silver cut through web and glamour alike. To this day, mothers sew small silver charms into their children’s collars before dusk, and woodsfolk still speak of wanderers who return from the forest changed—carrying other people’s voices, shadows or hunger for roads they never took.",
  },
  {
    title: "4. Broken Sky",
    text: "It was Vaelre the Sky-Breaker, neither man nor woman but a child of cloud and calamity, who struck against the tyranny of order. Seeking what Za-Ruth had hidden, Vaelre shattered a divine sky-chain and reopened wounds in the heavens. Black storms spilled through it, twisted by red lightning, and the world beneath was forever altered. The sun grew uncertain. Seasons became less obedient, tempers ran wild. In some places, storms settle for years without moving, and a second baleful light sometimes follows the moon, casting a pale, unwholesome glow that twists wandering children and unspools the flight of birds. Fearing this, parents keep their children hidden indoors on such nights, whispering old warnings and bolting every door. Yet as time passes, those sheltered sons and daughters come to resent their vigil—adults now, carrying a buried anger for the chance they feel was stolen from them, and for a path into night that was closed before they could ever choose to walk it.",
  },
  {
    title: "5. The Age of Measured Rule",
    text: "Lady Scyrian of the Crooked Smile ruled with calm precision, her law spreading like grain through the western villages. Her gift was order; her curse was dependence. By her side stood the Circle-Eyed Cartographer, who mapped every field, every bloodline, and every village path until no life could easily slip free of record. Under their rule, land, rank, and inheritance became fixed as stone. Every deed and boundary became a chain of paper and ink. To this day, Lady Scyrian’s legacy poisons the roots of the Wudlands. In shadowed chambers, kings, lords, and lesser tyrants strike secret bargains—contracts that can erase a village, curse a bloodline, or doom a child’s fate with the flick of a pen. Edicts, older than memory, still shackle the living in invisible chains. The people know: what passes for order is only the surface, while beneath, suffering and silence are bartered like coin—a darkness cast by Scyrian’s hand, too deep for any dawn to cleanse.",
  },
  {
    title: "6. Vaults Under Salt and Bone",
    text: "Beneath the salt-dark in coral catacombs, the pearl-boned monks kept vigil over the Memory Vaults. Their master was Archscribe Marivach the Salt-Seer, a figure of kelp, runes, and barnacle-crowned bone. He learned to anchor memories in star-metal, but each recollection pinned into the vault cost him a piece of himself, until he became a haunted thing—part witness, part grief. When fire and chaos swept the world above, the vaults cracked. Their letters rose on the tide, inked in storm-scented script, and fragments still wash ashore on wild nights. Some say reading them invites Marivach’s madness. Others seek those letters for healing, for truth, or for the power to remember what the world wishes to erase. Deep within the surviving shrines, needles of star-metal still wait to pin memory to flesh and spare the mind from unraveling.",
  },
  {
    title: "7. When Reflection Bore a Crown",
    text: "In the pale palace beyond time and sunlight, Seredain the Unseen, Lord of Faces, watched through reflection and sorrow. Born not of flesh but of seeing and being seen, he loved order, scrutiny, and the quiet violence of being known. His mirrors were weapons meant to reveal the soul’s weak seams; in his presence, glass held memory, water learned to stare back, and faces near a mirror sometimes wore expressions no living mouth had chosen. In the gilded cities of the Second Age, Yssra and Iskiel, the Twins-Crowned, ruled side by side and built a court of observation so complete that no private thought felt safe. Using the power first wrought by Seredain the Unseen, they bound each citizen with a Mirror Shard at the heart, meant to prove sincerity and devotion, but the shards began to remember, to judge, and to fracture dreams. Being seen became a form of ownership, and people learned to fear their own reflections. Folk still veil infants from their first mirror and cover standing water at dawn, fearing a shard of the Watcher may catch them. In some borderlands, mirror curses are said to run in blood, and those lines are greeted with caution, pity, or dread.",
  },
  {
    title: "8. The Web of Permission",
    text: "Then came the reign of the Eight Unseen Lords, powers who ruled not by sword but by silence and denial. At their center sat Duxessa Sivarine the Gilt-Masked, radiant and untouchable, her beauty sealed behind hammered gold. She could bend courts with a sentence and turn a lawgiver’s will to ash with a whisper. The other Lords were stranger still—masked, scentless, and cruelly precise in their movements. Under their dominion, the southern grasslands did not simply wither; they were remade into a blighted country of pale salt flats, glass-bright crusts, and thorned channels where nothing grew straight. Old paths vanished beneath invisible borders, and watchtowers rose where wells had once stood. Villages learned to live like trespassers in their own fields, speaking softly, lowering their eyes, and asking leave for everything: water, wood, marriage, burial, even song. A key, a birth, a funeral, a raised voice—each could be denied. Even now, folk in the wastes move as if the land itself is listening, knowing every step may be counted and every hope taxed before it is allowed to breathe.",
  },
  {
    title: "9. Engine of Fate",
    text: "From the scorched hinterlands of the Iron West rose Magister Miscaron Forgehand, a being sculpted from storm and inferno, his hands glowing with furnace-coal and his words bitter with ash. On the night of his forging, it is said, a wolf’s shadow circled the flames. In a fever of ambition he built the greatest relic of his age—the Wudlands Engine, buried deep beneath stone and legend, made to steer the course of nature itself. Rivers could be bent, forests erased, destinies rewritten. But its heart was always wild: a vessel of cobalt-blue liquid, said to be the distillation of all possible fates. When the blue seeped upward, the world gleamed—plants blazed, and luck ran thick. When it soured and turned black, animals twisted, crops withered, and old wisdom failed. So the Engine was forsaken, left to rust in the deep. Ages later it was unearthed, and kings, seers, and adventurers came to borrow its power, each certain of command; each left altered, haunted, or lost. Abandoned once more, half-broken in the dark, it is said to steer deeds and destinies still—a relic of doom as much as genius, feared for its power and mourned for its curse.",
  },
  {
    title: "10. The Bargemother of the Inland Seas",
    text: "Across the inland waters, Baroness Elithra of the Golden Wake ruled with lacquered claws, sweet perfume, and lantern-bright eyes. Her barges came at dusk, lit like floating hearths, and wherever they moored the evenings grew warm: fiddles on the jetty, spiced wine in copper cups, honey cakes for the children, quilts against the river fog. No one was turned from her table, and no one was asked to pay—not that night. For Elithra kept her accounts in a softer coin. A fisherman’s laughter, a widow’s last memory of her husband’s face, a child’s first word: she took them gently, sealed them in jars of amber honey, and stowed them in the cold holds below her dancing decks. Villages bloomed when her barges arrived, then dimmed and hollowed when she sailed away, their people kind and quiet and strangely empty. Her lovers became mayors, her rivals beggars, and old customs softened until they could be bought, traded, or forgotten. River-people still throw gold into the eddies for her favour, and children fall asleep to lullabies sung in her name, warm and sweet and thick with longing. The docks she left behind stand silent and rotting, and only the touched still smile there.",
  },
  {
    title: "11. Sky of Useful Lies",
    text: "High on the trading hills, Archon Bellavaine the Pricebearer declared that all things—light, hope, water, even dreams—could be priced, taxed, or mortgaged. He called forth a Second Sun over the highlands, dazzling and precise, and sold its rays by strict measure. Under his rule, every life became a ledger of debt and obligation. Even blessings required accounting. Even conversation had a cost. When Bellavaine’s house finally fell, bitterness sank into the soil itself. Crops bended, the winds sharpened, and the hills became haunted by the murmur of old bargains. The ruined market stones still stand, overgrown and avoided, for it is said that deals made there never truly end.",
  },
  {
    title: "12. The First Refusal",
    text: "Into bondage came the First Free Ones: Red-Haired Syla, saint of broken chains; Orielle, thief-queen of the singing fires; and Mara Glasshands, widow-architect of rebuilt hope. They gathered outlaws, orphans, and strange children born with forbidden gifts, and they set the Mirror Courts burning. From their revolt grew the hidden communities that still survive beyond census and tax. Their doctrine was simple: a soul should keep its own keys. That teaching spread like fire in dry grass and still survives wherever a village quietly refuses a tallyman, burns a census roll, or teaches its children to hide their true names.",
  },
  {
    title: "13. Living Current",
    text: "Yet resistance was never only flesh. The old stories name the Living Current as a shapeless, flickering presence—sometimes a wild dog, sometimes a silver fish, sometimes a black wind crossing a broken road. It is the spark between cracks in control, the whisper that tells the beaten to rise and the lost to try again. Where walls grow too certain, the Current slips through sleep, song, and rumor. When a lantern gutters alive before dawn or a cold wind turns a locked path into an opening, old women murmur thanks. They say the Current’s blessing means there is still a way out, if one is brave enough to take it.",
  },
  {
    title: "14. The Weaver’s Lattice",
    text: "Above the broken kingdoms, Uldran the Weaver, half-god artisan crowned in nimbus, laid down the Lattice of Bridges. Beside him stood Aelora the Iron-Browed, his immortal muse, whose beauty awakened feuds, songs, and feasts in equal measure. Together they joined distant realms into the Faceted-Circle, making passage possible where once there had only been barriers. Under those bridges, villages grew overnight. Healing wells, orchards, and market roads appeared as if summoned by hope itself. But the Lattice did not last. When envy and shadow brought it down, Aelora’s laughter faded, her gardens turned wild and sorrowful, and the bridges became relics of a better order. In hidden groves, mourners still leave flowers for her, praying for the return of passage, mercy, or both.",
  },
  {
    title: "15. Crown of Many Hands",
    text: "The Bridge Crown was never a throne, but a burden borne by Solenne of Many Voices, a woman of flickering presence whose beauty could shift between charm and terror. She wove covenants so no single tyrant could seize every road. Each promise checked another; each village’s safety depended on its neighbors. When Solenne was betrayed by those who wanted power alone, the eastern meadows cracked open, leaving behind a treacherous floor of gray, storm-raked earth. Caravans vanished. Roads turned uncertain. Even now, peddlers and pilgrims passing through those lands touch iron to brow and whisper prayers, hoping not to stir the jealous echoes left behind in the grass.",
  },
  {
    title: "16. The Great Withdrawal of Power",
    text: "As uprisings spread and the old roads cracked, the ancient powers began to retreat. Yet retreat was not defeat. Kyathe the Pale, once Lady of Silks and Mirrors, vanished into rumor and private bargains. Her absence brought river-famine, superstition, and masked commerce in the ruined towns. Meanwhile, Magister Obron and the Eight Unseen Lords slipped into shadow, leaving behind laws no one fully understands and rituals no one dares to question. Even now, many believe the old powers return in ordinary forms: a veiled stranger in a market, a midwife whose silence stills a room, a voice carrying bargains on winter wind. Fate, people say, is not written only by kings or gods, but by whatever ancient soul still moves unnoticed among the living.",
  },
  {
    title: "17. War of Memory and Passage",
    text: "In the last open years of that broken order, Sir Edric Harrowhaven, the final knight of the road, rose to defend the memory and sovereignty of his people. His greatest foe was Queen Miralya the Borrower, mistress of beautiful lies and keeper of every mirror that survived the empire’s ruin. Their war was fought in battlefields and hearths alike. Edric stirred villagers toward secret defiance, while Miralya replaced rebellion with forgetting, turning whole regions into obedient blanks. When the war ended, places touched by her hand were left nameless and strangely calm. Even now, villages with no old stories are feared more than haunted ones, and people say Edric’s fire still flickers wherever memory refuses to die.",
  },
  {
    title: "18. Buried Truth Under the Underweave",
    text: "Beneath the deepest earth dwells the Mourning Matron, a faceless guardian who tends the wound of the world. Mortal and goddess, she walks the hidden roads between injury and repair. Her children—creatures part woman, part wolf, part whisper—travel at night to mark, mend, and mourn. Where her tears fall, starflower meadows bloom even in wasteland. Farmers, outlaws, and dreamers still call on her stewards when law fails and oath cannot hold. Her truths are not spoken aloud but stitched into secret tattoos, bone-memory, and the hidden customs of those who survive between thrones and monsters.",
  },
  {
    title: "19. The Wood That Keeps What It Takes",
    text: "The Wudlands were never only a forest. Beneath their roots the old dark of the world still breathes, and the trees drink from it. Long after the Hunger-Mother fell silent, the woodcutters of Ashmere felled a grove of ancient trees to raise a hall. By the third night the axemen no longer knew their wives; by the seventh they walked back into the trees, calling out names no one in the village had ever spoken. Only their axes were found, sunk to the haft in living wood that wept sap like tears. Since then it is said that every living tree holds a sliver of a soul—some its own, some stolen—and that whoever cuts green wood may pay for it with a piece of their mind. So the careful take only what has fallen and died on its own, and gather it before dusk. Those who must cut a living tree wear silver at the wrist, speak their own name aloud before each stroke, and leave bread and salt at the stump, so the forest takes the offering instead of the one who brought it.",
  },
  {
    title: "20. Red Bloom Beneath",
    text: "Ore has always been scarce in the Wudlands, for as long as the dwarves remember. Every vein was fought over, and the miners followed the thin seams ever deeper, until the lowest shafts reached down toward the anchors of Za-Ruth’s world-chains. There the miners found a seam of rust that was warm to the touch. It was not rust. It was the Red Bloom, a slow and patient growth of the underworld that feeds on forged metal and on the strength of those who carry it. It crept upward along the ore veins, crumbling picks to red dust and gnawing at lamps and chain, and miners who slept beside it woke weaker every morning, as if something had fed on them in the night. So the miners walked away. Because iron only feeds the Bloom, the last of them sealed the entrances with stone, salt and oak, and never came back. Today most pitheads are forgotten, swallowed by bramble and birch, their names lost from every map. Yet the Bloom has a cunning of its own: where it hungers, it raises veins of ore so bright and pure that no honest seam compares. Hermit dwarves who never left the underground claim to know which mines the Bloom has abandoned, and sell that knowledge to travellers for a price. Whether such a map leads to a fortune or to a vein laid out as bait, no one can tell until they are already below. Those who go anyway rub their tools with salt each night, and never sleep where the stone feels warm.",
  },
];

const LEGENDS = [
  { href: "https://gavunwud.com", src: "/images/theworld/gavun-wud-black.png", alt: "Gavun the Wud", name: "Gavun of Wud" },
  { href: "https://x.com/gavunwud", src: "/images/theworld/20260609_084229.jpg", alt: "Dark Lord of Polkadut", name: "Slayer of Polkadut" },
  { href: "https://linktr.ee/gavunwud", src: "/images/theworld/20260609_084240.jpg", alt: "The Beyr Slayr", name: "The Beyr Slayr" },
  { href: "https://www.youtube.com/@gavunwud", src: "/images/theworld/20260609_084257.jpg", alt: "Warlord of the Wud", name: "Warlord of the Wud" },
];

const INSPIRATIONS = [
  { href: "https://www.fightingfantasy.com/", name: "Fighting Fantasy" },
  { href: "https://boardgamegeek.com/boardgame/199723/ultraquest-gold-ruhm-und-ehre", name: "UltraQuest" },
  { href: "https://www.projectaon.org/en/Main/Home", name: "Lone Wolf Saga" },
  { href: "https://www.everquest.com/home", name: "EverQuest" },
  { href: "https://goodman-games.com/dungeon-crawl-classics-rpg/", name: "Dungeon Crawl Classics" },
  { href: "https://en.wikipedia.org/wiki/Steve_Jackson_(British_game_designer)", name: "Steve Jackson" },
  { href: "https://en.wikipedia.org/wiki/Ian_Livingstone", name: "Ian Livingstone" },
  { href: "https://gavunwud.com", name: "the GAVUN WUD meme" },
];

// A chapter's address on the page (#the-first-rising-of-the-world), from its
// title without the number, so a link names the chapter it opens.
function chapterId(title: string): string {
  return title
    .replace(/^\d+\.\s*/, "")
    .toLowerCase()
    .replace(/[’']/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

// A chapter's box from 900px: the first three rows night blue, the next four
// ash, the last three crimson - as the page turns from good to evil.
function chapterTone(i: number): string {
  return i < 6 ? "" : i < 14 ? styles.chapterAsh : styles.chapterCrimson;
}

// Top to bottom from good to evil: each entry's gem goes from night blue
// through grey to blood red (.gemList in page.module.css).
const CONTENTS = [
  { href: "#legends", name: "The Wud Legends" },
  { href: "#inspirations", name: "Where it comes from" },
  { href: "#minne", name: "Love, admiration and the art of Minne" },
  { href: "#ancient", name: "The Ancient Background: twenty chapters" },
];

// The world behind the stories, for authors (strategy paper: Create > The world).
// The player's short version lives in the Guide.
export default function TheWorld() {
  return (
    <div className={`${styles.page} ${styles.sidesPage}`}>
      <section className={styles.content}>
        <h1 className={h.pageTitle}>The World</h1>

        {/* From 900px the contents left, the opening words right. */}
        <div className={`${styles.pair} ${styles.pairFlip}`}>
          <p className={styles.body}>
            Everything an author needs to know about the world their story is set in: where it comes from, what it
            loves, and what happened here long before any hero arrived.
          </p>

          <nav className={styles.toc} aria-label="On this page">
            <p className={styles.tocTitle}>On this page</p>
            <ul className={`${styles.tocList} ${styles.gemList}`}>
              {CONTENTS.map((c) => (
                <li key={c.href}>
                  <a href={c.href} className={styles.tocLink}>
                    <span className={styles.tocGem} aria-hidden="true">
                      <i className={styles.gemStone} />
                      <GemGlints />
                    </span>
                    {c.name}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        </div>

        {/* One card, as the Guide's Know the road: the Wud Legends on top on a
            phone; from 900px where the world comes from left, the Legends right. */}
        <div className={`${styles.pair} ${styles.pairFlip} ${styles.originCard}`}>
          <section id="legends" className={`${styles.wudSection} ${styles.anchor}`}>
            <p className={styles.wudTitle}>— The Wud Legends —</p>
            <div className={styles.wudGrid}>
              {LEGENDS.map((l) => (
                <Link key={l.href} href={l.href} target="_blank" rel="noopener noreferrer" className={styles.wudCard}>
                  <Image src={l.src} alt={l.alt} width={80} height={80} className={styles.wudIcon} />
                  <span className={styles.wudName}>{l.name}</span>
                </Link>
              ))}
            </div>
          </section>

          <div className={styles.originText}>
            <h2 id="inspirations" className={`${h.section} ${h.opening} ${styles.anchor}`}>Where it comes from</h2>
            <p className={styles.body}>
              The Wudlands grew from the old choice-based books and games:{" "}
              {INSPIRATIONS.map((i, n) => (
                <span key={i.href + i.name}>
                  <Link href={i.href} target="_blank" rel="noopener noreferrer" className={styles.externalLink}>{i.name}</Link>
                  {n < INSPIRATIONS.length - 2 ? ", " : n === INSPIRATIONS.length - 2 ? " and " : "."}
                </span>
              ))}
            </p>
          </div>
        </div>

        {/* From 900px the words beside the pictures: the map left, the lady right;
            the heading with its words, as on the Guide and Create. */}
        <div className={`${styles.pair} ${styles.pairFlip}`}>
          <div>
            <h2 id="minne" className={`${h.section} ${styles.anchor}`}>Love, admiration and the art of Minne</h2>
            <p className={styles.body}>
              Gold buys a bed. Scars prove you survived. But neither will get you through a locked gate
              when the woman who holds the key has decided she is not interested.
            </p>
            <p className={styles.body}>
              They call it <strong>Minne</strong>. Knights who crossed mountains for a single moment of favour
              from someone who probably would not even be watching. All unreachable in their own way.
              That is the point. The reaching is the thing.
            </p>
          </div>
          {/* The map lives: a spark travels its choice lines one after another, now
              and then a door lights up, and the magic in her hand flickers. */}
          <div className={styles.pathPicture}>
            <Image
              src="/images/guide/affection.jpg"
              width={AFFECTION_SIZE.width}
              height={AFFECTION_SIZE.height}
              sizes="(max-width: 899px) 100vw, 640px"
              alt="Two lovers embrace at the heart of a dark story map, glowing paths leading out to towers, gates, caves and an inn - love and destiny, a choice that echoes beyond time."
              className={styles.sectionImage}
            />
            <PictureGlows
              doors={AFFECTION_DOORS}
              fire={AFFECTION_FIRE}
              width={AFFECTION_SIZE.width}
              height={AFFECTION_SIZE.height}
            />
            <PathSparks paths={AFFECTION_PATHS} width={AFFECTION_SIZE.width} />
          </div>
        </div>
        <div className={styles.pair}>
          <div>
            <h2 id="favour" className={`${h.section} ${styles.anchor}`}>Fame, favour and courtly games</h2>
            <p className={styles.body}>
              What opens a door is a name that arrived before you did. Your fame tells them what kind of person stands on
              their doorstep. Your notoriety tells them whether to call for dinner or for the guard. Infamy is not so
              different from being admired. It simply arrives with better wine and more nervous smiles.
            </p>
            <p className={styles.body}>
              Flirtation, courtly games, seduction — none of it simple. A lady&apos;s favour can open a city gate or hand
              your enemies exactly the leverage they needed. What you pursue is your choice — but the choice, once made,
              belongs to the story.
            </p>
          </div>
          <Image
            src="/images/create/minne.jpg"
            width={1536}
            height={1024}
            sizes="(max-width: 899px) 100vw, 640px"
            alt="A noble lady sits at ease in a sunlit castle hall while a cloaked warrior kneels before her - courtly love in the tradition of Minne."
            className={styles.sectionImage}
          />
        </div>

        <h2 id="ancient" className={`${h.section} ${styles.anchor}`}>The Ancient Background</h2>

        <nav id="chapters" className={`${styles.toc} ${styles.anchor}`} aria-label="Chapters of the Ancient Background">
          <p className={styles.tocTitle}>Chapters</p>
          <ul className={`${styles.tocList} ${styles.tocColumns}`}>
            {SECTIONS.map((section) => (
              <li key={section.title}>
                <a href={`#${chapterId(section.title)}`} className={styles.tocLink}>{section.title}</a>
              </li>
            ))}
          </ul>
        </nav>

        {/* From 900px each chapter a box, two in a row, in the colour of where
            it sits: night blue, ash, crimson. */}
        <div className={styles.chapters}>
          {SECTIONS.map((section, i) => (
            <div key={section.title} className={`${styles.chapter} ${chapterTone(i)}`}>
              {i > 0 && <div className={styles.divider}>~ ~ ~</div>}
              <h3 id={chapterId(section.title)} className={`${h.sub} ${styles.anchor}`}>{section.title}</h3>
              <p className={styles.body}>{section.text}</p>
              <a href="#chapters" className={styles.toChapters}>&uarr; Chapters</a>
            </div>
          ))}
        </div>

        <Link href="/create" className={styles.backLink}>
          &larr; Back to Create
        </Link>
      </section>
      <PageVersionTag />
    </div>
  );
}
