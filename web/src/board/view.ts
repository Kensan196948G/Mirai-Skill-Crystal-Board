/**
 * 盤の描画と、移動・拡大縮小（FR-BD-01〜04、WebUI機能詳細設計書 5章）。
 * 座標は layout.ts（SP-BD-01）で版ごとに計算する。描画は素の SVG（枠組みを足さない）。
 */
import type { Board } from '../api';
import { s } from '../dom';
import { isNear, prerequisiteEdges } from './edges';
import { CX, CY, RING, layout } from './layout';

export interface ViewOpts {
  selected: string | null;
  band?: string | null; // 選んだ本部の色（外周の帯）
  guide: string[];
  risk: Record<string, string> | null; // 見取り図の区分（経営・WG）
  onSelect: (id: string) => void;
}

const HEX = '0,-15 10,-6 10,6 0,15 -10,6 -10,-6';
// 結晶の切り子（中心から各頂点へ）と、左上の照り返し
const FACETS = 'M0,-15 L0,0 M10,-6 L0,0 M10,6 L0,0 M0,15 L0,0 M-10,6 L0,0 M-10,-6 L0,0';
const GLINT = '0,-13 -8,-5.5 -3,-3';
// 4つの灯がそろった結晶のきらめき（4方向の星）
const STAR = 'M0,-7 L1.4,-1.4 L7,0 L1.4,1.4 L0,7 L-1.4,1.4 L-7,0 L-1.4,-1.4 Z';
const AURA: Record<string, string> = { seko: '#f3b450', sekkei: '#7cc0ff', senmon: '#6fe6b6', shin: '#d99bff' };
const gid = (c: string): string => `halo-${c.replace('#', '')}`;

/** 結晶の後光（中心が明るく、外へ透明になる）。色ごとに1つだけ定義する */
function haloGradient(c: string): SVGElement {
  return s('radialGradient', { id: gid(c) },
    s('stop', { offset: '0', 'stop-color': c, 'stop-opacity': '0.95' }),
    s('stop', { offset: '0.45', 'stop-color': c, 'stop-opacity': '0.35' }),
    s('stop', { offset: '1', 'stop-color': c, 'stop-opacity': '0' }));
}
const ALPHA = [0.1, 0.32, 0.52, 0.74, 1];
// 見取り図の区分の色（色だけに頼らず、ふきだし・表で言葉も出す。UR-07）
const RISK_LABEL: Record<string, string> = { lack: '不足', solo: '特定の1名に依存', flow: '継承が進行中', ok: '保有' };
const RISK_COLOR: Record<string, string> = { lack: '#ff7b6b', solo: '#ffb35c', flow: '#7cc0ff', ok: '#6fe6b6' };
// 段階の名前（面と深度）。画面では Lv を併記する（決定 2026-11-17）
const STAGE_NAMES: Record<number, string> = { 1: '基本', 2: '専門', 3: '高度', 4: '深層' };
const RING_LABELS = ['', 'Lv1 基本', 'Lv2 専門', 'Lv3 高度', 'Lv4 深層'];

export class BoardView {
  private svg: SVGSVGElement;
  private world: SVGGElement;
  private cam = { x: 0, y: 0, k: 1 };
  private pos = new Map<string, { x: number; y: number }>();
  private pointers = new Map<number, { x: number; y: number }>();
  private pinch0 = 0;
  viewRect: () => { x: number; y: number; w: number; h: number } = () => ({ x: 0, y: 70, w: innerWidth, h: innerHeight - 150 });

  constructor(svg: SVGSVGElement) {
    this.svg = svg;
    this.world = s('g') as SVGGElement;
    svg.append(s('defs', {}, ...Object.values(AURA).map((c) => haloGradient(c)), haloGradient('#f5e2a8')), this.world);
    this.bindGestures();
  }

  render(board: Board, o: ViewOpts): void {
    const { crystals: placed, arcs } = layout(board.areas, board.fields);
    this.pos = new Map([...placed].map(([id, p]) => [id, { x: p.x, y: p.y }]));
    const areaColor = new Map(board.areas.map((a) => [a.id, a.color]));
    const fieldArea = new Map(board.fields.map((f) => [f.id, f.area_id]));
    const g = s('g');
    for (const r of [RING[1], RING[2], RING[3], RING[4]]) g.append(s('circle', { class: `ring${r === RING[4] ? ' deep' : ''}`, cx: CX, cy: CY, r }));
    // 外周の本部色の帯（面）。選んだ本部の色だけを出す
    if (o.band) g.append(s('circle', { class: 'section-band', cx: CX, cy: CY, r: RING[4] + 75, stroke: o.band }));
    // 層の名前（Lv1 基本 〜 Lv4 深層）。左の水平（角度 180°）は分野の切れ目なので、結晶と重ならない
    for (let k = 1; k <= 4; k++) {
      g.append(s('text', { class: 'ring-label', x: CX - (RING[k] ?? 0) - 10, y: CY + 4, 'text-anchor': 'end' }, RING_LABELS[k] ?? ''));
    }
    for (const a of board.areas) {
      const rad = (a.center_deg * Math.PI) / 180;
      const r = RING[4] + 165; // 分野名（半径 510）と重ならない外側
      g.append(s('text', { class: 'area-label', x: CX + r * Math.cos(rad), y: CY + r * Math.sin(rad), fill: a.color, 'text-anchor': 'middle' }, `${a.alias}　${a.name}`));
    }
    for (const f of board.fields) {
      const arc = arcs.get(f.id);
      if (!arc) continue;
      const rad = (arc.mid * Math.PI) / 180;
      g.append(s('text', { class: 'field-label', x: CX + 510 * Math.cos(rad), y: CY + 510 * Math.sin(rad), 'text-anchor': 'middle' }, f.name));
    }
    // 前提の辺（常時は淡く、選んだ結晶の前後 1 段だけ濃く）。結晶の下に敷く
    const edges = prerequisiteEdges(board);
    if (edges.length) {
      const eg = s('g', { class: 'edges', 'aria-hidden': 'true' });
      for (const e of edges) {
        const a = this.pos.get(e.from);
        const b = this.pos.get(e.to);
        if (!a || !b) continue;
        const on = isNear(e, o.selected);
        eg.append(s('path', { class: `pre-edge${on ? ' on' : ''}${o.selected && !on ? ' dim' : ''}`,
          d: `M${a.x.toFixed(1)} ${a.y.toFixed(1)} L${b.x.toFixed(1)} ${b.y.toFixed(1)}` }));
      }
      g.append(eg);
    }
    // 導きの線（順番の数字つき）
    if (o.guide.length) {
      const pts = [{ x: CX, y: CY }, ...o.guide.map((id) => this.pos.get(id)).filter((p): p is { x: number; y: number } => !!p)];
      const gg = s('g', { class: 'guide', 'aria-hidden': 'true' });
      gg.append(s('path', { d: pts.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ') }));
      pts.slice(1).forEach((p, i) => {
        gg.append(s('circle', { cx: p.x + 14, cy: p.y - 14, r: 9 }));
        gg.append(s('text', { x: p.x + 14, y: p.y - 10 }, i + 1));
      });
      g.append(gg);
    }
    for (const f of board.fields) {
      const col = areaColor.get(fieldArea.get(f.id) ?? '') ?? '#f5e2a8';
      const nameOf = new Map(board.fields.flatMap((x) => x.crystals.map((c) => [c.id, c.name] as const)));
      for (const c of f.crystals) {
        const p = this.pos.get(c.id);
        if (!p) continue;
        const lv = c.light ?? 0;
        const risk = o.risk?.[c.id];
        const stageText = c.stage ? `Lv${c.stage} ${STAGE_NAMES[c.stage] ?? ''}。` : '';
        const reqText = (c.requires ?? []).length
          ? `前提 ${c.requires.map((id) => nameOf.get(id) ?? id).join('、')}。`
          : '';
        const label =
          c.state === 'dormant'
            ? 'まだ生まれていない結晶'
            : `${c.name}。${stageText}${reqText}${risk ? `区分 ${RISK_LABEL[risk] ?? risk}` : c.light === null ? '' : `灯 ${lv} / 4`}${c.pending ? '、認定待ち' : ''}${c.state === 'fading' ? '、風化中' : ''}`;
        const glow = !risk && c.state !== 'dormant' && lv > 0;
        const node = s(
          'g',
          {
            class: `cr ${c.state}${o.selected === c.id ? ' sel' : ''}${risk ? ` risk-${risk}` : ''}${glow ? ` lit lv${lv}` : ''}`,
            transform: `translate(${p.x.toFixed(1)} ${p.y.toFixed(1)})`,
            tabindex: 0,
            role: 'button',
            'aria-label': label,
            'data-id': c.id,
          },
          s('title', {}, label),
          // 灯った結晶の後光。灯が多いほど大きく明るい。呼吸の間合いを結晶ごとにずらす
          glow ? s('circle', { class: 'halo', r: 16 + lv * 6, fill: `url(#${gid(AURA[f.area_id] ?? '#f5e2a8')})`,
            style: `animation-delay:${((p.x + p.y) % 37) / 10}s`, 'aria-hidden': 'true' }) : null,
          s('polygon', {
            class: 'body',
            points: HEX,
            fill: risk ? (RISK_COLOR[risk] ?? col) : col,
            'fill-opacity': risk ? 0.85 : c.light === null ? 0.55 : ALPHA[lv],
            stroke: risk ? (RISK_COLOR[risk] ?? col) : col,
          }),
        );
        if (glow) {
          node.append(
            s('path', { class: 'facet', d: FACETS, 'aria-hidden': 'true' }),
            s('polygon', { class: 'glint', points: GLINT, style: `animation-delay:${((p.x * 3 + p.y) % 53) / 10}s`, 'aria-hidden': 'true' }),
          );
          if (lv >= 4) node.append(s('path', { class: 'star', d: STAR, transform: 'translate(9 -12)', style: `animation-delay:${(p.y % 29) / 10}s`, 'aria-hidden': 'true' }));
        }
        if (c.pending) node.append(s('polygon', { class: 'pd', points: '0,-20 14,-8 14,8 0,20 -14,8 -14,-8' }));
        if (c.state !== 'dormant') node.append(s('text', { class: 'cr-label', y: 32, 'aria-hidden': 'true' }, c.name));
        node.addEventListener('click', () => o.onSelect(c.id));
        node.addEventListener('keydown', (e) => {
          const k = (e as KeyboardEvent).key;
          if (k === 'Enter' || k === ' ') {
            e.preventDefault();
            o.onSelect(c.id);
          }
        });
        g.append(node);
      }
    }
    // 中心の原初の結晶。すべての技はここから枝分かれする（ユーザー依頼 2026-11-14: 名前「土木技術者」）
    g.append(s('g', { transform: `translate(${CX} ${CY})`, role: 'img', 'aria-label': '原初の結晶　土木技術者' },
      s('circle', { class: 'halo core-halo', r: 46, fill: `url(#${gid('#f5e2a8')})` }),
      s('polygon', { class: 'core', points: '0,-18 13,-8 13,8 0,18 -13,8 -13,-8' }),
      s('path', { class: 'facet', d: 'M0,-18 L0,0 M13,-8 L0,0 M13,8 L0,0 M0,18 L0,0 M-13,8 L0,0 M-13,-8 L0,0' }),
      s('text', { class: 'core-label', y: 18 }, '土木技術者')));
    this.world.replaceChildren(g);
  }

  burst(id: string): void {
    const p = this.pos.get(id);
    if (!p) return;
    const b = s('g', { class: 'burst', transform: `translate(${p.x} ${p.y})` }, s('circle', { r: 8 }));
    this.world.append(b);
    setTimeout(() => b.remove(), 1300);
  }

  private apply(): void {
    this.world.setAttribute('transform', `translate(${this.cam.x.toFixed(1)} ${this.cam.y.toFixed(1)}) scale(${this.cam.k.toFixed(4)})`);
    // 盤の文字の大きさを画面上で保つ（CSS の --k で割る）。近づいたら結晶の名前も出す
    this.svg.style.setProperty('--k', this.cam.k.toFixed(4));
    this.svg.classList.toggle('near', this.cam.k >= 2);
    this.svg.classList.toggle('far', this.cam.k < 0.45);
    this.svg.classList.toggle('tiny', this.cam.k < 0.3);
  }

  fit(): void {
    const R = RING[4] + 200;
    const v = this.viewRect();
    let k = Math.max(0.12, Math.min(v.w / (2 * R), v.h / (2 * R)));
    this.cam = { k, x: v.x + v.w / 2 - CX * k, y: v.y + v.h / 2 - CY * k };
    this.apply();
    // 文字は画面上の大きさを保つ（--k で逆に拡大）ため、外周の円だけでは収まらないことがある。
    // 実際の外接矩形（領域名を含む）で、はみ出さない倍率まで下げる。中心は動かさない。
    for (let i = 0; i < 3; i++) {
      const b = this.world.getBBox();
      const w = Math.max(1, v.w - 16);
      const h = Math.max(1, v.h - 16);
      const dx = Math.max(Math.abs(b.x - CX), Math.abs(b.x + b.width - CX));
      const dy = Math.max(Math.abs(b.y - CY), Math.abs(b.y + b.height - CY));
      const need = Math.max(0.12, Math.min(w / (2 * dx), h / (2 * dy)));
      if (need >= k * 0.995) break;
      k = need;
      this.cam = { k, x: v.x + v.w / 2 - CX * k, y: v.y + v.h / 2 - CY * k };
      this.apply();
    }
  }

  focus(id: string): void {
    const p = this.pos.get(id);
    if (!p) return;
    const v = this.viewRect();
    const k = Math.max(this.cam.k, innerWidth <= 900 ? 0.7 : 1.05);
    this.cam = { k, x: v.x + v.w / 2 - p.x * k, y: v.y + v.h / 2 - p.y * k };
    this.apply();
  }

  zoom(f: number, cx = innerWidth / 2, cy = innerHeight / 2): void {
    const k = Math.max(0.12, Math.min(2.6, this.cam.k * f));
    this.cam = { x: cx - (cx - this.cam.x) * (k / this.cam.k), y: cy - (cy - this.cam.y) * (k / this.cam.k), k };
    this.apply();
  }

  private bindGestures(): void {
    const svg = this.svg;
    svg.addEventListener('wheel', (e) => {
      e.preventDefault();
      this.zoom(e.deltaY < 0 ? 1.12 : 1 / 1.12, e.clientX, e.clientY);
    }, { passive: false });
    svg.addEventListener('pointerdown', (e) => {
      if ((e.target as Element).closest('.cr')) return;
      svg.setPointerCapture(e.pointerId);
      this.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      svg.classList.add('drag');
      if (this.pointers.size === 2) this.pinch0 = this.spread();
    });
    svg.addEventListener('pointermove', (e) => {
      const prev = this.pointers.get(e.pointerId);
      if (!prev) return;
      const cur = { x: e.clientX, y: e.clientY };
      this.pointers.set(e.pointerId, cur);
      if (this.pointers.size === 2) {
        const d = this.spread();
        if (this.pinch0 > 0) this.zoom(d / this.pinch0, cur.x, cur.y);
        this.pinch0 = d;
      } else {
        this.cam.x += cur.x - prev.x;
        this.cam.y += cur.y - prev.y;
        this.apply();
      }
    });
    const end = (e: PointerEvent): void => {
      this.pointers.delete(e.pointerId);
      if (!this.pointers.size) svg.classList.remove('drag');
      this.pinch0 = 0;
    };
    svg.addEventListener('pointerup', end);
    svg.addEventListener('pointercancel', end);
  }

  private spread(): number {
    const [a, b] = [...this.pointers.values()];
    return a && b ? Math.hypot(a.x - b.x, a.y - b.y) : 0;
  }
}
