/** 画面の規則のうち、DOM に依存しないもの（単体で試験する）。 */

export const LIGHTS = ['知識', '実践経験', '技能', '指導能力'];

// 称号の区切り（詳細仕様書 SP-LT-03。サンプルの値・仮）
const TITLES: [number, string][] = [[200, '名匠'], [120, '熟練の技師'], [60, '一人前の技師'], [0, '見習い技師']];
export const titleOf = (n: number): string => (TITLES.find(([t]) => n >= t) ?? TITLES[3]!)[1];

// 視点と役割（WebUI機能詳細設計書 4章）。役割で使える視点だけを出す（DF-01）
export type View = 'young' | 'vet' | 'exec';
export const VIEW_ROLES: Record<View, string[]> = { young: ['learner'], vet: ['supervisor', 'expert'], exec: ['exec'] };
export const viewsFor = (roles: string[]): View[] =>
  (Object.keys(VIEW_ROLES) as View[]).filter((v) => VIEW_ROLES[v].some((r) => roles.includes(r)));
