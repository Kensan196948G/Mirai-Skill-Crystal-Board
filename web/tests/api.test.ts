import { afterEach, describe, expect, it } from 'vitest';
import { ApiError, OFFLINE, call, setFetch } from '../src/api';

type Seen = { url: string; init: RequestInit };
function fake(status: number, body: unknown, seen: Seen[]): typeof fetch {
  return (async (url: string, init: RequestInit) => {
    seen.push({ url, init });
    return new Response(JSON.stringify(body), { status });
  }) as unknown as typeof fetch;
}
afterEach(() => setFetch((...a) => fetch(...a)));

describe('api.call', () => {
  it('書き込みには X-MSCB-Request と、申請・認定には Idempotency-Key を付ける', async () => {
    const seen: Seen[] = [];
    setFetch(fake(200, { ok: true }, seen));
    await call('POST', '/cert-requests', { a: 1 }, { idem: true });
    const h = seen[0]!.init.headers as Record<string, string>;
    expect(seen[0]!.url).toBe('/api/v1/cert-requests');
    expect(h['X-MSCB-Request']).toBe('1');
    expect(h['Idempotency-Key']).toMatch(/.{8,}/);
    expect(seen[0]!.init.credentials).toBe('same-origin');
  });
  it('読み取りには書き込みのヘッダーを付けない', async () => {
    const seen: Seen[] = [];
    setFetch(fake(200, {}, seen));
    await call('GET', '/me');
    expect((seen[0]!.init.headers as Record<string, string>)['X-MSCB-Request']).toBeUndefined();
  });
  it('誤りは code と message をそのまま渡す', async () => {
    setFetch(fake(403, { code: 'not_registered', message: '利用の登録がありません。管理者にお知らせください。' }, []));
    await expect(call('GET', '/me')).rejects.toMatchObject({ status: 403, code: 'not_registered' });
  });
  it('つながらないときは、入力が残っていることを伝える', async () => {
    setFetch((async () => { throw new TypeError('network'); }) as unknown as typeof fetch);
    const e = await call('GET', '/board').catch((x: unknown) => x);
    expect(e).toBeInstanceOf(ApiError);
    expect((e as ApiError).message).toBe(OFFLINE);
  });
});
