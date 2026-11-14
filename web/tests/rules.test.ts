import { describe, expect, it } from 'vitest';
import { titleOf, viewsFor } from '../src/rules';

describe('titleOf (SP-LT-03)', () => {
  it.each([[0, '見習い技師'], [59, '見習い技師'], [60, '一人前の技師'], [119, '一人前の技師'], [120, '熟練の技師'], [199, '熟練の技師'], [200, '名匠']])(
    '%i → %s', (n, t) => expect(titleOf(n)).toBe(t));
});

describe('viewsFor (DF-01: 役割で使える視点だけ)', () => {
  it('本人だけ', () => expect(viewsFor(['learner'])).toEqual(['young']));
  it('技術者（上司・専門者・管理者）', () => expect(viewsFor(['supervisor', 'expert', 'admin'])).toEqual(['vet']));
  it('経営・WG', () => expect(viewsFor(['exec'])).toEqual(['exec']));
  it('複数の役割は、すべて並べる', () => expect(viewsFor(['learner', 'expert', 'exec'])).toEqual(['young', 'vet', 'exec']));
});

describe('viewsFor: 管理者だけの人（レビュー M-3）', () => {
  it('管理者だけなら、管理の視点を1つ出す', () => expect(viewsFor(['admin'])).toEqual(['adm']));
  it('ほかの視点があれば、管理の視点は足さない', () => expect(viewsFor(['expert', 'admin'])).toEqual(['vet']));
});
