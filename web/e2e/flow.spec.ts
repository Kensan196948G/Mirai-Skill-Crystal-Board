/**
 * 画面の受入条件（承認した設計案 2026-11-14）:
 * ① 3つの役割で 戦い→申請→認定→点灯 が画面で通る
 * ② キーボードで結晶を選べ、フォーカスが見える
 * ④ 登録なし・同意・AI停止などの状態が出る
 * ⑤ 幅390 で書が下半分に重なる
 */
import { execFileSync } from 'node:child_process';
import { expect, test, type Browser, type BrowserContext, type Page } from '@playwright/test';

const token = (who: string): string => {
  const t = process.env[`MSCB_E2E_TOKEN_${who.toUpperCase()}`];
  if (!t) throw new Error(`MSCB_E2E_TOKEN_${who.toUpperCase()} がありません（scripts/e2e_web.sh から動かす）`);
  return t;
};
const shots = process.env.MSCB_E2E_SHOTS;

/** 盤の見え方は端末に残す（既定はスフィア）。2次元の盤を見る試験は、平面に固定してから開く */
type BoardMode = 'sphere' | 'flat';

async function as(
  browser: Browser,
  who: string,
  viewport = { width: 1320, height: 820 },
  mode: BoardMode = 'flat',
): Promise<{ ctx: BrowserContext; page: Page }> {
  const ctx = await browser.newContext({ extraHTTPHeaders: { 'Cf-Access-Jwt-Assertion': token(who) }, viewport });
  const page = await ctx.newPage();
  await page.addInitScript((m: string) => {
    try {
      localStorage.setItem('mscb-board-mode', m);
    } catch {
      /* 端末に残せないときは、既定の見え方で動く */
    }
  }, mode);
  return { ctx, page };
}

async function consent(page: Page): Promise<void> {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: '技晶盤を使う前に' })).toBeVisible();
  await expect(page.getByText('順位づけや人事評価には使いません。')).toBeVisible();
  await page.getByRole('button', { name: '同意して、盤をひらく' }).click();
  await expect(page.locator('#board .cr').first()).toBeVisible();
}

/** 盤を開く。同意がまだなら同意する（前の試験で同意済みのこともある） */
async function openBoard(page: Page): Promise<void> {
  await page.goto('/');
  const agree = page.getByRole('button', { name: '同意して、盤をひらく' });
  if (await agree.isVisible().catch(() => false)) await agree.click();
  await expect(page.locator('#board .cr').first()).toBeVisible();
}

function runWorker(): void {
  const root = process.env.MSCB_E2E_ROOT ?? '..';
  execFileSync(`${root}/.venv/bin/python`, ['-m', 'mscb_worker', 'run-once'], { cwd: root, env: { ...process.env, PYTHONPATH: 'api:worker:.' } });
}

test.describe.configure({ mode: 'serial' });

test('画面と死活の入口は HEAD にも答える（監視の問い合わせ）', async ({ request }) => {
  // 本番ログで HEAD / が 405 だった（2026-11-14）。GET と同じ道で、本文なしの 200 を返す
  for (const path of ['/', '/healthz']) {
    const r = await request.head(path);
    expect(r.status(), path).toBe(200);
  }
});

test('登録のない人には、盤を出さない', async ({ browser }) => {
  const { ctx, page } = await as(browser, 'nobody');
  await page.goto('/');
  await expect(page.getByText('利用の登録がありません。管理者にお知らせください。')).toBeVisible();
  await expect(page.locator('#board .cr')).toHaveCount(0);
  await ctx.close();
});

test('① 戦い → 申請 → 認定 → 点灯 を3つの役割で通す', async ({ browser }) => {
  // 若手技師: 同意 → 集中の輪を切る → 戦う → 勝つ → 申請
  const L = await as(browser, 'learner');
  await consent(L.page);
  await expect(L.page.getByRole('navigation', { name: '視点' }).getByRole('button')).toHaveText(['若手技師']);
  await expect(L.page.getByRole('button', { name: '管理', exact: true })).toHaveCount(0);
  await L.page.getByRole('button', { name: 'この盤について' }).click();
  const saved = L.page.waitForResponse((r) => r.url().endsWith('/api/v1/me/settings') && r.request().method() === 'PUT' && r.ok());
  await L.page.getByLabel('集中の輪を使う').uncheck();
  await saved;
  await expect(L.page.getByLabel('集中の輪を使う')).not.toBeChecked();
  await L.page.getByRole('navigation', { name: '機能' }).getByRole('button', { name: '現場の戦い' }).click();
  const card = L.page.locator('.card', { hasText: '冷え継ぎの影' });
  await card.getByRole('button', { name: '挑む' }).click();
  const battle = L.page.getByRole('dialog', { name: /現場の戦い/ });
  await expect(battle).toBeVisible();
  if (shots) await L.page.screenshot({ path: `${shots}/battle.png` });
  for (const tech of ['運搬・打込み計画', '締固め', '養生計画', '運搬・打込み計画']) {
    const logs = await battle.locator('.blog li').count();
    await battle.getByRole('button', { name: new RegExp(`^${tech}`) }).click();
    // 手番の処理が終わる（記録が増える）のを待つ
    await expect.poll(() => battle.locator('.blog li').count()).toBeGreaterThan(logs + 1);
  }
  await expect(battle.getByRole('heading', { name: '勝利' })).toBeVisible();
  await expect(battle.getByText('勝っただけでは、灯はともりません。')).toBeVisible();
  await expect(battle.getByText('専門者の役として')).toHaveCount(0); // DF-02
  await battle.getByRole('button', { name: '認定を申請する' }).click();
  await expect(L.page.locator('#toast')).toContainText('認定を申請しました。専門者の確認を待ちます。');
  await expect(L.page.locator('#board .cr[data-id="concrete-4"]')).toHaveAttribute('aria-label', /灯 2 \/ 4、認定待ち/);

  runWorker(); // 認定票（規則）をつくり、確認待ちに進める

  // 専門者（技術者）: 認定の儀 → 認定票 → 妥当と認める
  const M = await as(browser, 'm1');
  await consent(M.page);
  await expect(M.page.getByRole('navigation', { name: '視点' }).getByRole('button')).toHaveText(['ベテラン・専門者']);
  await expect(M.page.getByRole('button', { name: '管理', exact: true })).toBeVisible();
  await expect(M.page.getByLabel('確認待ち 1 件')).toBeVisible();
  const rite = M.page.locator('.card', { hasText: '打重ね・打継ぎ管理' });
  await expect(rite).toContainText('推奨：妥当');
  if (shots) await M.page.screenshot({ path: `${shots}/rite.png` });
  await rite.getByRole('button', { name: '妥当と認め、灯をともす' }).click();
  await expect(M.page.locator('#toast')).toContainText('に、技能の灯がともった。');

  // 若手技師: 開き直すと結晶が光り、灯が1つ増えている
  await L.page.reload();
  await expect(L.page.locator('#toast')).toContainText('「打重ね・打継ぎ管理」に、技能の灯がともった。');
  await expect(L.page.locator('#board .cr[data-id="concrete-4"]')).toHaveAttribute('aria-label', /灯 3 \/ 4/);
  if (shots) await L.page.screenshot({ path: `${shots}/lit.png` });

  // 経営・WG: 見取り図は人数だけ（仮データの注記）
  const E = await as(browser, 'exec');
  await consent(E.page);
  await expect(E.page.getByText('仮データを含みます')).toBeVisible();
  await expect(E.page.getByRole('navigation', { name: '機能' }).getByRole('button', { name: '現場の戦い' })).toHaveCount(0);
  await expect(E.page.getByText('朝日 陽向')).toHaveCount(0);
  if (shots) await E.page.screenshot({ path: `${shots}/map.png` });
  for (const x of [L, M, E]) await x.ctx.close();
});

test('役割にない機能は出さない（UR-08）', async ({ browser }) => {
  const L = await as(browser, 'learner');
  await L.page.goto('/');
  // 中央の結晶には「土木技術者」の名前が付いている（2026-11-14 ユーザー依頼）
  await expect(L.page.getByRole('img', { name: '原初の結晶　土木技術者' })).toBeVisible();
  await expect(L.page.locator('#board .core-label')).toHaveText('土木技術者');
  const dockL = L.page.getByRole('navigation', { name: '機能' });
  await expect(dockL.getByRole('button', { name: /認定の儀/ })).toHaveCount(0);
  await expect(dockL.getByRole('button', { name: '技術の見取り図' })).toHaveCount(0);
  const E = await as(browser, 'exec');
  await E.page.goto('/');
  await expect(E.page.getByRole('button', { name: '妥当と認め、灯をともす' })).toHaveCount(0);
  await expect(E.page.getByRole('navigation', { name: '機能' }).getByRole('button', { name: /認定の儀/ })).toHaveCount(0);
  for (const x of [L, E]) await x.ctx.close();
});

test('② キーボードだけで戦える（フォーカスを保ち、集中の輪はスペースで止める）', async ({ browser }) => {
  const L = await as(browser, 'learner');
  await L.page.goto('/');
  // Tab で結晶に届き、フォーカスが見える
  await L.page.locator('body').focus();
  let onCrystal = false;
  for (let i = 0; i < 40 && !onCrystal; i++) {
    await L.page.keyboard.press('Tab');
    onCrystal = await L.page.evaluate(() => !!document.activeElement?.closest('#board .cr'));
  }
  expect(onCrystal).toBe(true);
  const stroke = await L.page.evaluate(() => getComputedStyle(document.activeElement!.querySelector('.body')!).stroke);
  expect(stroke).toBe('rgb(245, 226, 168)'); // :focus-visible の金色の縁
  await L.page.keyboard.press('Enter');
  await expect(L.page.locator('#panel-title')).toBeFocused(); // 書を開いたら見出しへ
  await L.page.keyboard.press('Escape');
  await expect(L.page.locator('body')).not.toHaveClass(/panel-open/);

  // 集中の輪を使う設定に戻す（①で切っている）
  await L.page.getByRole('button', { name: 'この盤について' }).press('Enter');
  const saved2 = L.page.waitForResponse((r) => r.url().endsWith('/api/v1/me/settings') && r.request().method() === 'PUT' && r.ok());
  await L.page.getByLabel('集中の輪を使う').check();
  await saved2;
  await L.page.getByRole('navigation', { name: '機能' }).getByRole('button', { name: '現場の戦い' }).press('Enter');
  await L.page.locator('.card', { hasText: 'たわみの大蛇' }).getByRole('button', { name: '挑む' }).press('Enter');
  const battle = L.page.getByRole('dialog', { name: /たわみの大蛇/ });
  await expect(battle).toBeVisible();
  await expect(L.page.locator('#board')).toHaveAttribute('inert', '');
  const pick: Record<string, string> = { のしかかる: '主桁・大引の照査', しならせる: '主桁・大引の照査', 足をすくう: '支柱の座屈と水平つなぎ' };
  for (let turn = 0; turn < 12; turn++) {
    if (await battle.getByRole('heading', { name: /勝利|退却/ }).count()) break;
    const stance = (await battle.locator('.stance b').textContent()) ?? '';
    const spirit = Number(/気力 (\d+)/.exec((await battle.locator('.lead[aria-live]').last().textContent()) ?? '')?.[1] ?? 0);
    if (spirit < 3) {
      const g = battle.getByRole('button', { name: '守りを固める' });
      const logs0 = await battle.locator('.blog li').count();
      await g.focus();
      await L.page.keyboard.press('Enter');
      await expect.poll(() => battle.locator('.blog li').count()).toBeGreaterThan(logs0);
      await expect(g).toBeFocused();
      continue;
    }
    const btn = battle.getByRole('button', { name: new RegExp(`^${pick[stance] ?? '主桁・大引の照査'}`) });
    const logs = await battle.locator('.blog li').count();
    await btn.focus();
    await L.page.keyboard.press('Enter');
    // 集中の輪: 「いまだ」にフォーカスが移り、スペースで止める
    await expect(battle.getByRole('button', { name: /いまだ/ })).toBeFocused();
    await L.page.keyboard.press(' ');
    // 手番の処理が終わる（記録が増える）のを待ってから確かめる
    await expect.poll(() => battle.locator('.blog li').count()).toBeGreaterThan(logs + 1);
    await expect(battle.locator('[aria-disabled="true"]', { hasText: '守りを固める' })).toHaveCount(0, { timeout: 5000 }).catch(() => undefined);
    if (!(await battle.getByRole('heading', { name: /勝利|退却/ }).count())) await expect(btn).toBeFocused(); // 手番のあともフォーカスが残る（レビュー H-1）
  }
  await expect(battle.getByRole('heading', { name: '勝利' })).toBeVisible();
  // フォーカスは戦いの画面の中で回る
  for (let i = 0; i < 25; i++) await L.page.keyboard.press('Tab');
  expect(await L.page.evaluate(() => !!document.activeElement?.closest('.battle-ov'))).toBe(true);
  await battle.getByRole('button', { name: '認定を申請する' }).focus();
  await L.page.keyboard.press('Enter');
  await expect(L.page.locator('#toast')).toContainText('認定を申請しました。');
  await expect(L.page.locator('#board')).not.toHaveAttribute('inert', '');
  await L.ctx.close();
});

test('④ AIが止まっていると、その旨が出る', async ({ browser }) => {
  const L = await as(browser, 'learner');
  await L.page.goto('/');

  const M = await as(browser, 'm1');
  await M.page.goto('/');
  await M.page.getByRole('button', { name: '管理', exact: true }).click();
  await M.page.getByLabel('導きの線').uncheck();
  await expect(M.page.locator('#toast')).toContainText('導きの線を止めました。');
  await L.page.getByRole('navigation', { name: '機能' }).getByRole('button', { name: 'こうなりたい' }).click();
  await L.page.getByRole('button', { name: '現場所長になりたい' }).click();
  await expect(L.page.getByText('AIの機能は、管理者が止めています。決められた規則で提案します。')).toBeVisible();
  await expect(L.page.getByRole('heading', { name: '現場を束ねる所長への道' })).toBeVisible();
  await expect(L.page.locator('#board .guide path')).toHaveCount(1);
  await M.page.getByLabel('導きの線').check(); // 後の試験に影響しないよう戻す
  await expect(M.page.locator('#toast')).toContainText('導きの線を動かしました。');
  for (const x of [L, M]) await x.ctx.close();
});

test('⑤ 幅390 では、書を画面の下半分に重ねる', async ({ browser }) => {
  const L = await as(browser, 'learner', { width: 390, height: 844 });
  await L.page.goto('/');
  await L.page.getByRole('navigation', { name: '機能' }).getByRole('button', { name: '現場の戦い' }).click();
  const box = await L.page.locator('#panel').boundingBox();
  expect(box).not.toBeNull();
  expect(box!.width).toBeGreaterThan(380);
  expect(box!.y).toBeGreaterThanOrEqual(844 * 0.4); // 下半分（50%）に、ドックの高さぶんの余裕
  // 書は HUD の下・ドックの上に収まり、閉じるボタンは指で押せる大きさ（44px）を保つ
  const hud = await L.page.locator('#hud').boundingBox();
  expect(hud).not.toBeNull();
  expect(box!.y).toBeGreaterThanOrEqual(hud!.y + hud!.height - 1);
  const close = await L.page.getByRole('button', { name: '書を閉じる' }).boundingBox();
  expect(close).not.toBeNull();
  expect(close!.width).toBeGreaterThanOrEqual(44);
  expect(close!.height).toBeGreaterThanOrEqual(44);
  const dock = await L.page.getByRole('navigation', { name: '機能' }).boundingBox();
  expect(dock).not.toBeNull();
  expect(box!.y + box!.height).toBeLessThanOrEqual(dock!.y + 1);
  // 盤は書の上端で止める（以前は画面の 50% まで使っていたため、書の下に盤の領域名が潜っていた）
  const labels = await L.page.locator('#board .area-label').evaluateAll((els) =>
    els.map((e) => {
      const r = e.getBoundingClientRect();
      return { bottom: r.bottom };
    }));
  expect(labels.length).toBeGreaterThan(0);
  for (const l of labels) expect(l.bottom).toBeLessThanOrEqual(box!.y + 1);
  await expect(L.page.getByRole('navigation', { name: '視点' }).getByRole('button')).toHaveText(['若手']);
  if (shots) await L.page.screenshot({ path: `${shots}/mobile.png` });
  const overflow = await L.page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(overflow).toBe(false);
  await L.ctx.close();
});

test('縦が短い画面では、書を開くと凡例を隠す', async ({ browser }) => {
  // 横向きのスマートフォンなど、縦が短い画面では凡例が書に重なるため、書を開いているあいだは隠す
  const { ctx, page } = await as(browser, 'learner', { width: 390, height: 500 });
  await page.goto('/');
  //  learner のホーム（技師の書）が自動で開くので、いったん閉じてから確かめる
  const close = page.getByRole('button', { name: '書を閉じる' });
  await expect(close).toBeVisible();
  await close.click();
  await expect(page.locator('.legend')).toBeVisible();
  await page.getByRole('navigation', { name: '機能' }).getByRole('button', { name: '現場の戦い' }).click();
  await expect(page.locator('.legend')).toBeHidden();
  await ctx.close();
});

test('見取り図の少人数セルは — で示し、表の見出しを読み上げる', async ({ browser }) => {
  // サーバーの少人数セル抑制（人数を返さない）を、画面が — と言葉で示すこと。
  // 集計の表は caption・scope つきで、見出しと行が見分けられること（FR-MP-03、a11y）。
  const { ctx, page } = await as(browser, 'exec');
  const stages = [
    { stage: 1, label: 'Lv1 基本' },
    { stage: 2, label: 'Lv2 専門' },
    { stage: 3, label: 'Lv3 高度' },
    { stage: 4, label: 'Lv4 深層' },
  ];
  const sections = [{ id: 'seko', name: '施工本部', color: '#f3b450' }];
  await page.route('**/api/v1/map', (route) =>
    route.fulfill({
      json: {
        available: true,
        includes_dummy: false,
        notice: '',
        labels: { lack: '不足', solo: '特定の1名に依存', flow: '継承が進行中', ok: '保有' },
        summary: { lack: 0, solo: 0, flow: 0, ok: 0 },
        items: [],
        matrix: {
          stages,
          sections,
          cells: [
            { section_id: 'seko', stage: 1, people: null, suppressed: true, crystals: 2 },
            { section_id: 'seko', stage: 2, people: 0, suppressed: false, crystals: 1 },
            { section_id: 'seko', stage: 3, people: 0, suppressed: false, crystals: 1 },
            { section_id: 'seko', stage: 4, people: 0, suppressed: false, crystals: 0 },
          ],
        },
        matrix_note: '少人数（3名未満）のセルは — で示します。',
        person_matrix: {
          stages,
          sections,
          cells: [{ section_id: 'seko', stage: 1, people: null, suppressed: true }],
        },
        person_matrix_note: '少人数（3名未満）のセルは — で示します。',
      },
    }));
  await page.goto('/');
  const table = page.getByRole('table', { name: '本部 × 段階の人数', exact: true });
  await expect(table).toBeVisible();
  await expect(table.getByRole('columnheader', { name: 'Lv1 基本' })).toBeVisible();
  await expect(table.getByRole('rowheader', { name: /施工本部/ })).toBeVisible();
  await expect(table.getByRole('cell', { name: /少人数のため非表示/ })).toHaveText('—');
  await expect(page.getByText('少人数（3名未満）のセルは — で示します。').first()).toBeVisible();
  await ctx.close();
});

test('別のタブで集中の輪を入れても、開いたままのタブの戦いで輪が出る（F-5）', async ({ browser }) => {
  // 画面は開いた時点の設定で判断し、サーバーは戦いを始めた時点の設定で判断していた。
  // 食い違うと、止めた位置を送らず、技を選ぶたびに 422 になっていた（2026-11-15 Deep Debug）
  const L = await as(browser, 'learner');
  const setFocus = async (page: Page, on: boolean): Promise<void> => {
    await page.goto('/');
    await page.getByRole('button', { name: 'この盤について' }).click();
    const box = page.getByLabel('集中の輪を使う');
    if ((await box.isChecked()) === on) await box.setChecked(!on);
    const saved = page.waitForResponse((r) => r.url().endsWith('/api/v1/me/settings') && r.request().method() === 'PUT' && r.ok());
    await box.setChecked(on);
    await saved;
  };
  await setFocus(L.page, false); // このタブは「切」を覚えている
  const other = await L.ctx.newPage();
  await setFocus(other, true); // 別のタブで「入」に変える
  await other.close();

  await L.page.getByRole('button', { name: '閉じる' }).first().click().catch(() => undefined);
  await L.page.getByRole('navigation', { name: '機能' }).getByRole('button', { name: '現場の戦い' }).click();
  await L.page.locator('.card', { hasText: '冷え継ぎの影' }).getByRole('button', { name: '挑む' }).click();
  const battle = L.page.getByRole('dialog', { name: /冷え継ぎの影/ });
  await expect(battle).toBeVisible();
  const bad = L.page.waitForResponse((r) => r.url().includes('/actions') && r.status() === 422, { timeout: 3000 }).catch(() => null);
  await battle.getByRole('button', { name: /^締固め/ }).click();
  await expect(battle.getByRole('button', { name: /いまだ/ })).toBeVisible();
  expect(await bad).toBeNull();
  await L.ctx.close();
});

test('本部タブは2段目、右側の操作は1段目に揃う（HUD）', async ({ browser }) => {
  // 本部タブを HUD の末尾に置く（右側の「灯った結晶・音・管理・この盤について」と同じ行に並べる）。
  // 先頭に置くと、右側の操作が3段目に落ちて「ずれて見える」（2026-11-17 の指摘）。
  const { ctx, page } = await as(browser, 'learner');
  await page.goto('/');
  await expect(page.locator('#board .cr').first()).toBeVisible();
  const views = await page.getByRole('navigation', { name: '視点' }).boundingBox();
  const about = await page.getByRole('button', { name: 'この盤について' }).boundingBox();
  expect(views && about).toBeTruthy();
  const mid = (b: { y: number; height: number }): number => b.y + b.height / 2;
  expect(Math.abs(mid(views!) - mid(about!))).toBeLessThan(8);
  const sections = await page.getByRole('navigation', { name: '本部' }).boundingBox();
  expect(sections).not.toBeNull();
  expect(sections!.y).toBeGreaterThan(mid(views!));
  await ctx.close();
});

test('狭い画面でも、盤の領域名が画面とパネルに収まる', async ({ browser }) => {
  // 文字は画面上の大きさを保つため、外周の円だけを基準にすると、狭い画面で領域名が画面外・パネル下にはみ出す。
  // 実際の外接矩形でフィットしていることを固定する（2026-11-17 の指摘）。
  const { ctx, page } = await as(browser, 'learner', { width: 950, height: 720 });
  await page.goto('/');
  await expect(page.locator('#board .cr').first()).toBeVisible();
  const info = await page.evaluate(() => {
    const panel = document.querySelector('#panel') as HTMLElement;
    const pr = getComputedStyle(panel).display !== 'none' ? panel.getBoundingClientRect() : null;
    const labels = [...document.querySelectorAll('#board .area-label')].map((e) => {
      const r = e.getBoundingClientRect();
      return { l: r.left, r: r.right, t: r.top, b: r.bottom };
    });
    const hud = document.querySelector('#hud')!.getBoundingClientRect();
    return { vw: innerWidth, vh: innerHeight, panelLeft: pr ? pr.left : innerWidth, hudBottom: hud.bottom, labels };
  });
  expect(info.labels.length).toBeGreaterThan(0);
  for (const l of info.labels) {
    expect(l.l).toBeGreaterThanOrEqual(-1);
    expect(l.r).toBeLessThanOrEqual(info.panelLeft + 1);
    expect(l.t).toBeGreaterThanOrEqual(info.hudBottom - 1);
    expect(l.b).toBeLessThanOrEqual(info.vh);
  }
  await ctx.close();
});

test('本部タブを切り替えると、盤の領域も切り替わる', async ({ browser }) => {
  // 本部タブは分野だけでなく領域（角度）も切り替える。管理・営業の領域を後から足せるようにするため。
  const { ctx, page } = await as(browser, 'learner');
  await page.goto('/');
  await expect(page.locator('#board .cr').first()).toBeVisible();
  const labels = (): Promise<string[]> => page.locator('#board .area-label').allTextContents();
  expect(await labels()).toHaveLength(1);
  expect((await labels())[0]).toContain('施工管理');
  await page.getByRole('navigation', { name: '本部' }).getByRole('button', { name: '技術本部' }).click();
  await expect.poll(async () => (await labels()).length).toBe(2);
  expect((await labels()).join(' ')).toContain('設計・解析');
  expect((await labels()).join(' ')).toContain('専門技術');
  await page.getByRole('navigation', { name: '本部' }).getByRole('button', { name: '管理本部' }).click();
  await expect.poll(async () => (await labels()).length).toBe(0);
  await expect(page.getByText('この本部の技はまだ盤にありません')).toBeVisible();
  await ctx.close();
});

test('スフィア盤は4つの部門を出し、同じ技が2つの部門に出る（共有）', async ({ browser }) => {
  // 面＝部門（角度）、深さ＝下の層。同じ技を複数の部門が持ってよい（2026-11-18 の要件）。
  // data/board/shared_skills.json が kotei-* を施工本部の技として管理本部にも足している。
  const { ctx, page } = await as(browser, 'learner', undefined, 'sphere');
  await openBoard(page);
  await expect(page.getByRole('group', { name: '盤の見え方' }).getByRole('button', { name: 'スフィア' }))
    .toHaveAttribute('aria-pressed', 'true');
  const labels = await page.locator('#board .sector-label').allTextContents();
  expect([...labels].sort()).toEqual(['管理本部', '技術本部', '施工本部', '営業本部'].sort());
  // 共有された技は、施工本部と管理本部の両方の扇形に出る（同じ data-id が 2 つ）
  await expect(page.locator('#board .cr[data-id="kotei-1"]')).toHaveCount(2);
  await expect(page.locator('#board .depth-arrow-label')).toContainText('専門性の深まり');
  // 層の名前（Lv1 基本〜）
  await expect(page.locator('#board .layer-label').first()).toContainText('Lv1 基本');
  // 平面の盤に戻せる（同じ結晶が 1 つになる）
  await page.getByRole('group', { name: '盤の見え方' }).getByRole('button', { name: '平面' }).click();
  await expect(page.locator('#board .sector-label')).toHaveCount(0);
  await expect(page.locator('#board .area-label').first()).toBeVisible();
  await expect(page.locator('#board .cr[data-id="kotei-1"]')).toHaveCount(1); // 施工本部のタブでは 1 つ
  await ctx.close();
});

test('「反映」で最新の盤を読み直せる', async ({ browser }) => {
  // リアルタイムの代わり。押すと公開版を取り直す（2026-11-18 の決定 7）
  const { ctx, page } = await as(browser, 'learner');
  await openBoard(page);
  await page.getByRole('button', { name: '反映' }).click();
  await expect(page.locator('#toast')).toContainText('にしました');
  await expect(page.locator('#board .cr').first()).toBeVisible();
  await ctx.close();
});

test('スフィア盤: 段階の版を公開すると、選んだ Lv1 の技から Lv2 の枝が開く', async ({ browser }) => {
  // 段階と前提は下書きとして入る（load-stage-pilot）。承認・公開は人の役割で行う（AIは公開しない）。
  // ここは受入試験の前提づくりとして、専門者・経営・管理者のトークンで、画面と同じ順に公開する。
  const M = await as(browser, 'm1'); // 専門者・管理者
  const E = await as(browser, 'exec'); // 経営・WG
  const write = { headers: { 'X-MSCB-Request': '1', 'Content-Type': 'application/json' } };
  const versions = (await (await M.page.request.get('/api/v1/board/versions')).json()) as
    { no: number; status: string }[];
  const draft = versions.find((v) => v.status === 'draft');
  expect(draft, '段階の下書き（load-stage-pilot）があること').toBeTruthy();
  const no = draft!.no;
  expect((await M.page.request.post(`/api/v1/board/changes/${no}/submit`, write)).ok()).toBeTruthy();
  expect((await E.page.request.post(`/api/v1/board/versions/${no}/approve`, write)).ok()).toBeTruthy();
  expect((await M.page.request.post(`/api/v1/board/versions/${no}/publish`, write)).ok()).toBeTruthy();
  await M.ctx.close();
  await E.ctx.close();

  const { ctx, page } = await as(browser, 'learner', undefined, 'sphere');
  await openBoard(page);
  // 「型枠の構成と部材名称」（Lv1）を選ぶと、前提にこれを置く Lv2 の技が下の層に出る。
  // 灯の後光がゆっくり動くため、クリックではなくキーボード（Tab で届く）で選ぶ
  const root = page.locator('#board .cr[data-id="katawaku-0"]');
  await expect(root).toHaveCount(1);
  await root.focus();
  await page.keyboard.press('Enter');
  await expect(page.locator('#board .cr[data-id="katawaku-4"]')).toHaveCount(1);
  await expect(page.locator('#board .cr[data-id="katawaku-1"]')).toHaveCount(1);
  // 深さは、上の層より下にある
  const yOf = async (id: string): Promise<number> =>
    ((await page.locator(`#board .cr[data-id="${id}"]`).boundingBox()) ?? { y: 0 }).y;
  expect(await yOf('katawaku-4')).toBeGreaterThan(await yOf('katawaku-0'));
  // Lv2 の技を選ぶと、結晶の書に「前提の技」と充足が出る（前提の灯がそろうと点灯できる）
  await page.locator('#board .cr[data-id="katawaku-4"]').focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: '前提の技' })).toBeVisible();
  await expect(page.getByRole('cell', { name: '✓ 満たしている' }).first()).toBeVisible();
  if (shots) await page.screenshot({ path: `${shots}/sphere.png` });
  await ctx.close();
});

test('スフィアシートと技術継承のパネルが開く（段階の版を公開したあと）', async ({ browser }) => {
  // スフィアシートは本人の台帳。技術継承は人数だけの集計（2026-11-18）
  const L = await as(browser, 'learner', undefined, 'sphere');
  await openBoard(L.page);
  await L.page.getByRole('navigation', { name: '機能' }).getByRole('button', { name: 'スフィアシート' }).click();
  await expect(L.page.getByRole('heading', { name: 'スフィアシート' })).toBeVisible();
  // 本部ごとの表と、あと何年この仕事を続けるかの申告欄
  await expect(L.page.getByRole('table').first()).toBeVisible();
  await expect(L.page.getByLabel(/あと何年/)).toBeVisible();
  await expect(L.page.getByText('個人の評価や順位には使いません')).toBeVisible();
  if (shots) await L.page.screenshot({ path: `${shots}/sheet.png` });
  await L.ctx.close();

  const E = await as(browser, 'exec');
  await openBoard(E.page);
  await E.page.getByRole('navigation', { name: '機能' }).getByRole('button', { name: '技術継承' }).click();
  await expect(E.page.getByRole('heading', { name: '技術継承' })).toBeVisible();
  // 区分（すでに途絶〜保有）で絞れる。個人名は出さない
  await expect(E.page.getByRole('button', { name: /すでに途絶/ })).toBeVisible();
  await expect(E.page.getByRole('table').first()).toBeVisible();
  await expect(E.page.getByText('個人は出しません')).toBeVisible();
  if (shots) await E.page.screenshot({ path: `${shots}/succession.png` });
  await E.ctx.close();
});

test('スフィア盤の結晶は、マウスで押しても選べる', async ({ browser }) => {
  // 回すためのドラッグがポインタを先に捕まえると、click が盤に移って結晶を選べない（2026-11-18 に見つけた不具合）。
  // キーボードではなく、マウスの押し下げ・押し上げで選べることを確かめる
  const { ctx, page } = await as(browser, 'learner', undefined, 'sphere');
  await openBoard(page);
  const node = page.locator('#board .cr[data-id="katawaku-0"]').first();
  await expect(node).toHaveCount(1);
  const b = (await node.boundingBox())!;
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
  await page.mouse.down();
  await page.mouse.up();
  await expect(page.locator('#panel').getByRole('heading', { name: '型枠の構成と部材名称' })).toBeVisible();
  await expect(page.locator('#board .cr.sel[data-id="katawaku-0"]').first()).toHaveCount(1);
  await ctx.close();
});

test('スフィア盤はドラッグで上下左右に回せて、視点を戻せる', async ({ browser }) => {
  // 見下ろし角（約31°）と向きを、ドラッグと矢印キーで変えられる（2026-11-18 の要望）。
  // 結晶の上から始めると選択になるため、何も描かれていない盤の余白を探して、そこから回す。
  const { ctx, page } = await as(browser, 'learner', undefined, 'sphere');
  await openBoard(page);
  const node = page.locator('#board .cr[data-id="kotei-1"]').first();
  const before = (await node.boundingBox())!;
  const free = await page.evaluate(() => {
    const svg = document.getElementById('board');
    if (!svg) return null;
    const r = svg.getBoundingClientRect();
    for (let fy = 0.2; fy <= 0.8; fy += 0.05) {
      for (let fx = 0.12; fx <= 0.6; fx += 0.04) {
        const x = r.left + r.width * fx;
        const y = r.top + r.height * fy;
        if (document.elementFromPoint(x, y)?.id === 'board') return { x, y };
      }
    }
    return null;
  });
  expect(free, 'ドラッグを始められる余白があること').not.toBeNull();
  await page.mouse.move(free!.x, free!.y);
  await page.mouse.down();
  await page.mouse.move(free!.x + 110, free!.y + 70, { steps: 10 });
  await page.mouse.up();
  const moved = async (): Promise<number> => {
    const b = (await node.boundingBox()) ?? before;
    return Math.hypot(b.x - before.x, b.y - before.y);
  };
  await expect.poll(moved).toBeGreaterThan(10);
  if (shots) await page.screenshot({ path: `${shots}/sphere-rotated.png` });
  // 回しすぎたときの戻り道
  await page.getByRole('button', { name: 'スフィアの視点を戻す' }).click();
  await expect.poll(moved).toBeLessThan(6);
  // キーボードでも回せる（盤にフォーカスして矢印キー）
  await page.locator('#board').focus();
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('ArrowUp');
  await expect.poll(moved).toBeGreaterThan(4);
  await ctx.close();
});
