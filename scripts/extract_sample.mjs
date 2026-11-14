// サンプル V2.0 の <script> から、データと盤の配置（座標）を取り出す。
// 期待値はサンプルの元の処理で計算する（移植したコードで計算しない）。TC-12 の正。
// ex / lr はサンプルが見取り図に使う仮の人数（DF-08）。実証実験の仮データ（A-07）の元にする。
// 使い方: node scripts/extract_sample.mjs
import { readFileSync, writeFileSync } from 'node:fs';
import vm from 'node:vm';

const html = readFileSync(new URL('../docs/sample/みらい建設スキルツリー 技晶盤 ファンタジー版 オフラインサンプル V2.0.html', import.meta.url), 'utf8');
const js = html.match(/<script[^>]*>([\s\S]*?)<\/script>/)[1];
const start = js.indexOf('const CX=700');
const end = js.indexOf('const CPTS=');
if (start < 0 || end < 0) throw new Error('sample layout section not found');
const code = js.slice(start, end) + `
globalThis.OUT = {
  areas: AREAS.map(a => ({ id: a.id, name: a.name, alias: a.alias, color: a.col, center_deg: a.c, era: a.era || 0 })),
  fields: FIELDS.map((f, i) => ({ id: f.id, area_id: f.area.id, name: f.name, sort: i, poc: !!f.poc, era: f.era || 0,
    crystals: f.all.map(s => ({ id: s.id, sort: s.i, name: s.name, learn: s.learn, ring: s.ring, deep: !!s.deep,
      era: s.era, fade: s.fade ?? null, gone: s.gone ?? null, seed: s.seed ?? null, init: s.init,
      ex: s.ex, lr: s.lr, x: Math.round(s.x * 10) / 10, y: Math.round(s.y * 10) / 10 })) })),
  seeds: SEEDS, mentors: MENTORS, battles: BATTLES, goals: GOALS, goal_chips: GOAL_CHIPS, mentor_chips: MENTOR_CHIPS,
};`;
const ctx = {};
vm.createContext(ctx);
vm.runInContext(code.replace(/^const /gm, 'var '), ctx);
const out = ctx.OUT;
writeFileSync(new URL('../data/sample_v2.json', import.meta.url), JSON.stringify(out, null, 1) + '\n');
// 66 = いまの版（era 0）で見える結晶。暗黙知の種（未生成）と、あとの版の結晶を除く
const seeds = out.seeds;
const vis = (s) => s.seed ? seeds[s.seed].init === 'born' : (s.era <= 0 && !(s.gone != null && 0 >= s.gone));
const cur = out.fields.flatMap(f => f.crystals).filter(vis);
console.log('crystals(all)=', out.fields.flatMap(f => f.crystals).length, 'visible(era0)=', cur.length);
