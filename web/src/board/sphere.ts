/**
 * スフィア盤の幾何（純関数。DOM を触らない）。
 *
 * 面（本部）＝角度、深さ（Lv）＝下へ積んだ層。中心 (700, 360) の楕円を 90° ずつ 4 つの部門に分け、
 * 一番上の層（Lv1）に結晶を置く。選んだ技から下へ、前提の枝をたどって Lv2〜Lv4 の層に子を並べる。
 * 座標は保存せず、そのつど api の並びから決める（決定的。乱数は使わない）。
 *
 * 視点（View: tilt=見下ろし角、yaw=盤の回転）は project と sphereLayout の引数で受け取る。
 * 省略したときは既定（tilt 31°, yaw 0°）で、固定だったころと同じ座標になる。
 *
 * depth の数え方は 2 つある。どちらも「Lv1〜Lv4」で、ここでは次のように使い分ける。
 * - SNode.depth … 1〜4（depthOf の値。そのまま層の番号）
 * - project の depth … 一番上の盤から何層ぶん下か（0 が Lv1 の盤）。sphereLayout は depth - 1 を渡す。
 */

export const CX = 700;
export const CY = 360;
export const LAYER_GAP = 156; // 層の間隔（下向き）
export const R_TOP = 560; // 一番上の盤の半径（world 座標）
export const LAYER_R = [0, 560, 470, 380, 290]; // depth ごとの層の半径（薄い楕円を描くため）

const DEG = Math.PI / 180;

/** 視点。tilt＝見下ろし角（0=真横、90=真上）、yaw＝盤の回転（度）。*/
export interface View {
  tilt: number;
  yaw: number;
}

/** 既定の視点。31°（sin 31° ≒ 0.515）は、固定だったころの SQUASH 0.52 とほぼ同じ */
export const DEFAULT_VIEW: View = { tilt: 31, yaw: 0 };
/** 真横・真上は潰れて読めないので、傾きはこの範囲に止める */
export const TILT_MIN = 6;
export const TILT_MAX = 80;
/** 1px あたりの回し具合（度）。ドラッグの量から視点を決める */
export const YAW_PER_PX = 0.4;
export const TILT_PER_PX = 0.3;
/** 楕円の縦つぶし（既定の視点の sin）。tilt=31° で 0.515 */
export const SQUASH = Math.sin(DEFAULT_VIEW.tilt * DEG);

export interface SphereSection {
  id: string;
  name: string;
  color: string;
  sort: number;
}

export interface SphereCrystal {
  id: string;
  name: string;
  stage: number | null;
  requires: string[];
  light: number | null;
  pending: boolean;
  state: string;
  section_ids?: string[];
}

export interface SphereField {
  id: string;
  name: string;
  sort: number;
  section_ids: string[];
  crystals: SphereCrystal[];
}

export interface SphereBoard {
  sections: SphereSection[];
  fields: SphereField[];
}

export interface Sector {
  sectionId: string;
  name: string;
  color: string;
  a0: number;
  a1: number;
  mid: number;
}

export interface SNode {
  id: string;
  x: number;
  y: number;
  depth: number;
  sectionId: string;
  fieldId: string;
  angle: number;
  radius: number;
  crystal: SphereCrystal;
  shared: boolean;
  locked: boolean;
  /** この結晶をぶら下げている親の id（Lv1 の結晶は持たない）*/
  parent?: string;
  /** 共有技の「主たる本部」（色に使う。無ければ sectionId と同じ）*/
  primarySectionId?: string;
  /** 兄弟が 5 件を超えたとき、描かなかった数（親にだけ付く）*/
  more?: number;
}

export interface SLink {
  from: string;
  to: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

/** 深度は 4 で頭打ち（それより深い段階は深層として扱う）*/
export const MAX_DEPTH = 4;
// 同じ分野の中では、半径をこの順に繰り返して散らす
const LAYER_CYCLE = [0.5, 0.74, 0.92] as const;
// Lv1 が 1 件も無い分野にも、切れ目が分かるだけの幅を残す
const MIN_FIELD_SPAN = 7;
// 兄弟は最大 5 件まで描く（6 件以上は「ほか N 件」にまとめる）
const MAX_SIBLINGS = 5;

const rad = (d: number): number => (d * Math.PI) / 180;

/** 親の下に並べるときの間隔（n は描く兄弟の数）*/
const siblingGap = (n: number): number => (n <= 2 ? 150 : n === 3 ? 118 : 92);

/** stage をそのまま深さにする（未設定は Lv1。勝手に深くしない）。*/
export function depthOf(c: { stage: number | null }): number {
  return c.stage ?? 1;
}

const nodeDepth = (c: { stage: number | null }): number =>
  Math.max(1, Math.min(MAX_DEPTH, depthOf(c)));

/** 視点の縦つぶし（sin(tilt)）。tilt=90° で 1（真円）、tilt=0° で 0（真横）*/
export function squashOf(view: View = DEFAULT_VIEW): number {
  return Math.sin(view.tilt * DEG);
}

/** 傾きを読める範囲（6°〜80°）に収める */
export function clampTilt(tilt: number): number {
  return Math.max(TILT_MIN, Math.min(TILT_MAX, tilt));
}

/**
 * ドラッグ（dx, dy px）で視点を回す。dx は盤の回転（1px ≒ 0.4°）、dy は見下ろし角（1px ≒ 0.3°）。
 * 右へ引くと手前の縁が右へ、下へ引くと盤が倒れて真横に近づく（回転盤を手で回す向き）。
 */
export function turn(view: View, dxPx: number, dyPx: number): View {
  return { yaw: view.yaw - dxPx * YAW_PER_PX, tilt: clampTilt(view.tilt - dyPx * TILT_PER_PX) };
}

/**
 * 楕円の盤の上へ投影する。depth は「一番上の盤から何層ぶん下か」（0 が Lv1 の盤）。
 * x = CX + r·cos(角度 + yaw)、y = CY + r·sin(角度 + yaw)·sin(tilt) + depth·LAYER_GAP。
 * view を省略すると既定の視点（tilt 31°, yaw 0°）＝固定だったころと同じ座標。
 */
export function project(radius: number, angleDeg: number, depth: number, view: View = DEFAULT_VIEW): { x: number; y: number } {
  const a = (angleDeg + view.yaw) * DEG;
  return {
    x: CX + radius * Math.cos(a),
    y: CY + radius * Math.sin(a) * squashOf(view) + depth * LAYER_GAP,
  };
}

/**
 * 前提の灯が足りないか（SP-BD-01 / 既存 api の prerequisite_gap と同じ規則）。
 * 前提 P の段階 N に対して、P の灯が N 以上であることを要る。
 * P が盤に無い・P の段階が未設定・灯が見えない（未ログイン等）のときは止めない。
 */
export function lockedNow(c: SphereCrystal, byId: Map<string, SphereCrystal>): boolean {
  return lockBlocker(c, byId) !== null;
}

/** 灯りが足りない前提のうち、最初の 1 つ（描画の言葉づくりに使う）*/
export function lockBlocker(
  c: SphereCrystal,
  byId: Map<string, SphereCrystal>,
): { crystal: SphereCrystal; need: number } | null {
  if (c.light === null) return null; // 自分の灯が見えないときは判定しない
  for (const rid of c.requires ?? []) {
    const p = byId.get(rid);
    if (!p) continue; // 盤に無い前提は止めない
    if (p.stage === null) continue; // 段階が未設定の前提は止めない
    if (p.light === null) continue; // 前提の灯が見えないときも止めない
    if (p.light < p.stage) return { crystal: p, need: p.stage };
  }
  return null;
}

/**
 * 盤の配置。Lv1 は部門のセクターに散らし、選んだ技から下へ前提の枝をたどって子を層に並べる。
 * 返す nodes は結晶の id を鍵にする。共有技は 2 つ目の本部にも置くので、その分だけ
 * `<id>@<本部 id>` を鍵にする（同じ結晶が 2 つのセクターに出る）。
 */
export function sphereLayout(
  board: SphereBoard,
  selected: string | null,
  view: View = DEFAULT_VIEW,
): { nodes: Map<string, SNode>; links: SLink[]; sectors: Sector[]; layerY: number[] } {
  const nodes = new Map<string, SNode>();
  const links: SLink[] = [];
  const layerY = [0, CY, CY + LAYER_GAP, CY + 2 * LAYER_GAP, CY + 3 * LAYER_GAP];

  const fields = board.fields ?? [];
  const sections = [...(board.sections ?? [])].sort((a, b) => a.sort - b.sort || a.id.localeCompare(b.id));
  const span = sections.length ? 360 / sections.length : 0;
  const sectors: Sector[] = sections.map((sec, i) => ({
    sectionId: sec.id,
    name: sec.name,
    color: sec.color,
    a0: -180 + i * span,
    a1: -180 + (i + 1) * span,
    mid: -180 + i * span + span / 2,
  }));
  const sectorIds = new Set(sectors.map((s) => s.sectionId));

  // 結晶は id で引く。並びは api のまま（兄弟の順を決めるのに使う）
  const all: SphereCrystal[] = [];
  const byId = new Map<string, SphereCrystal>();
  const fieldOf = new Map<string, SphereField>();
  for (const f of fields) {
    for (const c of f.crystals ?? []) {
      if (byId.has(c.id)) continue;
      byId.set(c.id, c);
      fieldOf.set(c.id, f);
      all.push(c);
    }
  }
  const order = new Map(all.map((c, i) => [c.id, i] as const));

  // その分野の結晶が、どの本部に出るか（分野の所属＋結晶の section_ids）
  const shownCache = new Map<string, Set<string>>();
  const shownIn = (f: SphereField, c: SphereCrystal): Set<string> => {
    const key = `${f.id}\u0000${c.id}`;
    const hit = shownCache.get(key);
    if (hit) return hit;
    const out = new Set<string>();
    for (const id of f.section_ids ?? []) if (sectorIds.has(id)) out.add(id);
    for (const id of c.section_ids ?? []) if (sectorIds.has(id)) out.add(id);
    shownCache.set(key, out);
    return out;
  };
  const sharedOf = (c: SphereCrystal): boolean => {
    const f = fieldOf.get(c.id);
    return f ? shownIn(f, c).size >= 2 : false;
  };

  // 共有技の「主たる本部」（結晶の section_ids の先頭、無ければ分野の所属の先頭）
  const primary = new Map<string, string>();
  for (const c of all) {
    const f = fieldOf.get(c.id);
    if (!f) continue;
    const first = (c.section_ids ?? []).find((id) => sectorIds.has(id));
    const home = first ?? (f.section_ids ?? []).find((id) => sectorIds.has(id));
    if (home) primary.set(c.id, home);
  }

  // ===== Lv1 の結晶を部門のセクターに置く =====
  for (const sec of sectors) {
    const groups = fields
      .map((f) => {
        const lv1 = (f.crystals ?? []).filter((c) => nodeDepth(c) === 1);
        const cs = lv1.filter((c) => shownIn(f, c).has(sec.sectionId));
        return { f, cs, home: (f.section_ids ?? []).includes(sec.sectionId) };
      })
      .filter((x) => x.home || x.cs.length > 0)
      .sort((p, q) => p.f.sort - q.f.sort || p.f.id.localeCompare(q.f.id));
    if (!groups.length) continue;

    const zero = groups.filter((g) => g.cs.length === 0).length;
    const total = groups.reduce((s, g) => s + g.cs.length, 0);
    const minSpan = Math.min(MIN_FIELD_SPAN, span / Math.max(1, groups.length));
    const room = Math.max(0, span - zero * minSpan);
    const denom = total > 0 ? total : Math.max(1, groups.length - zero);
    let a = sec.a0;
    for (const g of groups) {
      const n = g.cs.length;
      const w = n === 0 ? minSpan : (room * n) / denom;
      for (let i = 0; i < n; i++) {
        const c = g.cs[i];
        if (!c) continue;
        // 同じ分野の中では角度を等分し、半径を 3 通りに繰り返して散らす
        const angle = a + (w * (i + 0.5)) / n;
        const radius = R_TOP * (LAYER_CYCLE[i % LAYER_CYCLE.length] ?? 1);
        const p = project(radius, angle, 0, view);
        const key = primary.get(c.id) === sec.sectionId ? c.id : `${c.id}@${sec.sectionId}`;
        if (nodes.has(key)) continue;
        nodes.set(key, {
          id: c.id,
          x: p.x,
          y: p.y,
          depth: 1,
          sectionId: sec.sectionId,
          fieldId: g.f.id,
          angle,
          radius,
          crystal: c,
          shared: shownIn(g.f, c).size >= 2,
          locked: lockedNow(c, byId),
          primarySectionId: primary.get(c.id) ?? sec.sectionId,
        });
      }
      a += w;
    }
  }

  // ===== 前提の枝（親 → 子。深さが 1 つ下がるものだけ）=====
  const kids = new Map<string, SphereCrystal[]>();
  for (const c of all) {
    const d = nodeDepth(c);
    if (d <= 1) continue;
    const seenReq = new Set<string>();
    for (const rid of c.requires ?? []) {
      if (seenReq.has(rid)) continue;
      seenReq.add(rid);
      const p = byId.get(rid);
      if (!p || nodeDepth(p) !== d - 1) continue;
      const list = kids.get(rid) ?? [];
      list.push(c);
      kids.set(rid, list);
    }
  }

  /** 1 つの子を親の真下に置く（段階が飛んでいて、兄弟の枝に無いとき）*/
  const placeOne = (parent: SNode, c: SphereCrystal): SNode => {
    const hit = nodes.get(c.id);
    if (hit) return hit;
    const d = nodeDepth(c);
    const node: SNode = {
      id: c.id,
      x: parent.x,
      y: parent.y + Math.max(1, d - parent.depth) * LAYER_GAP,
      depth: d,
      sectionId: parent.sectionId,
      fieldId: parent.fieldId,
      angle: parent.angle,
      radius: parent.radius,
      crystal: c,
      shared: sharedOf(c),
      locked: lockedNow(c, byId),
      parent: parent.id,
      primarySectionId: primary.get(c.id) ?? parent.sectionId,
    };
    nodes.set(c.id, node);
    links.push({ from: parent.id, to: c.id, x1: parent.x, y1: parent.y, x2: node.x, y2: node.y });
    return node;
  };

  /** 親の下に子を並べる。x は親の x を中心に扇状へ広げ、y は層のぶん下げる */
  const placeKids = (parent: SNode, list: SphereCrystal[]): SNode[] => {
    const shown = Math.min(list.length, MAX_SIBLINGS);
    const gap = siblingGap(shown);
    const out: SNode[] = [];
    for (let i = 0; i < shown; i++) {
      const c = list[i];
      if (!c) continue;
      const hit = nodes.get(c.id);
      if (hit) {
        out.push(hit);
        continue;
      }
      const d = nodeDepth(c);
      const node: SNode = {
        id: c.id,
        x: parent.x + (i - (shown - 1) / 2) * gap,
        y: parent.y + Math.max(1, d - parent.depth) * LAYER_GAP,
        depth: d,
        sectionId: parent.sectionId,
        fieldId: parent.fieldId,
        angle: parent.angle,
        radius: parent.radius,
        crystal: c,
        shared: sharedOf(c),
        locked: lockedNow(c, byId),
        parent: parent.id,
        primarySectionId: primary.get(c.id) ?? parent.sectionId,
      };
      nodes.set(c.id, node);
      links.push({ from: parent.id, to: c.id, x1: parent.x, y1: parent.y, x2: node.x, y2: node.y });
      out.push(node);
    }
    if (list.length > shown) parent.more = list.length - shown;
    return out;
  };

  // ===== 選んだ技から上へ（根までの経路）=====
  if (selected) {
    const sel = byId.get(selected);
    if (sel) {
      const path: SphereCrystal[] = [];
      const visited = new Set<string>();
      let cur: SphereCrystal | undefined = sel;
      while (cur) {
        path.push(cur);
        visited.add(cur.id);
        const d = nodeDepth(cur);
        if (d <= 1) break;
        // 親は深さが小さいものを優先。輪や複数親があっても止まらない
        let next: SphereCrystal | undefined;
        let nextDepth = Number.POSITIVE_INFINITY;
        for (const rid of cur.requires ?? []) {
          const p = byId.get(rid);
          if (!p || visited.has(p.id)) continue;
          const pd = nodeDepth(p);
          if (pd >= d) continue;
          if (
            !next ||
            pd < nextDepth ||
            (pd === nextDepth && (order.get(p.id) ?? 0) < (order.get(next.id) ?? 0))
          ) {
            next = p;
            nextDepth = pd;
          }
        }
        cur = next;
      }
      path.reverse(); // 根 → … → 選んだ技

      // 経路の根が盤に置かれていなければ、その結晶は見えない。Lv1 だけのまま返す
      const root = nodes.get(path[0]?.id ?? '');
      if (!root) return { nodes, links, sectors, layerY };

      // 経路の各結晶の子を、親の下に木として置く（経路の親子もここに含まれる）
      let curNode = root;
      for (let i = 1; i < path.length; i++) {
        const c = path[i];
        if (!c) continue;
        const placed = placeKids(curNode, kids.get(curNode.id) ?? []);
        // 段階が飛んでいる（1 → 3 など）と、兄弟の枝には入らない。そのときは真下に置く
        curNode = placed.find((n) => n.id === c.id) ?? nodes.get(c.id) ?? placeOne(curNode, c);
      }
      // 選んだ技の下は、枝の先まで（深さ 4 まで）たどる
      const done = new Set<string>([curNode.id]);
      const queue: SNode[] = [curNode];
      while (queue.length) {
        const node = queue.shift();
        if (!node) break;
        const placed = placeKids(node, kids.get(node.id) ?? []);
        for (const n of placed) {
          if (done.has(n.id)) continue;
          done.add(n.id);
          queue.push(n);
        }
      }
    }
  }

  return { nodes, links, sectors, layerY };
}
