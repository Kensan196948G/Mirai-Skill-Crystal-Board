/**
 * api の呼び出し（詳細設計書 7章）。同じ入口（Cloudflare Access）の /api/v1 だけを呼ぶ。
 * - 書き込みには専用のヘッダー X-MSCB-Request: 1 を付ける（詳細設計書 5.4）
 * - 申請と認定には一度きりの鍵（Idempotency-Key）を付ける
 * - 誤りは {code, message}。画面は code で言葉を選ぶ（詳細仕様書 15章）
 */

export const OFFLINE = 'つながりません。電波のよいところで、もう一度お試しください。入力した内容は残っています。';

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

type Fetch = typeof fetch;
let fetcher: Fetch = (...a) => fetch(...a);
export function setFetch(f: Fetch): void {
  fetcher = f;
}

export function newKey(): string {
  const c = globalThis.crypto;
  return c && 'randomUUID' in c ? c.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export async function call<T>(method: string, path: string, body?: unknown, opts: { idem?: boolean | string } = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (method !== 'GET') {
    headers['X-MSCB-Request'] = '1';
    headers['Content-Type'] = 'application/json';
  }
  // 鍵は操作ごとに1つ。押し直し（再送）でも同じ鍵を送り、二重の申請・認定を防ぐ
  if (opts.idem) headers['Idempotency-Key'] = typeof opts.idem === 'string' ? opts.idem : newKey();
  let res: Response;
  try {
    res = await fetcher(`/api/v1${path}`, {
      method,
      headers,
      credentials: 'same-origin',
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'offline', OFFLINE);
  }
  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!res.ok) {
    const d = (data ?? {}) as { code?: string; message?: string };
    throw new ApiError(res.status, d.code ?? 'error', d.message ?? 'うまくいきませんでした。時間をおいて、もう一度お試しください。');
  }
  return data as T;
}

export const get = <T>(p: string): Promise<T> => call<T>('GET', p);
export const post = <T>(p: string, b: unknown = {}, idem: boolean | string = false): Promise<T> => call<T>('POST', p, b, { idem });
export const put = <T>(p: string, b: unknown): Promise<T> => call<T>('PUT', p, b);
export const del = <T>(p: string): Promise<T> => call<T>('DELETE', p);

// ===== 型（api の応答） =====
export interface Me {
  id: string; display_name: string; dept: string | null; section_id: string | null; roles: string[]; consent_required: boolean; consent_version: number;
  settings: { sound: boolean; reduce_motion: boolean; use_focus: boolean };
  profile?: { major: string | null; sites: number | null; years: number | null; horizon_years?: number | null } | null;
}
export interface Crystal { id: string; name: string; learn: string; deep: boolean; origin: string; state: 'normal' | 'fading' | 'dormant'; sort: number; stage: number | null; requires: string[]; light: number | null; pending: boolean; section_ids?: string[] }
export interface Section { id: string; name: string; color: string; sort: number }
export interface Field { id: string; area_id: string; name: string; sort: number; section_ids: string[]; primary_section_id: string | null; crystals: Crystal[] }
export interface Area { id: string; name: string; alias: string; color: string; center_deg: number }
export interface Board { version: { no: number; status: string; note: string; published_at: string | null }; areas: Area[]; sections: Section[]; fields: Field[] }
export interface BattleItem { id: string; version: number; foe_name: string; art: string; intro: string; crystal_id: string; crystal_name: string; light: number; status: 'open' | 'won' | 'pending' | 'done' | 'locked'; locked_by: { crystal_id: string; name: string; need: number } | null }
export interface CertReq { id: string; learner_name: string; crystal_id: string; crystal_name: string; light: number; light_name: string; kind: string; evidence: Record<string, unknown>; status: string; sheet: Sheet | null; return_reason: string | null; created_at: string; stale: boolean }
export interface Sheet { summary: string; checks: { criterion: string; met: boolean; basis: string }[]; recommendation: string; reason: string; method: string; note?: string }
export interface WishResult { read: boolean; message?: string; title?: string; parts: { field_id: string; field_name: string; target_light?: number; reason?: string; locked: boolean; note: string; todo: { id: string; name: string; light: number }[] }[]; seq: string[]; method: string; notice: string }

// ===== スフィアシート（自分の技の台帳。GET /me/sphere） =====

/** 前提の技と、その灯の充足（足りないときは、どの灯がいくつ要るかを言葉にする） */
export interface SphereRequire { id: string; name: string; stage: number | null; need: number | null; have: number; met: boolean }
/** 灯の履歴。認めた人と日付だけを持つ（書き換えはできない） */
export interface SphereHistory { light: number; kind: string; certified_at: string; certified_by: string }
/** 次に取る灯 */
export interface SphereNext { light: number; kind: string; light_name: string }
export interface SphereCrystal {
  id: string; name: string; field_id: string; field_name: string;
  stage: number | null; light: number; locked: boolean;
  requires: SphereRequire[]; pending: boolean; next: SphereNext | null;
  history: SphereHistory[]; only_me: boolean; years_to_extinction: number | null; inherit_note: string;
}
export interface SphereSection { id: string; name: string; color: string; crystals: SphereCrystal[] }
export interface SpherePerson { display_name: string; section_id: string | null; horizon_years: number | null }
export interface SphereSummary { crystals: number; lights: number; solo: number; sections: number }
/** 次に取る候補（順番は付けない。比べるための並びではない） */
export interface SphereNextStep { crystal_id: string; name: string; light: number; kind: string; light_name: string; field_name: string; section_id: string }
export interface SphereSheet {
  person: SpherePerson; summary: SphereSummary; sections: SphereSection[];
  next_steps: SphereNextStep[]; notice: string;
}

// ===== 技術の継承（人数だけ。GET /map/succession） =====

export type SuccessionLabels = { none: string; solo: string; no_teacher: string; soon: string; ok: string };
export type SuccessionSummary = { none: number; solo: number; no_teacher: number; soon: number; ok: number; within_5y: number };
export interface SuccessionItem {
  crystal_id: string; name: string; field_name: string; section_ids: string[];
  holders: number; doers: number; teachers: number; successors: number; with_horizon: number;
  years_to_extinction: number | null; years_note: string; risk: string;
}
export interface SuccessionData {
  available: boolean; includes_dummy: boolean; notice: string;
  labels: SuccessionLabels; summary: SuccessionSummary; items: SuccessionItem[];
}
