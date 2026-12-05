"""Build all currently translated SP text onto the preserved font/image canary.

Every component is reread, every corpus target must be consumed, and the final
ISO retains original member sizes/LBAs. This is a draft-text candidate, not a
claim that every game surface has been translated or manually accepted.
"""
from __future__ import annotations
import argparse
import collections
from concurrent.futures import ThreadPoolExecutor
import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'tools'),str(Path(__file__).resolve().parent)]
from build_text_candidate import file_sha,sha,read_member,verify_iso_ranges,write_json,load,require
from srwz.iso9660 import member_map,scan_iso9660
from srwz.codec import decode_production,reencode_changed_suffix
from srwz.compressed_workspace import CompressedStreamWorkspace,decoded_view
from special_disc.writeback.slot_codec import encode_slot
from write_system_text import OVERLAY, overlay_member
from install_font import sp_offsets,VT1_TABLE,replace_font_with_relocation
from migrate_stage_dialogue import read_disc_member
from chart_visibility import apply_chart_visibility
from special_disc.writeback.gravion_labels import apply_gravion_labels
from special_disc.writeback.unit_names import apply_unit_names
from special_disc.writeback.pilot_names import apply_pilot_names
from special_disc.verification.name_tables import verify_name_tables
from special_disc.writeback.keyword_list_names import apply_keyword_names
from special_disc.writeback.shared_label_updates import apply_shared_labels
from special_disc.writeback.name_unification import apply_name_unification
from weapon_detail_labels import apply_weapon_detail_labels, verify_weapon_detail_labels
from migrate_slps_text import encoding_tables
from special_disc.writeback.terrain_names import apply_terrain_names, verify_terrain_names, MEMBER as TERRAIN_MEMBER
from special_disc.writeback.title_version import apply_title_version
from special_disc.writeback.stage_titles import apply_stage_titles, verify_stage_titles, verify_title_bindings
from special_disc.source import CURRENT_ISO
from special_disc.writeback.qa_layout import MEMBER as QA_MEMBER
from special_disc.writeback.qa_native import apply_reviewed_qa as apply_qa_layout
from special_disc.baselines import baseline_iso, export_baseline
from srwz.file_identity import publish_verified
from srwz.release_inputs import copy_file
from special_disc.writeback.data_link_bonus import apply_data_link_bonus
from special_disc.writeback.battle_square_skip import apply_skip
from special_disc.writeback.instruction_overrides import apply_overrides
from special_disc.writeback.library_menu import apply_library_menu
from special_disc.writeback.squad_names import apply_nisv_names
from parenthesis_glyphs import apply_parentheses
from srwz.weapon_detail_parentheses import apply_weapon_detail_parentheses
from srwz.spirit_cost_templates import apply_spirit_cost_templates
from srwz.library_body_metrics import apply_library_body_metrics
from srwz.library_optical_metrics import apply_library_optical_metrics
from srwz.library_button_labels import apply_library_button_labels
from srwz.dialogue_speaker_colors import apply_dialogue_speaker_prefixes
from srwz.style_slot_scissor import apply_style_slot_scissor
from srwz.text import PreparedTextEncoder, TM_SCOPE
from special_disc.writeback.tm_keys import stock_key_slots
from srwz.font_profile import load_font_profile
from special_disc.writeback.incremental import CACHE_PATH, ComponentCache, seed_components
from special_disc.writeback.shared_library import apply_shared_library
from special_disc.writeback.battle_status import apply_status_labels, MEMBER as STATUS_MEMBER
from special_disc.writeback.battle_prompts import apply_prompt_labels
from special_disc.writeback.battle_titles import apply_title_labels
from special_disc.writeback.battle_abilities import apply_ability_labels
from special_disc.no_bgm.apply import apply_no_bgm
from special_disc.event_gallery.apply import MEMBERS as GALLERY_MEMBERS, apply_event_gallery, load_config as load_gallery_config, verify_gallery_members
from special_disc.event_gallery.voices import MSB as VOICE_MSB, MSH as VOICE_MSH, restore_voices, verify_restored
from special_disc.iso_relocation import append_members, merge_spans, verify_relocation

WORK=ROOT/'work/build/special-disc/full-text'
BASE_SHA='89cb2b0798d071d019be482792a21f377f34b8e9bd189a58846596bd93a77c4c'
FONT=ROOT/'work/build/special-disc/text-candidate'
PROPOSAL=FONT/'font/proposal.json'
DEST=CURRENT_ISO
CHUNKS=[1,2,3,4,5,7,8,9,11,13,14,15,16,18,19,20,21,23,24,25,26,27,28,29,*range(39,57)]
EXE,STAGE,VT1,CD='SLPS_259.20','DATA/STAGE.BIN','DATA/VT1.BIN','DATA/COMPDATA.BN'
TIMINGS = {}
_TIMING_LOCK = threading.Lock()
COMPONENT_CACHE = None


def timed(name, function, *args, **kwargs):
    started = time.perf_counter()
    try:
        return function(*args, **kwargs)
    finally:
        with _TIMING_LOCK:
            TIMINGS[name] = round(time.perf_counter() - started, 3)
            write_json(WORK/'timing.json', TIMINGS)
        print(f'{name}: {TIMINGS[name]:.3f}s', flush=True)


def build(*, force_rebuild=False):
    """Run the component writers; independent writers run concurrently.

    Only the STAGE writer consumes another writer's output (the system text
    component). SRVC, frame and image writers read the shared proposal and the
    preserved baseline only, and each writes its own directory, so they run in
    parallel with the system->stage chain. The baseline ISO is restored once by
    this process and shared with every child through the environment.
    """
    global COMPONENT_CACHE
    WORK.mkdir(parents=True,exist_ok=True)
    export_baseline('text-canary')
    previous = DEST.with_suffix('.json')
    if not force_rebuild and previous.is_file():
        seed_components(ROOT, previous, file_sha(previous), ROOT / CACHE_PATH)
    COMPONENT_CACHE = ComponentCache(ROOT, WORK, force=force_rebuild)
    def run(script,*args):
        print(script,flush=True)
        with (WORK/f'{Path(script).stem}.log').open('w') as log:
            timed(script, subprocess.run, [sys.executable,str(ROOT/'tools/special_disc/writeback'/script),*map(str,args)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True,env=os.environ.copy())
    def system_then_stage():
        COMPONENT_CACHE.run('system', lambda: run('write_system_text.py','--proposal',PROPOSAL,'--output',WORK/'system','--decoded-overlays'))
        COMPONENT_CACHE.run('stage', lambda: run('migrate_stage_dialogue.py','--allow-draft','--include-formations','--chunks',*CHUNKS,'--proposal',PROPOSAL,'--base',WORK/'system','--output',WORK/'stage'))
    jobs=[system_then_stage,
          lambda:COMPONENT_CACHE.run('srvc',lambda:run('migrate_srvc.py','--include-sp','--allow-draft','--proposal',PROPOSAL,'--output',WORK/'srvc')),
          lambda:COMPONENT_CACHE.run('frame',lambda:run('write_frame_text.py','--proposal',PROPOSAL,'--output',WORK/'frame')),
          lambda:COMPONENT_CACHE.run('image-labels',lambda:run('write_image_labels.py','--output',WORK/'image-labels'))]
    with ThreadPoolExecutor(max_workers=len(jobs)) as executor:
        for future in [executor.submit(job) for job in jobs]:
            future.result()


def merge_delta(current,before,after):
    require(len(current)==len(before)==len(after),'delta lengths differ')
    out=bytearray(current);count=0
    for i,(a,b) in enumerate(zip(before,after)):
        if a!=b:
            require(current[i]==a,f'component delta preimage mismatch at {i:X}')
            out[i]=b;count+=1
    return bytes(out),count


def compress_compdata(workspace,allocation,reports):
    """Compress the shared COMPDATA view once, with the writers' slot codec."""
    current=workspace.view().output
    if current==workspace.source.output:
        packed=allocation[:workspace.source.consumed]
    else:
        packed=encode_slot(allocation,current,max_output_size=len(allocation),original_result=workspace.source)
    require(len(packed)<=len(allocation) and decode_production(packed).output==current,'final COMPDATA compression roundtrip failed')
    for report in reports:
        report.update(compressed_bytes=len(packed),allocated_bytes=len(allocation))
    return packed+bytes(len(allocation)-len(packed))


def verify_and_publish(temporary, destination, work, report, original_iso_sha, original_manifest):
    """Keep the destination intact when verification fails or another writer wins."""
    manifest_path=destination.with_suffix('.json')
    write_json(temporary.with_suffix('.json'),report)
    try:
        with (work/'verify_full_text.log').open('w') as log:
            subprocess.run([sys.executable,str(ROOT/'tools/special_disc/verification/verify_full_text.py'),
                            '--iso',str(temporary),'--work-directory',str(work)],
                           cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True,env=os.environ.copy())
        readback=work/'independent-readback.json'
        report['independent_readback']=dict(path=str(readback.relative_to(ROOT)),sha256=file_sha(readback))
        report['status']='all_bound_text_reread_from_final_iso_runtime_pending'
        write_json(temporary.with_suffix('.json'),report)
        require((file_sha(destination) if destination.exists() else None)==original_iso_sha and
                (manifest_path.read_bytes() if manifest_path.exists() else None)==original_manifest,
                'destination ISO/manifest changed during build')
        publish_verified(temporary,destination,report.get('iso',{}).get('sha256') or file_sha(temporary));temporary.with_suffix('.json').replace(manifest_path)
    finally:
        temporary.unlink(missing_ok=True);temporary.with_suffix('.json').unlink(missing_ok=True)


def coverage(reports):
    corpus_root=ROOT/'corpus/zh/special-disc';stage=reports['stage'];frame=reports['frame']
    consumed={row['target'] for c in stage['chunk_reports'] for row in c['bindings']}
    consumed.update(r['target'] for r in frame['bindings'])
    consumed.update(r['target'] for r in reports['image-labels']['bindings'])
    require(not any(reports['system']['left'].values()),'system component has pending text')
    require(reports['srvc']['untranslated_records']==0,'battle subtitle residue')
    rows=[]
    for kind in ('story-dialogue','challenge-dialogue','battle-lines','frame-text','system-text'):
        path=corpus_root/f'{kind}.json';entries=load(path)['entries'];pending=[];targets_count=0
        for row in entries:
            for target in row.get('locations',[row['id']]):
                targets_count+=1
                if kind in ('system-text','battle-lines') or target.startswith(('sd/exe/','sd/compdata/')):continue
                if target not in consumed:pending.append(target)
        require(not pending,f'{kind}: unwritten corpus targets: {pending}')
        rows.append(dict(corpus=str(path.relative_to(ROOT)),sha256=file_sha(path),entries=len(entries),targets=targets_count,pending=pending))
    total_entries = sum(row['entries'] for row in rows)
    require(total_entries == 8633,'SP source corpus scope changed; update explicit contract')
    return dict(corpora=rows,total_entries=total_entries,pending_targets=[],stage_chunks=len(CHUNKS),stage_bindings=len([r for c in stage['chunk_reports'] for r in c['bindings']]),formation_cells=sum(len(r.get('writes',[]))for c in stage['chunk_reports']for r in c['bindings']),frame_bindings=len(frame['bindings']),image_labels=len(reports['image-labels']['bindings']),sp_battle_entries=reports['srvc']['sp_corpus']['entries'],sp_battle_records=reports['srvc']['sp_corpus']['records'])


def assemble():
    original_iso_sha=file_sha(DEST) if DEST.exists() else None
    manifest_path=DEST.with_suffix('.json')
    original_manifest=manifest_path.read_bytes() if manifest_path.exists() else None
    BASE=timed('export-baseline',export_baseline,'text-canary')
    require(timed('baseline-hash',file_sha,BASE)==BASE_SHA,'preserved canary ISO identity drift')
    reports={k:load(WORK/k/'report.json')for k in ('system','stage','srvc','frame','image-labels')}
    require(reports['stage']['status']=='static_component_verified_runtime_pending' and reports['stage']['chunks']==CHUNKS,'full STAGE component scope/status')
    require(not reports['stage']['pending_native_targets'],'unconsumed STAGE targets')
    proposal_sha=file_sha(PROPOSAL)
    for k in ('system','srvc','frame'):require(reports[k]['proposal_sha256']==proposal_sha,f'{k} codebook drift')
    require(reports['stage']['proposal']['sha256']==proposal_sha,'stage codebook drift')
    for lock in reports['frame']['z_ending_inputs']:
        require(file_sha(ROOT/lock['path'])==lock['sha256'],'Z ending title input drift')
    require(len(reports['frame']['z_ending_titles'])==3,'Z ending title scope drift')
    label_lock=reports['frame']['episode_label_config']
    require(file_sha(ROOT/label_lock['path'])==label_lock['sha256'],'chart episode label input drift')
    require(len(reports['frame']['episode_labels'])==128,'chart episode label scope drift')
    help_lock=reports['frame']['key_help_config']
    require(file_sha(ROOT/help_lock['path'])==help_lock['sha256'],'chart help editorial input drift')
    require(len(reports['frame']['key_help'])==5,'chart help binding scope drift')
    for k in ('frame','image-labels'):require(reports[k]['status']=='static_verified_runtime_pending',f'{k} failed')
    for path,expected in reports['stage']['inputs'].items():require(file_sha(ROOT/path)==expected,f'input drift: {path}')
    for k in ('system','srvc'):
        lock=reports[k]['corpus'] if k=='system' else dict(path=reports[k]['corpus'],sha256=reports[k]['corpus_sha256'])
        require(file_sha(ROOT/lock['path'])==lock['sha256'],f'{k} corpus drift')
    for k in ('frame','image-labels'):require(file_sha(ROOT/'corpus/zh/special-disc/frame-text.json')==reports[k]['corpus_sha256'],'frame corpus drift')
    for lock in (reports['system']['frame_corpus'],reports['srvc']['sp_corpus'],reports['image-labels']['snapshot']):
        require(file_sha(ROOT/lock['path'])==lock['sha256'],'component input drift')
    for key, filename in (('command_headings', 'command-headings.json'), ('title_atlas', 'title-atlas.json'),
                          ('bazaar_heading', 'bazaar-heading.json'),
                          ('battle_select_titles', 'battle-select-titles-zh.json'),
                          ('menu_atlas_overlap', 'menu-atlas-overlap.json')):
        require(file_sha(ROOT/'config/assets/special-disc'/filename)==reports['image-labels'][key]['config_sha256'],
                f'{key} frozen component input drift')
    require(file_sha(ROOT/'config/assets/ui-menu-native-restore.json')==reports['image-labels']['menu_restore']['config_sha256'],
            'menu restoration frozen input drift')
    components={}
    for k,r in reports.items():
        components[k]={}
        for name,expected in r['files'].items():
            data=(WORK/k/name).read_bytes();require(sha(data)==expected,f'{k}/{name} component drift');components[k][name]=data
    current_font=load(ROOT/'config/fonts/zh-release-font.json');snapshot=current_font['allocation_snapshot']
    require(file_sha(ROOT/snapshot['path'])==snapshot['sha256'],'shared codebook allocation drift')
    require(load(FONT/'font/profile.json')['allocation_snapshot']==snapshot,'shared font profile drift')
    font_report=load(FONT/'sp-font/report.json');manifest=load(FONT/'font/manifest.json')
    require(manifest['proposal']['sha256']==proposal_sha,'verified font proposal drift')
    require(manifest['font_component']['decoded_font_sha256']==font_report['font']['decoded_sha256'],'verified font identity mismatch')
    stats=coverage(reports)
    stats['additional_chart_z_ending_titles']=len(reports['frame']['z_ending_titles'])
    stats['additional_chart_episode_labels']=len(reports['frame']['episode_labels'])
    stats['additional_chart_key_help']=len(reports['frame']['key_help'])
    proposal=load(PROPOSAL)
    verified_chars={a['character'] for key in ('assignments','surface_alias_assignments','source_compatibility_assignments') for a in proposal[key]}
    displayed=[r['output_text'] for c in reports['stage']['chunk_reports'] for r in c['bindings']]
    displayed.extend(r['output_text'] for r in reports['frame']['bindings'])
    displayed.extend(r['output_text'] for r in reports['frame']['key_help'])
    displayed.extend(r['output_text'] for r in reports['frame']['episode_labels'])
    displayed.extend(r['output_text'] for r in reports['frame']['z_ending_titles'])
    missing=sorted({ch for text in displayed for ch in TM_SCOPE.sub("", text) if ord(ch)>127 and ch!='　' and ch not in verified_chars})
    require(not missing,f'display characters outside verified shared font: {missing}')
    stats['unassigned_display_characters']=missing
    members=member_map(scan_iso9660(BASE));base=timed('read-base-members',lambda:{n:read_member(BASE,members,n)for n in {n for c in components.values()for n in c if not n.endswith(OVERLAY)}|{EXE,VT1}})
    patches={}
    old_system=ROOT/'work/build/special-disc/components/system-text';old_report=load(old_system/'report.json');old_exe=(old_system/EXE).read_bytes()
    require(sha(old_exe)==old_report['files'][EXE],'old system executable drift')
    patches[EXE],delta_count=merge_delta(base[EXE],old_exe,components['system'][EXE])
    stock_key_slots(patches[EXE])
    for site in (0x3B0E0,0x168A1C):require(patches[EXE][site:site+4]==bytes.fromhex('9f820134'),'special-range patch missing')
    require(reports['stage']['baseline']['sha256']==reports['system']['files'][STAGE+OVERLAY],'stage/system composition drift')
    stage_data=components['stage'][STAGE];frame_stage=components['frame'][STAGE]
    require(sha(base[STAGE])==reports['frame']['base_files'][STAGE],'frame stage base drift')
    slot=struct.unpack_from('<I',read_disc_member('HEDBDY/HB.BIN'),0x5174)[0]
    require(stage_data[:slot]==base[STAGE][:slot] and frame_stage[slot:]==base[STAGE][slot:],'STAGE chunk-zero overlay escaped its owner')
    patches[STAGE]=frame_stage[:slot]+stage_data[slot:]
    patches[STAGE],chart_report=apply_chart_visibility(patches[STAGE],slot)
    for name,data in components['frame'].items():
        if name==STAGE:continue
        require(sha(base[name])==reports['frame']['base_files'][name],f'frame {name} base drift');patches[name]=data
    # Compose system and frame edits relative to the preserved canary in
    # decoded space so later system text fixes survive the frame pass.
    # COMPDATA is decoded once here; every later writer edits this view and
    # it is compressed once after the instruction overrides.
    cd_allocation=patches[CD]
    cd_workspace=CompressedStreamWorkspace.open_zero_padded_allocation(CD,cd_allocation)
    system_cd=overlay_member(WORK/'system',CD).view(0).output
    merged_cd,_=merge_delta(cd_workspace.view().output,decode_production(base[CD]).output,system_cd)
    cd_workspace.replace(merged_cd,stage='system/frame merge')
    patches[CD]=cd_workspace
    for name,data in components['image-labels'].items():
        require(sha(base[name])==reports['image-labels']['base_files'][name],f'image {name} base drift');patches[name]=data
    patches.update(components['srvc'])
    source_table,_,stored_overrides,runtime_table=encoding_tables(PROPOSAL)
    dialogue_encoder=PreparedTextEncoder(source_table,stored_overrides)
    # SP's locked executable already translated the suffix of this menu label.
    # Regional frontends may have translated the entire string before assembly.
    menu = load(ROOT / 'corpus/zh/menu/remaining-ui.json')['slps_by_offset']
    parts_offset = 0x3B40C8
    native = '装備中のパーツ'.encode('cp932') + bytes(1)
    legacy = '装備中の部件'.encode('cp932').ljust(len(native), bytes(1))
    label = dialogue_encoder.encode(menu['0x3413B8'], terminate=True)
    require(len(label) <= len(native), 'SP equipped parts label exceeds native slot')
    label = label.ljust(len(native), bytes(1))
    end = parts_offset + len(native)
    exe = patches[EXE]
    require(exe[parts_offset:end] in (native, legacy, label), 'SP equipped parts label preimage drift')
    patches[EXE] = exe[:parts_offset] + label + exe[end:]
    patches[EXE],dialogue_color_report=apply_dialogue_speaker_prefixes(
        patches[EXE],'sp',encoded_prefixes={text:dialogue_encoder.encode(text,terminate=False)
                                         for text in ('“','（')})
    patches[EXE], library_members, library_report = timed(
        'current-shared-library', apply_shared_library, patches[EXE],
        lambda name: read_member(BASE, members, name), read_disc_member,
        source_table, stored_overrides, compdata=patches[CD])
    patches.update(library_members)
    qa_base=patches.get(QA_MEMBER)
    if qa_base is None:qa_base=read_member(BASE,members,QA_MEMBER)
    patches[QA_MEMBER],qa_report=timed('qa',apply_qa_layout,qa_base,patches[EXE],read_disc_member(QA_MEMBER),source_table,stored_overrides,runtime_table=runtime_table)
    patches[QA_MEMBER],library_menu_report=apply_library_menu(patches[QA_MEMBER],patches[EXE],read_disc_member(QA_MEMBER))
    patches[QA_MEMBER],squad_report=apply_nisv_names(patches[QA_MEMBER],patches[EXE],read_disc_member(QA_MEMBER),source_table,stored_overrides,runtime_table)
    patches[TERRAIN_MEMBER],terrain_report=apply_terrain_names(patches[TERRAIN_MEMBER],patches[EXE],read_disc_member(TERRAIN_MEMBER),source_table,stored_overrides,runtime_table)
    patches[EXE],weapon_report=apply_weapon_detail_labels(patches[EXE],source_table,stored_overrides,runtime_table)
    patches[EXE],weapon_parentheses_report=apply_weapon_detail_parentheses(patches[EXE],'sp')
    patches[EXE],spirit_cost_templates_report=apply_spirit_cost_templates(patches[EXE],'sp')
    patches[EXE],library_body_metrics_report=apply_library_body_metrics(patches[EXE],'sp')
    patches[EXE],library_optical_metrics_report=apply_library_optical_metrics(patches[EXE],'sp')
    patches[EXE],library_button_labels_report=apply_library_button_labels(patches[EXE],'sp')
    patches[VT1],patches[EXE],font_relocation_report=replace_font_with_relocation(patches[VT1],patches[EXE],(FONT/'sp-font/font.bin').read_bytes(),font_report['font']['decoded_sha256'])
    vt=sp_offsets(patches[EXE],VT1_TABLE,len(patches[VT1]));decoded_font=decode_production(patches[VT1][vt[3]:vt[4]]).output
    require(sha(decoded_font)==font_report['font']['decoded_sha256'],'assembled shared font mismatch')
    font_assignments=[r for key in ('assignments','surface_alias_assignments',
                                  'source_compatibility_assignments') for r in proposal[key]]
    patches[VT1],parenthesis_report=apply_parentheses(
        patches[VT1],patches[EXE],read_disc_member(VT1),read_disc_member(EXE),font_assignments,
        load_font_profile(ROOT,ROOT/'config/fonts/zh-release-font.json')['codec'])
    decoded_font=decode_production(patches[VT1][vt[3]:vt[4]]).output
    verify_terrain_names(patches[TERRAIN_MEMBER],patches[EXE],runtime_table,source_table,stored_overrides,font=decoded_font,proposal=proposal)
    verify_weapon_detail_labels(patches[EXE],runtime_table,source_table,stored_overrides,font=decoded_font,proposal=proposal)
    patches[CD],gravion_report=apply_gravion_labels(patches[CD],source_table,stored_overrides,runtime_table)
    patches[CD],unit_report=apply_unit_names(patches[CD],source_table,stored_overrides,runtime_table,decoded_font,proposal)
    patches[CD],pilot_report=apply_pilot_names(patches[CD],source_table,stored_overrides,runtime_table)
    patches[CD],name_unification_report=apply_name_unification(patches[CD],source_table,stored_overrides,runtime_table)
    name_table_report=verify_name_tables(patches[CD],read_disc_member(CD),decoded_font,proposal,runtime_table,source_table,patches[EXE])
    patches[CD],keyword_report=apply_keyword_names(patches[CD],source_table,stored_overrides,runtime_table)
    patches[CD],shared_labels_report=apply_shared_labels(patches[CD],source_table,stored_overrides,runtime_table)
    verify_title_bindings(decoded_view(patches[CD]).output)
    patches[VT1],title_report=timed('stage-titles',apply_stage_titles,patches[VT1],patches[EXE])
    patches[EXE],patches[VT1],link_report=apply_data_link_bonus(
        patches[EXE],patches[VT1],source_table,stored_overrides,runtime_table)
    from viewer_menu_atlas import apply_sp_vt1_pictures
    patches[VT1],vt1_pictures_report=apply_sp_vt1_pictures(
        patches[VT1],sp_offsets(patches[EXE],VT1_TABLE,len(patches[VT1])),ROOT)
    title_report.update(verify_stage_titles(patches[VT1],patches[EXE],require_intro=True))
    badge = load(ROOT/'config/assets/title-menu-zh.json')['version_badge']
    patches[VT1],patches[EXE],version_report=apply_title_version(patches[VT1],patches[EXE],badge)
    patches[EXE],skip_report=apply_skip(patches[EXE])
    patches[EXE],style_scissor_report=apply_style_slot_scissor(patches[EXE],'sp')
    patches,instruction_report=timed('instructions',apply_overrides,patches,read_disc_member,source_table,stored_overrides,runtime_table)
    require(patches[CD] is cd_workspace,'COMPDATA left its decoded workspace')
    patches[CD]=timed('compress-compdata',compress_compdata,cd_workspace,cd_allocation,(unit_report,pilot_report,keyword_report))
    stats['reviewed_instruction_overrides']=instruction_report['targets']
    stats['stage_entry_title_slots']=title_report['count']
    stats['stage_entry_title_images_rewritten']=title_report['rewritten']
    stats['inherited_world_map_titles']=reports['image-labels']['world_map_titles']['count']
    stats['sp_title_drawing_records']=reports['image-labels']['title_atlas']['drawing_records']
    stats['additional_native_unit_names']=unit_report['entries']
    stats['additional_native_pilot_name_fields']=pilot_report['entries']
    stats['repaired_keyword_list_names']=keyword_report['repaired_entries']
    stats['additional_native_unit_name_pointers']=unit_report['pointer_count']
    patches[STATUS_MEMBER], status_report = apply_status_labels(
        patches.get(STATUS_MEMBER, read_member(BASE, members, STATUS_MEMBER)))
    stats['battle_status_labels'] = len(status_report['labels'])
    patches[STATUS_MEMBER], prompt_report = apply_prompt_labels(patches[STATUS_MEMBER])
    stats['battle_prompt_labels'] = len(prompt_report['labels'])
    patches[STATUS_MEMBER], title_labels_report = apply_title_labels(patches[STATUS_MEMBER])
    stats['battle_title_labels'] = len(title_labels_report['labels'])
    patches[STATUS_MEMBER], ability_labels_report = apply_ability_labels(patches[STATUS_MEMBER])
    stats['battle_ability_labels'] = len(ability_labels_report['labels'])
    from srwz.ui_text_clarity import apply_chart
    chart_member = 'DATA/HSFC.BIN'
    patches[chart_member], chart_clarity_report = apply_chart(
        patches.get(chart_member, read_member(BASE, members, chart_member)), patches[EXE], ROOT)
    # The Special Theater event gallery is the last executable stage: it hooks
    # the fully text-patched executable, grows AID block 2 and the subtitled
    # effect chunks. Those three members outgrow their native allocation and
    # are relocated after the baseline image instead of written in place.
    AID,VEFF=GALLERY_MEMBERS[1],GALLERY_MEMBERS[2]
    require(AID not in patches and VEFF not in patches,'gallery members must still be native before the gallery stage')
    gallery=timed('event-gallery',apply_event_gallery,patches[EXE],read_member(BASE,members,AID),read_member(BASE,members,VEFF),
                  config=load_gallery_config(),workdir=WORK/'event-gallery',decoded_font=decoded_font)
    relocated=gallery['members'];del patches[EXE]
    relocated[EXE], no_bgm_report = timed('battle-viewer-no-bgm', apply_no_bgm, relocated[EXE],
                                        workdir=WORK/'no-bgm', proposal=PROPOSAL)
    # Voices SP's own effects request but its disc lacks (effect 256 frame 710)
    # are appended to CCC.MSB in place; KVMDATA.BIN, the member right after it,
    # moves to the image tail to make room. The directory grows in place.
    KVM='KURODATA/KVMDATA.BIN'
    require(VOICE_MSH not in patches and VOICE_MSB not in patches,'voice members must still be native before the gallery stage')
    gallery_config=load_gallery_config()
    voices=restore_voices(read_member(BASE,members,VOICE_MSH),members[VOICE_MSB].size,gallery_config.get('voice_restorations',[]),ROOT)
    grow={}
    if voices['msb_tail']:
        require(members[KVM].extent_lba==members[VOICE_MSB].extent_lba+-(-members[VOICE_MSB].size//2048),'KVMDATA.BIN no longer follows CCC.MSB')
        # KVMDATA.BIN may already carry the localized atlas; it moves as patched.
        patches[VOICE_MSH]=voices['msh'];relocated[KVM]=patches.pop(KVM) if KVM in patches else read_member(BASE,members,KVM);grow={VOICE_MSB:voices['msb_tail']}
    stats['event_gallery_restored_voices']=len(voices['receipt']['restored'])
    stats['event_gallery_scenes']=gallery['receipt']['scene_count']
    stats['event_gallery_captions']=gallery['receipt']['caption_count']
    DEST.parent.mkdir(parents=True,exist_ok=True);temporary=DEST.with_suffix('.tmp.iso')
    from special_disc import resource_view
    if resource_view.enabled():
        temporary = resource_view.ResourceView.create(WORK/'compiled.spview', BASE)
    else:
        require(not temporary.exists(),'another ISO assembly is in progress')
        timed('clone-baseline',copy_file,BASE,temporary)
    def write_members():
        with temporary.open('r+b')as stream:
            for name,data in patches.items():
                require(len(data)==members[name].size,f'{name} member length changed')
                stream.seek(members[name].extent_lba*2048);stream.write(data)
    timed('write-members',write_members)
    relocation=timed('relocate-gallery-members',append_members,temporary,members,relocated,grow=grow)
    after=member_map(scan_iso9660(temporary))
    require({n:(m.extent_lba,m.size)for n,m in members.items()if n not in relocated and n not in grow}=={n:(m.extent_lba,m.size)for n,m in after.items()if n not in relocated and n not in grow},'ISO directory/LBA drift')
    for name,data in patches.items():require(read_member(temporary,after,name)==data,f'{name} ISO reread mismatch')
    relocation_readback=verify_relocation(temporary,members,relocated,relocation,grow=grow)
    voice_readback=verify_restored(read_member(temporary,after,VOICE_MSH),grow.get(VOICE_MSB,b''),voices['receipt']) if grow else {'restored':[]}
    gallery_readback=verify_gallery_members(relocated[EXE],relocated[VEFF],gallery['receipt'])
    spans=[(members[n].extent_lba*2048,members[n].extent_lba*2048+len(d))for n,d in patches.items()]+[tuple(x)for x in relocation['touched_spans']]
    protected=timed('protected-ranges',verify_iso_ranges,BASE,temporary,merge_spans(spans))
    report=dict(schema_version=1,scenario_chart=chart_report,status='all_current_draft_text_written_static_verified_runtime_pending',iso=dict(path=str(DEST.relative_to(ROOT)),size=temporary.stat().st_size,sha256=protected['after_sha256']),baseline=dict(path=str(BASE.relative_to(ROOT)),sha256=BASE_SHA),coverage=stats,files={n:sha(d)for n,d in {**patches,**relocated}.items()},protected_iso_ranges=protected,relocated_members=relocation,relocation_readback=relocation_readback,event_gallery=gallery['receipt'],event_gallery_voices=dict(voices['receipt'],readback=voice_readback),event_gallery_readback=gallery_readback,system_executable_changed_bytes=delta_count,proposal_sha256=proposal_sha,decoded_font_sha256=sha(decoded_font),components={str((WORK/k/'report.json').relative_to(ROOT)):file_sha(WORK/k/'report.json')for k in reports},source_files={str(p.relative_to(ROOT)):file_sha(p)for p in sorted((ROOT/'tools/special_disc/writeback').glob('*.py'))},runtime='pending',editorial='draft',not_claimed=['all game surfaces translated','all stages runtime verified','PCSX2 manual acceptance','save/load regression'])
    report['font_relocation']=font_relocation_report
    report['battle_viewer_no_bgm']=no_bgm_report
    report['weapon_detail_labels']=weapon_report
    report['current_shared_library']=library_report
    report['weapon_detail_parentheses']=weapon_parentheses_report
    report['spirit_cost_templates']=spirit_cost_templates_report
    report['library_body_metrics']=library_body_metrics_report
    report['library_optical_metrics']=library_optical_metrics_report
    report['library_button_labels']=library_button_labels_report
    report['chart_title_clarity']=chart_clarity_report
    report['dialogue_speaker_colors']=dialogue_color_report
    report['native_parentheses']=parenthesis_report
    report['data_link_bonus']=link_report
    report['vt1_pictures']=vt1_pictures_report
    report['battle_square_skip']=skip_report
    report['style_slot_scissor']=style_scissor_report
    report['qa_layout']=qa_report
    report['instruction_overrides']=instruction_report
    report['library_menu']=library_menu_report
    report['nisv_squad_names']=squad_report
    report['terrain_names']=terrain_report
    report['gravion_labels']=gravion_report
    report['unit_names']=unit_report
    report['pilot_names']=pilot_report
    report['name_tables']=name_table_report
    report['keyword_list_names']=keyword_report
    report['shared_label_updates']=shared_labels_report
    report['name_unification_20261017']=name_unification_report
    report['title_version']=version_report
    report['stage_titles']=title_report
    report['world_map_titles']=reports['image-labels']['world_map_titles']
    report['title_atlas']=reports['image-labels']['title_atlas']
    report['battle_select_titles']=reports['image-labels']['battle_select_titles']
    report['menu_atlas_overlap']=reports['image-labels']['menu_atlas_overlap']
    report['battle_status_labels']=status_report
    report['battle_prompt_labels']=prompt_report
    report['battle_title_labels']=title_labels_report
    report['battle_ability_labels']=ability_labels_report
    if COMPONENT_CACHE is not None:
        report['incremental'] = COMPONENT_CACHE.receipt()
    # Verification must finish before either the current ISO or its receipt changes.
    if resource_view.enabled():
        temporary.save()
        write_json(temporary.with_suffix('.json'), report)
        with (WORK/'verify_full_text.log').open('w') as log:
            subprocess.run([sys.executable, str(ROOT/'tools/special_disc/verification/verify_full_text.py'),
                            '--iso', str(temporary), '--work-directory', str(WORK)], cwd=ROOT,
                           stdout=log, stderr=subprocess.STDOUT, check=True)
        final = resource_view.ResourceView.create(WORK/'final.spview', temporary)
        from srwz.typography_policy import load_policy
        if load_policy(ROOT)['mode'] != 'native':
            from srwz.typography_iso import _expected
            _, member, payload, _, _ = _expected(ROOT, 'sp', temporary)
            with final.open('r+b') as stream:
                stream.seek(member.extent_lba * 2048)
                stream.write(payload)
        from srwz.gunleon_sprite import animation_slot, repaired_slot
        offset, encoded = animation_slot(final, 'sp')
        with final.open('r+b') as stream:
            stream.seek(offset)
            stream.write(repaired_slot(encoded))
        final.save()
    else:
        timed('independent-readback-and-publication',verify_and_publish,temporary,DEST,WORK,report,original_iso_sha,original_manifest)
    write_json(WORK/'coverage.json',stats)
    print(json.dumps(report['iso'],ensure_ascii=False,indent=2))


def main():
    global WORK,DEST
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assemble-only',action='store_true')
    parser.add_argument('--force-rebuild',action='store_true',help='Rebuild every component without reusing prior outputs.')
    parser.add_argument('--work-directory',type=Path)
    parser.add_argument('--output',type=Path,default=CURRENT_ISO)
    args=parser.parse_args();DEST=args.output.resolve()
    if args.work_directory is not None:
        WORK=args.work_directory.resolve()
        if not args.assemble_only:require(not WORK.exists(),'build work directory must be new')
    elif args.assemble_only:
        parser.error('--assemble-only requires --work-directory for the exact build run')
    else:
        runs=WORK/'runs';runs.mkdir(parents=True,exist_ok=True)
        WORK=Path(tempfile.mkdtemp(prefix='build-',dir=runs))
    if not args.assemble_only:timed('components',build,force_rebuild=args.force_rebuild)
    timed('assembly-including-readback',assemble)

if __name__=='__main__':main()
