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
  const bodyLink = pc => "#fn-"+Number(pc).toString(16);
  const addressLink = pc => {
    const a=link(hex(pc),bodyLink(pc));
    a.className="mono";
    a.title="查看 "+hex(pc)+" 的调用关系";
    return a;
  };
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
  const {functions, inventory, groups, history, windows, sizes, stages, build, routes} = SP_PROGRESS;
  const registry = new Map(functions.filter(f=>f.core).map(r => [r.pc,r]));
  const {platform}=SP_PROGRESS;
  const opIndex = new Map(stages.map(s => [s.entry,s.op]));
  const regions = groups.map((item,i)=>({...item, end:groups[i+1]?.start || windows.core[1]}));
  const rows=inventory.map(item=>{
    const pc=Number(item.pc);
    const area=regions.find(g=>pc>=g.start&&pc<g.end);
    const op=opIndex.get(item.pc);
    const name=op!==undefined?"世界阶段 "+zn(op):item.scene.length?"场景命令 "+item.scene.join(" / "):"待还原";
    return {...item,area,name,src:"",step:"",...registry.get(item.pc)};
  });
  const totalBytes=sum(rows.map(f=>f.size));
  const sceneRows=rows.filter(r=>r.scene.length);
  const sceneTotal=sceneRows.filter(r=>r.step).length;
  const current = history[history.length-1];
  const stageTotal=stages.filter(s=>s.symbol).length;
  const names = {
    0:["按阵营设置朝向","两侧各四个机体。需要入场的对象用距离和阵营符号设置横坐标与水平缩放，其余进入状态 4。"],
    1:["启动机体","两侧各检查四个槽。属于当前层且挂有动画的机体都进入状态 4 后，才按槽号和就绪标志启动。"],
    2:["释放临时机体","只处理带临时标志的机体。清除关联数据，释放对象，再按阵营和槽号移除。"],
    3:["等待指定机体","从参数取阵营和槽号。状态 0 或 1 会转为 2 并等待，状态 4 解除等待并前进。"],
    5:["请求场景资源","从上下文取偏移表，发起资源请求并置等待标志。"],
    6:["装入资源与信息框","等待读取完成，解析四个偏移，分配资源和纹理，再初始化战斗信息框并解除等待。"],
    7:["重置两个场景层","初始化两个场景，第一层可见，第二层隐藏。同时重设两处视图标志。"],
    8:["恢复上一回合队形","重新初始化两层，读取上一回合的进攻方与每组首个成员，按队伍位置表和阵营写入当前姿态。"],
    9:["选择场景布局","双层时分别选布局 2 和 3，单层时根据行动类型选 1 或 0。随后设置双方机体、信息框配色和提示。"],
    10:["编排下一回合","先复用或分配机体槽，按方向和锁定标志重建队列。排入阶段 40 和 9，再按条件走目标交接、下一回合或结束。"],
    11:["标准人物特写","取当前行动成员 +12 的有符号编号。编号非负且图层允许时，排入场景命令 7、8。命令到 15 时退出。"],
    12:["分屏人物特写","取本次攻击首名成员 +18 的编号。非负时排入场景命令 18、19，再按目标属性追加命令。"],
    13:["启动演出层","将翻转标志与当前行动方异或得到方向，切换演出层状态并设置等待标志。"],
    14:["等待演出层并清理","等待状态变化，清空两组缓存，再解除等待标志。"],
    15:["请求首个头像","取当前行动方首名成员的头像。清空请求列表，设置显示标志，再使两层缓存编号失效。"],
    16:["准备场景图层","重建各层指令。分屏先压入 20、21，再按延迟和锁定状态选择 32、16、17 或辅助节点。最后统一排入 31。"],
    17:["等待图层结束","逐层检查命令 31、图层忙碌状态和播放队列。条件满足后推进世界指令。"],
    18:["等待播放队列","跳过标志已置位或队列不再忙碌时推进指令。"],
    19:["缓存头像","用已有列表发起读取，显示标志设为 0。两层的缓存编号置为 −1。"],
    20:["等待头像数据","请求结束后解除等待。显示开启时将新槽位标为待上传，上传函数处理 64×64 图像。"],
    21:["显示机体信息","由上下文选取阵营并读取队伍参数，再初始化和更新信息框。"],
    22:["等待信息框","仅在信息框状态归零后继续。"],
    23:["初始化遮罩与雾层","两个节点共享世界变换，分别初始化各自的图元和状态。"],
    24:["启动淡入淡出","从脚本读取两个透明度端点、时长与结束标记。"],
    25:["等待淡入淡出","遮罩状态归零后，推进到下一条世界指令。"],
    26:["设置雾层方向","两个带符号的参数分别控制缩放方向和计时方向。"],
    27:["等待雾层结束","雾层回到空闲状态后，推进世界指令。"],
    28:["同步场景数据","更新第二个信息框，准备第一层资源，再复制资源号和两段共 120 字节的数据。"],
    29:["布置双目标","读取对侧前两个目标。未挂接动画时按站位表写入当前变换，前一个目标的深度再减 5。"],
    30:["布置单目标","按脚本选择目标和站位。站位为零时用机体自身的距离作横向位移，写入下一姿态。"],
    31:["设置待机位置","对行动方已有槽号、尚未挂接动画的机体，按距离、阵营和统一的高度、深度与缩放设置待机姿态。"],
    32:["分组收回机体","行动方检查负槽号和动画指针，对方只检查动画指针。符合条件的对象进入状态 6。"],
    33:["收回行动方机体","只遍历当前行动方，将已有动画的机体切换到状态 6。"],
    34:["预载机体图标","遍历双方各八个成员，跳过负编号。用机体编号查图标映射，在 256 项缓存里找不到时才发起加载。"],
    35:["排列初始队形","按首回合行动方与队伍人数选择位置表。单机时其余三个槽按各自距离放置，另一侧同步切换状态。"],
    36:["更新机体姿态","行动方有动画时读取四个脚本参数，其余机体使用默认值。直接写入机体对象的状态 5。"],
    37:["在副本上设置姿态","每次复制 1,296 字节到栈上，再改副本。这个函数没有把副本写回机体。"],
    38:["等待命中目标","按脚本第 5 个参数选择目标，在对侧找到相应机体。状态 4 时继续。"],
    39:["等待机体就绪","两侧各四个机体对象都到达状态 4 后才继续。"],
    40:["设置待机变换","行动方按槽位取站位表或机体距离。对侧四个槽的 X 先按距离和方向写入，随即被 +256 覆盖。最后重建活动层的场景队列。"],
    41:["编排目标与切层","选择布局、切换信息框并准备目标槽。先排入阶段 42，再按演出类型排入整组回位、逐层交接或单层复位，最后清理场景。"],
    42:["准备命中演出","分别处理同时分屏、逐层交接和普通目标。场景命令 13、14 启动部件，31 供上层等待。随后设置各目标的信息和图标。"],
    43:["整组目标复位","等所有场景层完成后，逐组恢复目标的默认姿态。按命中标志选择固定站位或机体距离的 1.25 倍。"],
    44:["指定层目标复位","先判断能否直接交接或启动淡出。需要复位时恢复默认姿态，按目标标志选择固定站位或距离的 1.25 倍。"],
    45:["遮罩结束后换层","遮罩空闲时重排旧层的命令，推进下一层，并切换两层的隐藏标志。"],
    46:["图层交接与机体复位","中间层移交给下一层。最后一层按命中标记选择屏外位置或从当前姿态恢复坐标。"],
    47:["释放场景层","为每个活动层写入命令 12、0，释放编号 2 到 6 的资源。"],
    48:["结束战斗","设置直接结束标志，由同一帧的分派器处理返回。"],
    49:["编排后续演出","重建图层和世界指令，安排方向、雾层、目标等待和条件淡出。新队列最后一条是阶段 41。"],
    50:["保留阶段","空函数，保留当前指令位置。"]
  };
  function metric(label,value,hint,extra) {
    const block=el("div",undefined,"metric");
    block.append(el("span",label,"label"),el("b",value),extra,el("small",hint));
    $("metrics").append(block);
  }
  const animation=initAnimation(SP_PROGRESS.animation,build.window,{$,el,link,fmt,hex,sum,bodyLink});
  metric("战斗核心 · 按字节",pct(sizes.core,totalBytes),fmt(sizes.core)+" / "+fmt(totalBytes)+" 字节",track(sizes.core,totalBytes,"战斗核心"));
  metric("已匹配核心函数",registry.size+" / "+rows.length,"联合链接后整段一致",track(registry.size,rows.length,"已匹配核心函数"));
  metric("世界阶段函数",stageTotal+" / "+stages.length,"编号 4 为断言分支",track(stageTotal,stages.length,"已匹配的阶段函数"));
  metric("场景命令函数",sceneTotal+" / "+sceneRows.length,"34 个命令，3 个共用入口",track(sceneTotal,sceneRows.length,"场景命令函数"));
  for(const [key,label,test] of [
    ["portable","纯 C / C++",f=>f.step&&!platform[f.pc]],
    ["platform","含 EE / VU0 辅助代码",f=>platform[f.pc]],
    ["vector","原盘含 VU0 指令",f=>build.vu[f.pc]]
  ]){
    const subset=rows.filter(test), done=subset.filter(f=>f.step);
    const hint=key==="vector"?done.length+" / "+subset.length+" 个已匹配":done.length+" 个 · "+fmt(sum(done.map(f=>f.size)))+" B";
    const button=el("button",label+"　"+hint);
    button.onclick=()=>{
      $("group").value=key;
      $("release").value="all";
      $("q").value="";
      state.page=0;
      renderRows();
      location.hash="functions";
    };
    $("backends").append(button);
  }
  for(const area of [...regions].reverse()){
    const subset=rows.filter(f=>f.area===area), ok=subset.filter(f=>f.step);
    const extent=sum(subset.map(r=>r.size)), covered=sum(ok.map(r=>r.size));
    const card=el("button",undefined,"area");
    const label=row(el("b",area.title),el("span",ok.length+" / "+subset.length+" 个"));
    const delta=row(el("span",fmt(covered)+" / "+fmt(extent)+" B"),el("b",pct(covered,extent)));
    card.append(label,track(covered,extent,area.title),delta);
    card.title=hex(area.start)+" – "+hex(area.end)+"　查看函数";
    $("group").add(new Option(area.title,area.start));
    card.onclick=()=>{
      $("group").value=String(area.start);
      $("release").value="all";
      $("q").value="";
      state.page=0;
      renderRows();
      location.hash="functions";
      $("group").focus({preventScroll:true});
    };
    $("areas").append(card);
  }
  const labels={"jp":"原盘 · 完整播放","jp-cross":"原盘 · 按 ×","jp-start":"原盘 · 按 Start"};
  const titleOf=r=>labels[r.case]||"v4 · TWP"+r.case.padStart(4,"0");
  routes.forEach((r,i)=>$("scope").add(new Option(titleOf(r),"row-"+i)));
  const [lo,hi] = windows.core;
  const pos = addr => 100*(Number(addr)-lo)/(hi-lo)+"%";
  for (const f of registry.values()) {
    const seg = el("i");
    if(platform[f.pc])seg.className="platform";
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
  let selected=40;
  const {queues,positions}=SP_PROGRESS;
  function addQueueLinks(target,kind,op,pc) {
    const n=queues.filter(r=>r.queue===kind&&r.code===op).length;
    const items=el("div",undefined,"links queue-links");
    items.append(link("入队来源 "+n+" 处","#queues-"+kind+"-"+op));
    if(queues.some(r=>r.owner===pc))items.append(link("写入指令","#queues-owner-"+pc.slice(2)));
    if(kind==="world"&&[40,42,43,44,46].includes(op))items.append(link("坐标计算","#positions"));
    target.append(items);
  }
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
    bottom.append(row(el("span",stage?"函数入口":"断言地址"),stage?addressLink(stage.entry):el("code",hex(0x30ebd0))));
    if(stage) {
      bottom.append(row(el("span","跳转位置"),el("code",hex(stage.label))));
      bottom.append(row(el("span","所选追踪命中"),el("b",fmt(hits(stage))+" 次")));
    }
    bottom.append(row(source,el("code",stage?fmt(rows.find(r=>r.pc===stage.entry).size)+" B":"分派器")));
    marker.style.left=pos(stage?stage.entry:0x30ebd0);
    detail.replaceChildren(top,el("h3",title),el("div",f?f.name:"stage_"+zn(op),"symbol"),el("p",desc),bottom);
    if(stage)addQueueLinks(detail,"world",op,stage.entry);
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
  renderStages();
  const sceneNames=[
    "空闲","解析场景资源","请求场景资源","选择三机组合资源","载入组合演出","请求成员资源","解析成员资源",
    "请求标准特写","装入标准特写","请求目标附加资源","装入目标附加资源","清除演出部件","清除场景资源",
    "立即启动部件","延迟启动部件","等待世界阶段","准备演出指令","等待演出指令","请求分屏特写","装入分屏特写",
    "挂接分屏部件","等待分屏部件释放","请求角色数据","解析角色数据","编排标准演出","编排分屏演出",
    "请求资源组","等待资源组","启动辅助节点","等待辅助节点","推进部件","保持结束状态","等待计时","应用机体状态"
  ];
  const sceneText={
    1:"读取资源头。标志位 0x40000 写入图层 +1874，控制标准特写是否加载。",
    2:"按图层资源编号查两项相邻文件偏移，向场景缓冲区请求对应长度的数据。",
    3:"用随机值从三项资源中选一项，读取到场景层的首个数据块。",
    4:"组合演出载入后清零 +1873 至 +1877。后续即使有角色特写编号，命令 7 也会跳过加载。",
    7:"读取图层 +1874。值为零时直接跳过命令 8。否则用角色编号加上 +1875 的偏移，发起标准特写读取。",
    8:"等待读取完成后把特写存到资源组 7，并按文件标志绑定纹理。",
    11:"释放主部件和附加部件。处理主部件时同时清除场景活动标志。",
    12:"清空三份成员数据、场景和两类附加资源。释放已挂接的部件后继续。",
    13:"以零延迟启动场景主部件。与命令 14 共用同一初始化函数。",
    14:"用延迟值 30 调用同一初始化函数。这条路径需与实际计时单位分开判断。",
    15:"与 30、31 共用空处理函数。世界脚本可在下一次分派时识别特写结束。",
    17:"图层的演出队列不再忙碌，或进入快进时，推进当前指令。",
    18:"按命令参数请求分屏特写资源，使用独立的偏移表与缓冲指针。",
    19:"装入资源组 8。两侧按层号分配不同纹理槽。",
    20:"尝试把资源组 8 的部件挂到场景层上，写入层号和父节点。",
    21:"附加部件指针清空后才推进场景命令。",
    24:"由世界阶段 11 排入，在标准特写加载之前执行。按行动顺序建立双方的发言人列表，依次请求台词，最后将场景指令游标加一。",
    25:"世界阶段 12 排入。主目标单独记录，其余目标顺序填入成员表。未锁定时按队伍类型选择 4 或 5，交换目标时还会追加 25。这些编号属于演出队列。",
    28:"读取图层 +1882 的锁定值，减一后按表设置两个图元的贴图坐标与宽度，计时从状态 1 开始。",
    29:"等待辅助节点的三个计时阶段结束。时长为 10、40、10 次有效更新，暂停计时期间保持当前状态。",
    30:"与 15、31 共用空处理函数。场景主循环会更新主部件，完成后使指令位置前进一格。",
    31:"场景主循环仍会更新部件，保持指令位置不变，供上层脚本等待和交接。",
    32:"正数时按计时锁递减。归零后置为 −1 并推进指令。",
    33:"两侧各扫四个槽。行动方比较机体 +10，对侧比较 +268。层号相符、槽位有效且已绑定动画时，写入状态 6。"
  };
  const {commands,cutins}=SP_PROGRESS;
  const sceneButtons=[];
  let currentOp=7;
  for(const option of $("scope").options) $("scene-scope").add(new Option(option.text,option.value));
  function inScope(i){
    const v=$("scene-scope").value;
    return v==="all"||v===routes[i].disc||v==="row-"+i;
  }
  function showScene(op){
    currentOp=op;
    sceneButtons.forEach((b,i)=>b.setAttribute("aria-pressed",String(i===op)));
    const cmd=commands[op], f=rows.find(r=>r.pc===cmd.entry);
    const top=row(el("b","CMD "+zn(op),"mono"),el("span",f.step?"已匹配 · "+f.step:"待还原","badge"+(f.step?"":" pending")));
    const stats=el("div",undefined,"stats");
    stats.append(row(el("span","函数入口"),addressLink(cmd.entry)));
    stats.append(row(el("span","所选追踪命中"),el("b",fmt(sum(cmd.hits.filter((_,i)=>inScope(i))))+" 次")));
    stats.append(row(f.src?link(f.src.split("/").pop()+" ↗",f.src):el("span","待还原"),el("code",fmt(f.size)+" B")));
    const desc=sceneText[op]||"由场景主循环根据当前指令编号调用。命中次数包含等待中的重复进入。";
    $("command-detail").replaceChildren(top,el("h3",sceneNames[op]),el("div",f.step?f.name:"","symbol"),el("p",desc),stats);
    addQueueLinks($("command-detail"),"scene",op,cmd.entry);
  }
  for(const cmd of commands){
    const btn=el("button",zn(cmd.op),"tile");
    btn.onclick=()=>showScene(cmd.op);
    $("commands").append(btn);
    sceneButtons.push(btn);
  }
  function renderScene(){
    let total=0,seen=0;
    for(const cmd of commands){
      const btn=sceneButtons[cmd.op], n=sum(cmd.hits.filter((_,i)=>inScope(i)));
      total+=n;
      if(n)seen++;
      btn.className="tile"+(registry.has(cmd.entry)?" yes":"")+(n?" seen":"");
      btn.title="命令 "+cmd.op+" · "+sceneNames[cmd.op]+" · "+hex(cmd.entry)+" · "+fmt(n)+" 次";
      btn.setAttribute("aria-label",btn.title);
    }
    const val=k=>sum(cutins.filter((_,i)=>inScope(i)).map(r=>r[k]));
    $("scene-summary").replaceChildren(
      el("span","分派 "+fmt(total)+" 次"),el("span","命中命令 "+seen+" / 34"),el("span","已匹配入口 "+sceneTotal+" / 32")
    );
    $("cutin-note").replaceChildren(
      el("b","标准特写　排队 "+val("queued7")+" 次，跳过 "+val("skipped7")+" 次，挂接 "+val("bound7")+" 次"),
      el("span","分屏特写　排队 "+val("queued18")+" 次，挂接 "+val("bound8")+" 次")
    );
    showScene(currentOp);
  }
  $("scope").onchange=()=>{ $("scene-scope").value=$("scope").value;renderStages();renderScene(); };
  $("scene-scope").onchange=()=>{ $("scope").value=$("scene-scope").value;renderStages();renderScene(); };
  renderScene();
  const layouts=["单层","单层 · 行动类型 1","双层 · 上","双层 · 下","阶段 41 · 第二层"];
  for(const v of SP_PROGRESS.views){
    const r=el("tr"), name=el("th",v.index+"　"+layouts[v.index]);
    name.scope="row";
    r.append(name);
    const values=[v.top+" – "+v.bottom,v.shift,Math.round(v.scale*100)+"%",v.x0+" – "+v.x1,v.y0+" – "+v.y1];
    values.forEach((value,i)=>{
      const cell=el("td",value);
      cell.dataset.caption=$("views").querySelectorAll("thead th")[i+1].textContent;
      if(i===0){
        const slice=el("span",undefined,"slice"), band=el("i");
        slice.setAttribute("aria-hidden","true");
        band.style.top=v.top/224*100+"%";
        band.style.height=(v.bottom+1-v.top)/224*100+"%";
        slice.append(band);
        cell.prepend(slice);
      }
      r.append(cell);
    });
    $("view-rows").append(r);
  }
  const stateNotes=[
    ["空闲","这一分支直接返回。需要装入机体时，由世界脚本把状态改为 2。"],
    ["等待请求","与状态 4 共用处理函数。世界脚本可以在状态 0 或 1 下发起装入。"],
    ["请求资源","从机体资料中取资源编号，按标记选缓冲区，提交异步读取，随后进入状态 3。"],
    ["装入机体","等待读取完成。初始横坐标取资源头第 8 字节乘 8，再按阵营取正负。保存影子尺寸，按 +273 决定是否立即挂接，随后进入 4。"],
    ["保持姿态","与状态 1 共用空处理函数。场景仍可绘制已经挂接的机体，世界脚本也会检查机体是否就绪。"],
    ["移动","此分支只在动画指针为空时回到 4。真正的位移由场景绘制推进。移动完成后将目标变换复制到当前变换，再回到 4。"],
    ["释放","释放动画并断开影子，随后进入状态 0。机体绘制遇到状态 6 会提前退出。"],
    ["挂接动画","为已装入的机体分配动画部件和影子，二者都使用机体变换。影子使用暂存的宽高，深度设为 −32，随后进入 4。"]
  ];
  function showActor(index){
    const {entry}=SP_PROGRESS.actors[index], f=registry.get(entry);
    const [title,body]=stateNotes[index];
    for(const [i,b] of [...$("actor-states").children].entries()){
      b.setAttribute("aria-pressed",i===index?"true":"false");
    }
    const foot=row(addressLink(entry),el("span",f.name,"mono"));
    $("actor-detail").replaceChildren(el("h3","状态 "+index+" · "+title),el("p",body),foot);
  }
  stateNotes.forEach(([title],index)=>{
    const button=el("button");
    button.append(el("span",zn(index)),title);
    button.onclick=()=>showActor(index);
    $("actor-states").append(button);
  });
  showActor(5);
  const childNotes={
    "128,129":["机体","先校验行动方和成员标记。合成后将 192 字节变换写到机体 +480，供后续切层读取。震动会先修改局部位置。"],
    "1":["嵌套动画","按命令挂接、替换或释放部件。若子动画仍在等待，当前层这一帧的时间增量为零。"],
    "133":["对白","命令 9 可等待对白结束。此分支处理台词和时间，不执行图元矩阵合成。"],
    "130,131":["影子","先计算影子节点的变换，再推进挂接的影子对象。影子的透明度和提交条件由另一函数控制。"],
    "132":["背景","场景启用时用 X 除以 256 参与视野测量。前后两张背景使用逆视图变换，深度分别为 −500 和 Z 加 400。"],
    "default":["普通图元","其余类型进入默认分支。完成插值、合成和纹理组写入后，将图元放入深度队列。"]
  };
  const childFlag=$("child-bit");
  let activeKind;
  function showKind(item){
    activeKind=item;
    const [title,body]=childNotes[item.types];
    const hasPose=!!item.parent;
    childFlag.disabled=!hasPose;
    const source=childFlag.checked?"场景对象 +1056":"父节点 +32";
    const site=childFlag.checked?item.scene:item.parent;
    const foot=row(link("查看子节点函数",bodyLink(0x300800)));
    if(hasPose)foot.append(link("矩阵合成 "+hex(site),bodyLink(0x2f4c20)));
    $("child-detail").replaceChildren(el("span","分支 "+hex(item.entry),"mono"),
      el("h3",title+" · "+(hasPose?source:"无矩阵合成")),el("p",body),foot);
    [...$("child-kinds").children].forEach((b,i)=>{
      b.setAttribute("aria-pressed",String(SP_PROGRESS.childRoutes[i]===item));
    });
  }
  for(const item of SP_PROGRESS.childRoutes){
    const b=el("button");
    b.append(el("span",item.types==="default"?"默认":item.types.replace(","," / ")),childNotes[item.types][0]);
    b.onclick=()=>showKind(item);
    $("child-kinds").append(b);
  }
  childFlag.onchange=()=>showKind(activeKind);
  showKind(SP_PROGRESS.childRoutes[0]);
  $("cutin-count").textContent=fmt(sum(cutins.map(r=>r.ticks)))+" 次分派";
  cutins.forEach((r,i)=>{
    const tr=el("tr");
    [titleOf(routes[i]),r.queued7,r.skipped7,r.bound7,r.bound8].forEach(x=>tr.append(el("td",x)));
    $("cutin-list").append(tr);
  });
  function inspectStep(step){
    $("release").value=step;
    $("group").value="all";
    $("q").value="";
    state.page=0;
    renderRows();
    location.hash="functions";
  }
  for (const item of history){
    const added=rows.filter(f=>f.step===item.step);
    const r=el(added.length?"button":"div");
    r.append(row(el("b",item.step,"mono"),el("span",fmt(item.battleCount)+" 个函数　"+fmt(item.core)+" 字节")));
    r.append(track(item.core,totalBytes,item.step+" 战斗代码累计"));
    $("history").append(r);
    if(added.length){
      $("release").add(new Option(item.step,item.step));
      r.title="查看 "+item.step+" 新增的 "+added.length+" 个战斗函数";
      r.onclick=()=>inspectStep(item.step);
    } else r.title="此批未新增战斗区间内的函数";
  }
  const state={key:"pc",order:1,page:0}, pageSize=10;
  const filters=[$("q"),$("group"),$("release")];
  function renderRows(){
    const [query,group,step]=filters.map(el=>el.value.trim());
    const q=query.toLowerCase().replace(/^0x0*/,"");
    const filtered=rows.filter(f=>{
      if(step!=="all"&&f.step!==step)return false;
      if(group==="handler"&&!opIndex.has(f.pc))return false;
      if(group==="scene"&&!f.scene.length)return false;
      if(group==="portable"&&(!f.step||platform[f.pc]))return false;
      if(group==="platform"&&!platform[f.pc])return false;
      if(group==="vector"&&!build.vu[f.pc])return false;
      if(Number(group)&&f.area.start!==Number(group))return false;
      const op=opIndex.get(f.pc);
      const search=[f.name,hex(f.pc),f.src.split("/").pop(),f.step,f.area.title,names[op]?.[0],op!==undefined?"op "+zn(op):"",...f.scene.map(k=>"scene "+zn(k)+" "+sceneNames[k])];
      return search.join(" ").toLowerCase().includes(q);
    });
    filtered.sort((a,b)=>state.order*(state.key==="size"?a.size-b.size:a[state.key].localeCompare(b[state.key]))|| Number(a.pc)-Number(b.pc));
    const start=state.page*pageSize, end=Math.min(filtered.length,start+pageSize);
    $("rows").replaceChildren();
    for(const f of filtered.slice(start,end)){
      const tr=el("tr");
      const id=el("td");
      id.append(addressLink(f.pc));
      const title=el("td"), file=el("td",undefined,"unit");
      if(f.src){
        const a=link(f.name,f.src);
        a.className="mono";
        title.append(a);
        if(platform[f.pc])title.append(el("span",platform[f.pc],"kind"));
        file.append(link(f.src.split("/").pop(),f.src));
      }else{
        title.textContent=f.name==="待还原"?"—":f.name;
        file.textContent=f.area.title;
        tr.className="unmatched";
      }
      tr.append(id,title,el("td",fmt(f.size),"num mono"),file,el("td",f.step||"待还原","mono"));
      $("rows").append(tr);
    }
    if(!filtered.length){
      const cell=el("td","没有符合筛选条件的战斗函数。");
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
  const nodes=SP_PROGRESS.nodes;
  const totals=key=>sum(nodes.map(r=>r[key]));
  $("node-count").textContent=nodes.length+" 条路径 · "+fmt(totals("input"))+" 次输入检查";
  for(const r of nodes){
    const tr=el("tr");
    const caption={"jp":"完整播放","jp-circle":"按住 ○ "+r.circle+" 帧","jp-cross":"按 ×","jp-start":"按 Start"};
    [caption[r.case],fmt(r.input),fmt(r.locked),fmt(r.upload),"+"+r.returned].forEach(x=>tr.append(el("td",x)));
    $("node-list").append(tr);
  }
  $("node-note").textContent="按住 ○ 后提前 "+(nodes[0].returned-nodes[1].returned)+" 帧返回。"+
    "共核对 "+totals("staged")+" 次入场变换和 "+totals("ready")+" 次直接就绪。"+
    "影子初始化中，"+totals("actorShadows")+" 次挂在机体上，"+totals("otherShadows")+" 次挂在其他对象上。";
  $("method").append(el("p","战斗引擎按 "+hex(lo)+" 至 "+hex(hi)+" 统计，右端不含。剔除 "+fmt(hi-lo-totalBytes)+" 字节填充后得到 "+fmt(totalBytes)+" 字节。以返回指令或尾调用及其延迟槽划定函数末尾，逐一核对直接跳转或回调入口。"));
  $("method").append(el("p","联合构建中的 "+functions.length+" 个函数包含 "+(functions.length-registry.size)+" 个范围外函数。已核对 "+build.objects+" 个目标文件、"+SP_PROGRESS.spans+" 段连续代码和 "+SP_PROGRESS.tables+" 段表数据。"));
  $("method").append(el("p","纯 C / C++ 与调用 EE 块传送或 VU0 向量辅助函数的源码分开统计。后者保留主机标量实现，字节核验只用 EE 构建。原盘 VU0 筛选按 COP2、LQC2、SQC2 指令识别，是平台辅助代码中的一部分。"));
  const byPc=new Map(rows.map(f=>[f.pc,f]));
  const demos=SP_PROGRESS.demos, indexedLists=Object.values(demos.lists);
  const phaseLabels=["配置 0","配置 1","普通鉴赏","标题待机","战斗剧场"];
  const phaseKeys=["mode0","mode1","viewer","op0","st0"];
  const phaseTotals=k=>sum(indexedLists.map(r=>r[k]));
  const liveIndexed=sum(Object.values(demos.live).map(r=>r.decoded));
  $("phase-count").textContent="5 种模式 · "+fmt(phaseTotals("records"))+" 段索引演出";
  $("demo-total").textContent="OP 与 ST 共 "+indexedLists.length+" 组，"+fmt(phaseTotals("records"))+" 段、"+
    fmt(phaseTotals("actions"))+" 条行动。全部按原盘指令离线复算。另有 "+fmt(phaseTotals("native"))+
    " 段通过两档 Clang 编译的 C 函数对照，主机测试排除了第四目标跨槽的 1 段。ARMSX2 已核对 "+liveIndexed+" 段索引演出的内存。";
  const phaseButtons=phaseLabels.map((label,i)=>{
    const b=el("button");
    b.append(el("span","MODE "+i),label);
    b.onclick=()=>{location.hash="phases-"+phaseKeys[i];};
    $("phase-tabs").append(b);
    return b;
  });
  $("demo-list").onchange=()=>{location.hash="phases-"+$("demo-list").value.toLowerCase();};
  function showPhase(key){
    const id=key.toUpperCase();
    const list=demos.lists[id], mode=list?(list.kind==="OP"?3:4):key==="mode0"?0:key==="mode1"?1:2;
    const receipt=demos.live[list?id:phaseKeys[mode]];
    const flags=demos.modes[mode];
    phaseButtons.forEach((b,i)=>b.setAttribute("aria-pressed",String(i===mode)));
    $("demo-picker").hidden=!list;
    if(list){
      const s=$("demo-list");
      s.replaceChildren();
      for(const r of indexedLists.filter(x=>x.kind===list.kind))
        s.add(new Option(zn(r.slot+1)+"　"+r.title,r.kind+r.slot));
      s.value=id;
      $("demo-id").textContent=list.kind+" · 索引 "+list.slot;
    }
    const chain=[[0x2e9df0,"绑定战斗"]];
    if(list)chain.push([0x2e95d0,"等待读取"]);
    chain.push([0x2e9670,"准备演出"]);
    if(list)chain.push([0x2e9170,"解码记录"]);
    chain.push([0x30d8f0,"生成回合"],[0x30e190,"开场"],[0x2e9c10,"播放与退出"]);
    $("phase-path").replaceChildren(...chain.map(([pc,label])=>{
      const a=link(label,bodyLink(pc));
      if([0x2e95d0,0x2e9670,0x2e9c10].includes(pc))a.className="callback";
      a.append(el("small",hex(pc)));
      return a;
    }));
    $("phase-name").textContent=list?list.title+" · "+list.records+" 段":phaseLabels[mode]+" · 直接读取战斗资料";
    $("phase-flags").replaceChildren(...[[0,"重算反应"],[1,"目标提示"],[4,"信息框底图"],[6,"头像"]].map(([i,label])=>
      el("span",label+(flags[i]?" 开":" 关"),flags[i]?"on":"")));
    let src=list?"离线解析了 "+list.actions+" 条行动、"+list.pilots+" 条驾驶员记录。其中 "+list.wide+" 条行动设置广域标志，"+
      list.multi+" 条按对方队伍人数展开目标。":"无需等待索引文件。开场后主循环每帧返回一个状态，播放回调负责清理和通知上层。";
    if(list?.zero)src+=" 第 16 段的第二条行动没有写入新来源，保留原来的 64 字节，来源计数仍为 1。";
    if(list?.four)src+=" 第 21 段第一条行动的第四目标写到了分屏槽。回合表里的成员号 3 又覆盖了目标计数 4。";
    $("phase-source").textContent=src;
    $("phase-badge").textContent=receipt?"ARMSX2 · 日版 SP 原盘":"静态核对";
    $("phase-actual").textContent=receipt?(list?
      "等待回调 "+receipt.waits+" 次，完整核对 "+receipt.records+" 段的解码、回合表和索引回填。续播 "+receipt.again+" 次，列表结束返回 "+receipt.result+"。":
      "普通鉴赏即时档按下取消键后，主循环返回 1。执行世界与渲染资源清理，播放回调同帧返回 1。"):
      (list?"本组仅有离线记录。":"原盘配置表和模式选择函数均已字节匹配，此模式尚未加入回调实测。");
    $("phase-exit").textContent=list?"主循环返回 1 时判断下一段。逐段前进或后退越界时返回 2，大步跳转停在首尾。":
      "配置开关决定哪些路径可以执行。各图层另有独立的显示条件。";
  }
  const sprites=SP_PROGRESS.sprites;
  const spriteNames={7:"高达 X",15:"创圣的大天使",16:"交响诗篇",17:"超时空世纪",19:"超重神",21:"战斗精选 1"};
  const spriteFilter=$("sprite-scope"),spriteChoices=new Map(),spriteFrame=$("sprite-frame");
  const spriteAxis={"-":"单色",x:"横向渐变",y:"纵向渐变"};
  const spriteKinds=["四点","前半","后半","矩形"];
  const spriteLabel=b=>(b.texture?"贴图":"无纹理")+" · "+spriteAxis[b.axis];
  const packetGrid=$("sprite-cells");
  spriteFilter.add(new Option("全部实测组","all"));
  for(const run of sprites.live)spriteFilter.add(new Option(spriteNames[run.slot]+"　ST "+run.slot,run.slot));
  for(const heading of ["模式","前半","后半","四点","矩形"])packetGrid.append(el("span",heading));
  for(const texture of [1,0])for(const axis of ["-","x","y"]){
    const subset=sprites.branches.filter(b=>b.texture===texture && b.axis===axis);
    const label=el("div");
    label.append(el("b",texture?"贴图":"无纹理"),el("span",spriteAxis[axis]));
    packetGrid.append(label);
    for(const kind of [1,2,0,3]){
      const b=subset.find(x=>x.kind===kind);
      if(!b){packetGrid.append(el("span","—"));continue;}
      const button=el("button");
      button.onclick=()=>pickSprite(b.pc);
      spriteChoices.set(b.pc,button);
      packetGrid.append(button);
    }
  }
  let currentSprite="0x2fb7c0";
  function showSprite(pc,scope){
    const b=sprites.branches.find(x=>x.pc===pc)||sprites.branches.find(x=>x.kind===3);
    currentSprite=b.pc;
    spriteFilter.value=sprites.live.some(row=>String(row.slot)===scope)?scope:"all";
    const samples=sprites.live.filter(r=>spriteFilter.value==="all"||String(r.slot)===spriteFilter.value);
    const count=branch=>sum(samples.map(x=>x.paths[branch.pc]||0));
    $("sprite-totals").textContent=fmt(sum(samples.map(s=>s.calls)))+" 次绘制 · "+
      sprites.branches.filter(item=>count(item)).length+" / 19 条分支 · "+
      fmt(sum(samples.map(s=>s.size)))+" 字节一致";
    for(const item of sprites.branches){
      const btn=spriteChoices.get(item.pc);
      const n=count(item);
      btn.textContent=n?fmt(n):"仅离线";
      btn.className=n?"observed":"";
      btn.setAttribute("aria-pressed",String(b===item));
      btn.title=spriteLabel(item)+" · "+spriteKinds[item.kind]+" · "+hex(item.pc);
      btn.setAttribute("aria-label",btn.title+" · "+(n?fmt(n)+" 次":"仅离线"));
    }
    const order=b.order.split("").map(Number);
    $("sprite-pc").textContent=hex(b.pc);
    $("sprite-vu").textContent=b.vu?"VU0 · "+b.vu+" 条指令":"标量转换";
    $("sprite-kind").textContent=spriteLabel(b)+" · "+spriteKinds[b.kind];
    const coords=["53,22","227,22","53,116","227,116"];
    const fill=$("sprite-fill"),dots=$("sprite-dots");
    fill.setAttribute("d","M"+(order.length===3?order:[0,1,3,2]).map(i=>coords[i]).join(" L")+" Z");
    fill.setAttribute("fill",b.axis==="-"?"#acdace":"url(#color-"+b.axis+")");
    $("sprite-line").setAttribute("points",order.map(i=>coords[i]).join(" "));
    dots.replaceChildren();
    for(const [i,point] of coords.entries()){
      const [x,y]=point.split(",");
      const svg="http://www.w3.org/2000/svg";
      const circle=document.createElementNS(svg,"circle"),num=document.createElementNS(svg,"text");
      circle.setAttribute("cx",x);circle.setAttribute("cy",y);circle.setAttribute("r",11);
      circle.setAttribute("fill",order.includes(i)?"#065b4e":"#fff");circle.setAttribute("stroke","#065b4e");
      num.setAttribute("x",x);num.setAttribute("y",Number(y)+4);
      num.setAttribute("text-anchor","middle");num.setAttribute("fill",order.includes(i)?"white":"#065b4e");
      num.textContent=i;dots.append(circle,num);
    }
    $("sprite-order").textContent="提交顺序　"+order.join(" → ");
    $("sprite-note").textContent=b.kind===3?"只提交对角两点。虚线连接提交点，实际覆盖整个矩形。":
      b.kind?"只画一个三角形，轮廓外的另一半不提交。":
      "四个顶点组成两个三角形。"+(b.axis==="x"?"横向渐变会交换中间两个点。":"");
    $("sprite-matches").replaceChildren(row(el("span","离线组合"),el("b",fmt(b.calls)+" 组")),
      row(el("span","本组 ARMSX2"),el("b",count(b)?fmt(count(b))+" 次":"未观察到")));
  }
  function pickSprite(pc){
    showSprite(pc,spriteFilter.value);
    previousSection="#sprites-"+currentSprite.slice(2)+(spriteFilter.value==="all"?"":"-"+spriteFilter.value);
    window.history.replaceState(null,"",location.pathname+location.search+previousSection);
  }
  spriteFilter.onchange=()=>pickSprite(currentSprite);
  for(const c of sprites.changes)spriteFrame.add(new Option("第 "+fmt(c.frame)+" 帧",c.frame));
  function showRounding(){
    const c=sprites.changes[spriteFrame.selectedIndex];
    $("sprite-address").textContent="ST "+c.slot+" · 图元 "+hex(c.address);
    for(const [id,label,x,y] of [
      ["nearest","主机对照　/　舍入到最近值",c.nearest0,c.nearest2],
      ["toward-zero","原版实测与 C 复算　/　向零舍入",c.x0,c.x2]
    ]){
      const box=$(id);
      box.replaceChildren(el("div",label,"kicker"),el("h3",x===y?"两点矩形 · 240 字节":"四点三角带 · 304 字节"),
        row(el("span","左上 X"),el("code",String(x))),row(el("span","左下 X"),el("code",String(y))),
        row(el("b","差值"),el("code",String(Math.abs(x-y)))));
    }
  }
  spriteFrame.onchange=showRounding;
  showRounding();
  showSprite(currentSprite,"all");
  const tileMaps=SP_PROGRESS.tiles.maps, mapPicker=$("map-picker"), mapFilter=$("map-filter");
  const mapId=i=>"TBG "+String(i).padStart(3,"0");
  const selectedMaps=()=>tileMaps.filter(m=>({
    all:true,more:m.wide>m.normal,same:m.layers && m.wide===m.normal,alias:m.overlap,empty:!m.layers
  })[mapFilter.value]);
  function showMap(id){
    const m=tileMaps[id] || tileMaps[38];
    let choices=selectedMaps();
    if(!choices.includes(m)){mapFilter.value="all";choices=tileMaps;}
    mapPicker.replaceChildren(...choices.map(x=>new Option(mapId(x.slot),x.slot)));
    mapPicker.value=m.slot;
    $("map-prev").disabled=mapPicker.selectedIndex===0;
    $("map-next").disabled=mapPicker.selectedIndex===choices.length-1;
    $("map-total").textContent=choices.length+" 个区段";
    $("map-title").textContent=mapId(m.slot)+(m.layers?"　"+m.layers+" 层 · "+fmt(m.whole)+" 格":"　无地图");
    const checks=$("map-checks");
    const views=[["整张地图",m.whole],["水平 ±160",m.normal],["水平 ±214",m.wide],["旋转与滚动",m.turned]];
    checks.replaceChildren();
    if(m.layers){
      for(const [label,n] of views){
        checks.append(row(el("span",label),track(n,Math.max(m.whole,m.turned),label),el("b",fmt(n))));
      }
      $("map-widths").textContent="水平放宽后增加 "+(m.wide-m.normal)+" 块。各层宽度分布为 "+
        m.widths.map(([w,n])=>w+" × "+n+" 层").join("、")+"。";
    }else $("map-widths").textContent=m.slot===88?"偏移表中地图首尾指针相同，无数据可读。":"地图区仅有 16 个零字节，图层数为 0。";
    const events=SP_PROGRESS.tiles.live.filter(r=>r.background===m.slot);
    $("map-live-heading").textContent=events.length?fmt(sum(events.map(t=>t.packet)))+" 字节绘制指令一致":"未采集该背景的绘制指令";
    const live=$("map-live");
    live.replaceChildren(...events.map(t=>el("p","战斗精选 "+(t.slot-20)+" · 第 "+(t.record+1)+" 段 · 第 "+fmt(t.frame)+" 帧。X 范围 "+
      t.left+" 至 "+t.right+"，前后两次分别提交 "+t.opening+" 和 "+t.closing+" 块，包含 "+t.overlap+" 个跨表图块。")));
    if(!events.length)live.append(el("p","目前实测了背景 37 和 38。其余区段只有离线记录。"));
    else live.append(el("p","以上记录中，背景和精灵共查询显存页 "+fmt(sum(events.map(t=>t.hit+t.miss)))+" 次，其中 "+
      sum(events.map(t=>t.miss))+" 次需要上传。选页函数在 RE1-S 完成字节匹配。"));
  }
  function pickMap(id){
    if(location.hash==="#tiles-"+id)showMap(id);
    else location.hash="tiles-"+id;
  }
  mapPicker.onchange=()=>pickMap(Number(mapPicker.value));
  mapFilter.onchange=()=>pickMap(selectedMaps()[0].slot);
  $("map-prev").onclick=()=>pickMap(selectedMaps()[mapPicker.selectedIndex-1].slot);
  $("map-next").onclick=()=>pickMap(selectedMaps()[mapPicker.selectedIndex+1].slot);
  showMap(38);
  const meterData=SP_PROGRESS.meters;
  const meterLabels=["底板转入","停留","数值条展开","标记淡出","数值变化","保持结果","底板转出"];
  const meterRange=$("meter-step"), meterNames=["HP","EN"];
  const phases=meterLabels.map((label,i)=>{
    const b=el("button",label);
    b.prepend(el("span",zn(i+1)+" · "+meterData.ticks[i]+" 步"));
    b.onclick=()=>showMeters(sum(meterData.ticks.slice(0,i)));
    $("meter-phases").append(b);
    return b;
  });
  const meterFields=[[5000,4800,300],[200,50,20]].map((values,k)=>{
    const line=el("div",undefined,"meter-fields");
    line.append(el("b",meterNames[k]));
    $("meter-inputs").append(line);
    return values.map((value,i)=>{
      const input=el("input");
      input.type="number";
      input.min=i===0?1:0;
      input.max=999999;
      input.defaultValue=value;
      input.setAttribute("aria-label",meterNames[k]+[" 上限"," 受击前"," 受击后"][i]);
      input.oninput=()=>showMeters();
      line.append(input);
      return input;
    });
  });
  function showMeters(step=Number(meterRange.value)){
    meterRange.value=step;
    $("meter-prev").disabled=step<=0;
    $("meter-next").disabled=step>=Number(meterRange.max);
    $("meter-at").textContent=step+" / "+meterRange.max;
    const input=meterFields.map(line=>line.map(e=>e.valueAsNumber));
    const valid=meterFields.flat().every(e=>e.value!=="" && e.validity.valid) &&
      input.every(([max,from,to])=>Math.max(from,to)<=max);
    const r=meterStep(meterData,step,valid?input:[]);
    const pose=meterData.poses[Number($("meter-slot").value)];
    const y=meterData.offsets[Number($("meter-offset").value)][0];
    phases.forEach((b,i)=>b.setAttribute("aria-pressed",String(i+1===r.state)));
    $("meter-heading").textContent=meterLabels[r.state-1]+" · 阶段内第 "+(r.time+1)+" 步";
    $("meter-transform").textContent="底板绕 (164, "+y+") 旋转 "+(r.turn*pose[6]*180/Math.PI).toFixed(1)+
      "°。头像和数值条的局部原点为 ("+pose[7]+", "+(y+pose[8])+")。";
    $("meter-shake").textContent="头像读取标志 "+Number(r.shake)+(r.shake?"，Y 加上 −7 至 +8 的随机偏移。":"，不附加随机偏移。")+
      (r.state>=3?"随后数值层写入 "+Number(r.ready)+"。":"本步跳过数值层。");
    $("meter-state").textContent=r.state<3?"初始化后条宽仍为 104 和 56。当前未提交 HP、EN。":"数值条纵向缩放为基础值的 "+Math.round(r.scale*100)+"%。";
    const bars=$("meter-bars");
    if(!valid){bars.replaceChildren(el("p","请填入 0 至 999999 的整数。上限须为正，且不小于前后数值。"));return;}
    bars.replaceChildren(...r.bars.map((v,k)=>{
      const style=meterData.styles[k], box=el("div"), title=el("div",undefined,"row");
      const shade=["红","黄","白"][v.color];
      title.append(el("b",meterNames[k]+"　"+(r.state<3?"—":fmt(v.value))),
          el("span",r.state<3?"未提交":v.width+" / "+style[6]+"　"+(v.overflow?style[3]+" 位溢出符号":shade+"色数字")));
      const line=el("div",undefined,"meter-line"), fill=el("i");
      fill.className="m-color-"+v.color;
      fill.style.width=(r.state<3?0:100*v.width/style[6])+"%";
      line.append(fill);
      box.append(title,line);
      return box;
    }));
  }
  meterRange.oninput=$("meter-slot").onchange=$("meter-offset").onchange=()=>showMeters();
  $("meter-prev").onclick=()=>showMeters(Number(meterRange.value)-1);
  $("meter-next").onclick=()=>showMeters(Number(meterRange.value)+1);
  $("meter-reset").onclick=()=>{
    for(const f of meterFields.flat())f.value=f.defaultValue;
    $("meter-slot").value=$("meter-offset").value=0;
    showMeters(50);
  };
  showMeters();
  const plans=SP_PROGRESS.turnPlans;
  $("turn-count").textContent="ARMSX2 · "+plans.length+" 份即时档";
  for(const r of plans)$("turn-case").add(new Option(r.case==="jp"?"日版 SP 原盘":titleOf(r),r.case));
  function showPlan() {
    const r=plans.find(x=>x.case===$("turn-case").value);
    const types=["开场","分屏","普通","结束"];
    $("turn-match").textContent=fmt(r.size)+" B 一致 · "+fmt(r.changed)+" B 有更新";
    $("turn-flow").replaceChildren(...r.kinds.map((kind,i)=>{
      const card=el("div",undefined,"turn-"+kind);
      card.append(el("span",zn(i)+" · "+types[kind]),el("small",hex(0x75dc00+i*468)));
      return card;
    }));
    $("turn-note").textContent=r.actions+" 条输入行动，生成 "+r.kinds.length+" 项。按下启动键后第 "+r.planned+" 帧写完，第 "+r.first+" 帧进入主循环。"+
      "共记录 "+r.sources+" 次行动方消耗计算和 "+r.targets+" 次目标结算。"+
      (r.retained==="-"?"":"分屏结束后，普通回合取目标索引 "+r.retained+"。");
    $("turn-stats").textContent="RE1-N 共比较 "+fmt(sum(plans.map(x=>x.size)))+" 字节。"+
      "其中 "+plans.filter(x=>x.splits).length+" 份含分屏，均走目标索引 1。改取索引 0 的分支有主机边界测试覆盖。"+
      (r.disc==="jp"?"原盘已核代码与联合构建一致。":"v4 已核代码与日版有 "+r.differences+" 处已知差异。");
  }
  $("turn-case").onchange=showPlan;
  showPlan();
  const owners=[...new Set(queues.map(r=>r.owner))];
  const queuesWorld=queues.filter(r=>r.queue==="world").length;
  $("queue-summary").textContent=owners.length+" 个函数 · 世界 "+queuesWorld+" 处 · 场景 "+(queues.length-queuesWorld)+" 处";
  const ownerTitle=pc=>opIndex.has(pc)?"阶段 "+zn(opIndex.get(pc))+"　"+names[opIndex.get(pc)][0]:
    ({"0x30e190":"战斗开场","0x303e60":"场景重置","0x303f00":"重建场景队列","0x3065f0":"场景层初始化"}[pc]||byPc.get(pc).name);
  const opTitle=(q,n)=>(q==="world"?"阶段 ":"命令 ")+zn(n)+"　"+(q==="world"?names[n][0]:sceneNames[n]);
  const qmode=$("queue-mode"), qitem=$("queue-item");
  function renderQueue(mode,id) {
    const opts=mode==="owner"?owners.map(pc=>[pc.slice(2),ownerTitle(pc)+" · "+hex(pc)]):
      (mode==="world"?stages:commands).map(r=>[String(r.op),opTitle(mode,r.op)]);
    if(!opts.some(([v])=>v===id))id=mode==="owner"?"30e190":opts[0][0];
    qmode.value=mode;
    qitem.replaceChildren(...opts.map(([v,text])=>new Option(text,v)));
    qitem.value=id;
    const hits=queues.filter(r=>mode==="owner"?r.owner==="0x"+id:r.queue===mode&&r.code===Number(id));
    $("queue-count").textContent=hits.length+" 个调用点";
    const list=$("queue-list");
    list.replaceChildren();
    if(!hits.length)list.append(el("p","分派表有此入口。原盘中没有找到调用 queue_op 写入此编号的位置。"));
    for(const r of hits) {
      const item=el("div",undefined,"queue-call");
      const dest=link(opTitle(r.queue,r.code),"#queues-"+r.queue+"-"+r.code);
      dest.className=r.queue;
      const who=link(ownerTitle(r.owner),"#queues-owner-"+r.owner.slice(2));
      const pc=link(hex(r.site),bodyLink(r.owner));
      pc.title="查看调用者 "+hex(r.owner);
      const evidence=el("details");
      evidence.append(el("summary",r.bytes+" B · 参数"),el("p","队列指针 "+hex(r.pointer)+"（+"+r.displacement+"）　编号 "+hex(r.code_pc)+"　长度 "+hex(r.size_pc)));
      item.append(pc,who,dest,evidence);
      list.append(item);
    }
  }
  function changeQueue(mode,id) {
    renderQueue(mode,id);
    previousSection="#queues-"+mode+"-"+qitem.value;
    window.history.replaceState(null,"",location.pathname+location.search+previousSection);
  }
  qmode.onchange=()=>changeQueue(qmode.value);
  qitem.onchange=()=>changeQueue(qmode.value,qitem.value);
  renderQueue("owner","30e190");

  for(const p of positions){
    const r=el("tr");
    for(const cell of [p.index,hex(p.address),p.x,p.y,p.z,p.scale.toFixed(2)])r.append(el("td",cell));
    $("position-rows").append(r);
  }
  function updatePositions(){
    const d=Number($("actor-byte").value)*8, sign=$("attacker").value==="0"?1:-1;
    const [off,first]=positions;
    const num=x=>x>0?"+"+x:x<0?"−"+Math.abs(x):"0";
    $("actor-distance").value=$("actor-byte").value+" × 8 = "+d;
    const paths=[
      ["装入 · 行动方","0x302b70","当前 +752",num(sign*d)],
      ["40 · 行动方首槽","0x30b470","待机 +944",num(sign*first.x)],
      ["40 · 行动方其余有效槽","0x30b470","待机 +944",num(sign*d)],
      ["40 · 对侧四槽","0x30b470","0x30B748 → 0x30B74C",num(-sign*d)+" → "+num(off.x)],
      ["42 · 分屏中未挂动画的目标¹","0x30d090","当前 +752",num(-sign*first.x)],
      ["43、44 · 两个标志均为 0","0x30bc90","当前 +752",num(-sign*d*1.25)],
      ["43、44 · 其余情况","0x30b9a0","当前 +752",num(-sign*first.x)],
      ["46 · 两个标志均为 0","0x30c140","当前 +752",num(-sign*d)]
    ];
    $("position-paths").replaceChildren(...paths.map(([label,pc,detail,x])=>{
      const line=el("div");
      line.append(link(label,bodyLink(pc)),el("span",detail),el("b",x,"mono"));
      return line;
    }));
  }
  $("attacker").onchange=updatePositions;
  $("actor-byte").oninput=updatePositions;
  updatePositions();
  const incoming=new Map(rows.map(f=>[f.pc,new Map()]));
  const outgoing=new Map(rows.map(f=>[f.pc,new Map()]));
  function addSite(map,pc,site){
    if(!map.has(pc))map.set(pc,[]);
    map.get(pc).push(site);
  }
  for(const f of rows){
    for(const [target,offset,op] of f.calls){
      const site=hex(Number(f.pc)+offset)+" "+op.toUpperCase();
      addSite(incoming.get(target),f.pc,site);
      addSite(outgoing.get(f.pc),target,site);
    }
  }
  const siteCount=sum(rows.map(f=>f.calls.length));
  const pairCount=sum([...outgoing.values()].map(m=>m.size));
  const {roots,sites,external,mutations}=SP_PROGRESS.boundary, proof=build.window;
  const imports=sites.filter(s=>s.direction==="out");
  const exports=sites.filter(s=>s.direction==="in");
  const externalByPc=new Map(imports.map(s=>[s.target,s.symbol]));
  $("window-summary").textContent=hex(lo)+" – "+hex(hi)+"　·　"+fmt(proof.size)+" 字节一致";
  $("window-proof").textContent="从 "+hex(lo)+" 到 "+hex(hi)+" 之前，"+fmt(proof.body)+" 字节函数体和 "+fmt(proof.padding)+" 字节对齐填充连成一个代码段。"
    +"从日版 ISO 和 ELF 分别构建，GNU ld 和 MWLDPS2 的区间内容都与原盘一致。逐次改动 "+mutations+" 个字节，覆盖所有函数和 "+proof.gaps+" 段填充，全部定位到改动地址。";
  $("window-hash").textContent="SHA-256　"+proof.sha256;
  const rootTitles={"0x2e9df0":"启动演出","0x2e9ee0":"逐帧驱动","0x2e9f40":"载入索引","0x2eccb0":"初始化资料","0x2eced0":"选择模式"};
  for(const [pc,count] of Object.entries(roots)){
    const item=link("","#flow-"+pc.slice(2));
    item.append(el("span",rootTitles[pc]),el("b",hex(pc),"mono"),el("small","可达 "+count+" 个函数"));
    $("flow-roots").append(item);
  }
  $("flow-note").textContent="区间外有 "+exports.length+" 处直接调用进入这 "+Object.keys(roots).length+" 个入口。核心内共有 "+fmt(siteCount)+" 处直接调用或尾跳转，另有 1 处间接调用指向 3 个阶段回调。"+imports.length+" 处调用指向区间外的 "+external+" 个目标。";
  const targetList=$("flow-target");
  function addChoiceGroup(label,entries){
    const group=el("optgroup");
    group.label=label;
    for(const [pc,name] of entries)group.append(new Option(hex(pc)+"　"+name,pc));
    targetList.append(group);
  }
  for(const area of regions)addChoiceGroup(area.title,rows.filter(f=>f.area===area).map(f=>[f.pc,f.name]));
  const targets=[...externalByPc].sort(([a],[b])=>Number(a)-Number(b));
  addChoiceGroup("已匹配的区间外函数",targets.filter(([pc])=>animation.has(pc)));
  addChoiceGroup("其他区间外依赖",targets.filter(([pc])=>!animation.has(pc)));
  // Store one shortest path per target. The three callbacks are the only
  // indirect edges. Do not combine unrelated runs into a dynamic stack.
  const paths=new Map(Object.keys(roots).map(pc=>[pc,[{pc}]]));
  const adjacency=new Map(rows.map(f=>[f.pc,new Map(outgoing.get(f.pc))]));
  for(const f of rows)if(f.phase)addSite(adjacency.get("0x2e9ee0"),f.pc,"0x2E9EFC JALR");
  for(const i of imports)addSite(adjacency.get(i.entry),i.target,hex(i.site)+" "+i.op.toUpperCase());
  for(const [pc,path] of paths){
    for(const [dest,at] of adjacency.get(pc)||[]){
      if(!paths.has(dest))paths.set(dest,[...path,{pc:dest,at:at[0]}]);
    }
  }
  function showFlow(target){
    if(!paths.has(target))target="0x2feea0";
    targetList.value=target;
    const path=paths.get(target), root=path[0].pc;
    const origins=exports.filter(i=>i.entry===root);
    const strip=$("flow-path");
    strip.replaceChildren();
    $("flow-count").textContent=rootTitles[root]+"　·　"+(path.length-1)+" 次跳转";
    for(const b of $("flow-roots").children)b.classList.toggle("selected",b.hash==="#flow-"+root.slice(2));
    for(const {pc,at} of path){
      const f=byPc.get(pc),cell=el("div",undefined,"flow-node");
      const call=at||origins.map(i=>hex(i.site)+" "+i.op.toUpperCase()).join(" / ");
      const desc=f?f.area.title:animation.has(pc)?"独立构建已匹配":"区间外依赖";
      cell.append(el("span",call,"mono"),f?link(f.name,bodyLink(pc)):animation.has(pc)?animation.link(pc):el("b",externalByPc.get(pc)),
        el("small",hex(pc)+" · "+desc));
      strip.append(cell);
    }
    const extra=$("flow-links");
    extra.replaceChildren();
    const deps=imports.filter(i=>i.entry===target);
    if(deps.length){
      extra.append(el("b","该函数调用的区间外目标"));
      for(const pc of new Set(deps.map(s=>s.target)))extra.append(link(externalByPc.get(pc),"#flow-"+pc.slice(2)));
    }else if(!byPc.has(target)){
      extra.append(el("b","调用它的战斗函数"));
      for(const pc of new Set(imports.filter(i=>i.target===target).map(s=>s.entry)))extra.append(link(byPc.get(pc).name,bodyLink(pc)));
    }
  }
  targetList.onchange=()=>{location.hash="flow-"+targetList.value.slice(2);};
  showFlow();
  $("call-note").append("在战斗代码内识别到 "+fmt(siteCount)+" 处直接调用或尾跳转，合计 "+fmt(pairCount)+" 对函数。间接调用与区间外代码单独处理。",link("查看指令位置 ↗","matching/battle/calls.tsv"));
  const description={
    "0x2feea0":"按序列偏移表创建根和子节点。先继承父节点 8 字节标记，再按类型解析机体与影子。类型 129 的三个有符号坐标依次是 Z、X、Y，阵营只改变 X 的符号。",
    "0x3057b0":"场景命令 24。先按行动和受击数据填入双方的发言人，再请求出击、反应等台词。选词失败时根据类型改用备选列表，最后推进一条场景命令。",
    "0x2eced0":"读取五行模式表，每行复制 11 个开关。配置 3、4 启用 OP、ST 记录，分别使用 Start 与取消键退出。",
    "0x2e9df0":"设置上下文和对象池，直接进入准备阶段，或按模式请求 OP、ST 的一组记录。",
    "0x2e95d0":"等待读取结束后建立偏移表和数据指针。OP 还会将纹理绑定到 18 号槽。",
    "0x2e9670":"清理页标志和六个机体标记，按需解码，再生成回合表，补齐背景、机体、驾驶员、武器索引并进入开场。",
    "0x2e9170":"两队各有八个机体槽，驾驶员记录数可变，随后每条 16 字节行动还原为 304 字节的上下文资料。",
    "0x2e9c10":"主循环仍在播放时返回 0。收到结束信号后清理资源，按模式和游标决定继续准备下一段还是返回。",
    "0x2ed070":"绑定上下文、两组 1,280 槽对象池和图元队列，再把背景地图地址传给两个视图。",
    "0x2ed1a0":"重置按键和方向，准备四个默认变换，初始化 1,280 个图元、32 个动画部件和 9 个影子。",
    "0x2f3360":"按关键帧标志分别插值姿态、中心偏移、纹理范围、颜色和材质参数。插值路径写回 64 字节，相邻或逆序时刻复制全部 80 字节。",
    "0x2f47b0":"将四个无符号颜色分量转为浮点，每个分量乘以 1/128。值 128 对应倍率 1。",
    "0x2f4c20":"用缩放、旋转和平移建立子矩阵。若有父节点，计算父矩阵乘子矩阵，再合成颜色倍率和标志。图元、机体和影子都使用此入口。",
    "0x2fd630":"把输入的 W 设为 1，按列变换四维点。先读取全部分量，再原地写回。",
    "0x2f23b0":"按布局选择四角坐标，逐点乘以摄像机矩阵，求出最小和最大 X、Y。结果截断到 16 位并存入场景对象 +2140 至 +2146。",
    "0x2f26e0":"先应用布局的 Y 偏移，再分别生成视图和机体姿态。场景缩放只用于机体姿态。按行动侧调整朝向，另为特写生成深度副本。",
    "0x2f2bc0":"按时间接收并推进镜头关键帧，计算变换的逆缩放和逆朝向，再与机体姿态合成。",
    "0x2f3030":"按掩码读取缩放、角度、颜色、位置、纹理范围及材质标志。每个被读取的字段组占 4 字节，位 5 不消耗参数。",
    "0x2f4810":"把图元 XYZ 转为浮点平移，缩放除以 4096。角度非零时，将一圈 1,474,560 个单位换算为弧度。",
    "0x2f5360":"使纹理与调色板缓存失效。按资源头逐项绑定图像数据，首张图片按 256 色一组记录调色板地址。",
    "0x2f5500":"合成 Z 加 512 后转为无符号。按标志加图元自身的深度偏移。超出 1,024 个桶的范围时，统一选最后一个桶。",
    "0x2f5630":"按图元自身深度加 512 直接选桶，随后写入变换和图元指针。场景开启与关闭分别使用 −500 和 400。",
    "0x2f5810":"绘制类型 0 的图元。纹理库编号在 +60。横向渐变交换中间两个顶点。普通贴图选择值为 0 时，左上与左下的 X 完全相等才用两点矩形。",
    "0x2fbba0":"读取背景地图。掩码 7 与 8 分两次筛选图层，按滚动偏移取样并裁掉越界整块。局部矩阵的非对角元素决定使用两个或四个顶点。",
    "0x2fe1a0":"在 32 个显存页中按步长环绕查找。未命中时按当前占用宽度与需求宽度中的较大值对齐，首槽置 0，其余占用槽置 2。",
    "0x2fd040":"顺序遍历 1,024 个深度桶，跳过带隐藏标志的图元。按图元 +24 的编号分派到四个绘制函数。",
    "0x2fd160":"将左右上下四个边界写入 GS 裁剪寄存器。原盘场景横向范围固定为 0 至 639，纵向按布局选择。",
    "0x303130":"世界主循环对每侧四个槽逐个分派。状态 1 与 4 共用入口。状态 5 的实际移动计算在场景侧的 render_actor。",
    "0x302b70":stateNotes[3][1],
    "0x302f70":stateNotes[7][1],
    "0x303070":stateNotes[5][1],
    "0x3022d0":"五个参数控制起步速度、匀速或减速、是否省略起步姿态、是否直接到达、是否省略收尾姿态。写入后标记首次更新。",
    "0x302460":"按 15 档速度推进。换姿态时以 X 超过 ±160 为条件设置部件 +284，覆盖新树的标签 6。声音命令 12 和 13 会检查它。这里没有据此裁剪。",
    "0x2ff530":"按场景和行动构造本帧上下文。更新镜头、根节点和所有子节点后，检查播放锁与部件延迟，再决定继续、换段、重播或结束。",
    "0x300580":"入口处理根轨道的八项分派。编号 4 至 7 分别控制等待、特写、目标提示和命中显示。最后插值并合成父变换。",
    "0x300800":"六条执行路径中，五条读取图元 +30 的位 6。置位时选择场景对象 +1056，清零时选择父节点 +32。类型 133 只处理对白和等待。",
    "0x2ffd00":"按行动侧与成员序号定位机体子动画。分组 8 设置节点标志和机体的 30 步影子倒计时。",
    "0x300200":"根据标签选择资源组。组 9 和 10 检查命中分类和附加效果。成功挂接时记录等待和循环次数。",
    "0x2ffb30":"原盘诊断指向 AK_objbg.cpp。状态 3 提交背景读取，状态 4 等待并装入地图与纹理，随后进入状态 1。",
    "0x2ff920":"读取背景资源头。标志 1 控制地图数据，0x100 和 0x200 分别绑定纹理组 17 的第 0 页和第 1 页。",
    "0x2fb9b0":"绘制类型 2。局部平移叠加图元偏移，按图元 +32 的编号读取贴图描述。",
    "0x2fba90":"绘制类型 3。从合成矩阵取位置，Z 加 32768，再对当前头像槽提交图元。",
    "0x2fe9c0":"当前头像待上传时先传输图像。对角顶点相差 96 × 48，使用四组头像纹理槽中的一组。",
    "0x301ea0":"以已移动距离除以总长，在当前与目标姿态间插值。写入 XYZ 平移和 XY 缩放。",
    "0x306d20":"先检查队伍标记的最低位。非负倒计时按 30 步折算透明度，其他情况下按震动首尾各 5 步调节。最后合成父变换并提交图元。",
    "0x307a70":"上下底图和头像共用下框隐藏条件，分别检查上下文 +4276 和 +4278。三个普通提示标签另行计时，台词由场景层绘制。",
    "0x306f40":"头像底层使用全局头像坐标，纵向偏移乘 2。前景和底层分别由不同的图元提交。",
    "0x2ea0b0":"提示标签从左侧移入，停在 X = −312，再移出。三段时长分别为 10、40、10 个计时步。",
    "0x30e7b0":"执行世界程序的当前阶段，再更新场景、机体、信息框和屏幕节点。编号 4 走断言。",
    "0x30e190":"初始化两侧各四个机体槽、两个场景层和屏幕节点。排入资源、队形、雾层、淡入及条件提示，最后进入阶段 10。",
    "0x30d8f0":"将双方八个成员的 HP 和 EN 复制到临时表。每条输入行动按条件追加分屏，然后总会追加普通回合，最后写入种类 3。",
    "0x2eed30":"记录行动前后两组 HP、EN 数值，将扣除消耗后的 EN 写回临时表。",
    "0x2eeda0":"扣减目标的 HP 和 EN，最低为零。调用方会在命中指定成员后清除该行动的一次性额外消耗。",
    "0x2eee30":"剩余 HP 为零时反应码为 0。伤害大于 50 时，HP 低于 25% 取 1，达到 25% 且低于 75% 取 2。其余取 3。",
    "0x2eeff0":"分屏中每层有独立的来源和命中资料。交换时复用普通攻击的目标成员号。任一目标反应为 0 就返回 1。",
    "0x2ef3b0":"先结算第一位目标，再更新其余命中对象，共享行动的额外消耗标记。",
    "0x2ef610":"目标槽和输入资料索引分开传入。上下文 +4272 非零时重算反应，否则取命中资料 +26。",
    "0x309610":"更新回合索引与方向后，先复用已有槽，再分配空槽。类型 1 的两组若共用目标，第二组会继承第一组的目标槽号。",
    "0x2f2280":"向指定的世界或场景队列写入编号。附加参数按 8 字节为单位分配，最后递增指令数，返回参数区指针。",
    "0x306650":"分派 34 种场景命令，按层号绘制机体，并更新场景部件、提示和对话。",
    "0x303810":"两侧共八个机体槽位，共用六个标记。没有空闲标记时先尝试借用对侧闲置标记，再尝试本方复用。",
    "0x2f1bf0":"按角色选资源，筛选台词并从候选池按权重选择。成功后写入台词轨道并登记头像。",
    "0x2f1350":"分别处理指定条件和通用规则，通过筛选的条目写入候选池并累加权重。",
    "0x2f0470":"14 个分支检查驾驶员、机体、小队及命中状态。分支 5 复用默认处理。",
    "0x2f1f40":"按图层同步两个语音通道的状态，最后根据全局开关和图层隐藏标记决定是否绘制对话。",
    "0x2f20b0":"头像编号非负时更新头像，先提交姓名，再换行提交正文。",
    "0x2fd9a0":"按行列和字格尺寸计算文字位置。提交前横坐标减 320，纵坐标减 112。"
  };
  const editions=initEditions(SP_PROGRESS,rows,{$,el,link,fmt,hex,sum,bodyLink,names,stageMap,sceneNames,sceneText,description});
  function functionTitle(f){
    if(f.name!=="待还原")return f.name;
    return f.area.title+" · "+hex(f.pc);
  }
  function connections(direction,groups){
    const target=$("calls-"+direction);
    target.replaceChildren();
    const count=[...groups.keys()].filter(pc=>registry.has(pc)).length;
    const title=direction==="from"?"调用它的函数":"它调用的函数";
    $(direction+"-title").textContent=title+"　"+(groups.size?count+" / "+groups.size+" 已匹配":"0");
    if(!groups.size)target.append(el("p","区间内无直接记录。","note"));
    for(const [pc,sites] of groups){
      const f=byPc.get(pc);
      const block=el("div",undefined,"entry"+(f.step?"":" unmatched"));
      const next=link(functionTitle(f),bodyLink(pc));
      next.className="mono";
      const details=el("details"), positions=el("div",undefined,"locations");
      for(const site of sites)positions.append(el("span",site));
      details.append(el("summary",sites.length+" 处指令"),positions);
      const meta=el("div",undefined,"site-meta");
      if(f.name!=="待还原")meta.append(el("code",hex(pc)));
      meta.append(el("span",fmt(f.size)+" B"),el("span",f.step||"待还原"));
      block.append(next,meta,details);
      target.append(block);
    }
  }
  const trackRoute=initTracks(SP_PROGRESS.tracks,{$,el,link,row,fmt,hex,sum,titleOf});
  const modal=$("call-view");
  let previousSection="";
  function openFunction(f){
    $("call-address").textContent=hex(f.pc)+"　/　"+f.area.title;
    $("call-name").textContent=functionTitle(f);
    const meta=$("call-meta");
    meta.replaceChildren(el("strong",fmt(f.size)+" B"),el("span",f.step?"已匹配 · "+f.step:"待还原","badge"+(f.step?"":" pending")));
    if(f.src)meta.append(link(f.src.split("/").pop()+" ↗",f.src));
    meta.append(link("从入口追踪","#flow-"+f.pc.slice(2)));
    meta.append(editions.link(f.pc));
    for(const pc of new Set(imports.filter(r=>r.entry===f.pc&&animation.has(r.target)).map(r=>r.target))){
      meta.append(animation.link(pc));
    }
    if(platform[f.pc])meta.append(link("平台辅助代码 ↗","matching/battle/ee_math.h"));
    if(build.vu[f.pc])meta.append(el("span","原盘含 "+build.vu[f.pc]+" 条 VU0 指令"));
    if(f.phase)meta.append(el("span","启动阶段的间接回调"));
    if(owners.includes(f.pc))meta.append(link("写入指令","#queues-owner-"+f.pc.slice(2)));
    if(f.outside)meta.append(el("span","另有 "+f.outside+" 处区间外引用"));
    const stage=names[opIndex.get(f.pc)];
    $("call-desc").textContent=description[f.pc]||stage?.[1]||sceneText[f.scene[0]]||"";
    connections("from",incoming.get(f.pc));
    connections("to",outgoing.get(f.pc));
    if(!modal.open)modal.showModal();
    modal.scrollTop=0;
    $("close-calls").focus({preventScroll:true});
  }
  function closeFunction(){
    modal.close();
    window.history.replaceState(null,"",location.pathname+location.search+previousSection);
  }
  $("close-calls").onclick=closeFunction;
  modal.addEventListener("cancel",e=>{e.preventDefault();closeFunction();});
  modal.addEventListener("click",e=>{
    if(e.target!==modal)return;
    const box=modal.getBoundingClientRect();
    if(e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom)closeFunction();
  });
  function jump(){
    const key=location.hash.match(/^#fn-([\da-f]{6})$/i);
    const f=key&&byPc.get("0x"+key[1].toLowerCase());
    if(f){openFunction(f);return;}
    if(modal.open)modal.close();
    previousSection=location.hash;
    editions.route(location.hash);
    animation.route(location.hash);
    trackRoute(location.hash);
    const flowRoute=location.hash.match(/^#flow(?:-([\da-f]{6}))?$/i);
    if(flowRoute){
      $("flow").open=true;
      showFlow(flowRoute[1]?"0x"+flowRoute[1].toLowerCase():targetList.value);
      $("flow").scrollIntoView({block:"start"});
    }
    const phaseRoute=location.hash.match(/^#phases(?:-(mode[01]|viewer|op[0-2]|st\d{1,2}))?$/);
    if(phaseRoute){
      $("phases").open=true;
      showPhase(phaseRoute[1]||"viewer");
      $("phases").scrollIntoView({block:"start"});
    }
    const qroute=location.hash.match(/^#queues-(owner|world|scene)-([0-9a-f]+)$/);
    if(qroute||location.hash==="#queues"){
      $("queues").open=true;
      if(qroute)renderQueue(qroute[1],qroute[2]);
      $("queues").scrollIntoView({block:"start"});
    }
    if(location.hash==="#positions")$("positions").open=true;
    if(location.hash==="#turns")$("turns").open=true;
    if(location.hash==="#cutins")$("cutins").open=true;
    if(location.hash==="#range")$("range").open=true;
    if(location.hash==="#routes-box")$("routes-box").open=true;
    if(location.hash==="#objects")$("objects").open=true;
    if(location.hash==="#hud")$("hud").open=true;
    const meterRoute=location.hash.match(/^#meters(?:-(\d{1,3}))?$/);
    if(meterRoute){
      $("meters").open=true;
      if(meterRoute[1])showMeters(Math.min(Number(meterRoute[1]),Number(meterRange.max)));
      $("meters").scrollIntoView({block:"start"});
    }
    if(location.hash==="#views")$("views").open=true;
    const spriteRoute=location.hash.match(/^#sprites(?:-([\da-f]{6})(?:-(\d{1,2}))?)?$/i);
    if(spriteRoute){
      $("sprites").open=true;
      showSprite("0x"+(spriteRoute[1]||"2fb7c0").toLowerCase(),spriteRoute[2]);
      $("sprites").scrollIntoView({block:"start"});
    }
    const tileRoute=location.hash.match(/^#tiles(?:-(\d{1,3}))?$/);
    if(tileRoute){
      $("tiles").open=true;
      if(tileRoute[1])showMap(Number(tileRoute[1]));
      $("tiles").scrollIntoView({block:"start"});
    }
    if(location.hash==="#nodes")$("nodes").open=true;
  }
  window.addEventListener("hashchange",jump);
  showPhase("viewer");
  jump();
})();
