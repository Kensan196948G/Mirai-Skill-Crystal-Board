/**
 * 盤の並べ方（詳細仕様書 SP-BD-01、詳細設計書 8.3）。サンプル V2.0 の処理をそのまま移したもの。
 *
 * - 中心 (700, 700)。層の半径は 基本 210・専門 330・高度 450・深層 570
 * - 領域は中心の角度から左右 40°（合わせて 80°）
 * - 領域の中の分野は、80° を結晶の数（深層を除く）で按分して、並び順に割り当てる
 * - 分野の中の n 個は、基本の層に ⌈n×0.3⌉ 個、高度の層に max(1, ⌊n×0.3⌋) 個、残りを専門の層に置く
 * - 分野の全結晶に段階（1〜4）があるときは、件数ではなく段階を半径にする（面と深度。版2のパイロット）
 * - 各層の中では等間隔。専門の層だけ並びを逆向きにする
 * - 深層の結晶は、分野の角度の幅を等分して半径 570 に置く
 * 結晶の座標は保存しない。版ごとに api が返す並び順から計算する。
 */

export const CX = 700;
export const CY = 700;
export const RING = [0, 210, 330, 450, 570] as const;

export interface AreaIn { id: string; center_deg: number }
export interface CrystalIn { id: string; deep: boolean; sort: number; stage?: number | null }
export interface FieldIn { id: string; area_id: string; sort: number; crystals: CrystalIn[] }
export interface Placed { id: string; x: number; y: number; ring: number; fieldId: string }
export interface FieldArc { id: string; a0: number; a1: number; mid: number }

const rad = (d: number): number => (d * Math.PI) / 180;
const pol = (r: number, a: number): [number, number] => [CX + r * Math.cos(rad(a)), CY + r * Math.sin(rad(a))];

export function layout(areas: AreaIn[], fields: FieldIn[]): { crystals: Map<string, Placed>; arcs: Map<string, FieldArc> } {
  const crystals = new Map<string, Placed>();
  const arcs = new Map<string, FieldArc>();
  for (const a of areas) {
    const fs = fields.filter((f) => f.area_id === a.id).sort((p, q) => p.sort - q.sort);
    const norm = (f: FieldIn): CrystalIn[] => f.crystals.filter((c) => !c.deep).sort((p, q) => p.sort - q.sort);
    const tot = fs.reduce((s, f) => s + norm(f).length, 0);
    let ang = a.center_deg - 40;
    for (const f of fs) {
      const sk = norm(f);
      const n = sk.length;
      const span = tot ? (80 * n) / tot : 0;
      const a0 = ang;
      const a1 = ang + span;
      arcs.set(f.id, { id: f.id, a0, a1, mid: ang + span / 2 });
      ang += span;
      if (n > 0 && sk.every((c) => c.stage != null)) {
        // 段階がある分野は、段階を半径にする（版2のパイロット。段階が無い分野は従来の件数按分のまま）
        for (const k of [1, 2, 3, 4] as const) {
          const group = sk.filter((c) => c.stage === k);
          group.forEach((c, j) => {
            const t = (j + 0.5) / group.length;
            const an = k % 2 ? a0 + span * t : a1 - span * t;
            const [x, y] = pol(RING[k] ?? 0, an);
            crystals.set(c.id, { id: c.id, x, y, ring: k, fieldId: f.id });
          });
        }
      } else {
        const r1 = Math.ceil(n * 0.3);
        const r3 = Math.max(1, Math.floor(n * 0.3));
        const cnt = [0, r1, n - r1 - r3, r3];
        let i = 0;
        for (let k = 1; k <= 3; k++) {
          const ck = cnt[k] ?? 0;
          for (let j = 0; j < ck; j++, i++) {
            const t = (j + 0.5) / ck;
            const an = k % 2 ? a0 + span * t : a1 - span * t;
            const c = sk[i];
            if (!c) continue;
            const [x, y] = pol(RING[k] ?? 0, an);
            crystals.set(c.id, { id: c.id, x, y, ring: k, fieldId: f.id });
          }
        }
      }
      const deep = f.crystals.filter((c) => c.deep).sort((p, q) => p.sort - q.sort);
      deep.forEach((c, j) => {
        const an = a0 + (span * (j + 0.5)) / deep.length;
        const [x, y] = pol(RING[4], an);
        crystals.set(c.id, { id: c.id, x, y, ring: 4, fieldId: f.id });
      });
    }
  }
  return { crystals, arcs };
}
