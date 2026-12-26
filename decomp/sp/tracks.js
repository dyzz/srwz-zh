"use strict";

// Indexed data stays local. The original disc and EE traces are never served.
function initTracks(data, {$,el,link,row,fmt,hex,sum,titleOf}) {
  const {columns,archives,viewer,theatre}=data;
  const names={TWP:"武器",TRB:"机体",TCI:"人物特写",TICI:"分屏特写",TBA:"目标附加演出",TRICMN:"共用及三机"};
  const resources=Object.fromEntries(Object.entries(archives).map(([key,items])=>[key,
    items.map((values,index)=>({index,...Object.fromEntries(columns.map((k,i)=>[k,values[i]]))}))]));
  const total=(list,key)=>sum(list.map(r=>r[key]));
  const tag=(name,id)=>name+String(id).padStart(4,"0");
  const all=Object.values(resources).flat();
  const archiveButtons=new Map();
  const filter=$("script-filter"), select=$("script-id"), sample=$("theatre-id");
  const choices={all:"全部资源",type129:"129 · 显式定位",type131:"131 · 指定影子",views:"含镜头轨道",multi:"多个动画块",empty:"无动画块"};
  const subset=(rows,key)=>rows.filter(r=>key==="all"||(key==="multi"?r.blocks>1:key==="empty"?!r.blocks:r[key]>0));
  let current="TWP";
  const updateHash=value=>window.history.replaceState(null,"",location.pathname+location.search+"#"+value);
  $("script-total").textContent=fmt(total(all,"sequences"))+" 条序列　·　"+fmt(total(all,"keys"))+" 条关键帧";
  for(const [name,list] of Object.entries(resources)){
    const b=el("button");
    b.append(el("span",names[name]),el("strong",name,"mono"),el("small",fmt(total(list,"sequences"))+" 条序列"));
    b.onclick=()=>{showArchive(name);rememberArchive();};
    archiveButtons.set(name,b);
    $("archive-tabs").append(b);
  }
  function rememberArchive(){updateHash("scripts-"+current+"-"+select.value);}
  function showArchive(name,index,mode="all"){
    if(!resources[name])name="TWP";
    current=name;
    for(const [k,b] of archiveButtons)b.setAttribute("aria-pressed",String(k===name));
    const list=resources[name], valid=list.filter(r=>r.blocks);
    const metric=$("archive-metrics");
    $("archive-title").textContent=names[name]+" · "+name;
    metric.replaceChildren();
    for(const [title,value] of [
      ["含动画的区段",fmt(valid.length)+" / "+fmt(list.length)],
      ["动画资源块",fmt(total(list,"blocks"))],
      ["序列表条目",fmt(total(list,"sequences"))],
      ["分组直接引用的序列",fmt(total(list,"referenced"))],
      ["节点与镜头轨道",fmt(total(list,"nodes"))+" + "+fmt(total(list,"views"))],
      ["关键帧记录",fmt(total(list,"keys"))]
    ])metric.append(row(el("span",title),el("b",value,"mono")));
    $("archive-note").textContent=name==="TWP"?"序列表里的条目只统计一次。"+fmt(list.filter(r=>r.type129).length)+" 个武器资源含显式定位，"+fmt(list.filter(r=>r.type131).length)+" 个直接写入影子宽高。":
      name==="TRICMN"?"区段 0 是共用索引。区段 1 装入两个资源块，区段 2 至 4 供三机组合演出随机选用。":"单个区段可以有多个分组，重复引用同一序列时只计一次。";
    filter.replaceChildren();
    for(const [key,label] of Object.entries(choices)){
      const n=subset(list,key).length;
      if(n)filter.add(new Option(label+" ("+fmt(n)+")",key));
    }
    filter.value=mode;
    if(filter.selectedIndex<0)filter.value="all";
    const rows=subset(list,filter.value);
    select.replaceChildren(...rows.map(r=>new Option(tag(name,r.index),r.index)));
    select.value=rows.some(r=>r.index===index)?index:rows[0].index;
    $("script-amount").textContent=fmt(rows.length)+" 项";
    showItem();
  }
  filter.onchange=()=>{showArchive(current,Number(select.value),filter.value);rememberArchive();};
  select.onchange=()=>{showItem();rememberArchive();};
  function showItem(){
    const r=resources[current][Number(select.value)], box=$("script-inspect");
    box.replaceChildren(el("h3",tag(current,r.index)+"　"+(r.blocks?fmt(r.blocks)+" 个动画块":"无动画块")));
    if(!r.blocks){
      box.append(el("p",current==="TRICMN"?"这里存放共用资源的偏移表。":"该区段解压后只有 64 字节，未计入动画块与关键帧总数。"));
      return;
    }
    const strip=el("div",undefined,"mini-metrics");
    for(const [k,v] of [["序列",r.sequences],["节点",r.nodes],["镜头",r.views],["关键帧",r.keys]]){
      const m=el("div");m.append(el("b",fmt(v)),el("span",k));strip.append(m);
    }
    box.append(strip,el("p",r.groups+" 个分组，其中 "+r.emptyGroups+" 个没有条目。非空分组合计引用 "+fmt(r.items)+" 次，涉及 "+r.referenced+" 条序列。单条序列最多 "+r.maxNodes+" 个节点，父子关系最深 "+r.depth+" 层。"));
    const marks=el("div",undefined,"key-types");
    for(const [kind,label] of [[128,"机体"],[129,"定位"],[130,"随体影子"],[131,"指定影子"],[132,"背景"],[133,"对白"]]){
      if(r["type"+kind])marks.append(el("span",label+" "+fmt(r["type"+kind])));
    }
    if(marks.childElementCount)box.append(marks);
    if(r.commands){
      const cmd=el("details");
      cmd.append(el("summary",fmt(r.commands)+" 条附加命令，单帧最多 "+r.maxCommands+" 条"),
        el("p",r.codes.map(([code,n])=>"编号 "+code+" × "+fmt(n)).join("　"),"mono"));
      box.append(cmd);
    }
    if(r.overEight)box.append(el("p","此条目未列入武器映射。"+r.overEight+" 条记录各含 10 条命令，超过分派函数推定的 8 个指针槽。本次只验证读取，未执行这些命令。","key-warning"));
    if(current==="TWP"){
      const refs=theatre.filter(t=>t.twp===r.index);
      if(refs.length){
        const actions=el("div",undefined,"links");
        for(const ref of refs)actions.append(link("剧场实测 "+theatreName(ref.case),"#theatre-"+ref.case.replace(".","-")));
        box.append(actions);
        if(!refs.some(t=>t.case===sample.value))showTheatre(refs[0].case);
      }
    }
  }
  for(const [label,i] of [["关键帧最多",552],["节点最多",931],["最深父链",1242],["机体反向定位",407],["多种影子尺寸",469],["长命令序列",0]]){
    $("script-picks").append(link(label+" · "+tag("TWP",i),"#scripts-TWP-"+i));
  }
  const theatreName=c=>{
    const [slot,segment]=c.split(".");
    return slot+" 第 "+segment+" 段";
  };
  for(const t of theatre)sample.add(new Option(theatreName(t.case)+"　"+tag("TWP",t.twp),t.case));
  function showTheatre(id){
    const t=theatre.find(r=>r.case===id)||theatre[0];
    sample.value=t.case;
    const area=$("theatre-path");
    $("theatre-label").textContent="已定位 "+t.matched+" 次部件创建　·　"+t.verified+" 处脚本参数";
    area.replaceChildren();
    for(const a of t.examples){
      const item=el("div",undefined,"argument");
      item.append(el("span","序列 "+a.sequence+"　节点 "+a.node+"　父 "+a.parent),
        el("code","TWP + "+a.offset+"　/　类型 "+a.kind));
      if(a.kind===129)item.append(el("b","X　"+a.sourceX+"　→　"+a.x),el("span","阵营 "+a.side+"　Y "+a.y+"　Z "+a.z));
      else item.append(el("b",a.w+" × "+a.h),el("span","脚本与影子对象宽高一致"));
      area.append(item);
    }
    $("theatre-note").replaceChildren(link("查看 "+tag("TWP",t.twp),"#scripts-TWP-"+t.twp),
      "。整段共 "+t.parts+" 次部件创建、"+fmt(t.nodes)+" 个节点、"+t.commands+" 次标准台词编排。上方只列与目标 TWP 地址对应的参数。");
  }
  function selectTheatre(id){
    showTheatre(id);
    showArchive("TWP",theatre.find(t=>t.case===sample.value).twp);
  }
  sample.onchange=()=>{selectTheatre(sample.value);updateHash("theatre-"+sample.value.replace(".","-"));};
  const caseList=$("binding-case"), turnList=$("binding-turn");
  for(const c of viewer)caseList.add(new Option(titleOf(c),c.case));
  $("binding-total").textContent=viewer.length+" 条路径　·　"+fmt(total(viewer,"nodes"))+" 个节点　·　"+total(viewer,"requests")+" 次台词请求";
  function showCase(id,turn){
    const c=viewer.find(item=>item.case===id)||viewer[0];
    caseList.value=c.case;
    const turns=[...new Set([...c.bindings,...c.dialogue.map(line=>line[0])].map(r=>r.turn))].sort((a,b)=>a-b);
    turnList.replaceChildren(...turns.map(n=>new Option("回合表 "+n,n)));
    turnList.value=turns.includes(turn)?turn:turns[0];
    $("binding-note").textContent="全程 "+c.parts+" 个部件、"+fmt(c.nodes)+" 个节点，返回设置页用时 "+fmt(c.returned)+" 帧";
    $("binding-proof").textContent=(c.disc==="jp"?"该路径来自日版原盘。":"此路径来自 v4 测试盘。与日版联合构建相比有 "+c.changed+" 处指令字不同，所查的 9 个函数均保持原版。")+
      "本次读回 "+fmt(c.checked)+" 字节，包含鉴赏入口。相对帧号从按 Start 时起算，时间记录与此前的阶段追踪独立。";
    showTurn();
  }
  function showTurn(){
    const c=viewer.find(item=>item.case===caseList.value), n=Number(turnList.value);
    const byPart=new Map(), list=$("binding-list"), cues=$("binding-cues");
    for(const r of c.bindings.filter(r=>r.turn===n)){
      const k=r.part+"."+r.tags;
      if(!byPart.has(k))byPart.set(k,[]);
      byPart.get(k).push(r);
    }
    list.replaceChildren();
    if(!byPart.size)list.append(el("p","本回合未记录到机体或影子挂接。"));
    for(const nodes of byPart.values()){
      const a=nodes[0], tags=a.tags.match(/../g).map(s=>parseInt(s,16));
      const cell=el("div",undefined,"bound-node");
      cell.append(el("small","+"+fmt(a.frame)+" 帧　部件 "+a.part+"　层 "+a.layer),
        el("b",(tags[4]?"受击":"行动")+"成员 "+tags[1]+"　→　阵营 "+tags[3]+" · 机体槽 "+tags[0]));
      for(const v of nodes){
        const name=v.kind===129?"定位":v.kind===130?"影子":"机体";
        const val=v.kind===129?"X "+v.x+"　Y "+v.y+"　Z "+v.z:v.kind===130?v.w+" × "+v.h:"继承姿态";
        cell.append(row(el("span",name+" "+v.node+"（父 "+v.parent+"）"),el("span",val)));
      }
      list.append(cell);
    }
    const lines=c.dialogue.filter(q=>q[0].turn===n);
    $("binding-cue-note").textContent=lines.length?"按实际调用顺序列出。返回 1 表示本次未选到台词，后续请求可能改用备选编号。":"这一回合没有执行标准台词编排。分屏台词走另一条路径。";
    cues.replaceChildren();
    for(const line of lines){
      const a=line[0];
      cues.append(el("b","+"+fmt(a.frame)+" 帧　"+(a.triple?"三机组合":"普通行动")+"　层 "+a.layer));
      for(const q of line){
        const item=row(el("span","角色 "+q.role+" · 编号 "+q.id),el("code",hex(q.site)),el("b",q.result?"未选中":"入队"));
        if(q.result)item.className+=" missed";
        cues.append(item);
      }
    }
  }
  function rememberCase(){updateHash("bindings-"+caseList.value+"-"+turnList.value);}
  caseList.onchange=()=>{showCase(caseList.value);rememberCase();};
  turnList.onchange=()=>{showTurn();rememberCase();};
  showArchive("TWP",407);
  showTheatre("ST7.38");
  showCase("471",1);
  return hash=>{
    const script=hash.match(/^#scripts(?:-([A-Z]+)-(\d+))?$/i);
    const live=hash.match(/^#theatre-(ST\d+)-(\d+)$/i);
    const bound=hash.match(/^#bindings(?:-(jp|\d+)(?:-(\d+))?)?$/i);
    if(script||live){
      $("scripts").open=true;
      if(script?.[1])showArchive(script[1].toUpperCase(),Number(script[2]));
      if(live)selectTheatre(live[1].toUpperCase()+"."+live[2]);
      (live?sample:$("scripts")).scrollIntoView({block:live?"center":"start"});
    }
    if(bound){
      $("bindings").open=true;
      if(bound[1])showCase(bound[1].toLowerCase(),Number(bound[2]));
      $("bindings").scrollIntoView({block:"start"});
    }
  };
}
