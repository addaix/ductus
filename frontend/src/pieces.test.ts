import { describe, expect, it } from 'vitest'

import { piecesOf, textPieces, utf16IndexIn } from './pieces'

describe('piecesOf', () => {
  it('tiles the range and lists every covering item', () => {
    const a = { start: 0, end: 4 }
    const b = { start: 2, end: 6 }
    const got = piecesOf([a, b], 0, 8).map((p) => [p.start, p.end, p.covers.length])
    expect(got).toEqual([[0, 2, 1], [2, 4, 2], [4, 6, 1], [6, 8, 0]])
  })
  it('ignores empty items and is empty with nothing to cut', () => {
    expect(piecesOf([{ start: 3, end: 3 }])).toEqual([])
  })
  it('clips to the range', () => {
    expect(piecesOf([{ start: -5, end: 99 }], 0, 3).map((p) => [p.start, p.end])).toEqual([[0, 3]])
  })
})

describe('textPieces', () => {
  it('cuts by code point and never splits a surrogate pair', () => {
    const text = 'a😀b𝒳c'
    const got = textPieces(text, [{ start: 1, end: 3 }])
    expect(got.map((p) => p.text)).toEqual(['a', '😀b', '𝒳c'])
    expect(got.map((p) => p.covers.length)).toEqual([0, 1, 0])
  })
  it('utf16IndexIn is the identity without astral characters', () => {
    expect([0, 3].map(utf16IndexIn('café'))).toEqual([0, 3])
  })
})
