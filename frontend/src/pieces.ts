/**
 * Cut a text at every span boundary, so each piece knows every finding covering it.
 *
 * This module is deliberately not about machine-written text. It is the part of a
 * report viewer that is the same for any tool reporting findings anchored to exact
 * characters (a `start`, an `end`, a payload): code-point offsets to UTF-16 indices
 * in one pass, and the cutting. It imports nothing and makes no paint decision —
 * what a piece looks like stays with the host. Overlapping findings need neither
 * nested markup nor a separate lane: a piece simply lists everything that covers it.
 *
 * Kept free of any package import so it can be lifted into its own package as is.
 */

/** Anything anchored to `[start, end)`; the rest of the payload is the host's. */
export interface Anchored {
  start: number
  end: number
}

/** A maximal run of text covered by the same set of findings. */
export interface Piece<T extends Anchored = Anchored> {
  start: number
  end: number
  /** Every item covering this piece, in input order. Empty for uncovered text. */
  covers: T[]
}

/** A function from a code-point offset into one text to a UTF-16 index in it. */
export type IndexOf = (offset: number) => number

/** Any UTF-16 high surrogate: the text holds at least one astral character. */
const HIGH_SURROGATE = /[\uD800-\uDBFF]/

/**
 * Python code-point offset → JavaScript UTF-16 index, for one exact text.
 *
 * Text with no astral character — nearly all of it — needs no table: the two counts
 * agree. Otherwise one pass records the UTF-16 index at which each code point starts.
 * An offset outside the text clamps to its nearest end rather than inventing an index.
 */
export function utf16IndexIn(text: string): IndexOf {
  if (!HIGH_SURROGATE.test(text)) return (offset) => Math.max(0, Math.min(offset, text.length))
  const unitAt: number[] = []
  let units = 0
  for (const char of text) {
    unitAt.push(units)
    units += char.length
  }
  unitAt.push(units)
  const last = unitAt.length - 1
  return (offset) => unitAt[Math.max(0, Math.min(offset, last))]!
}

/**
 * Cut `[lo, hi)` at every boundary of `items`.
 *
 * Pieces tile the range with no gap and no overlap, in order. Items are clipped to the
 * range; empty or inverted ones are ignored. `lo`/`hi` default to the extent of the
 * items; pass them (e.g. `0` and the text length) to also get the uncovered text.
 *
 * @example
 * piecesOf([{start: 0, end: 4}, {start: 2, end: 6}], 0, 8).map(p => [p.start, p.end, p.covers.length])
 * // [[0,2,1],[2,4,2],[4,6,1],[6,8,0]]
 */
export function piecesOf<T extends Anchored>(items: readonly T[], lo?: number, hi?: number): Piece<T>[] {
  const live = items.filter((i) => i.end > i.start)
  if (live.length === 0 && (lo === undefined || hi === undefined)) return []
  const from = lo ?? Math.min(...live.map((i) => i.start))
  const to = hi ?? Math.max(...live.map((i) => i.end))
  const cuts = new Set<number>([from, to])
  for (const i of live) {
    if (i.start > from && i.start < to) cuts.add(i.start)
    if (i.end > from && i.end < to) cuts.add(i.end)
  }
  const edges = [...cuts].sort((a, b) => a - b)
  const out: Piece<T>[] = []
  for (let k = 0; k + 1 < edges.length; k++) {
    const start = edges[k]!
    const end = edges[k + 1]!
    out.push({ start, end, covers: live.filter((i) => i.start <= start && i.end >= end) })
  }
  return out
}

/**
 * Pieces of a text from findings whose offsets are Python code points.
 *
 * Each piece is expressed in UTF-16 indices into `text`, ready to `slice`, and carries
 * its `text`. The conversion is done once, for the whole text.
 */
export function textPieces<T extends Anchored>(
  text: string,
  items: readonly T[],
): (Piece<T> & { text: string })[] {
  const at = utf16IndexIn(text)
  const converted = items.map((i) => ({ ...i, start: at(i.start), end: at(i.end) }))
  return piecesOf(converted, 0, text.length).map((p) => ({
    ...p,
    covers: p.covers.map((c) => items[converted.indexOf(c)]!),
    text: text.slice(p.start, p.end),
  }))
}
