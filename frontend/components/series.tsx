'use client';

import { useEffect, useRef } from 'react';
import { graphic, init, use } from 'echarts/core';
import { BarChart } from 'echarts/charts';
import { AriaComponent, GridComponent, TooltipComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { dateLabel, number } from './types';
import type { Index, Scene } from './types';

use([BarChart, GridComponent, TooltipComponent, AriaComponent, CanvasRenderer]);

export function Series({scenes,index,light}:{scenes:Scene[];index:Index;light:boolean}) {
  const element=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    const host=element.current;
    if (!host) return;
    const chart=init(host);
    const inks=light?['#343249','#605e76','#e7e4ef']:['#f7ede4','#b0a69e','#36312c'];
    const fills=light?[['#8e79ed','#6853ca'],['#f8a45e','#d85c24']]:[['#b7a498','#67564d'],['#ffae69','#cc5925']];
    const values=scenes.map((scene,i)=>{
      const value=scene.stats?.[index]?.mean;
      const direction=(value??0)<0;
      const [tip,base]=fills[i===scenes.length-1?1:0];
      return {
        value:value??null,
        itemStyle:{
          color:new graphic.LinearGradient(0,direction?1:0,0,direction?0:1,[
            {offset:0,color:tip},{offset:1,color:base}
          ]),
          borderRadius:direction?[0,0,7,7]:[7,7,0,0],
        },
        label:{show:value!=null,position:direction?'insideBottom':'top',color:direction?'#fff':inks[0]},
      };
    });
    const dates=scenes.map(scene=>dateLabel(scene.date));
    chart.setOption({
      animation:false,
      aria:{enabled:true},
      tooltip:{
        trigger:'axis',confine:true,valueFormatter:(value:unknown)=>typeof value==='number'?number(value,3):'No clear pixels',
        axisPointer:{type:'shadow',shadowStyle:{color:light?'#7362ca12':'#ffa56a10'}},
        borderColor:inks[2],backgroundColor:light?'#fff':'#201b18',
        textStyle:{color:inks[0]},
      },
      grid:{top:22,left:45,right:18,bottom:32},
      xAxis:{
        type:'category',data:dates,axisTick:{show:false},axisLine:{onZero:false,lineStyle:{color:inks[2]}},
        axisLabel:{color:inks[1],fontSize:12,hideOverlap:true},
      },
      yAxis:{
        type:'value',minInterval:.01,splitNumber:3,
        axisLabel:{color:inks[1],fontSize:11,formatter:(value:number)=>number(value,2)},
        splitLine:{lineStyle:{color:inks[2],type:'dashed'}},
      },
      series:[{
        type:'bar',name:'Mean '+index,data:values,barMaxWidth:56,barWidth:'35%',
        label:{fontSize:12,fontWeight:600,formatter:({value}:{value:unknown})=>typeof value==='number'?number(value,3):''},
      }],
    });
    const observer=new ResizeObserver(()=>chart.resize());
    observer.observe(host);
    return ()=>{observer.disconnect();chart.dispose();};
  },[scenes,index,light]);
  return <div className="chart" ref={element} role="img" aria-label={'Mean '+index+' by acquisition date'}/>;
}
