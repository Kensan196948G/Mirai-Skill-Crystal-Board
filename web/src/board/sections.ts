/** 面（本部）の切替。盤は 1 枚のまま、選んだ本部に属する分野だけを描く（決定 2026-11-17）。 */
import type { Area, Board, Field } from '../api';

export function filterFields(board: Board, sectionId: string | null): Field[] {
  if (!sectionId) return board.fields;
  return board.fields.filter((f) => (f.section_ids ?? []).includes(sectionId));
}

export function defaultSection(board: Board): string | null {
  const sections = board.sections ?? [];
  // 技（分野）がある本部を先に選ぶ。無ければ先頭（タブは出るが盤は空）
  const withFields = sections.find((s) => board.fields.some((f) => (f.section_ids ?? []).includes(s.id)));
  return withFields?.id ?? sections[0]?.id ?? null;
}

/** 選んだ本部の分野がある領域だけを返す（本部タブごとに領域を切り替える。提案 §3）。 */
export function areasForSection(board: Board, sectionId: string | null): Area[] {
  if (!sectionId) return board.areas;
  const used = new Set(board.fields.filter((f) => (f.section_ids ?? []).includes(sectionId)).map((f) => f.area_id));
  return board.areas.filter((a) => used.has(a.id));
}
