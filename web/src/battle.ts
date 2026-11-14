/**
 * 戦いの画面（WebUI機能詳細設計書 8章、詳細仕様書 6章）。計算はサーバー。画面は行動と、集中の輪を止めた位置だけを送る。
 * 勝っても灯はともらない。勝利のあとは「認定を申請する」だけ（DF-02）。
 */
import { ApiError, post } from './api';
import { clear, h, s } from './dom';
import { sfx } from './sound';

interface Tech { id: string; name: string; light: number }
interface StartRes {
  run_id: string; battle: { id: string; foe_name: string; intro: string; hp: number; light: number; crystal_id: string; ally_label: string };
  techs: Tech[]; no_focus: boolean; state: St; status: string; stance: { no: number; name: string; omen: string }; already: boolean;
}
interface St { foe_hp: number; quality: number; spirit: number; book: number; ally: number; turn: number }
interface ActRes {
  status: string; state: St; dealt?: number; match?: boolean; focus?: number | null; why?: string | null; taken?: number;
  stance?: { no: number; name: string }; next_stance?: { no: number; name: string; omen: string }; reveal?: string[];
  summary?: { turns: number; matched: number; quality: number; whys: string[] }; can_request?: boolean; already?: boolean;
}
interface Opts {
  useFocus: boolean;
  onClose: () => Promise<void>;
  onRequest: (b: { crystal_id: string; light: number }, runId: string) => Promise<void>;
  toast: (m: string) => void;
}

const LIGHTS = ['知識', '実践経験', '技能', '指導能力'];
const PERIOD_MS = 1300; // 集中の輪: 帯は1.3秒で端から端へ動き、往復する（SP-BT-02）

export async function openBattle(id: string, o: Opts): Promise<void> {
  let st: StartRes;
  try {
    st = await post<StartRes>(`/battles/${encodeURIComponent(id)}/runs`);
  } catch (e) {
    o.toast(e instanceof ApiError ? e.message : 'うまくいきませんでした。');
    return;
  }
  const b = st.battle;
  let state = st.state;
  let busy = false;
  let reveal: string[] = [];
  let raf = 0;
  const log = h('ul');
  const hpBar = h('span', { style: 'width:100%' });
  const hpText = h('span');
  const stanceBox = h('div', { class: 'stance', 'aria-live': 'polite' });
  const techs = h('div', { class: 'techs' });
  const status = h('div', { class: 'lead' });
  const timing = h('div', { class: 'timing', role: 'group', 'aria-label': '集中の輪' });
  const res = h('div', { class: 'bres', role: 'status' });
  const foe = h('div', { class: 'foe' }, s('svg', { width: 260, height: 190, viewBox: '0 0 400 260', role: 'img', 'aria-label': `魔物「${b.foe_name}」` },
    s('path', { d: 'M120 230 C 80 150, 130 60, 200 50 C 270 60, 320 150, 280 230 Z', fill: '#211a52', stroke: '#6f6a94', 'stroke-width': 2 }),
    s('ellipse', { cx: 170, cy: 130, rx: 9, ry: 6, fill: '#fff' }), s('ellipse', { cx: 230, cy: 130, rx: 9, ry: 6, fill: '#fff' })));
  const overlay = h('div', { class: 'overlay', role: 'dialog', 'aria-modal': 'true', 'aria-label': `現場の戦い「${b.foe_name}」` });
  const say = (t: string, cls = ''): void => {
    log.append(h('li', { class: cls }, t));
    log.parentElement?.scrollTo({ top: 1e6 });
  };
  const close = async (): Promise<void> => {
    cancelAnimationFrame(raf);
    document.removeEventListener('keydown', onKey);
    overlay.remove();
    await o.onClose();
  };
  const drawState = (): void => {
    hpBar.style.width = `${Math.max(0, (state.foe_hp / b.hp) * 100)}%`;
    hpText.textContent = `${Math.max(0, state.foe_hp)} / ${b.hp}`;
    clear(status, `品質 ${Math.max(0, state.quality)} / 100　気力 ${state.spirit} / 10　基準書 残り ${state.book}　助太刀 残り ${state.ally}`);
    clear(techs, ...st.techs.map((t) => h('button', {
      type: 'button', class: reveal.includes(t.id) ? 'lit' : '', disabled: busy || t.light === 0 || state.spirit < 3,
      onclick: () => useTech(t),
    }, t.name, h('small', {}, t.light === 0 ? '灯 0（使えない）' : `灯 ${t.light}${reveal.includes(t.id) ? '　◎この構えに効く' : ''}`))));
  };
  const showStance = (n: { name: string; omen?: string }, turn: number): void => {
    clear(stanceBox, h('div', { class: 'lead' }, `構え（手番 ${turn + 1}）`), h('b', {}, n.name), n.omen ? h('p', { style: 'margin:0' }, n.omen) : null);
  };
  const act = async (body: Record<string, unknown>): Promise<ActRes | null> => {
    busy = true;
    drawState();
    try {
      return await post<ActRes>(`/battle-runs/${st.run_id}/actions`, body);
    } catch (e) {
      o.toast(e instanceof ApiError ? e.message : 'うまくいきませんでした。');
      return null;
    } finally {
      busy = false;
    }
  };
  const after = (r: ActRes): void => {
    state = r.state;
    if (r.dealt !== undefined && r.dealt > 0) {
      foe.classList.remove('hit');
      void foe.offsetWidth;
      foe.classList.add('hit');
    }
    if (r.status === 'won') return win(r);
    if (r.status === 'lost') return lose();
    reveal = [];
    if (r.next_stance) {
      showStance(r.next_stance, state.turn);
      say(`${b.foe_name}の構え「${r.next_stance.name}」。${r.next_stance.omen}`);
    }
    drawState();
  };
  const useTech = (t: Tech): void => {
    if (busy) return;
    if (st.no_focus || !o.useFocus) {
      void send(t, null);
      return;
    }
    // 集中の輪: 光の帯を止める位置で手ごたえが変わる（FR-BT-04）。スペースキーか「いまだ」で止める
    const marker = h('span', { class: 'm' });
    let pos = 0;
    const t0 = performance.now();
    const loop = (n: number): void => {
      const p = ((n - t0) / PERIOD_MS) % 2;
      pos = p < 1 ? p : 2 - p;
      marker.style.left = `calc(${(pos * 100).toFixed(2)}% - 2px)`;
      raf = requestAnimationFrame(loop);
    };
    const stop = h('button', { type: 'button', class: 'btn pri', onclick: () => { cancelAnimationFrame(raf); timing.classList.remove('on'); void send(t, pos); } }, 'いまだ（スペースキー）');
    clear(timing, h('div', {}, `「${t.name}」— 光の帯が中央に来たら止める`), h('div', { class: 'track' }, h('span', { class: 'mid' }), marker), stop);
    timing.classList.add('on');
    stop.focus();
    raf = requestAnimationFrame(loop);
  };
  const send = async (t: Tech, pos: number | null): Promise<void> => {
    const r = await act(pos === null ? { action: 'tech', tech_id: t.id } : { action: 'tech', tech_id: t.id, stop_pos: Math.round(pos * 1000) / 1000 });
    if (!r) return drawState();
    sfx((r.focus ?? 1) > 1 ? 'crit' : 'hit');
    say(`「${t.name}」${(r.focus ?? 1) > 1 ? '会心の一撃。' : (r.focus ?? 1) < 1 ? '集中が浅い。' : ''}${r.dealt} の手ごたえ。`);
    say(r.match ? (r.why ?? '') : '手ごたえは浅い。この構えには、別の技が効く。', r.match ? 'why' : '');
    if (r.taken) { sfx('hurt'); say(`品質に ${r.taken}。`); }
    after(r);
  };
  const win = (r: ActRes): void => {
    sfx('win');
    techs.replaceChildren();
    const sm = r.summary;
    clear(res, h('h3', {}, '勝利'), h('p', {}, `${b.foe_name}を退けた。${sm?.turns ?? 0}手、品質 ${sm?.quality ?? 0} を守りきった。`),
      sm?.whys.length ? h('div', {}, h('h3', {}, 'この戦いで効いたこと'), h('ul', {}, ...sm.whys.map((w) => h('li', {}, w)))) : null,
      r.already ? h('p', { class: 'lead' }, 'この結晶の灯は、すでに認められています。')
        : h('p', { class: 'lead' }, `勝っただけでは、灯はともりません。戦いの記録を専門者が確かめて、${LIGHTS[b.light - 1]}の灯をともします。`),
      h('div', { class: 'rowb' },
        r.can_request ? h('button', { type: 'button', class: 'btn pri', onclick: async (e: Event) => {
          (e.currentTarget as HTMLButtonElement).disabled = true;
          await o.onRequest({ crystal_id: b.crystal_id, light: b.light }, st.run_id);
          await close();
        } }, '認定を申請する') : null,
        h('button', { type: 'button', class: 'btn', onclick: close }, '盤へ戻る')));
    res.classList.add('on');
    (res.querySelector('button') as HTMLButtonElement | null)?.focus();
  };
  const lose = (): void => {
    sfx('lose');
    techs.replaceChildren();
    clear(res, h('h3', {}, '退却'), h('p', {}, `品質を守りきれなかった。${b.foe_name}は、まだそこにいる。`),
      h('p', { class: 'lead' }, '構えが変わるたびに、効く技も変わります。「基準書をひらく」と、その構えに効く技が光ります。'),
      h('div', { class: 'rowb' }, h('button', { type: 'button', class: 'btn pri', onclick: async () => { overlay.remove(); document.removeEventListener('keydown', onKey); await openBattle(id, o); } }, 'もう一度挑む'),
        h('button', { type: 'button', class: 'btn', onclick: close }, '盤へ戻る')));
    res.classList.add('on');
  };
  const onKey = (e: KeyboardEvent): void => {
    if (e.key === ' ' && timing.classList.contains('on')) {
      e.preventDefault();
      (timing.querySelector('button') as HTMLButtonElement | null)?.click();
    }
  };
  document.addEventListener('keydown', onKey);
  overlay.append(h('div', { class: 'battle' },
    h('section', { class: 'bmain', 'aria-label': '戦い' },
      h('div', { class: 'bhead' }, h('b', {}, b.foe_name), h('span', { class: 'tag g' }, `${LIGHTS[b.light - 1]}の灯`), h('span', { class: 'sp', style: 'flex:1' }),
        h('button', { type: 'button', class: 'btn', onclick: async () => { await act({ action: 'flee' }); await close(); } }, '退く')),
      h('div', { class: 'hp' }, h('span', { class: 'lead' }, '体力'), h('i', {}, hpBar), hpText),
      foe, stanceBox, techs, timing,
      h('div', { class: 'rowb' },
        h('button', { type: 'button', class: 'btn', onclick: async () => {
          const r = await act({ action: 'guard' });
          if (r) { say('守りを固めた。気力が戻る。'); if (r.taken) say(`品質に ${r.taken}。`); after(r); } else drawState();
        } }, '守りを固める'),
        h('button', { type: 'button', class: 'btn', onclick: async () => {
          const r = await act({ action: 'book' });
          if (r) { reveal = r.reveal ?? []; state = r.state; say('基準書をひらいた。この構えに効く技が光る。'); drawState(); } else drawState();
        } }, '基準書をひらく'),
        h('button', { type: 'button', class: 'btn', onclick: async () => {
          const r = await act({ action: 'ally' });
          if (r) { say(`${b.ally_label}が駆けつけた。${r.dealt} の手ごたえ。攻めを封じた。`); after(r); } else drawState();
        } }, `助太刀を呼ぶ（${b.ally_label}）`)),
      status),
    h('aside', { class: 'bside', 'aria-label': '記録' }, h('div', { class: 'blog' }, h('h3', { style: 'margin-top:0' }, '記録'), log), res)));
  document.body.append(overlay);
  showStance(st.stance, 0);
  say(b.intro);
  say(`${b.foe_name}の構え「${st.stance.name}」。${st.stance.omen}`);
  drawState();
  (techs.querySelector('button:not([disabled])') as HTMLButtonElement | null)?.focus();
}
