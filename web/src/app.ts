/**
 * 技晶盤の画面（WebUI機能詳細設計書 MSCB-UI-001、設計案 2026-11-14 承認）。
 * 役割で使える視点・機能だけを出す（DF-01、UR-08）。灯をともすのは担当の人の「妥当と認める」だけ。
 */
import { ApiError, del, get, newKey, post, put } from './api';
import type { BattleItem, Board, CertReq, Crystal, Me, WishResult } from './api';
import { openBattle } from './battle';
import { viewRectFor } from './board/frame';
import { cellAria, cellText } from './board/matrix';
import { areasForSection, filterFields, defaultSection } from './board/sections';
import type { SphereBoard } from './board/sphere';
import { SphereView } from './board/sphere-view';
import { BoardView } from './board/view';
import { $, clear, h } from './dom';
import { LIGHTS, titleOf, viewsFor, type View } from './rules';
import { setMuted, sfx } from './sound';
import { openSphereSheet, openSuccession, type PanelCtx } from './sphere-sheet';

type Mode = 'book' | 'wish' | 'battles' | 'mentor' | 'rite' | 'changes' | 'map' | 'versions' | 'admin' | 'about' | 'crystal'
  | 'sheet' | 'succession';

const VIEWS: Record<View, { label: string; short: string; roles: string[]; dock: [Mode, string][]; home: Mode }> = {
  young: { label: '若手技師', short: '若手', roles: ['learner'], home: 'book',
    dock: [['book', '技師の書'], ['sheet', 'スフィアシート'], ['wish', 'こうなりたい'], ['battles', '現場の戦い'], ['mentor', '師匠を探す']] },
  vet: { label: 'ベテラン・専門者', short: 'ベテラン', roles: ['supervisor', 'expert'], home: 'rite',
    dock: [['rite', '認定の儀'], ['changes', '案の確認']] },
  exec: { label: '経営・WG', short: '経営・WG', roles: ['exec'], home: 'map',
    dock: [['map', '技術の見取り図'], ['succession', '技術継承'], ['versions', '盤の版'], ['changes', '案の確認']] },
  adm: { label: '管理', short: '管理', roles: ['admin'], home: 'admin',
    dock: [['admin', '管理'], ['versions', '盤の版'], ['changes', '案の確認']] },
};

interface State {
  me: Me;
  view: View;
  mode: Mode;
  board: Board | null;
  section: string | null;
  version: number | null; // 経営・WG・管理者が過去の版・案の版を見ているとき
  selected: string | null;
  guide: string[];
  risk: Record<string, string> | null;
  todo: number;
}

let S: State;
let view: BoardView;
let sview: SphereView;

// 盤の見え方。スフィア＝部門（角度）と深さ（下の層）、平面＝これまでの盤。選んだ方は端末に残す
const MODE_KEY = 'mscb-board-mode';
function readBoardMode(): 'sphere' | 'flat' {
  try {
    const v = localStorage.getItem(MODE_KEY);
    if (v === 'flat' || v === 'sphere') return v;
  } catch {
    /* 端末に残せないときは、既定の見え方で動く */
  }
  return 'sphere';
}
function writeBoardMode(m: 'sphere' | 'flat'): void {
  try {
    localStorage.setItem(MODE_KEY, m);
  } catch {
    /* 同上 */
  }
}
let boardMode: 'sphere' | 'flat' = readBoardMode();

/** いま見えている盤。拡大・移動・全体表示は、こちらへ渡す */
function boardView(): BoardView | SphereView {
  return boardMode === 'sphere' ? sview : view;
}
function fitBoard(): void {
  boardView().fit();
}

export function toast(msg: string, btn?: string, act?: () => void): void {
  const t = $('#toast');
  clear(t, msg, btn && act ? h('button', { type: 'button', onclick: () => { t.style.display = 'none'; act(); } }, btn) : null);
  t.style.display = 'block';
  window.setTimeout(() => (t.style.display = 'none'), btn ? 7000 : 3600);
}

function fail(e: unknown): void {
  toast(e instanceof ApiError ? e.message : 'うまくいきませんでした。時間をおいて、もう一度お試しください。');
}

const has = (r: string): boolean => S.me.roles.includes(r);
const views = (): View[] => viewsFor(S.me.roles);

// ===== 起動 =====
export async function start(): Promise<void> {
  const svg = $('#board') as unknown as SVGSVGElement;
  view = new BoardView(svg);
  sview = new SphereView(svg);
  // 盤を収める領域は、HUD の実際の高さから決める（本部タブで2段目が増え、狭い画面では折り返すため）
  const rect = (): { x: number; y: number; w: number; h: number } => {
    const hud = document.getElementById('hud');
    const top = (hud?.offsetHeight ?? 54) + 24;
    const panel = document.body.classList.contains('panel-open');
    const panelEl = document.getElementById('panel');
    return viewRectFor({
      width: innerWidth,
      height: innerHeight,
      top,
      panelOpen: panel,
      panelTop: panel && panelEl ? panelEl.getBoundingClientRect().top : null,
    });
  };
  view.viewRect = rect;
  sview.viewRect = rect;
  document.body.classList.toggle('sphere-mode', boardMode === 'sphere');
  $('#zin').addEventListener('click', () => boardView().zoom(1.25));
  $('#zout').addEventListener('click', () => boardView().zoom(0.8));
  $('#zfit').addEventListener('click', () => fitBoard());
  let me: Me;
  try {
    me = await get<Me>('/me');
  } catch (e) {
    if (e instanceof ApiError && e.code === 'not_registered') return notRegistered(e.message);
    return fatal(e);
  }
  const vs0 = viewsFor(me.roles);
  S = { me, view: vs0[0] ?? 'young', mode: 'book', board: null, section: null, version: null, selected: null, guide: [], risk: null, todo: 0 };
  S.mode = VIEWS[S.view].home;
  applySettings();
  if (me.consent_required) return consent();
  await enter();
}

function notRegistered(msg: string): void {
  const o = h('div', { class: 'overlay', role: 'alertdialog', 'aria-label': '利用の登録がありません' },
    h('div', { class: 'win' }, h('h2', {}, '技晶盤'), h('p', {}, msg)));
  document.body.append(o);
}

function fatal(e: unknown): void {
  const o = h('div', { class: 'overlay', role: 'alertdialog' },
    h('div', { class: 'win' }, h('h2', {}, '技晶盤'), h('p', {}, e instanceof ApiError ? e.message : String(e)),
      h('button', { type: 'button', class: 'btn pri', onclick: () => location.reload() }, 'もう一度開く')));
  document.body.append(o);
}

function applySettings(): void {
  setMuted(!S.me.settings.sound);
  document.body.classList.toggle('calm', S.me.settings.reduce_motion);
}

// S-20 はじめの同意
async function consent(): Promise<void> {
  let text: { version: number; body: { title: string; items: { head: string; text: string }[] } };
  try {
    text = await get('/me/consent-text');
  } catch (e) {
    return fatal(e);
  }
  const o = h('div', { class: 'overlay', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'cs-t' });
  const agree = h('button', { type: 'button', class: 'btn pri', onclick: async () => {
    try {
      await post('/me/consent', { version: text.version });
      o.remove();
      S.me.consent_required = false;
      await enter();
    } catch (e) { fail(e); }
  } }, '同意して、盤をひらく');
  const no = h('button', { type: 'button', class: 'btn', onclick: () => {
    clear(o.firstElementChild!, h('h2', {}, text.body.title), h('p', {}, 'このタブを閉じてください。あとからでも、開き直せば同意できます。'));
  } }, '同意しない');
  o.append(h('div', { class: 'win' },
    h('div', { class: 'lead' }, `同意の版 ${text.version}`),
    h('h2', { id: 'cs-t' }, text.body.title),
    h('div', { class: 'grid2' }, ...text.body.items.map((i) => h('div', { class: 'card' }, h('h4', {}, i.head), h('p', {}, i.text)))),
    h('div', { class: 'rowb' }, agree, no)));
  document.body.append(o);
  agree.focus();
}

async function enter(): Promise<void> {
  watchHudHeight();
  drawHud();
  await loadBoard();
  await refreshCounts();
  drawDock();
  await go(S.mode, false);
  fitBoard();
  addEventListener('resize', () => fitBoard());
  startPolling();
}

// ===== 反映（最新の盤を読み直す） =====
let pollTimer: number | undefined;

/**
 * HUD の高さは、書（パネル）の位置と高さの基準になる。中身の増減（本部タブ・見え方の切替）で
 * 高さが変わるたびに測り直す（測り損ねると、狭い画面で書の閉じるボタンが HUD の下に潜る）
 */
let hudWatched = false;
function watchHudHeight(): void {
  if (hudWatched) return;
  const hud = document.getElementById('hud');
  if (!hud || typeof ResizeObserver === 'undefined') return;
  hudWatched = true;
  const set = (): void => document.documentElement.style.setProperty('--hud-h', `${hud.offsetHeight}px`);
  new ResizeObserver(set).observe(hud);
  set();
}

/** 30秒ごとに公開版の番号だけを見に行く。変わっていたら「反映」を促す（リアルタイムの代わり） */
function startPolling(): void {
  if (pollTimer !== undefined) return;
  pollTimer = window.setInterval(() => {
    void checkFresh();
  }, 30_000);
}

async function checkFresh(): Promise<void> {
  if (document.hidden || S.version) return; // 過去の版を見ているときは、勝手に新しい版へ切り替えない
  try {
    const latest = await get<Board>('/board');
    if (S.board && latest.version.no !== S.board.version.no) {
      toast(`盤が新しくなりました（版 ${latest.version.no}）。`, '反映', () => {
        void renew();
      });
    }
  } catch {
    /* 届かないときは、次の機会に確かめる */
  }
}

/** 「反映」ボタン。公開版を取り直して描き直す */
async function renew(): Promise<void> {
  const before = S.board?.version.no ?? null;
  await loadBoard();
  const after = S.board?.version.no ?? null;
  if (after !== null && after !== before) toast(`版 ${after} にしました。`);
  else toast(`最新にしました（版 ${after ?? '—'}）。`);
}

/** 見え方の切替（スフィア / 平面） */
function setBoardMode(m: 'sphere' | 'flat'): void {
  if (boardMode === m) return;
  boardMode = m;
  writeBoardMode(m);
  document.body.classList.toggle('sphere-mode', m === 'sphere');
  drawHud();
  drawBoard();
  fitBoard();
  toast(m === 'sphere' ? 'スフィア盤にしました。ドラッグで上下左右に回せます。' : '平面の盤にしました。');
}

// ===== 盤 =====
const SEEN_KEY = (): string => `mscb-seen-${S.me.id}`;

async function loadBoard(): Promise<void> {
  try {
    S.board = await get<Board>(`/board${S.version ? `?version=${S.version}` : ''}`);
  } catch (e) {
    return fail(e);
  }
  if (!S.board.sections?.some((s) => s.id === S.section)) S.section = defaultSection(S.board);
  drawBoard();
  drawHud();
  if (has('learner') && !S.version) celebrate();
}

/**
 * 灯がともったとき、結晶が光り、音が鳴る（FR-BD-04）。演出を1人1度にするため、前に見た灯の数だけを端末に残して比べる。
 * 正はサーバーの灯の履歴。端末の値が消えても、演出が出ないだけで記録には影響しない。
 */
function celebrate(): void {
  const now: Record<string, number> = {};
  for (const c of allCrystals()) if (c.light) now[c.id] = c.light;
  let prev: Record<string, number> | null = null;
  try {
    const raw = localStorage.getItem(SEEN_KEY());
    prev = raw ? (JSON.parse(raw) as Record<string, number>) : null;
    localStorage.setItem(SEEN_KEY(), JSON.stringify(now));
  } catch {
    return;
  }
  if (!prev) return;
  const up = allCrystals().filter((c) => (c.light ?? 0) > (prev?.[c.id] ?? 0));
  const first = up[0];
  if (!first) return;
  window.setTimeout(() => {
    boardView().focus(first.id);
    boardView().burst(first.id);
    sfx('chime');
    toast(`「${first.name}」に、${LIGHTS[(first.light ?? 1) - 1]}の灯がともった。`);
  }, 400);
}

const allCrystals = (): Crystal[] => S.board?.fields.flatMap((f) => f.crystals) ?? [];
const visible = (): Crystal[] => allCrystals().filter((c) => c.state !== 'dormant');

function drawBoard(): void {
  if (!S.board) return;
  const select = (id: string): void => {
    S.selected = id;
    drawBoard();
    void go('crystal');
  };
  if (boardMode === 'sphere') {
    // スフィアは 4 つの本部をまとめて出す（同じ技が複数の部門に出てよい、が今回の要件）。
    // 選んだ本部の外は淡くする（本部タブは、どの部門を強く見るかの切替になる）
    const sb: SphereBoard = { sections: S.board.sections ?? [], fields: S.board.fields };
    sview.render(sb, { selected: S.selected, section: S.section, onSelect: select });
    return;
  }
  const b: Board = {
    ...S.board,
    areas: areasForSection(S.board, S.section),
    fields: filterFields(S.board, S.section),
  };
  const sec = S.board.sections?.find((s) => s.id === S.section) ?? null;
  view.render(b, { selected: S.selected, guide: S.view === 'young' ? S.guide : [], risk: S.view === 'exec' ? S.risk : null,
    band: sec?.color ?? null, onSelect: select });
}

// ===== HUD・ドック =====
function drawHud(): void {
  const hud = $('#hud');
  // パネルの上端を HUD の高さに合わせる（本部タブで HUD が 2 段になるため）
  requestAnimationFrame(() => {
    document.documentElement.style.setProperty('--hud-h', `${hud.offsetHeight}px`);
  });
  const vs = views();
  const narrow = innerWidth <= 900;
  const lit = visible().filter((c) => (c.light ?? 0) > 0).length;
  clear(hud,
    h('div', { class: 'brand' }, h('b', {}, '技晶盤'), h('span', {}, 'みらい建設スキルツリー')),
    h('nav', { class: 'views', 'aria-label': '視点' }, ...vs.map((v) => h('button', {
      type: 'button', 'aria-pressed': String(S.view === v), onclick: () => setView(v) }, narrow ? VIEWS[v].short : VIEWS[v].label))),
    h('span', { class: 'sp' }),
    S.version ? h('span', { class: 'tag g' }, `版 ${S.version} を表示中`) : null,
    h('div', { class: 'mode', role: 'group', 'aria-label': '盤の見え方' },
      h('button', { type: 'button', 'aria-pressed': String(boardMode === 'sphere'), onclick: () => setBoardMode('sphere') }, 'スフィア'),
      h('button', { type: 'button', 'aria-pressed': String(boardMode === 'flat'), onclick: () => setBoardMode('flat') }, '平面')),
    // スフィアはドラッグ（または矢印キー）で上下左右に回せる。回しすぎたときの戻り道
    boardMode === 'sphere'
      ? h('button', { type: 'button', class: 'ib', 'aria-label': 'スフィアの視点を戻す', onclick: () => { sview.resetView(); fitBoard(); toast('視点を戻しました。'); } }, '視点を戻す')
      : null,
    h('button', { type: 'button', class: 'ib', onclick: busyClick(renew), title: '最新の盤を読み直す' }, '反映'),
    has('learner') ? h('button', { type: 'button', class: 'ib lamp', onclick: () => go('book') }, '灯った結晶 ', h('b', {}, lit), ` / ${visible().length}`)
      : h('span', { class: 'ib lamp' }, `盤の結晶 ${visible().length}`),
    h('button', { type: 'button', class: 'ib', 'aria-pressed': String(S.me.settings.sound), onclick: () => saveSettings({ sound: !S.me.settings.sound }) },
      S.me.settings.sound ? '音 入' : '音 切'),
    has('admin') ? h('button', { type: 'button', class: 'ib', onclick: () => go('admin') }, '管理') : null,
    // 音声つきの解説ページ（別のタブ）。同じ入口から配信するので、Access のログインのまま開ける
    h('a', { class: 'ib opt', href: '/explainer/index.html', target: '_blank', rel: 'noopener', title: '絵と声で見る、かんたん解説（別のタブ）' }, '🎧 解説'),
    h('button', { type: 'button', class: 'ib opt', onclick: () => go('about') }, 'この盤について'),
    S.board?.sections?.length ? h('nav', { class: 'sections', 'aria-label': '本部' },
      ...S.board.sections.map((s) => h('button', { type: 'button', 'aria-pressed': String(S.section === s.id), style: `--c:${s.color}`,
        onclick: () => { S.section = s.id; drawHud(); drawBoard(); fitBoard(); } }, s.name)),
      boardMode === 'flat' && filterFields(S.board, S.section).length === 0
        ? h('span', { class: 'sections-note' }, 'この本部の技はまだ盤にありません') : null) : null);

}

function drawDock(): void {
  const dock = $('#dock');
  const items = VIEWS[S.view].dock.filter(([m]) => m !== 'changes' || has('expert') || has('exec') || has('admin'));
  clear(dock, ...items.map(([m, label]) => h('button', { type: 'button', 'aria-current': String(S.mode === m), onclick: () => go(m) },
    label, m === 'rite' && S.todo ? h('span', { class: 'badge', 'aria-label': `確認待ち ${S.todo} 件` }, S.todo) : null)));
}

async function refreshCounts(): Promise<void> {
  if (has('supervisor') || has('expert')) {
    try {
      S.todo = (await get<CertReq[]>('/cert-requests?scope=todo')).length;
    } catch {
      S.todo = 0;
    }
  }
}

async function setView(v: View): Promise<void> {
  S.view = v;
  S.selected = null;
  S.version = null;
  await loadBoard();
  drawHud();
  await go(VIEWS[v].home);
  fitBoard();
}

async function saveSettings(patch: Partial<Me['settings']>): Promise<boolean> {
  const next = { ...S.me.settings, ...patch };
  try {
    S.me.settings = await put<Me['settings']>('/me/settings', next);
    applySettings();
    drawHud();
    return true;
  } catch (e) {
    fail(e);
    return false;
  }
}

/** 送信中はボタンを押せなくする（連打の防止）。終わったら戻す */
function busyClick(fn: () => Promise<unknown>): (e: Event) => Promise<void> {
  return async (e: Event) => {
    const btn = e.currentTarget as HTMLButtonElement;
    if (btn.getAttribute('aria-busy') === 'true') return;
    btn.setAttribute('aria-busy', 'true');
    btn.disabled = true;
    try {
      await fn();
    } finally {
      btn.removeAttribute('aria-busy');
      if (btn.isConnected) btn.disabled = false;
    }
  };
}

// ===== 書（パネル） =====
function head(title: string, crumb?: string): HTMLElement {
  return h('div', { class: 'ph' },
    h('h2', { id: 'panel-title', tabindex: -1 }, crumb ? h('span', { class: 'crumb' }, crumb) : null, title),
    h('button', { type: 'button', class: 'x', 'aria-label': '書を閉じる', onclick: closePanel }, '✕'));
}

let opener: HTMLElement | null = null;

function closePanel(): void {
  document.body.classList.remove('panel-open');
  fitBoard();
  if (opener?.isConnected) opener.focus();
}

function reportLink(kind: string, ref: string): HTMLElement {
  return h('button', { type: 'button', class: 'link', onclick: () => reportForm(kind, ref) }, '誤りを報告する');
}

function reportForm(kind: string, ref: string): void {
  const ta = h('textarea', { class: 't', rows: 4, maxlength: 1000, id: 'rp-b' }) as HTMLTextAreaElement;
  const pb = panelBody(head('誤りを報告する', '気づいたことを、専門者に伝える'));
  pb.append(h('p', { class: 'lead' }, `対象: ${ref}`), h('label', { class: 'f', for: 'rp-b' }, '内容（1000文字まで）'), ta,
    h('div', { class: 'rowb' }, h('button', { type: 'button', class: 'btn pri', onclick: async () => {
      try {
        await post('/reports', { target_kind: kind, target_ref: ref, body: ta.value });
        toast('報告しました。ありがとうございます。');
        void go(S.mode === 'crystal' ? 'book' : S.mode);
      } catch (e) { fail(e); }
    } }, '報告する')));
  ta.focus();
}

function panelBody(header: HTMLElement): HTMLElement {
  const p = $('#panel');
  const pb = h('div', { class: 'pb' });
  clear(p, header, pb);
  document.body.classList.add('panel-open');
  return pb;
}

function loading(pb: HTMLElement): void {
  clear(pb, h('div', { class: 'sk' }), h('div', { class: 'sk' }), h('div', { class: 'sk' }), h('p', { class: 'sr', role: 'status' }, '読み込み中'));
}

export async function go(mode: Mode, focus = true): Promise<void> {
  const from = document.activeElement as HTMLElement | null;
  if (from && !from.closest('#panel')) opener = from;
  S.mode = mode;
  drawDock();
  const render: Record<Mode, () => Promise<void>> = {
    book: pBook, wish: pWish, battles: pBattles, mentor: pMentor, rite: pRite, changes: pChanges, map: pMap,
    versions: pVersions, admin: pAdmin, about: pAbout, crystal: pCrystal, sheet: pSheet, succession: pSuccession,
  };
  try {
    await render[mode]();
  } catch (e) {
    fail(e);
  }
  fitBoard();
  if (focus && S.mode === mode) document.getElementById('panel-title')?.focus({ preventScroll: true });
}

const lv4 = (n: number, pending = false, c?: string): HTMLElement =>
  h('span', { class: 'lv4', role: 'img', 'aria-label': `灯 ${n} / 4${pending ? '、認定待ち' : ''}`, style: c ? `--c:${c}` : undefined },
    ...[0, 1, 2, 3].map((i) => h('i', { class: i < n ? 'on' : pending && i === n ? 'pd' : '' })));

// 段階の名前。画面では Lv を併記する（決定 2026-11-17）
const STAGE_NAMES: Record<number, string> = { 1: '基本', 2: '専門', 3: '高度', 4: '深層' };

// 技師の書（SP-BK）
async function pBook(): Promise<void> {
  const pb = panelBody(head('技師の書', '自分の歩み（自分だけに見える）'));
  loading(pb);
  const battles = await get<BattleItem[]>('/battles');
  const V = visible();
  const lit = V.filter((c) => (c.light ?? 0) > 0).length;
  const sum = V.reduce((a, c) => a + (c.light ?? 0), 0);
  const pend = V.filter((c) => c.pending);
  const next = battles.find((b) => b.status === 'open' || b.status === 'won');
  const fields = (S.board?.fields ?? []).map((f) => {
    const v = f.crystals.filter((c) => c.state !== 'dormant');
    return { f, n: v.length, sum: v.reduce((a, c) => a + (c.light ?? 0), 0) };
  });
  const act = fields.filter((x) => x.sum > 0).sort((a, b) => b.sum / b.n - a.sum / a.n);
  const rest = fields.filter((x) => x.sum === 0);
  const color = new Map(S.board?.areas.map((a) => [a.id, a.color]));
  clear(pb,
    h('div', { class: 'kp' },
      h('div', {}, h('b', {}, lit), `灯った結晶 / ${V.length}`),
      h('div', {}, h('b', {}, sum), `灯の合計 / ${V.length * 4}`),
      h('div', {}, h('b', { style: 'font-size:16px;line-height:33px' }, titleOf(sum)), '称号')),
    h('p', { class: 'lead' }, `すべての結晶に灯をともすまで、あと ${V.length - lit} 個。`),
    h('h3', {}, '認定待ち'),
    pend.length ? h('div', {}, ...pend.map((c) => h('div', { class: 'card hl' }, h('span', { class: 'tag g' }, '◇ 確認待ち'), ' ', c.name)))
      : h('p', { class: 'lead' }, '確認を待っている申請はありません。'),
    h('h3', {}, '次の戦い'),
    next ? h('div', { class: 'card' }, h('h4', {}, next.foe_name), h('div', { class: 'meta' }, `${next.crystal_name} — ${LIGHTS[next.light - 1]}の灯`),
      h('button', { type: 'button', class: 'btn pri', onclick: (e: Event) => fight(next.id, e.currentTarget as HTMLElement) }, '挑む'))
      : h('p', { class: 'lead' }, 'いま挑める戦いはありません。'),
    h('h3', {}, '歩んできた分野'),
    ...act.map((x) => h('div', { class: 'bar' }, h('span', {}, x.f.name),
      h('i', {}, h('span', { style: `width:${Math.round((x.sum / (x.n * 4)) * 100)}%;--c:${color.get(x.f.area_id) ?? '#f5e2a8'}` })),
      h('span', { class: 'lead' }, `${x.sum}/${x.n * 4}`))),
    rest.length ? h('div', {}, h('h3', {}, 'まだ踏み入れていない分野'), h('p', { class: 'lead' }, rest.map((x) => x.f.name).join('、'))) : null);
}

// 結晶の書（S-11）と、実績の申請（S-21）
async function pCrystal(): Promise<void> {
  const id = S.selected;
  if (!id) return pBook();
  const pb = panelBody(head('…'));
  loading(pb);
  const c = await get<{ id: string; name: string; learn: string; field_name: string; state: string; light?: number;
    battles?: BattleItem[] }>(`/crystals/${encodeURIComponent(id)}`);
  if (S.mode !== 'crystal' || S.selected !== id) return;
  const header = head(c.name, c.field_name);
  const body = panelBody(header);
  if (c.state === 'dormant') {
    body.append(h('p', {}, 'この場所には、ベテランの経験の中にだけある技が眠っています。'),
      h('p', { class: 'lead' }, 'AIが社内資料や聞き取りの記録から種を見つけ、語り手本人が内容を確かめると、新しい結晶として盤に生まれます。'));
    return;
  }
  const light = c.light ?? 0;
  body.append(
    c.state === 'fading' ? h('p', {}, h('span', { class: 'tag c' }, '風化中'), ' 次の版で盤から消える予定です。導きの線と戦いの対象から外れます。') : '',
    h('p', {}, c.learn || '（学ぶことは準備中です）'));
  // 前提の技（Lv2 以上の高度な技は、決められた技の灯がそろうと点灯できる。2026-11-18 の要件）
  const mine = allCrystals().find((x) => x.id === id);
  const reqs = (mine?.requires ?? [])
    .map((rid) => allCrystals().find((x) => x.id === rid))
    .filter((x): x is Crystal => x !== undefined);
  const unmet = reqs.filter((r) => r.stage !== null && (r.light ?? 0) < r.stage);
  if (reqs.length) {
    body.append(h('h3', {}, '前提の技'),
      h('p', { class: 'lead' }, 'この技の灯をともすには、次の技の灯がそろっている必要があります。'),
      h('table', { class: 'tb' }, h('caption', { class: 'sr' }, '前提の技と、要る灯'),
        h('tr', {}, h('th', { scope: 'col' }, '技'), h('th', { scope: 'col' }, '要る灯'), h('th', { scope: 'col' }, 'いま'),
          h('th', { scope: 'col' }, '状態')),
        ...reqs.map((r) => h('tr', {},
          h('td', {}, r.name),
          h('td', {}, r.stage ? `Lv${r.stage} ${STAGE_NAMES[r.stage] ?? ''}` : '—'),
          h('td', {}, `灯 ${r.light ?? 0} / 4`),
          h('td', {}, r.stage === null || (r.light ?? 0) >= r.stage ? '✓ 満たしている' : '不足')))),
      unmet.length
        ? h('p', { class: 'card warn' }, `前提の灯が足りないため、いまは申請できません。${unmet.map((r) => `「${r.name}」`).join('')}の灯を先にともしてください。`)
        : '');
  }
  if (c.light !== undefined) {
    body.append(h('h3', {}, '4つの灯'), lv4(light, allCrystals().find((x) => x.id === id)?.pending ?? false),
      h('table', { class: 'tb' }, ...LIGHTS.map((n, i) => h('tr', {}, h('td', {}, `${i + 1}つめ ${n}`), h('td', {}, i < light ? '✓ ともっている' : i === light ? '次にともす' : '—')))));
    for (const b of c.battles ?? []) body.append(battleCard(b));
    const nextLight = light + 1;
    if (!unmet.length && (nextLight === 2 || nextLight === 4) && c.state === 'normal') body.append(practiceForm(id, nextLight));
  }
  body.append(h('div', { class: 'rowb' }, reportLink('crystal', id)));
}

function practiceForm(crystalId: string, light: number): HTMLElement {
  const teach = light === 4;
  const f = (id: string, label: string, el: HTMLElement): HTMLElement => h('label', { class: 'f', for: id }, label, el);
  const period = h('input', { class: 't', id: 'pf-period', maxlength: 50, placeholder: '2026年10月' }) as HTMLInputElement;
  const site = h('input', { class: 't', id: 'pf-site', maxlength: 100 }) as HTMLInputElement;
  const people = h('input', { class: 't', id: 'pf-people', type: 'number', min: 1, max: 1000 }) as HTMLInputElement;
  const did = h('textarea', { class: 't', id: 'pf-did', rows: 3, maxlength: 400 }) as HTMLTextAreaElement;
  const verifier = h('input', { class: 't', id: 'pf-ver', maxlength: 50 }) as HTMLInputElement;
  const key = newKey();
  return h('div', { class: 'card hl' },
    h('h4', {}, teach ? '指導の実績を申請する' : '実務の実績を申請する'),
    h('p', { class: 'lead' }, teach ? '指導能力の灯は、指導の実績を専門者が確かめてともします。' : '実践経験の灯は、実務の実績を上司が確かめてともします。'),
    f('pf-period', '時期', period),
    teach ? f('pf-people', '教えた相手の人数', people) : f('pf-site', '現場の名前', site),
    f('pf-did', teach ? '教えた内容' : '担当した内容', did),
    teach ? null : f('pf-ver', '確かめられる人', verifier),
    h('div', { class: 'rowb' }, h('button', { type: 'button', class: 'btn pri', onclick: busyClick(async () => {
      const body = teach ? { crystal_id: crystalId, light, period: period.value, people: Number(people.value), did: did.value }
        : { crystal_id: crystalId, light, period: period.value, site: site.value, did: did.value, verifier: verifier.value };
      try {
        await post('/cert-requests', body, key);
        toast(teach ? '認定を申請しました。専門者の確認を待ちます。' : '認定を申請しました。上司の確認を待ちます。');
        await loadBoard();
        await go('book');
      } catch (e) { fail(e); }
    }) }, '申請する')));
}

function battleCard(b: BattleItem): HTMLElement {
  // 前提の灯で止まっているときは、どの技の何番目の灯が要るかを出す（§4.2 の決定）
  const lockedLabel = b.locked_by
    ? `前提「${b.locked_by.name}」の${LIGHTS[b.locked_by.need - 1]}の灯がともると挑める`
    : '実践経験の灯のあとに挑める';
  const st: Record<BattleItem['status'], [string, string]> = {
    open: ['挑める', ''], won: ['勝利・未申請', 'g'], pending: ['◇ 認定待ち', 'g'], done: ['✓ 認定済み', 'k'], locked: [lockedLabel, ''],
  };
  const [label, cls] = st[b.status];
  return h('div', { class: `card${b.status === 'pending' ? ' hl' : ''}` },
    h('div', { class: 'meta' }, h('span', { class: `tag ${cls}` }, label), `${LIGHTS[b.light - 1]}の灯`),
    h('h4', {}, b.foe_name), h('p', { class: 'lead' }, `${b.crystal_name} ／ ${b.intro}`),
    b.status === 'open' || b.status === 'won' || b.status === 'done'
      ? h('div', { class: 'rowb' }, h('button', { type: 'button', class: b.status === 'done' ? 'btn' : 'btn pri', onclick: (e: Event) => fight(b.id, e.currentTarget as HTMLElement) },
          b.status === 'done' ? 'もう一度挑む' : '挑む'),
        b.status === 'won' && (b as BattleItem & { won_run_id?: string }).won_run_id
          ? h('button', { type: 'button', class: 'btn', onclick: busyClick(() => requestCert(b, (b as BattleItem & { won_run_id: string }).won_run_id)) }, '認定を申請する') : null)
      : null);
}

export async function requestCert(b: { crystal_id: string; light: number }, runId: string): Promise<boolean> {
  try {
    // 同じ戦いの記録の申請は、同じ鍵で送る（押し直しても二重にならない）
    await post('/cert-requests', { crystal_id: b.crystal_id, light: b.light, run_ids: [runId] }, `req-${runId}`);
    toast('認定を申請しました。専門者の確認を待ちます。');
    await loadBoard();
    if (S.mode === 'battles' || S.mode === 'book') await go(S.mode, false);
    return true;
  } catch (e) {
    fail(e);
    return false;
  }
}

async function fight(id: string, from?: HTMLElement): Promise<void> {
  await openBattle(id, { onClose: async () => { await loadBoard(); await go(S.mode, false); }, onRequest: requestCert, toast }, from);
}

async function pBattles(): Promise<void> {
  const pb = panelBody(head('現場の戦い', '不具合を、魔物に見立てて倒す'));
  loading(pb);
  const bs = await get<BattleItem[]>('/battles');
  const open = bs.filter((b) => b.status === 'open' || b.status === 'won' || b.status === 'locked');
  const pend = bs.filter((b) => b.status === 'pending');
  const done = bs.filter((b) => b.status === 'done');
  clear(pb, h('p', { class: 'lead' }, '魔物は構えを変えながら攻めてきます。構えに合った技を選び、集中の輪で力を乗せます。問いに答える形式ではありません。'),
    h('h3', {}, '挑める戦い'), ...(open.length ? open.map(battleCard) : [h('p', { class: 'lead' }, 'いま挑める戦いはありません。')]),
    h('h3', {}, '認定待ち'), ...(pend.length ? pend.map(battleCard) : [h('p', { class: 'lead' }, 'ありません。')]),
    h('h3', {}, '認定済み'), ...(done.length ? done.map(battleCard) : [h('p', { class: 'lead' }, 'まだありません。')]));
}

// こうなりたい（SP-WS）
const GOAL_CHIPS = ['将来、技術部で設計を担当したい', '港湾構造物の施工を任されたい', '現場所長になりたい', '研究開発に進みたい'];
async function pWish(): Promise<void> {
  const pb = panelBody(head('こうなりたい', 'なりたい姿から、取る技と順番を示す'));
  const input = h('textarea', { class: 't', id: 'ws-t', rows: 2, maxlength: 200 }) as HTMLTextAreaElement;
  const out = h('div', { 'aria-live': 'polite' });
  const run = async (): Promise<void> => {
    loading(out);
    try {
      const r = await post<WishResult>('/wish', { text: input.value });
      showWish(out, r);
    } catch (e) { clear(out); fail(e); }
  };
  pb.append(h('label', { class: 'f', for: 'ws-t' }, 'なりたい姿（200文字まで）'), input,
    h('div', { class: 'chips' }, ...GOAL_CHIPS.map((g) => h('button', { type: 'button', onclick: () => { input.value = g; void run(); } }, g))),
    h('div', { class: 'rowb' }, h('button', { type: 'button', class: 'btn pri', onclick: run }, '道を示す')), out);
  try {
    const latest = await get<{ route: (WishResult & { input: string }) | null }>('/wish/latest');
    if (latest.route) {
      input.value = latest.route.input;
      showWish(out, latest.route);
    }
  } catch { /* 前の提案がなくても使える */ }
}

function showWish(out: HTMLElement, r: WishResult): void {
  S.guide = r.read ? r.seq : [];
  drawBoard();
  if (!r.read) {
    clear(out, r.notice ? h('p', { class: 'note' }, r.notice) : null, h('div', { class: 'card warn' }, r.message ?? ''));
    return;
  }
  let n = 0;
  clear(out, r.notice ? h('p', { class: 'note' }, r.notice) : null, h('h3', {}, r.title ?? ''),
    ...r.parts.map((p) => h('div', { class: 'card' },
      h('h4', {}, p.field_name), p.locked ? h('span', { class: 'tag' }, '未踏の領域') : h('div', { class: 'meta' }, `目標: ${LIGHTS[(p.target_light ?? 1) - 1]}の灯まで`),
      p.reason ? h('p', { class: 'lead' }, p.reason) : null, p.note ? h('p', { class: 'lead' }, p.note) : null,
      ...p.todo.map((t) => h('div', {}, `${++n}. ${t.name}`)))),
    h('div', { class: 'rowb' }, h('button', { type: 'button', class: 'btn', onclick: async () => {
      try { await del('/wish/latest'); S.guide = []; drawBoard(); clear(out); } catch (e) { fail(e); }
    } }, '線を消す'), reportLink('wish', r.title ?? 'wish')));
}

// 師匠を探す（SP-MT）
const MENTOR_CHIPS = ['鋼管杭の衝撃載荷試験に詳しい人は？', 'マスコンクリートの温度管理を相談したい', '支保工の計算書を見てほしい'];
async function pMentor(): Promise<void> {
  const pb = panelBody(head('師匠を探す', '技の言葉から、社内の相談先を見つける'));
  const q = h('input', { class: 't', id: 'mt-q', maxlength: 200 }) as HTMLInputElement;
  const out = h('div', { 'aria-live': 'polite' });
  const run = async (): Promise<void> => {
    loading(out);
    try {
      const r = await get<{ results: { name: string; dept: string; years: number | null; hit: string[]; badge: string }[]; message: string }>(
        `/mentors/search?q=${encodeURIComponent(q.value)}`);
      clear(out, ...(r.results.length ? [h('h3', {}, '相談先の候補'), ...r.results.map((m) => h('div', { class: 'card' },
        h('h4', {}, m.name), h('div', { class: 'meta' }, m.dept, m.years !== null ? `経験${m.years}年` : null, h('span', { class: 'tag k' }, m.badge)),
        h('p', {}, `公開している専門分野のうち、${m.hit.map((x) => `「${x}」`).join('')}が一致しました。`),
        h('p', { class: 'note' }, '相談の申し込みは MVP から使えます。')))] : [h('div', { class: 'card warn' }, r.message)]));
    } catch (e) { clear(out); fail(e); }
  };
  q.addEventListener('keydown', (e) => { if (e.key === 'Enter') void run(); });
  pb.append(h('label', { class: 'f', for: 'mt-q' }, '聞きたいこと'), q,
    h('div', { class: 'chips' }, ...MENTOR_CHIPS.map((c) => h('button', { type: 'button', onclick: () => { q.value = c; void run(); } }, c))),
    h('div', { class: 'rowb' }, h('button', { type: 'button', class: 'btn pri', onclick: run }, '探す')), out,
    h('p', { class: 'note' }, '検索に出るのは、本人が公開を承諾した専門分野だけです。'));
}

// 認定の儀（SP-RT）
async function pRite(): Promise<void> {
  const pb = panelBody(head('認定の儀', '自分が確かめる申請だけ'));
  loading(pb);
  const reqs = await get<CertReq[]>('/cert-requests?scope=todo');
  S.todo = reqs.length;
  drawDock();
  clear(pb, ...(reqs.length ? reqs.map(riteCard) : [h('p', {}, 'いま、確かめる申請はありません。'),
    h('p', { class: 'lead' }, '新しい申請が届くと、ドックの「認定の儀」に件数が出ます。')]),
    h('p', { class: 'note' }, '自分の申請は出ません。認めると灯の履歴に追記され、本人の盤で結晶が光ります。'));
}

function riteCard(r: CertReq): HTMLElement {
  const reason = h('textarea', { class: 't', rows: 2, maxlength: 400, id: `rr-${r.id}` }) as HTMLTextAreaElement;
  const kind: Record<string, string> = { battle: '戦いの記録', practice: '実務の実績', teaching: '指導の実績', initial: 'はじめの登録' };
  const sheet = r.sheet;
  const ev = r.evidence as Record<string, unknown>;
  const detail = h('div');
  const rid = encodeURIComponent(r.id);
  const certKey = `cert-${r.id}`;
  return h('div', { class: `card${r.stale ? ' warn' : ' hl'}` },
    h('div', { class: 'meta' }, h('span', { class: 'tag g' }, kind[r.kind] ?? r.kind), r.status === 'waiting' ? '確認待ち' : '認定票を準備中',
      r.stale ? h('span', { class: 'tag c' }, '! 14日を超えて確認待ち') : null),
    h('h4', {}, `${r.learner_name}さん — ${r.crystal_name}（${r.light_name}の灯）`),
    r.kind !== 'battle' ? h('p', { class: 'lead' }, Object.entries(ev).map(([, v]) => String(v)).join(' ／ ')) : null,
    sheet ? h('div', {},
      h('div', { class: 'lead' }, `認定票（${sheet.method === 'rule' ? '規則でつくった要約' : 'AIの所見つき'}。推奨は判断の材料）`),
      h('p', {}, sheet.summary),
      h('ul', {}, ...sheet.checks.map((c) => h('li', {}, `${c.met ? '✓' : '✗'} ${c.criterion}`, h('span', { class: 'lead' }, ` — ${c.basis}`)))),
      h('p', {}, '推奨：', h('b', {}, sheet.recommendation), `（${sheet.reason}）`)) : h('p', { class: 'lead' }, '認定票はありません（時間切れ）。記録を直接確かめてください。'),
    r.kind === 'battle' ? h('button', { type: 'button', class: 'link', onclick: () => runDetail(detail, (ev.run_ids as string[]) ?? []) }, '戦いの記録を手ごとに見る') : null,
    detail,
    r.status === 'waiting' ? h('div', {},
      h('div', { class: 'rowb' },
        h('button', { type: 'button', class: 'btn pri', onclick: busyClick(async () => {
          try {
            await post(`/cert-requests/${rid}/certify`, {}, certKey);
            sfx('chime');
            toast(`「${r.crystal_name}」に、${r.light_name}の灯がともった。`);
            await go('rite');
          } catch (e) { fail(e); }
        }) }, '妥当と認め、灯をともす'),
        h('button', { type: 'button', class: 'btn', onclick: busyClick(async () => {
          if (!reason.value.trim()) { toast('差し戻しの理由を書いてください。'); reason.focus(); return; }
          try {
            await post(`/cert-requests/${rid}/return`, { reason: reason.value });
            toast('差し戻しました。若手技師は、もう一度挑めます。');
            await go('rite');
          } catch (e) { fail(e); }
        }) }, '差し戻す')),
      h('label', { class: 'f', for: `rr-${r.id}` }, '差し戻しの理由（差し戻すときは必須・400文字まで）', reason)) : null);
}

async function runDetail(box: HTMLElement, ids: string[]): Promise<void> {
  loading(box);
  try {
    const runs = await Promise.all(ids.map((id) => get<{ id: string; status: string; turns: { turn_no: number; action: string; tech_id: string | null; matched: boolean; dealt: number; taken: number }[] }>(`/battle-runs/${encodeURIComponent(id)}`)));
    clear(box, ...runs.map((run) => h('table', { class: 'tb' },
      h('tr', {}, h('th', {}, '手'), h('th', {}, '行動'), h('th', {}, '合う'), h('th', {}, '手ごたえ'), h('th', {}, '受けた')),
      ...run.turns.map((t) => h('tr', {}, h('td', {}, t.turn_no + 1), h('td', {}, t.tech_id ?? t.action), h('td', {}, t.matched ? '◎' : '—'),
        h('td', { class: 'n' }, t.dealt), h('td', { class: 'n' }, t.taken))))));
  } catch (e) { clear(box); fail(e); }
}

// 技術の見取り図（SP-MP）
async function pMap(): Promise<void> {
  const pb = panelBody(head('技術の見取り図', '技ごとの人数（個人は出さない）'));
  loading(pb);
  const m = await get<{ available: boolean; message?: string; notice: string; labels: Record<string, string>; summary: Record<string, number>;
    items: { crystal_id: string; name: string; field_name: string; ex: number; lr: number; risk: string }[];
    matrix: { stages: { stage: number; label: string }[]; sections: { id: string; name: string; color: string }[];
      cells: { section_id: string; stage: number; people: number | null; suppressed: boolean; crystals: number }[] } | null;
    matrix_note: string;
    person_matrix: { stages: { stage: number; label: string }[]; sections: { id: string; name: string; color: string }[];
      cells: { section_id: string; stage: number; people: number | null; suppressed: boolean }[] } | null;
    person_matrix_note: string }>('/map');
  if (!m.available) { clear(pb, h('div', { class: 'card warn' }, m.message ?? '')); S.risk = null; drawBoard(); return; }
  S.risk = Object.fromEntries(m.items.map((i) => [i.crystal_id, i.risk]));
  drawBoard();
  let filter = 'all';
  const table = h('div');
  const draw = (): void => {
    const items = m.items.filter((i) => filter === 'all' || i.risk === filter);
    const rows = items.map((i) => h('tr', {},
      h('td', {}, i.name, h('br'), h('span', { class: 'note' }, i.field_name)),
      h('td', { class: 'n' }, `${i.ex}名`),
      h('td', { class: 'n' }, `${i.lr}名`),
      h('td', {}, h('span', { class: `tag ${i.risk === 'ok' ? '' : i.risk === 'flow' ? 'k' : 'c'}` }, m.labels[i.risk] ?? i.risk))));
    const tbl = h('table', { class: 'tb' },
      h('caption', { class: 'sr' }, '技ごとの人数'),
      h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, '技'), h('th', { scope: 'col' }, '灯3つ以上'), h('th', { scope: 'col' }, '学習中'), h('th', { scope: 'col' }, '状態'))),
      h('tbody', {}, ...rows));
    clear(table, h('div', { class: 'tw', role: 'region', 'aria-label': '技ごとの人数', tabindex: 0 }, tbl));
  };
  const chips = h('div', { class: 'chips', role: 'group', 'aria-label': '区分で絞る' },
    ...[['all', 'すべて'], ...Object.entries(m.labels)].map(([k, l]) => h('button', { type: 'button', 'aria-pressed': String(k === filter),
      onclick: (e: Event) => { filter = k!; chips.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b === e.currentTarget))); draw(); } },
    k === 'all' ? l! : `${l}（${m.summary[k!] ?? 0}）`)));
  draw();
  const mx = m.matrix;
  let matrix: HTMLElement | null = null;
  if (mx) {
    const rows = mx.sections.map((sec) => h('tr', {},
      h('th', { scope: 'row' }, h('span', { class: 'dot', style: `background:${sec.color}` }), sec.name),
      ...mx.stages.map((st) => {
        const cell = mx.cells.find((c) => c.section_id === sec.id && c.stage === st.stage);
        return h('td', { class: 'n', title: cell?.suppressed ? '少人数のため非表示' : undefined, 'aria-label': cellAria(sec.name, st.label, cell) }, cellText(cell));
      })));
    const tbl = h('table', { class: 'tb' },
      h('caption', { class: 'sr' }, '本部 × 段階の人数'),
      h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, '本部'), ...mx.stages.map((s) => h('th', { scope: 'col' }, s.label)))),
      h('tbody', {}, ...rows));
    matrix = h('div', {}, h('h3', {}, '本部 × 段階'),
      h('p', { class: 'note' }, '技の主たる本部で集計しています（個人は出しません）。'),
      h('div', { class: 'tw', role: 'region', 'aria-label': '本部 × 段階の集計', tabindex: 0 }, tbl),
      m.matrix_note ? h('p', { class: 'note' }, m.matrix_note) : null);
  } else if (m.matrix_note) {
    matrix = h('p', { class: 'note' }, m.matrix_note);
  }
  const pmx = m.person_matrix;
  let personMatrix: HTMLElement | null = null;
  if (pmx) {
    const rows = pmx.sections.map((sec) => h('tr', {},
      h('th', { scope: 'row' }, h('span', { class: 'dot', style: `background:${sec.color}` }), sec.name),
      ...pmx.stages.map((st) => {
        const cell = pmx.cells.find((c) => c.section_id === sec.id && c.stage === st.stage);
        return h('td', { class: 'n', title: cell?.suppressed ? '少人数のため非表示' : undefined, 'aria-label': cellAria(sec.name, st.label, cell) }, cellText(cell));
      })));
    const tbl = h('table', { class: 'tb' },
      h('caption', { class: 'sr' }, '所属本部 × 段階の人数'),
      h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, '所属本部'), ...pmx.stages.map((s) => h('th', { scope: 'col' }, s.label)))),
      h('tbody', {}, ...rows));
    personMatrix = h('div', {}, h('h3', {}, '所属本部 × 段階'),
      h('p', { class: 'note' }, '人の所属（名簿の割当）で数えています。技の本部ではありません。個人は出しません。'),
      h('div', { class: 'tw', role: 'region', 'aria-label': '所属本部 × 段階の集計', tabindex: 0 }, tbl),
      m.person_matrix_note ? h('p', { class: 'note' }, m.person_matrix_note) : null);
  } else if (m.person_matrix_note) {
    personMatrix = h('p', { class: 'note' }, m.person_matrix_note);
  }
  clear(pb, m.notice ? h('p', {}, h('span', { class: 'tag g' }, m.notice)) : null, chips, table, matrix, personMatrix,
    has('exec') || has('admin')
      ? h('div', { class: 'rowb' }, h('button', { type: 'button', class: 'btn', onclick: () => go('succession') }, '技術継承（あと何年で途絶えるか）を見る'))
      : null,
    h('p', { class: 'note' }, '人数だけを集計しています。個人名と個人の灯は、この視点では見えません。'));
}

// ===== スフィアシート（自分のノウハウブック）と技術継承 =====
// 画面の部品は web/src/sphere-sheet.ts に置く。ここからは、パネルの開き方と画面の移動だけを渡す
function panelCtx(): PanelCtx {
  return {
    body: panelBody,
    head,
    toast,
    openCrystal: (id: string) => {
      S.selected = id;
      drawBoard();
      void go('crystal');
    },
  };
}

async function pSheet(): Promise<void> {
  await openSphereSheet(panelCtx());
}

async function pSuccession(): Promise<void> {
  await openSuccession(panelCtx());
}

// 盤の版（時代を進める → 版の切り替え。DF-04）
async function pVersions(): Promise<void> {
  const pb = panelBody(head('盤の版', '盤は、時代に合わせて姿を変える'));
  loading(pb);
  const vs = await get<{ no: number; status: string; note: string; rollback_of: number | null; items: number }[]>('/board/versions');
  const latest = vs.find((v) => v.status === 'published')?.no;
  const label: Record<string, string> = { draft: '下書き', pending: '承認待ち', approved: '承認済み', published: '公開' };
  clear(pb, ...vs.map((v) => h('div', { class: `card${(S.version ?? latest) === v.no ? ' hl' : ''}` },
    h('div', { class: 'meta' }, h('span', { class: `tag ${v.status === 'published' ? 'k' : 'g'}` }, label[v.status] ?? v.status),
      v.no === latest ? '公開中' : null, v.rollback_of ? `版 ${v.rollback_of} に戻した版` : null),
    h('h4', {}, `版 ${v.no}`), h('p', { class: 'lead' }, v.note),
    h('div', { class: 'rowb' },
      h('button', { type: 'button', class: 'btn sm', onclick: async () => { S.version = v.no === latest ? null : v.no; await loadBoard(); await go('versions'); fitBoard(); } },
        v.status === 'published' ? 'この版を盤で見る' : '案の版を盤で見る'),
      has('admin') && v.status === 'published' && v.no !== latest ? h('button', { type: 'button', class: 'btn sm', onclick: busyClick(async () => {
        try { await post(`/board/versions/${v.no}/rollback`); toast(`版 ${v.no} の中身で、新しい版を公開しました。`); S.version = null; await loadBoard(); await go('versions'); } catch (e) { fail(e); }
      }) }, `版 ${v.no} に戻す`) : null))));
}

// 案の確認（S-22）
async function pChanges(): Promise<void> {
  const pb = panelBody(head('案の確認', '盤の更新案（下書き → 承認待ち → 承認 → 公開）'));
  loading(pb);
  const cs = await get<{ no: number; status: string; note: string; items: { seq: number; kind: string; target: string; reason: string; created_kind: string }[] }[]>('/board/changes');
  const kind: Record<string, string> = { add: '加える', fade: '風化を始める', gone: '消す', edit: '説明を直す', area: '領域を現す' };
  const act = (label: string, path: string, done: string, pri = false): HTMLElement => h('button', { type: 'button', class: pri ? 'btn pri sm' : 'btn sm', onclick: busyClick(async () => {
    try { await post(path); toast(done); await loadBoard(); await go('changes'); } catch (e) { fail(e); }
  }) }, label);
  clear(pb, ...(cs.length ? cs.map((c) => h('div', { class: 'card hl' },
    h('div', { class: 'meta' }, h('span', { class: 'tag g' }, c.status), `版 ${c.no}`), h('h4', {}, c.note),
    h('table', { class: 'tb' }, ...c.items.map((i) => h('tr', {}, h('td', {}, h('span', { class: 'tag' }, kind[i.kind] ?? i.kind)), h('td', {}, i.target),
      h('td', { class: 'note' }, `${i.reason}${i.created_kind === 'agent' ? '（AIの案）' : ''}`)))),
    h('div', { class: 'rowb' },
      has('exec') || has('admin') ? h('button', { type: 'button', class: 'btn sm', onclick: async () => { S.version = c.no; await loadBoard(); fitBoard(); } }, '案の版を盤で見る') : null,
      has('expert') && c.status === 'draft' ? act('承認を求める', `/board/changes/${c.no}/submit`, '承認を求めました。') : null,
      has('exec') && c.status === 'pending' ? act('承認する', `/board/versions/${c.no}/approve`, '承認しました。', true) : null,
      has('exec') && c.status === 'pending' ? act('差し戻す', `/board/versions/${c.no}/return`, '差し戻しました。') : null,
      has('admin') && c.status === 'approved' ? act('公開する', `/board/versions/${c.no}/publish`, '新しい版を公開しました。', true) : null)))
    : [h('p', {}, '確認する案はありません。')]));
}

// 管理（S-23）
async function pAdmin(): Promise<void> {
  const pb = panelBody(head('管理', '管理者だけ'));
  loading(pb);
  const [people, switches, audit, dual] = await Promise.all([
    get<{ id: string; display_name: string; roles: string[] }[]>('/admin/people'),
    get<{ feature: string; enabled: boolean }[]>('/admin/ai-switches'),
    get<{ items: { at: string; actor_kind: string; action: string; result: string }[]; chain_broken_at: number | null }>('/admin/audit?limit=30'),
    get<{ actor_id: string; certs: number; settings: number }[]>('/admin/dual-duty'),
  ]);
  const roleName: Record<string, string> = { learner: '本人', supervisor: '上司', expert: '専門者', exec: '経営・WG', admin: '管理者' };
  const featName: Record<string, string> = { all: 'AI全体', wish: '導きの線', advice: '助言と解説', cert_sheet: '認定票', battle_draft: '戦いの下書き', criteria_draft: '判定基準の下書き' };
  clear(pb,
    h('div', { class: 'rowb' }, h('button', { type: 'button', class: 'btn sm', onclick: () => go('changes') }, '案の確認（公開する）'),
      h('button', { type: 'button', class: 'btn sm', onclick: () => go('versions') }, '盤の版（前の版に戻す）')),
    h('h3', {}, 'AIの停止'),
    ...switches.map((s) => {
      const cb = h('input', { type: 'checkbox', id: `sw-${s.feature}`, checked: s.enabled }) as HTMLInputElement;
      cb.addEventListener('change', async () => {
        try { await put('/admin/ai-switches', { feature: s.feature, enabled: cb.checked }); toast(cb.checked ? `${featName[s.feature]}を動かしました。` : `${featName[s.feature]}を止めました。規則で提案します。`); } catch (e) { cb.checked = !cb.checked; fail(e); }
      });
      return h('label', { for: `sw-${s.feature}`, style: 'display:flex;gap:8px;align-items:center' }, cb, featName[s.feature] ?? s.feature);
    }),
    h('h3', {}, '役割'),
    h('table', { class: 'tb' }, ...people.map((p) => h('tr', {}, h('td', {}, p.display_name),
      h('td', {}, h('div', { class: 'chips' }, ...Object.keys(roleName).map((r) => h('button', { type: 'button', 'aria-pressed': String(p.roles.includes(r)),
        onclick: async () => {
          const on = p.roles.includes(r);
          try { await put('/admin/roles', { person_id: p.id, add: on ? [] : [r], remove: on ? [r] : [] }); toast('役割を変えました。'); await go('admin'); } catch (e) { fail(e); }
        } }, `${p.roles.includes(r) ? '✓ ' : ''}${roleName[r]}`))))))),
    h('h3', {}, '操作ログ'),
    h('p', {}, audit.chain_broken_at === null ? h('span', { class: 'tag k' }, '✓ つながりに切れ目はありません') : h('span', { class: 'tag c' }, `! ${audit.chain_broken_at} 番目の行でつながりが切れています`)),
    h('table', { class: 'tb' }, ...audit.items.map((a) => h('tr', {}, h('td', { class: 'note' }, a.at.slice(5, 16).replace('T', ' ')),
      h('td', {}, a.action), h('td', {}, a.actor_kind === 'agent' ? 'エージェント' : a.actor_kind === 'person' ? '人' : 'システム'),
      h('td', {}, a.result === 'ok' ? '✓' : h('span', { class: 'tag c' }, a.result))))),
    h('h3', {}, '兼務の確認（7日）'),
    dual.length ? h('div', {}, ...dual.map((d) => h('div', { class: 'card warn' }, `! 同じ人が、認定 ${d.certs} 件と設定変更 ${d.settings} 件を行いました。`)))
      : h('p', { class: 'lead' }, '該当はありません。'));
}

// この盤について・設定（S-12、S-25）
async function pAbout(): Promise<void> {
  const pb = panelBody(head('この盤について', '技晶盤'));
  const tog = (key: keyof Me['settings'], label: string): HTMLElement => {
    const cb = h('input', { type: 'checkbox', id: `st-${key}`, checked: S.me.settings[key] }) as HTMLInputElement;
    cb.addEventListener('change', async () => { if (!(await saveSettings({ [key]: cb.checked }))) cb.checked = !cb.checked; });
    return h('label', { for: `st-${key}`, style: 'display:flex;gap:8px;align-items:center' }, cb, label);
  };
  pb.append(
    h('p', {}, '技を結晶に見立てた盤です。灯は、知識・実践経験・技能・指導能力の4つです。'),
    h('h3', {}, '約束'),
    h('ul', {}, h('li', {}, '戦いに勝っても、灯は自動ではともりません。'), h('li', {}, '順位づけや人事評価には使いません。'),
      h('li', {}, '師匠の検索に出るのは、本人が公開を承諾した専門分野だけです。')),
    h('h3', {}, '設定'), tog('sound', '音を鳴らす'), tog('reduce_motion', '動きを抑える'), tog('use_focus', '集中の輪を使う'));
  if (has('learner')) {
    const p = S.me.profile ?? { major: '', sites: null, years: null };
    const major = h('input', { class: 't', id: 'pr-major', maxlength: 100, value: p?.major ?? '' }) as HTMLInputElement;
    const sites = h('input', { class: 't', id: 'pr-sites', type: 'number', min: 0, value: p?.sites ?? '' }) as HTMLInputElement;
    const years = h('input', { class: 't', id: 'pr-years', type: 'number', min: 0, value: p?.years ?? '' }) as HTMLInputElement;
    pb.append(h('h3', {}, '自分の登録項目（自分だけに見える）'),
      h('label', { class: 'f', for: 'pr-major' }, '卒業した学校での専攻学科', major),
      h('label', { class: 'f', for: 'pr-sites' }, '経験した現場数', sites), h('label', { class: 'f', for: 'pr-years' }, '現場の年数', years),
      h('p', { class: 'note' }, '使い道は、導きの線の提案に限ります。いまはAIに渡しません。'),
      h('button', { type: 'button', class: 'btn sm', onclick: async () => {
        try { await put('/me/profile', { major: major.value, sites: sites.value, years: years.value }); toast('登録しました。'); } catch (e) { fail(e); }
      } }, '登録する'));
  }
  const tags = h('input', { class: 't', id: 'mp-tags', placeholder: '型枠、支保工、計算書' }) as HTMLInputElement;
  const pub = h('input', { type: 'checkbox', id: 'mp-pub' }) as HTMLInputElement;
  pb.append(h('h3', {}, '師匠としての公開'), h('label', { class: 'f', for: 'mp-tags' }, '公開する専門分野の言葉（読点で区切る）', tags),
    h('label', { for: 'mp-pub', style: 'display:flex;gap:8px;align-items:center' }, pub, '公開を承諾する（いつでも取り下げられます）'),
    h('button', { type: 'button', class: 'btn sm', onclick: async () => {
      const list = tags.value.split(/[、,，]/).map((t) => t.trim()).filter(Boolean);
      try { await put('/me/mentor-profile', { public: pub.checked, tags: list }); toast(pub.checked ? '公開しました。' : '公開を取り下げました。'); } catch (e) { fail(e); }
    } }, '保存する'));
}

// キーボード: Esc で書を閉じる（UR-05）
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && document.body.classList.contains('panel-open') && !document.querySelector('.overlay')) closePanel();
});

