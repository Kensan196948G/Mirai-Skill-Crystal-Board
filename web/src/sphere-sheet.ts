/**
 * スフィアシート（自分の技の台帳）と、技術継承のパネル。
 *
 * 表に出す言葉は、DOM を触らない純関数で組み立てる（tests/sphere-sheet.test.ts）。
 * 画面はそれを並べるだけにして、試験しやすさと読みやすさを両立させる。
 * ここでは、人を比べる言葉・順位・序列は書かない（盤の約束）。
 */
import { ApiError, get, put } from './api';
import type { Board, Me, SphereCrystal, SphereRequire, SphereSheet, SuccessionData, SuccessionLabels } from './api';
import { clear, h } from './dom';
import { LIGHTS } from './rules';

/** パネルを開くための道具。app.ts の既存パネル（技師の書・見取り図）と同じ流儀で渡される */
export interface PanelCtx {
  body(header: HTMLElement): HTMLElement;
  head(title: string, sub?: string): HTMLElement;
  toast(msg: string, btn?: string, act?: () => void): void;
  openCrystal(id: string): void;
}

/** 配列が来なかったときの受け皿（API の形が欠けても、画面を落とさない） */
const list = <T>(xs: T[] | null | undefined): T[] => (Array.isArray(xs) ? xs : []);

// ===== 純関数（DOM を触らない） =====

/** 灯の番号（1〜4）を言葉にする。範囲の外は null */
export function lightName(light: number | null): string | null {
  if (light === null || !Number.isInteger(light) || light < 1 || light > LIGHTS.length) return null;
  return LIGHTS[light - 1] ?? null;
}

/** 灯の数（0〜4）を ●○ で表す */
export function lightsText(light: number): string {
  const n = Number.isFinite(light) ? Math.max(0, Math.min(4, Math.round(light))) : 0;
  return '●'.repeat(n) + '○'.repeat(4 - n);
}

/** 段階を Lv 表記にする。決まっていない技は「—」 */
export function stageText(stage: number | null): string {
  return stage === null ? '—' : `Lv${stage}`;
}

/**
 * 「あと何年」の言葉。
 * 1名だけの技は、人数を出さない約束なので、年数が無い理由も言葉にする。
 */
export function yearsText(years: number | null, holders: number): string {
  if (years === null || !Number.isFinite(years)) {
    return holders === 1 ? '—（1名のため出しません）' : '—（未入力）';
  }
  if (years <= 0) return 'すでに途絶';
  return `あと${Math.round(years)}年`;
}

/** 区分の言葉。知らない区分でも、機械の言葉は出さず「不明」にする */
export function riskLabel(labels: Record<string, string>, risk: string): string {
  if (risk && Object.prototype.hasOwnProperty.call(labels, risk)) {
    const found = labels[risk];
    if (typeof found === 'string' && found.trim()) return found;
  }
  return '不明';
}

/** 区分の色（既存の risk 色に合わせる）。色だけに頼らず、必ず言葉も添えて出す */
const RISK_COLORS: Record<string, string> = { none: '#888', solo: '#ffb35c', no_teacher: '#ffb35c', soon: '#ff7b6b', ok: '#6fe6b6' };
export function riskColor(risk: string): string {
  return Object.prototype.hasOwnProperty.call(RISK_COLORS, risk) ? RISK_COLORS[risk]! : '#888';
}

/* ===== スフィアシートの表 ===== */

export interface SheetHistory { at: string; light: number; lightName: string; by: string }

export interface SheetRow {
  crystalId: string;
  name: string;
  fieldName: string;
  stage: number | null;
  stageText: string;
  light: number;
  lightsText: string;
  lightsLabel: string;
  /** 前提の言葉。足りないときは「前提「〈技名〉」の〈灯〉の灯が要る。」 */
  requiresText: string;
  locked: boolean;
  pending: boolean;
  nextText: string;
  onlyMe: boolean;
  onlyMeText: string;
  years: number | null;
  yearsText: string;
  inheritNote: string;
  history: SheetHistory[];
}

export interface SheetGroup { sectionId: string; name: string; color: string; rows: SheetRow[] }

/** 前提の1つを、足りない理由の文にする */
function requireNote(r: SphereRequire): string {
  const name = lightName(r.need);
  return name ? `前提「${r.name}」の${name}の灯が要る。` : `前提「${r.name}」の灯が要る。`;
}

function sheetRowOf(c: SphereCrystal): SheetRow {
  const requires = list(c.requires);
  const unmet = requires.filter((r) => !r.met);
  const unmetNote = unmet.map(requireNote).join('');
  // 満たしている・いないを、色ではなく言葉で示す
  let requiresText = unmetNote || (requires.length ? '満たしています' : '前提なし');
  if (c.locked && !unmetNote) requiresText = '前提の灯がそろっていません。';
  const light = Number.isFinite(c.light) ? Math.max(0, Math.min(4, Math.round(c.light))) : 0;
  const next = c.next;
  const history = list(c.history)
    // 新しい順。同じ日時なら、API の並びをそのまま残す
    .sort((a, b) => (a.certified_at === b.certified_at ? 0 : a.certified_at < b.certified_at ? 1 : -1))
    .map((x) => ({
      at: String(x.certified_at || '').slice(0, 10),
      light: x.light,
      lightName: lightName(x.light) ?? '灯',
      by: String(x.certified_by || ''),
    }));
  return {
    crystalId: c.id,
    name: c.name,
    fieldName: c.field_name,
    stage: c.stage,
    stageText: stageText(c.stage),
    light,
    lightsText: lightsText(light),
    lightsLabel: `灯 ${light} / 4`,
    requiresText,
    locked: c.locked,
    pending: c.pending,
    nextText: next ? next.light_name || lightName(next.light) || '—' : '—',
    onlyMe: c.only_me,
    onlyMeText: c.only_me ? 'あなただけ' : '—',
    years: c.years_to_extinction,
    // 1名だけの技は、人数を出さない約束に合わせて理由を添える
    yearsText: yearsText(c.years_to_extinction, c.only_me ? 1 : 0),
    inheritNote: c.inherit_note,
    history,
  };
}

/** 本部ごとの表の行データにする（並びは API の順） */
export function sheetRows(sheet: SphereSheet): SheetGroup[] {
  return list(sheet.sections).map((sec) => ({
    sectionId: sec.id,
    name: sec.name,
    color: sec.color,
    rows: list(sec.crystals).map(sheetRowOf),
  }));
}

/* ===== 技術継承の表 ===== */

/** 区分の言葉の控え（API が言葉を返さないときも、画面を空にしない） */
const DEFAULT_LABELS: SuccessionLabels = {
  none: 'すでに途絶', solo: '特定の1名に依存', no_teacher: '教えられる人がいない', soon: '5年以内に途絶', ok: '保有',
};

function labelsOf(data: SuccessionData): Record<string, string> {
  const labels = data.labels as Partial<SuccessionLabels> | null | undefined;
  return { ...DEFAULT_LABELS, ...(labels ?? {}) };
}

export interface SuccessionRow {
  crystalId: string;
  name: string;
  fieldName: string;
  sectionIds: string[];
  /** 本部の名前（対応表が無いときは id のまま。API は id しか返さない） */
  sectionText: string;
  holders: number;
  doers: number;
  teachers: number;
  successors: number;
  withHorizon: number;
  years: number | null;
  yearsText: string;
  yearsNote: string;
  risk: string;
  riskLabel: string;
  riskColor: string;
}

/**
 * 技術継承の表の行データ。filter は区分のキー（null ならすべて）。
 * sectionNames は /board から作る「本部の id → 名前」の対応表。
 */
export function successionRows(
  data: SuccessionData,
  filter: string | null,
  sectionNames: Record<string, string> = {},
): SuccessionRow[] {
  const labels = labelsOf(data);
  return list(data.items)
    .filter((i) => filter === null || i.risk === filter)
    .map((i) => {
      const ids = list(i.section_ids);
      return {
        crystalId: i.crystal_id,
        name: i.name,
        fieldName: i.field_name,
        sectionIds: ids,
        sectionText: ids.map((id) => sectionNames[id] ?? id).join('、') || '—',
        holders: i.holders,
        doers: i.doers,
        teachers: i.teachers,
        successors: i.successors,
        withHorizon: i.with_horizon,
        years: i.years_to_extinction,
        yearsText: yearsText(i.years_to_extinction, i.holders),
        yearsNote: i.years_note,
        risk: i.risk,
        riskLabel: riskLabel(labels, i.risk),
        riskColor: riskColor(i.risk),
      };
    });
}

/* ===== 申告（あと何年この仕事を続けるか） ===== */

export interface ProfilePayload {
  major: string | null;
  sites: number | null;
  years: number | null;
  horizon_years: number | null;
}

/** 0〜60 の整数に整える。決めていない（空・数でない）ときは null */
export function horizonValue(years: number | null): number | null {
  if (years === null || !Number.isFinite(years)) return null;
  return Math.min(60, Math.max(0, Math.round(years)));
}

/**
 * PUT /me/profile の本文。**部分更新ではない**ので、いまの major・sites・years をそのまま残す。
 * 差し替えるのは horizon_years だけ。
 */
export function horizonPayload(me: Me, years: number | null): ProfilePayload {
  const p = me.profile ?? null;
  return {
    major: p?.major ?? null,
    sites: p?.sites ?? null,
    years: p?.years ?? null,
    horizon_years: horizonValue(years),
  };
}

// ===== 画面の共通部品 =====

function fail(ctx: PanelCtx, e: unknown): void {
  ctx.toast(e instanceof ApiError ? e.message : 'うまくいきませんでした。時間をおいて、もう一度お試しください。');
}

function loading(pb: HTMLElement): void {
  clear(pb, h('div', { class: 'sk' }), h('div', { class: 'sk' }), h('div', { class: 'sk' }), h('p', { class: 'sr', role: 'status' }, '読み込み中'));
}

/** 押しているあいだは、ボタンを押せなくする（続けて送るのを防ぐ） */
function whileBusy(btn: HTMLButtonElement, fn: () => Promise<unknown>): () => void {
  return () => {
    if (btn.disabled) return;
    btn.disabled = true;
    void (async () => {
      try {
        await fn();
      } finally {
        if (btn.isConnected) btn.disabled = false;
      }
    })();
  };
}

const dot = (color: string): HTMLElement => h('span', {
  'aria-hidden': 'true',
  style: `display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px;vertical-align:-1px;background:${color}`,
});

function tableRegion(label: string, tbl: HTMLElement): HTMLElement {
  return h('div', { class: 'tw', role: 'region', 'aria-label': label, tabindex: 0 }, tbl);
}

// ===== スフィアシート（SP-SS） =====

export async function openSphereSheet(ctx: PanelCtx): Promise<void> {
  const pb = ctx.body(ctx.head('スフィアシート', '自分の歩み（自分だけに見える）'));
  loading(pb);
  let sheet: SphereSheet;
  try {
    sheet = await get<SphereSheet>('/me/sphere');
  } catch (e) {
    clear(pb, h('div', { class: 'card warn' }, 'スフィアシートを読み込めませんでした。'), h('p', { class: 'lead' }, '時間をおいて、もう一度お試しください。'));
    fail(ctx, e);
    return;
  }
  clear(pb, ...sheetParts(ctx, sheet));
}

function sheetParts(ctx: PanelCtx, sheet: SphereSheet): (HTMLElement | null)[] {
  // API の形が欠けても、画面を落とさない（0 件として出す）
  const s = (sheet.summary ?? {}) as Partial<SphereSheet['summary']>;
  const person = (sheet.person ?? {}) as Partial<SphereSheet['person']>;
  const groups = sheetRows(sheet);
  const parts: (HTMLElement | null)[] = [];

  // まとめ（灯の合計・灯った技・ひとりだけの技・本部の数）
  parts.push(h('div', { class: 'chips', role: 'group', 'aria-label': 'スフィアシートのまとめ' },
    h('span', { class: 'tag g' }, `灯の合計 ${s.lights ?? 0}`),
    h('span', { class: 'tag' }, `灯った技 ${s.crystals ?? 0}`),
    h('span', { class: 'tag' }, `ひとりだけの技 ${s.solo ?? 0}`),
    h('span', { class: 'tag' }, `本部 ${s.sections ?? 0}`)));

  // 次に取る候補（多いときは 6 件まで。順番や優劣は付けない）
  const steps = list(sheet.next_steps).slice(0, 6);
  if (steps.length) {
    parts.push(h('h3', {}, '次に取る候補'),
      h('div', { class: 'card' }, ...steps.map((st) => h('p', {},
        h('button', { type: 'button', class: 'link', onclick: () => ctx.openCrystal(st.crystal_id) }, st.name),
        h('span', { class: 'note' }, ` ／ ${st.light_name}の灯・${st.field_name}`)))));
  }

  // あと何年この仕事を続ける見込みか（継承の見通しを人数で集計するためだけに使う）
  const current = person.horizon_years ?? null;
  const input = h('input', {
    class: 't', id: 'ss-horizon', type: 'number', min: 0, max: 60, step: 1, inputmode: 'numeric',
    value: current === null ? '' : String(current),
  }) as HTMLInputElement;
  const save = h('button', { type: 'button', class: 'btn pri' }, '保存する') as HTMLButtonElement;
  save.addEventListener('click', whileBusy(save, async () => {
    const raw = input.value.trim();
    if (raw === '') {
      // 空は「まだ決めていない」として送る
      await saveHorizon(ctx, null);
      return;
    }
    const n = Number(raw);
    if (!Number.isInteger(n) || n < 0 || n > 60) {
      ctx.toast('0〜60のあいだの年数で入れてください。');
      input.focus();
      return;
    }
    await saveHorizon(ctx, n);
  }));
  parts.push(h('h3', {}, 'この仕事を続ける見込み'),
    h('label', { class: 'f', for: 'ss-horizon' }, 'あと何年この仕事を続ける見込みか（0〜60。空のままでもかまいません）', input),
    h('div', { class: 'rowb' }, save),
    h('p', { class: 'note' }, '継承の見通しを人数で集計するためだけに使います。個人の評価や順位には使いません。'));

  // 本部ごとの表
  for (const g of groups) {
    const rows = g.rows.flatMap((r) => sheetRowEls(ctx, r));
    const tbl = h('table', { class: 'tb', style: 'min-width:560px' },
      h('caption', { class: 'sr' }, `${g.name}の技の一覧`),
      h('thead', {}, h('tr', {},
        h('th', { scope: 'col' }, '技'),
        h('th', { scope: 'col' }, '段階'),
        h('th', { scope: 'col' }, '灯'),
        h('th', { scope: 'col' }, '前提'),
        h('th', { scope: 'col' }, '次に取る灯'),
        h('th', { scope: 'col' }, 'ひとりだけ'),
        h('th', { scope: 'col' }, 'あと何年'))),
      h('tbody', {}, ...rows));
    parts.push(h('h3', {}, dot(g.color), g.name), tableRegion(`${g.name}の技の一覧`, tbl));
  }
  if (!groups.length) parts.push(h('div', { class: 'card' }, 'まだ技の記録がありません。'), h('p', { class: 'lead' }, '認定がともると、この台帳に並びます。'));

  if (sheet.notice) parts.push(h('p', { class: 'note' }, sheet.notice));
  return parts;
}

/** 1つの技を、表の行（履歴はすぐ下の行）にする */
function sheetRowEls(ctx: PanelCtx, r: SheetRow): HTMLElement[] {
  const tags: HTMLElement[] = [];
  if (r.pending) tags.push(h('span', { class: 'tag g' }, '◇ 認定待ち'));
  if (r.locked) tags.push(h('span', { class: 'tag' }, '前提待ち'));
  // 行のどこを押しても開く。中のボタンは自分で開くので、二重には呼ばない
  const openFromRow = (e: Event): void => {
    if ((e.target as HTMLElement | null)?.closest('button')) return;
    ctx.openCrystal(r.crystalId);
  };
  const main = h('tr', { onclick: openFromRow },
    h('th', { scope: 'row' },
      h('button', { type: 'button', class: 'link', onclick: () => ctx.openCrystal(r.crystalId) }, r.name),
      tags.length ? h('div', {}, ...tags) : null,
      h('div', { class: 'note' }, r.fieldName)),
    h('td', {}, r.stageText),
    h('td', {}, h('span', { 'aria-hidden': 'true' }, r.lightsText), h('span', { class: 'sr' }, r.lightsLabel)),
    h('td', {}, r.requiresText),
    h('td', {}, r.nextText),
    h('td', {}, r.onlyMe ? h('span', { class: 'tag' }, 'あなただけ') : '—'),
    h('td', {}, r.yearsText));
  const notes: HTMLElement[] = [];
  if (r.inheritNote) notes.push(h('div', {}, r.inheritNote));
  for (const hist of r.history) notes.push(h('div', {}, `${hist.at}　${hist.lightName}の灯　${hist.by} が認める`));
  return notes.length ? [main, h('tr', {}, h('td', { colspan: 7, class: 'note' }, ...notes))] : [main];
}

/** 申告の保存。既存の major・sites・years は、そのまま送り返す */
export async function saveHorizon(ctx: PanelCtx, years: number | null): Promise<boolean> {
  try {
    const me = await get<Me>('/me');
    await put<Me['profile']>('/me/profile', horizonPayload(me, years));
    ctx.toast('申告を保存しました。');
    return true;
  } catch (e) {
    fail(ctx, e);
    return false;
  }
}

// ===== 技術継承（SP-SC） =====

const RISK_KEYS = ['none', 'solo', 'no_teacher', 'soon', 'ok'] as const;

export async function openSuccession(ctx: PanelCtx): Promise<void> {
  const pb = ctx.body(ctx.head('技術継承', 'どの技があと何年で途絶えるか（人数だけ）'));
  loading(pb);
  let data: SuccessionData;
  let sectionNames: Record<string, string> = {};
  try {
    // 本部の名前は継承の応答に無いので、盤からも引く（引けなくても id で続ける）
    [data, sectionNames] = await Promise.all([get<SuccessionData>('/map/succession'), loadSectionNames()]);
  } catch (e) {
    clear(pb, h('div', { class: 'card warn' }, '技術継承の集計を読み込めませんでした。'), h('p', { class: 'lead' }, '時間をおいて、もう一度お試しください。'));
    fail(ctx, e);
    return;
  }
  if (!data.available) {
    clear(pb, h('div', { class: 'card warn' }, data.notice || 'いまは継承の集計を見られません。'));
    return;
  }
  clear(pb, ...successionParts(data, sectionNames));
}

/** 本部の id → 名前。一度引けたら、この画面を開いているあいだは使い回す */
let sectionNamesCache: Record<string, string> | null = null;
async function loadSectionNames(): Promise<Record<string, string>> {
  if (sectionNamesCache) return sectionNamesCache;
  try {
    const board = await get<Board>('/board');
    const names: Record<string, string> = {};
    for (const sec of list(board.sections)) names[sec.id] = sec.name;
    sectionNamesCache = names;
    return names;
  } catch {
    return {};
  }
}

function successionParts(data: SuccessionData, sectionNames: Record<string, string>): (HTMLElement | null)[] {
  const labels = labelsOf(data);
  const summary = (data.summary ?? {}) as Partial<Record<string, number>>;
  let filter: string | null = null;
  const total = list(data.items).length;
  const table = h('div');

  const chip = (key: string | null, label: string, count: number): HTMLElement => h('button', {
    type: 'button',
    'aria-pressed': String(filter === key),
    'data-filter': key ?? 'all',
    onclick: () => {
      filter = key;
      chips.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b.getAttribute('data-filter') === (filter ?? 'all'))));
      draw();
    },
  }, `${label}（${count}）`);

  const chips = h('div', { class: 'chips', role: 'group', 'aria-label': '区分で絞る' },
    chip(null, 'すべて', total),
    ...RISK_KEYS.map((k) => chip(k, riskLabel(labels, k), summary[k] ?? 0)));
  // 絞り込みの結果は、画面の読み上げにも伝える
  const status = h('p', { class: 'sr', role: 'status' }, '');

  const draw = (): void => {
    const rows = successionRows(data, filter, sectionNames);
    status.textContent = rows.length ? `${rows.length}件の技を表示しています。` : 'この区分の技はありません。';
    if (!rows.length) {
      clear(table, h('p', { class: 'lead' }, 'この区分の技はありません。'));
      return;
    }
    const tbl = h('table', { class: 'tb', style: 'min-width:600px' },
      h('caption', { class: 'sr' }, '技ごとの継承の人数'),
      // 知りたい答え（あと何年・区分）を左に置く。狭い書でも横に送らずに読めるようにする
      h('thead', {}, h('tr', {},
        h('th', { scope: 'col' }, '技'),
        h('th', { scope: 'col' }, 'あと何年'),
        h('th', { scope: 'col' }, '区分'),
        h('th', { scope: 'col' }, '保有'),
        h('th', { scope: 'col' }, '一人でできる'),
        h('th', { scope: 'col' }, '教えられる'),
        h('th', { scope: 'col' }, '分野・本部'))),
      h('tbody', {}, ...rows.map((r) => h('tr', {},
        h('th', { scope: 'row' }, r.name),
        h('td', {}, r.yearsText, r.yearsNote ? h('div', { class: 'note' }, r.yearsNote) : null),
        h('td', {}, h('span', { class: 'dot', style: `background:${r.riskColor}`, 'aria-hidden': 'true' }), r.riskLabel),
        h('td', { class: 'n' }, `${r.holders}名`),
        h('td', { class: 'n' }, `${r.doers}名`),
        h('td', { class: 'n' }, `${r.teachers}名`),
        h('td', {}, r.fieldName, r.sectionText ? h('div', { class: 'note' }, r.sectionText) : null)))));
    clear(table, tableRegion('技ごとの継承の人数', tbl));
  };
  draw();

  return [
    data.notice ? h('p', {}, h('span', { class: 'tag g' }, data.notice)) : null,
    data.includes_dummy ? h('p', { class: 'note' }, '仮のデータを含みます。実在の人数ではありません。') : null,
    h('p', { class: 'lead' }, '区分を押すと、その区分の技だけに絞れます。'),
    chips,
    status,
    table,
    h('p', { class: 'note' }, '人数は同意した利用者のみを数えます。個人は出しません。'),
  ];
}
