"use strict";

// Host-side model for uninterrupted calls in scene_tick order. Float operations
// mirror the C harness with contraction disabled. No hardware timing is implied.
function meterStep(data,step,input) {
  const f=Math.fround;
  let time=step, i=0;
  while(i<data.ticks.length && time>=data.ticks[i])time-=data.ticks[i++];
  if(step<0 || !Number.isInteger(step) || i>=data.ticks.length)throw new RangeError("step");
  const state=i+1, progress=f(time/data.ticks[i]);
  const fraction=state===5?progress:Number(state>5);
  const turn=state===1?f(1-progress):state===7?progress:0;
  const scale=state===3?progress:Number(state>3);
  const ready=state===5;
  const shake=time>0?ready:state===6;
  const bars=input.map(([maximum,from,to],k)=>{
    const style=data.styles[k];
    const value=state<3?0:Math.trunc(f(from+f(fraction*(to-from))));
    // init_meter copies the full-width empty strip into the filled strip.
    // Until the first draw_meter it remains in RAM and is never submitted.
    const width=state<3?style[6]:Math.trunc(style[6]*value/maximum);
    const ratio=f(value/maximum);
    const color=ratio>0.25?2:ratio>f(0.1)?1:0;
    return {value,width,color,overflow:value>style[4]};
  });
  return {state,time,turn,scale,shake,ready,bars};
}

if(typeof module!=="undefined")module.exports=meterStep;
