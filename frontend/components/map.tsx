'use client';

import { useEffect, useRef, useState } from 'react';
import maplibregl, {type GeoJSONSource, type Map as MapInstance, type StyleSpecification} from 'maplibre-gl';
import { Check, ChevronDown, ChevronsLeftRight, CircleHelp, FlaskConical, Focus, Layers3, Minus, Plus, Scan, SquareDashed, X } from 'lucide-react';
import type { Bounds, Corners, Demo, Point, Scene } from './types';
import { dateLabel, demoRegions, number } from './types';

const baseStyle: StyleSpecification = {
  version: 8,
  sources: {
    satellite: {type:'raster', tiles:['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
      tileSize:256, maxzoom:18, attribution:'Esri, Maxar, Earthstar Geographics, GIS User Community'},
    region: {type:'geojson', data:{type:'FeatureCollection',features:[]}},
  },
  layers: [
    {id:'ground',type:'background',paint:{'background-color':'#1c211e'}},
    {id:'satellite',type:'raster',source:'satellite',paint:{'raster-saturation':-.08,'raster-brightness-max':.85,'raster-fade-duration':0}},
    {id:'region-area',type:'fill',source:'region',paint:{'fill-color':'#ffb481','fill-opacity':.018}},
    {id:'region-line',type:'line',source:'region',paint:{'line-color':'#ffc5a1','line-width':1.6,'line-dasharray':[3.5,2.7]}},
    {id:'region-points',type:'circle',source:'region',filter:['==',['geometry-type'],'Point'],
      paint:{'circle-radius':3.5,'circle-color':'#ffdabf','circle-stroke-color':'#64341e','circle-stroke-width':1.2}},
  ],
};

const transitions:Record<string,string>={'Potential forest loss':'forest-loss','Potential urban gain':'urban-gain',
  'Potential water gain':'water-gain','Possible crop conversion':'crop-conversion'};

function addImages(map: MapInstance, scene: Scene|undefined, overlay: string, opacity: number, reference?: Scene, backdrop?: Corners,
                   hasReference=false) {
  for (const id of ['context','observation','overlay']) {
    if (map.getLayer(id)) map.removeLayer(id);
    if (map.getSource(id)) map.removeSource(id);
  }
  if (!scene?.coordinates) return;
  const base = scene.base ?? '/demo';
  const add = (id: string, url: string, alpha: number, coordinates: NonNullable<Scene['coordinates']>) => {
    map.addSource(id, {type:'image',url,coordinates});
    map.addLayer({id,type:'raster',source:id,paint:{'raster-opacity':alpha,'raster-fade-duration':0}},'region-area');
  };
  if (backdrop) add('context','/demo/'+scene.key+'-context.webp',1,backdrop);
  else add('observation',base+'/'+scene.key+'.webp',1,scene.coordinates);
  if (overlay === 'True color') return;
  if (['Land cover','U-Net estimates','Change','Confidence'].includes(overlay) || transitions[overlay]) {
    if (reference?.coordinates) {
      const file=transitions[overlay]??(overlay==='Land cover'?hasReference?'worldcover':'land-cover':
        overlay==='U-Net estimates'?'land-cover':overlay==='Confidence'?'confidence':'change');
      add('overlay',(reference.base??'/demo')+'/'+file+'.webp',opacity,reference.coordinates);
    }
  } else {
    add('overlay',base+'/'+scene.key+'-'+overlay+'.webp',opacity,scene.coordinates);
  }
}

function polygon(bounds: Bounds, points: Point[], drawing: boolean): GeoJSON.FeatureCollection {
  const [w,s,e,n] = bounds;
  const corners: Point[] = drawing || points.length ? points : [[w,n],[e,n],[e,s],[w,s]];
  const features: GeoJSON.Feature[] = corners.map(coordinates => ({type:'Feature',properties:{},geometry:{type:'Point',coordinates}}));
  if (corners.length >= 3) features.push({type:'Feature',properties:{},geometry:{type:'Polygon',coordinates:[[...corners,corners[0]]]}});
  if (corners.length === 2) features.push({type:'Feature',properties:{},geometry:{type:'LineString',coordinates:corners}});
  return {type:'FeatureCollection',features};
}

type MapProps = {
  scene?: Scene; demo?: Demo; observations:Scene[]; bounds: Bounds; region: string; points: Point[]; onPolygon:(points:Point[])=>void;
  overlay:string; onOverlay:(value:string)=>void; opacity:number; onOpacity:(value:number)=>void;
  compare:boolean; split:number; onSplit:(value:number)=>void; onRegion:(region:string)=>void; modelScore?:number;
};

export default function SatelliteMap(props: MapProps) {
  const {scene,demo,observations,bounds,points,overlay,onOverlay,opacity,onOpacity,compare,split,onSplit,region,onRegion,onPolygon,modelScore}=props;
  const host=useRef<HTMLDivElement>(null);
  const historical=useRef<HTMLDivElement>(null);
  const main=useRef<MapInstance|null>(null);
  const before=useRef<MapInstance|null>(null);
  const [ready,setReady]=useState(false);
  const [error,setError]=useState(false);
  const [drawing,setDrawing]=useState(false);
  const [vertices,setVertices]=useState<Point[]>([]);
  const [layers,setLayers]=useState(false);
  const [help,setHelp]=useState(false);
  const [basemap,setBasemap]=useState(true);
  const [position,setPosition]=useState<Point>([88.705,21.98]);
  const [contexts,setContexts]=useState<Record<string,Corners>>({});
  const currentlyDrawing=useRef(false);
  useEffect(()=>{currentlyDrawing.current=drawing;},[drawing]);
  useEffect(()=>{
    fetch('/demo/context.json').then(result=>result.ok?result.json():{}).then(setContexts).catch(()=>{});
  },[]);

  useEffect(()=>{
    if (!host.current) return;
    let map: MapInstance;
    try {
      map=new maplibregl.Map({container:host.current,style:baseStyle,center:[88.705,21.98],zoom:10.45,
        maxPitch:0,minZoom:1,maxZoom:19,attributionControl:false});
    } catch { setError(true); return; }
    main.current=map;
    map.addControl(new maplibregl.ScaleControl({unit:'metric',maxWidth:75}),'bottom-right');
    map.on('load',()=>setReady(true));
    map.on('click', (event)=>{
      if (currentlyDrawing.current) setVertices(list=>list.length<100?[...list,[event.lngLat.lng,event.lngLat.lat]]:list);
    });
    map.on('move',()=>{
      const center=map.getCenter();
      setPosition([center.lng,center.lat]);
      before.current?.jumpTo({center,zoom:map.getZoom(),bearing:map.getBearing()});
    });
    const resize=new ResizeObserver(()=>{map.resize();before.current?.resize();});
    resize.observe(host.current);
    return ()=>{resize.disconnect();main.current=null;map.remove();};
  },[]);

  useEffect(()=>{
    const map=main.current;
    if (map?.getLayer('region-area') && ready) addImages(map,scene,overlay,opacity,observations.at(-1),scene&&!scene.base?contexts[scene.key]:undefined,
      Boolean(demo?.referenceCoverSource&&!scene?.base));
  },[ready,scene,observations,overlay,contexts,demo?.referenceCoverSource]);
  useEffect(()=>{
    const map=main.current;
    if (map?.getLayer('overlay')) map.setPaintProperty('overlay','raster-opacity',opacity);
  },[opacity]);
  useEffect(()=>{
    if (ready && main.current?.getLayer('satellite')) main.current.setLayoutProperty('satellite','visibility',basemap?'visible':'none');
  },[ready,basemap]);
  useEffect(()=>{
    const map=main.current;
    if (map && ready) map.getSource<GeoJSONSource>('region')?.setData(polygon(bounds,drawing?vertices:points,drawing));
  },[ready,bounds,points,drawing,vertices]);
  useEffect(()=>{
    if (ready) main.current?.fitBounds([[bounds[0],bounds[1]],[bounds[2],bounds[3]]],{padding:38,duration:400,maxZoom:13});
  },[ready,bounds]);
  useEffect(()=>{
    if (!main.current) return;
    main.current.getCanvas().style.cursor=drawing?'crosshair':'';
    if (drawing) main.current.doubleClickZoom.disable();
    else main.current.doubleClickZoom.enable();
  },[drawing]);
  const comparisonScene=observations.length>1?observations[0]:undefined;
  useEffect(()=>{
    if (!compare || !ready || !comparisonScene || !historical.current || !main.current) return;
    const map=main.current;
    const other=new maplibregl.Map({container:historical.current,style:baseStyle,center:map.getCenter(),
      zoom:map.getZoom(),bearing:map.getBearing(),interactive:false,attributionControl:false,maxPitch:0});
    before.current=other;
    other.on('load',()=>{
      addImages(other,comparisonScene,'True color',1,undefined,comparisonScene.base?undefined:contexts[comparisonScene.key]);
      (other.getSource('region') as GeoJSONSource).setData(polygon(bounds,points,false));
    });
    return ()=>{before.current=null;other.remove();};
  },[compare,ready,comparisonScene,bounds,points,contexts]);

  function drawArea() {
    setVertices([]);setDrawing(true);setHelp(false);setLayers(false);
  }
  const actions=[
    {icon:Plus,label:'Zoom in',run:()=>main.current?.zoomIn()},
    {icon:Minus,label:'Zoom out',run:()=>main.current?.zoomOut()},
    {icon:Focus,label:'Fit selected region',run:()=>main.current?.fitBounds([[bounds[0],bounds[1]],[bounds[2],bounds[3]]],{padding:46,maxZoom:15})},
    {icon:SquareDashed,label:'Draw a polygon',run:drawArea},
  ];
  const latest=observations.at(-1);
  const change=latest?.base?latest.change:scene?demo?.change:undefined;
  const options=['True color',...(scene?['NDVI','NDWI','NDBI','NBR','EVI']:[]),
    ...(latest?.base?latest.landCover?['Land cover','Confidence']:[]:scene&&demo?.landCoverSource?['Land cover']:[]),
    ...(scene&&!scene.base&&demo?.segmentationPerformance?['U-Net estimates','Confidence']:[]),
    ...(change?['Change']:[]),
    ...((latest?.base?latest.semanticChanges:scene&&demo?.semanticChanges)?Object.keys(transitions):[])];
  const dates=observations.length>1?observations:undefined;
  const experimental=!!scene&&(overlay==='U-Net estimates'||overlay==='Confidence'||(overlay==='Land cover'&&!!latest?.base)||overlay in transitions);

  return <div className="map-shell">
    <div className="map-host" ref={host} aria-label="Interactive satellite map"/>
    {error && <div className="map-fallback" style={scene?.coordinates ? {backgroundImage:'url('+ (scene.base??'/demo')+'/'+scene.key+'.webp)'} : {}}
      role="status"><span>Map rendering is unavailable on this device.</span></div>}
    {compare && <div className="map-history" ref={historical} style={{clipPath:'inset(0 '+(100-split)+'% 0 0)'}}/>}
    <div className="map-corner">
      <label className="map-select"><Scan size={15}/><select id="map-region-picker" value={region} onChange={event=>{
        if(event.target.value==='draw') drawArea();
        else {setDrawing(false);onRegion(event.target.value);}
      }} aria-label="Map region">
        {Object.keys(demo?.areas??demoRegions).map(name=><option key={name}>{name}</option>)}
        {region==='Custom region' && <option>Custom region</option>}
        <option value="draw">Draw a custom area</option>
      </select><ChevronDown size={14}/></label>
      {scene&&!compare&&<span className="map-date">{dateLabel(scene.date)}</span>}
    </div>
    <div className="map-stack">
      {actions.map(({icon:Icon,label,run})=><button key={label} type="button" title={label} aria-label={label} onClick={run}><Icon size={17}/></button>)}
      <button type="button" title="Map shortcuts and attribution" aria-label="Map shortcuts and attribution" aria-expanded={help} onClick={()=>setHelp(!help)}><CircleHelp size={17}/></button>
    </div>
    {help && <div className="map-popover help"><strong>Map controls</strong><p>Drag to pan. Scroll or use the zoom controls. Use Draw a polygon to select an area with at least three vertices.</p><p>Basemap © Esri and contributors.</p></div>}
    {drawing && <div className="draw-toolbar"><span>{vertices.length?vertices.length+' map points':'Click the map to outline an area'}</span>
      <button aria-label="Cancel drawing" onClick={()=>setDrawing(false)}><X size={16}/></button>
      <button aria-label="Finish polygon" disabled={vertices.length<3} onClick={()=>{setDrawing(false);onPolygon(vertices);}}><Check size={16}/></button></div>}
    <div className="map-lower">
      <button className="map-layer-button" onClick={()=>setLayers(!layers)} aria-expanded={layers}><Layers3 size={17}/> Layers <ChevronDown size={14}/></button>
      <span className="map-coordinates">{Math.abs(position[1]).toFixed(3)}° {position[1]<0?'S':'N'} &nbsp; {Math.abs(position[0]).toFixed(3)}° {position[0]<0?'W':'E'}</span>
    </div>
    {layers && <div className="map-popover layer-panel">
      <strong>Map layers</strong>
      <label className="check-label"><input type="checkbox" checked={basemap} onChange={event=>setBasemap(event.target.checked)}/> Satellite basemap</label>
      <label>Analysis overlay<select value={options.includes(overlay)?overlay:'True color'} onChange={event=>onOverlay(event.target.value)}>{options.map(item=><option key={item}>{item}</option>)}</select></label>
      <label>Opacity <span>{Math.round(opacity*100)}%</span><input type="range" min="0" max="1" step=".05" value={opacity} onChange={event=>onOpacity(Number(event.target.value))}/></label>
    </div>}
    {compare && dates && <><span className="compare-tag earlier"><small>EARLIER</small>{dateLabel(dates[0].date)}</span>
      <span className="compare-tag later"><small>LATER</small>{dateLabel(dates.at(-1)!.date)}</span>
      <div className="compare-line" style={{left:split+'%'}}><span><ChevronsLeftRight size={22}/></span></div>
      <input className="compare-range" aria-label="Before and after slider" aria-valuetext={split+'% earlier image'}
        type="range" min="3" max="97" value={split} onChange={event=>onSplit(Number(event.target.value))}/></>}
    {experimental&&!compare&&<div className="map-model-note" role="note"><FlaskConical size={16}/>
      <div><strong>Experimental U-Net</strong><span>Limited accuracy in new regions{modelScore==null?'':' · Mumbai IoU '+number(modelScore,3)}</span></div>
    </div>}
    {scene && overlay!=='True color' && !compare && !layers && <div className="map-key">
      <strong>{overlay}</strong>
      {overlay==='Change' ? change?.increaseArea!=null ? <>
        <span><i className="change-dot gain"/> Greenness increased</span><span><i className="change-dot loss"/> Greenness decreased</span>
        <span>NDVI difference ≥ {change.threshold} in either direction</span>
      </> : <span><i className="change-dot"/> |ΔNDVI| ≥ {change?.threshold??0.2}</span> :
      transitions[overlay] ? <span><i className="change-dot"/> Detected transition</span> :
      overlay==='Land cover'||overlay==='U-Net estimates' ? <span>{experimental?'Model-estimated classes':demo?.referenceCoverSource??demo?.landCoverSource}</span> :
      <><i className={'index-gradient '+(['NDVI','EVI','Confidence'].includes(overlay)?'vegetation':'other')}/><span>{overlay==='Confidence'?'Lower / Higher':'−1 / 0 / +1'}</span></>}
    </div>}
    <span className="map-credit">Basemap © Esri, Maxar, Earthstar, and GIS User Community · Dated imagery © Copernicus / USGS</span>
  </div>;
}
