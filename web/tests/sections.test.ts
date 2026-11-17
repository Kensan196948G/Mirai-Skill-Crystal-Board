import { describe, expect, it } from 'vitest';
import type { Board } from '../src/api';
import { areasForSection, defaultSection, filterFields } from '../src/board/sections';

const board = {
  version: { no: 1, status: 'published', note: 'x', published_at: null },
  areas: [
    { id: 'seko', name: '施工管理', alias: '築の領域', color: '#f3b450', center_deg: -135 },
    { id: 'sekkei', name: '設計・解析', alias: '理の領域', color: '#7cc0ff', center_deg: -45 },
  ],
  sections: [
    { id: 'seko', name: '施工本部', color: '#f3b450', sort: 1 },
    { id: 'gijutsu', name: '技術本部', color: '#7cc0ff', sort: 2 },
  ],
  fields: [
    { id: 'concrete', area_id: 'seko', name: 'コンクリート施工', sort: 0, section_ids: ['seko'], primary_section_id: 'seko', crystals: [] },
    { id: 'kozo', area_id: 'sekkei', name: '構造計算', sort: 1, section_ids: ['gijutsu'], primary_section_id: 'gijutsu', crystals: [] },
  ],
} as Board;

describe('面（本部）の切替', () => {
  it('filters fields by the selected section', () => {
    expect(filterFields(board, 'seko').map((f) => f.id)).toEqual(['concrete']);
    expect(filterFields(board, 'gijutsu').map((f) => f.id)).toEqual(['kozo']);
  });
  it('keeps every field when no section is selected', () => {
    expect(filterFields(board, null).map((f) => f.id)).toEqual(['concrete', 'kozo']);
  });
  it('defaults to the first section', () => {
    expect(defaultSection(board)).toBe('seko');
    expect(defaultSection({ ...board, fields: [] })).toBe('seko');
  });
});

describe('本部タブごとの領域', () => {
  it('shows only the areas that have fields of the selected section', () => {
    expect(areasForSection(board, 'seko').map((a) => a.id)).toEqual(['seko']);
    expect(areasForSection(board, 'gijutsu').map((a) => a.id)).toEqual(['sekkei']);
  });
  it('keeps every area when no section is selected', () => {
    expect(areasForSection(board, null).map((a) => a.id)).toEqual(['seko', 'sekkei']);
  });
});
