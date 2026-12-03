import { ArrowDownRight, ArrowUpRight, CloudSun, Leaf, ScanLine } from 'lucide-react';
import { coverColors, dateLabel, number } from './types';
import type { Change, Cover, Index, Scene } from './types';

export function Greenness({change, scene, index, onShowChange}:{
  change?:Change; scene?:Scene; index:Index; onShowChange:()=>void;
}) {
  const hasSplit=change?.increaseArea!=null && change.decreaseArea!=null;
  const increase=hasSplit && change.area ? change.increaseArea! / change.area * 100 : 0;
  const reading=scene?.stats?.[index];

  return <section className="panel greenness">
    <div className="insight-head">
      <div><h2>Greenness change</h2><p>{change?'Earlier vs. later imagery':'Compare two acquisitions to measure change.'}</p></div>
      {change&&<button className="icon-button" title="Show change layer" aria-label="Show change layer" onClick={onShowChange}><ScanLine size={17}/></button>}
    </div>
    {hasSplit ? <>
      {change.area>0&&<div className="direction-bar" aria-hidden="true">
        <i style={{width:increase+'%'}}/><i style={{width:(100-increase)+'%'}}/>
      </div>}
      <dl className="direction-list">
        <div><dt><ArrowUpRight size={17}/>Greenness increased</dt><dd>{number(change.increaseArea)} <small>km²</small></dd></div>
        <div><dt><ArrowDownRight size={17}/>Greenness decreased</dt><dd>{number(change.decreaseArea)} <small>km²</small></dd></div>
      </dl>
      <p className="threshold">Counts clear pixels with an NDVI change of at least {change.threshold}.</p>
    </> : change ? <p className="threshold">{number(change.area)} km² above the change threshold. Run this comparison again to get the split.</p> : null}
    {scene&&<div className="observation-readings" aria-label={'Readings for '+dateLabel(scene.date)}>
      <div><Leaf size={15}/><span>Mean {index}</span><b>{number(reading?.mean,3)}</b></div>
      <div><CloudSun size={15}/><span>Clear pixels</span><b>{scene.validPercent==null?'—':number(scene.validPercent)+'%'}</b></div>
    </div>}
  </section>;
}

export function LandCover({cover,source}:{cover:Cover[];source?:string}) {
  const featured=cover.slice(0,4);
  const remainder=Math.max(0, 100-featured.reduce((sum,item)=>sum+item.percent,0));
  const slices=featured.map(item=>({...item,color:coverColors[item.id]}));
  if (remainder>=.05) slices.push({id:-1,name:'Other',percent:remainder,area:0,color:'var(--chart-rest)'});
  let offset=0;
  const stops=slices.map(({percent,color})=>{
    const start=offset;
    offset+=percent;
    return color+' '+start+'% '+offset+'%';
  });
  return <section className="panel coverage-panel">
    <div className="insight-head"><div><h2>Land cover</h2><p>{source??'Selected area'}</p></div></div>
    {featured.length>0 ? <div className="cover-visual">
      <div className="cover-donut" aria-hidden="true" style={{background:'conic-gradient('+stops.join(',')+')'}}>
        <span>{number(featured[0].percent,0)}<small>%</small></span>
      </div>
      <ul className="cover-list" aria-label="Land cover proportions">
        {slices.map(item=><li key={item.id}><i style={{background:item.color}}/><span>{item.name}</span><b>{number(item.percent)}%</b></li>)}
      </ul>
    </div> : <p className="empty">Select and process a scene to calculate coverage.</p>}
  </section>;
}
