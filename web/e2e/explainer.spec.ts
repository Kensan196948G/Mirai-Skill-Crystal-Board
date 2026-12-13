/**
 * 音声つきの解説ページ（/explainer/index.html）。本番と同じ CSP（default-src 'self'）の下で動くこと。
 * - アプリの状態（同意など）は変えない。共有の試験 DB を使う他の試験に影響させないため。HUD のリンクは flow.spec で確かめる
 * - インラインの script / style が無く、CSP 違反が出ない（外部ファイルだけで動く）
 * - 左メニュー＋右の固定の詳細。ページもパネルもスクロールしない（画面の大きさを変えても）
 * - 全読者の台本に収録した音声があり、▶ でタイトルから読み上げ、ポインタが動き、話に合わせて右の画面が切り替わる
 */
import { expect, test } from '@playwright/test';

const token = (): string => {
  const t = process.env.MSCB_E2E_TOKEN_LEARNER;
  if (!t) throw new Error('MSCB_E2E_TOKEN_LEARNER がありません（scripts/e2e_web.sh から動かす）');
  return t;
};

test('解説ページが CSP の下で動き、音声とポインタが動く', async ({ browser }) => {
  const ctx = await browser.newContext({ extraHTTPHeaders: { 'Cf-Access-Jwt-Assertion': token() }, viewport: { width: 1320, height: 820 } });
  const problems: string[] = [];
  const ex = await ctx.newPage();
  ex.on('console', (m) => { if (m.type() === 'error' || /Content Security Policy/i.test(m.text())) problems.push(m.text()); });
  ex.on('pageerror', (e) => problems.push(String(e)));
  const res = await ex.goto('/explainer/index.html');
  expect(res?.status()).toBe(200);
  expect(res?.headers()['content-security-policy']).toContain("default-src 'self'");

  // 外部ファイルだけで描かれる（インラインは CSP で止まる）
  await expect(ex.locator('[data-aud]')).toHaveCount(5);
  await expect(ex.locator('#menu .mi')).toHaveCount(9);
  await expect(ex.locator('#audRows tr')).toHaveCount(4);
  // 配信される HTML に、インラインの style / script が無い（実行時に CSSOM で入れる値は、CSP の対象外）
  expect(await ex.evaluate(async () => /<style|\sstyle=|<script(?![^>]*\ssrc=)/i.test(await (await fetch('/explainer/index.html')).text()))).toBe(false);

  // 全読者の台本に、収録した音声がある
  const missing = await ex.evaluate(() => {
    const rec = (window as unknown as { MSCB_AUDIO: Record<string, string> }).MSCB_AUDIO;
    const all = JSON.parse((window as unknown as { dumpScript: () => string }).dumpScript()) as string[];
    return all.filter((t) => !rec[t]);
  });
  expect(missing).toEqual([]);

  // どの画面・どの読者でも、スクロールが出ない（デスクトップ、小さめのノート、スマホ）
  const noScroll = (): Promise<string[]> => ex.evaluate(`(() => {
    const bad = [], chk = (l) => { const p = document.querySelector('.panel.on'); if (p.scrollHeight - p.clientHeight > 1 || document.documentElement.scrollHeight > innerHeight + 1) bad.push(innerWidth + 'x' + innerHeight + ' ' + l); };
    for (const [id] of PANELS) { if (id === 'p4') { for (const k of ORDER) { cur = k; renderAud(); showPanel('p4'); chk('aud:' + k); } } else { showPanel(id); chk(id); } }
    showPanel('p1'); return bad; })()`);
  for (const vp of [{ width: 1320, height: 820 }, { width: 1280, height: 720 }, { width: 390, height: 800 }]) {
    await ex.setViewportSize(vp);
    expect(await noScroll()).toEqual([]);
  }
  await ex.setViewportSize({ width: 1320, height: 820 });

  // ▶ で、タイトルから七海の音声が再生され、ポインタが現れる
  await ex.getByRole('button', { name: /解説を聞く/ }).click();
  // audioEl はページの const（window の持ち物ではない）。文字列の式で、同じスクリプトの束縛を読む
  await expect.poll(() => ex.evaluate('(() => { const a = audioEl; return !a.paused && a.currentTime > 0.5 && !a.error; })()'), { timeout: 15000 }).toBe(true);
  await expect(ex.locator('#capwho')).toContainText('タイトル');
  await expect(ex.locator('#captext')).toContainText('かんたん解説');
  await expect(ex.locator('#ptr.on')).toHaveCount(1);
  await expect(ex.locator('.cue-on')).toHaveCount(1);
  // 話が進むと、右の画面が切り替わる（概要 → …）。メニューで選ぶと、その画面の話へ移る
  await ex.locator('[data-panel=p5]').click();
  await expect(ex.locator('#p5.on')).toHaveCount(1);
  await expect(ex.locator('#capwho')).toContainText('解説');
  await ex.getByRole('button', { name: '止める' }).click();
  await expect(ex.locator('#ptr.on')).toHaveCount(0);
  expect(problems).toEqual([]);
  await ctx.close();
});
