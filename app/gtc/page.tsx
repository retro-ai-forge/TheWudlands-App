import type { Metadata } from "next";
import { pageMetadata } from "../lib/seo";
import Link from "next/link";
import styles from "./page.module.css";
import h from "@/app/styles/headings.module.css";

export const metadata: Metadata = pageMetadata({
  title: "Terms & Conditions",
  description: "Terms and conditions of The Wudlands: rights to submitted content, revenue share, wallets and free logins, what data is kept and for how long, burning WUD for in-game coins, content standards, age restrictions and third-party credits.",
  path: "/gtc",
});

export default function GTC() {
  return (
    <div className={styles.page}>
      <section className={styles.guidelines}>
        <h1 className={h.pageTitle}>Terms &amp; Conditions</h1>

        <p className={styles.body}>
          By submitting a story to The Wudlands, you agree to the terms set out on this page in full.
          Please read carefully before contributing any content. These terms exist to keep The Wudlands running,
          growing, and free to evolve as the project develops. If you do not agree, please do not submit content.
        </p>

        <h3 className={`${h.sub} ${h.muted}`}>1. Rights to Submitted Content</h3>

        <p className={styles.body}>
          When you submit an adventure, story, scene, encounter, character, or any other content to The Wudlands,
          you grant The Wudlands an irrevocable, worldwide, royalty-free license to use, reproduce, modify, adapt,
          translate, publish, distribute, and display that content in any form, through any medium, at any time,
          without restriction and without further notice to you. This includes but is not limited to use within
          the game itself, promotional material, derived works, and future versions of the platform. Contributors 
          retain ownership of their original content and can also redistribute it or commercialize it but acknowledge 
          that The Wudlands has the right to use it in any way. 
        </p>

        <p className={styles.body}>
          The Wudlands reserves the right to alter, edit, rewrite, restructure, or remove any submitted content
          at its sole discretion. Submitted adventures may be changed in narrative, tone, mechanics, or structure
          to fit the needs of the platform. You will not be consulted before such changes are made.
          By submitting, you accept that your contribution becomes part of The Wudlands in whatever form
          the project team sees fit.
        </p>

        <h3 className={`${h.sub} ${h.muted}`}>2. Romantic Storyline &amp; Minne</h3>

        <p className={styles.body}>
          The Wudlands uses courtly-love tropes (historically called &quot;Minne&quot;) as a deliberate, genre-specific
          narrative device: structured NPC-affection mechanics, quest triggers tied to social status, and
          consequence-bearing reward paths. These conventions are retained for aesthetic fidelity to legacy
          fantasy gamebooks, but are implemented as optional mechanics and not prescriptive social guidance.
          Creators must label significant romantic content in the story&apos;s genres; explicit romance must comply with
          platform content policies (see Section 5).
        </p>

        <h3 className={`${h.sub} ${h.muted}`}>3. Revenue Share</h3>

        <p className={styles.body}>
          The Wudlands may offer a revenue split with contributors, as described on the{" "}
          <Link href="/create" className={styles.highlight}>Create</Link> page.
          This is entirely voluntary, not guaranteed, and does not create any employment relationship or legal entitlement.
          Revenue may be changed or discontinued at any time. Contributors may suggest a price, but The Wudlands
          reserves final say on pricing. A story is free to play, offers one free try, or is paid; a purchase gives
          three runs. A run is used when an adventure starts, and given back if the platform has to end it because
          something broke.
        </p>

        <h3 className={`${h.sub} ${h.muted}`}>4. Blockchain &amp; Wallet Addresses</h3>

        <p className={styles.body}>
          The Wudlands currently pays contributors on Polkadot, to the address they submit their story with.
          No separate Ethereum address is needed: should a payment ever be made on an Ethereum-compatible
          network, it goes to the Ethereum address your wallet makes from the same recovery phrase (Nova Wallet,
          Talisman and SubWallet show it beside the Polkadot one), and The Wudlands confirms that address with
          you before the first such payment. The platform may migrate to a different blockchain at any time. Wallet addresses are stored securely
          and used only for payment purposes; they are not sold or shared with third parties. Providing an address
          does not guarantee any payment, and you may see your address reflected in smart contracts.
        </p>

        <h3 className={`${h.sub} ${h.muted}`}>5. Content Standards, Age Restrictions &amp; Player Warnings</h3>

        <p className={styles.body}>
          The Wudlands is a dark fantasy adventure platform. By its nature it contains mature themes including
          violence, death, horror, moral ambiguity, and psychological distress. The platform is intended for users
          aged <span className={styles.highlight}>16 and above</span> as a baseline. Certain content sections or submitted stories
          marked as adult may only be appropriate for users aged <span className={styles.highlight}>18 and above</span>.
          By using The Wudlands you confirm that you meet the age requirement for the content you are accessing.
          It is the responsibility of parents and guardians to ensure that minors do not access content beyond their age rating.
        </p>

        <p className={styles.body}>
          The Wudlands carries content warnings for the following: graphic depictions of violence and injury,
          themes of death, torture, captivity, and sacrifice, psychological horror and existential dread,
          morally complex scenarios with no clean resolution, disturbing imagery described in text,
          and — in adult-flagged content sections — erotic or sexually explicit material between adult characters.
          These elements are part of the dark fantasy genre and are present by design. If you are sensitive
          to any of these themes, please exercise caution or avoid content marked accordingly.
          <span className={styles.highlight}> The game experience is not designed to be comfortable.</span>
        </p>

        <p className={styles.body}>
          The following content is <span className={styles.highlight}>absolutely prohibited</span> in all submitted stories
          regardless of age flag or context, with zero tolerance and immediate removal:
          any sexual content involving characters who are minors or described as minors;
          sexual violence presented approvingly or without clear narrative consequence;
          graphic violence against innocent characters presented purely for shock value, without any narrative purpose or consequence;
          content that glorifies, celebrates, or incites real-world hatred based on race, ethnicity, gender, sexuality,
          religion, disability, or national origin; content that reproduces or promotes real-world atrocities, genocide,
          or war crimes in a positive light; and any content designed to harass, threaten, or target real individuals.
          Violations will result in immediate removal of the story and permanent exclusion from the platform.
        </p>

        <p className={styles.body}>
          Dark themes, moral horror, and disturbing scenes are permitted and at times encouraged when they serve
          the story and atmosphere. Violence in The Wudlands is a consequence of the world, not a reward.
          Monsters are dangerous. Villains may be cruel. Innocents may suffer. These things can appear in a story
          if they carry weight and meaning. What is never acceptable is cruelty presented as entertainment without
          narrative purpose — scenes that exist only to degrade, shock, or harm without any consequence or context
          within the story. Story authors are trusted to understand the difference. The Wudlands team will remove
          content that crosses this line without warning or appeal.
        </p>

        <h3 className={`${h.sub} ${h.muted}`}>6. Erotic Content</h3>

        <p className={styles.body}>
          Erotic content is permitted exclusively in submitted stories that have been explicitly flagged as adult content
          by the creator and reviewed by The Wudlands. All characters involved in any erotic scene must be
          unambiguously adult. No ambiguous ages are acceptable — if the age of a character is unclear,
          they must be written and described as adults, and the platform reserves the right to remove any content
          where this is in doubt. Erotic content must remain consensual within the narrative context or, where
          non-consensual scenarios appear, must handle them with appropriate weight and consequence. Gratuitous
          or exploitative depictions are not permitted.
        </p>

        <p className={styles.body}>
          Contributors must only submit original content that they have the right to share. Submitting stolen,
          plagiarised, or otherwise copied text, artwork, or images is strictly prohibited.
          The use of <span className={styles.highlight}>generative AI tools and large language model (LLM) output</span> is
          permitted — AI-assisted writing, AI-generated imagery, and LLM-produced text are all acceptable contributions,
          provided the contributor holds the necessary rights or the content is otherwise freely usable.
          However, reproducing or adapting content from the <span className={styles.highlight}>Fighting Fantasy</span> gamebook
          series — including stories, characters, place names, game mechanics, and artwork from those books — is
          <span className={styles.highlight}> expressly forbidden</span>. Fighting Fantasy is a protected intellectual
          property. Submissions that incorporate Fighting Fantasy material will be removed immediately, and the contributor
          may be permanently excluded from the platform. This restriction applies regardless of how heavily the source
          material is paraphrased or adapted.
        </p>

        <p className={styles.body}>
          The Wudlands is a living platform. The game experience — including story content, available stories,
          mechanics, reward structures, and platform features — <span className={styles.highlight}>may change at any time
          without prior notice</span>. Submitted stories may be modified, rebalanced, retired, or removed. New content
          restrictions or moderation standards may be introduced as the platform evolves and as legal or community
          requirements change. Players and contributors should not assume that the experience they encounter today
          will remain identical in the future. The Wudlands does not guarantee continuity of any specific story,
          mechanic, reward, or feature across platform updates.
        </p>

        <h3 className={`${h.sub} ${h.muted}`}>7. Character Portrait Images</h3>

        <p className={styles.body}>
          Character creation lets you supply a portrait by pasting an image URL. This image is loaded and displayed
          locally in your own browser only — The Wudlands does not host, store, or take ownership of it.
          <span className={styles.highlight}> You are solely responsible for any image you choose to display</span>,
          including ensuring you have the right to use it and that it complies with the content standards set out in
          Section 5. This feature is provided for
          <span className={styles.highlight}> personal use only</span> and must not be used to link images that are
          illegal, infringing, or otherwise inappropriate. The Wudlands accepts no responsibility for third-party
          image content that a user chooses to link.
        </p>

        <h3 className={`${h.sub} ${h.muted}`}>8. Summary</h3>

        <table className={styles.table}>
          <thead>
            <tr>
              <th>Topic</th>
              <th>Summary</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Content Rights</td>
              <td>The Wudlands may use, modify, or remove your content at will.</td>
            </tr>
            <tr>
              <td>Revenue Share</td>
              <td>Revenue split (see Create page) is voluntary, not guaranteed, and can change anytime.</td>
            </tr>
            <tr>
              <td>No Legal Entitlement</td>
              <td>Submitting does not guarantee compensation, credit, or continued presence.</td>
            </tr>
            <tr>
              <td>Age Ratings</td>
              <td>16+ general, 18+ for adult content. Users confirm eligibility.</td>
            </tr>
            <tr>
              <td>Prohibited Content</td>
              <td>Zero tolerance: minors in sexual content, glorified violence, hate speech.</td>
            </tr>
            <tr>
              <td>Original Work</td>
              <td>No plagiarism or stolen content. Fighting Fantasy material forbidden. AI-generated OK.</td>
            </tr>
            <tr>
              <td>Platform Changes</td>
              <td>Content, mechanics, and features may change anytime without notice.</td>
            </tr>
            <tr>
              <td>Portrait Images</td>
              <td>You are responsible for any image URL you display; personal use only, not hosted by The Wudlands.</td>
            </tr>
            <tr>
              <td>Third-Party Software</td>
              <td>Story editor built on Twine (GPL-3.0) and SugarCube (BSD 2-clause), used under their open-source licenses.</td>
            </tr>
            <tr>
              <td>Free Login</td>
              <td>A login key is the account: a lost key is a lost account. Deleted after 30 days without a visit, unless it moved to a wallet.</td>
            </tr>
            <tr>
              <td>Burning WUD</td>
              <td>A free choice, final on the blockchain, with no promise of a reward. If The Wudlands rewards it, it may be with in-game coins, which have no money value, cannot be turned back into WUD and may fade on inactive accounts.</td>
            </tr>
            <tr>
              <td>What Stays, What Fades</td>
              <td>What is on the blockchain is permanent. Other game data, paid runs included, is deleted after a year without use, without refund.</td>
            </tr>
          </tbody>
        </table>

        <h3 className={`${h.sub} ${h.muted}`}>9. Third-Party Sound Credits</h3>

        <p className={styles.body}>
          Some sound effects and music used in The Wudlands are sourced from{" "}
          <Link
            href="https://www.zapsplat.com/license-type/standard-license/"
            target="_blank"
            rel="noopener noreferrer"
            className={styles.highlight}
          >
            ZapSplat
          </Link>{" "}
          under their Standard License.
        </p>

        <h3 className={`${h.sub} ${h.muted}`}>10. Third-Party Software</h3>

        <p className={styles.body}>
          The Wudlands story editor is built on{" "}
          <Link
            href="https://twinery.org"
            target="_blank"
            rel="noopener noreferrer"
            className={styles.highlight}
          >
            Twine
          </Link>
          , an open-source interactive fiction tool created by Chris Klimas,
          licensed under the{" "}
          <span className={styles.highlight}>GNU General Public License v3.0 (GPL-3.0)</span>.
          Stories use the{" "}
          <Link
            href="https://www.motoslave.net/sugarcube/2/"
            target="_blank"
            rel="noopener noreferrer"
            className={styles.highlight}
          >
            SugarCube
          </Link>{" "}
          story format, created by Thomas Michael Edwards, licensed under the{" "}
          <span className={styles.highlight}>Simplified BSD License (2-clause)</span>.
          Both tools are used in accordance with their respective open-source licenses.
          Full license texts are available in the project source.
        </p>

        <h3 id="key-accounts" className={`${h.sub} ${h.muted}`}>11. Free Login &amp; Login Keys</h3>

        <p className={styles.body}>
          Without a wallet you can play on a <span className={styles.highlight}>free login</span>, with a login key
          the site makes for you in your browser. The key is the account: whoever has it can play your heroes. The Wudlands never sees
          the key; it stays in your browser and on whatever you wrote it down on.{" "}
          <span className={styles.highlight}>A lost key is a lost account</span>: it cannot be recovered or replaced.
        </p>

        <p className={styles.body}>
          A free login is kept while you visit at least once every 30 days. After{" "}
          <span className={styles.highlight}>30 days without a visit</span> it is deleted, with its heroes, their items
          and the stories in its editor. It is not deleted while you keep playing, once a wallet has signed in for it, or
          while it holds tokens or NFTs. Its 12 words import into a wallet app (Nova Wallet, Talisman, SubWallet or
          Polkadot.js); from then on it is a wallet account and is kept.
        </p>

        <p className={styles.body}>
          Paid stories, the market and submitting stories need a wallet. To stop new free logins being made in bulk, the
          site counts them per network address and day; the network address is stored only in a form that cannot be read
          back (a salted hash) and deleted after two days.
        </p>

        <h3 id="data-retention" className={`${h.sub} ${h.muted}`}>12. What Stays and What Fades</h3>

        <p className={styles.body}>
          The Wudlands is a game for active play. <span className={styles.highlight}>What is written to the blockchain
          is permanent</span>: NFTs, payments and the records made with them, and later the character data The Wudlands
          chooses to record there. Neither The Wudlands nor you can delete it once written, also not on request.
        </p>

        <p className={styles.body}>
          <span className={styles.highlight}>All other game data is temporary.</span> Everything kept about a story
          you play (the runs you have left, what the story remembers of your heroes, the items left behind in it, its
          loot and its entry in your heroes&apos; chronicle) is deleted 364 days after you last played it or it last
          changed for you; starting a run counts as playing. <span className={styles.highlight}>Runs you bought and did
          not start within that time expire without refund.</span> Characters, items, materials and the rest of your game
          data that is not on the blockchain may be deleted after a year without activity. Where character data was
          recorded on the blockchain, a character can be made again from it; items that are not NFTs are not restored.
          A free login is deleted sooner, see 11.
        </p>

        <h3 id="burning-wud" className={`${h.sub} ${h.muted}`}>13. Burning WUD for In-Game Coins</h3>

        <p className={styles.body}>
          WUD tokens can be burned on the blockchain, outside The Wudlands, for example through the WUD community&apos;s
          burner board; The Wudlands does not run it and may only read it.{" "}
          <span className={styles.highlight}>Burning WUD is entirely your free choice</span>: nothing in the game
          requires it, and a burn is final. Burned tokens are destroyed and cannot be restored, refunded or returned,
          by The Wudlands or anyone else.
        </p>

        <p className={styles.body}>
          A burn <span className={styles.highlight}>may or may not be rewarded</span>: there is no promise of any
          reward and no right to one, and The Wudlands alone decides whether a burn earns anything, also for burns
          made before an account existed. Where it chooses to reward one, it may
          be with in-game coins, at a rate and within limits The Wudlands sets and may change at any time, such as a
          number of coins per WUD and a most per wallet and week. In-game coins are game items, not money: they have no monetary value, are not an investment, and
          cannot be exchanged back into WUD, any other token or any currency. The Wudlands may change, limit or end the
          reward at any time. Like other game data that is not on the blockchain,{" "}
          <span className={styles.highlight}>in-game coins may fade</span>: they may be deleted after a year without
          activity on the account, without refund (see 12).
        </p>
      </section>

    </div>
  );
}
