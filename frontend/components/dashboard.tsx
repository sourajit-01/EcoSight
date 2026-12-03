'use client';

import dynamic from 'next/dynamic';
import { useEffect, useMemo, useRef, useState } from 'react';
import { QueryClient, QueryClientProvider, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity, BarChart3, Building2, CalendarDays, ChevronDown, ChevronRight,
  CircleHelp, Database, Download, Droplets, Earth, FileChartColumn, FlaskConical, GitCompareArrows,
  Grid2X2, Layers3, MapPin, Menu, Moon, Satellite, Search,
  Settings, Sprout, Sun, Trees, X,
} from 'lucide-react';
import {dateLabel,defaultBounds,demoRegions,number} from './types';
import type {Bounds,Cover,Demo,Index,Point,Scene} from './types';
import { Greenness, LandCover } from './insights';
import { useEcoSightTheme } from './theme';
import { sceneMetadataUrl } from '../lib/catalog';

const SatelliteMap=dynamic(()=>import('./map'),{ssr:false,loading:()=> <div className="map-shell map-loading">Loading map…</div>});
const Chart=dynamic(()=>import('./series').then(module=>module.Series),{ssr:false});
const nav=[
  {title:'WORKSPACE',items:[['Overview',Grid2X2],['Satellite explorer',Satellite],['Change detection',GitCompareArrows],['Spectral indices',Activity],['Land cover',Layers3]]},
  {title:'MONITORING',items:[['Forest monitoring',Trees],['Urban growth',Building2],['Water & floods',Droplets],['Agriculture',Sprout]]},
  {title:'RESOURCES',items:[['Reports',FileChartColumn],['Model evaluation',BarChart3],['Experiments',FlaskConical],['Datasets',Database]]},
] as const;
const details:Record<string,{title:string;description:string;overlay:string;index:Index}> = {
  Overview:{title:'Environmental overview',description:'Monitor land cover, vegetation, and environmental change from satellite observations.',overlay:'True color',index:'NDVI'},
  'Satellite explorer':{title:'Satellite imagery explorer',description:'Search optical acquisitions by date, region, collection, and cloud cover.',overlay:'True color',index:'NDVI'},
  'Change detection':{title:'Change detection',description:'Compare aligned acquisitions and inspect thresholded vegetation-index differences.',overlay:'Change',index:'NDVI'},
  'Spectral indices':{title:'Spectral index explorer',description:'Inspect vegetation, water, built-up, and burn-sensitive signals from surface reflectance.',overlay:'NDVI',index:'NDVI'},
  'Land cover':{title:'Land cover analysis',description:'Explore mapped land classes, pixel confidence, and area estimates.',overlay:'Land cover',index:'NDVI'},
  'Forest monitoring':{title:'Forest monitoring',description:'Compare vegetation signals and mapped forest cover. Field validation is needed to confirm forest loss.',overlay:'NDVI',index:'NDVI'},
  'Urban growth':{title:'Urban growth analysis',description:'Inspect built-up signals and land-cover context for Indian cities and custom regions.',overlay:'NDBI',index:'NDBI'},
  'Water & floods':{title:'Water & flood analysis',description:'Experimental optical water screening for decision support. This service provides no official emergency alerts.',overlay:'NDWI',index:'NDWI'},
  Agriculture:{title:'Agricultural monitoring',description:'Inspect field-level greenness and compare acquisitions for potential vegetation anomalies.',overlay:'EVI',index:'EVI'},
};
const indices:Index[]=['NDVI','NDWI','NDBI','NBR','EVI'];
const indexNames:Record<Index,string>={NDVI:'Vegetation greenness',NDWI:'Surface water',NDBI:'Built-up index',NBR:'Burn ratio',EVI:'Enhanced vegetation index'};
type Job={id:string;state:string;message?:string;result?:Scene & {cover?:Cover[];regionBounds?:Bounds;regionPoints?:Point[]}};
type Account={email:string};
type Metrics={model:string;dataset:string;accuracy:number;macroF1:number;counts:Record<string,number>;
  labels:string[];classification:Record<string,{precision:number;recall:number;'f1-score':number;support:number}>;confusion:number[][]};

async function api<T>(url:string, options?:RequestInit):Promise<T> {
  const response=await fetch(url,options);
  if (!response.ok) {
    const body=await response.json().catch(()=>null);
    throw new Error(typeof body?.detail==='string' ? body.detail : 'The requested service is unavailable.');
  }
  return response.json() as Promise<T>;
}
const post=(value:unknown):RequestInit=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});

function Workbench({hostedDemo}:{hostedDemo:boolean}) {
  const queryClient=useQueryClient();
  const [screen,setScreen]=useState('Overview');
  const {light,toggleTheme}=useEcoSightTheme();
  const [mobile,setMobile]=useState(false);
  const [region,setRegion]=useState('Sundarbans');
  const [bounds,setBounds]=useState<Bounds>(defaultBounds);
  const [points,setPoints]=useState<Point[]>([]);
  const [overlay,setOverlay]=useState('True color');
  const [index,setIndex]=useState<Index>('NDVI');
  const [opacity,setOpacity]=useState(.82);
  const [activeScene,setActiveScene]=useState(1);
  const [compare,setCompare]=useState(false);
  const [split,setSplit]=useState(50);
  const [modal,setModal]=useState<'search'|'export'|'account'|'about'|null>(null);
  const [account,setAccount]=useState<Account|null>(null);
  const [register,setRegister]=useState(false);
  const [email,setEmail]=useState('');
  const [password,setPassword]=useState('');
  const [jobs,setJobs]=useState<string[]>([]);
  const [source,setSource]=useState('sentinel-2-c1-l2a');
  const [start,setStart]=useState('2025-12-01');
  const [end,setEnd]=useState('2026-02-28');
  const [cloud,setCloud]=useState(25);
  const [resolution,setResolution]=useState(35);
  const [compareId,setCompareId]=useState('');
  const [live,setLive]=useState<Job['result']>();
  const [resumeSearch,setResumeSearch]=useState(false);
  const mapPanel=useRef<HTMLElement>(null);

  useEffect(()=>{
    if(!hostedDemo) api<Account>('/api/account').then(setAccount).catch(()=>{});
  },[hostedDemo]);
  useEffect(()=>{
    const key=(event:KeyboardEvent)=>{if (event.key==='Escape') setModal(null);};
    window.addEventListener('keydown',key);
    return ()=>window.removeEventListener('keydown',key);
  },[]);

  const data=useQuery({queryKey:['demo'],queryFn:()=>api<Demo>('/demo/manifest.json'),retry:0,staleTime:Infinity});
  const demo=data.data;
  const metrics=useQuery({queryKey:['classification'],queryFn:()=>api<Metrics>('/demo/eurosat-metrics.json'),
    enabled:['Model evaluation','Experiments','Datasets'].includes(screen),retry:0,staleTime:Infinity});
  const segMetrics=useQuery({queryKey:['segmentation'],queryFn:()=>api<Record<string,number>>('/demo/segmentation-metrics.json'),
    enabled:['Model evaluation','Experiments'].includes(screen)||overlay==='U-Net estimates'||overlay==='Confidence'||overlay==='Land cover',retry:0,staleTime:Infinity});
  const resnet=useQuery({queryKey:['resnet'],queryFn:()=>api<Metrics>('/demo/resnet18-metrics.json'),
    enabled:['Model evaluation','Experiments'].includes(screen),retry:0,staleTime:Infinity});
  const search=useMutation({mutationFn:()=>api<Scene[]>('/api/catalog/search',post({bounds,start,end,cloud,collection:source})),
    onMutate:()=>setCompareId('')});
  const startJob=useMutation({mutationFn:(scene:Scene)=>api<Job>('/api/jobs',post({bounds,points:points.length>=3?points:[],
    resolution,collection:scene.collection,id:scene.id,compare_id:compareId||null})),onSuccess:job=>{setJobs(list=>[job.id,...list]);setModal(null);}});
  const currentJob=useQuery({queryKey:['job',jobs[0]],queryFn:()=>api<Job>('/api/jobs/'+jobs[0]),
    enabled:jobs.length>0,refetchInterval:query=>['done','failed'].includes(query.state.data?.state??'')?false:1800});
  useEffect(()=>{
    if (currentJob.data?.state==='done' && currentJob.data.result) {
      const paired=Boolean(currentJob.data.result.previous);
      setLive(currentJob.data.result);setOverlay('True color');setCompare(paired);setSplit(50);setActiveScene(paired?1:0);
    }
  },[currentJob.data]);
  const saved=useQuery({queryKey:['saved',account?.email],queryFn:()=>api<Job[]>('/api/jobs'),enabled:Boolean(account&&screen==='Reports')});
  const removeJob=useMutation({mutationFn:(id:string)=>api('/api/jobs/'+id,{method:'DELETE'}),
    onSuccess:()=>queryClient.invalidateQueries({queryKey:['saved']})});
  const auth=useMutation({mutationFn:()=>api<Account>('/api/'+(register?'register':'login'),post({email,password})),
    onSuccess:user=>{setAccount(user);setPassword('');setModal(resumeSearch?'search':null);setResumeSearch(false);}});

  const isDemo=region==='Sundarbans'&&!live;
  const scenes=useMemo(()=>live?live.previous?[live.previous,live]:[live]:isDemo?demo?.scenes??[]:[],[live,isDemo,demo]);
  const scene=scenes[compare?scenes.length-1:Math.min(activeScene,scenes.length-1)];
  const change=live?.change??(isDemo?demo?.change:undefined);
  const semantic=live?.semanticChanges??(isDemo?demo?.semanticChanges:undefined);
  const showReference=isDemo&&demo?.referenceCover&&overlay!=='U-Net estimates'&&overlay!=='Confidence';
  const coverSource=live?.landCover?'Experimental EcoSight U-Net':isDemo?(showReference?demo?.referenceCoverSource:demo?.landCoverSource):undefined;
  const cover=(live?.cover??(isDemo?(showReference?demo?.referenceCover:demo?.landCover):undefined)??[])
    .filter(item=>item.percent>.04).sort((a,b)=>b.percent-a.percent);
  const active=details[screen];
  const selectedIndex=scene?.stats?.[index];
  const useWorkspace=Boolean(active);
  const demoOverview=screen==='Overview'&&isDemo;
  const canCompare=scenes.length>1;
  const firstDate=scenes[0]?.date;
  const lastDate=scenes.at(-1)?.date;
  const demoCompare=canCompare&&firstDate&&lastDate?'Compare '+firstDate.slice(0,4)+' and '+lastDate.slice(0,4):'Compare acquisitions';
  const firstMean=scenes[0]?.stats?.[index]?.mean;
  const lastMean=scenes.at(-1)?.stats?.[index]?.mean;
  const meanDifference=canCompare&&firstMean!=null&&lastMean!=null?lastMean-firstMean:undefined;

  function go(page:string) {
    setScreen(page);setMobile(false);setCompare(false);
    if (details[page]) {
      const next=details[page];
      const transition:Record<string,[string,string]>={'Forest monitoring':['forest-loss','Potential forest loss'],
        'Urban growth':['urban-gain','Potential urban gain'],'Water & floods':['water-gain','Potential water gain'],
        Agriculture:['crop-conversion','Possible crop conversion']};
      const selected=transition[page];
      setOverlay(selected&&semantic&&selected[0] in semantic?selected[1]:next.overlay==='Change'&&!change?'True color':next.overlay);
      setIndex(next.index);
    }
  }
  function chooseRegion(name:string) {
    setRegion(name);setPoints([]);setLive(undefined);setJobs([]);setCompare(false);setOverlay('True color');
    setActiveScene(1);search.reset();
    setBounds((demo?.areas??demoRegions)[name]??defaultBounds);
  }
  function finishRegion(corners:Point[]) {
    if (corners.length<3) return;
    const xs=corners.map(pt=>pt[0]),ys=corners.map(pt=>pt[1]);
    setBounds([Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)]);
    setRegion('Custom region');setPoints(corners);setLive(undefined);setJobs([]);setCompare(false);setOverlay('True color');
    search.reset();
  }
  function selectOverlay(value:string) {
    setOverlay(value);setCompare(false);
    if(indices.includes(value as Index)) setIndex(value as Index);
  }
  function showMap() {
    mapPanel.current?.scrollIntoView({block:'nearest'});
  }
  function toggleComparison() {
    if(!canCompare) return;
    setOverlay('True color');setCompare(!compare);
    if(!compare) {setSplit(50);showMap();}
  }
  function openAccount(fromSearch=false) {
    setResumeSearch(fromSearch);setModal('account');
  }
  function report() {
    const payload={region,bounds,scene,index,statistic:selectedIndex,landCover:cover,landCoverSource:coverSource,change,semanticChanges:semantic};
    const url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:'application/json'}));
    const anchor=document.createElement('a');anchor.href=url;anchor.download='ecosight-report.json';anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }

  const exportOptions=[
    ...(scene?[{name:'Spectral indices',format:'GeoTIFF',url:(scene.base??'/demo')+'/'+scene.key+'-indices.tif'}]:[]),
    ...(change?[{name:'NDVI difference',format:'GeoTIFF',url:(live?.base??'/demo')+'/ndvi-delta.tif'}]:[]),
    ...(isDemo&&demo?[{name:demo.referenceCoverSource?'U-Net land-cover mask':'Land-cover reference',format:'GeoTIFF',url:'/demo/land-cover.tif'}]:[]),
    ...(isDemo&&demo?.referenceCoverSource?[{name:'ESA WorldCover reference',format:'GeoTIFF',url:'/demo/worldcover.tif'}]:[]),
    ...(isDemo&&demo?.landCoverGeojson?[{name:'Land-cover mask polygons',format:'GeoJSON',url:'/demo/land-cover.geojson'}]:[]),
    ...(live?.landCover?[{name:'Segmentation mask',format:'GeoTIFF',url:live.base+'/land-cover.tif'},
      {name:'Maximum softmax',format:'GeoTIFF',url:live.base+'/confidence.tif'}]:[]),
    ...(live?.landCoverGeojson?[{name:'Land cover polygons',format:'GeoJSON',url:live.base+'/land-cover.geojson'}]:[]),
  ];

  return <div className={'app '+(light?'light':'')}>
    <a href="#workspace" className="skip">Skip to workspace</a>
    {mobile&&<button type="button" className="nav-backdrop" onClick={()=>setMobile(false)} aria-label="Close navigation"/>}
    <aside id="workspace-navigation" className={'sidebar '+(mobile?'show':'')}>
      <button className="brand" onClick={()=>go('Overview')}><span className="brand-icon"><Earth size={21} strokeWidth={1.7}/></span>
        <span><strong>Eco<span>Sight</span></strong><small>Earth observation</small></span></button>
      <nav aria-label="EcoSight workspace">
        {nav.map(group=><div className="nav-group" key={group.title}><div className="nav-title">{group.title}</div>
          {group.items.map(([label,Icon])=><button key={label} className={screen===label?'active':''} onClick={()=>go(label)}
            aria-current={screen===label?'page':undefined}><Icon size={17}/><span>{label}</span></button>)}</div>)}
      </nav>
      <div className="sidebar-bottom">
        <button onClick={()=>go('Settings')} className={screen==='Settings'?'active':''}><Settings size={17}/>Settings</button>
        <button onClick={()=>setModal('about')}><CircleHelp size={17}/>About EcoSight</button>
        {!hostedDemo&&<button className="account" onClick={()=>openAccount()}><span className="avatar">{account?account.email.slice(0,2).toUpperCase():'ES'}</span>
          <span><b>{account?account.email:'Guest workspace'}</b><small>{account?'Signed in':'Sign in to analyze scenes'}</small></span><ChevronDown size={14}/></button>}
      </div>
    </aside>
    <main id="workspace">
      <div className="topbar">
        <div className="crumb"><button className="icon-button mobile-nav" aria-label="Toggle navigation" aria-controls="workspace-navigation" aria-expanded={mobile} onClick={()=>setMobile(!mobile)}><Menu size={19}/></button>
          <span>Workspace</span><ChevronRight size={13} aria-hidden="true"/><b>{screen}</b></div>
        <div className="top-actions">
          {hostedDemo&&<span className="hosted-badge">Public demo</span>}
          <button className="button secondary export-button" onClick={()=>setModal('export')}><Download size={16}/> Export</button>
          <button className="icon-button" title={light?'Use dark theme':'Use light theme'} aria-label={light?'Use dark theme':'Use light theme'} onClick={toggleTheme}>{light?<Moon size={17}/>:<Sun size={17}/>}</button>
          <button className="icon-button" title="About and data sources" aria-label="About and data sources" onClick={()=>setModal('about')}><CircleHelp size={18}/></button>
        </div>
      </div>
      <div className="content">
        <header className={'heading '+(demoOverview?'demo-heading':'')}>
          <div>{demoOverview&&<div className="eyebrow"><MapPin size={15}/> West Bengal, India</div>}
            <h1>{demoOverview?'Sundarbans':active?.title??screen}</h1><p>{demoOverview?'Compare how the delta looked in two Sentinel-2 observations.':active?.description??({
              Reports:'Export the current region, observations, and analysis products.',
              'Model evaluation':'Inspect measured performance on spatially held-out data.',
              Experiments:'Review recorded training and evaluation runs.',
              Datasets:'Inspect provenance, resolution, and licensing.',
              Settings:'Manage appearance and access to the workspace.',
            } as Record<string,string>)[screen]}</p></div>
          {useWorkspace&&<div className="page-actions">
            <button className={'button '+(demoOverview?'secondary':'primary')} onClick={()=>setModal('search')}><Search size={17}/> Find imagery</button>
            {demoOverview&&<button className={'button primary '+(compare?'pressed':'')} aria-pressed={compare} disabled={!canCompare}
              onClick={toggleComparison}><GitCompareArrows size={17}/>{compare?'Exit comparison':demoCompare}</button>}
          </div>}
        </header>
        {useWorkspace ? <>
          <nav className="analysis-flow" aria-label="Analysis steps">
            <button onClick={()=>{showMap();document.getElementById('map-region-picker')?.focus({preventScroll:true});}}>
              <span className="flow-icon area"><MapPin size={17}/></span><span><b>Choose an area</b><small>{region}</small></span>
            </button>
            <button onClick={()=>setModal('search')}>
              <span className="flow-icon dates"><CalendarDays size={17}/></span><span><b>Pick acquisition dates</b>
                <small>{demoOverview&&firstDate&&lastDate?dateLabel(firstDate)+' · '+dateLabel(lastDate):'Search the imagery catalog'}</small></span>
            </button>
            <button onClick={canCompare?toggleComparison:()=>setModal('search')}>
              <span className="flow-icon review"><GitCompareArrows size={17}/></span><span><b>Compare images</b>
                <small>{compare?'Drag the divider on the map':canCompare?'Open the before-and-after view':'Choose two acquisitions to begin'}</small></span>
            </button>
          </nav>
          {currentJob.data && currentJob.data.state!=='done' && <div className="notice" role="status">{currentJob.data.state==='failed'?currentJob.data.message:'Processing reflectance and imagery for the selected scene…'}</div>}
          <div className="work-grid">
            <section className="panel mapping" ref={mapPanel} aria-label="Satellite imagery">
              <div className="panel-head map-head"><span className="feature-icon"><Satellite size={17}/></span>
                <div><h2>Satellite imagery</h2><p>{scene?.source??'Satellite basemap'}</p></div>
                {compare?<button className="button secondary map-exit" onClick={toggleComparison}><X size={15}/> Close comparison</button>:
                  <span className="map-header-note">{isDemo&&demo?'Demo area':scene?dateLabel(scene.date):'Select an area'}</span>}
              </div>
              <div className="map-frame">
                <SatelliteMap scene={scene} demo={demo} observations={scenes} bounds={bounds} region={region} points={points}
                  onPolygon={finishRegion} overlay={overlay} onOverlay={selectOverlay}
                  opacity={opacity} onOpacity={setOpacity} compare={compare} split={split} onSplit={setSplit} onRegion={chooseRegion}
                  modelScore={segMetrics.data?.mean_iou}/>
                <div className="layer-bar"><span><Layers3 size={15}/> Display</span>
                  <button aria-pressed={overlay==='True color'&&!compare} onClick={()=>selectOverlay('True color')}>True color</button>
                  <button aria-pressed={overlay===index} disabled={!scene} onClick={()=>selectOverlay(index)}>{index}</button>
                  <button aria-pressed={overlay==='Land cover'} disabled={!(isDemo&&demo?.landCoverSource||live?.landCover)} onClick={()=>selectOverlay('Land cover')}>Land cover</button>
                  {isDemo&&demo?.segmentationPerformance&&<button aria-pressed={overlay==='U-Net estimates'} onClick={()=>selectOverlay('U-Net estimates')}>U-Net</button>}
                  <button aria-pressed={overlay==='Change'} disabled={!change} onClick={()=>selectOverlay('Change')}>Change</button>
                  <span className="target-resolution">{scene&&(scene.gridResolution??demo?.resolution)+' m analysis grid'}</span>
                </div>
              </div>
            </section>
            <aside className="overview-side">
              <Greenness change={change} scene={scene} index={index} onShowChange={()=>{selectOverlay('Change');showMap();}}/>
              <LandCover cover={cover} source={coverSource}/>
            </aside>
          </div>
          <div className="work-grid bottom-grid">
            <section className="panel trend"><div className="panel-head"><div><h2>{indexNames[index]}</h2><p>Mean {index} across clear pixels by acquisition</p></div>
              <div className="trend-controls"><select aria-label="Spectral index" value={index} onChange={event=>{
                const value=event.target.value as Index;setIndex(value);if(indices.includes(overlay as Index))selectOverlay(value);
              }}>{indices.map(key=><option key={key}>{key}</option>)}</select></div></div>
              {scenes.length?<Chart scenes={scenes} index={index} light={light}/>:<p className="empty">No acquisitions to chart.</p>}
              {meanDifference!=null&&<div className="trend-footer"><span>Difference between acquisition means</span><strong>
                {meanDifference>0?'+':''}{number(meanDifference,3)} {index}</strong></div>}
            </section>
            <section className="panel timeline">
              <div className="panel-head"><span className="feature-icon"><CalendarDays size={17}/></span><div><h2>Acquisitions</h2>
                <p>{scenes.length?scenes.length+' available for this area':'No dates selected'}</p></div></div>
              {scenes.length ? <div className="timeline-rail">{scenes.map((item,i)=><button aria-pressed={item===scene&&!compare} key={item.id}
                onClick={()=>{setActiveScene(i);setCompare(false);}}>
                <span className="scene-thumb" aria-hidden="true" style={{backgroundImage:'url('+(item.base??'/demo')+'/'+item.key+'.webp)'}}/>
                <span><b>{dateLabel(item.date)}</b><small>{item.platform.replaceAll('-',' ').toUpperCase()}</small></span>
              </button>)}</div> : <p className="empty">Use Find imagery to add acquisitions.</p>}
            </section>
          </div>
          {screen==='Spectral indices'&&demo&&<section className="panel notes"><h2>{index} interpretation</h2><p>{demo.indexDetails[index]}</p></section>}
          {semantic&&['Forest monitoring','Urban growth','Water & floods','Agriculture'].includes(screen)&&
            <section className="panel notes"><h2>Modeled transitions</h2>
              <p>Experimental pixel classifications over mutually clear areas. Differences can reflect model error, season or tide.</p>
              <div className="model-metrics">{Object.entries(semantic).map(([key,value])=><span key={key}><strong>{number(value)} km²</strong>{key.replaceAll('-',' ')}</span>)}</div>
            </section>}
          {scene&&<footer className="workspace-footer"><span>{scene.resolution} · {scene.id}</span><span>{demo?.limitation}</span></footer>}
        </> : <div className="resource-grid">
          {screen==='Reports'&&<><section className="panel notes"><h2>Region report</h2><p>{region}{scene?' · '+dateLabel(scene.date):''}</p>
            <button className="button primary" onClick={report}><Download size={16}/> Download JSON report</button></section>
            {account&&<section className="panel notes"><h2>Saved analyses</h2>
              {(saved.data??[]).map(item=><div className="saved-row" key={item.id}><span>{item.result?dateLabel(item.result.date):item.state}<small>{item.result?.platform??item.message??item.state}</small></span>
                {item.result&&<button className="button secondary" onClick={()=>{
                  setLive(item.result);setBounds(item.result!.regionBounds??bounds);setPoints(item.result!.regionPoints??[]);
                  setRegion('Custom region');setJobs([]);setActiveScene(item.result!.previous?1:0);go('Overview');setOverlay('True color');
                }}>Open</button>}
                {['done','failed'].includes(item.state)&&<button className="button secondary" disabled={removeJob.isPending}
                  onClick={()=>{if(window.confirm('Delete this analysis and its export files?'))removeJob.mutate(item.id);}}>Delete</button>}</div>)}
              {saved.data?.length===0&&<p>Completed analyses will appear here.</p>}
              {(saved.error||removeJob.error)&&<p role="alert">{(saved.error??removeJob.error)?.message}</p>}
            </section>}</>}
          {screen==='Settings'&&<section className="panel notes"><h2>{hostedDemo?'Appearance':'Appearance and account'}</h2><button className="button secondary" onClick={toggleTheme}>{light?<Moon size={16}/>:<Sun size={16}/>} {light?'Use dark theme':'Use light theme'}</button>
            {!hostedDemo&&<button className="button secondary" onClick={()=>openAccount()}> {account?'Manage account':'Sign in or register'}</button>}</section>}
          {screen==='Datasets'&&<><section className="panel notes"><h2>EuroSAT-MS</h2><p>Georeferenced Sentinel-2 patches with 13 bands and ten land-use classes.</p><a href="https://zenodo.org/records/7711810">Dataset and licensing</a>
            {metrics.data&&<p>{Object.values(metrics.data.counts).reduce((total,count)=>total+count,0)} patches after geographic buffering.</p>}</section>
            <section className="panel notes"><h2>ESA WorldCover / Sentinel-2</h2><p>2021 land-cover reference labels and demonstration optical scenes.</p><a href="https://esa-worldcover.org/en/data-access">WorldCover data access</a></section></>}
          {(screen==='Model evaluation'||screen==='Experiments')&&<>
            <section className="panel notes"><h2>{metrics.data?.model??'EuroSAT classification'}</h2><p>{metrics.data?metrics.data.dataset+' · '+metrics.data.counts.test+' geographically held-out patches':'No measured classification run is available.'}</p>
              {metrics.data&&<><div className="model-metrics"><span><strong>{number(metrics.data.accuracy*100)}%</strong>Accuracy</span><span><strong>{number(metrics.data.macroF1,3)}</strong>Macro F1</span></div>
                <table><thead><tr><th>Class</th><th>Precision</th><th>Recall</th><th>F1</th><th>Test patches</th></tr></thead>
                <tbody>{metrics.data.labels.map(label=>{const row=metrics.data.classification[label];return <tr key={label}><td>{label}</td><td>{number(row.precision,2)}</td><td>{number(row.recall,2)}</td><td>{number(row['f1-score'],2)}</td><td>{row.support}</td></tr>;})}</tbody></table>
                <a href="/demo/eurosat-metrics.json" download>Download confusion matrix and geographic error analysis</a></>}</section>
            <section className="panel notes"><h2>U-Net segmentation</h2><p>{segMetrics.data?'Held-out WorldCover agreement · experimental weak labels':'No measured segmentation run is available.'}</p>
              {segMetrics.data&&<><div className="model-metrics"><span><strong>{number(segMetrics.data.mean_iou,3)}</strong>Mean IoU</span><span><strong>{number(segMetrics.data.mean_dice,3)}</strong>Mean Dice</span></div>
                <a href="/demo/segmentation-metrics.json" download>Download evaluation, provenance, and area errors</a></>}</section>
            {resnet.data&&<section className="panel notes"><h2>ResNet-18 transfer learning</h2><p>Same geographic test split as the Random Forest</p>
              <div className="model-metrics"><span><strong>{number(resnet.data.accuracy*100)}%</strong>Accuracy</span><span><strong>{number(resnet.data.macroF1,3)}</strong>Macro F1</span></div>
              <p><a href="/demo/resnet18-metrics.json" download>Download ResNet-18 evaluation</a></p>
              <a href="/demo/resnet18-grad-cam.png" target="_blank" rel="noreferrer">View held-out patch Grad-CAM</a></section>}
          </>}
        </div>}
      </div>
    </main>
    {modal&&<div className="modal-backdrop" onClick={()=>setModal(null)}><section className="modal panel" role="dialog" aria-modal="true" aria-label={modal} onClick={event=>event.stopPropagation()}>
      <button className="icon-button modal-close" autoFocus aria-label="Close dialog" onClick={()=>setModal(null)}><X size={21}/></button>
      {modal==='about'&&<><h2>EcoSight</h2><p>Understand Earth. Predict Change.</p><p>Satellite-derived environmental intelligence with documented data provenance and geographically held-out model evaluation.</p>
        <p>The Sundarbans workspace uses Copernicus Sentinel-2 acquisitions via Element 84. Land-cover methods are identified in the legend. Optical changes can reflect season, tide, or cloud.</p>
        {hostedDemo&&<p>This public demo includes live catalog search and the bundled Sundarbans analysis. Custom processing and private accounts are available in the local app.</p>}
        <a href="/welcome">EcoSight landing page</a></>}
      {modal==='export'&&<><h2>Export analysis</h2><p>{region}</p><div className="downloads">{exportOptions.map(option=><a href={option.url} key={option.url} download><Download size={16}/>{option.name}<span>{option.format}</span></a>)}
        <button onClick={report}><FileChartColumn size={16}/>Region report<span>JSON</span></button></div></>}
      {modal==='account'&&<><h2>{account?'Your account':register?'Register':'Sign in'}</h2>{account?<><p>{account.email}</p><button className="button secondary" onClick={async()=>{await api('/api/logout',{method:'POST'});setAccount(null);setJobs([]);setLive(undefined);setModal(null);}}>Sign out</button></>:
        <form className="form" onSubmit={event=>{event.preventDefault();auth.mutate();}}>
          <label>Email<input type="email" autoComplete="email" value={email} onChange={event=>setEmail(event.target.value)} required/></label>
          <label>Password<input type="password" autoComplete={register?'new-password':'current-password'} minLength={12} value={password} onChange={event=>setPassword(event.target.value)} required/></label>
          {auth.error&&<p role="alert">{auth.error.message}</p>}
          <button className="button primary" disabled={auth.isPending}>{register?'Create account':'Sign in'}</button>
          <button className="button secondary" type="button" onClick={()=>{setRegister(!register);auth.reset();}}>{register?'Use an existing account':'Register a new account'}</button>
        </form>}</>}
      {modal==='search'&&<><h2>Find satellite imagery</h2><p><strong>{region}</strong> · {bounds.map(value=>value.toFixed(3)).join(', ')}</p>
        <p>{hostedDemo?'Search live satellite acquisitions and open their source metadata. Custom analysis runs in the local app.':
          'Search a date range, then pick an acquisition. Add a comparison date for a before-and-after view.'}</p>
        <form className="form" onSubmit={event=>{event.preventDefault();search.mutate();}}>
          <label>Collection<select value={source} onChange={event=>setSource(event.target.value)}><option value="sentinel-2-c1-l2a">Sentinel-2 L2A · 10–20 m</option><option value="landsat-c2-l2">Landsat 8/9 · 30 m</option></select></label>
          <div className="form-row"><label>From<input type="date" value={start} onChange={event=>setStart(event.target.value)} required/></label>
            <label>Through<input type="date" value={end} onChange={event=>setEnd(event.target.value)} required/></label></div>
          <div className="form-row"><label>Maximum cloud (%)<input type="number" min={0} max={100} value={cloud} onChange={event=>setCloud(Number(event.target.value))}/></label>
            <label>Output resolution (m)<input type="number" min={10} max={240} value={resolution} onChange={event=>setResolution(Number(event.target.value))}/></label></div>
          <button className="button primary" disabled={search.isPending}><Search size={16}/>{search.isPending?'Searching…':'Search catalog'}</button>
        </form>
        {(search.error||startJob.error)&&<p className="error" role="alert">{(search.error??startJob.error)?.message}</p>}
        {search.data&&<div className="search-results">{!search.data.length&&<p>No acquisitions match the search.</p>}
          {!hostedDemo&&search.data.length>1&&<label className="comparison-select">Comparison date<select value={compareId} onChange={event=>setCompareId(event.target.value)}>
            <option value="">Analyze a single scene</option>{search.data.map(item=><option key={item.id} value={item.id}>{dateLabel(item.date)} · {item.id}</option>)}
          </select></label>}
          {search.data.map(item=>{
            const metadata=sceneMetadataUrl(item.collection,item.id);
            return <div key={item.id}><span><b>{dateLabel(item.date)}</b><small>{item.platform} · {number(item.cloud)}% scene cloud</small></span>
              {hostedDemo ? metadata&&<a className="button secondary" href={metadata} target="_blank" rel="noreferrer">Scene metadata</a> :
                <button className="button secondary" disabled={startJob.isPending||compareId===item.id} onClick={()=>{if(account)startJob.mutate(item);else openAccount(true);}}>
                  {account?(compareId?'Compare with this date':'Analyze'):'Sign in to analyze'}</button>}</div>;
          })}</div>}
      </>}
    </section></div>}
  </div>;
}

export default function Dashboard({hostedDemo=false}:{hostedDemo?:boolean}) {
  const [client]=useState(()=>new QueryClient());
  return <QueryClientProvider client={client}><Workbench hostedDemo={hostedDemo}/></QueryClientProvider>;
}
