/**
 * Server offsets → editor positions, for one exact text.
 *
 * `ductus` is Python, and a Python string is indexed by **code point**: every `Span`
 * it reports counts characters that way. A JavaScript string — and so ProseMirror —
 * counts **UTF-16 code units**, in which every character outside the Basic
 * Multilingual Plane (emoji, many CJK ideographs, mathematical letters) takes two.
 * Treating one count as the other shifts every finding after the first such
 * character by one per character, and can put a highlight boundary in the middle of
 * a surrogate pair (issue #11).
 *
 * The mapping is a property of the text, so it is built from the text the report was
 * computed against — at the one instant, in `track`, when that text and the editor's
 * text are the same. Every later edit moves positions through ProseMirror's own
 * `Mapping`, which already speaks UTF-16, so nothing after this needs converting.
 */

import { utf16IndexIn } from './pieces'

/** Plain-text UTF-16 index → ProseMirror position. The one wrapper node costs 1. */
const WRAPPER = 1

/**
 * A function from a Python code-point offset into `text` to a ProseMirror position.
 *
 * The conversion itself is the shared `utf16IndexIn` (see `pieces.ts`); this only adds
 * the wrapper node's cost.
 */
export function positionsIn(text: string): (offset: number) => number {
  const indexOf = utf16IndexIn(text)
  return (offset) => indexOf(offset) + WRAPPER
}
