import { isCollection, searchPublicCatalog, sentinelCollection } from '../../../../lib/catalog';
import { isHostedDemo } from '../../../../lib/hosting';
import type { Bounds } from '../../../../components/types';

const day=86_400_000;

function parseDate(value:unknown) {
  if (typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(value)) return undefined;
  const time=Date.parse(value);
  if (!Number.isFinite(time)||new Date(time).toISOString().slice(0,10)!==value) return undefined;
  return {date:value,time};
}

function parseBounds(value:unknown):Bounds|undefined {
  if (!Array.isArray(value)||value.length!==4||!value.every(Number.isFinite)) return undefined;
  const [w,s,e,n]=value;
  if (w< -180||e>180||s< -80||n>84||w>=e||s>=n||e-w>4||n-s>4) return undefined;
  return [w,s,e,n];
}

function failure(detail:string,status:number) {
  return Response.json({detail},{status});
}

export async function POST(request:Request) {
  if(!isHostedDemo()) return failure('Catalog route unavailable.',404);
  if(request.headers.get('sec-fetch-site')==='cross-site') return failure('Use the EcoSight catalog form.',403);
  const body=await request.json().catch(()=>null);
  const bounds=parseBounds(body?.bounds);
  const start=parseDate(body?.start);
  const end=parseDate(body?.end);
  const cloud=body?.cloud??35;
  const collection=body?.collection??sentinelCollection;
  if (!bounds||!start||!end||end.time<start.time||end.time-start.time>370*day||
    !Number.isInteger(cloud)||cloud<0||cloud>100||!isCollection(collection)) {
    return failure('Choose a supported collection, a valid region, and a date range of up to 370 days.',400);
  }
  try {
    return Response.json(await searchPublicCatalog({bounds,start:start.date,end:end.date,cloud,collection}));
  } catch {
    return failure('The imagery catalog did not respond.',502);
  }
}
