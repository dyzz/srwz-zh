"use strict";
const $ = (id) => document.getElementById(id);
const show = (id, value) => { $(id).textContent=value; };
const html = (id, value) => { $(id).innerHTML=value; };
const pct = (n) => n==null || n==="" ? "—" : (100*Number(n)).toFixed(2)+"%";
const count = (n) => Number(n).toLocaleString("en-US");
const code = (n) => "TWP"+String(n).padStart(4,"0");
const signed = (n) => (n>=0?"+":"")+n;
const fixed = (n,k=2) => n==null?"—":Number(n).toFixed(k);
const esc = s => String(s??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const row = cells => "<tr>"+cells.map(s=>"<td>"+s+"</td>").join("")+"</tr>";
const stat = (title,value,note) => "<div><small>"+title+"</small><b>"+value+"</b>"+(note?"<span class='muted'>"+note+"</span>":"")+"</div>";
function segment(id,options,value,onSelect){
  const target=$(id);
  target.replaceChildren();
  for(const [key,title] of options){
    const b=document.createElement("button");
    b.type="button"; b.className=key===value?"on":""; b.textContent=title;
    b.setAttribute("aria-pressed",key===value?"true":"false");
    b.onclick=()=>onSelect(key);target.append(b);
  }
}
if(!window.PROOF) {
  document.querySelector("main").textContent="未加载本机截图索引。请在实验分支的 work/widesim/site 目录查看核对页。";
  throw new Error("Missing local proof.js");
}
const {labels,cases,stats}=window.PROOF;
const unit = n => labels[n]||code(n);
const weapon = n=>PROOF.weapon?.[n]||"";
const actorStats = window.ABLATION||[];
const groupRules=[
 ["new","新实测",x=>x.source==="fresh"],
 ["actors","机体",x=>x.kind==="actor"],
 ["old","历史漏边",x=>x.kind==="edge"&&x.source!=="fresh"],
 ["normal","正常对照",x=>x.state==="normal"],
 ["diff","边线误差",x=>x.kind==="sensor"]
];
const bucket = key=>cases.filter(groupRules.find(g=>g[0]===key)[2]);
const def=cases.find(q=>q.name==="111-1073");
let group="new",active=def,version=21,view="sim",offset=0;
const leftLabel = q => code(q.twp)+"　"+unit(q.twp)+"　+"+q.name.split("-")[1]+" · "+q.label;
function selectCase(q,ver,jump=false){
  if(!q)return;
  active=q;
  if(!bucket(group).includes(q))group=groupRules.find(g=>g[2](q))[0];
  version=q.versions.includes(Number(ver))?Number(ver):q.versions.at(-1);
  offset=0;
  if(jump)$("gallery").scrollIntoView();
  navGallery();
}
function navGallery(){
  const items=bucket(group);
  segment("groups",groupRules.map(([id,title])=>[id,title+" "+bucket(id).length]),group,key=>{group=key;selectCase(bucket(key)[0]);});
  $("cases").replaceChildren(...items.map(q=>new Option(leftLabel(q),q.id,false,q===active)));
  segment("versions",active.versions.map((v,i)=>[v,"v"+v+(active.versions.length===2?(i?" 后":" 前"):"")]),version,v=>{
    version=v;navGallery();
  });
  show("stamp",code(active.twp)+"　"+(active.source==="fresh"?"新实测 · 脚本时钟":"历史 · 鉴赏帧")+" +"+active.name.split("-")[1]);
  show("caseTitle",unit(active.twp)+(weapon(active.twp)?"　/　"+weapon(active.twp):"")+"　·　"+active.label);
  let tag={confirmed:"实测可见缺口",normal:"正常对照",uncertain:"待判",exposed:"确认宽屏多露出",miss:"信号漏报",extra:"信号多报",before:active.versions.at(-1)===version?"历史改动后":"历史改动前"}[active.state];
  show("verdict",tag);
  $("verdict").className=["confirmed","exposed"].includes(active.state)?"red":active.state==="normal"?"":"warn";
  show("caseReason",active.label+"　·　中心帧观察");
  show("comment",active.note);
  const url=new URL(location.href);
  url.hash="case="+active.id+"&v="+version;
  if(url.href!==location.href)history.replaceState(null,"",url);
  render();
}
function route(){
  const p=new URLSearchParams(location.hash.slice(1));
  const q=cases.find(s=>s.id===p.get("case"));
  if(q)selectCase(q,p.get("v"),true);
  else if(!$("cases").children.length){
    const prev=location.hash;
    navGallery();
    if(prev)location.hash=prev;
  }
}
function drawImage(target,path,label,classic=false,crop=false){
  target.replaceChildren();
  if(!path){target.textContent="无唯一游标 · 本帧不计分";return;}
  const a=document.createElement("a");
  a.href=path;a.target="_blank";a.rel="noopener";
  a.className=classic?"classic":"";
  a.title=label+" · 点击查看原始缓冲区";
  const image=document.createElement("img");
  image.alt=label;image.src=path;
  if(crop){
    for(let i=0;i<2;i++){
      const part=document.createElement("div");part.className="crop";
      const item=image.cloneNode();item.alt+=" · "+(i?"右":"左");part.append(item);a.append(part);
    }
  }else a.append(image);
  target.append(a);
}
function render(){
  const series=active.items[version];
  let i=series.findIndex(f=>f.delta===offset);
  if(i<0){i=series.findIndex(f=>!f.delta);offset=0;}
  const f=series[i], fresh=active.source==="fresh";
  const options=[["sim","从头模拟"]];
  if(f.warm)options.push(["warm","即时档续算"]);
  if(f.err)options.push(["err","差值"]);
  if(!options.some(opt=>opt[0]===view))view="sim";
  segment("views",options,view,v=>{view=v;render()});
  let isWarm=view==="warm",rightTitle={sim:"离线 · 从头模拟",warm:"离线 · 即时档续算",err:"从头模拟 · 误差分布"}[view];
  show("realTitle","实测 · ARMSX2　v"+version);
  show("simTitle",rightTitle);
  show("rMeta",(fresh?"实测 +":"鉴赏 +")+f.actual);
  show("sMeta",isWarm?"同档复算":f.valid?"tick "+f.t:"无法对齐");
  $("zone").hidden=!$("zoom").checked;
  $("stage").style.setProperty("--zoomY",$("zone").value+"%");
  $("stage").className="screens"+($("bounds").checked?" guides":"")+($("zoom").checked?" zoom":"");
  drawImage($("reality"),f.a,"v"+version+" ARMSX2",false,$("zoom").checked);
  drawImage($("simulation"),f[view],rightTitle,false,$("zoom").checked);
  $("legend").hidden=view!=="err";
  const s=$("slider");s.max=series.length-1;s.value=i;s.disabled=series.length===1;
  $("previous").disabled=i===0;$("next").disabled=i===series.length-1;$("zero").disabled=!f.delta;
  show("counter",signed(f.delta)+" 帧");
  let correct=f.valid||isWarm;
  const rate=isWarm?f.wp:f.ep8,mean=isWarm?f.wmae:f.emae;
  html("readout",stat("左右扩展区达标",correct?pct(rate):"—","最大通道误差 ≤ 8")+
       stat("扩展区平均误差",correct?fixed(mean,3):"—","按 RGB 通道平均，满量程 255")+
       stat("目标脚本偏移",f.valid?"0x"+f.seq.toString(16).toUpperCase():"—",f.valid?"时钟 "+f.clock:"没有唯一游标")+
       stat("机体对侧翼的贡献",f.valid?count(f.wing):"—","触发观察条件的最大单体场像素"));
  let flags=f.valid?[...f.flags,...(f.actor?["机体强信号"]:f.wing?["机体观察"]:[])]:[];
  show("flag",f.valid?"从头模拟的本帧信号　"+(flags.length?flags.join(" · "):"无阈值触发"):"无法确认与实测脚本游标一一对应，排除出从头模拟的统计。");
  show("hint","对白文字、小头像和部分数值没有离线绘制。下方暗区不计入上方达标率。点击图片可查看原始 640 × 448 缓冲区，左右键切帧。"+($("zoom").checked?" 放大图显示左右各 160 列，可切换上下区域。":""));
  showActorProof(f);
  const aux=$("others");aux.replaceChildren();
  const otherLabel="实测 · v"+(f.baseVer||4);
  for(const [key,title]of [["c","同档关闭宽屏"],["base",otherLabel],["warm","即时档续算"],["err","从头模拟误差"],["sim","从头模拟"]]){
    if(key===view||!f[key])continue;
    const figure=document.createElement("figure");
    figure.innerHTML="<figcaption><span>"+title+"</span><em>"+(key==="c"?"4:3":key==="warm"?pct(f.wp):key==="err"?"超过 8 亮起":"16:9")+"</em></figcaption><div class='image'></div>";
    drawImage(figure.lastChild,f[key],title,key==="c");
    aux.append(figure);
  }
}
function showActorProof(f){
  const paired=actorStats.filter(q=>q.key===active.name&&q.delta===f.delta);
  const base=paired.find(q=>q.v===0),v=paired.find(q=>q.v===version);
  $("attribution").hidden=!(base&&v);
  if(!base||!v)return;
  show("attrCode","slot "+v.slot+" · +0x"+v.tag.toString(16).toUpperCase());
  const title="移除后，原画幅内 "+count(base.impact)+" 个像素变化，v"+version+" 全幅 "+count(v.impact)+" 个，左右扩展区 "+count(v.sides)+" 个。";
  const align=v.test?"扩展区内，实测有 "+count(v.with_better)+" 个像素更接近保留机体的结果，"+count(v.without_better)+" 个更接近移除后的结果，"+count(v.tie)+" 个无差别。":"";
  show("attrSummary",title+align);
  const pictures=$("attrPics");pictures.replaceChildren();
  for(const [shot,key,name] of [[base,"mask","4:3 机体影响范围"],[v,"mask","宽屏机体影响范围"],[v,"absent","宽屏移除机体后"]]){
    const file="frames/omit-"+active.name+"-"+shot.v+"-"+f.delta+"-"+key+".png";
    const figure=document.createElement("figure");
    figure.innerHTML="<figcaption><span>"+name+"</span></figcaption><div class='image'></div>";
    drawImage(figure.lastChild,file,name,!shot.v);
    pictures.append(figure);
  }
}
function caseStep(d){
  const list=bucket(group);selectCase(list[(list.indexOf(active)+d+list.length)%list.length]);
}
$("cases").onchange=e=>selectCase(cases.find(x=>x.id===e.target.value));
$("backCase").onclick=()=>caseStep(-1);$("nextCase").onclick=()=>caseStep(1);
$("slider").oninput=e=>{offset=active.items[version][Number(e.target.value)].delta;render()};
$("bounds").onchange=$("zoom").onchange=$("zone").onchange=render;
$("next").onclick=()=>{offset++;render()};$("previous").onclick=()=>{offset--;render()};$("zero").onclick=()=>{offset=0;render()};
window.addEventListener("keydown",e=>{
  if(e.target.matches("input,select,textarea")||e.altKey||e.metaKey||e.ctrlKey)return;
  if(e.key==="ArrowRight")$("next").click();if(e.key==="ArrowLeft")$("previous").click();
});
window.addEventListener("hashchange",route);
route();
function score(group){
  const c={TP:0,TN:0,FP:0,FN:0,unmatched:0};
  group.forEach(r=>c[r.result]++);
  const n=c.TP+c.FP+c.TN+c.FN,ratio=(a,b)=>b?a/b:null;
  return {...c,n,acc:ratio(c.TP+c.TN,n),prec:ratio(c.TP,c.TP+c.FP),recall:ratio(c.TP,c.TP+c.FN)};
}
const pixel=(run,part="all")=>PROOF.pixels.find(r=>r.run===run&&r.version==="21"&&r.partition===part);
const sig=(run,part="all",sensor="legacy")=>PROOF.signals.find(r=>r.run===run&&r.version==="21"&&r.partition===part&&r.sensor===sensor);
const gold=(run="full",kind="edge",part="all")=> score(PROOF.diag.filter(x=>x.run===run&&x.type===kind&&(part==="all"||x.part===part)));
const pair=r=>r.tp+" / "+(Number(r.tp)+Number(r.fn));
function comparisons(part){
  segment("split",[["all","全部"],["hold","保留集"],["development","开发集"]],part,comparisons);
  const start=pixel("replay",part),warm=pixel("repeat",part);
  html("pixelRows",[["repeat","从即时档续算"],["replay","从战斗开头模拟"]].map(([run,label])=>{
    const p=pixel(run,part),s=sig(run,part);
    return row([label,count(p.frames),pct(p.ep8),fixed(p.emae,3),pair(s),s.fn,s.fp,pct(s.recall),pct(s.accuracy)]);
  }).join(""));
  html("sensors",[["vert","直边"],["thin","短缝"],["diagonal","斜边"],["join","下方两侧接缝"]].map(([name,label])=>{
    const w=sig("repeat",part,name),c=sig("replay",part,name);
    return row([label,pair(w),w.fp,pair(c),c.fp,pct(c.recall)]);
  }).join(""));
  const auto=PROOF.production?.find(q=>q.group===(part==="all"?"history":part==="hold"?"held":part)&&q.sensor==="raw");
  show("production",auto?"离线筛查只知道脚本时钟，不能事先知道原机奇偶场。去掉实测奇偶场信息后，旧边线信号命中 "+pair(auto)+"（"+pct(auto.recall)+"），多报 "+auto.fp+" 帧，整体一致率 "+pct(auto.accuracy)+"。上面的从头模拟和对照图都采用实测奇偶场。":"");
  show("alignNote","共 "+warm.twps+" 个历史脚本，其中 "+start.twps+" 个能从头唯一对齐。"+count(warm.frames-start.frames)+" 帧无可用的唯一脚本游标，未计入从头模拟的分母。上方三类边线按帧去重，下方两侧单列。");
}
const g=gold(),full=sig("replay");
html("rates",stat("即时档扩展区像素",pct(pixel("repeat").ep8),count(pixel("repeat").frames)+" 帧")+
  stat("从头模拟扩展区像素",pct(pixel("replay").ep8),count(pixel("replay").frames)+" 帧")+
  stat("已知漏边判断正确",g.TP+g.TN+" / "+g.n,"旧标注点，含改动前后")+
  stat("实测边线信号被复现",pair(full),"从头模拟 · 不等同于缺陷召回率"));
comparisons("all");
html("known",[["resume","edge","all","旧漏边 · 即时档"],["full","edge","all","旧漏边 · 从头"],["full","edge","held","其中按脚本保留"],["resume","actor","all","机体 · 即时档"],["full","actor","all","机体 · 从头"]].map(([run,kind,part,title])=>{
  const c=gold(run,kind,part);
  return row([title+(c.unmatched?"（"+c.unmatched+" 未对齐）":""),c.TP,c.FN,c.FP,c.TN,pct(c.acc),pct(c.prec),pct(c.recall)]);
}).join(""));
const targets=cases.filter(c=>c.source==="fresh"&&c.kind==="edge");
html("freshStats","<h3>新增实测 · 定向找问题</h3><p>14 个可疑边缘中心点，有 <strong class='positive'>"+targets.filter(q=>q.state==="confirmed").length+" 处</strong>在软件渲染中可见缺口，另 3 处是建筑结构。7 个机体观察点中，6 处在 4:3 也有机体或关联效果可见。<a href=\"#case=new-316-1873&v=21\">盖塔波塞冬</a>暗场右侧确认多露出机体轮廓，属于离场过程。</p><p>新取 "+count(stats.total)+" 帧，按脚本对齐 "+stats.n+" 帧，两侧像素达标 "+pct(stats.pixel)+"。实测有 "+(stats.tp+stats.fn)+" 帧触发边线，模拟复现 "+stats.tp+" 帧，另有 "+stats.fp+" 帧多报。这里优先选了有信号的位置，不能推算全库发生率。</p>");
const pos=PROOF.positions.filter(r=>r.version==="21"),sum=key=>pos.reduce((a,b)=>a+Number(b[key]),0);
html("poses","<h3>机体与影子 · 对照引擎坐标</h3><p>4 个旧实测脚本在 v21 有 "+count(sum("observed"))+" 次更新，按对象标签与次序匹配了 "+count(sum("paired"))+" 次。X、Y 最大误差不超过 1 个世界单位的有 <strong class='positive'>"+count(sum("within1"))+" 次</strong>。在原画幅以外、宽屏以内的判定中，漏了 "+sum("origin_fn")+" 次，另有 "+sum("origin_fp")+" 次多报。</p><p>这是原点位置的一致性。仅凭原点在外侧无法区分待机、机体本来就横跨画幅或整机被前景遮住。</p>");
html("normal",PROOF.normal.map(q=>row([code(q.n),esc(unit(q.n)),q.ordered==="1"?"相同":"不同",q.spanActual,q.spanPredicted,signed(q.spanPredicted-q.spanActual)])).join(""));
if(!window.INVENTORY) {
  html("inventory","<p>1,242 个有武器映射的脚本都已从开战运行到结束。已核对 3,268 个槽位的绘制命令，另有 86 种不同输出需要单列。逐帧扫描已停止。没有结果的武器仍未判定。</p>");
}
if(PROOF.tolerance){
  $("timingPanel").hidden=false;
  html("temporalRows",PROOF.tolerance.filter(s=>s.source==="history"&&s.sensor==="raw").map(s=>row([+s.radius?"± "+s.radius+" 帧":"仅该帧",s.tp,s.fn,s.fp,s.tn,pct(s.precision),pct(s.recall)])).join(""));
}

if (window.INVENTORY) {
  const {summary:s,rows:library}=INVENTORY;
  const issueNames={mesh:"网格或空区",plane:"遮挡面",edge:"直边",thin:"短缝",oblique:"斜边",any:"任一上方信号",hud:"下方接缝",actor:"机体强信号",watch:"机体观察",new_only:"仅宽屏可见",only_strong:"仅宽屏且强信号",much_more:"宽屏可见量较大",idle:"相对静止",brief:"一两帧孤立",imminent:"紧接入画"};
  const motion={still:"停留",blink:"孤立闪现",exit:"离场",cross:"穿过",pan:"镜头移动",entry:"接着入场",wing:"仅在侧翼"};
  const kinds={simple:"简易",normal:"普通",synthetic:"构造",controlled:"替换槽位"};
  const basis={new_only:"原画幅无可测贡献",also_visible:"原画幅也能看到",much_more:"侧翼量至少为原画幅 4 倍",unknown:"原画幅无法对应"};
  const ticks=s.primary.frames+s.other.frames;
  const totals=Object.fromEntries(s.findings.map(i=>[i.metric,i]));
  const np=v=>v==null?"—":count(v);
  const cnt=k=>count(totals[k]?.unique_scripts||0);
  const done=s.complete;
  const measured=(s.primary.renderTicks||0)+(s.other.renderTicks||0);
  const badge=(word,kind="")=>"<span class='tag "+kind+"'>"+esc(word)+"</span>";
  const stats=stat("有映射的脚本",count(s.scripts),s.modes.simple+" 简易 · "+s.modes.normal+" 普通 · "+s.modes.synthetic+" 构造")+
    stat("机体和槽位",count(s.slots),count(s.listed)+" 在鉴赏初始列表")+
    stat("已扫描的绘制输出",count(s.scanned)+" / "+count(s.outputs),"相同命令合并，"+s.other.frames.toLocaleString("en-US")+" 个额外时刻")+
    stat("逐帧检查",count(measured),done?"已含 86 种非主输出":"目标 "+count(ticks)+" 个离线时刻");
  let intro="<div class='rates'>"+stats+"</div><p>每个脚本采用一组驾驶员、阵形、背景和攻击结果。控制其他条件，仅替换机体和槽位，比较资源请求、绘制包和机体信息。3,268 项中有 192 项缺少武器记录，20 项被初始列表过滤。</p>";
  intro+="<p>逻辑路径共访问 "+count(s.scope.main+s.scope.probe+s.scope.special)+" / "+count(s.scope.referenced)+" 段组表引用的子序列，其中 "+count(s.scope.main)+" 段在主路径，其余来自条件探针。额外探针不计入上面的逐帧总数。</p>";
  if(!done)intro+="<p class='negative'>扫描已停止，保留了 "+count(s.processed)+" 组输出的信号汇总。其余没有结论。后续优先查反编译代码与脚本几何。</p>";
  else intro+="<p>这里记录的是触发检测的帧和区间。宽屏多看到物体可能符合运镜意图，建议优先看 4:3 没有贡献、边缘很亮或连续帧突然消失的位置。<a href='events.csv'>下载全部候选区间</a></p>";
  if(s.processed){
    intro+="<details class='panel'><summary>各类信号涉及哪些脚本</summary><div class='scroll'><table><thead><tr><th>信号</th><th>去重脚本</th><th>主输出数</th><th>额外输出数</th><th>触发量</th></tr></thead><tbody>";
    for (const [key,title] of Object.entries(issueNames)){
      const a=totals[key]; if(!a)continue;
      const measure=["new_only","only_strong","much_more","idle","brief","imminent"].includes(key)?" 段":" 帧";
      intro+=row([esc(title),np(a.unique_scripts),np(a.main_outputs),np(a.extra_outputs),count(a.main_count+a.extra_count)+measure]);
    }
    intro+="</tbody></table></div><p>同一脚本可能触发多个类别。机体区间的原画幅对照取该段的代表时刻。停留、孤立和紧接入场的计数只取原画幅无可测贡献或宽屏侧翼至少为原画幅 4 倍的段。</p></details>";
  }
  html("inventory",intro);
  $("libraryUI").hidden=false;
  const filterList=[["","所有脚本"],["known","已有画面对照"],["different","多个绘制输出"],["unseen","有未运行子序列"],...Object.entries(issueNames)];
  $("risk").replaceChildren(...filterList.map(([k,label])=>new Option(label+(s.processed&&issueNames[k]?" · "+cnt(k):""),k)));
  const possible=new Set(cases.map(q=>q.twp));
  let page=0,filtered=[],sorting="n",descending=false,current=0,entryFilter="",detailKey="",detailPage=0;
  const per=15;
  const fields=[["n","编号"],["unit","代表机体和武器"],["mode","输入"],["registrations","槽位"],["members","输出"],["frames","检查总帧"],["any","上方信号"],["hud","下方信号"],["actor","机体强信号"],["only_strong","仅宽屏强信号"],["progress","状态"]];
  const snapshot=Object.create(null);
  function handleFilter(){
    page=0;
    const text=$("search").value.normalize("NFKC").toLowerCase().trim();
    const id=text.match(/^(?:twp)?0*([0-9]+)$/);
    const mode=$("mode").value,risk=$("risk").value;
    filtered=library.filter(q=>{
      if(text && (id?q.n!==Number(id[1]):!q.find.normalize("NFKC").toLowerCase().includes(text)))return false;
      if(mode&&q.mode!==mode)return false;
      return !risk|| (risk==="known"?possible.has(q.n):risk==="different"?q.members>1:risk==="unseen"?q.remaining>0:q.processed&&q[risk]>0);
    });
    if(issueNames[risk]){sorting=risk;descending=true;} else {sorting="n";descending=false;}
    sortRows();
  }
  function sortRows(){
    const v=q=>sorting==="progress"?q.processed*2+q.measured:q[sorting];
    filtered.sort((a,b)=>{
      let x=v(a),y=v(b);
      const z=typeof x==="string"?x.localeCompare(y,"zh"):x-y;
      return (descending?-z:z)||a.n-b.n;
    });
    page=0;pageRows();
  }
  function pageRows(){
    const shown=filtered.slice(page*per,(page+1)*per);
    html("numbers","<span>找到 "+count(filtered.length)+" 个脚本</span><small>信号按帧计，仅宽屏强信号按连续段计</small>");
    html("libraryHead","<tr>"+fields.map(([k,v])=>"<th><button data-sort='"+k+"'>"+v+(k===sorting?descending?" ↓":" ↑":"")+"</button></th>").join("")+"</tr>");
    $("libraryHead").querySelectorAll("button").forEach(b=>b.onclick=()=>{descending=sorting===b.dataset.sort?!descending:b.dataset.sort!=="n";sorting=b.dataset.sort;sortRows()});
    html("weapons",shown.map(q=>{
      const measured=q.measured===q.members,checked=q.processed===q.members;
      const numeric=k=>checked?np(q[k]):"—";
      const tag=checked?badge("已汇总"):measured?badge("未汇总","warn"):badge("未扫描","red");
      return "<tr data-id='"+q.n+"'><td><button>"+code(q.n)+"</button></td><td class='name'>"+esc(q.unit)+"<small>"+esc(q.weapon||"无武器记录")+"</small></td><td>"+kinds[q.mode]+"</td><td>"+q.registrations+"</td><td>"+q.members+"</td><td>"+np(q.frames)+"</td><td>"+numeric("any")+"</td><td>"+numeric("hud")+"</td><td>"+numeric("actor")+"</td><td>"+numeric("only_strong")+"</td><td>"+tag+"</td></tr>";
    }).join(""));
    $("weapons").querySelectorAll("tr").forEach(tr=>tr.onclick=()=>choose(Number(tr.dataset.id),true));
    $("pagePrev").disabled=page===0;$("pageNext").disabled=(page+1)*per>=filtered.length;
    show("pageInfo","第 "+(page+1)+" / "+Math.max(1,Math.ceil(filtered.length/per))+" 页");
    if(shown.length)choose(shown[0].n,false);
    else {current=0;html("detail","无对应脚本。可以清除筛选条件，或输入机体、武器或编号。");}
  }
  function choose(n,jump){
    current=n;entryFilter="";detailKey="";detailPage=0;
    document.querySelectorAll("#weapons tr").forEach(e=>e.classList.toggle("selected",+e.dataset.id===n));
    if(snapshot[n])drawDetail(snapshot[n]);
    else{
      show("detail","正在读取 "+code(n));
      const e=document.createElement("script");
      e.src="events/"+n+".js";
      e.onerror=()=>{if(current===n)show("detail","没有本机记录。")};
      e.onload=()=>e.remove();document.body.appendChild(e);
    }
    if(jump)$("detail").scrollIntoView({block:"start"});
  }
  window.detailData = data=>{snapshot[data.n]=data;if(current===data.n)drawDetail(data);};
  function drawDetail(data){
    const q=library.find(r=>r.n===data.n);
    const slots=data.slots.map(v=>row(["u"+v.u+"s"+v.slot,esc(v.unit),esc(v.weapon||"—"),v.record||"—",v.listed?"列出":v.record?"被过滤":"缺记录",v.selected?"主输入":v.same_packets?"同主输出":"有差异",esc(v.key)])).join("");
    const links=cases.filter(c=>c.twp===q.n).map(c=>"<a href='#case="+c.id+"&amp;v="+c.versions.at(-1)+"'>"+c.label+" +"+c.name.split("-")[1]+"</a>").join("");
    const groups="<p>组表引用 "+q.referenced+" 段，主路径执行 "+q.main+" 段，另有 "+(q.probe+q.special)+" 段来自条件探针，未执行 "+q.remaining+" 段。还有 "+q.unused+" 段没有组表引用。</p>";
    let controls="<div class='space'><h3>"+code(q.n)+"　"+esc(q.unit)+"　"+esc(q.weapon||"无记录")+"</h3>"+badge(kinds[q.mode])+"</div>"+groups;
    if(links)controls+="<p>"+links+"</p>";
    controls+="<details><summary>"+q.registrations+" 个机体槽位与 "+q.members+" 种输出</summary><div class='scroll'><table><thead><tr><th>机体与槽</th><th>机体</th><th>武器</th><th>记录</th><th>鉴赏初始表</th><th>和主输入比较</th><th>输出编号</th></tr></thead><tbody>"+slots+"</tbody></table></div></details>";
    if(!q.processed){html("detail",controls+"<p>已跑完战斗逻辑，逐帧结果暂未汇总。</p>");return;}
    let items=data.hits.filter(x=>!detailKey||x.key===detailKey);
    if(entryFilter==="actor")items=items.filter(x=>x.kind==="actor");
    else if(entryFilter==="edge")items=items.filter(x=>!["actor","hud"].includes(x.kind));
    else if(entryFilter==="hud")items=items.filter(x=>x.kind==="hud");
    else if(entryFilter==="side")items=items.filter(x=>x.kind==="actor"&&x.comparison==="new_only");
    items.sort((a,b)=>a.t-b.t||a.side.localeCompare(b.side));
    let controls2="<div class='seg' id='detailKeys'></div><div class='seg' id='kindSelector'></div>";
    const size=12;
    const hitRows=items.slice(detailPage*size,(detailPage+1)*size).map(h=>{
      const type=h.kind==="actor"?motion[h.motion]:h.evidence.split(" ").map(k=>issueNames[k]).join(" · ");
      const note=h.kind==="actor"?(h.evidence==="actor"?"强信号，":"观察，")+basis[h.comparison]+"，原 "+(h.old<0?"未知":h.old)+" / 侧翼 "+h.score:h.kind==="hud"?"下方直边 "+h.peak+" 行":"直边 "+h.peak+" · 短缝 "+h.thin+" · 斜边 "+h.diag;
      return row([h.key,h.start===h.end?String(h.t):h.start+"–"+h.end,h.t,h.side==="L"?"左":"右",esc(type),"0x"+h.seq.toString(16).toUpperCase()+" / "+h.clock,esc(note)]);
    });
    const body=hitRows.length?"<div class='scroll'><table><thead><tr><th>输出</th><th>时刻区间</th><th>代表时刻</th><th>侧别</th><th>类型</th><th>偏移 / 时钟</th><th>依据</th></tr></thead><tbody>"+hitRows.join("")+"</tbody></table></div>":"<p>该筛选下没有触发区间。</p>";
    html("detail",controls+controls2+"<p>"+items.length+" 个区间。时间按离线开战后的更新次数计，同侧连续信号合成一段。代表时刻的类别与检测依据可能少于整段类型。</p>"+body+"<div class='pagination'><button id='hitBack'>前一组</button><span id='where'></span><button id='hitNext'>后一组</button></div>");
    if(data.outputs.length>1)segment("detailKeys",[["","全部输出"],...data.outputs.map(o=>[o.key,o.key])],detailKey,k=>{detailKey=k;detailPage=0;drawDetail(data)});
    segment("kindSelector",[["","全部区间"],["edge","上方信号"],["hud","下方接缝"],["actor","机体"],["side","仅宽屏有贡献"]],entryFilter,k=>{entryFilter=k;detailPage=0;drawDetail(data)});
    $("hitBack").disabled=detailPage===0;$("hitNext").disabled=(detailPage+1)*size>=items.length;
    $("hitBack").onclick=()=>{detailPage--;drawDetail(data)};$("hitNext").onclick=()=>{detailPage++;drawDetail(data)};
    show("where",(detailPage+1)+" / "+Math.max(1,Math.ceil(items.length/size)));
  }
  $("pagePrev").onclick=()=>{page--;pageRows()};$("pageNext").onclick=()=>{page++;pageRows()};
  $("reset").onclick=()=>{$("search").value=$("mode").value=$("risk").value="";handleFilter()};
  $("search").oninput=$("mode").onchange=$("risk").onchange=handleFilter;
  handleFilter();
}
