"use strict";

function initServices(setup,ui){
  const {$,el,link,fmt,hex,labels,byName,fnLink,textBlock,table,tr,small,makeLinks}=ui;
  const groupDefs=[
    ["战斗数据","weapon_available combined_cost story_flag squad_layer pilot_portrait link_id response_cost barrier_cost clear_costs use_response use_barrier member_variants pilot_state_a pilot_state_b secondary_form unit_state_c unit_state_b unit_state_d unit_state_a get_effect has_variants redirect_squad resolve_squad"],
    ["绘制与变换","finish_upload init_upload send_upload project_vector matrix_product vector_add vector_product vector_translate unit_matrix sync_transfer ease_value gif_tag gif_ad gif_rgba gif_xyz gif_uv upload_block draw_text_run mark_text_dirty draw_end sincos_xy texture_picture texture_address texture_palette"],
    ["文件与资源","resolve_file read_index loading request_data release_data load_unit_tile queue_unit_tile portrait_request reset_sequence_state asset_chunk"],
    ["声音","send_channel play_demo_sound start_channel clear_channel channel_pending stop_cues stop_demo_sound end_cue bank_pending wait_sound load_bank"],
    ["通用服务","allocate_bytes free_bytes alloc_object __dl__FPv copy_data fill_bytes script_error next_random format_path copy_string byte_length copy_n find_string"]
  ];
  const note={
    secondary_form:"TRI 武器的僚机选择。逐个检查武器槽，返回首个可用且有 TRI 标记的索引，未找到时为 −1。",
    weapon_available:"检查武器记录偏移 +10 的半字是否非零。分屏和 TRI 武器都会查询。",
    member_variants:"通过成员指针查询武器变体。战斗动画的 list_variants 转交小队中的指定成员。",
    clear_channel:"只在 SP 动画中观察到该名称的直接调用。正篇的空白表示本次动画范围内没有这处直接引用。",
    link_id:"根据机体编号和武器字段选择合体组。对应的动画函数 link_slot 在选定组内查找成员。",
    squad_layer:"选择战斗背景时，返回值 2 会强制使用上层地形背景。",
    redirect_squad:"决定是否换用另一个小队的地图坐标和地形层。原小队仍决定阵营。",
    get_effect:"受击记录需要效果数据时调用。复算会在原机返回的地址放入对应记录。"
  };
  const groups=new Map();
  for(const [group,names] of groupDefs)for(const n of names.split(" "))groups.set(n,group);
  const defs=new Map();
  for(const r of setup.services){
    const n=r.symbol;
    if(!defs.has(n))defs.set(n,{name:n,group:groups.get(n)||"其他",entries:{},href:"#editions-service-"+n});
    defs.get(n).entries[r.edition]=r;
  }
  const all=Array.from(defs.values());
  const byId=new Map(all.map(item=>[item.name.toLowerCase(),item]));
  const query=$("ed-service-query"), list=$("ed-service-list"), panel=$("ed-service-panel");
  const filters=$("ed-service-filters");
  let selected=byId.get("secondary_form"),group="全部";
  function display(f){
    selected=f;
    panel.replaceChildren();
    for(const a of list.children){
      if(a.hash===f?.href){
        a.setAttribute("aria-current","true");
        const dy=a.getBoundingClientRect().top-list.getBoundingClientRect().top;
        if(dy<0||dy+a.offsetHeight>list.clientHeight)list.scrollTop+=dy-list.clientHeight/2;
      }else a.removeAttribute("aria-current");
    }
    if(!f){
      panel.append(el("h3","没有匹配的共享函数"),small("可搜索函数名，或输入某个版本的目标地址。"));
      return;
    }
    panel.append(textBlock("div","ed-detail-title",el("b",f.name,"mono"),el("span",f.group,"ed-tag relocated")));
    if(note[f.name])panel.append(small(note[f.name]));
    const lines=Object.entries(labels).map(([k,title])=>{
      const r=f.entries[k];
      if(!r)return tr(title,"—","—","—","—","—");
      const state=r.src?link(completionStates[r.status],r.src):el("span",completionStates[r.status]);
      state.className="cp-"+r.status;
      return tr(title,el("code",hex(r.address)),fmt(r.size),state,fmt(+r.calls),fmt(+r.outside));
    });
    panel.append(table(["版本","目标地址","字节","进度","本体内","本体外"],lines));
    for(const [k,r] of Object.entries(f.entries)){
      if(r.alias&&r.alias!==r.symbol)panel.append(small(labels[k]+" 的已匹配源码使用名称 ",link(r.alias,r.src),"。"));
      if(r.proof)panel.append(small(link(labels[k]+" 等价核验记录",r.proof)));
    }
    const sets=new Map();
    for(const [k,r] of Object.entries(f.entries)){
      if(!sets.has(r.owners))sets.set(r.owners,[]);
      sets.get(r.owners).push(labels[k]);
    }
    for(const [owners,editions] of sets){
      panel.append(small((editions.length===3?"三版":editions.join("、"))+"的动画调用方"),
        makeLinks(...owners.split(" ").map(n=>fnLink(byName.get(n)))));
    }
    if(f.name==="secondary_form")panel.append(link("查看 TRI 武器实战","#editions-setup-triple"));
    if(f.name==="weapon_available")panel.append(link("查看分屏选择实战","#editions-setup-counter"));
    panel.append(small("本体外首个调用地址　"+Object.entries(f.entries).map(([k,r])=>labels[k]+" "+hex(r.example)).join("　")));
  }
  function render(target,update=false){
    const terms=query.value.trim().toLowerCase().replace(/^(?:0x)?00(?=[\da-f]{6}$)/,"").split(/\s+/);
    const results=all.filter(f=>{
      if(group!=="全部"&&f.group!==group)return false;
      const text=[f.name,f.group,note[f.name],...Object.values(f.entries).flatMap(r=>[r.address,r.owners,r.example,r.alias])].join(" ").toLowerCase();
      return terms.every(t=>text.includes(t));
    });
    $("ed-status").textContent="共享目标　"+results.length+" / "+all.length;
    for(const b of filters.children)b.setAttribute("aria-pressed",String(b.dataset.id===group));
    list.replaceChildren();
    for(const f of results){
      const a=link("",f.href);
      a.append(el("b",f.name,"mono"),el("span",f.group));
      list.append(a);
    }
    display(results.includes(target)?target:results[0]);
    if(update)window.history.replaceState(null,"",selected?.href||"#editions-service");
    return results;
  }
  for(const k of ["全部",...new Set([...groupDefs.map(r=>r[0]),...all.map(f=>f.group)])]){
    const n=k==="全部"?all.length:all.filter(f=>f.group===k).length;
    if(!n)continue;
    const b=el("button",k);
    b.append(el("span",n));
    b.dataset.id=k;
    b.onclick=()=>{group=k;render(selected,true);};
    filters.append(b);
  }
  query.oninput=()=>render(selected,true);
  function renderService(key){
    const target=byId.get(key)||selected||byId.get("secondary_form");
    if(!render(target).includes(target)){
      query.value="";
      group="全部";
      render(target);
    }
  }
  return {render:renderService,items:all};
}
