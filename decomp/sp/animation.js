"use strict";

function initAnimation(data,core,{$,el,link,fmt,hex,sum,bodyLink}){
  const {helpers,info}=data, w=info.window, mw=info.mw;
  const lookup=new Map(helpers.map(f=>[f.pc,f]));
  const labels={
    "0x2e89c0":["初始化对象池","把 1,280 个标签串在首尾哨兵之间。图元、动画节点和绘制包共用这段代码，每项分别前进 64、512 和 8 字节。"],
    "0x30f180":["取得文件编号","载入动画资源时，先在栈上拼接 host: 前缀和文件名，再向文件系统查询编号。"],
    "0x30f1b0":["读取索引","10 个分段索引使用标志 1。人物、机体、武器和背景的四张索引表使用标志 0。"],
    "0x174c10":["预载机体图标","世界阶段 34 读取队员结构 +192 的机体编号，经 0x456700 映射成图标键。256 项缓存里没有这个键时才请求图块。"],
    "0x174320":["计算图标位置","查询相同的图标键。槽号低四位决定行号，每行高 48 像素。宽度由机体属性选为 32 或 64，四个槽共用一页调色板。"],
    "0x181fd0":["开始读入头像","分别保存剩余读取数和复制数。先发出第一笔读取，编号 −1 转为 0，随即扣减剩余读取数。"],
    "0x182060":["轮询头像加载","前一张交给解码器后开始读取下一张。每张占 0x4200 字节，按剩余数量的奇偶切换两个缓冲区，所有复制完成时返回 0。"],
    "0x18f930":["写入命中反馈","根节点命令 7 在命中且允许反馈时调用。写入两路时间和强度，返回后调用方把强度字节改成 0、255、0、255。"]
  };
  const items=Object.keys(labels).map(pc=>lookup.get(pc));
  const path=pc=>"#animation-"+pc.slice(2);
  const helperLink=pc=>link(lookup.get(pc).name,path(pc));
  const first=items[0].pc;
  $("step").textContent=info.step;
  $("added").textContent="新增 "+helpers.length+" 个区间外函数 · "+fmt(sum(helpers.map(r=>r.size)))+" 字节";
  $("latest").onclick=()=>{
    if(location.hash===path(first))route(location.hash);
    else location.hash=path(first);
  };
  $("animation-total").textContent=mw.functions+" 个函数　·　"+fmt(mw.checked_bytes)+" 字节一致";
  const segments=[
    ["核心区",core.functions+" 个函数",fmt(core.size)+" B，含对齐"],
    ["首尾相邻",w.functions-core.functions+" 个函数","整段 "+fmt(w.size)+" B"],
    ["其他地址",mw.functions-w.functions+" 个函数",fmt(data.text-w.size)+" B，分段核验"],
    ["数据",data.tables+" 组表",fmt(data.tablebytes)+" B"]
  ];
  for(const [k,v,sub] of segments){
    const node=el("div");
    node.append(el("span",k),el("strong",v),el("small",sub));
    $("animation-proof").append(node);
  }
  $("animation-checks").textContent="以 battle_drive 为入口，单独链接 "+info.objects+" 个目标文件，不含鉴赏菜单。"
    +"代码范围 ["+hex(w.start)+", "+hex(w.end)+") 连续匹配，另有 "+(mw.functions-w.functions)+" 个区间外函数。"
    +"共核对 "+fmt(mw.r26)+" 条直接调用或尾跳转，"+fmt(mw.internal_r26)+" 条指向本次构建的函数，其余指向 "+data.external+" 个外部地址。"
    +"b50、b52 配合 GNU ld 与 MWLDPS2 的结果均一致。"+fmt(sum(Object.values(info.mutations)))+" 处单字节改动全部准确定位。";
  for(const f of items){
    const b=link("",path(f.pc));
    b.append(el("span",labels[f.pc][0]),el("small",hex(f.pc),"mono"));
    $("helper-list").append(b);
  }
  function select(pc){
    const f=lookup.get(pc)||lookup.get(first);
    for(const b of $("helper-list").children){
      if(b.hash===path(f.pc))b.setAttribute("aria-current","true");
      else b.removeAttribute("aria-current");
    }
    const panel=$("helper-panel");
    const meta=hex(f.pc)+"　·　"+fmt(f.size)+" B　·　"+(f.adjacent?"首尾相邻":"其他地址");
    panel.replaceChildren(el("div",meta,"kicker"),el("h3",f.name,"mono"),el("p",labels[f.pc][1]));
    const links=el("div",undefined,"links");
    links.append(link("查看源码 ↗",f.src),link("追踪到这里","#flow-"+f.pc.slice(2)));
    panel.append(links,el("h4","调用位置　"+f.callers.length+" 处"));
    const grouped=new Map();
    for(const r of f.callers){
      if(!grouped.has(r.pc))grouped.set(r.pc,[]);
      grouped.get(r.pc).push(hex(r.site));
    }
    for(const [owner,sites] of grouped){
      panel.append(link(f.callers.find(c=>c.pc===owner).name,bodyLink(owner)),
        el("div",sites.join("　"),"mono helper-sites"));
    }
    if(f.calls.length){
      panel.append(el("h4","继续调用"));
      const unique=new Map(f.calls.map(c=>[c.target,c.symbol]));
      for(const [target,name] of unique)panel.append(el("div",hex(target)+"  "+name,"mono helper-sites"));
    }
    const check=el("details");
    check.append(el("summary","函数与连续段 SHA-256"),el("p",f.sha,"mono"),el("p",w.sha256,"mono"));
    panel.append(check);
  }
  function route(hash){
    const target=hash.match(/^#animation(?:-([\da-f]{6}))?$/i);
    if(target){
      $("animation").open=true;
      if(target[1])select("0x"+target[1].toLowerCase());
      const narrow=window.matchMedia("(max-width:720px)").matches;
      $(target[1]&&narrow?"helper-list":"animation").scrollIntoView({block:"start"});
    }
  }
  const runs=data.live.slice(1);
  const total=k=>sum(runs.map(r=>r[k]));
  const rt=$("helper-runtime");
  const choose=el("select");
  choose.id="helper-case";
  const captions={jp:"日版 · 默认设置",jp_wide:"日版 · 机体 16",jp_feedback:"日版 · 命中反馈"};
  for(const r of runs)choose.add(new Option(captions[r.case]||"v4 · TWP"+r.case.padStart(4,"0"),r.case));
  const controls=el("div",undefined,"q-select"),label=el("label","普通鉴赏即时档");
  label.htmlFor=choose.id;
  const outcome=el("span"),detail=el("p");
  detail.setAttribute("aria-live","polite");
  controls.append(label,choose,outcome);
  rt.append(el("h3","ARMSX2　·　冷启动与 "+runs.length+" 场普通鉴赏"),
    el("p","日版冷启动读入 "+data.live[0].indices+" 个分段索引和 "+data.live[0].file_ids+" 个文件编号。战斗中共核对 "+
       fmt(total("links"))+" 个池节点、"+fmt(total("regular")+total("wide"))+" 次图标查询、"+total("portraits")+" 张头像。"+
       total("menu")+" 次菜单头像请求按调用来源剔除。"),controls,detail);
  function display(){
    const r=runs.find(item=>item.case===choose.value);
    outcome.textContent="+"+fmt(r.frames)+" 帧返回　·　"+(r.changed?"v4 与日版有 "+r.changed+" 处指令差异，均在 8 个函数外":"日版 EE 回读与构建完全一致");
    detail.textContent="机体图标预载命中 "+r.cached+" 次，新载入 "+r.loads+" 次。32×48 图标 "+fmt(r.regular)+" 次，64×48 图标 "+fmt(r.wide)+" 次。"+
      "共 "+r.batches+" 批头像、"+r.portraits+" 张，轮询 "+r.polls+" 次。"+
      (r.hits?"行动设置由 0x20 改为 0xA0，启动后第 "+fmt(r.feedback)+" 帧写入两路反馈参数。未测量手柄振动。":"本场没有进入命中反馈函数。");
  }
  choose.onchange=display;
  choose.value="jp_feedback";
  display();
  const evidence=el("div",undefined,"links");
  evidence.append(link("实测记录 ↗","../../docs/battle-wide-re1/helpers.csv"),link("记录复算 ↗","../../docs/battle-wide-re1/check_helpers.py"));
  rt.append(evidence);
  select(first);
  return {route,has:pc=>lookup.has(pc),link:helperLink};
}
