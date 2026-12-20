"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const el = (tag, text, cls) => {
    const e = document.createElement(tag);
    if (text !== undefined) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  };
  const link = (text, href) => {
    const e = el("a", text);
    e.href = href;
    return e;
  };
  const sum = xs => xs.reduce((a, b) => a+b, 0);
  const fmt = n => n.toLocaleString("en-US");
  const hex = a => "0x"+Number(a).toString(16).toUpperCase().padStart(6,"0");
  const pct = (n, d) => (100*n/d).toFixed(2)+"%";
  const zn = n => String(n).padStart(2, "0");
  function row(...nodes) {
    const r = el("div", undefined, "row");
    r.append(...nodes);
    return r;
  }
  function track(x,y,label) {
    const t=el("div",undefined,"track"), b=el("i");
    t.setAttribute("role","meter");
    t.setAttribute("aria-label",label);
    t.setAttribute("aria-valuenow",x);
    t.setAttribute("aria-valuemin",0);
    t.setAttribute("aria-valuemax",y);
    b.style.width=(100*x/y)+"%";
    t.append(b);
    return t;
  }
  if (typeof SP_PROGRESS === "undefined") {
    $("error").hidden=false;
    $("error").textContent="缺少进度记录。请将页面与 progress-data.js 放在同一目录。";
    return;
  }
  const {functions: rows, history, windows, sizes, stages, build, routes} = SP_PROGRESS;
  const registry = new Map(rows.map(r => [r.pc,r]));
  const opIndex = new Map(stages.map(s => [s.entry,s.op]));
  const current = history[history.length-1], previous = history[history.length-2];
  const stageTotal=stages.filter(s=>s.symbol).length;
  const names = {
    13:["启动演出层","重置绘制状态，切换演出层状态，并设置等待标志。"],
    14:["等待演出层并清理","等待状态变化，清空两组缓存，再解除等待标志。"],
    16:["准备场景图层","依次调用各层的准备函数，把上一层的返回值传给下一层。"],
    17:["等待图层结束","逐层检查命令 31、图层忙碌状态和播放队列。条件满足后推进世界指令。"],
    23:["初始化遮罩与雾层","两个节点共享世界变换，分别初始化各自的图元和状态。"],
    24:["启动淡入淡出","从脚本读取两个透明度端点、时长与结束标记。"],
    25:["等待淡入淡出","遮罩状态归零后，推进到下一条世界指令。"],
    26:["设置雾层方向","两个带符号的参数分别控制缩放方向和计时方向。"],
    27:["等待雾层结束","雾层回到空闲状态后，推进世界指令。"],
    39:["等待机体就绪","两侧各四个机体对象都到达状态 4 后才继续。"],
    46:["图层交接与机体复位","中间层移交给下一层。最后一层按命中标记选择屏外位置或从当前姿态恢复坐标。"],
    48:["结束战斗","设置直接结束标志，由同一帧的分派器处理返回。"],
    50:["保留阶段","空函数，保留当前指令位置。"]
  };
  function metric(label,value,hint,extra) {
    const block=el("div",undefined,"metric");
    block.append(el("span",label,"label"),el("b",value),extra,el("small",hint));
    $("metrics").append(block);
  }
  $("step").textContent=build.step;
  $("added").textContent="本批新增 "+fmt(current.count-previous.count)+" 个函数 · "+fmt(current.size-previous.size)+" 字节";
  for (const [key,title] of [["core","战斗核心 · 估算"],["main","主程序 · 估算"]]) {
    const [a,b]=windows[key], size=b-a;
    metric(title,pct(sizes[key],size),fmt(sizes[key])+" / "+fmt(size)+" 字节",track(sizes[key],size,title));
  }
  metric("已匹配函数",fmt(rows.length),"战斗核心 "+fmt(rows.filter(r=>r.core).length)+" 个",el("em",fmt(current.size)+" B"));
  metric("阶段函数",stageTotal+" / "+stages.length,"另有 1 个分派器已匹配",track(stageTotal,stages.length,"已匹配的阶段函数"));
  const labels={"jp":"原盘 · 完整播放","jp-cross":"原盘 · 按 ×","jp-start":"原盘 · 按 Start"};
  const titleOf=r=>labels[r.case]||"v4 · TWP"+r.case.padStart(4,"0");
  routes.forEach((r,i)=>$("scope").add(new Option(titleOf(r),"row-"+i)));
  const [lo,hi] = windows.core;
  const pos = addr => 100*(Number(addr)-lo)/(hi-lo)+"%";
  for (const f of rows.filter(r=>r.core)) {
    const seg = el("i");
    seg.style.left=pos(f.pc);
    seg.style.width=(100*f.size/(hi-lo))+"%";
    seg.title=f.name+" · "+hex(f.pc)+" · "+fmt(f.size)+" B";
    $("map").append(seg);
  }
  const marker=el("span",undefined,"marker");
  $("map").append(marker);
  for (let i=0;i<=4;i++) $("addresses").append(el("span",hex(lo+(hi-lo)*i/4)));
  $("spread").textContent="绿色为已匹配字节，橙色指向当前阶段";
  const stageMap=new Map(stages.map(s=>[s.op,s]));
  const tiles=[];
  let selected=46;
  function hits(s){
    const scope=$("scope").value;
    return sum(s.hits.filter((_,i)=>scope==="all" || routes[i].disc===scope || scope==="row-"+i));
  }
  function show(op) {
    selected=op;
    for(let i=0;i<tiles.length;i++) tiles[i].setAttribute("aria-pressed",String(op===i));
    const stage=stageMap.get(op);
    const f=stage?registry.get(stage.entry):registry.get("0x30e7b0");
    const [title,desc]=names[op] || (stage?
      (f?[f.name,"入口和函数体已经联合链接核验。"]:
        ["待还原的阶段","已从原盘分派表和调用指令定位入口，尚无通过字节核验的函数体。"]):
      ["断言分支","编号 4 与越界输入共用错误处理路径，在分派器内部核对。"]);
    const detail=$("detail");
    const status= !stage?"分派器内部":f?"已匹配 · "+f.step:"待还原";
    const top=row(el("b","OP "+zn(op),"mono"),el("span",status,"badge"+(!f?" pending":"")));
    const bottom=el("div",undefined,"stats");
    const source=f?link(f.src.split("/").pop()+" ↗",f.src):el("span","尚无源码");
    bottom.append(row(el("span",stage?"函数入口":"断言地址"),el("code",hex(stage?stage.entry:0x30ebd0))));
    if(stage) {
      bottom.append(row(el("span","跳转位置"),el("code",hex(stage.label))));
      bottom.append(row(el("span","所选追踪命中"),el("b",fmt(hits(stage))+" 次")));
    }
    bottom.append(row(source,el("code",f?(stage?fmt(f.size)+" B":"分派器"):"—")));
    marker.style.left=pos(stage?stage.entry:0x30ebd0);
    detail.replaceChildren(top,el("h3",title),el("div",f?f.name:"stage_"+zn(op),"symbol"),el("p",desc),bottom);
  }
  for(let op=0;op<=50;op++){
    const tile=el("button",zn(op),"tile");
    tile.addEventListener("click",()=>show(op));
    tiles.push(tile);
    $("stages").append(tile);
  }
  function renderStages(){
    let total=0,observed=0,represented=0;
    for(const [op,tile] of tiles.entries()){
      const stage=stageMap.get(op);
      const h=stage?hits(stage):0;
      const matched=stage?.symbol;
      if(h)observed++;
      total+=h;
      if(matched)represented+=h;
      tile.className="tile"+(!stage?" assertion":matched?" yes":"")+(h?" seen":"");
      tile.title="阶段 "+op+" · "+(!stage?"断言":(names[op]?.[0]||matched||"待还原")+" · "+hex(stage.entry)+" · "+fmt(h)+" 次");
      tile.setAttribute("aria-label",tile.title);
    }
    const summary=$("stage-summary");
    summary.replaceChildren();
    for(const [label,v] of [["分派 ",fmt(total)+" 次"],["命中阶段 ",observed+" / 50"],["分派至已匹配函数 ",pct(represented,total)]]){
      const span=el("span",label);
      span.append(el("strong",v));
      summary.append(span);
    }
    const hot=$("hot");
    hot.replaceChildren(el("span","待还原 · 按命中次数"));
    const unresolved = stages.filter(s=>!s.symbol).sort((a,b)=>hits(b)-hits(a));
    if(!unresolved.length) hot.replaceChildren(el("span","50 个阶段处理函数均已字节匹配。"));
    for(const s of unresolved.slice(0,4)) {
      const btn=el("button","OP "+zn(s.op)+" · "+fmt(hits(s)));
      btn.onclick=()=>{show(s.op);tiles[s.op].focus({preventScroll:true});};
      hot.append(btn);
    }
    show(selected);
  }
  $("scope").onchange=renderStages;
  renderStages();
  for (const item of history){
    const r=el("div");
    r.append(row(el("b",item.step,"mono"),el("span",fmt(item.count)+" 个函数　"+fmt(item.size)+" 字节")));
    r.append(track(item.size,current.size,item.step+" 占当前累计字节"));
    $("history").append(r);
    $("release").add(new Option(item.step,item.step));
  }
  const state={key:"pc",order:1,page:0}, pageSize=10;
  const filters=[$("q"),$("group"),$("release")];
  function renderRows(){
    const [query,group,step]=filters.map(el=>el.value.trim());
    const q=query.toLowerCase().replace(/^0x0*/,"");
    const filtered=rows.filter(f=>{
      if(step!=="all"&&f.step!==step)return false;
      if(group==="handler"&&!opIndex.has(f.pc))return false;
      if(group==="other"&&f.core||group==="core"&&!f.core)return false;
      const op=opIndex.get(f.pc);
      const search=[f.name,hex(f.pc),f.src.split("/").pop(),f.step,names[op]?.[0],op!==undefined?"op "+zn(op):""];
      return search.join(" ").toLowerCase().includes(q);
    });
    filtered.sort((a,b)=>state.order*(state.key==="size"?a.size-b.size:a[state.key].localeCompare(b[state.key]))|| Number(a.pc)-Number(b.pc));
    const start=state.page*pageSize, end=Math.min(filtered.length,start+pageSize);
    $("rows").replaceChildren();
    for(const f of filtered.slice(start,end)){
      const tr=el("tr");
      const id=el("td",hex(f.pc),"mono");
      const title=el("td"), file=el("td",undefined,"unit");
      const a=link(f.name,f.src);
      a.className="mono";
      title.append(a);
      file.append(link(f.src.split("/").pop(),f.src));
      tr.append(id,title,el("td",fmt(f.size),"num mono"),file,el("td",f.step,"mono"));
      $("rows").append(tr);
    }
    if(!filtered.length){
      const cell=el("td","没有符合条件的已匹配函数。");
      cell.colSpan=5;
      const empty=el("tr");
      empty.append(cell);
      $("rows").append(empty);
    }
    $("count").textContent=fmt(filtered.length)+" / "+fmt(rows.length);
    $("interval").textContent= (filtered.length?(start+1)+"–"+end:"0")+"　共 "+fmt(sum(filtered.map(f=>f.size)))+" 字节";
    $("prev").disabled=!state.page;
    $("next").disabled=end===filtered.length;
    document.querySelectorAll("[data-sort]").forEach(button=>{
      button.parentElement.setAttribute("aria-sort",state.key===button.dataset.sort?(state.order===1?"ascending":"descending"):"none");
    });
  }
  for(const input of filters)input.oninput=()=>{state.page=0;renderRows();};
  $("prev").onclick=()=>{state.page--;renderRows();};
  $("next").onclick=()=>{state.page++;renderRows();};
  document.querySelectorAll("[data-sort]").forEach(button=>button.onclick=()=>{
    const k=button.dataset.sort;
    state.order=state.key===k?-state.order:(k==="size"?-1:1);
    state.key=k;
    state.page=0;
    renderRows();
  });
  renderRows();
  const compilers = SP_PROGRESS.compilers.map(c=>c.split("-")[1].replace("3.0","")).join(" / ");
  const audits=[
    ["编译器","CodeWarrior PS2 "+compilers],
    ["GNU ld 与 MWLDPS2",fmt(build.bytes)+" 字节一致"],
    ["函数 / 对齐 / 表数据",fmt(current.size)+" / "+fmt(SP_PROGRESS.aligned-current.size)+" / "+fmt(SP_PROGRESS.tablebytes)+" B"],
    ["单字节改动检出",SP_PROGRESS.mutations+" / "+SP_PROGRESS.mutations]
  ];
  audits.forEach(([title,v])=>$("checks").append(row(el("span",title),el("b",v))));
  $("route-count").textContent=routes.length+" 条路径 · "+fmt(sum(routes.map(r=>r.ticks)))+" 次分派";
  for(const r of routes){
    const tr=el("tr");
    [titleOf(r),r.stages,fmt(r.ticks),"+"+r.end,"+"+r.returned].forEach(x=>tr.append(el("td",x)));
    $("route-list").append(tr);
  }
  for(const [k,name] of [["main","主程序"],["core","战斗核心"]]){
    const [l,h]=windows[k];
    $("method").append(el("p",name+"取 "+hex(l)+" 至 "+hex(h)+"，右端不含，共 "+fmt(h-l)+" 字节。"));
  }
  $("method").append(el("p","原盘加载段共 "+fmt(SP_PROGRESS.load)+" 字节，含代码和数据。已核对 "+build.objects+" 个目标文件、"+SP_PROGRESS.spans+" 段连续代码和 "+SP_PROGRESS.tables+" 段表数据。"));
  function jump(){
    if(location.hash==="#range")$("range").open=true;
    if(location.hash==="#routes-box")$("routes-box").open=true;
  }
  window.addEventListener("hashchange",jump);
  jump();
})();
