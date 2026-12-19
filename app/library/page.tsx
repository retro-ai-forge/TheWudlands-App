"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { PageVersionTag } from "../main/PageVersionTag";
import { useWallet } from "../main/WalletProvider";
import h from "@/app/styles/headings.module.css";
import { CoverMosaic, OpenCoverProvider, useHoldCard, type Cover } from "./CoverMosaic";
import GenreList, { STORY_TAGS_ANCHOR } from "./GenreList";
import Shelf from "./Shelf";
import styles from "./page.module.css";
import { Countdown, shortAddress, StateWord, storyCover, storyTitle, type StoryDoc } from "./StoryCover";
import Embers from "@/app/main/embers/Embers";

// A story stays open for 7 days from its last submission. Resubmitting a story
// refreshes lastUpdate on the backend, which restarts this countdown. Once it
// runs out the story is "pending": the backend refuses further resubmissions
// until it has been reviewed (see _REVIEW_WINDOW in backend/submission.py,
// which must match this value).
const REVIEW_WINDOW_MS = 7 * 24 * 60 * 60 * 1000;
const PENDING_COLOR = "#4aa85c";

interface ReviewEntry extends StoryDoc {
  lastUpdate?: string;
  status?: string;
  /** The picture its StoryInit names, in the review stage of the image store. */
  imageUrl?: string;
  /** How many warnings the story check gave; the warnings themselves are for
   * the author and reviewers only (GET .../story, checkWarnings). */
  warningCount?: number;
  /** It waits: JavaScript or something the platform can't play yet. */
  held?: boolean;
  /** It has its own JavaScript, or something the check reads as code. */
  hasCode?: boolean;
  /** It was submitted with a test party (TestCharacters): it can be played on the server. */
  hasTestParty?: boolean;
}

/** One warning of the story check (backend story_rules.finding). */
interface CheckWarning {
  place: string;
  line: number | null;
  kind: "code" | "unsupported" | "note";
  message: string;
}

/** One line of the public rejected list (twine_rejected - minimal fields only). */
interface RejectedEntry {
  address: string;
  storyId: string;
  title: string;
  author?: string | null;
  tier?: number | null;
  sceneCount?: number | null;
  reason: string;
  rejectedAt: string;
}

const gold = "var(--c-muted)";
const parchment = "var(--c-text)";
const mono = "'Courier New', Courier, monospace";

const moreBtn: React.CSSProperties = {
  marginTop: "0.3rem",
  background: "none",
  border: "none",
  padding: 0,
  cursor: "pointer",
  fontFamily: mono,
  color: gold,
  textTransform: "uppercase",
  letterSpacing: "0.1em",
  fontSize: "0.7rem",
};

/**
 * Rejected stories as plain text lines - folded by default, and each line's
 * reason folded again inside it. Uses native <details> so it needs no state.
 */
function RejectedList({ entries }: { entries: RejectedEntry[] }) {
  const summaryStyle: React.CSSProperties = { cursor: "pointer", listStyle: "revert" };
  return (
    <details style={{ marginTop: "2.5rem" }}>
      <summary
        style={{
          ...summaryStyle,
          // Same look as the section headings above.
          fontFamily: mono,
          fontSize: "1rem",
          letterSpacing: "0.2em",
          textTransform: "uppercase",
          color: "var(--c-accent)",
        }}
      >
        Returned to the Quill ({entries.length})
      </summary>
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          gap: "0.4rem",
          marginTop: "0.9rem",
          fontFamily: mono,
          fontSize: "0.85rem",
          color: parchment,
        }}
      >
        {entries.map((r) => {
          const parts = [
            r.title || "Untitled",
            r.author || null,
            shortAddress(r.address),
            r.tier != null ? `Tier ${r.tier}` : null,
            r.sceneCount != null ? `${r.sceneCount} scene${r.sceneCount === 1 ? "" : "s"}` : null,
          ].filter(Boolean);
          return (
            <details key={`${r.storyId}-${r.rejectedAt}`}>
              <summary style={summaryStyle}>{parts.join(" · ")}</summary>
              <p
                style={{
                  margin: "0.3rem 0 0.4rem 1.2rem",
                  color: gold,
                  whiteSpace: "pre-wrap",
                  wordBreak: "break-word",
                }}
              >
                {r.reason}
              </p>
            </details>
          );
        })}
      </div>
    </details>
  );
}

type ReviewOutcome = "approved" | "rejected";

// On the card's back, dark under them: the states' colours read on the cloth of
// a story without a picture too.
const toolsBox: React.CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: "0.7rem",
  padding: "0.7rem",
  border: `1px dashed ${gold}`,
  background: "rgba(var(--c-bg-rgb), 0.7)",
  cursor: "auto",
};
const actionRow: React.CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  gap: "0.5rem",
  fontFamily: mono,
  fontSize: "0.8rem",
  color: parchment,
};
const actionBtn = (accent: string): React.CSSProperties => ({
  background: "none",
  border: `1px solid ${accent}`,
  padding: "0.6rem 0.9rem",
  cursor: "pointer",
  fontFamily: mono,
  color: accent,
  textTransform: "uppercase",
  letterSpacing: "0.1em",
  fontSize: "0.7rem",
});
const REJECT_COLOR = "#d4a24a"; // yellow, like the last day of grace
const DELETE_COLOR = "#c55865";

// The buttons on one story, in this order: Approve (it goes live and can be
// played) and Reject with a reason - a reviewer's decision, which the backend
// only allows once the author can no longer change the story, i.e. after its 7
// days - and Delete: its author during the days of grace, an admin at any time
// (the backend checks both again). Delete removes only the submitted copy; the
// story stays in its author's editor and can be submitted again.
function ReviewActions({
  entry,
  reviewable,
  deletable,
  onDone,
  onDeleted,
}: {
  entry: ReviewEntry;
  reviewable: boolean;
  deletable: boolean;
  onDone: (outcome: ReviewOutcome) => void;
  onDeleted: () => void;
}) {
  const [mode, setMode] = useState<"idle" | "approve" | "reject" | "delete">("idle");
  // A question on the card keeps it open until it is answered or cancelled.
  useHoldCard(mode !== "idle");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  async function send(outcome: ReviewOutcome) {
    setBusy(true);
    setError(undefined);
    const path = `/api/auth/twine-reviews/${encodeURIComponent(entry.address)}/${encodeURIComponent(entry.storyId)}`;
    try {
      const res = await fetch(`${path}/${outcome === "approved" ? "approve" : "reject"}`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: outcome === "rejected" ? JSON.stringify({ reason: reason.trim() }) : undefined,
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(typeof data.detail === "string" ? data.detail : `Failed (${res.status})`);
      }
      onDone(outcome);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    setError(undefined);
    try {
      const res = await fetch(
        `/api/auth/twine-reviews/${encodeURIComponent(entry.address)}/${encodeURIComponent(entry.storyId)}`,
        { method: "DELETE", credentials: "include" }
      );
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(typeof data.detail === "string" ? data.detail : `Failed (${res.status})`);
      }
      onDeleted();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  // Reviewers get Approve and Reject only after the days of grace (their
  // section says why); Delete only its author in the days of grace and admins.
  if (!reviewable && !deletable) {
    return null;
  }

  return (
    <>
      {mode === "idle" && (
        <div style={actionRow}>
          {reviewable && (
            <button style={actionBtn(PENDING_COLOR)} onClick={() => setMode("approve")}>
              Approve
            </button>
          )}
          {reviewable && (
            <button style={actionBtn(REJECT_COLOR)} onClick={() => setMode("reject")}>
              Reject
            </button>
          )}
          {deletable && (
            <button style={actionBtn(DELETE_COLOR)} onClick={() => setMode("delete")}>
              Delete
            </button>
          )}
        </div>
      )}
      {mode === "delete" && (
        <div style={actionRow}>
          <span>Delete this submission? It leaves the list; the story stays in the editor and can be submitted again.</span>
          <button style={actionBtn(DELETE_COLOR)} disabled={busy} onClick={remove}>
            {busy ? "Deleting…" : "Yes, delete"}
          </button>
          <button style={actionBtn(gold)} disabled={busy} onClick={() => setMode("idle")}>
            Cancel
          </button>
        </div>
      )}
      {mode === "approve" && (
        <div style={actionRow}>
          <span>Make it live? Players can then play it, and its author can no longer change it.</span>
          <button style={actionBtn(PENDING_COLOR)} disabled={busy} onClick={() => send("approved")}>
            {busy ? "Approving…" : "Yes, approve"}
          </button>
          <button style={actionBtn(gold)} disabled={busy} onClick={() => setMode("idle")}>
            Cancel
          </button>
        </div>
      )}
      {mode === "reject" && (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
          <textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            maxLength={2000}
            rows={3}
            placeholder="Why is it rejected? The reason is shown publicly in the list of returned stories."
            style={{
              fontFamily: mono,
              // Below 16 px an iPhone zooms the page when the field is tapped.
              fontSize: "1rem",
              background: "var(--c-bg)",
              color: parchment,
              border: `1px solid ${gold}`,
              padding: "0.5rem",
              resize: "vertical",
            }}
          />
          <div style={actionRow}>
            <button
              style={actionBtn(REJECT_COLOR)}
              disabled={busy || !reason.trim()}
              onClick={() => send("rejected")}
            >
              {busy ? "Rejecting…" : "Reject story"}
            </button>
            <button style={actionBtn(gold)} disabled={busy} onClick={() => setMode("idle")}>
              Cancel
            </button>
          </div>
        </div>
      )}
      {error && <div style={{ ...actionRow, color: DELETE_COLOR }}>{error}</div>}
    </>
  );
}

// Reviewers open a submission in the story editor to test-play it: the editor
// keeps it as a local review copy (twinejs-integrated src/routes/review-load).
const editorLink: React.CSSProperties = {
  alignSelf: "flex-start",
  fontFamily: mono,
  color: gold,
  fontSize: "0.8rem",
  letterSpacing: "0.08em",
  textTransform: "uppercase",
  textDecoration: "none",
};

const waitColor = "#d08a3a";
const noteColor = "var(--c-text-3)";
const checkLine: React.CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  gap: "0.35rem 0.9rem",
  fontFamily: mono,
  fontSize: "0.75rem",
  letterSpacing: "0.04em",
};
const warningList: React.CSSProperties = {
  margin: 0,
  paddingLeft: "1.1rem",
  fontFamily: mono,
  fontSize: "0.75rem",
  lineHeight: 1.5,
  color: parchment,
};

// What the story check said, for everyone: whether the story waits and how
// many warnings it got (the warnings themselves are in WarningsPanel).
function CheckSummary({ entry }: { entry: ReviewEntry }) {
  const count = entry.warningCount ?? 0;
  if (!entry.held && count === 0) return null;
  return (
    <div style={checkLine}>
      {entry.held && (
        <span
          style={{ color: waitColor }}
          title="It uses JavaScript or something the platform can't play yet, so it can't be approved until there are rules for that."
        >
          ⏳ Waits for rules{entry.hasCode ? " · uses JavaScript" : ""}
        </span>
      )}
      {count > 0 && (
        <span style={{ color: noteColor }}>
          {count} warning{count === 1 ? "" : "s"}
        </span>
      )}
    </div>
  );
}

function warningWhere(w: CheckWarning): string {
  if (!w.place) return "";
  return w.line ? `${w.place}, line ${w.line}: ` : `${w.place}: `;
}

// Reviewers only: today's story check on the submission - what keeps it from
// going live, then the notes. Loaded when opened (it reads the whole story).
function WarningsPanel({ entry }: { entry: ReviewEntry }) {
  const [open, setOpen] = useState(false);
  const [warnings, setWarnings] = useState<CheckWarning[] | null>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const [error, setError] = useState<string>();

  async function toggle() {
    const next = !open;
    setOpen(next);
    if (!next || warnings) return;
    setError(undefined);
    try {
      const res = await fetch(
        `/api/auth/twine-reviews/${encodeURIComponent(entry.address)}/${encodeURIComponent(entry.storyId)}/story`,
        { credentials: "include" }
      );
      if (!res.ok) throw new Error(`Failed (${res.status})`);
      const data = await res.json();
      setWarnings(Array.isArray(data.checkWarnings) ? data.checkWarnings : []);
      setProblems(Array.isArray(data.checkProblems) ? data.checkProblems : []);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  const count = entry.warningCount ?? 0;
  if (count === 0 && !entry.held) return null;
  const waiting = (warnings || []).filter((w) => w.kind !== "note");
  const notes = (warnings || []).filter((w) => w.kind === "note");
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "0.4rem" }}>
      <button style={{ ...moreBtn, alignSelf: "flex-start" }} onClick={toggle}>
        {open ? "Hide warnings ▲" : `Show warnings (${count}) ▾`}
      </button>
      {open && error && <span style={{ color: waitColor, fontFamily: mono, fontSize: "0.75rem" }}>{error}</span>}
      {open && warnings && (
        <>
          {problems.length > 0 && (
            <>
              <span style={{ ...checkLine, color: "#b8392f" }}>Refused by today&apos;s check (fix with Save review)</span>
              <ul style={warningList}>
                {problems.map((p, i) => (
                  <li key={`p${i}`}>{p}</li>
                ))}
              </ul>
            </>
          )}
          {waiting.length > 0 && (
            <>
              <span style={{ ...checkLine, color: waitColor }}>Keeps it waiting</span>
              <ul style={warningList}>
                {waiting.map((w, i) => (
                  <li key={`w${i}`}>
                    {warningWhere(w)}
                    {w.message}
                  </li>
                ))}
              </ul>
            </>
          )}
          {notes.length > 0 && (
            <>
              <span style={{ ...checkLine, color: noteColor }}>Notes for the reviewer</span>
              <ul style={warningList}>
                {notes.map((w, i) => (
                  <li key={`n${i}`}>
                    {warningWhere(w)}
                    {w.message}
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </div>
  );
}

// A test run of the submission on the server (app/tale): the test party plays it
// as players would get it, with no effects. Its author plays it in the 7 days of
// grace, while they may still change it; after them only the reviewers do
// (backend test_runs._may_start). Without a test party (a TestCharacters scene
// stored with the submission) there is none, and the card says who adds one:
// the author by resubmitting in the 7 days, a reviewer after them with Save review.
function PlayOnServer({
  entry,
  mine,
  reviewer,
  graceOver,
}: {
  entry: ReviewEntry;
  mine: boolean;
  reviewer: boolean;
  /** Its 7 days of grace are over: it waits for the reviewers. */
  graceOver: boolean;
}) {
  if (!reviewer && graceOver) {
    return (
      <span style={{ ...checkLine, color: noteColor }}>
        The 7 days of grace are over: only the reviewers play it on the server now
      </span>
    );
  }
  if (!entry.hasTestParty) {
    return (
      <span style={{ ...checkLine, color: noteColor }}>
        {mine && !graceOver
          ? "Add a TestCharacters scene and resubmit to play it on the server"
          : graceOver
            ? "No test party: add a TestCharacters scene with Save review to play it on the server"
            : "No test party yet: after the 7 days, add a TestCharacters scene with Save review to play it on the server"}
      </span>
    );
  }
  return (
    <Link
      href={`/tale/test/${encodeURIComponent(entry.address)}/${encodeURIComponent(entry.storyId)}`}
      style={editorLink}
    >
      Play on server ▸
    </Link>
  );
}

// When a story's days of grace are over (ms), counted from its last submission.
function graceEnd(entry: ReviewEntry): number | null {
  return entry.lastUpdate ? new Date(entry.lastUpdate).getTime() + REVIEW_WINDOW_MS : null;
}

// The end of a press card's back: what the story check said, a reviewer's way
// into the editor, Play on server for its author and the reviewers, and the
// buttons its viewer may use.
function PressTools({
  entry,
  reviewer,
  mine,
  reviewable,
  deletable,
  onReviewed,
  onDeleted,
}: {
  entry: ReviewEntry;
  reviewer: boolean;
  /** The signed-in wallet wrote it. */
  mine: boolean;
  reviewable: boolean;
  deletable: boolean;
  onReviewed: (outcome: ReviewOutcome) => void;
  onDeleted: () => void;
}) {
  return (
    <>
      <CheckSummary entry={entry} />
      {(reviewer || mine || deletable) && (
        // A tap beside a button must not close the card (CoverMosaic).
        <div style={toolsBox} data-keep-open>
          {(reviewer || mine) && (
            <PlayOnServer entry={entry} mine={mine} reviewer={reviewer} graceOver={reviewable} />
          )}
          {reviewer && (
            <>
              <a
                href={`/twine/#/review/${encodeURIComponent(entry.address)}/${encodeURIComponent(entry.storyId)}`}
                target="_blank"
                rel="noopener noreferrer"
                style={editorLink}
              >
                Open in editor to test-play ↗
              </a>
              <WarningsPanel entry={entry} />
            </>
          )}
          <ReviewActions
            entry={entry}
            reviewable={reviewer && reviewable}
            deletable={deletable}
            onDone={onReviewed}
            onDeleted={onDeleted}
          />
        </div>
      )}
    </>
  );
}

export default function ReviewStatus() {
  const [entries, setEntries] = useState<ReviewEntry[] | null>(null);
  const [rejected, setRejected] = useState<RejectedEntry[]>([]);
  const [error, setError] = useState<string>();
  const [now, setNow] = useState(() => Date.now());
  const { verified } = useWallet();
  const [reviewer, setReviewer] = useState(false);
  const [admin, setAdmin] = useState(false);
  // The signed-in wallet: its own submissions get a Delete button in their days of grace.
  const [me, setMe] = useState<string>();
  const [notice, setNotice] = useState<string>();
  // Bumped after a rejection, so the returned list loads again.
  const [rejectedVersion, setRejectedVersion] = useState(0);

  // An approved or rejected story leaves the queue at once.
  function handleReviewed(entry: ReviewEntry, outcome: ReviewOutcome) {
    const title = storyTitle(entry);
    setEntries((prev) =>
      prev ? prev.filter((e) => !(e.address === entry.address && e.storyId === entry.storyId)) : prev
    );
    setNotice(
      outcome === "approved"
        ? `"${title}" is approved and live: players can play it now.`
        : `"${title}" was rejected and returned to its author.`
    );
    if (outcome === "rejected") setRejectedVersion((v) => v + 1);
  }

  function handleDeleted(entry: ReviewEntry) {
    const title = storyTitle(entry);
    setEntries((prev) =>
      prev ? prev.filter((e) => !(e.address === entry.address && e.storyId === entry.storyId)) : prev
    );
    setNotice(`"${title}" was deleted from the list.`);
  }

  // Reviewer tools only show for reviewers; the backend checks the role again.
  // Logged out there are no roles to ask for (the request would only fail).
  useEffect(() => {
    if (!verified) {
      setReviewer(false);
      setAdmin(false);
      setMe(undefined);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch("/api/auth/me/roles", { credentials: "include" });
        if (!cancelled && res.ok) {
          const granted = await res.json();
          setReviewer(granted.reviewer === true);
          setAdmin(granted.admin === true);
          if (typeof granted.address === "string") setMe(granted.address);
        }
      } catch {
        /* signed out or offline: no reviewer tools */
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [verified]);

  // The covers count down on their own; the page only wakes when the next
  // story's days of grace run out, to move it before the reviewers.
  useEffect(() => {
    const next = Math.min(...(entries ?? []).map((e) => graceEnd(e) ?? Infinity).filter((end) => end > now));
    if (!Number.isFinite(next)) return;
    const id = setTimeout(() => setNow(Date.now()), Math.max(0, next - Date.now()) + 50);
    return () => clearTimeout(id);
  }, [entries, now]);

  // The genre list appears once the queue has loaded, after the browser has
  // already looked for a #story-tags target: scroll to it then.
  const loaded = entries !== null;
  useEffect(() => {
    if (loaded && window.location.hash === `#${STORY_TAGS_ANCHOR}`) {
      document.getElementById(STORY_TAGS_ANCHOR)?.scrollIntoView();
    }
  }, [loaded]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch("/api/auth/twine-reviews");
        if (cancelled) return;
        if (!res.ok) throw new Error(`Failed to load (${res.status})`);
        setEntries(await res.json());
      } catch (e) {
        if (!cancelled) setError((e as Error).message);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  // Loaded separately so a failure here never hides the review queue itself.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch("/api/auth/twine-rejected");
        if (!cancelled && res.ok) setRejected(await res.json());
      } catch {
        /* the rejected list is optional - leave it empty */
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [rejectedVersion]);

  return (
    <div className={styles.page}>
      <Embers />
      <section style={{ maxWidth: "800px", margin: "0 auto" }}>
        <OpenCoverProvider>
        {/* The header bar already names the page (as on the Guide): the headline is for screen readers. */}
        <h1 className={h.visuallyHidden}>Library</h1>
        <h2 className={h.section} style={{ marginTop: 0 }}>On the shelf</h2>
        <Shelf />
        <h2 className={h.section}>At the press</h2>
        <p style={{ fontFamily: mono, color: "var(--c-text-2)", fontSize: "0.95rem", lineHeight: 1.7, marginBottom: "1.5rem" }}>
          Herein lie all tales submitted for judgement. Each is granted seven days&rsquo; grace — revise as you will, and the hourglass turns anew. When the last grain falls, the tale passes to the reviewers.
          {entries !== null && entries.length > 0 && " Tap a cover to turn it."}
        </p>

        {error && <p style={{ fontFamily: mono, color: "#c55865" }}>{error}</p>}
        {notice && <p style={{ fontFamily: mono, color: PENDING_COLOR, fontSize: "0.9rem" }}>{notice}</p>}

        {!error && entries === null && (
          <p style={{ fontFamily: mono, color: parchment }}>Loading…</p>
        )}

        {entries !== null && entries.length === 0 && (
          <p style={{ fontFamily: mono, color: parchment, fontStyle: "italic" }}>
            No stories submitted for review yet.
          </p>
        )}

        {entries !== null && entries.length > 0 && (() => {
          // Split on the same rule the backend locks on: once its seven days have
          // run out, a story is listed before the reviewers.
          const rows = entries.map((entry) => ({ entry, end: graceEnd(entry) }));
          type Row = (typeof rows)[number];
          const waiting = ({ end }: Row) => end !== null && end <= now;
          // Shortest time left first. Before the reviewers that puts the story
          // waiting longest on top; entries without a date sink to the end.
          const byEnd = (a: Row, b: Row) => (a.end ?? Infinity) - (b.end ?? Infinity);
          const cover = (row: Row): Cover => {
            const { entry, end } = row;
            const inReview = waiting(row);
            const timeLeft = !inReview && end !== null ? <Countdown end={end} /> : null;
            return storyCover(entry, {
              picture: entry.imageUrl,
              status: inReview ? "before the reviewers" : "in its days of grace",
              stamp: inReview ? "Before the reviewers" : "Days of grace",
              top: inReview ? <StateWord>In review</StateWord> : timeLeft,
              facts: timeLeft ? [["Time left", timeLeft]] : [],
              more: (
                <PressTools
                  entry={entry}
                  reviewer={reviewer}
                  mine={me !== undefined && me === entry.address}
                  reviewable={inReview}
                  deletable={admin || (me !== undefined && me === entry.address && !inReview)}
                  onReviewed={(outcome) => handleReviewed(entry, outcome)}
                  onDeleted={() => handleDeleted(entry)}
                />
              ),
            });
          };
          const grace = rows.filter((r) => !waiting(r)).sort(byEnd);
          const review = rows.filter(waiting).sort(byEnd);
          // The press in its own order: those in their days of grace first, then
          // those before the reviewers (strategy paper, Library).
          return (
            <>
              {grace.length > 0 && (
                <>
                  <h3 className={h.sub} style={{ marginTop: 0 }}>Days of Grace</h3>
                  <CoverMosaic covers={grace.map(cover)} />
                </>
              )}
              {review.length > 0 && (
                <>
                  <h3 className={h.sub} style={grace.length === 0 ? { marginTop: 0 } : undefined}>Before the Reviewers</h3>
                  <CoverMosaic covers={review.map(cover)} invite={false} />
                </>
              )}
            </>
          );
        })()}

        {rejected.length > 0 && <RejectedList entries={rejected} />}

        {entries !== null && <GenreList />}

        <div style={{ marginTop: "2.5rem" }}>
          <Link
            href="/create"
            style={{
              fontFamily: mono,
              color: gold,
              textDecoration: "none",
              letterSpacing: "0.12em",
              textTransform: "uppercase",
              fontSize: "0.85rem",
            }}
          >
            &larr; Back to Create
          </Link>
        </div>
        </OpenCoverProvider>
      </section>
      <PageVersionTag />
    </div>
  );
}
