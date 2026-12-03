export type Point = [number, number];
export type Bounds = [number, number, number, number];
export type Corners = [Point,Point,Point,Point];
export type Index = 'NDVI'|'NDWI'|'NDBI'|'NBR'|'EVI';
export type Statistic = {mean: number; p10: number; p90: number; pixels: number};
export type Change = {area:number; increaseArea?:number; decreaseArea?:number; coverage:number; meanDelta:Statistic|null; threshold:number};
export type Scene = {
  id: string; key: string; date: string; platform: string; cloud: number; collection: string;
  resolution: string; bbox: Bounds; source: string; coordinates?: Corners;
  stats?: Record<Index,Statistic|null>; validPercent?: number; base?: string; landCover?: boolean;
  previous?: Scene; change?: Change; gridResolution?: number; landCoverGeojson?: boolean; semanticChanges?: Record<string,number>;
};
export type Cover = {id: number; name: string; area: number; percent: number};
export type Demo = {
  region: string; bbox: Bounds; resolution: number; attribution: string; limitation: string;
  scenes: Scene[]; areas: Record<string,Bounds>; indexDetails: Record<Index,string>;
  regionArea: number; landCover: Cover[]; landCoverSource: string; landCoverGeojson: boolean;
  change: Change;
  segmentationPerformance?: Record<string, number>;
  semanticChanges?: Record<string, number>;
  referenceCover?: Cover[]; referenceCoverSource?: string;
};
export const defaultBounds: Bounds = [88.54,21.84,88.87,22.12];
export const demoRegions: Record<string,Bounds> = {
  Sundarbans: defaultBounds, Kolkata:[88.22,22.42,88.54,22.72], Bengaluru:[77.46,12.82,77.77,13.13],
  Delhi:[76.98,28.42,77.34,28.76], Mumbai:[72.72,18.94,73.04,19.25], Asansol:[86.80,23.60,87.15,23.81],
};
export const coverColors = ['#38a9f0','#20bd70','#a4dc5d','#e8c576','#f38c67','#c39577','#46d8ce','#e6f5ff','#b7a947','#137c53','#bc86ab'];
export const dateLabel = (date: string) => new Intl.DateTimeFormat('en-GB', {day:'2-digit',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date(date));
export const number = (value: number | undefined, places = 1) => value == null ? '—' :
  new Intl.NumberFormat('en-US', {maximumFractionDigits: places, minimumFractionDigits: places}).format(value);
