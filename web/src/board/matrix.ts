/** 見取り図の集計セル。少人数のセルは人数を出さず、— で示す（FR-MP-03）。 */

export interface MatrixCell {
  people: number | null;
  suppressed?: boolean;
}

export function cellText(cell: MatrixCell | undefined): string {
  return cell?.people == null ? '—' : `${cell.people}名`;
}

export function cellAria(section: string, stage: string, cell: MatrixCell | undefined): string {
  if (cell?.people == null) return `${section}、${stage}は、少人数のため非表示`;
  return `${section}、${stage}、${cell.people}名`;
}
