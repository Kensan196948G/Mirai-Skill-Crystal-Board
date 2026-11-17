/** 盤を収める矩形（画面座標）。狭い画面では書（パネル）の上端までにして、盤がパネルの下に潜らないようにする。 */

export interface Frame {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface FrameInput {
  width: number;
  height: number;
  /** HUD の下端（盤の上端） */
  top: number;
  panelOpen: boolean;
  /** 書（パネル）の上端。開いていないときは null */
  panelTop: number | null;
}

export const PANEL_W = 430;

export function viewRectFor(v: FrameInput): Frame {
  if (v.width <= 900) {
    // 書は画面の下に重なる。盤の領域は書の上端で止める（ドックの分は、書がないときだけ空ける）
    const bottom = v.panelOpen && v.panelTop != null ? v.panelTop : v.height - 70;
    return { x: 0, y: v.top, w: v.width, h: Math.max(80, bottom - v.top) };
  }
  // 広い画面では書は右側。盤の領域は書の幅を除く
  return { x: 0, y: v.top, w: v.width - (v.panelOpen ? PANEL_W : 0), h: Math.max(160, v.height - v.top - 80) };
}
