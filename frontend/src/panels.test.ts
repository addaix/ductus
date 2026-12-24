import { describe, expect, it } from 'vitest'

import { labelText } from './panels'

describe('labelText', () => {
  it('says that nothing matched only when nothing did', () => {
    expect(labelText('no-evidence', 0)).toMatch(/^None of the checks matched/)
    expect(labelText('no-evidence', 1)).toMatch(/1 finding, listed below.*too little for a label/)
    expect(labelText('no-evidence', 3)).toMatch(/3 findings, listed below/)
  })
  it('keeps the sentence of every other label, whatever was found', () => {
    expect(labelText('leans-machine', 2)).toBe(labelText('leans-machine', 0))
    expect(labelText('a-label-from-a-newer-server', 1)).toBe('a-label-from-a-newer-server')
  })
})
