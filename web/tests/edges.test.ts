import { describe, expect, it } from 'vitest';
import type { Board } from '../src/api';
import { isNear, prerequisiteEdges } from '../src/board/edges';

const c = (id: string, requires: string[] = []) => ({
  id, name: id, learn: '', deep: false, origin: 'normal', state: 'normal' as const,
  sort: 0, stage: null, requires, light: null, pending: false,
});
const board = {
  version: { no: 1, status: 'published', note: '', published_at: null },
  areas: [],
  sections: [],
  fields: [{
    id: 'f', area_id: 'a', name: 'x', sort: 0, section_ids: [], primary_section_id: null,
    crystals: [c('a'), c('b', ['a']), c('c', ['a', 'b'])],
  }],
} as Board;

describe('前提の辺', () => {
  it('collects edges from requires', () => {
    expect(prerequisiteEdges(board)).toEqual([
      { from: 'a', to: 'b' },
      { from: 'a', to: 'c' },
      { from: 'b', to: 'c' },
    ]);
  });
  it('marks only the edges that touch the selected crystal', () => {
    expect(isNear({ from: 'a', to: 'b' }, 'a')).toBe(true);
    expect(isNear({ from: 'a', to: 'b' }, 'c')).toBe(false);
    expect(isNear({ from: 'a', to: 'b' }, null)).toBe(false);
  });
});
