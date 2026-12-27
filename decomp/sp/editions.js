"use strict";

function initEditions(data,rows,ui){
  const {$,el,link,fmt,hex,sum,bodyLink,names,stageMap,sceneText,sceneNames,description}=ui;
  const {editions:d,animation,commands,platform,setup}=data;
  const {spOnly,runs}=d;
  const items=[...d.items,...setup.items];
  const shared=Object.fromEntries(Object.keys(d.shared).map(k=>[k,d.shared[k]+setup.shared[k]]));
  const labels={original:"初版",best:"The Best",sp:"SP"};
  const keys=Object.keys(labels);
  const builds=setup.versions;
  const states={all:"全部",identical:"字节相同",relocated:"仅重定位",changed:"另有差异",single:"SP 单列"};
  const total=key=>sum(runs.map(r=>r[key]));
  const textBlock=(tag,cls,...parts)=>{
    const node=el(tag,undefined,cls);
    node.append(...parts);
    return node;
  };
  const p=(...parts)=>textBlock("p","",...parts);
  const small=(...parts)=>textBlock("p","ed-fine",...parts);
  const makeLinks=(...parts)=>textBlock("div","links",...parts);
  const tr=(...values)=>textBlock("tr","",...values.map(v=>textBlock("td","",v)));
  function table(headers,lines){
    return textBlock("table","",textBlock("thead","",textBlock("tr","",...headers.map(h=>el("th",h)))),
      textBlock("tbody","",...lines));
  }
  function choose(parent,key){
    for(const a of parent.children){
      if(a.id===key || a.dataset.id===key)a.setAttribute("aria-current","true");
      else a.removeAttribute("aria-current");
    }
  }
  const focus={
    ...setupDescriptions,
    battle_drive:["战斗动画驱动","初版和 The Best 将准备、播放和收尾放在同一函数。SP 的入口缩到 84 字节，按阶段调用等待、准备或播放函数。普通战斗准备完毕后，每次播放更新都会进入 battle_tick。"],
    open_animation:["打开战斗动画","初版和 The Best 写入阶段号 0。SP 设置回调，普通战斗进入准备阶段，另一条路径先等待读取。"],
    init_battle_info:["初始化战斗数据","正篇的上下文为 4,256 字节，SP 为 4,296 字节。两版行动计数分别位于上下文偏移 4,240 和 4,256。"],
    select_animation_mode:["选择播放模式","初版和 The Best 的模式表有 7 项，模式 6 走另一条播放路径。SP 的模式表有 5 项。所测关卡反击中，正篇使用模式 0，SP 使用模式 1。"],
    request_demo:["请求演出资源","初版和 The Best 分别加载索引与数据，绑定第 18 号纹理槽。SP 从上下文选取一条资源记录。"],
    phase_wait:["等待文件读入","SP 读完文件后设置两个资源地址，按条件绑定纹理，下一次调用进入准备。"],
    phase_prepare:["准备播放","SP 的独立准备阶段。初版和 The Best 将相应准备工作放在 battle_drive 内部。"],
    phase_play:["播放与返回","SP 每次先读取按键，再执行世界脚本。按返回值决定继续、结束或安排下一条演出。"],
    battle_tick:["战斗逐帧更新","先分派世界阶段，再更新两层场景、机体、信息框、背景和遮罩，最后判断退出。若跳过时仍未全黑，初版和 The Best 请求 1 个计时单位，SP 请求 15 个。"],
    read_playback:["读取按键与计时锁","初版和 The Best 的播放记录为 8 字节。普通战斗中按 × 请求跳过，按住 ○ 解除交替计时锁。SP 用 10 字节，并拆出两条按键处理路径。"],
    tick_fade:["绘制淡入淡出遮罩","先取当前透明度，值大于零才提交遮罩。随后更新计时。因此结束时计时已满，也可能这一帧未提交遮罩。"],
    step_fade:["推进淡入淡出计时","计时锁为 0 时才推进一步，达到设定时长便转为空闲。"],
    draw_node:["按深度排入绘制队列","初版和 The Best 直接使用有符号 16 位深度索引。SP 先转无符号，超过分桶范围时取最后一桶 1,023。"],
    tick_child:["更新子节点","机体与特效的子节点按父变换、关键帧和当前视图更新。共享的 C 源码保留了两套编译路径。"],
    tick_scene:["场景层分派","两版正篇每个场景层占 4,448 字节，SP 占 4,432 字节。三版均有 34 个场景命令，15、30、31 共用入口。"],
    target_reaction:["受击状态分档","HP 未归零时，初版和 The Best 按剩余 HP 比例以 25% 和 75% 分档。SP 在此还检查伤害是否大于 50。"],
    queue_standard_cues:["编排台词","初版和 The Best 在这里检查伤害是否大于 50。SP 将这一步移到受击分档。"],
    portrait_status:["轮询头像加载","初版和 The Best 会把忙时的非零值原样返回，SP 的对应分支返回 1。"],
    reset_playback:["初始化播放控制"],tick_actor:["更新机体"],tick_shadow:["更新影子"],
    start_battle:["建立战斗世界"],tick_root:["更新根节点"],queue_turn:["编排回合"],
    draw_target_c:["目标面板动画"],submit_bins:["提交绘制队列"],get_tile:["查询图标"],
    begin_portraits:["开始读入头像"],notify_hit:["写入命中反馈"],cache_unit_icon:["预载机体图标"],
    load_index:["加载资源索引"],close_animation:["关闭战斗动画"],destroy_world:["清理战斗世界"]
  };
  const comparisons=new Map(items.map(f=>[f.name,f]));
  const inputs=setup.items.map(f=>({name:f.name,pc:f.spPC,size:f.spSize,src:f.src,setup:true,area:{title:"战斗准备"}}));
  const spRows=[...rows,...animation.helpers,...inputs].sort((a,b)=>Number(a.pc)-Number(b.pc));
  const worldNames=new Map(Array.from(stageMap,([op,s])=>[s.entry,names[op]]));
  const all=spRows.map(sp=>{
    const f=comparisons.get(sp.name)||{name:sp.name,state:"single",hashes:[null,null,spOnly[sp.name]]};
    const op=sp.scene?.[0];
    const stage=worldNames.get(sp.pc);
    const scene=op!==undefined?sceneNames[op]:null;
    const [title,note]=focus[f.name]||stage||[];
    const name=title||scene||sp.area?.title||"核心区外关联函数";
    const desc=note||description[sp.pc]||sceneText[op];
    const href="#editions-"+(f.original?f.original.slice(2):"sp-"+sp.pc.slice(2));
    const search=[f.name,name,sp.area?.title,f.src,sp.src,f.original,f.best,sp.pc,desc].join(" ").toLowerCase();
    return {...f,sp,title:name,note:desc,href,search};
  });
  const bySp=new Map(all.map(f=>[f.sp.pc,f]));
  const byName=new Map(all.map(f=>[f.name,f]));
  const byHash=new Map(all.map(f=>[f.href,f]));
  const defaultItem=byName.get("battle_drive");
  const fnLink=(f,title=f.name)=>link(title,f.href);
  const opLink=(op)=>fnLink(bySp.get(stageMap.get(op).entry),op+" · "+names[op][0]);
  const cmdLink=op=>fnLink(bySp.get(commands[op].entry),op+" · "+sceneNames[op]);
  const tools={...ui,labels,choose,textBlock,small,p,fnLink,byName,table,tr,makeLinks};
  const renderSetup=initSetup(setup,tools);
  const services=initServices(setup,tools);
  const showCompletion=initCompletion(data.completion,builds,all,services.items,tools);
  const renderWide=initWide(data.wide,tools);

  $("step").textContent="RE1-X";
  $("added").textContent="16:9 坐标分析 · "+data.wide.scripts.length+" 个脚本，"+data.wide.runs.length+" 组实测";
  $("latest").onclick=()=>{
    const target="#editions-wide";
    if(location.hash===target)route(target);
    else location.hash=target;
  };

  const list=$("ed-list"), panel=$("ed-selected"), query=$("ed-query");
  let filter="all", selected=defaultItem, visible=all;
  const stateTags=Object.entries(states);
  for(const [id,text] of stateTags){
    const b=el("button",text);
    b.append(el("span",id==="all"?all.length:id==="single"?Object.keys(spOnly).length:shared[id]));
    b.onclick=()=>{filter=id; renderList(true);};
    b.dataset.id=id;
    $("ed-filters").append(b);
  }
  function showItem(f){
    selected=f;
    panel.replaceChildren();
    if(!f){
      panel.append(el("p","当前条件没有匹配的函数。"));
      const reset=el("button","清空筛选");
      reset.onclick=()=>{filter="all";query.value="";renderList(true);query.focus();};
      panel.append(reset);
      return;
    }
    for(const row of list.children){
      if(row.hash===f.href){
        row.setAttribute("aria-current","true");
        const dy=row.getBoundingClientRect().top-list.getBoundingClientRect().top;
        if(dy<0||dy+row.offsetHeight>list.clientHeight)list.scrollTop+=dy-list.clientHeight/2;
      }else row.removeAttribute("aria-current");
    }
    const sp=f.sp;
    const one=f.state==="single";
    panel.append(textBlock("div","ed-detail-title",el("b",f.name,"mono"),el("span",states[f.state],"ed-tag "+f.state)),
      el("h3",f.title));
    if(f.note)panel.append(p(f.note));
    const lines=keys.map(key=>{
      const z=key!=="sp";
      if(one&&z)return tr(labels[key],"—","—","无独立对应");
      const src=z?f.src:sp.src;
      const file=link(src.split("/").pop(),src);
      file.title=src;
      return tr(labels[key],el("code",hex(z?f[key]:sp.pc)),fmt(z?f.size:sp.size)+" B",file);
    });
    panel.append(table(["版本","入口地址","函数体","C 源码 ↗"],lines));
    const info=one?"此函数在 SP 单列。正篇可能将对应工作放在其他函数中。":
      "初版与 The Best "+(f.words?"有 "+fmt(f.words)+" 个字因重定位变化。":"函数体字节相同。")+
      (f.state==="changed"?"与 SP 首个额外差异在 +"+f.first+"。":
      f.state==="relocated"?"与 SP 的差别均可由重定位解释。":"初版与 SP 字节相同。");
    panel.append(small(info));
    const witness=sp.setup&&setup.runs.find(r=>r.edition==="sp"&&r.counts[f.name]);
    const inspect=sp.setup?(witness?link("实战调用次数","#editions-setup-"+witness.case):link("离线验证 ↗","../../docs/BATTLE_WIDE_ENGINE.md#武器怎样对到动画")):
      link("SP 调用关系",sp.core?bodyLink(sp.pc):"#animation-"+sp.pc.slice(2));
    const extra=makeLinks(inspect);
    if(platform[sp.pc])extra.append(link(platform[sp.pc]+" 辅助代码 ↗","matching/battle/ee_math.h"));
    if(f.name==="battle_drive")for(const n of ["phase_wait","phase_prepare","phase_play"])extra.append(fnLink(byName.get(n)));
    else if(["tick_fade","battle_tick","read_playback","step_fade"].includes(f.name))
      extra.append(link("查看跳过时序","#editions-run-cross"));
    const raw=el("details");
    raw.append(el("summary","核对 SHA-256"));
    for(const [i,h] of f.hashes.entries())if(h)raw.append(textBlock("div","ed-hash",labels[keys[i]],el("code",h)));
    panel.append(extra);
    if(sp.setup||["select_animation_mode","init_battle_info"].includes(f.name)){
      for(const [label,field,to] of [["准备阶段调用方","symbol","owner"],["调用","owner","symbol"]]){
        const targets=new Set(setup.calls.filter(r=>r[field]===f.name).map(r=>r[to]));
        if(!targets.size)continue;
        const links=makeLinks(el("span",label));
        for(const n of targets){
          if(byName.has(n))links.append(fnLink(byName.get(n)));
          else links.append(link(n+"（共享）","#editions-service-"+n));
        }
        panel.append(links);
      }
    }
    if(sp.setup){
      const observed=setup.runs.filter(r=>r.counts[f.name]);
      panel.append(small(observed.length?"实测 "+observed.length+" 组命中，共调用 "+sum(observed.map(r=>r.counts[f.name]))+" 次。":"已匹配并通过离线测试，当前实战记录未命中。"));
    }else if(setup.services.some(r=>r.owners.split(" ").includes(f.name))){
      const deps=new Set(setup.services.filter(r=>r.owners.split(" ").includes(f.name)).map(r=>r.symbol));
      panel.append(makeLinks(el("span","共享调用"),...Array.from(deps,n=>link(n,"#editions-service-"+n))));
    }
    panel.append(raw);
  }
  function renderList(updateUrl=false){
    for(const b of $("ed-filters").children)b.setAttribute("aria-pressed",String(b.dataset.id===filter));
    const text=query.value.toLowerCase().trim();
    const scoped=text.match(/^(初版|original|(?:the )?best|sp)[\s:：]+(?:0x)?(?:00)?([\da-f]{4,6})$/);
    const edition=scoped && (/^(?:初版|original)$/.test(scoped[1])?"original":scoped[1]==="sp"?"sp":"best");
    const terms=scoped?[scoped[2]]:text.replace(/^(?:0x)?00(?=[\da-f]{6}$)/,"").split(/\s+/);
    const address=terms.find(t=>/^(?:0x[\da-f]|\d)[\da-f]{3,5}$/.test(t));
    const hits=new Map();
    visible=all.filter(f=>{
      if(filter!=="all"&&f.state!==filter)return false;
      if(!terms.every(t=>f.search.includes(t)))return false;
      const pcs={original:f.original,best:f.best,sp:f.sp.pc};
      const version=address&&keys.find(k=>(!edition||k===edition)&&pcs[k]?.includes(address));
      if(address&&!version)return false;
      const k=version||(f.original?"original":"sp");
      hits.set(f,labels[k]+" "+hex(pcs[k]));
      return true;
    });
    $("ed-status").textContent="对照条目　"+visible.length+" / "+all.length;
    list.replaceChildren();
    for(const f of visible){
      const a=fnLink(f,"");
      a.append(el("i",undefined,f.state),textBlock("div","",el("b",f.name,"mono"),el("span",f.title)),
        el("small",hits.get(f),"mono"));
      a.title=hits.get(f)+" · "+states[f.state];
      list.append(a);
    }
    if(!visible.length)list.append(small("没有匹配结果"));
    showItem(visible.includes(selected)?selected:visible[0]);
    if(updateUrl)window.history.replaceState(null,"",selected?.href||"#editions");
  }
  query.oninput=()=>renderList(true);
  query.onkeydown=e=>{
    if(e.key==="Enter"&&list.firstElementChild?.tagName==="A")list.firstElementChild.focus();
  };
  const shortcuts=$("ed-shortcuts");
  shortcuts.append(el("span","重点函数"));
  for(const n of ["prepare_animation","build_teams","build_action","battle_drive","battle_tick","tick_fade","tick_child"])
    shortcuts.append(fnLink(byName.get(n),focus[n][0]));
  shortcuts.append(link("播放地址 ↗","../z/matching/layout.tsv"),link("准备地址 ↗","../battle/setup/layout.tsv"));
  const cases={
    normal:["完整播放","普通播放先完成脚本的 15 步淡出，进入世界阶段 48 后结束。"],
    circle:["按住 ○ 快进","第 606 帧起按住 ○ 共 240 帧。快进期间解除交替计时锁，仍按脚本完成淡出。"],
    early:["读入时跳过","第 91 帧按 ×。遮罩仍是初始的全黑状态，无需再请求淡出。"],
    opening:["淡入时跳过","第 138 帧按 ×。当帧仍提交淡入中的遮罩，随后请求一步淡出。最后一次更新没有再提交遮罩。"],
    waiting:["等待时跳过","第 559 帧按 ×。等待标志尚未清除，战斗继续更新。遮罩在读入完成前就有时间提交全黑。"],
    adjacent:["第 605 帧跳过","两版在交接图层时接受 ×，下一次更新即结束。与晚一帧按键比较，计时锁状态反转。"],
    cross:["第 606 帧跳过","比上一条路径晚一帧按 ×。最后一次更新中，两版计时进度不同，均未向战斗绘制队列提交遮罩。"],
    closing:["收尾时按 ×","第 1,760 帧按 ×。此时禁止跳过，退出标志未置位，结束与回图时间和完整播放一致。"]
  };
  const slider=$("ed-time");
  let currentRuns=[],activeCase="", activeTab="";
  const offsets=new Set(runs.map(r=>r.map-r.closed));
  const frameLinks=[];
  for(const [key,[label]] of Object.entries(cases)){
    const a=link(label,"#editions-run-"+key);
    a.dataset.id=key;
    $("ed-cases").append(a);
  }
  function expand(r){
    const updates=[];
    for(const [length,...point] of r.timeline)for(let i=0;i<length;i++)updates.push(point);
    return {...r,updates};
  }
  function framePanel(r,frame){
    const box=el("div",undefined,"ed-live");
    const index=frame-r.first;
    const title=textBlock("div","ed-live-title",el("strong",labels[r.edition]));
    box.append(title);
    if(index<0||index>=r.ticks){
      const status=index<0?"首个播放更新前":frame>=r.map?"已进入地图":"战斗已结束，外层恢复中";
      title.append(el("span",status));
      box.append(small("该帧没有战斗更新记录。"));
      return box;
    }
    const [op,slot,a,b,waiting,exiting,elapsed,duration,alpha]=r.updates[index];
    const held=frame>=r.key&&frame<r.key+r.speed;
    const badge=frame===r.closed?"最后一次更新":frame===r.accepted?"接受跳过":
      held?"快进中":frame===r.key?"按下 ×":waiting?"等待中":"播放中";
    title.append(el("span",badge));
    const field=(label,value)=>textBlock("div","ed-pair-field",el("span",label),value);
    box.append(field("世界阶段",opLink(op)),field("图层 1",cmdLink(a)),field("图层 2",cmdLink(b)));
    const bits=el("div",undefined,"ed-bits");
    for(const [k,v] of [["游标",slot],["等待",waiting],["退出",exiting],["计时锁",r.locks[index]],["计时",elapsed+" / "+duration]]){
      bits.append(textBlock("div","",el("span",k),el("b",v)));
    }
    const bar=el("div",undefined,"ed-alpha");
    const fill=el("span");
    fill.style.width=Math.max(0,alpha)*100/128+"%";
    bar.append(fill);
    box.append(bits,field("遮罩提交",textBlock("div","ed-value",bar,el("b",alpha<0?"未提交":alpha+" / 128"))));
    return box;
  }
  function seek(value,replace=true){
    slider.value=value;
    const t=Number(slider.value);
    $("ed-frame").textContent="第 "+fmt(t)+" 帧";
    $("ed-prev").disabled=t<=Number(slider.min);
    $("ed-next").disabled=t>=Number(slider.max);
    $("ed-state").replaceChildren(...currentRuns.map(r=>framePanel(r,t)));
    for(const [button,f] of frameLinks)button.setAttribute("aria-pressed",String(f===t));
    if(replace)window.history.replaceState(null,"","#editions-run-"+activeCase+"-"+t);
  }
  slider.oninput=()=>seek(slider.value);
  $("ed-prev").onclick=()=>seek(Number(slider.value)-1);
  $("ed-next").onclick=()=>seek(Number(slider.value)+1);
  function renderRuns(key,t){
    if(!Object.hasOwn(cases,key))key="normal";
    activeCase=key;
    choose($("ed-cases"),key);
    currentRuns=runs.filter(r=>r.case===key).map(expand);
    const [a,b]=currentRuns;
    $("ed-status").textContent="ARMSX2　·　"+runs.length+" 条路径　·　"+fmt(total("ticks"))+" 次更新";
    $("ed-finding").textContent=cases[key][1];
    const proof=table(["版本","首次更新","战斗结束","恢复地图","间隔","等待退出"],currentRuns.map(r=>
      tr(labels[r.edition],fmt(r.first),fmt(r.closed),fmt(r.map),"+"+(r.map-r.closed),r.busy+" 次")));
    const offset=offsets.size===1?"两版全部路径都在战斗结束后 "+[...offsets][0]+" 帧重新进入地图。":"";
    $("ed-route").replaceChildren(proof,small("同一关卡反击 · stg_012.bin。"+offset+"两次采集逐次核对，共 "+fmt(total("scenes"))+" 次场景分派。"));
    slider.min=Math.min(a.first,b.first);
    slider.max=Math.max(a.map,b.map);
    const markers=new Map();
    function mark(frame,title){
      if(frame>=Number(slider.min))markers.set(frame,title);
    }
    mark(a.first,"首次更新");
    mark(Math.min(a.closed,b.closed)-13,"末段");
    mark(a.key,"按键");
    if(a.key>0)mark(a.key+1,"按键后 1 帧");
    if(a.closed!==b.closed)mark(b.closed,"The Best 结束");
    mark(a.closed,a.closed===b.closed?"战斗结束":"初版结束");
    mark(Number(slider.max),"回到地图");
    frameLinks.length=0;
    $("ed-seeks").replaceChildren();
    for(const [frame,label] of [...markers].sort((a,b)=>a[0]-b[0])){
      const btn=el("button",label);
      btn.title="第 "+fmt(frame)+" 帧";
      btn.onclick=()=>seek(frame);
      frameLinks.push([btn,frame]);
      $("ed-seeks").append(btn);
    }
    seek(t||a.closed,false);
  }

  function renderProof(){
    const {queues,changes}=d;
    const words=sum(Object.values(changes))-changes.r32;
    const q=queues.scene+queues.world;
    const note="初版与 The Best 共用 "+builds.original.objects+" 个目标文件。播放部分 "+fmt(words)+" 个代码字、准备部分 "+fmt(sum(setup.items.map(f=>f.words)))+" 个代码字和 "+
      changes.r32+" 个跳转表项都能由重定位解释。三版的 "+queues.callers+" 个函数共有 "+q+
      " 处静态入队，世界 "+queues.world+" 处，场景 "+queues.scene+" 处，指令号和参数长度逐项相同。";
    const backends=f=>platform[f.sp.pc];
    const proof=table(["版本","只用 C","含 EE / VU0","函数体 B","对齐 B","表数据 B","反例"],keys.map(k=>{
      const b=builds[k];
      const count=all.filter(f=>(k==="sp"||f.original)&&backends(f)).length;
      return tr(labels[k],b.mw.functions-count,count,fmt(b.body),fmt(b.text-b.body),fmt(b.data),fmt(b.mutations));
    }));
    const ranges=el("div",undefined,"ed-domains");
    for(const key of keys){
      const b=builds[key], w=b.window, n=b.mw.functions-w.functions, calls=b.mw;
      ranges.append(textBlock("div","",el("b",labels[key]),el("code",hex(w.start)+" – "+hex(w.end)),
        p(w.functions+" 个连续函数，另有 "+n+" 个在其他地址。"),
        small(fmt(calls.r26)+" 个直接转移，"+fmt(calls.internal_r26)+" 个指向本次构建内部，其余指向 "+b.external+" 个地址。")));
    }
    const base="../z/matching/";
    const files=[["方法","README.md"],["联合构建","build.json"],["函数摘要","baseline.tsv"],
      ["变化的字","changes.tsv"],["直接调用","calls.tsv"],["脚本入队","queues.tsv"],["数据表","tables.tsv"]];
    $("ed-proof").replaceChildren(el("h3","各版独立链接，按原盘地址比较"),ranges,proof,
      small("地址区间不含右端。每个函数、对齐段和数据表均在副本中改动一个字节，核验程序全部定位到预期位置。"),
      p(note),p("已解析 SP 的间接调用 0x2E9EFC。阶段指针分别指向 ",fnLink(byName.get("phase_wait")),"、",fnLink(byName.get("phase_prepare"))," 和 ",fnLink(byName.get("phase_play")),"。其他系统也会直接调用的目标见",link("共享调用","#editions-service"),"。"),
      p("SP 的额外差异也包括结构偏移、诊断行号、寄存器分配和函数拆分。单列函数在正篇可能有内联实现。"),
      p("CodeWarrior PS2 b50 与 b52 在 GNU ld、MWLDPS2 下都复现了加载范围。正篇产物仅有一个非加载的局部符号名不同，原盘没有保留该符号，仍无法区分编译器小版本。"),
      makeLinks(el("b","三版联合构建"),...["README.md","build.json","baseline.tsv","calls.tsv"].map((f,i)=>
        link(["范围","核验摘要","武器选择","新增调用"][i]+" ↗","../battle/choices/"+f)),link("准备函数 ↗","../battle/setup/README.md"),link("编译器 ↗","matching/COMPILER.md")),
      makeLinks(el("b","播放部分"),...files.map(([title,path])=>link(title+" ↗",base+path)),link("SP 独立构建","#animation")));
  }
  function tab(id){
    const tabs={"ed-functions":"ed-compare","ed-width":"ed-wide","ed-inputs":"ed-setup","ed-runtime":"ed-runs","ed-shared":"ed-services","ed-checks":"ed-proof"};
    activeTab=id;
    choose($("ed-functions").parentNode,id);
    for(const [k,pane] of Object.entries(tabs))$(pane).hidden=k!==id;
  }
  function route(hash){
    const key=hash.toLowerCase();
    if(key.startsWith("#completion"))return showCompletion(key);
    if(!key.startsWith("#editions"))return;
    const run=key.match(/^#editions-run(?:-([a-z]+)(?:-(\d+))?)?$/);
    const input=key.match(/^#editions-setup(?:-([a-z]+))?$/);
    const service=key.match(/^#editions-service(?:-([a-z0-9_]+))?$/);
    const wide=key.match(/^#editions-wide(?:-(\d+)(?:-(\d+))?)?$/);
    const wasFunctions=activeTab==="ed-functions";
    const wasWide=activeTab==="ed-width";
    if(wide){
      tab("ed-width");
      renderWide(Number(wide[1]),Number(wide[2]));
      if(wasWide&&wide[1]&&$("wx-runs").getBoundingClientRect().top<window.innerHeight)
        return $("wx-runs").scrollIntoView({block:"nearest"});
    }else if(service){
      tab("ed-shared");
      services.render(service[1]);
    }else if(input){
      tab("ed-inputs");
      renderSetup(input[1]);
    }else if(run){
      tab("ed-runtime");
      renderRuns(run[1],Number(run[2]));
    }else if(key==="#editions-proof"){
      tab("ed-checks");
      $("ed-status").textContent="b50 / b52　·　GNU ld / MWLDPS2";
    }else{
      tab("ed-functions");
      const target=byHash.get(key)||selected||defaultItem;
      if(!visible.includes(target)){
        filter="all";
        query.value="";
        selected=target;
        renderList();
      }else showItem(target);
      $("ed-status").textContent="对照条目　"+visible.length+" / "+all.length;
    }
    const rect=$("editions").getBoundingClientRect();
    if(!wasFunctions || !byHash.has(key) || rect.top<0 || rect.top>window.innerHeight/3)
      $("editions").scrollIntoView({block:"start"});
  }
  renderProof();
  tab("ed-functions");
  renderList();
  return {route,link:pc=>fnLink(bySp.get(pc),"三版对照")};
}
