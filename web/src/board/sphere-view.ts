/**
 * スフィア盤の描画（素の SVG。3D ライブラリは使わない）。
 *
 * BoardView（平面盤）と同じ使い勝手にする: 移動・ホイール/ピンチ拡大・fit・focus・burst。
 * 盤の形は layout ではなく sphere.ts の純関数が決め、ここは描くだけ。
 * 結晶の見た目（class="cr …"・data-id・aria-label・灯の後光）は平面盤と揃える。
 */
import { s } from '../dom';
import { LIGHTS } from '../rules';
import {
  CX,
  CY,
  LAYER_GAP,
  LAYER_R,
  R_TOP,
  SQUASH,
  lockBlocker,
  project,
  sphereLayout,
  type SphereBoard,
  type SNode,
} from './sphere';

export interface SphereViewOpts {
  selected: string | null;
  /** 選んだ本部。指定すると、ほかの本部の結晶と部門名を薄くする（消さない）*/
  section: string | null;
  onSelect: (id: string) => void;
  /** 技の名前（前提の読み上げに使う）。api の結晶名で足りるので、ふつうは渡さない */
  nameOf?: Map<string, string>;
}

const HEX = '0,-15 10,-6 10,6 0,15 -10,6 -10,-6';
// 結晶の切り子（中心から各頂点へ）と、左上の照り返し
const FACETS = 'M0,-15 L0,0 M10,-6 L0,0 M10,6 L0,0 M0,15 L0,0 M-10,6 L0,0 M-10,-6 L0,0';
const GLINT = '0,-13 -8,-5.5 -3,-3';
// 4つの灯がそろった結晶のきらめき（4方向の星）
const STAR = 'M0,-7 L1.4,-1.4 L7,0 L1.4,1.4 L0,7 L-1.4,1.4 L-7,0 L-1.4,-1.4 Z';
const ALPHA = [0.1, 0.32, 0.52, 0.74, 1];
const STAGE_NAMES: Record<number, string> = { 1: '基本', 2: '専門', 3: '高度', 4: '深層' };
const LAYER_LABELS = ['', 'Lv1 基本', 'Lv2 専門', 'Lv3 高度', 'Lv4 深層'];
/** 外接矩形（測れないときは null。0 幅も測れなかったものとして扱う）*/
function bboxOf(el: SVGGElement): { x: number; y: number; width: number; height: number } | null {
  try {
    const b = el.getBBox();
    return b.width > 0 && b.height > 0 ? b : null;
  } catch {
    return null;
  }
}

/** 後光の勾配の id。色ごとに1つだけ定義する（平面盤の halo-* とぶつけない）*/
const gid = (c: string): string => `s-halo-${c.replace(/[^a-zA-Z0-9]/g, '')}`;

function haloGradient(c: string): SVGElement {
  return s('radialGradient', { id: gid(c) },
    s('stop', { offset: '0', 'stop-color': c, 'stop-opacity': '0.95' }),
    s('stop', { offset: '0.45', 'stop-color': c, 'stop-opacity': '0.35' }),
    s('stop', { offset: '1', 'stop-color': c, 'stop-opacity': '0' }));
}

export class SphereView {
  private svg: SVGSVGElement;
  private defs: SVGDefsElement;
  private world: SVGGElement;
  private cam = { x: 0, y: 0, k: 1 };
  private pos = new Map<string, { x: number; y: number }>();
  private pointers = new Map<number, { x: number; y: number }>();
  private pinch0 = 0;
  /** いまスフィアが盤面に出ているか（平面盤と SVG を共有するため）*/
  private live = false;
  viewRect: () => { x: number; y: number; w: number; h: number } = () => ({ x: 0, y: 70, w: innerWidth, h: innerHeight - 150 });

  constructor(svg: SVGSVGElement) {
    this.svg = svg;
    this.defs = s('defs') as SVGDefsElement;
    // 平面盤と SVG を共有するので、ルートに class="sphere" を付けて CSS を分ける
    this.world = s('g', { class: 'sphere' }) as SVGGElement;
    svg.append(this.defs, this.world);
    this.bindGestures();
    this.watchOtherBoard();
  }

  /**
   * 平面盤と同じ SVG を使うので、片方が描いたら、もう片方の古い絵は消す。
   * 隠す（display:none）ではなく空にするのは、DOM の数で盤を見る試験があるため。
   * 自分の描画（this.world の書き換え）は無視し、ほかの盤が中身を足したときだけ空にする。
   */
  private watchOtherBoard(): void {
    if (typeof MutationObserver !== 'function') return; // 試験（node）では見張らない
    new MutationObserver((records) => {
      let otherDrew = false;
      for (const r of records) {
        if (r.target === this.world) return; // 自分の描画
        if (r.target === this.svg) continue; // SVG ごと差し替えられた
        if (r.type === 'childList' && r.addedNodes.length) otherDrew = true;
      }
      if (!otherDrew) return;
      this.world.replaceChildren();
      this.live = false;
    }).observe(this.svg, { childList: true, subtree: true });
  }

  /** 平面盤の古い絵を空にする（こちらの描画の前に呼ぶ）*/
  private clearOthers(): void {
    for (const el of Array.from(this.svg.children)) {
      if (el !== this.world && el.tagName.toLowerCase() === 'g') el.replaceChildren();
    }
  }

  render(board: SphereBoard, o: SphereViewOpts): void {
    const { nodes, links, sectors, layerY } = sphereLayout(board, o.selected);
    this.pos = new Map();
    for (const [key, n] of nodes) {
      const p = { x: n.x, y: n.y };
      this.pos.set(key, p);
      if (key === n.id) this.pos.set(n.id, p);
      else if (!this.pos.has(n.id)) this.pos.set(n.id, p);
    }

    this.clearOthers();
    this.live = true;
    const colorOf = new Map(sectors.map((sec) => [sec.sectionId, sec.color]));
    const dimOf = (sectionId: string): boolean => o.section !== null && sectionId !== o.section;

    // 後光の色（本部ごとに1つ）。灯の金色も足しておく
    const colors = [...new Set(sectors.map((sec) => sec.color))];
    this.defs.replaceChildren(...colors.map((h) => haloGradient(h)), haloGradient('#f5e2a8'));

    const g = s('g');

    // ===== 層の薄い楕円（奥＝下の層から描く）=====
    for (let d = 4; d >= 1; d--) {
      const r = LAYER_R[d] ?? 0;
      g.append(s('ellipse', {
        class: `layer-disc${d === 1 ? ' top' : ''}${d === 4 ? ' deep' : ''}`,
        cx: CX, cy: layerY[d] ?? 0, rx: r, ry: r * SQUASH,
        'data-depth': String(d),
      }));
    }

    // ===== 部門の扇形（project を 48 分割した多角形）=====
    const DIV = 48;
    for (const sec of sectors) {
      const pts: string[] = [`${CX.toFixed(1)} ${CY.toFixed(1)}`];
      for (let i = 0; i <= DIV; i++) {
        const a = sec.a0 + ((sec.a1 - sec.a0) * i) / DIV;
        const p = project(R_TOP, a, 0);
        pts.push(`${p.x.toFixed(1)} ${p.y.toFixed(1)}`);
      }
      g.append(s('polygon', {
        class: 'sector',
        points: pts.join(' '),
        fill: sec.color,
        stroke: sec.color,
        'data-section': sec.sectionId,
        'aria-hidden': 'true',
      }));
      // 部門名は扇形のすぐ外（楕円の縁の外側）。中心から遠ざかる向きに文字を伸ばし、盤の内側へ食い込ませない。
      // 下半分の部門は、枝が垂れる盤の中央を避けて左右の水平（0° / 180°）へ逃がす（枝と部門名を重ねない）。
      // 枝を開いているときは淡くして、枝を読む邪魔をしない
      const rad = (sec.mid * Math.PI) / 180;
      const lower = Math.sin(rad) > 0.2;
      // 左右の水平（0°/180°）だと層の名前の列と同じ高さになるので、少しだけ下へずらす
      const labelAngle = lower ? (Math.cos(rad) >= 0 ? 10 : 170) : sec.mid;
      const lp = project(R_TOP + 26, labelAngle, 0);
      const anchor = Math.cos((labelAngle * Math.PI) / 180) >= 0 ? 'start' : 'end';
      g.append(s('text', {
        class: `sector-label${o.selected !== null ? ' quiet' : ''}${dimOf(sec.sectionId) ? ' dim-other' : ''}`,
        x: lp.x.toFixed(1), y: lp.y.toFixed(1),
        fill: sec.color, 'text-anchor': anchor, 'dominant-baseline': 'middle',
      }, sec.name));
    }

    // ===== 前提の金線（結晶の下に敷く）=====
    if (links.length) {
      const lg = s('g', { class: 's-links', 'aria-hidden': 'true' });
      for (const l of links) {
        // まっすぐ下ろすと硬いので、軽く枝のように反らせる（両端は親子の中心）
        const d = `M${l.x1.toFixed(1)} ${l.y1.toFixed(1)} C${l.x1.toFixed(1)} ${(l.y1 + 52).toFixed(1)} `
          + `${l.x2.toFixed(1)} ${(l.y2 - 52).toFixed(1)} ${l.x2.toFixed(1)} ${l.y2.toFixed(1)}`;
        lg.append(s('path', { class: 's-link', d }));
      }
      g.append(lg);
    }

    // ===== 結晶 =====
    const nameOf = new Map<string, string>();
    for (const f of board.fields ?? []) for (const c of f.crystals ?? []) nameOf.set(c.id, c.name);
    if (o.nameOf) for (const [id, name] of o.nameOf) nameOf.set(id, name);
    const byId = new Map<string, SNode['crystal']>();
    for (const f of board.fields ?? []) for (const c of f.crystals ?? []) if (!byId.has(c.id)) byId.set(c.id, c);

    // 上の層から順に描き、下の層（手前）が上に来るようにする
    const list = [...nodes.values()].sort((a, b) => a.depth - b.depth);
    for (const n of list) {
      const c = n.crystal;
      // 共有技は「主たる本部」の色（置かれたセクターの色ではない）。印で共有を示す
      const col = colorOf.get(n.primarySectionId ?? n.sectionId) ?? colorOf.get(n.sectionId) ?? '#f5e2a8';
      const lv = c.light ?? 0;
      const block = n.locked ? lockBlocker(c, byId) : null;
      const glow = !n.locked && c.state !== 'dormant' && lv > 0;
      const stageText = c.stage ? `Lv${c.stage} ${STAGE_NAMES[c.stage] ?? ''}。` : '';
      const reqText = (c.requires ?? []).length
        ? `前提 ${c.requires.map((id) => nameOf.get(id) ?? id).join('、')}。`
        : '';
      const lockText = block
        ? `。前提「${nameOf.get(block.crystal.id) ?? block.crystal.name}」の「${LIGHTS[block.need - 1] ?? '灯'}」の灯が要る`
        : '';
      const label = c.state === 'dormant'
        ? 'まだ生まれていない結晶'
        : `${c.name}。${stageText}${reqText}${c.light === null ? '' : `灯 ${lv} / 4`}`
          + `${c.pending ? '、認定待ち' : ''}${c.state === 'fading' ? '、風化中' : ''}`
          + `${n.shared ? '、共有技' : ''}${lockText}`;

      const node = s('g', {
        class: `cr ${c.state}${o.selected === c.id ? ' sel' : ''}${glow ? ` lit lv${lv}` : ''}`
          + `${n.locked ? ' locked' : ''}${n.shared ? ' shared' : ''}${dimOf(n.sectionId) ? ' dim-other' : ''}`,
        transform: `translate(${n.x.toFixed(1)} ${n.y.toFixed(1)})`,
        tabindex: 0,
        role: 'button',
        'aria-label': label,
        'data-id': c.id,
      },
      s('title', {}, label),
      // 灯った結晶の後光。灯が多いほど大きく明るい。呼吸の間合いを結晶ごとにずらす
      glow ? s('circle', {
        class: 'halo', r: 16 + lv * 6, fill: `url(#${gid(col)})`,
        style: `animation-delay:${((n.x + n.y) % 37) / 10}s`, 'aria-hidden': 'true',
      }) : null,
      s('polygon', {
        class: 'body',
        points: HEX,
        fill: col,
        'fill-opacity': c.light === null ? 0.55 : (ALPHA[lv] ?? 0.55),
        stroke: col,
      }));
      if (glow) {
        node.append(
          s('path', { class: 'facet', d: FACETS, 'aria-hidden': 'true' }),
          s('polygon', { class: 'glint', points: GLINT, style: `animation-delay:${((n.x * 3 + n.y) % 53) / 10}s`, 'aria-hidden': 'true' }),
        );
        if (lv >= 4) node.append(s('path', { class: 'star', d: STAR, transform: 'translate(9 -12)', style: `animation-delay:${(n.y % 29) / 10}s`, 'aria-hidden': 'true' }));
      }
      if (c.pending) node.append(s('polygon', { class: 'pd', points: '0,-20 14,-8 14,8 0,20 -14,8 -14,-8' }));
      // 共有技の印（小さな二重丸）。色だけに頼らず aria-label でも「共有技」と伝える
      if (n.shared) {
        node.append(s('g', { class: 'shared-mark', 'aria-hidden': 'true' },
          s('circle', { cx: 11, cy: -12, r: 3.4 }),
          s('circle', { cx: 11, cy: -12, r: 1.4 })));
      }
      // 名前は Lv1 はこれまでどおり。Lv2 以上は、選んだ結晶かその子のときだけ出す（兄弟で重ならないように）
      const named = n.depth === 1 || o.selected === n.id || (n.parent !== undefined && o.selected === n.parent);
      if (c.state !== 'dormant' && named) node.append(s('text', { class: 'cr-label', y: 32, 'aria-hidden': 'true' }, c.name));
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

    // 兄弟が多いときの「ほか N 件」（描かなかった数を親の下に出す）
    for (const n of list) {
      if (!n.more) continue;
      g.append(s('text', {
        class: 'more-label',
        x: n.x.toFixed(1),
        y: (n.y + LAYER_GAP * 0.62).toFixed(1),
        'text-anchor': 'middle',
      }, `ほか ${n.more} 件`));
    }

    // ===== 層の名前（左端の固定列。下の層ほど半径が小さいので、固定列なら盤の外に出る）=====
    for (let d = 1; d <= 4; d++) {
      g.append(s('text', {
        class: 'layer-label',
        x: (CX - R_TOP - 30).toFixed(1),
        y: (layerY[d] ?? 0).toFixed(1),
        'text-anchor': 'end',
        'dominant-baseline': 'middle',
      }, LAYER_LABELS[d] ?? ''));
    }

    // ===== 右下の「専門性の深まり」と下向き矢印 =====
    g.append(s('g', { class: 'depth-arrow', role: 'img', 'aria-label': '専門性の深まり。下の層ほど深い' },
      s('path', { class: 'line', d: 'M1214 604 L1214 936' }),
      s('polygon', { class: 'head', points: '1214,972 1200,936 1228,936' }),
      s('text', { class: 'depth-arrow-label', x: 1244, y: 600 }, '専門性の深まり')));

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
    if (!this.live) return; // 平面盤が出ているときは、平面盤の --k を上書きしない
    // 盤の文字の大きさを画面上で保つ（CSS の --k で割る）。近づいたら結晶の名前も出す
    this.svg.style.setProperty('--k', this.cam.k.toFixed(4));
    this.svg.classList.toggle('near', this.cam.k >= 2);
    this.svg.classList.toggle('far', this.cam.k < 0.45);
    this.svg.classList.toggle('tiny', this.cam.k < 0.3);
  }

  fit(): void {
    if (!this.live) return; // 平面盤が出ているときは、平面盤の文字倍率（--k）を触らない
    const v = this.viewRect();
    const PAD = 28; // 層の楕円も枝の外接矩形も、画面の縁から 28px は空ける
    const w = Math.max(1, v.w - 2 * PAD);
    const h = Math.max(1, v.h - 2 * PAD);
    // 測れない環境（まだ描いていない・隠れている）のときの見込み。層の楕円と、左端の層の名前の列を含める
    const guessW = 2 * R_TOP + 200;
    const guessH = 2 * (R_TOP * SQUASH + LAYER_GAP * 1.5 + 40);
    let k = Math.max(0.12, Math.min(w / guessW, h / guessH));
    // 盤の文字は --k で画面上の大きさを保つので、倍率を変えると外接矩形も変わる。数回やり直して収束させる
    for (let i = 0; i < 4; i++) {
      this.svg.style.setProperty('--k', k.toFixed(4));
      const b = bboxOf(this.world);
      if (!b) break;
      k = Math.max(0.12, Math.min(w / b.width, h / b.height));
    }
    this.svg.style.setProperty('--k', k.toFixed(4));
    const b = bboxOf(this.world);
    // 実際の外接矩形（層の名前の列・枝・部門名を含む）を、viewRect の真ん中に置く
    const cx = b ? b.x + b.width / 2 : CX;
    const cy = b ? b.y + b.height / 2 : CY + LAYER_GAP;
    this.cam = { k, x: v.x + v.w / 2 - cx * k, y: v.y + v.h / 2 - cy * k };
    this.apply();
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

  /** 平面盤と SVG を共有するので、スフィアが出ていないあいだは操作を受けない */
  private active(): boolean {
    return this.live;
  }

  private bindGestures(): void {
    const svg = this.svg;
    svg.addEventListener('wheel', (e) => {
      if (!this.active()) return;
      e.preventDefault();
      this.zoom(e.deltaY < 0 ? 1.12 : 1 / 1.12, e.clientX, e.clientY);
    }, { passive: false });
    svg.addEventListener('pointerdown', (e) => {
      if (!this.active()) return;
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
