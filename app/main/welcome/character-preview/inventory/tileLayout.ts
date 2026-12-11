// Pixel sizes the item grids and packed rows lay their tiles out by.
// Matches .itemGridCell's own width/height in CharacterTabs.module.css -
// kept in sync by hand (CSS modules give no clean way to read a class's
// computed size before layout). Used only as ItemGrid's height floor
// before its own measurement effect has run, and again as a lower bound
// afterward so a very cramped viewport still shows at least one full row
// instead of clipping it.
export const ITEM_TILE_PX = 100;

// A native horizontal scrollbar's own rough thickness - the icon grid's
// scroll container is deliberately let run this much further down than
// it strictly needs to (see ItemGrid's measure()), so the scrollbar track
// itself lands underneath the page's fixed bottom bar (already stacked
// above it, z-index 5) and is visually covered by it, rather than sitting
// in a visible gap right above it. Doesn't add an extra icon row - the
// grid's own row tracks are still whole 64px multiples; this slack is
// just blank space below the last row.
export const SCROLLBAR_OVERLAP_PX = 18;

// Matches .packedItemsRow's own CSS `gap: 0.2rem` - PackedItemsRow's own
// row-count math needs this in px to convert a target pixel budget into a
// whole number of tile rows.
export const PACKED_ROW_GAP_PX = 3.2;

// ItemGrid fills rows at least this many tiles wide before it starts
// stacking tiles in columns; .itemGrid/.itemGridRow's padding-left (0.4rem).
export const MIN_GRID_COLUMNS = 3;

export const GRID_PADDING_LEFT_PX = 6.4;

// Small breathing room the backpack popup's own card - and its packed
// item matrix - leave above the fixed footer bar, so the footer always
// stays fully visible below the popup (no vertical scroll; the card's
// own max-height and the matrix's own row count both target this same
// footer-aware ceiling).
export const CARD_FOOTER_MARGIN_PX = 8;

// For the backpack item popup (see PackedItemsRow's measure() below):
// rows are maximised first; the icon keeps a steady CONTAINER_ICON_PX
// (the same size an empty container shows - see .backpackPopupCard >
// .itemPopupImg in CharacterTabs.module.css) and only shrinks below it
// once the rows need that space, capped at the card's own client width
// (the icon is square, so it never overflows sideways).
// ICON_MIN_VISIBLE_PX is the floor below which the icon is hidden
// entirely rather than rendered as a tiny unrecognisable sliver.
export const CONTAINER_ICON_PX = 140;

export const ICON_MIN_VISIBLE_PX = 48;
