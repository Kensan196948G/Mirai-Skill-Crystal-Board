import { describe, expect, it } from 'vitest';
import { viewRectFor } from '../src/board/frame';

describe('盤を収める矩形', () => {
  it('狭い画面で書が開いていないときは、ドックの分を空ける', () => {
    expect(viewRectFor({ width: 390, height: 844, top: 100, panelOpen: false, panelTop: null })).toEqual({
      x: 0,
      y: 100,
      w: 390,
      h: 674,
    });
  });

  it('狭い画面で書が開いているときは、書の上端で止める', () => {
    // 以前は画面の 50%（422px）で止めていたため、書の上端（352px）より 70px 下まで盤が潜っていた
    expect(viewRectFor({ width: 390, height: 844, top: 100, panelOpen: true, panelTop: 352 })).toEqual({
      x: 0,
      y: 100,
      w: 390,
      h: 252,
    });
  });

  it('狭い画面で書の上端が盤の上端より上でも、高さは 80 を下回らない', () => {
    expect(viewRectFor({ width: 390, height: 320, top: 100, panelOpen: true, panelTop: 90 }).h).toBe(80);
  });

  it('広い画面では書の幅を除く', () => {
    expect(viewRectFor({ width: 1200, height: 800, top: 100, panelOpen: true, panelTop: 200 })).toEqual({
      x: 0,
      y: 100,
      w: 770,
      h: 620,
    });
    expect(viewRectFor({ width: 1200, height: 800, top: 100, panelOpen: false, panelTop: null }).w).toBe(1200);
  });
});
