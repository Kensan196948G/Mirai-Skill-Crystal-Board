// スフィア盤の幾何（面＝角度、深さ＝層）の試験。DOM を使わず、純関数だけを確かめる。
import { describe, expect, it } from 'vitest';
import {
  CX,
  CY,
  LAYER_GAP,
  LAYER_R,
  R_TOP,
  SQUASH,
  depthOf,
  lockedNow,
  project,
  sphereLayout,
  type SphereBoard,
  type SphereCrystal,
  type SphereField,
  type SphereSection,
} from '../src/board/sphere';

const sec = (id: string, sort: number, color = '#7cc0ff'): SphereSection => ({ id, name: `部門${id}`, color, sort });

const cr = (id: string, o: Partial<SphereCrystal> = {}): SphereCrystal => ({
  id,
  name: `技${id}`,
  stage: 1,
  requires: [],
  light: null,
  pending: false,
  state: 'normal',
  ...o,
});
const field = (id: string, section_ids: string[], crystals: SphereCrystal[], sort = 0): SphereField => ({
  id,
  name: `分野${id}`,
  sort,
  section_ids,
  crystals,
});
const board = (sections: SphereSection[], fields: SphereField[]): SphereBoard => ({ sections, fields });

const FOUR = [sec('s1', 0, '#7cc0ff'), sec('s2', 1, '#d99bff'), sec('s3', 2, '#f3b450'), sec('s4', 3, '#e8f0ff')];

describe('project（楕円の盤への投影）', () => {
  it('x は半径そのまま、y は SQUASH 倍に潰す', () => {
    const p = project(R_TOP, 0, 0);
    expect(p.x).toBeCloseTo(CX + R_TOP, 6);
    expect(p.y).toBeCloseTo(CY, 6);
    expect(project(0, 123, 0)).toEqual({ x: CX, y: CY });
    const down = project(R_TOP, 90, 0);
    expect(down.x).toBeCloseTo(CX, 6);
    expect(down.y).toBeCloseTo(CY + R_TOP * SQUASH, 6);
    expect(project(R_TOP, 270, 0).y).toBeCloseTo(CY - R_TOP * SQUASH, 6);
  });
  it('depth が 1 増えるごとに LAYER_GAP だけ下がる', () => {
    const a = project(300, 40, 0);
    const b = project(300, 40, 2);
    expect(b.x).toBeCloseTo(a.x, 6);
    expect(b.y).toBeCloseTo(a.y + 2 * LAYER_GAP, 6);
  });
});

describe('depthOf（段階＝深さ）', () => {
  it('段階があればその値、無ければ Lv1', () => {
    expect(depthOf({ stage: 1 })).toBe(1);
    expect(depthOf({ stage: 3 })).toBe(3);
    expect(depthOf({ stage: 4 })).toBe(4);
    expect(depthOf({ stage: null })).toBe(1);
  });
});

describe('部門のセクター', () => {
  it('4 本部が -180° から 90°ずつ、mid は中央', () => {
    const r = sphereLayout(board(FOUR, []), null);
    expect(r.sectors.map((s) => [s.a0, s.a1])).toEqual([
      [-180, -90],
      [-90, 0],
      [0, 90],
      [90, 180],
    ]);
    expect(r.sectors.map((s) => s.mid)).toEqual([-135, -45, 45, 135]);
    expect(r.sectors.map((s) => s.sectionId)).toEqual(['s1', 's2', 's3', 's4']);
    expect(r.sectors.map((s) => s.color)).toEqual(['#7cc0ff', '#d99bff', '#f3b450', '#e8f0ff']);
  });
  it('層の中心 y は Lv1 が CY、以下 LAYER_GAP ずつ', () => {
    const r = sphereLayout(board(FOUR, []), null);
    expect(r.layerY).toEqual([0, CY, CY + LAYER_GAP, CY + 2 * LAYER_GAP, CY + 3 * LAYER_GAP]);
    expect(r.layerY[1]).toBe(CY);
    expect(LAYER_R).toEqual([0, 560, 470, 380, 290]);
  });
});

describe('Lv1 の結晶の配置', () => {
  const b = board(FOUR, [
    field('f1', ['s1'], [cr('a', { stage: 1 }), cr('b', { stage: 1 })]),
    field('f2', ['s3'], [cr('c', { stage: 1 })]),
    // 段階が未設定でも Lv1 に置く（勝手に深くしない）
    field('f3', ['s1'], [cr('d', { stage: null })]),
  ]);

  it('Lv1 は自分のセクターの中に置く', () => {
    const { nodes } = sphereLayout(b, null);
    expect([...nodes.keys()].sort()).toEqual(['a', 'b', 'c', 'd']);
    const s1 = nodes.get('a')!;
    expect(s1.sectionId).toBe('s1');
    expect(s1.depth).toBe(1);
    const sector = sphereLayout(b, null).sectors[0]!;
    for (const id of ['a', 'b', 'd']) {
      const n = nodes.get(id)!;
      expect(n.angle).toBeGreaterThanOrEqual(sector.a0);
      expect(n.angle).toBeLessThanOrEqual(sector.a1);
      expect(n.sectionId).toBe('s1');
    }
    expect(nodes.get('c')!.sectionId).toBe('s3');
    expect(nodes.get('d')!.depth).toBe(1);
  });

  it('半径は 0.50R / 0.74R / 0.92R を繰り返す', () => {
    const { nodes } = sphereLayout(b, null);
    const two = [nodes.get('a')!, nodes.get('b')!].map((n) => n.radius / R_TOP).sort((p, q) => p - q);
    expect(two[0]).toBeCloseTo(0.5, 6);
    expect(two[1]).toBeCloseTo(0.74, 6);
  });

  it('同じ分野の中で角度は等分（重ならない）', () => {
    const wide = board(FOUR, [field('f', ['s1'], [cr('x'), cr('y'), cr('z')])]);
    const { nodes } = sphereLayout(wide, null);
    const angles = ['x', 'y', 'z'].map((id) => nodes.get(id)!.angle);
    expect(new Set(angles).size).toBe(3);
    expect(angles[0]!).toBeLessThan(angles[1]!);
    expect(angles[1]!).toBeLessThan(angles[2]!);
  });

  it('y は楕円の上（project の depth 0 と同じ）', () => {
    const { nodes } = sphereLayout(b, null);
    for (const n of nodes.values()) {
      expect(n.y).toBeCloseTo(project(n.radius, n.angle, 0).y, 6);
      expect(n.x).toBeCloseTo(project(n.radius, n.angle, 0).x, 6);
    }
  });

  it('段階が 2 以上の結晶は、選ぶまで出さない', () => {
    const deep = board(FOUR, [field('f', ['s1'], [cr('root', { stage: 1 }), cr('child', { stage: 2, requires: ['root'] })])]);
    const { nodes } = sphereLayout(deep, null);
    expect([...nodes.keys()]).toEqual(['root']);
  });
});

describe('共有技', () => {
  it('crystal.section_ids の本部のセクターにも同じ結晶が出る', () => {
    const b = board(FOUR, [
      field('f1', ['s1'], [cr('shared', { stage: 1, section_ids: ['s2'] }), cr('solo', { stage: 1 })]),
    ]);
    const { nodes } = sphereLayout(b, null);
    const copies = [...nodes.values()].filter((n) => n.id === 'shared');
    expect(copies).toHaveLength(2);
    expect(new Set(copies.map((n) => n.sectionId))).toEqual(new Set(['s1', 's2']));
    expect(copies.every((n) => n.shared)).toBe(true);
    // 主たる本部（crystal.section_ids の先頭）が id そのものの鍵になる
    expect(nodes.get('shared')!.sectionId).toBe('s2');
    expect(nodes.get('shared@s1')!.sectionId).toBe('s1');
    expect(copies[0]!.x).not.toBeCloseTo(copies[1]!.x, 3);
  });
  it('ふつうの技は shared ではない', () => {
    const b = board(FOUR, [field('f1', ['s1'], [cr('solo')])]);
    const { nodes } = sphereLayout(b, null);
    expect(nodes.get('solo')!.shared).toBe(false);
    expect([...nodes.keys()]).toEqual(['solo']);
  });
});

describe('選んだ技の展開（前提の枝）', () => {
  // root(1) → mid(2) → deep(3) → last(4)
  const chain = board(FOUR, [
    field('f1', ['s1'], [
      cr('root', { stage: 1 }),
      cr('mid', { stage: 2, requires: ['root'] }),
      cr('deep', { stage: 3, requires: ['mid'] }),
      cr('last', { stage: 4, requires: ['deep'] }),
    ]),
  ]);

  it('深い技を選ぶと根まで経路が戻り、子は親の LAYER_GAP 下に出る', () => {
    const { nodes, links } = sphereLayout(chain, 'deep');
    const root = nodes.get('root')!;
    const mid = nodes.get('mid')!;
    const deep = nodes.get('deep')!;
    expect(root.depth).toBe(1);
    expect(mid.depth).toBe(2);
    expect(deep.depth).toBe(3);
    expect(mid.y - root.y).toBeCloseTo(LAYER_GAP, 6);
    expect(deep.y - mid.y).toBeCloseTo(LAYER_GAP, 6);
    // 経路は 1 本ずつなので、子は親の真下（角度・半径は親から継承）
    expect(mid.x).toBeCloseTo(root.x, 6);
    expect(deep.x).toBeCloseTo(mid.x, 6);
    expect(mid.angle).toBeCloseTo(root.angle, 6);
    expect(mid.radius).toBeCloseTo(root.radius, 6);
    // 金線は 根→mid→deep と、選んだ技の子 last まで
    expect(links.map((l) => [l.from, l.to])).toEqual([
      ['root', 'mid'],
      ['mid', 'deep'],
      ['deep', 'last'],
    ]);
    expect(links[1]).toMatchObject({ x1: mid.x, y1: mid.y, x2: deep.x, y2: deep.y });
    expect(nodes.get('last')!.y - deep.y).toBeCloseTo(LAYER_GAP, 6);
  });

  it('展開した子は親の id を持つ（名前を出す判定に使う）', () => {
    const { nodes } = sphereLayout(chain, 'root');
    expect(nodes.get('root')!.parent).toBeUndefined();
    expect(nodes.get('mid')!.parent).toBe('root');
    expect(nodes.get('deep')!.parent).toBe('mid');
  });

  it('Lv1 を選ぶと、下の段へ木の枝のように広がる（孫まで）', () => {
    const { nodes, links } = sphereLayout(chain, 'root');
    expect([...nodes.keys()].sort()).toEqual(['deep', 'last', 'mid', 'root']);
    expect(nodes.get('mid')!.depth).toBe(2);
    expect(nodes.get('deep')!.depth).toBe(3);
    expect(nodes.get('last')!.depth).toBe(4);
    expect(links.map((l) => `${l.from}>${l.to}`)).toEqual(['root>mid', 'mid>deep', 'deep>last']);
  });

  it('兄弟は親の下に扇状へ並ぶ（n=2 は 150 間隔）', () => {
    const b = board(FOUR, [
      field('f', ['s1'], [
        cr('p', { stage: 1 }),
        cr('c1', { stage: 2, requires: ['p'] }),
        cr('c2', { stage: 2, requires: ['p'] }),
      ]),
    ]);
    const { nodes } = sphereLayout(b, 'p');
    const p = nodes.get('p')!;
    const c1 = nodes.get('c1')!;
    const c2 = nodes.get('c2')!;
    expect(c1.y - p.y).toBeCloseTo(LAYER_GAP, 6);
    expect(c2.y).toBeCloseTo(c1.y, 6);
    expect(c2.x - c1.x).toBeCloseTo(150, 6);
    expect((c1.x + c2.x) / 2).toBeCloseTo(p.x, 6);
  });

  it('n=3 は 118、n>=4 は 92 の間隔', () => {
    const three = board(FOUR, [
      field('f', ['s1'], [cr('p'), cr('c1', { stage: 2, requires: ['p'] }), cr('c2', { stage: 2, requires: ['p'] }), cr('c3', { stage: 2, requires: ['p'] })]),
    ]);
    const t = sphereLayout(three, 'p').nodes;
    expect(t.get('c2')!.x - t.get('c1')!.x).toBeCloseTo(118, 6);
    expect((t.get('c1')!.x + t.get('c3')!.x) / 2).toBeCloseTo(t.get('p')!.x, 6);

    const four = board(FOUR, [
      field('f', ['s1'], [
        cr('p'),
        cr('c1', { stage: 2, requires: ['p'] }),
        cr('c2', { stage: 2, requires: ['p'] }),
        cr('c3', { stage: 2, requires: ['p'] }),
        cr('c4', { stage: 2, requires: ['p'] }),
      ]),
    ]);
    const f = sphereLayout(four, 'p').nodes;
    expect(f.get('c2')!.x - f.get('c1')!.x).toBeCloseTo(92, 6);
  });

  it('兄弟が 6 件以上なら 5 件だけ描き、残りは件数で伝える', () => {
    const many = board(FOUR, [
      field('f', ['s1'], [cr('p'), ...[1, 2, 3, 4, 5, 6, 7].map((i) => cr(`c${i}`, { stage: 2, requires: ['p'] }))]),
    ]);
    const { nodes } = sphereLayout(many, 'p');
    const kids = [...nodes.values()].filter((n) => n.depth === 2);
    expect(kids).toHaveLength(5);
    expect(nodes.get('p')!.more).toBe(2);
    expect(nodes.size).toBe(6);
  });

  it('深さは 4 で頭打ち（段階 5 は深層として扱う）', () => {
    const b = board(FOUR, [
      field('f', ['s1'], [
        cr('a', { stage: 1 }),
        cr('b', { stage: 2, requires: ['a'] }),
        cr('c', { stage: 3, requires: ['b'] }),
        cr('e', { stage: 5, requires: ['c'] }),
      ]),
    ]);
    const { nodes } = sphereLayout(b, 'a');
    expect(nodes.get('e')!.depth).toBe(4);
    expect(Math.max(...[...nodes.values()].map((n) => n.depth))).toBeLessThanOrEqual(4);
  });

  it('段階が飛んでいても（1 → 3）止まらず、層の数だけ下げる', () => {
    const b = board(FOUR, [
      field('f', ['s1'], [cr('a', { stage: 1 }), cr('c', { stage: 3, requires: ['a'] })]),
    ]);
    const { nodes, links } = sphereLayout(b, 'c');
    expect(nodes.get('c')!.y - nodes.get('a')!.y).toBeCloseTo(2 * LAYER_GAP, 6);
    expect(links).toHaveLength(1);
  });

  it('輪があっても止まらない', () => {
    const b = board(FOUR, [
      field('f', ['s1'], [
        cr('a', { stage: 1, requires: ['c'] }),
        cr('b', { stage: 2, requires: ['a'] }),
        cr('c', { stage: 3, requires: ['b'] }),
      ]),
    ]);
    expect(() => sphereLayout(b, 'c')).not.toThrow();
    const { nodes } = sphereLayout(b, 'c');
    expect(nodes.get('a')!.depth).toBe(1);
    expect(nodes.get('c')!.depth).toBe(3);
  });

  it('selected が null なら Lv1 だけ', () => {
    const { nodes } = sphereLayout(chain, null);
    expect([...nodes.keys()]).toEqual(['root']);
  });

  it('盤に無い・見えない結晶を選んでも Lv1 だけ', () => {
    expect([...sphereLayout(chain, 'missing').nodes.keys()]).toEqual(['root']);
    // 根（Lv1）まで遡れない輪は、見えない結晶として Lv1 だけのまま
    const loop = board(FOUR, [
      field('f', ['s1'], [
        cr('x', { stage: 2, requires: ['y'] }),
        cr('y', { stage: 3, requires: ['x'] }),
      ]),
    ]);
    expect([...sphereLayout(loop, 'x').nodes.keys()]).toEqual([]);
  });
});

describe('locked（前提の灯が足りない）', () => {
  const by = (...cs: SphereCrystal[]): Map<string, SphereCrystal> => new Map(cs.map((c) => [c.id, c]));

  it('前提の灯が段階に足りなければ止める', () => {
    const p = cr('p', { stage: 2, light: 1 });
    expect(lockedNow(cr('c', { stage: 3, light: 1, requires: ['p'] }), by(p))).toBe(true);
  });
  it('足りていれば止めない', () => {
    const p = cr('p', { stage: 2, light: 2 });
    expect(lockedNow(cr('c', { stage: 3, light: 1, requires: ['p'] }), by(p))).toBe(false);
  });
  it('段階が未設定の前提は止めない', () => {
    const p = cr('p', { stage: null, light: 0 });
    expect(lockedNow(cr('c', { stage: 2, light: 1, requires: ['p'] }), by(p))).toBe(false);
  });
  it('盤に無い前提は止めない', () => {
    expect(lockedNow(cr('c', { stage: 2, light: 1, requires: ['nowhere'] }), by())).toBe(false);
  });
  it('灯が見えない（未ログイン等）ときは判定しない', () => {
    const p = cr('p', { stage: 2, light: null });
    expect(lockedNow(cr('c', { stage: 2, light: 3, requires: ['p'] }), by(p))).toBe(false);
    // 自分の灯が null のときも止めない
    const lit = cr('p', { stage: 2, light: 3 });
    expect(lockedNow(cr('c', { stage: 2, light: null, requires: ['p'] }), by(lit))).toBe(false);
  });
  it('前提が複数あるときは、どれか 1 つ足りなければ止める', () => {
    const ok = cr('ok', { stage: 1, light: 4 });
    const ng = cr('ng', { stage: 3, light: 2 });
    expect(lockedNow(cr('c', { stage: 4, light: 1, requires: ['ok', 'ng'] }), by(ok, ng))).toBe(true);
  });
  it('展開した結晶にも locked が付く', () => {
    const b = board(FOUR, [
      field('f', ['s1'], [
        cr('root', { stage: 1, light: 4 }),
        cr('kid', { stage: 2, requires: ['root'], light: 1 }),
        cr('grand', { stage: 3, requires: ['kid'], light: 1 }),
      ]),
    ]);
    // kid の灯 1 < root の段階 1 ではないので開く。grand は kid の段階 2 > 灯 1 で止まる
    const { nodes } = sphereLayout(b, 'root');
    expect(nodes.get('kid')!.locked).toBe(false);
    expect(nodes.get('grand')!.locked).toBe(true);
  });
});

describe('決定的であること', () => {
  it('同じ版からは同じ座標', () => {
    const b = board(FOUR, [
      field('f1', ['s1'], [cr('a'), cr('b')]),
      field('f2', ['s2'], [cr('c', { section_ids: ['s1'] })]),
    ]);
    const one = sphereLayout(b, 'a');
    const two = sphereLayout(b, 'a');
    expect([...one.nodes.entries()]).toEqual([...two.nodes.entries()]);
    expect(two.links).toEqual(one.links);
  });
});
