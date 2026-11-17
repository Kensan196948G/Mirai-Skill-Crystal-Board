/** 前提の辺（面と深度）。常時は淡く、選んだ結晶の前後 1 段だけ濃くする（決定 2026-11-17）。 */
import type { Board } from '../api';

export interface Edge {
  from: string;
  to: string;
}

export function prerequisiteEdges(board: Board): Edge[] {
  const edges: Edge[] = [];
  for (const f of board.fields) {
    for (const c of f.crystals) {
      for (const r of c.requires ?? []) edges.push({ from: r, to: c.id });
    }
  }
  return edges;
}

export function isNear(edge: Edge, selected: string | null): boolean {
  return selected !== null && (edge.from === selected || edge.to === selected);
}
