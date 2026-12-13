/**
 * 音声つきの解説ページ（/explainer/index.html）。本番と同じ CSP（default-src 'self'）の下で動くこと。
 * - アプリの状態（同意など）は変えない。共有の試験 DB を使う他の試験に影響させないため。HUD のリンクは flow.spec で確かめる
 * - インラインの script / style が無く、CSP 違反が出ない（外部ファイルだけで動く）
 * - 全読者の台本に収録した音声があり、▶ で再生が始まり、ポインタが動く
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
  await expect(ex.getByRole('tab')).toHaveCount(5);
  await expect(ex.locator('#audRows tr')).toHaveCount(4);
  expect(await ex.evaluate(() => document.querySelectorAll('style, script:not([src]), [style]').length)).toBe(0);

  // 全読者の台本に、収録した音声がある
  const missing = await ex.evaluate(() => {
    const rec = (window as unknown as { MSCB_AUDIO: Record<string, string> }).MSCB_AUDIO;
    const all = JSON.parse((window as unknown as { dumpScript: () => string }).dumpScript()) as string[];
    return all.filter((t) => !rec[t]);
  });
  expect(missing).toEqual([]);

  // ▶ で、七海の音声が再生され、ポインタが現れる
  await ex.getByRole('button', { name: /解説を聞く/ }).click();
  // audioEl はページの const（window の持ち物ではない）。文字列の式で、同じスクリプトの束縛を読む
  await expect.poll(() => ex.evaluate('(() => { const a = audioEl; return !a.paused && a.currentTime > 0.5 && !a.error; })()'), { timeout: 15000 }).toBe(true);
  await expect(ex.locator('#ptr.on')).toHaveCount(1);
  await expect(ex.locator('.cue-on')).toHaveCount(1);
  await ex.getByRole('button', { name: /止める/ }).click();
  await expect(ex.locator('#ptr.on')).toHaveCount(0);
  expect(problems).toEqual([]);
  await ctx.close();
});
