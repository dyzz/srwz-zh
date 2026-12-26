"use strict";

const setupDescriptions={
  choose_form:["选择分屏武器","按顺序检查 21 个武器槽，遇到优先武器立即返回。若没有，按三类优先级把选中的最后一个候选写入备用槽。"],
  link_slot:["定位合体攻击成员","按组合编号低 8 位选择一行，查找首个符合有符号机体编号的成员。初版与 The Best 接受 35 组，SP 多一组。"],
  list_variants:["转交武器变体查询","从小队记录的成员数组取机体指针，再跳入共用的武器查询服务。其余 5 个参数原样转交。"],
  begin_battle_setup:["绑定战斗输入","记录交战双方和结算结果的地址，把动画输出指向固定的上下文，尾调用 init_battle_info。"],
  gather_members:["收集参战成员","先加入发起方，再从每个结果取攻受双方，最后补齐队长、合体攻击和支援成员。"],
  add_member:["登记机体和驾驶员","跳过空指针、HP 为零和重复的机体。每侧可登记八个槽位，每个机体最多记录七名驾驶员。"],
  find_member:["定位机体槽位","按机体指针在两侧已登记的列表中查找，返回侧别和槽号。没有找到时两项均写入 −1。"],
  build_teams:["选择阵营和背景","先按阵营编号排序。用小队的地图坐标取地块，再按高度选地形表的背景编号。登记机体后单独统计普通成员。"],
  attack_kind:["转换普通攻击类型","根据攻击方和目标记录查询攻击类型。类型 2 至多检查 21 条变体记录，并按标志优先级决定结果。"],
  source_kind:["转换分屏攻击类型","把出手记录与交战信息中的类型字段合并，决定分屏攻击使用的模式。"],
  clear_work:["清空单次行动","清空这次行动的 68 字节工作记录。最多准备三次行动。"],
  no_target:["保留未承伤槽位","援护防御可以同时保留被保护成员和实际承伤成员。前者写入机体槽号，伤害等字段置零。"],
  reset_outcome:["重置受击字段","仅清空稍后可能按条件填写的受击字段。其余字段由调用方处理。"],
  fill_target:["转换受击结果","从结算记录填写受击机体、费用、反应、特效、伤害和援护状态。SP 会在特定标志组合下屏蔽两个备用效果位。"],
  collect_split_sources:["收集分屏攻击方","读取结果标志 0x8000 对应的攻击，最多写入两个分屏槽位，同时记录援护状态。"],
  collect_split_hits:["收集分屏目标","在对应行动偏移 +192 的独立区域写入分屏受击记录。"],
  collect_sources:["收集普通攻击方","从第一条非分屏结果取得普通攻击，再处理合体、后备和连接信息。"],
  collect_hits:["收集普通目标","单体攻击按援护状态确定占位顺序，多目标攻击依次写入各个目标。"],
  build_action:["写入行动数据","把普通和分屏两组攻击、受击记录以及费用写入同一条 304 字节的行动记录。"],
  configure_playback:["配置播放参数","根据关卡资料或单独指定的演出编号调用模式选择函数，正篇传五个参数，SP 传六个。"],
  prepare_animation:["生成战斗动画数据","准备双方机体和背景，按结算顺序填写行动，再设置播放模式。返回后这份上下文会交给 open_animation。"]
};

function initSetup(setup,ui){
  const {$,el,link,fmt,labels,choose,textBlock,small,fnLink,byName,table,tr}=ui;
  const tabs=$("ed-battles"), panel=$("ed-encounter");
  const names={
    original:"初版 · 反击",best:"The Best · 反击",counter:"SP · 战舰反击",split:"三对三",
    evasion:"默认应战",defend:"选择防御",evade:"选择回避",glomar:"五名驾驶员",
    baldios:"三人机体",rocket:"再度交战",cover:"关闭援护",guard:"开启援护",
    tri:"TRI 阵形",center:"Center 阵形",wide:"Wide 阵形",triple:"TRI 武器"
  };
  const id=r=>r.edition==="sp"?r.case:r.edition;
  const samples=new Map(setup.runs.map(r=>[id(r),r]));
  const anchor=key=>"#editions-setup-"+key;
  const jump=(name,title)=>fnLink(byName.get(name),title||setupDescriptions[name]?.[0]||name);
  const unit=(team,slot)=>"机体 "+team.actors[slot].unit;
  for(const key of samples.keys()){
    const a=link(names[key],anchor(key));
    a.dataset.id=key;
    tabs.append(a);
  }
  function members(team,side){
    const box=el("div",undefined,"ed-live");
    const layer=team.forced?"强制上层":["地表","上层","下层"][team.layer];
    box.append(textBlock("div","ed-live-title",el("strong",side),jump("build_teams","背景 "+team.background)),
      el("p","坐标 ("+team.x+", "+team.y+")　→　地块 "+team.tile+"　→　"+layer+"　→　"+team.background));
    const lines=team.actors.map((actor,j)=>tr("#"+j,actor.unit,fmt(actor.hp),actor.en,actor.faces.join(" · ")));
    box.append(table(["槽","机体 ID","HP","EN","头像 ID"],lines));
    return box;
  }
  function groups(r,t,index){
    const side=r.teams[t.side], other=r.teams[1-t.side];
    const read=(sources,hits,method)=>{
      const from=sources.map(([slot,mode,cost,weapon])=>{
        const s=el("span",unit(side,slot)+" #"+slot+(weapon>=0?" · 武器 "+weapon:""));
        s.title="模式 "+mode+" · 消耗 "+cost+" · 武器字段 "+weapon;
        return s;
      });
      const to=hits.map(([slot,damage,flag,kind,expense,empty])=>{
        const label=empty?"保留位置":flag===2?"回避":flag===1?"无伤害":"伤害 "+fmt(damage);
        const node=textBlock("span","",unit(other,slot)+" #"+slot+"　",empty?jump("no_target",label):el("b",label));
        node.title="伤害 "+damage+" · 标志 "+flag+" · 类别 "+kind+" · 费用 "+expense;
        return node;
      });
      return tr((index+1)+" · "+(t.side===r.side?"先手":"应对"),
        jump(method,method==="collect_hits"?"普通":"分屏"),textBlock("div","ed-slot",...from),textBlock("div","ed-slot",...to));
    };
    const lines=[];
    if(t.split.length)lines.push(read(t.split,t.separate,"collect_split_hits"));
    if(t.sources.length||t.hits.length)lines.push(read(t.sources,t.hits,"collect_hits"));
    return lines;
  }
  function compare(key){
    const guard=key==="guard"||key==="cover";
    const pair=guard?["cover","guard"]:["evasion","defend","evade"];
    if(!pair.includes(key))return null;
    const strip=el("div",undefined,"ed-variants");
    for(const k of pair){
      const action=samples.get(k).turns[0];
      const a=link("",anchor(k));
      const amounts=action.hits.map(h=>h[5]?"0（占位）":fmt(h[1])).join(" + ");
      a.append(el("span",names[k]),el("b",amounts),el("small",action.flags.at(-1),"mono"));
      a.title="首次行动 · 普通目标伤害和结果标志";
      if(k===key)a.setAttribute("aria-current","true");
      strip.append(a);
    }
    return strip;
  }
  const forms=["tri","center","wide","triple"];
  function formations(key){
    const strip=el("div",undefined,"ed-formations");
    for(const k of forms){
      const r=samples.get(k), a=r.turns[0];
      const item=link("",anchor(k));
      const targets=new Set([...a.hits,...a.separate].map(h=>h[0]));
      item.append(el("b",names[k]),el("span","普通 "+a.sources.length+"　分屏 "+a.split.length),
        el("span",targets.size+" 个目标　·　"+(a.triple?"三机齐射":"普通武器")));
      if(k===key)item.setAttribute("aria-current","true");
      strip.append(item);
    }
    return strip;
  }
  return function render(key){
    if(!samples.has(key))key="wide";
    const r=samples.get(key);
    choose(tabs,key);
    const stat=Object.keys(r.counts).length;
    $("ed-status").textContent=setup.runs.length+" 组实战　·　每组两次冷启动验证";
    panel.replaceChildren();
    const timing=el("div",undefined,"ed-handoff");
    for(const [name,frame,title] of [["begin_battle_setup",r.begin,"绑定输入"],["prepare_animation",r.finish,"准备完成"],
      ["open_animation",r.open,"打开动画"],["start_battle",r.start,"建立战斗世界"],["battle_tick",r.tick,"首次播放更新"]]){
      timing.append(textBlock("div","",jump(name,title),el("b","+"+frame+" 帧")));
    }
    panel.append(textBlock("div","ed-detail-title",el("h3",labels[r.edition]+"　·　关卡索引 "+r.stage+"　·　"+names[key].split(" · ").pop()),
      el("span",fmt(r.context)+" B 上下文一致","ed-tag identical")),timing);
    const variants=compare(key);
    if(variants)panel.append(el("p","同一敌袭，首次普通攻击的伤害与结果标志"),variants);
    if(forms.includes(key))panel.append(el("p","前三组保持队长和武器不变。最后一组改由机体 14 带队，在 TRI 阵形发动 TRI 武器。以下统计第一次行动。"),formations(key));
    panel.append(table(["行动","组别","出手机体与槽号","目标与结果"],r.turns.flatMap((t,i)=>groups(r,t,i))));
    panel.append(textBlock("div","ed-squads",members(r.teams[r.side],"先手小队"),members(r.teams[1-r.side],"应对小队")));
    panel.append(small("以确认战斗为第 0 帧。准备完成和打开动画时的上下文完全一致。",jump("configure_playback","播放模式 "+r.mode),
      "，序列位 "+r.sequence+"，关卡参数 "+r.cue+"。槽号从 0 开始。",r.edition==="sp"?"":link("从首帧查看完整播放与回图","#editions-run-normal-"+r.tick)));
    const chips=el("div",undefined,"ed-counts");
    for(const entry of setup.items){
      const n=r.counts[entry.name]||0;
      const a=jump(entry.name);
      a.append(el("b",n));
      a.title=entry.name+" · 调用 "+n+" 次";
      if(!n)a.className="ed-unused";
      chips.append(a);
    }
    panel.append(el("h3","这次执行了 "+stat+" / "+setup.items.length+" 个准备函数"),chips,
      small("外部服务调用 "+r.services+" 次。C 复算按顺序校验参数，使用实测返回值。初始化和完成时分别比对整份上下文，另核对 308 字节准备记录。"));
    if(r.helpers.length)panel.append(small(...r.helpers.map((h,i)=>textBlock("span","",jump(h.name)," #"+(i+1)+"　检查 "+h.examined.length+" 个槽，选中武器 "+h.slot+"。　"))));
    if(r.case==="triple")panel.append(small("两名僚机分别检查 2、3 个槽位，选中 1 和 2。",link("查看共享的 TRI 选择函数","#editions-service-secondary_form")));
    const details=el("details");
    details.append(el("summary","结果标志和上下文校验值"));
    r.turns.forEach((t,i)=>details.append(small("行动 "+(i+1)+"　",el("code",t.flags.join(" · ")),"　模式 "+t.mode+"　跳过标志 "+t.skip)));
    details.append(textBlock("div","ed-hash","上下文 SHA-256",el("code",r.context_sha)));
    panel.append(details);
  };
}
