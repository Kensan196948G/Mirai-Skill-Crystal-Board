// TC-12: サンプルと同じ盤のデータを入れると、66個の結晶の座標が、サンプルと小数第1位まで一致する。
// 期待値は scripts/extract_sample.mjs がサンプル V2.0 の元の処理で計算したもの（data/sample_v2.json）。
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { layout, type FieldIn } from '../src/board/layout';

interface SampleCrystal { id: string; sort: number; deep: boolean; era: number; gone: number | null; seed: string | null; x: number; y: number }
interface Sample {
  areas: { id: string; center_deg: number; era: number }[];
  fields: { id: string; area_id: string; sort: number; crystals: SampleCrystal[] }[];
  seeds: Record<string, { init: string }>;
}
const sample = JSON.parse(readFileSync(new URL('../../data/sample_v2.json', import.meta.url), 'utf8')) as Sample;

// 版1の盤: いまの時代（era 0）の領域。配置の対象は、版1に含まれる結晶（深層の種も含む）
const areas = sample.areas.filter((a) => a.era === 0);
const fields: FieldIn[] = sample.fields
  .filter((f) => areas.some((a) => a.id === f.area_id))
  .map((f) => ({ id: f.id, area_id: f.area_id, sort: f.sort,
    crystals: f.crystals.filter((c) => c.seed || c.era === 0).map((c) => ({ id: c.id, deep: c.deep, sort: c.sort })) }));
const visible = sample.fields.flatMap((f) => f.crystals)
  .filter((c) => (c.seed ? sample.seeds[c.seed]?.init === 'born' : c.era <= 0 && !(c.gone !== null && c.gone <= 0)));

describe('layout (SP-BD-01)', () => {
  const { crystals } = layout(areas, fields);
  it('places the 66 visible crystals of version 1', () => {
    expect(visible.length).toBe(66);
  });
  it.each(visible.map((c) => [c.id, c] as const))('%s matches the sample to 0.1', (_id, c) => {
    const p = crystals.get(c.id);
    expect(p).toBeDefined();
    expect(Math.round(p!.x * 10) / 10).toBe(c.x);
    expect(Math.round(p!.y * 10) / 10).toBe(c.y);
  });
  it('is deterministic for the same version', () => {
    const again = layout(areas, fields).crystals;
    expect([...again.entries()]).toEqual([...crystals.entries()]);
  });
});

describe('layout with stage (面と深度のパイロット)', () => {
  const stagedAreas = [{ id: 'a', center_deg: 0 }];
  it('uses the stage as the ring when every crystal of the field has one', () => {
    const staged: FieldIn[] = [{
      id: 'f', area_id: 'a', sort: 0,
      crystals: [
        { id: 'c1', deep: false, sort: 0, stage: 1 },
        { id: 'c2', deep: false, sort: 1, stage: 2 },
        { id: 'c3', deep: false, sort: 2, stage: 3 },
        { id: 'd1', deep: true, sort: 3, stage: 4 },
      ],
    }];
    const { crystals } = layout(stagedAreas, staged);
    expect(crystals.get('c1')?.ring).toBe(1);
    expect(crystals.get('c2')?.ring).toBe(2);
    expect(crystals.get('c3')?.ring).toBe(3);
    expect(crystals.get('d1')?.ring).toBe(4);
  });
  it('keeps the count rule when a crystal has no stage', () => {
    const mixed: FieldIn[] = [{
      id: 'f', area_id: 'a', sort: 0,
      crystals: [
        { id: 'x1', deep: false, sort: 0 },
        { id: 'x2', deep: false, sort: 1, stage: 2 },
      ],
    }];
    const { crystals } = layout(stagedAreas, mixed);
    expect([...crystals.values()].every((p) => p.ring <= 3)).toBe(true);
  });
});
