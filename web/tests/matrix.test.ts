import { describe, expect, it } from 'vitest';
import { cellAria, cellText } from '../src/board/matrix';

describe('見取り図の集計セル', () => {
  it('人数があれば名数で示す', () => {
    expect(cellText({ people: 4 })).toBe('4名');
  });

  it('少人数は — で示す', () => {
    expect(cellText({ people: null, suppressed: true })).toBe('—');
  });

  it('セルが無いときも — で示す', () => {
    expect(cellText(undefined)).toBe('—');
  });

  it('読み上げは、少人数で隠した理由を言う', () => {
    expect(cellAria('施工本部', 'Lv1 基本', { people: null, suppressed: true })).toContain('少人数のため非表示');
    expect(cellAria('施工本部', 'Lv1 基本', { people: 2 })).toBe('施工本部、Lv1 基本、2名');
  });
});
