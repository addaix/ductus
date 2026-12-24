import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { LIMITS } from './generated/limits'
import { labelText, limitsPanel, verdictPanel } from './panels'
import type { State } from './state'

/** Enough of a page to read what a panel says: elements that only keep their children. */
class FakeElement {
  children: Array<FakeElement | string> = []
  setAttribute() {}
  append(...children: Array<FakeElement | string>) {
    this.children.push(...children)
  }
  get textContent(): string {
    return this.children.map((c) => (typeof c === 'string' ? c : c.textContent)).join('')
  }
}

beforeEach(() => {
  vi.stubGlobal('document', { createElement: () => new FakeElement() })
})
afterEach(() => {
  vi.unstubAllGlobals()
})

/** What the verdict says about a text with this label and this many findings. */
const verdict = (label: string, findings: number) =>
  verdictPanel({
    status: 'ready',
    report: { document: { label, lean: 0, strength: 0 }, segments: [], segmenter: 'paragraph', n_chars: 10 },
    signals: Array.from({ length: findings }, () => ({})),
    documentUnverified: false,
  } as unknown as State).textContent

describe('labelText', () => {
  it('says that nothing matched only when nothing did', () => {
    expect(labelText('no-evidence', 0)).toMatch(/^None of the checks matched/)
    expect(labelText('no-evidence', 1)).toMatch(/1 finding, listed below.*do not add up to a label/)
    expect(labelText('no-evidence', 3)).toMatch(/3 findings, listed below/)
  })
  it('keeps the sentence of every other label, whatever was found', () => {
    expect(labelText('leans-machine', 2)).toBe(labelText('leans-machine', 0))
    expect(labelText('a-label-from-a-newer-server', 1)).toBe('a-label-from-a-newer-server')
  })
})

describe('the verdict panel', () => {
  it('never says that nothing was found above a list of findings', () => {
    expect(verdict('no-evidence', 3)).toMatch(/^no label.*3 findings, listed below/)
    expect(verdict('no-evidence', 3)).not.toMatch(/no evidence|nothing|none of/i)
  })
  it('says that finding nothing is a weak result', () => {
    expect(verdict('no-evidence', 0)).toMatch(/^no evidence.*None of the checks matched/)
    expect(verdict('no-evidence', 0)).toContain('Finding nothing is a weak result')
    expect(verdict('no-evidence', 3)).not.toContain('Finding nothing')
  })
})

it('gives the measured rate for sentences', () => {
  expect(limitsPanel(null).textContent).toContain(`${LIMITS.sentenceFalseFlagRange} of human-written sentences`)
})
