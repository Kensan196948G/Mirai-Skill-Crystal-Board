/** 面（本部）の切替。盤は 1 枚のまま、選んだ本部に属する分野だけを描く（決定 2026-11-17）。 */
import type { Board, Field } from '../api';

export function filterFields(board: Board, sectionId: string | null): Field[] {
  if (!sectionId) return board.fields;
  return board.fields.filter((f) => (f.section_ids ?? []).includes(sectionId));
}

export function defaultSection(sections: { id: string }[] | undefined): string | null {
  return sections && sections.length ? (sections[0]?.id ?? null) : null;
}
