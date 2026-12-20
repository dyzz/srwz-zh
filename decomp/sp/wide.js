"use strict";

function initWide(data,ui){
  const {$,el,link,fmt,hex,sum,labels,textBlock,table,tr,p,small,fnLink,byName,choose}=ui;
  const {scripts,sites,runs,totals}=data;
  const twp=n=>"TWP"+String(n).padStart(4,"0");
  const lookup=new Map(scripts.map(s=>[s.twp,s]));
  const call=n=>fnLink(byName.get(n));
  const tag=n=>link(twp(n),"#scripts-TWP-"+n);
  const route=(n,t)=>"#editions-wide-"+n+(t===undefined?"":"-"+t);
  const pointNames={
    battle_layer:"标记主战斗层",battle_row:"滚动末块",battle_cull:"水平剔除",pass15:"遍历前清空影子槽",
    actor:"机体父变换",shadow:"影子父变换",panel14:"面板局部变换",material:"图元与全屏特效",
    row:"背景行起点",portrait:"人物与分屏父节点",hud_submit:"最终图元提交",display_output:"显示输出"
  };
  const events=sum(runs.map(r=>r.switches));
  const total=key=>sum(runs.map(r=>r[key]));
  const role=r=>r.role==="actor"?"机体":"影子";
  const mode=scene=>scene?"场景":"父节点";
  const f=v=>Number(v.toFixed(2)).toLocaleString("en-US");
  const tracks=scripts.flatMap(s=>s.nodes);
  const actors=tracks.filter(n=>n.role==="actor").length;
  const initial=lookup.get(245);
  const details=$("wx-detail");
  const select=$("wx-script");

  $("wx-scope").append(
    textBlock("div","wx-summary",
      textBlock("div","",el("b","已定位到源码"),p("漏边与缺角看背景和图元，机体提前露出看父子变换。实验修改涉及的 5 个战斗函数均已匹配。")),
      textBlock("div","",el("b","仍需核验显示结果"),p("人物素材边界、前后层遮挡和回地图时的最终合成仍取决于具体镜头。v21 记录累计抽样 ",fmt(data.sampled)," / ",fmt(data.mapped)," 个可映射非空脚本。"))),
    small("日版 SP 的 ",fmt(tracks.length)," 条轨道会在两种坐标基准间切换，分布在 ",scripts.length," 个武器脚本。v16 至 v21 的机体入场补偿只挂在父节点分支。切换本身是原版演出的一部分。")
  );
  for(const s of scripts){
    const opt=el("option",twp(s.twp)+" · "+s.name+(runs.some(r=>r.twp===s.twp)?"　实测":""));
    opt.value=s.twp;
    select.append(opt);
  }
  select.onchange=()=>{location.hash=route(Number(select.value));};
  for(const r of runs){
    const a=link(lookup.get(r.twp).name,route(r.twp));
    a.dataset.id=String(r.twp);
    a.append(el("span",twp(r.twp),"mono"));
    $("wx-runs").append(a);
  }

  $("wx-population").textContent=fmt(sum(Object.values(totals)))+" 条机体与影子轨道";
  const kinds=[
    ["parent","父节点","直接挂在根节点，关键帧都沿用父变换。仍需检查运动方向、角度和位置。"],
    ["scene","场景","各关键帧使用场景基准，不经过父节点补偿。"],
    ["switch","切换","同一轨道的标志会改变。这里含 "+actors+" 条机体和 "+(tracks.length-actors)+" 条影子轨道。"],
    ["nested","嵌套","有中间父节点。上层位移可能已影响它，不能直接再补一次。"],
    ["custom","指定参数","0x81 自带机体位置，0x83 自带影子尺寸。旧补偿只接受 0x80 和 0x82。"]
  ];
  $("wx-census").append(table(["类别","轨道数","如何判断"],kinds.map(([key,title,note])=>tr(title,fmt(totals[key]),note))),
    small("扫描 SP 全部 TWP 资源块，含未被分组直接引用的序列。这里统计脚本内子节点条目。同一轨道可能重复播放。"),
      small("四组即时档按首个节点更新对齐，对照 ",fmt(total("paired"))," 次调用。机体父节点分支直接修正了 ",fmt(total("changed"))," 次 X。场景分支有 ",fmt(total("wing"))," 次原点严格落在新扩展的左右区域，合计 ",fmt(total("wing_frames"))," 帧。还需检查投影后的图元、裁剪和遮挡。"),
    textBlock("div","links",link("轨道计数 ↗","../../docs/battle-wide-re1/wide-nodes.csv"),link("实测摘要 ↗","../../docs/battle-wide-re1/wide-routes.csv"),
      link("子节点的坐标分支","#nodes"),link("脚本库","#scripts-TWP-245")));
  const list=Object.entries(sites).map(([id,v])=>tr(pointNames[id],v.version,v.owner?call(v.owner):"本体外",
    ...Object.keys(labels).map(k=>el("code",hex(v[k])))));
  $("wx-hooks").append(small("核对各版本原盘和重编产物。v16、v21 的正篇地址表示对应逻辑的位置，尚未验证移植后的画面。"),
    textBlock("div","wx-scroll",table(["用途","引入","所在函数",...Object.values(labels)],list)),
    p("正篇 ",call("tick_child")," 比 SP 长 40 字节。机体和影子相对入口的偏移分别多 8、40 字节，需要按调用分支定位。"),
    small("镜头范围由 ",call("measure_view")," 计算。",call("submit_bins")," 分派图元。退出前的 ",call("tick_fade")," 和最终输出需分别核对。v16、v21 另有 4 处写入 v4 的扩展区。"),
    textBlock("div","links",link("背景图块","#tiles"),link("图元与四角","#sprites"),link("回图追踪","#editions-run"),
      link("宽屏提交源码 ↗","../../tools/widescreen/hud.S"),link("显示输出源码 ↗","../../tools/widescreen/viewport.S")));
  function scale(c){
    const box=el("div",undefined,"wx-chart");
    box.append(textBlock("div","wx-axis",el("span","−426.67"),el("span","−320"),el("span","中心 0"),el("span","+320"),el("span","+426.67")));
    for(const i of [0,1]){
      const x=c["x"+i];
      const strip=el("div",undefined,"wx-axis wx-strip");
      const marker=el("i");
      marker.style.left=Math.min(100,Math.max(0,50+100*x*3/2560))+"%";
      if(Math.abs(x)>1280/3)marker.className=x<0?"wx-before":"wx-after";
      strip.append(marker);
      const title=(i?"切换后 · ":"前一帧 · ")+mode(i?c.scene:!c.scene);
      strip.setAttribute("aria-label",title+"，合成 X "+f(x));
      box.append(textBlock("div","wx-line",el("span",title),strip,el("b",f(x))));
    }
    box.append(el("div","深色段为原 4:3，浅色段为 16:9 新增区域。箭头表示原点在画幅外。","wx-hint"));
    return box;
  }
  function run(s,r,tp){
    const c=r.changes.find(v=>v.time===tp)||r.changes[0];
    const buttons=el("div",undefined,"wx-changes");
    for(const v of r.changes){
      const a=link("时间 "+v.time+"　"+mode(!v.scene)+" → "+mode(v.scene),route(s.twp,v.time));
      if(v===c)a.setAttribute("aria-current","true");
      buttons.append(a);
    }
    const n=c.node;
    const left=textBlock("div","wx-facts",
      p(tag(s.twp)," · ",role(c)," · 资源库 ",c.bank," / 序列 ",c.sequence," / 节点 ",n),
      el("h3","局部 X　"+f(c.local0)+" → "+f(c.local1)),
      p("同一节点，脚本时间 ",c.time,"。v4 在 +",fmt(c.v4)," 帧，v21 在 +",fmt(c.v21)," 帧，均从 Start 操作结束起算。"),
      small("v21 在补偿前的合成 X 为 ",f(c.raw0)," → ",f(c.raw1),"。图中显示该节点在矩阵调用返回时的 X，已减去中心值 2,048。"));
    details.append(buttons,textBlock("div","wx-focus",left,scale(c)),
      small("本组核对 ",fmt(r.paired)," 次更新，",fmt(r.scene)," 次走场景基准。其中 ",fmt(r.wing)," 次原点落在新增侧区，分布于 ",fmt(r.wing_frames)," 帧。该数值无法判断机体最终是否可见。"));
  }
  function show(id,time){
    const s=lookup.get(id)||initial;
    const r=runs.find(v=>v.twp===s.twp);
    $("ed-status").textContent="SP · "+runs.length+" 组 ARMSX2 追踪 · "+events+" 次切换";
    select.value=s.twp;
    choose($("wx-runs"),String(s.twp));
    details.replaceChildren();
    if(r)run(s,r,time);
    else details.append(p(tag(s.twp)," · ",s.name,"。以下为关键帧中图元 +30 位 6 的变化。没有本轮对应的运行追踪。"));
    const extra=el("details");
    extra.open=!r;
    extra.append(textBlock("summary","","静态切换记录",el("span",s.nodes.length+" 条轨道")),
      textBlock("div","wx-scroll",table(["类型","库 / 序列 / 节点","脚本偏移","时间与基准"],s.nodes.map(n=>
        tr(role(n),[n.bank,n.sequence,n.node].join(" / "),el("code",n.offset),n.events.map(([t,k])=>t+" "+mode(k)).join(" → "))))));
    details.append(extra);
  }
  return show;
}
