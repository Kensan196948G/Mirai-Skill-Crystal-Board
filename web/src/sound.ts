/** 音は Web Audio でその場で合成する（詳細設計書 4章: 音声ファイルを持たない）。利用者が切れる（FR-BD-04）。 */

let ctx: AudioContext | null = null;
let muted = false;

export function setMuted(m: boolean): void {
  muted = m;
}

function tone(freq: number, at: number, dur: number, type: OscillatorType = 'sine', gain = 0.08): void {
  if (!ctx) return;
  const o = ctx.createOscillator();
  const g = ctx.createGain();
  const t = ctx.currentTime + at;
  o.type = type;
  o.frequency.value = freq;
  g.gain.setValueAtTime(0, t);
  g.gain.linearRampToValueAtTime(gain, t + 0.02);
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  o.connect(g).connect(ctx.destination);
  o.start(t);
  o.stop(t + dur + 0.05);
}

export function sfx(name: 'chime' | 'hit' | 'crit' | 'hurt' | 'win' | 'lose' | 'tap'): void {
  if (muted) return;
  try {
    const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AC) return;
    ctx = ctx ?? new AC();
    if (ctx.state === 'suspended') void ctx.resume();
  } catch {
    return;
  }
  const seq: Record<string, [number, number, number, OscillatorType?][]> = {
    chime: [[880, 0, 0.5], [1320, 0.12, 0.6], [1760, 0.24, 0.8]],
    hit: [[220, 0, 0.12, 'triangle']],
    crit: [[440, 0, 0.1, 'triangle'], [660, 0.06, 0.2, 'triangle']],
    hurt: [[140, 0, 0.18, 'sawtooth']],
    win: [[523, 0, 0.3], [659, 0.15, 0.3], [784, 0.3, 0.6]],
    lose: [[330, 0, 0.3], [262, 0.2, 0.5]],
    tap: [[660, 0, 0.05]],
  };
  for (const [f, at, d, t] of seq[name] ?? []) tone(f, at, d, t);
}
