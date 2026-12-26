"use strict";

const completionStates={match:"字节匹配",equivalent:"等价",pending:"未完成"};

function initCompletion(data,builds,items,services,ui){
  const {$,el,link,labels,textBlock,fmt,hex,sum}=ui;
  const keys=Object.keys(labels), groups={main:"动画本体",shared:"共享依赖",all:"本体＋共享"};
  const titles={total:"全部",...completionStates};
  const detail=$("cp-detail"),query=$("cp-search"),filter=$("cp-group"),results=$("cp-results");
  const percent=(n,d)=>d===0?"—":n===d?"100%":(100*n/d).toFixed(2)+"%";
  const amount=(entries,i)=>i===0?entries.length:sum(entries.map(f=>f.size));
  const choose=(list,state)=>state==="total"?list:list.filter(f=>f.status===state);
  let scope="main",unit=0,selected=null,download;
  const path=()=>"#completion"+(selected?"-"+selected.key+"-"+selected.state:"")+
    (scope==="main"?"":"-"+scope)+(unit?"-bytes":"");
  const save=()=>history.replaceState(null,"",path());

  // Use the very same records as the function and caller views, joined by edition/PC.
  function inventory(key){
    const main=items.filter(f=>key==="sp"||f[key]).map(f=>{
      const src=key==="sp"?f.sp.src:f.src;
      const group=f.sp.setup?(src.includes("/choices/")?"武器选择":"战斗准备"):
        (f.sp.area?.title||"播放关联函数");
      return {address:key==="sp"?f.sp.pc:f[key],symbol:f.name,size:key==="sp"?f.sp.size:f.size,
        status:"match",src,href:f.href,group,note:f.title};
    });
    const shared=services.filter(f=>f.entries[key]).map(f=>({
      ...f.entries[key],href:f.href,group:f.group,note:f.entries[key].owners
    }));
    const all=[...main,...shared].sort((a,b)=>Number(a.address)-Number(b.address));
    if(new Set(all.map(f=>Number(f.address))).size!==all.length)throw Error("重复的函数地址");
    const lists={all,main,shared};
    for(const [k,rows] of Object.entries(lists)){
      for(const state of Object.keys(titles)){
        const entries=choose(rows,state);
        if(data[key][k][state].some((n,i)=>n!==amount(entries,i)))throw Error("函数清单与核验记录不一致");
      }
    }
    return lists;
  }
  const functions=Object.fromEntries(keys.map(key=>[key,inventory(key)]));
  function options(id,values,change){
    const root=$(id);
    for(const [value,title] of Object.entries(values)){
      const b=el("button",title);
      b.dataset.key=value;
      b.onclick=()=>{change(value);refresh();save();};
      root.append(b);
    }
    return value=>{
      for(const b of root.children)b.setAttribute("aria-pressed",String(b.dataset.key===String(value)));
    };
  }
  const setScope=options("cp-scope",groups,k=>{scope=k;});
  const setUnit=options("cp-unit",["函数数量","代码字节"],i=>{unit=Number(i);});
  function meter(key){
    const scopes=data[key];
    const s=scopes[scope],total=s.total[unit],done=total-s.pending[unit];
    const bar=el("div",undefined,"cp-meter");
    bar.setAttribute("aria-hidden","true");
    for(const st of Object.keys(completionStates)){
      const stripe=el("i",undefined,"cp-"+st);
      stripe.style.width=100*s[st][unit]/total+"%";
      bar.append(stripe);
    }
    const ratio=part=>fmt(part.total[unit]-part.pending[unit])+" / "+fmt(part.total[unit]);
    const headline=textBlock("div","cp-percentage",el("strong",percent(done,total)),el("span",ratio(s)));
    const cell=textBlock("td","cp-rate",headline,bar);
    if(scope==="all"&&!unit)cell.append(el("small","本体 "+ratio(scopes.main)+"　共享 "+ratio(scopes.shared)));
    if(scope==="main"&&!unit){
      const main=functions[key].main;
      const prep=main.filter(f=>f.group==="战斗准备").length,weapon=main.filter(f=>f.group==="武器选择").length;
      cell.append(el("small","播放 "+(main.length-prep-weapon)+"　准备 "+prep+"　武器选择 "+weapon));
    }
    return cell;
  }
  function summary(){
    setScope(scope);
    setUnit(unit);
    const totalLabel=unit?"总字节数":"函数总数";
    $("cp-total").textContent=totalLabel;
    $("cp-context").textContent={
      main:"本体按已划定的普通战斗动画函数统计。100% 表示这些函数与各自原盘逐字节匹配。16:9 显示效果需要另行验证。",
      shared:"共享依赖是动画和其他系统都直接调用的函数，包括矩阵变换、贴图上传、音效和内存分配。分析 16:9 可优先关注绘制与变换。",
      all:"本体加上第一层直接共享调用，每版分别统计。这里的百分比不代表整款游戏或 16:9 画面验收进度。"
    }[scope];
    $("cp-context").append(" ",scope==="shared"?link("查看投影调用 →","#editions-service-project_vector"):link("查看 16:9 分析 →","#editions-wide"));
    $("cp-note").textContent=[
      {all:"动画本体及一层直接共享调用",main:"战斗准备、武器选择及动画播放",shared:"仅计动画直接调用的共享函数"}[scope],
      unit?"只计函数体，单位 B":"同一版本、同一地址只计一次"
    ].join(" · ");
    const tbody=$("cp-rows");
    tbody.replaceChildren();
    for(const key of keys){
      const head=textBlock("th","",el("b",labels[key]),el("span",builds[key].member,"mono"));
      head.scope="row";
      const row=textBlock("tr","",head);
      for(const state of Object.keys(titles)){
        const title=state==="total"?totalLabel:titles[state];
        const n=fmt(data[key][scope][state][unit]);
        const b=el("button",n);
        b.setAttribute("aria-label",[labels[key],title,n,unit?"字节":"个函数"].join(" "));
        b.setAttribute("aria-controls","cp-detail");
        b.setAttribute("aria-expanded",String(selected?.key===key&&selected.state===state));
        b.title="查看"+labels[key]+" · "+titles[state]+"明细";
        b.append(el("small",title));
        b.onclick=()=>{
          selected={key,state};refresh();save();
          if(detail.getBoundingClientRect().top>innerHeight-220)detail.scrollIntoView({block:"start"});
        };
        row.append(textBlock("td","cp-"+state,b));
      }
      row.append(meter(key));
      tbody.append(row);
    }
  }

  function exportRows(key,state,visible){
    const a=$("cp-export");
    if(download)URL.revokeObjectURL(download);
    a.hidden=!visible.length;
    if(a.hidden)return;
    const rows=[["版本","原盘","范围","模块","地址","函数","函数体字节","状态","源码","源码名称","核验记录"]];
    for(const f of visible)rows.push([labels[key],builds[key].member,f.owners?"共享":"本体",f.group,
      hex(f.address),f.symbol,f.size,titles[f.status],f.src,f.alias||(!f.owners?f.symbol:""),f.proof]);
    const tsv="\ufeff"+rows.map(r=>r.join("\t")).join("\r\n")+"\r\n";
    download=URL.createObjectURL(new Blob([tsv],{type:"text/tab-separated-values;charset=utf-8"}));
    a.href=download;
    a.download=["battle",key,scope,state].join("-")+".tsv";
    a.textContent="导出 "+fmt(visible.length)+" 项 ↓";
  }
  function list(){
    const {key,state}=selected;
    const input=query.value.trim().toLowerCase().replace(/^(?:0x)?00(?=[a-f\d]{6}$)/,"").split(/\s+/);
    const visible=choose(functions[key][scope],state).filter(f=>{
      if(filter.value&&f.group!==filter.value)return false;
      const terms=[f.symbol,f.alias,f.group,f.address,f.src,f.note,titles[f.status]].join(" ").toLowerCase();
      return input.every(t=>terms.includes(t));
    }).sort((a,b)=>unit?b.size-a.size||Number(a.address)-Number(b.address):Number(a.address)-Number(b.address));
    $("cp-found").textContent=fmt(visible.length)+" 个函数 · "+fmt(amount(visible,1))+" B";
    exportRows(key,state,visible);
    results.replaceChildren();
    results.scrollTop=0;
    if(!visible.length){
      const empty=state==="equivalent"?"这个范围内没有只通过等价核验的函数。":"这个范围内没有"+titles[state]+"的函数。";
      results.append(el("p",query.value?"没有符合搜索条件的函数。":empty));
      return;
    }
    const fragment=document.createDocumentFragment();
    for(const f of visible){
      const name=link(f.symbol,f.href);
      name.className="mono";
      name.title=f.alias&&f.alias!==f.symbol?"源码名称 "+f.alias:f.note;
      const status=f.src?link(titles[f.status]+" ↗",f.src):el("span",titles[f.status]);
      status.className="cp-"+f.status;
      if(f.src)status.title=f.src;
      fragment.append(textBlock("div","cp-item",el("code",hex(f.address)),name,el("span",f.group),
        el("span",fmt(f.size)+" B"),status));
    }
    results.append(fragment);
  }
  function refresh(){
    summary();
    detail.hidden=!selected;
    if(!selected)return;
    const {key,state}=selected;
    $("cp-selection").textContent=[labels[key],groups[scope],titles[state]].join(" · ");
    const rows=choose(functions[key][scope],state);
    const breakdown=new Map();
    for(const f of rows){
      if(!breakdown.has(f.group))breakdown.set(f.group,[]);
      breakdown.get(f.group).push(f);
    }
    filter.replaceChildren();
    for(const [k,entries] of [["",rows],...breakdown]){
      const n=fmt(amount(entries,unit))+(unit?" B":"");
      const o=el("option",(k||"全部模块")+"　"+n);
      o.value=k;
      filter.append(o);
    }
    query.value="";
    list();
  }
  query.oninput=filter.onchange=list;
  $("cp-close").onclick=()=>{
    const b=$("cp-rows").querySelector('[aria-expanded="true"]');
    selected=null;detail.hidden=true;
    b.setAttribute("aria-expanded","false");b.focus();save();
  };
  refresh();
  return hash=>{
    const m=hash.match(/^#completion(?:-(original|best|sp)-(total|match|equivalent|pending))?(?:-(main|shared|all))?(-bytes)?$/);
    if(!m)return;
    selected=m[1]?{key:m[1],state:m[2]}:null;
    scope=m[3]||"main";unit=Number(!!m[4]);
    refresh();
    $("completion").scrollIntoView({block:"start"});
  };
}
