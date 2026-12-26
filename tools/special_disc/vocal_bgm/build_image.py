from pathlib import Path
import sys,struct,json,subprocess,hashlib

PLAYER_BASE=0x8c0000
# v1-v5 reserved 0x8c0000-0xdc0000 (the whole song lived in EE memory).
LEGACY_RESERVE_END=0xdc0000
# SP keeps the widescreen segment at 0x8c0000, so its player is linked higher.
WIDE_SP_PLAYER_BASE=0x8e0000
# Widescreen segment (tools/widescreen/build.py): 16-byte descriptor and two 40x112 RGBX
# bezel panels, then an optional HUD program. The program header holds the bytes in use;
# the heap starts after the space reserved for the program, in whole 4096-byte units.
WIDE_TAG=b'SRWZAR01'
WIDE_BASE={'sp':0x8c0000,'best':0x7a0000,'z':0x7a0000}
WIDE_FIXED_BYTES=0x8c10
WIDE_HUD_UNIT=4096

def wide_reserve_end(b,headers,game):
    """End of the memory reserved for the widescreen segment, or None without one."""
    found=[h for h in headers if h[0]==1 and h[4]>=len(WIDE_TAG) and b[h[1]:h[1]+len(WIDE_TAG)]==WIDE_TAG]
    if not found:return None
    _,_,base,_,size,mem,*_=found[0]
    if len(found)>1 or base!=WIDE_BASE[game] or size!=mem or size<WIDE_FIXED_BYTES:
        raise ValueError(f'Unsupported {game} widescreen segment: '+repr([(hex(h[2]),hex(h[4]),hex(h[5])) for h in found]))
    hud=(size-WIDE_FIXED_BYTES+WIDE_HUD_UNIT-1)//WIDE_HUD_UNIT*WIDE_HUD_UNIT
    end=base+WIDE_FIXED_BYTES+hud
    limit=WIDE_SP_PLAYER_BASE if game=='sp' else PLAYER_BASE
    if end>limit:raise ValueError(f'Widescreen segment ends at {end:#x} and overlaps the music player at {limit:#x}')
    return end

def wide_heap(game,end):
    """Heap words written by the widescreen builder: (values at heap_addresses, lui low half)."""
    lui,low=0x3c040000|((end+0x8000)>>16),0x24840000|(end&0xffff)
    # The SP image-end pointer also covers a 64 KiB scratch area above the heap start.
    return ((lui,lui,end+0x10000) if game=='sp' else (lui,low,lui,low,end)),low

def reserve_end(symbols):
    """End of the player reserve: the payload's __end rounded up to 64 KiB, at least 0xa00000.

    The native heap starts here. The heap setup also uses end-0x10000, which must lie
    above the payload."""
    end=max(0xa00000,(symbols['__end']+0x1ffff)&~0xffff)
    assert symbols['__end']<end-0x10000,'Native heap initialization would overlap payload'
    return end

def heap_addresses(game):
    if game=='sp':return [0x1001d0,0x1410f4,0x44e734]
    return [0x1001d0,0x1001d8,0x140644,0x140650,(0x3f4734 if game=='best' else 0x3f3fb4)]

def heap_words(game,end):
    lui=0x3c040000|((end-0x10000)>>16)
    return [lui,lui,end] if game=='sp' else [lui,0x24840000,lui,0x24840000,end]

def read_segments(b):
    ph=struct.unpack_from('<I',b,28)[0];num=struct.unpack_from('<H',b,44)[0]
    return ph,num,[struct.unpack_from('<8I',b,ph+i*32) for i in range(num)]

def file_offset(headers,a,size=4):
    for t,o,v,p,n,*_ in headers:
        if t==1 and v<=a<a+size<=v+n:return o+a-v
    raise ValueError(f'Unsupported executable: {a:#x} has no file data')

def player_files(W,b,headers,game):
    """The player built for this disc's memory layout: where it loads, its symbols and its bytes."""
    wide_end = wide_reserve_end(b,headers,game)
    relocated = wide_end is not None and game == 'sp'
    variant = '-wide' if relocated and (W/'symbols-wide.txt').is_file() else ''
    base = WIDE_SP_PLAYER_BASE if relocated else PLAYER_BASE
    symbols={l.split()[2]:int(l.split()[0],16) for l in (W/f'symbols{variant}.txt').read_text().splitlines() if len(l.split())==3}
    if symbols.get('__player_base', PLAYER_BASE) != base:
        raise ValueError('Music player link address differs from its load address')
    return wide_end,relocated,base,symbols,(W/f'payload{variant}.bin').read_bytes()

def has_player(data,game):
    """Whether some music player is installed: its first hook has replaced the game's code."""
    from profiles import PROFILES
    _,_,headers=read_segments(data);address,old,_=PROFILES[game]['hooks'][0]
    first=struct.unpack_from('<I',data,file_offset(headers,address))[0]
    return first!=old[0]

def install_player(W,data,game):
    """Add the player to an executable without one. Returns (executable, details)."""
    from profiles import PROFILES
    b=bytearray(data);ph,num,headers=read_segments(b)
    wide_end,relocated,player_base,symbols,payload=player_files(W,b,headers,game)
    edits={}
    def patch(a,expect,words):
        o=file_offset(headers,a,4*len(expect));old=struct.unpack_from('<'+'I'*len(expect),b,o);assert old==tuple(expect),(hex(a),old,expect)
        struct.pack_into('<'+'I'*len(words),b,o,*words);edits.update({a+4*i:w for i,w in enumerate(words)})
    for a,old,name in PROFILES[game]['hooks']:patch(a,old,[0x08000000|(symbols[name]>>2),0])
    # Retain the existing gallery reserve and move the native heap's lower boundary up to the player's end.
    end=reserve_end(symbols)
    addresses=heap_addresses(game)
    heap=tuple(struct.unpack_from('<I',b,file_offset(headers,a))[0] for a in addresses)
    if game=='sp':
        allowed=[(0x3c040082,0x3c040082,0x81c600),(0x3c04008b,0x3c04008b,0x8c0000)]
    else:
        allowed=[(0x3c040079,0x2484a500,0x3c040079,0x2484a500,0x78a500) if game=='best' else (0x3c040079,0x24849d00,0x3c040079,0x24849d00,0x789d00),(0x3c04008b,0x24840000,0x3c04008b,0x24840000,0x8c0000),
                 # Chinese builds: the event-caption payload at 0x790000 already moved the heap to 0x7a0000.
                 (0x3c04007a,0x24840000,0x3c04007a,0x24840000,0x7a0000)]
    if wide_end is not None:
        words,low=wide_heap(game,wide_end);allowed=[words]
    if heap not in allowed:raise ValueError('Unsupported '+game+' heap layout: '+repr(tuple(map(hex,heap))))
    if relocated:
        for address in (0x1001d8,0x141100):
            old=struct.unpack_from('<I',b,file_offset(headers,address))[0]
            if old!=low:raise ValueError(f'Unsupported sp heap low word at {address:#x}: {old:#x}')
            patch(address,[low],[0x24840000])
    for a,old,new in zip(addresses,heap,heap_words(game,end)):patch(a,[old],[new])
    for t,o,v,p,n,mem,fl,al in headers:
        if t==1 and max(v,player_base)<min(v+mem,end):raise ValueError('Existing executable segment overlaps the music player reserve')
    b,headers=make_header_room(b,ph,num,headers)
    fileoff=(len(b)+4095)&~4095;b+=bytes(fileoff-len(b))+payload
    assert ph+(num+1)*32<=min(x[1] for x in headers if x[4])
    struct.pack_into('<8I',b,ph+num*32,1,fileoff,player_base,player_base,len(payload),end-player_base,7,64);struct.pack_into('<H',b,44,num+1)
    return bytes(b),dict(symbols=symbols,private_end=end,payload_bytes=len(payload),player_base=player_base,words=edits)

def relocate_executable(dst,ms,game,data):
    from profiles import PROFILES
    from special_disc.iso_relocation import append_members,verify_relocation
    exe=PROFILES[game]['executable']
    record=append_members(dst,ms,{exe:data},catalog_policy='inherit',allowed_udf=None if game=='sp' else {exe,'EFF/VEFF2DX.BIN'})
    return record,verify_relocation(dst,ms,{exe:data},record)

def build_image(W: Path, src: Path, dst: Path, replace=False, music_prefix=None, game="sp"):
    R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'tools'))
    if dst.parent.resolve() != (R/'build/iso/test').resolve():raise ValueError('Output must be under build/iso/test')
    if src.resolve()==dst.resolve():raise ValueError('Source and candidate must differ')
    from srwz.iso9660 import member_map,scan_iso9660
    from special_disc.iso_relocation import verify_untouched
    ms=member_map(scan_iso9660(src))
    from profiles import PROFILES
    exe=PROFILES[game]['executable'];m=ms[exe]
    with src.open('rb') as f:f.seek(m.extent_lba*2048);original=f.read(m.size)
    if 'BGM/VOCAL.BIN' in ms:return update_existing_image(W,src,dst,ms,original,game,music_prefix,replace)
    # Release discs carry the player already: then the music file is all that is missing.
    builtin=has_player(original,game)
    b,info=(upgrade_player if builtin else install_player)(W,original,game);symbols=info['symbols']
    from iso_member import add_music
    from container import CAPACITY,build_prefix,validate_prefix
    if music_prefix is None:music_prefix=build_prefix(None)
    validate_prefix(music_prefix)
    if dst.exists():
     if not replace:raise FileExistsError('Use --replace for an existing test candidate')
     dst.unlink()
    subprocess.run(['cp','-c',str(src),str(dst)],check=True)
    rec=verify=None
    if b!=original:rec,verify=relocate_executable(dst,ms,game,b)
    music=add_music(dst,music_prefix,CAPACITY)
    out=dict(game=game,executable=exe,source=str(src),iso=str(dst),player_builtin=builtin,player_upgraded=info.get('upgraded_from') is not None,upgraded_from=info.get('upgraded_from'),elf_sha256=hashlib.sha256(b).hexdigest(),source_elf_sha256=hashlib.sha256(original).hexdigest(),payload_bytes=info['payload_bytes'],private_end=info['private_end'],symbols={n:symbols[n] for n in ['hook_update','hook_load','hook_loaded','telemetry','__end']},original_bgm_unchanged=True,music=music,relocation=rec,readback=verify)
    out['untouched']=verify_untouched(src,dst,(rec['touched_spans'] if rec else [])+[(a,min(z,src.stat().st_size)) for a,z in music['metadata_spans'] if a<src.stat().st_size])
    (W/'build-receipt.json').write_text(json.dumps(out,indent=2)+'\n');print(out['symbols'],len(b),music['lba'])

def make_header_room(b,ph,num,headers):
    """Free one program-header slot by moving file data back by whole alignment units.

    Chinese Original/Best ELFs already used the spare slot (event captions) and the
    end marker (proportional text). Every p_offset moves by the same multiple of the
    largest p_align, so each segment still loads the same bytes at the same address.
    """
    first=min(h[1] for h in headers if h[4]);need=ph+(num+1)*32
    if need<=first:return b,headers
    if struct.unpack_from('<I',b,32)[0] or struct.unpack_from('<H',b,48)[0]:raise ValueError('Cannot move ELF data with a section header table')
    if any(b[ph+num*32:first]):raise ValueError('Unexpected data after the program header table')
    if any(h[1]<first for h in headers):raise ValueError('Program header offset precedes the first file data')
    unit=max([16]+[h[7] for h in headers]);delta=(need-first+unit-1)//unit*unit
    if any(h[7] and (h[1]+delta-h[2])%h[7] for h in headers):raise ValueError('Moved segment would break alignment')
    b=bytearray(b[:first])+bytes(delta)+b[first:]
    headers=[(t,o+delta,*rest) for t,o,*rest in headers]
    for i,h in enumerate(headers):struct.pack_into('<8I',b,ph+i*32,*h)
    return b,headers

def upgrade_player(W,data,game):
    """Check the installed player and bring an earlier one up to date. Returns (executable, details);
    the executable is unchanged when the current player is installed."""
    from profiles import LEGACY_PLAYERS,PROFILES
    b=bytearray(data);ph,_,headers=read_segments(b);profile=PROFILES[game]
    _,_,player_base,symbols,payload=player_files(W,b,headers,game)
    segment=next((h for h in headers if h[0]==1 and h[2]==player_base),None)
    if segment is None:raise ValueError('缺少播放器保留区')
    installed=bytes(b[segment[1]:segment[1]+segment[4]])
    current=segment[4]==len(payload) and installed==payload
    digest=hashlib.sha256(installed).hexdigest()
    legacy=None if current else next((p for p in LEGACY_PLAYERS[game] if segment[4]==p['size'] and digest==p['sha256']),None)
    if not current and legacy is None:raise ValueError('播放器版本不匹配，请从原盘或汉化基础镜像重新安装')
    reserve=reserve_end(symbols)
    # Legacy entries may name their own reserve end; v1-v5 all used LEGACY_RESERVE_END.
    installed_end=legacy.get('reserve_end',LEGACY_RESERVE_END) if legacy else reserve
    if segment[5]!=installed_end-player_base:raise ValueError('播放器保留区大小不匹配')
    installed_symbols=legacy['hooks'] if legacy else symbols
    if any(h is not segment and h[0]==1 and max(h[2],segment[2])<min(h[2]+h[5],segment[2]+segment[5]) for h in headers):raise ValueError('Installed player reserve overlaps another executable segment')
    def word(a):return struct.unpack_from('<I',b,file_offset(headers,a))[0]
    for a,_,name in profile['hooks']:
        if struct.unpack_from('<2I',b,file_offset(headers,a,8))!=(0x08000000|(installed_symbols[name]>>2),0):raise ValueError('Installed music hook was modified')
    if player_base != PLAYER_BASE and any(word(a) != 0x24840000 for a in (0x1001d8,0x141100)):
        raise ValueError('Installed SP heap low word was modified')
    if [word(a) for a in heap_addresses(game)]!=heap_words(game,installed_end):raise ValueError('Installed heap boundary was modified')
    if legacy:
        if segment[1]+segment[4]!=len(b):raise ValueError('旧播放器之后存在未知的 ELF 数据')
        for address,_,name in profile['hooks']:struct.pack_into('<2I',b,file_offset(headers,address,8),0x08000000|(symbols[name]>>2),0)
        # Shrink the reserve to the new player and give the rest back to the native heap.
        for address,word_value in zip(heap_addresses(game),heap_words(game,reserve)):struct.pack_into('<I',b,file_offset(headers,address),word_value)
        b=b[:segment[1]]+payload
        new_segment=list(segment);new_segment[4]=len(payload);new_segment[5]=reserve-player_base
        struct.pack_into('<8I',b,ph+headers.index(segment)*32,*new_segment)
    return bytes(b),dict(symbols=symbols,private_end=reserve,payload_bytes=len(payload),player_base=player_base,upgraded_from=legacy['version'] if legacy else None)

def update_existing_image(W,src,dst,ms,original,game,prefix,replace):
    """Update only the reserved container when the installed player matches exactly."""
    from container import CAPACITY,validate_prefix,build_prefix
    from profiles import PROFILES
    from special_disc.iso_relocation import verify_untouched
    prefix=prefix if prefix is not None else build_prefix(None);validate_prefix(prefix)
    if len(prefix)!=struct.unpack_from('<I',prefix,32)[0]:raise ValueError('Incomplete music container')
    b,info=upgrade_player(W,original,game);symbols=info['symbols'];upgrade=info['upgraded_from'] is not None
    member=ms['BGM/VOCAL.BIN'];start=member.extent_lba*2048;end=start+member.size
    if member.size!=CAPACITY:raise ValueError('Unsupported container capacity')
    for name,m in ms.items():
        if name!='BGM/VOCAL.BIN' and m.size and max(start,m.extent_lba*2048)<min(end,m.extent_lba*2048+m.size):raise ValueError('Music container overlaps another file')
    if dst.exists():
        if not replace:raise FileExistsError('Output already exists')
        dst.unlink()
    subprocess.run(['cp','-c',str(src),str(dst)],check=True)
    relocation=readback=None
    if upgrade:relocation,readback=relocate_executable(dst,ms,game,b)
    with dst.open('r+b') as f:
        f.seek(start);f.write(prefix);zero=bytes(8*1024*1024);pos=start+len(prefix)
        while pos<end:
            n=min(len(zero),end-pos);f.seek(pos);old=f.read(n)
            if old!=zero[:n]:f.seek(pos);f.write(zero[:n])
            pos+=n
        f.flush();f.seek(start);assert f.read(len(prefix))==prefix
    untouched=verify_untouched(src,dst,[(start,end)]+(relocation['touched_spans'] if relocation else []))
    out=dict(game=game,executable=PROFILES[game]['executable'],source=str(src),iso=str(dst),update_existing=True,player_upgraded=upgrade,upgraded_from=info['upgraded_from'],private_end=info['private_end'],relocation=relocation,readback=readback,elf_sha256=hashlib.sha256(b).hexdigest(),payload_bytes=info['payload_bytes'],symbols={n:symbols[n] for n in ['hook_update','hook_load','hook_native','telemetry','__end']},original_bgm_unchanged=True,music=dict(path='BGM/VOCAL.BIN',lba=member.extent_lba,capacity=CAPACITY,used=len(prefix)),untouched=untouched)
    (W/'build-receipt.json').write_text(json.dumps(out,indent=2)+'\n');return out
