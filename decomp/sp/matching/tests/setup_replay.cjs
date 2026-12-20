"use strict";
// Run the matching C in wasm32. External service calls are observations from
// this encounter. Require both the call order and the non-stack arguments.
const fs = require("fs");
const packets = JSON.parse(fs.readFileSync(0,"utf8"));
const modules = new Map();
function check(equal,where){
  if(!equal)throw new Error(where);
}
function run(mod,plan,poison){
  let memory, cursor=0;
  function put(addr,data){
    const bytes=Buffer.from(data,"hex");
    check(bytes.length*2===data.length && addr>=0 && addr+bytes.length<=memory.length,"outside 32 MiB");
    bytes.copy(memory,addr);
  }
  function compare(name,blocks){
    for(const [a,hex] of blocks){
      const want=Buffer.from(hex,"hex"),got=memory.subarray(a,a+want.length);
      const diff=want.findIndex((n,i)=>n!==got[i]);
      if(diff!==-1)throw new Error(plan.name+" "+name+" at 0x"+(a+diff).toString(16)+
        " actual "+got[diff]+" expected "+want[diff]);
    }
  }
  const env={};
  for(const {name,kind,module} of WebAssembly.Module.imports(mod)){
    check(kind==="function" && module==="env" && plan.services.includes(name),"unexpected import "+name);
    env[name]=(...actual)=>{
      const event=plan.calls[cursor++];
      check(event&&event.name===name,plan.name+" service #"+cursor+" received "+name+" expected "+event?.name);
      check(actual.length===event.args.length,"argument count for "+name);
      for(const [i,a] of actual.entries()){
        if(event.args[i]===null){
          // Only the observed local output buffers differ in stack address.
          check(a>0&&a<0x100000 && event.write[i]!==undefined,"unexpected stack argument");
          put(a,event.write[i]);
        }else{
          check((a>>>0)===event.args[i],plan.name+" argument "+name+"["+i+"] "+(a>>>0)+" vs "+event.args[i]);
        }
      }
      if(event.read)put(event.result,event.read);
      return event.result;
    };
  }
  const instance = new WebAssembly.Instance(mod,{env});
  memory=Buffer.from(instance.exports.memory.buffer);
  memory.fill(poison,0x100000);
  for(const [a,data] of plan.input)put(a,data);
  instance.exports.begin(...plan.arguments);
  compare("init_battle_info",plan.initialized);
  instance.exports.prepare();
  check(cursor===plan.calls.length,"missing service call");
  compare("prepare_animation",plan.finished);
  return cursor;
}

// The test double for pilot_portrait echoes the entry ID. A dense subset
// of up to five co-pilots is already present. The remaining nominal IDs
// should be appended once, without spilling into the following row.
function verifyCrew(mod, expectedHash) {
  const env = {};
  for (const {name} of WebAssembly.Module.imports(mod)) {
    env[name] = (n, kind) => {
      if (name === "pilot_portrait") {
        check(kind === 1, "portrait mode");
        return n;
      }
      if (/^(unit|pilot)_state_[a-d]$/.test(name)) return 0;
      throw new Error("unexpected crew service " + name);
    };
  }
  const {memory, group_rows, crew_case} = new WebAssembly.Instance(mod, {env}).exports;
  const mem = Buffer.from(memory.buffer);
  const base = group_rows();
  const hash = require("crypto").createHash("sha256").update(mem.subarray(base,base+1520)).digest("hex");
  check(hash === expectedHash, "different pilot_groups");
  let cases = 0;
  for (let row=0; row<94; ++row) {
    const read = j => mem.readInt16LE(base+16*row+2*j);
    const lead = read(0), ids = [];
    for (let j=1; j<=6 && read(j)>=0; ++j) ids.push(read(j));
    for (let mask=0; mask < (1<<ids.length); ++mask) {
      const chosen = ids.filter((id,i) => mask & (1<<i));
      if (chosen.length>5) continue;
      const others = ids.filter((id,i) => !(mask & (1<<i)));
      const faces = [lead,...chosen,...others];
      while (chosen.length<5) chosen.push(-1);
      const actor = crew_case(lead,...chosen);
      const where = "leader " + lead + " mask " + mask;
      check(mem[actor+195] === faces.length, "crew length " + where);
      for (const [i,id] of faces.entries()) {
        const p = actor+12+24*i;
        check(mem.readInt16LE(p+16) === id && mem[p+18] === 0 && mem.readUInt32LE(p+20) !== 0,
              "crew slot " + i + " " + where);
      }
      ++cases;
    }
  }
  return cases;
}

// Independent expectations for every signed 16-bit model, the two-slot
// priority matrix and pointer forwarding. These cases use no game state.
function verifyWeapons(mod, plan) {
  const env = {};
  let mem, calls, forwarded;
  for (const {name} of WebAssembly.Module.imports(mod)) {
    env[name] = (...args) => {
      if (name === "weapon_available") {
        ++calls;
        return Number(mem.readUInt16LE(mem.readUInt32LE(args[0])+10) !== 0);
      }
      if (name === "member_variants") {
        check(!forwarded, "duplicate service");
        forwarded = args;
        return;
      }
      throw new Error("unexpected weapon service " + name);
    };
  }
  const {memory, link_slot, choice_rows, weapon_case, variant_case} =
    new WebAssembly.Instance(mod, {env}).exports;
  mem = Buffer.from(memory.buffer);
  const base = choice_rows();
  const table = mem.subarray(base,base+40*plan.models.length);
  check(require("crypto").createHash("sha256").update(table).digest("hex") === plan.weapons,
        "different combination table");
  let lookups = 0, forms = 0, variants = 0;
  for (const [group, row] of plan.models.entries()) {
    for (let id=-32768; id<32768; ++id) {
      const expected = row.indexOf(id);
      if (link_slot(group,id) !== expected || link_slot(group+256,id+65536) !== expected)
        throw new Error("combination group "+group+" unit "+id);
      ++lookups;
    }
  }
  for (let group=plan.models.length; group<256; ++group)
    check(link_slot(group,0) === -1 && link_slot(group-256,0) === -1, "invalid group");
  for (let i=0; i<21; ++i) for (let j=i+1; j<21; ++j) {
    for (let a=0; a<=4; ++a) for (let b=0; b<=4; ++b) {
      calls = 0;
      const actual = weapon_case(i,a,j,b);
      // Kind 4 returns immediately. Otherwise latest highest priority wins.
      const win = a===4 ? i : b===4 ? j : -1;
      const backup = win>=0 ? 22 : a>b ? i : b>0 ? j : 0;
      check(actual === (backup<<8)+(win+1), "slot priority");
      check(calls === (win<0 ? 21 : win+1), "early exit");
      ++forms;
    }
  }
  for (let i=0; i<3; ++i) {
    forwarded = null;
    const ptr = variant_case(i);
    check(forwarded?.length === 6 && forwarded.every((v,j)=>v===mem.readUInt32LE(ptr+4*j)), "member forwarding");
    ++variants;
  }
  return [forms,lookups,variants];
}

const results = [];
for (const plan of packets) {
  for (const program of plan.programs) {
    if (!modules.has(program))
      modules.set(program, new WebAssembly.Module(fs.readFileSync(program)));
    const mod = modules.get(program);
    if (plan.crew) {
      results.push(verifyCrew(mod, plan.crew));
    } else if (plan.weapons) {
      results.push(verifyWeapons(mod, plan));
    } else {
      for (const poison of [0, 0xa5]) results.push(run(mod, plan, poison));
    }
  }
}
process.stdout.write(JSON.stringify(results));
