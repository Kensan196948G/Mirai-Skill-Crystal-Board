import { describe, expect, it } from 'vitest';
import type { Me, SphereCrystal, SphereSheet, SuccessionData, SuccessionItem } from '../src/api';
import { horizonPayload, lightName, riskLabel, sheetRows, successionRows, yearsText } from '../src/sphere-sheet';

// ===== 試験用のデータ =====

const crystal = (over: Partial<SphereCrystal> = {}): SphereCrystal => ({
  id: 'c1', name: '基礎の計算', field_id: 'f1', field_name: 'コンクリート施工',
  stage: 1, light: 2, locked: false, requires: [], pending: false,
  next: { light: 3, kind: 'practice', light_name: '技能' },
  history: [],
  only_me: false, years_to_extinction: 3, inherit_note: '',
  ...over,
});

const sheet = (sections: { id: string; name: string; color: string; crystals: SphereCrystal[] }[]): SphereSheet => ({
  person: { display_name: '山田', section_id: 'seko', horizon_years: 12 },
  summary: { crystals: 1, lights: 2, solo: 0, sections: sections.length },
  sections,
  next_steps: [],
  notice: '',
});

const successionItem = (over: Partial<SuccessionItem> = {}): SuccessionItem => ({
  crystal_id: 'c1', name: '基礎の計算', field_name: 'コンクリート施工', section_ids: ['seko'],
  holders: 4, doers: 2, teachers: 1, successors: 1, with_horizon: 2,
  years_to_extinction: 3, years_note: '', risk: 'soon',
  ...over,
});

const succession = (items: SuccessionItem[]): SuccessionData => ({
  available: true, includes_dummy: false, notice: '',
  labels: { none: 'すでに途絶', solo: '特定の1名に依存', no_teacher: '教えられる人がいない', soon: '5年以内に途絶', ok: '保有' },
  summary: { none: 0, solo: 0, no_teacher: 0, soon: 1, ok: 0, within_5y: 1 },
  items,
});

const meWith = (profile: Me['profile']): Me => ({
  id: 'p1', display_name: '山田', dept: '施工部', section_id: 'seko', roles: ['learner'],
  consent_required: false, consent_version: 1,
  settings: { sound: true, reduce_motion: false, use_focus: false },
  profile,
});

// ===== あと何年 =====

describe('あと何年（yearsText）', () => {
  it('年数があるときは「あとN年」と出す', () => {
    expect(yearsText(3, 4)).toBe('あと3年');
    expect(yearsText(12, 1)).toBe('あと12年');
  });
  it('0年以下は「すでに途絶」と出す', () => {
    expect(yearsText(0, 2)).toBe('すでに途絶');
    expect(yearsText(-2, 2)).toBe('すでに途絶');
  });
  it('年数が無いときは、1名だけの技と、未入力で言葉を分ける', () => {
    expect(yearsText(null, 1)).toBe('—（1名のため出しません）');
    expect(yearsText(null, 5)).toBe('—（未入力）');
  });
});

// ===== 区分の言葉 =====

describe('区分の言葉（riskLabel）', () => {
  it('API が返した言葉をそのまま使う', () => {
    expect(riskLabel({ soon: '5年以内に途絶' }, 'soon')).toBe('5年以内に途絶');
  });
  it('知らない区分は「不明」と出す（機械の言葉を画面に出さない）', () => {
    expect(riskLabel({ soon: '5年以内に途絶' }, 'lack')).toBe('不明');
    expect(riskLabel({}, '')).toBe('不明');
    expect(riskLabel({ soon: '' }, 'soon')).toBe('不明');
  });
  it('prototype の名前は、区分の言葉として拾わない', () => {
    expect(riskLabel({ soon: '5年以内に途絶' }, 'constructor')).toBe('不明');
  });
});

// ===== スフィアシートの表 =====

describe('スフィアシートの表（sheetRows）', () => {
  it('段階・灯・次に取る灯を、読み上げでも分かる言葉にする', () => {
    const rows = sheetRows(sheet([{ id: 'seko', name: '施工本部', color: '#f3b450', crystals: [crystal()] }]));
    const row = rows[0]!.rows[0]!;
    expect(row.stageText).toBe('Lv1');
    expect(row.lightsText).toBe('●●○○');
    expect(row.lightsLabel).toBe('灯 2 / 4');
    expect(row.nextText).toBe('技能');
  });

  it('前提が足りない行は「前提「〈技名〉」の〈灯〉の灯が要る」と言葉にする', () => {
    const rows = sheetRows(sheet([{
      id: 'seko', name: '施工本部', color: '#f3b450',
      crystals: [crystal({
        id: 'c2', name: '応力の解析', stage: 3, light: 0, locked: true,
        requires: [{ id: 'c1', name: '基礎の計算', stage: 1, need: 2, have: 1, met: false }],
        next: { light: 1, kind: 'initial', light_name: '知識' },
      })],
    }]));
    const row = rows[0]!.rows[0]!;
    expect(row.locked).toBe(true);
    expect(row.requiresText).toBe('前提「基礎の計算」の実践経験の灯が要る。');
  });

  it('満たしている前提は「満たしています」、前提の無い技は「前提なし」', () => {
    const met = sheetRows(sheet([{
      id: 'seko', name: '施工本部', color: '#f3b450',
      crystals: [crystal({ requires: [{ id: 'c0', name: '安全の基本', stage: 1, need: 1, have: 1, met: true }] })],
    }]))[0]!.rows[0]!;
    expect(met.locked).toBe(false);
    expect(met.requiresText).toBe('満たしています');
    expect(sheetRows(sheet([{ id: 'seko', name: '施工本部', color: '#f3b450', crystals: [crystal()] }]))[0]!.rows[0]!.requiresText).toBe('前提なし');
  });

  it('ひとりだけの技は「あなただけ」と印を付け、あと何年の理由も言葉にする', () => {
    const rows = sheetRows(sheet([{
      id: 'seko', name: '施工本部', color: '#f3b450',
      crystals: [crystal({ id: 'c3', name: '社内だけの勘', light: 4, only_me: true, years_to_extinction: null })],
    }]));
    const row = rows[0]!.rows[0]!;
    expect(row.onlyMeText).toBe('あなただけ');
    expect(row.yearsText).toBe('—（1名のため出しません）');
  });

  it('灯の履歴は新しい順に並べ、日付と認めた人を持つ', () => {
    const rows = sheetRows(sheet([{
      id: 'seko', name: '施工本部', color: '#f3b450',
      crystals: [crystal({
        history: [
          { light: 1, kind: 'initial', certified_at: '2026-04-01T09:00:00Z', certified_by: '上司A' },
          { light: 2, kind: 'practice', certified_at: '2026-09-10T09:00:00Z', certified_by: '上司B' },
        ],
      })],
    }]));
    expect(rows[0]!.rows[0]!.history.map((h) => h.at)).toEqual(['2026-09-10', '2026-04-01']);
    expect(rows[0]!.rows[0]!.history[0]!.lightName).toBe('実践経験');
    expect(rows[0]!.rows[0]!.history[0]!.by).toBe('上司B');
  });

  it('本部ごとに分け、並びは API の順にする', () => {
    const rows = sheetRows(sheet([
      { id: 'seko', name: '施工本部', color: '#f3b450', crystals: [crystal({ id: 'a' }), crystal({ id: 'b' })] },
      { id: 'gijutsu', name: '技術本部', color: '#7cc0ff', crystals: [crystal({ id: 'c' })] },
    ]));
    expect(rows.map((g) => g.sectionId)).toEqual(['seko', 'gijutsu']);
    expect(rows[0]!.rows.map((r) => r.crystalId)).toEqual(['a', 'b']);
    expect(rows[1]!.name).toBe('技術本部');
  });
});

// ===== 技術継承の表 =====

describe('技術継承の表（successionRows）', () => {
  const data = succession([
    successionItem({ crystal_id: 'a', risk: 'soon' }),
    successionItem({ crystal_id: 'b', risk: 'ok' }),
    successionItem({ crystal_id: 'c', risk: 'solo' }),
  ]);

  it('絞り込みが無いときは、API の順ですべてを出す', () => {
    expect(successionRows(data, null).map((r) => r.crystalId)).toEqual(['a', 'b', 'c']);
  });
  it('区分を選ぶと、その区分の技だけに絞る', () => {
    expect(successionRows(data, 'soon').map((r) => r.crystalId)).toEqual(['a']);
    expect(successionRows(data, 'solo').map((r) => r.crystalId)).toEqual(['c']);
    expect(successionRows(data, 'none')).toEqual([]);
  });
  it('本部の名前は対応表から引く（無いときは id のまま）', () => {
    const one = succession([successionItem({ section_ids: ['seko', 'gijutsu'] })]);
    expect(successionRows(one, null, { seko: '施工本部', gijutsu: '技術本部' })[0]!.sectionText).toBe('施工本部、技術本部');
    expect(successionRows(one, null)[0]!.sectionText).toBe('seko、gijutsu');
  });
  it('あと何年・区分の言葉・区分の色を、行に持たせる', () => {
    const one = succession([successionItem({ holders: 1, years_to_extinction: null, risk: 'solo' })]);
    const row = successionRows(one, null)[0]!;
    expect(row.yearsText).toBe('—（1名のため出しません）');
    expect(row.riskLabel).toBe('特定の1名に依存');
    expect(row.riskColor).toBe('#ffb35c');
  });
  it('知らない区分でも、言葉は「不明」、色は灰にする', () => {
    const one = succession([successionItem({ risk: 'flow' })]);
    const row = successionRows(one, null)[0]!;
    expect(row.riskLabel).toBe('不明');
    expect(row.riskColor).toBe('#888');
  });
});

// ===== 灯の言葉 =====

describe('灯の言葉（lightName）', () => {
  it('1〜4 を言葉にし、範囲の外は null にする', () => {
    expect(lightName(1)).toBe('知識');
    expect(lightName(2)).toBe('実践経験');
    expect(lightName(4)).toBe('指導能力');
    expect(lightName(null)).toBeNull();
    expect(lightName(5)).toBeNull();
  });
});

// ===== 申告の本文 =====

describe('申告の本文（horizonPayload）', () => {
  it('いまの major・sites・years をそのまま残し、horizon_years だけを差し替える', () => {
    expect(horizonPayload(meWith({ major: '土木', sites: 3, years: 10 }), 5))
      .toEqual({ major: '土木', sites: 3, years: 10, horizon_years: 5 });
  });
  it('登録が無い人でも、null を並べて送れる', () => {
    expect(horizonPayload(meWith(null), null))
      .toEqual({ major: null, sites: null, years: null, horizon_years: null });
  });
  it('空にすると「決めていない」の null を送る', () => {
    expect(horizonPayload(meWith({ major: '土木', sites: 3, years: 10 }), null).horizon_years).toBeNull();
  });
  it('0〜60 の整数に整える', () => {
    expect(horizonPayload(meWith(null), 61).horizon_years).toBe(60);
    expect(horizonPayload(meWith(null), -3).horizon_years).toBe(0);
    expect(horizonPayload(meWith(null), 4.6).horizon_years).toBe(5);
  });
});
