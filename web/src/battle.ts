/**
 * 戦いの画面（WebUI機能詳細設計書 8章、詳細仕様書 6章）。計算はサーバー。画面は行動と、集中の輪を止めた位置だけを送る。
 * 勝っても灯はともらない。勝利のあとは「認定を申請する」だけ（DF-02）。
 *
 * キーボード（UR-05）: ボタンは作り直さず状態だけ書き換える（押したボタンのフォーカスを保つ）。開いている間は背後を inert にし、
 * Esc で集中の輪を止めるか「退く」へ移る。閉じたら、開いたボタンへフォーカスを戻す。
 * 連打（二重送信）: 送信中は、どの行動も受け付けない（aria-disabled。disabled にするとフォーカスが外れるため）。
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
  onClose: () => Promise<void>;
  onRequest: (b: { crystal_id: string; light: number }, runId: string) => Promise<boolean>;
  toast: (m: string) => void;
}

const LIGHTS = ['知識', '実践経験', '技能', '指導能力'];
const PERIOD_MS = 1300; // 集中の輪: 帯は1.3秒で端から端へ動き、往復する（SP-BT-02）
const BEHIND = ['#board', '#hud', '#dock', '#panel', '.legend'];
let opening = false;

function setInert(on: boolean): void {
  for (const sel of BEHIND) document.querySelector(sel)?.toggleAttribute('inert', on);
}

export async function openBattle(id: string, o: Opts, opener?: HTMLElement | null): Promise<void> {
  if (opening || document.querySelector('.overlay.battle-ov')) return; // 「挑む」の連打で2つ開かない
  opening = true;
  let st: StartRes;
  try {
    st = await post<StartRes>(`/battles/${encodeURIComponent(id)}/runs`);
  } catch (e) {
    o.toast(e instanceof ApiError ? e.message : 'うまくいきませんでした。');
    return;
  } finally {
    opening = false;
  }
  const back = opener ?? (document.activeElement as HTMLElement | null);
  const b = st.battle;
  let state = st.state;
  let busy = false;
  let done = false;
  let reveal: string[] = [];
  let raf = 0;
  let timingTech: Tech | null = null;
  let pos = 0;
  const log = h('ul');
  const hpBar = h('span', { style: 'width:100%' });
  const hpText = h('span');
  const stanceBox = h('div', { class: 'stance', 'aria-live': 'polite' });
  const status = h('div', { class: 'lead', 'aria-live': 'polite' });
  const res = h('div', { class: 'bres', role: 'status' });
  const foe = h('div', { class: 'foe' }, s('svg', { width: 260, height: 190, viewBox: '0 0 400 260', role: 'img', 'aria-label': `魔物「${b.foe_name}」` },
    s('path', { d: 'M120 230 C 80 150, 130 60, 200 50 C 270 60, 320 150, 280 230 Z', fill: '#211a52', stroke: '#6f6a94', 'stroke-width': 2 }),
    s('ellipse', { cx: 170, cy: 130, rx: 9, ry: 6, fill: '#fff' }), s('ellipse', { cx: 230, cy: 130, rx: 9, ry: 6, fill: '#fff' })));
  const overlay = h('div', { class: 'overlay battle-ov', role: 'dialog', 'aria-modal': 'true', 'aria-label': `現場の戦い「${b.foe_name}」` });
  const say = (t: string, cls = ''): void => {
    log.append(h('li', { class: cls }, t));
    log.parentElement?.scrollTo({ top: 1e6 });
  };

  // ===== 行動のボタン（一度だけ作り、状態だけ書き換える） =====
  const guarded = (fn: () => Promise<void> | void) => async (): Promise<void> => {
    if (busy || done) return;
    await fn();
  };
  const techBtns = st.techs.map((t) => {
    const small = h('small');
    const btn = h('button', { type: 'button', 'data-tech': t.id }, t.name, small);
    btn.addEventListener('click', guarded(() => useTech(t)));
    return { t, btn, small };
  });
  const techs = h('div', { class: 'techs' }, ...techBtns.map((x) => x.btn));
  const marker = h('span', { class: 'm' });
  const timingLabel = h('div');
  const stopBtn = h('button', { type: 'button', class: 'btn pri' }, 'いまだ（スペースキー）');
  stopBtn.addEventListener('click', () => {
    if (!timingTech || busy) return;
    const t = timingTech;
    stopTiming();
    void send(t, pos);
  });
  const timing = h('div', { class: 'timing', role: 'group', 'aria-label': '集中の輪' }, timingLabel, h('div', { class: 'track' }, h('span', { class: 'mid' }), marker), stopBtn);
  const fleeBtn = h('button', { type: 'button', class: 'btn' }, '退く');
  const guardBtn = h('button', { type: 'button', class: 'btn' }, '守りを固める');
  const bookBtn = h('button', { type: 'button', class: 'btn' }, '基準書をひらく');
  const allyBtn = h('button', { type: 'button', class: 'btn' }, `助太刀を呼ぶ（${b.ally_label}）`);
  const actBtns = [guardBtn, bookBtn, allyBtn];

  const setDisabled = (el: HTMLElement, off: boolean): void => {
    el.setAttribute('aria-disabled', String(off));
    el.classList.toggle('off', off);
  };
  const drawState = (): void => {
    hpBar.style.width = `${Math.max(0, (state.foe_hp / b.hp) * 100)}%`;
    hpText.textContent = `${Math.max(0, state.foe_hp)} / ${b.hp}`;
    clear(status, `品質 ${Math.max(0, state.quality)} / 100　気力 ${state.spirit} / 10　基準書 残り ${state.book}　助太刀 残り ${state.ally}`);
    for (const x of techBtns) {
      const lit = reveal.includes(x.t.id);
      x.btn.classList.toggle('lit', lit);
      setDisabled(x.btn, busy || done || x.t.light === 0 || state.spirit < 3);
      x.small.textContent = x.t.light === 0 ? '灯 0（使えない）' : `灯 ${x.t.light}${lit ? '　◎この構えに効く' : ''}${state.spirit < 3 ? '　気力が足りない' : ''}`;
    }
    setDisabled(guardBtn, busy || done);
    setDisabled(bookBtn, busy || done || state.book <= 0);
    setDisabled(allyBtn, busy || done || state.ally <= 0);
    setDisabled(fleeBtn, busy || done);
  };
  const showStance = (n: { name: string; omen?: string }, turn: number): void => {
    clear(stanceBox, h('div', { class: 'lead' }, `構え（手番 ${turn + 1}）`), h('b', {}, n.name), n.omen ? h('p', { style: 'margin:0' }, n.omen) : null);
  };
  const act = async (body: Record<string, unknown>): Promise<ActRes | null> => {
    busy = true;
    drawState();
    try {
      return await post<ActRes>(`/battle-runs/${encodeURIComponent(st.run_id)}/actions`, body);
    } catch (e) {
      o.toast(e instanceof ApiError ? e.message : 'うまくいきませんでした。');
      return null;
    } finally {
      busy = false;
      drawState();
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
  const stopTiming = (): void => {
    cancelAnimationFrame(raf);
    timingTech = null;
    timing.classList.remove('on');
  };
  const useTech = (t: Tech): void => {
    if (t.light === 0 || state.spirit < 3) return;
    // 集中の輪を使うかは、戦いを始めた時点のサーバーの設定（st.no_focus）だけで決める。
    // 画面が覚えている設定は、別のタブで変えられると古くなる（F-5）
    if (st.no_focus) {
      void send(t, null);
      return;
    }
    // 集中の輪: 光の帯を止める位置で手ごたえが変わる（FR-BT-04）。前の帯は止めてから動かす
    cancelAnimationFrame(raf);
    timingTech = t;
    const t0 = performance.now();
    const loop = (n: number): void => {
      // rAF の時刻はフレームの始まりで、t0 より前になることがある。負の位置を送らないよう 0 で止める
      const p = (Math.max(0, n - t0) / PERIOD_MS) % 2;
      pos = p < 1 ? p : 2 - p;
      marker.style.left = `calc(${(pos * 100).toFixed(2)}% - 2px)`;
      raf = requestAnimationFrame(loop);
    };
    timingLabel.textContent = `「${t.name}」— 光の帯が中央に来たら止める`;
    timing.classList.add('on');
    stopBtn.focus();
    raf = requestAnimationFrame(loop);
  };
  const send = async (t: Tech, p: number | null): Promise<void> => {
    const r = await act(p === null ? { action: 'tech', tech_id: t.id } : { action: 'tech', tech_id: t.id, stop_pos: Math.min(1, Math.max(0, Math.round(p * 1000) / 1000)) });
    if (!r) return;
    sfx((r.focus ?? 1) > 1 ? 'crit' : 'hit');
    say(`「${t.name}」${(r.focus ?? 1) > 1 ? '会心の一撃。' : (r.focus ?? 1) < 1 ? '集中が浅い。' : ''}${r.dealt} の手ごたえ。`);
    say(r.match ? (r.why ?? '') : '手ごたえは浅い。この構えには、別の技が効く。', r.match ? 'why' : '');
    if (r.taken) { sfx('hurt'); say(`品質に ${r.taken}。`); }
    after(r);
    // 次の手番も、同じ技のボタンから続けられるようにフォーカスを戻す
    if (!done) techBtns.find((x) => x.t.id === t.id)?.btn.focus();
  };
  const close = async (): Promise<void> => {
    stopTiming();
    document.removeEventListener('keydown', onKey);
    overlay.remove();
    setInert(false);
    await o.onClose();
    if (back && document.contains(back)) back.focus();
  };
  const win = (r: ActRes): void => {
    done = true;
    sfx('win');
    drawState();
    const sm = r.summary;
    const reqBtn = r.can_request ? h('button', { type: 'button', class: 'btn pri' }, '認定を申請する') : null;
    reqBtn?.addEventListener('click', async () => {
      if (reqBtn.getAttribute('aria-disabled') === 'true') return;
      setDisabled(reqBtn, true);
      const ok = await o.onRequest({ crystal_id: b.crystal_id, light: b.light }, st.run_id);
      if (ok) await close();
      else setDisabled(reqBtn, false);
    });
    const backBtn = h('button', { type: 'button', class: 'btn', onclick: close }, '盤へ戻る');
    clear(res, h('h3', {}, '勝利'), h('p', {}, `${b.foe_name}を退けた。${sm?.turns ?? 0}手、品質 ${sm?.quality ?? 0} を守りきった。`),
      sm?.whys.length ? h('div', {}, h('h3', {}, 'この戦いで効いたこと'), h('ul', {}, ...sm.whys.map((w) => h('li', {}, w)))) : null,
      r.already ? h('p', { class: 'lead' }, 'この結晶の灯は、すでに認められています。')
        : h('p', { class: 'lead' }, `勝っただけでは、灯はともりません。戦いの記録を専門者が確かめて、${LIGHTS[b.light - 1]}の灯をともします。`),
      h('div', { class: 'rowb' }, reqBtn, backBtn));
    res.classList.add('on');
    (reqBtn ?? backBtn).focus();
  };
  const lose = (): void => {
    done = true;
    sfx('lose');
    drawState();
    const retry = h('button', { type: 'button', class: 'btn pri', onclick: async () => {
      stopTiming();
      document.removeEventListener('keydown', onKey);
      overlay.remove();
      setInert(false);
      await openBattle(id, o, back);
    } }, 'もう一度挑む');
    clear(res, h('h3', {}, '退却'), h('p', {}, `品質を守りきれなかった。${b.foe_name}は、まだそこにいる。`),
      h('p', { class: 'lead' }, '構えが変わるたびに、効く技も変わります。「基準書をひらく」と、その構えに効く技が光ります。'),
      h('div', { class: 'rowb' }, retry, h('button', { type: 'button', class: 'btn', onclick: close }, '盤へ戻る')));
    res.classList.add('on');
    retry.focus();
  };
  const onKey = (e: KeyboardEvent): void => {
    if (e.key === ' ' && timing.classList.contains('on')) {
      e.preventDefault();
      stopBtn.click();
    } else if (e.key === 'Escape') {
      e.preventDefault();
      if (timing.classList.contains('on')) stopTiming();
      else if (done) void close();
      else fleeBtn.focus(); // 退くかどうかは、利用者が Enter で決める
    } else if (e.key === 'Tab') {
      // フォーカスを戦いの画面の中で回す
      const items = [...overlay.querySelectorAll<HTMLElement>('button')].filter((x) => x.offsetParent !== null);
      const first = items[0];
      const last = items[items.length - 1];
      if (!first || !last) return;
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  };

  fleeBtn.addEventListener('click', guarded(async () => {
    const r = await act({ action: 'flee' });
    if (r) await close(); // 送れなかったときは閉じない（記録を中途で残さない）
  }));
  guardBtn.addEventListener('click', guarded(async () => {
    const r = await act({ action: 'guard' });
    if (r) { say('守りを固めた。気力が戻る。'); if (r.taken) say(`品質に ${r.taken}。`); after(r); }
  }));
  bookBtn.addEventListener('click', guarded(async () => {
    if (state.book <= 0) return;
    const r = await act({ action: 'book' });
    if (r) { reveal = r.reveal ?? []; state = r.state; say('基準書をひらいた。この構えに効く技が光る。'); drawState(); }
  }));
  allyBtn.addEventListener('click', guarded(async () => {
    if (state.ally <= 0) return;
    const r = await act({ action: 'ally' });
    if (r) { say(`${b.ally_label}が駆けつけた。${r.dealt} の手ごたえ。攻めを封じた。`); after(r); }
  }));

  document.addEventListener('keydown', onKey);
  overlay.append(h('div', { class: 'battle' },
    h('section', { class: 'bmain', 'aria-label': '戦い' },
      h('div', { class: 'bhead' }, h('b', {}, b.foe_name), h('span', { class: 'tag g' }, `${LIGHTS[b.light - 1]}の灯`), h('span', { style: 'flex:1' }), fleeBtn),
      h('div', { class: 'hp' }, h('span', { class: 'lead' }, '体力'), h('i', {}, hpBar), hpText),
      foe, stanceBox, techs, timing, h('div', { class: 'rowb' }, ...actBtns), status),
    h('aside', { class: 'bside', 'aria-label': '記録' }, h('div', { class: 'blog' }, h('h3', { style: 'margin-top:0' }, '記録'), log), res)));
  document.body.append(overlay);
  setInert(true);
  showStance(st.stance, 0);
  say(b.intro);
  say(`${b.foe_name}の構え「${st.stance.name}」。${st.stance.omen}`);
  drawState();
  (techBtns.find((x) => x.btn.getAttribute('aria-disabled') !== 'true')?.btn ?? fleeBtn).focus();
}
