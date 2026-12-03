import type { Bounds } from '../components/types';

export const sentinelCollection = 'sentinel-2-c1-l2a';
export const landsatCollection = 'landsat-c2-l2';

const catalogs = {
  [sentinelCollection]: 'https://earth-search.aws.element84.com/v1',
  [landsatCollection]: 'https://planetarycomputer.microsoft.com/api/stac/v1',
};
type Collection = keyof typeof catalogs;

export function isCollection(value: unknown): value is Collection {
  return value === sentinelCollection || value === landsatCollection;
}

export function sceneMetadataUrl(collection: string, id: string) {
  if (!isCollection(collection) || !/^[A-Za-z0-9_-]{1,180}$/.test(id)) return undefined;
  return catalogs[collection]+'/collections/'+collection+'/items/'+id;
}

type Query = {bounds: Bounds; start: string; end: string; cloud: number; collection: Collection};
type Feature = {
  id: string;
  bbox: Bounds;
  properties: {datetime?: string; platform?: string; 'eo:cloud_cover'?: number};
};

export async function searchPublicCatalog(query: Query) {
  const {bounds,start,end,cloud,collection}=query;
  const url=new URL(catalogs[collection]+'/search');
  url.search=new URLSearchParams({
    collections:collection,bbox:bounds.join(','),datetime:start+'T00:00:00Z/'+end+'T23:59:59Z',limit:'100',
  }).toString();
  const response=await fetch(url,{cache:'no-store',signal:AbortSignal.timeout(20_000),redirect:'error'});
  if (!response.ok) throw new Error('Catalog returned '+response.status);
  const {features}=await response.json() as {features:Feature[]};
  const sentinel=collection===sentinelCollection;
  return features.flatMap(({id,bbox,properties})=>{
    const {datetime,platform,'eo:cloud_cover':cover}=properties;
    if (!datetime || !platform || cover==null || cover>cloud ||
      (!sentinel && !['landsat-8','landsat-9'].includes(platform))) return [];
    return [{id,collection,date:datetime.slice(0,10),cloud:cover,platform,bbox:bbox.slice(0,4),
      resolution:sentinel?'10 m native RGB · 20 m SWIR':'30 m native optical',
      source:sentinel?'Copernicus Sentinel-2 / Element 84':'USGS Landsat / Microsoft Planetary Computer'}];
  }).sort((a,b)=>a.cloud-b.cloud||a.id.localeCompare(b.id)).slice(0,20);
}
