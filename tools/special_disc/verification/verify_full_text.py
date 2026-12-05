"""Independently reread every text binding from the assembled SP candidate ISO."""
from pathlib import Path
import argparse
import collections
import json
import re
import struct
import sys

ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'tools'),str(ROOT/'tools/special_disc/writeback')]

from build_full_text import BASE_SHA,DEST,WORK,PROPOSAL,CHUNKS
from special_disc.baselines import baseline_iso
from special_disc.writeback.tm_keys import stock_key_slots
from build_text_candidate import load,sha,file_sha,require,read_member,write_json
import migrate_stage_dialogue as st
from write_system_text import tickers,FULLWIDTH_DIGITS
from srwz.iso9660 import scan_iso9660,member_map
from srwz.codec import decode_production
from srwz.text import (TM_CLOSE_BYTES, TM_DELIMITER, TM_OPEN_BYTES, TM_SCOPE, decode_text,
                       normalize_original_fullwidth_ascii, two_byte_visible_spaces, verify_runtime_control_bytes)
from srwz import continuation_indent
from srwz.typography_policy import candidate_enabled
from srwz.summary import parse_summary, validate_scroll_placeholders
from special_disc.writeback.gravion_labels import verify_gravion_labels
from special_disc.writeback.unit_names import CONTRACT as UNIT_CONTRACT, verify_unit_names
from special_disc.writeback.pilot_names import CONTRACT as PILOT_CONTRACT, verify_pilot_names
from special_disc.verification.name_tables import verify_name_tables
from special_disc.writeback.keyword_list_names import CONTRACT as KEYWORD_CONTRACT, verify_keyword_names
from weapon_detail_labels import CONTRACT as WEAPON_CONTRACT, verify_weapon_detail_labels
from special_disc.writeback.terrain_names import CONTRACT as TERRAIN_CONTRACT, verify_terrain_names, MEMBER as TERRAIN_MEMBER
from special_disc.writeback.stage_titles import SNAPSHOT as TITLE_SNAPSHOT, verify_stage_titles, verify_title_bindings
from special_disc.writeback.world_map_titles import verify_world_map_titles
from special_disc.writeback.data_link_bonus import verify_data_link_bonus, TEXT_OVERRIDES
from special_disc.writeback.battle_square_skip import verify_skip
from special_disc.writeback.instruction_overrides import verify_overrides
from special_disc.writeback.qa_native import native_records
from special_disc.writeback.qa_layout import page as qa_page
from srwz.qa_typography import shared_records
from special_disc.writeback.library_menu import verify_library_menu
from special_disc.writeback.squad_names import verify_nisv_names
from special_disc.writeback.shared_label_updates import verify_shared_labels, audit_viewer_pilot_labels
from special_disc.writeback.name_unification import verify_name_unification
from write_frame_text import chart_help_render_text, validate_flow_layout
from parenthesis_glyphs import verify_parentheses
from srwz.weapon_detail_parentheses import verify_weapon_detail_parentheses
from srwz.spirit_cost_templates import verify_spirit_cost_templates
from srwz.library_body_metrics import verify_library_body_metrics
from srwz.library_optical_metrics import verify_library_optical_metrics
from srwz.library_button_labels import verify_library_button_labels
from srwz.dialogue_speaker_colors import verify_dialogue_speaker_prefixes
from srwz.style_slot_scissor import verify_style_slot_scissor
from srwz.text import PreparedTextEncoder
from special_disc.writeback.shared_library import verify_shared_library
from write_system_text import overlay_member
from srwz.library_work_titles import verify_work_title_pool
from special_disc.writeback.bazaar_heading import verify_bazaar_heading
from srwz.ui_menu_restore import apply_sp_atlas_overlap, apply_sp_traditional_atlas, verify_menu_restore
from srwz.ui_battle_select import SP_CONFIG as SP_BATTLE_SELECT, apply_atlas as apply_select_atlas
from srwz.ui_frame_uv import load_frame_uv_contract, verify_frame_uv_patches, frame_uv_preimage_for_verification
from srwz.ui_frame_joins import frame_join_preimage_for_verification, load_join_contract
from special_disc.writeback.battle_status import verify_status_labels, MEMBER as STATUS_MEMBER
from special_disc.writeback.battle_prompts import verify_prompt_labels
from special_disc.writeback.battle_titles import verify_title_labels
from special_disc.writeback.battle_abilities import verify_ability_labels


_TM_BYTES = re.compile(re.escape(TM_OPEN_BYTES) + rb'([^\x00\x0a]+?)' + re.escape(TM_CLOSE_BYTES))


def main(iso=None, work=None):
    global DEST, WORK
    from special_disc.resource_view import open_view
    if iso is not None:DEST=open_view(iso).resolve()
    # Component reports are pinned to the immutable build run in the manifest.
    manifest=load(DEST.with_suffix('.json'))
    roots={str((ROOT/path).parent.parent) for path in manifest['components']}
    require(len(roots)==1,'component reports belong to different build runs')
    WORK=Path(work).resolve() if work is not None else Path(roots.pop())
    require({str((WORK/k/'report.json').relative_to(ROOT)) for k in ('system','stage','srvc','frame','image-labels')}==set(manifest['components']),
            'verification work directory does not match pinned components')
    manifest=load(DEST.with_suffix('.json'));require(file_sha(DEST)==manifest['iso']['sha256'],'ISO identity drift')
    members=member_map(scan_iso9660(DEST));cache={};counts=collections.Counter()
    def member(name):
        if name not in cache:cache[name]=read_member(DEST,members,name)
        return cache[name]
    for name,expected in manifest['files'].items():require(sha(member(name))==expected,f'ISO member drift: {name}')
    for path,expected in manifest['components'].items():require(file_sha(ROOT/path)==expected,f'component report drift: {path}')
    gallery=None
    if 'event_gallery' in manifest:
        from special_disc.event_gallery.apply import verify_gallery_members
        gallery=verify_gallery_members(member('SLPS_259.20'),member('EFF/VEFF2DX.BIN'),manifest['event_gallery'])
        require(gallery==manifest['event_gallery_readback'],'SP event gallery independent readback drift')
        counts['event_gallery_subtitled_chunks']=gallery['subtitled_chunks']
    if 'battle_status_labels' in manifest:
        status_labels = verify_status_labels(member(STATUS_MEMBER))
        require(all(status_labels[k] == manifest['battle_status_labels'][k]
                    for k in status_labels), 'SP battle status independent readback drift')
        counts['battle_status_labels'] = len(status_labels['labels'])
    if 'battle_prompt_labels' in manifest:
        prompt_labels = verify_prompt_labels(member(STATUS_MEMBER))
        require(all(prompt_labels[k] == manifest['battle_prompt_labels'][k]
                    for k in prompt_labels), 'SP battle prompt independent readback drift')
        counts['battle_prompt_labels'] = len(prompt_labels['labels'])
    if 'battle_title_labels' in manifest:
        title_labels = verify_title_labels(member(STATUS_MEMBER))
        require(all(title_labels[k] == manifest['battle_title_labels'][k]
                    for k in title_labels), 'SP battle title independent readback drift')
        counts['battle_title_labels'] = len(title_labels['labels'])
    if 'battle_ability_labels' in manifest:
        ability_labels = verify_ability_labels(member(STATUS_MEMBER))
        require(all(ability_labels[k] == manifest['battle_ability_labels'][k]
                    for k in ability_labels), 'SP battle ability independent readback drift')
        counts['battle_ability_labels'] = len(ability_labels['labels'])
    image_report = load(WORK/'image-labels/report.json')
    require(verify_bazaar_heading(member('KURODATA/KVMDATA.BIN')) == image_report['bazaar_heading'],
            'SP bazaar independent readback receipt drift')
    counts['enlarged_bazaar_headings'] = 1
    chain_atlas, chain_drawings, traditional = apply_sp_traditional_atlas(
        member('KURODATA/KVMDATA.BIN'), member('KURODATA/KVPDATA.BIN'), ROOT, reverse=True, strict=True)
    require(traditional == image_report.get('traditional_atlas'), 'SP Traditional atlas independent readback drift')
    select_atlas, joined_drawings, overlap = apply_sp_atlas_overlap(
        chain_atlas, chain_drawings, ROOT, reverse=True, strict=True)
    require(overlap == image_report['menu_atlas_overlap'], 'SP menu overlap independent readback drift')
    pre_join_drawings, joins = frame_join_preimage_for_verification(
        joined_drawings, load_join_contract(ROOT, 'sp'))
    require(joins == image_report['frame_joins'], 'SP frame join independent readback drift')
    counts['frame_join_bytes'] = joins['byte_count']
    frame_contract = load_frame_uv_contract(ROOT, 'sp')
    frame_uv = verify_frame_uv_patches(pre_join_drawings, frame_contract)
    # The menu receipt seals the complete member before both frame repairs.
    menu_drawings = frame_uv_preimage_for_verification(pre_join_drawings, frame_contract)
    select_path = ROOT / SP_BATTLE_SELECT
    require(file_sha(select_path) == image_report['battle_select_titles']['config_sha256'],
            'SP battle SELECT contract drift')
    menu_atlas = apply_select_atlas(select_atlas, load(select_path), reverse=True, strict=True)
    require(verify_menu_restore(menu_atlas, menu_drawings, ROOT, 'sp')
            == image_report['menu_restore'], 'SP native menu independent readback receipt drift')
    counts['restored_native_menu_chunks'] = len(image_report['menu_restore']['restored_chunks'])
    require(all(image_report['shared_frame_uv'][k] == v for k, v in frame_uv.items()),
            'SP shared frame UV independent readback drift')
    counts['shared_frame_uv_endpoints'] = frame_uv['byte_count']
    table,_,overrides,readback=st.mst.encoding_tables(PROPOSAL)
    require(verify_gravion_labels(member('DATA/COMPDATA.BN'),readback)==manifest['gravion_labels'], 'SP Gravion label independent readback drift')
    library_base = baseline_iso('text-canary')
    library_base_members = member_map(scan_iso9660(library_base))
    library_counts = verify_shared_library(
        member('SLPS_259.20'), member,
        lambda name: read_member(library_base, library_base_members, name),
        st.read_disc_member, table, overrides, manifest['current_shared_library'], readback=readback)
    for key, value in library_counts.items():
        counts['current_library_' + key] = value
    from srwz.ui_text_clarity import apply_chart
    _, chart_clarity = apply_chart(member('DATA/HSFC.BIN'), member('SLPS_259.20'), ROOT, verify=True)
    require(chart_clarity == manifest['chart_title_clarity'], 'SP chart title clarity receipt drift')
    proposal=load(PROPOSAL)
    font_assignments=[r for key in ('assignments','surface_alias_assignments',
                                  'source_compatibility_assignments') for r in proposal[key]]
    native_parentheses=verify_parentheses(
        member('DATA/VT1.BIN'),member('SLPS_259.20'),st.read_disc_member('DATA/VT1.BIN'),
        st.read_disc_member('SLPS_259.20'),font_assignments,manifest['native_parentheses'])
    instructions=verify_overrides(member,readback)
    require(all(instructions[k]==manifest['instruction_overrides'][k] for k in ('targets','corpus_sha256','layout_sha256')),
            'instruction override receipt drift')
    counts['reviewed_instruction_overrides']=instructions['targets']
    unit_names=verify_unit_names(member('DATA/COMPDATA.BN'),readback)
    require(unit_names==manifest['unit_names']['labels'],'unit-name receipt drift')
    require(file_sha(UNIT_CONTRACT)==manifest['unit_names']['contract_sha256'],'unit-name contract drift')
    unit_corpus=manifest['unit_names']['corpus']
    require(file_sha(ROOT/unit_corpus['path'])==unit_corpus['sha256'],'unit-name corpus drift')
    counts['native_unit_names']=len(unit_names)
    counts['native_unit_name_pointers']=sum(len(r['pointer_sites']) for r in unit_names)
    pilot_names=verify_pilot_names(member('DATA/COMPDATA.BN'),readback)
    require(pilot_names==manifest['pilot_names']['labels'],'pilot-name receipt drift')
    require(file_sha(PILOT_CONTRACT)==manifest['pilot_names']['contract_sha256'],'pilot-name contract drift')
    pilot_corpus=manifest['pilot_names']['corpus']
    require(file_sha(ROOT/pilot_corpus['path'])==pilot_corpus['sha256'],'pilot-name corpus drift')
    counts['native_pilot_name_fields']=len(pilot_names)
    name_font_start,name_font_end=struct.unpack_from('<II',member('SLPS_259.20'),0x353790+12)
    name_font=decode_production(member('DATA/VT1.BIN')[name_font_start:name_font_end]).output
    name_tables=verify_name_tables(member('DATA/COMPDATA.BN'),st.read_disc_member('DATA/COMPDATA.BN'),
        name_font,proposal,readback,table,member('SLPS_259.20'))
    require(name_tables==manifest['name_tables'],'full name-table receipt drift')
    counts['all_unit_name_records']=name_tables['unit_records']
    counts['all_pilot_name_fields']=name_tables['pilot_fields']
    keyword_names=verify_keyword_names(member('DATA/COMPDATA.BN'),readback)
    require(keyword_names==manifest['keyword_list_names']['labels'],'keyword-list receipt drift')
    require(file_sha(KEYWORD_CONTRACT)==manifest['keyword_list_names']['contract_sha256'],'keyword-list contract drift')
    keyword_corpus=manifest['keyword_list_names']['corpus']
    require(file_sha(ROOT/keyword_corpus['path'])==keyword_corpus['sha256'],'keyword corpus drift')
    counts['keyword_list_names']=len(keyword_names)
    exe=member('SLPS_259.20');arc=member(st.STAGE);hb=member(st.HB)
    tm_slots = stock_key_slots(exe)
    tm_keys = {wire[:-1] for wire in tm_slots.values()}
    counts['stock_numeric_template_keys'] = len(tm_slots)
    qa_layout=load(ROOT/'config/products/special-disc/qa-layout.json')
    native_entries={r['id']:r for r in load(ROOT/'corpus/zh/special-disc/native-text.json')['entries']}
    qa_start,qa_end=struct.unpack_from('<II',exe,0x384A00+6*4)
    qa_chunk=decode_production(member('DATA/NISVDATA.BIN')[qa_start:qa_end]).output
    for binding in qa_layout['pages']:
        expected=[dict(r,text=two_byte_visible_spaces(r['text']))
                  for r in native_records(binding,native_entries[binding['id']])]
        actual=shared_records(qa_page(qa_chunk,binding['page']),readback)
        require(actual==expected,f'native Q&A final text/style/position drift: {binding["id"]}')
        counts['native_qa_pages']+=1
    library_menu=verify_library_menu(member('DATA/NISVDATA.BIN'),exe,st.read_disc_member('DATA/NISVDATA.BIN'))
    require(library_menu==manifest['library_menu'],'LIBRARY menu receipt drift')
    nisv_squads=verify_nisv_names(member('DATA/NISVDATA.BIN'),exe,readback)
    require(nisv_squads==manifest['nisv_squad_names'],'NISV squad receipt drift')
    counts['nisv_squad_names']=nisv_squads['names']
    skip_report=verify_skip(exe)
    require(manifest['battle_square_skip']['hook_sha256']==skip_report['hook_sha256'] and
            manifest['battle_square_skip']['contract_sha256']==skip_report['contract_sha256'],
            'square-skip receipt drift')
    # The gallery appends a program segment after the native executable image;
    # the Data Link verifier models the native-size code region only.
    native_exe_size=len(st.read_disc_member('SLPS_259.20'))
    require(exe[native_exe_size:]==b'' or 'event_gallery' in manifest,'executable grew without a gallery receipt')
    link_bonus=verify_data_link_bonus(exe[:native_exe_size],member('DATA/VT1.BIN'),readback)
    require(all(manifest['data_link_bonus'][k]==v for k,v in link_bonus.items()),'default Z bonus receipt drift')
    world_titles=verify_world_map_titles(member('MAP/MAPMODEL.BIN'),exe)
    require(world_titles==manifest['world_map_titles'],'world-map title receipt drift')
    counts['inherited_world_map_titles']=world_titles['count']
    intro=manifest.get('vt1_pictures',{}).get('intro_atlas')
    title_report=verify_stage_titles(member('DATA/VT1.BIN'),exe,require_intro=intro is not None)
    verify_title_bindings(decode_production(member('DATA/COMPDATA.BN')).output)
    expected_titles=dict(manifest['stage_titles'])
    # Earlier receipts stored the final group hash only in the intro writeback section.
    if intro and 'group_sha256' in intro:
        require(expected_titles['group_sha256'] in
                (intro['group_sha256'],load(TITLE_SNAPSHOT)['output_group_sha256']),'stage-title receipt drift')
        expected_titles['group_sha256']=intro['group_sha256']
    require(all(expected_titles[k]==v for k,v in title_report.items()),'stage-title receipt drift')
    require(file_sha(TITLE_SNAPSHOT)==manifest['stage_titles']['snapshot']['sha256'],'stage-title snapshot drift')
    counts['stage_entry_title_slots']=title_report['count']
    counts['stage_entry_title_images_rewritten']=title_report['rewritten']
    terrain=verify_terrain_names(member(TERRAIN_MEMBER),exe,readback,table,overrides,font=name_font,proposal=proposal)
    require(all(manifest['terrain_names'][k]==v for k,v in terrain.items()),'terrain receipt drift')
    require(file_sha(TERRAIN_CONTRACT)==manifest['terrain_names']['contract_sha256'],'terrain contract drift')
    counts['terrain_names']=terrain['occurrence_count']
    equipped_parts = decode_text(exe, 0x3B40C8, readback, end=0x3B40D7)
    require(equipped_parts.terminator == 'nul' and
            equipped_parts.text == load(ROOT/'corpus/zh/menu/remaining-ui.json')['slps_by_offset']['0x3413B8'],
            'SP equipped parts label independent readback drift')
    weapon_labels=verify_weapon_detail_labels(exe,readback,table,overrides,font=name_font,proposal=proposal)
    weapon_parentheses=verify_weapon_detail_parentheses(exe,'sp')
    library_body_metrics=verify_library_body_metrics(exe,'sp')
    library_optical_metrics=verify_library_optical_metrics(exe,'sp')
    library_button_labels=verify_library_button_labels(exe,'sp')
    spirit_costs=verify_spirit_cost_templates(exe,'sp')
    for key,value in spirit_costs.items():
        require(manifest['spirit_cost_templates'][key]==value,'SP spirit-cost template receipt drift')
    dialogue_encoder=PreparedTextEncoder(table,overrides)
    dialogue_colors=verify_dialogue_speaker_prefixes(
        exe,'sp',encoded_prefixes={text:dialogue_encoder.encode(text,terminate=False)
                                  for text in ('“','（')})
    for key,value in dialogue_colors.items():
        require(manifest['dialogue_speaker_colors'][key]==value,'SP dialogue speaker-color receipt drift')
    style_scissor=verify_style_slot_scissor(exe,'sp')
    for key,value in style_scissor.items():
        require(manifest['style_slot_scissor'][key]==value,'SP style-slot scissor receipt drift')
    for key,value in weapon_parentheses.items():
        require(manifest['weapon_detail_parentheses'][key]==value,'weapon parenthesis receipt drift')
    require(weapon_labels==manifest['weapon_detail_labels']['labels'],'weapon label receipt drift')
    require(file_sha(WEAPON_CONTRACT)==manifest['weapon_detail_labels']['contract_sha256'],'weapon contract drift')
    counts['weapon_detail_runtime_labels']=len(weapon_labels)
    off=struct.unpack_from('<69I',hb,st.sd.HB_STAGE_TABLE)
    mod=st.sd.sd_stage_module();functions=mod.read_stage_function_addresses(st.read_disc_member('SLPS_259.20'),start=st.sd.SD_FUNCTION_TABLE[0],end=st.sd.SD_FUNCTION_TABLE[1])
    stage_data={i:decode_production(arc[off[i]:off[i+1]]).output for i in range(68)}
    # Independently require exactly the chart visibility instruction delta.
    frame_flow=decode_production((WORK/'frame'/st.STAGE).read_bytes()[:off[1]]).output
    expected_flow=bytearray(frame_flow)
    require(expected_flow[0xD88:0xD8C]==bytes.fromhex('2b500200'),'chart source instruction drift')
    expected_flow[0xD88:0xD8C]=bytes.fromhex('01000a24')
    require(stage_data[0]==expected_flow,'chart patch escaped its single instruction')
    counts['chart_visibility_instructions']=1
    report=load(WORK/'stage/report.json')
    for chunk in report['chunk_reports']:
        i=chunk['chunk'];data=stage_data[i];parsed=mod.parse_stage(data,readback,stage_index=i,function_address=functions[i],base_address=st.sd.SD_STAGE_BASE)
        actual={e.entry_id:e for e in parsed.entries if e.kind!='speaker'}
        speakers={int(r['target'].rsplit('/',1)[1]):r['output_text'] for r in chunk['bindings'] if '/speaker/'in r['target']}
        system_stage=overlay_member(WORK/'system',st.STAGE) if i==CHUNKS[0] else system_stage
        before=mod.parse_stage(system_stage.view(i).output,table,stage_index=i,function_address=functions[i],base_address=st.sd.SD_STAGE_BASE)
        source={e.entry_id:e for e in before.entries}
        for row in chunk['bindings']:
            if row['layout']=='formation_name':
                for w in row['writes']:
                    require(decode_text(data,w['offset'],readback).text==row['output_text'],'formation ISO reread')
                    counts['formation_cells']+=1
            elif '/speaker/'not in row['target']:
                e=actual[row['native_id']]
                stored=continuation_indent.store(row['output_text']) if row['layout']=='story_dialogue' and candidate_enabled() else row['output_text']
                require(e.text==stored,f"stage ISO reread: {row['target']}")
                if TM_DELIMITER.search(e.text):
                    raw = data[e.text_offset:decode_text(data, e.text_offset, readback).end]
                    keys = _TM_BYTES.findall(raw)
                    require(not TM_DELIMITER.search(TM_SCOPE.sub('', e.text)) and
                            len(keys) == len(TM_SCOPE.findall(e.text)) and all(key in tm_keys for key in keys),
                            f"stage numeric template does not match executable: {row['target']}")
                    counts['stage_number_templates'] += len(keys)
                if e.kind=='dialogue':
                    prefix=decode_text(data,e.text_offset,readback,stop_at_newline=True)
                    sid=source[e.entry_id].speaker_id
                    if prefix.terminator=='newline':require(prefix.text==speakers[sid],f'speaker ISO reread: {e.entry_id}')
                counts['stage_text_records']+=1
    # Each surface is checked using its physical records, not the component's compressed-byte hash alone.
    decoded_cache={}
    def decoded(name,index,start):
        key=(name,index)
        if key not in decoded_cache:
            offsets=st.sd.table_offsets(exe,start,len(member(name)))
            decoded_cache[key]=decode_production(member(name)[offsets[index]:offsets[index+1]]).output
        return decoded_cache[key]
    for row in load(WORK/'frame/report.json')['bindings']:
        target=row['target'];name=row['member'];text=normalize_original_fullwidth_ascii(row['output_text']).replace(' ','　')
        text=TEXT_OVERRIDES.get(target,text)  # Explicit product behavior overrides.
        if target.startswith(('sd/vt1/','sd/group/')):
            data=decoded(name,row['chunk'],st.sd.VT1_TABLE);per=st.sd.VT1_PAGES[row['chunk']];start=row['page']*per
            lines=[decode_text(data,(start+j)*57,readback,stop_at_newline=True).text.rstrip('　') for j in range(per)]
            actual=lines[0].strip('　') if target.startswith('sd/group/') else '\n'.join(lines)
        elif target.startswith('sd/hsfc/'):
            data=decoded(name,0,st.sd.HSFC_TABLE);cell=st.sd.HSFC_SUMMARIES[1]
            actual='\n'.join(decode_text(data,row['offset']+j*cell,readback).text for j in range(3)).rstrip('\n');text=text.rstrip('\n')
        elif target.startswith('sd/mtzspros/'):
            data=decoded(name,row['chunk'],st.sd.MTZSPROS_TABLE);entries=parse_summary(data,readback,chunk_index=row['chunk']).entries
            entry=entries[int(target.rsplit('/',1)[1])];actual=entry.text
            native_archive=st.read_disc_member(name)
            native_offsets=st.sd.table_offsets(st.read_disc_member('SLPS_259.20'),st.sd.MTZSPROS_TABLE,len(native_archive))
            a,b=native_offsets[row['chunk']:row['chunk']+2]
            native_entries=parse_summary(decode_production(native_archive[a:b]).output,table,chunk_index=row['chunk']).entries
            validate_scroll_placeholders(native_entries[entry.ordinal].text,actual,label=target+' ISO',
                                         payload=data[entry.text_offset:entry.text_offset+entry.allocated_length])
        else:
            data=stage_data[0] if name==st.STAGE else decode_production(member(name)).output if name=='DATA/COMPDATA.BN' else member(name)
            actual=decode_text(data,row['offset'],readback).text
            for site in row.get('pointer_sites',[]):require(struct.unpack_from('<I',data,site)[0]==st.sd.COMPDATA_BASE+row['offset'],'chapter title pointer ISO reread')
        require(actual==text,f'frame ISO reread: {target}: {actual!r} != {text!r}')
        if target.startswith('sd/flow/synopsis/'):
            validate_flow_layout(actual)
        counts['frame_targets']+=1
    source_flow=decode_production(st.read_disc_member(st.STAGE)).output
    episode_labels=json.loads((ROOT/"config/editorial/special-disc/chart-episode-labels.json").read_text())
    for start,total in ((0x7510,21),(0x14B20,110)):
        for index in range(total):
            at=start+112*index
            source=decode_text(source_flow,at,table,end=at+16).text
            expected=normalize_original_fullwidth_ascii(source.replace('最終話',episode_labels['final_label']['translation']).replace('話',episode_labels['numbered_suffix']['translation']))
            actual=decode_text(stage_data[0],at,readback,end=at+16)
            require(actual.text==expected and actual.terminator=='nul','chart episode label ISO reread')
            counts['chart_episode_labels' if source else 'chart_empty_labels_preserved']+=1
            if source=='最終話':counts['chart_final_episode_labels']+=1
    # Audit all 110 native titles, including the final three missed by the old 107-record loop.
    BASE=baseline_iso('text-canary')
    require(file_sha(BASE)==BASE_SHA,'Z title baseline drift')
    base_flow=decode_production(read_member(BASE,member_map(scan_iso9660(BASE)),st.STAGE)).output
    endings=load(ROOT/'config/editorial/special-disc/chart-z-ending-titles.json')
    corpus={r['id']:r for r in load(ROOT/endings['corpus'])['entries']}
    ending_rows={r['index']:r for r in endings['entries']}
    require(sorted(ending_rows)==[107,108,109],'Z ending inventory drift')
    require(struct.unpack_from('<I',source_flow,0x17C94)[0]==st.sd.SD_STAGE_BASE+0x14B20,'Z title table pointer drift')
    require(struct.unpack_from('<h',source_flow,0x14B20+110*112+0x50)[0]==70,'Z title terminator drift')
    title_audit=[]
    for index in range(110):
        at=0x14B30+112*index;source=decode_text(source_flow,at,table,end=at+64).text
        if index in ending_rows:
            binding=ending_rows[index];row=corpus[binding['corpus_id']]
            require(binding['offset']==at and binding['max_bytes']==64,'Z ending field drift')
            require(source==binding['source_text'] and sha(source.encode())==binding['source_text_sha256']==row['source_text_sha256'],'Z ending source mismatch')
            expected=normalize_original_fullwidth_ascii(row['translation']).replace(' ','　')
            counts['chart_z_ending_titles']+=1
        else:
            expected=decode_text(base_flow,at,readback,end=at+64).text
            require(stage_data[0][at:at+64]==base_flow[at:at+64],'existing Z title bytes changed')
        actual=decode_text(stage_data[0],at,readback,end=at+64)
        require(actual.text==expected and actual.terminator=='nul','Z title ISO reread')
        require(not re.search('[\u3040-\u30ff]',actual.text),'untranslated kana in Z title')
        title_audit.append(dict(index=index,offset=at,source_text=source,output_text=actual.text,verification='main-stage-name-corpus' if index in ending_rows else 'preserved-translated-baseline'))
        counts['chart_z_titles_audited']+=1
    write_json(WORK/'z-title-audit.json',dict(iso=manifest['iso'],titles=title_audit))
    help_config=load(ROOT/'config/editorial/special-disc/chart-key-help.json')
    original_flow=decode_production(st.read_disc_member(st.STAGE)).output
    for row in help_config['entries']:
        at=row['offset'];size=row['max_bytes'];data=stage_data[0]
        require(decode_text(original_flow,at,table).text==row['source_text'],'chart help source mismatch')
        expected=two_byte_visible_spaces(normalize_original_fullwidth_ascii(chart_help_render_text(row)))
        actual=decode_text(data,at,readback,end=at+size)
        require(actual.text==expected and actual.terminator=='nul','chart help final ISO reread')
        for site in row['pointer_sites']:
            require(struct.unpack_from('<I',data,site)[0]==st.sd.SD_STAGE_BASE+at,'chart help final pointer changed')
        counts['chart_key_help']+=1
    shared_labels=verify_shared_labels(member('DATA/COMPDATA.BN'),readback)
    require(shared_labels==manifest['shared_label_updates'],'SP shared-label receipt drift')
    counts['current_shared_labels']=len(shared_labels['labels'])
    unified=verify_name_unification(member('DATA/COMPDATA.BN'),readback)
    require(unified==manifest['name_unification_20261017'],'SP name-unification receipt drift')
    counts['name_unification_slots']=len(unified['labels'])
    counts['viewer_pilot_list_records']=audit_viewer_pilot_labels(
        decode_production(member('DATA/COMPDATA.BN')).output,readback)['records']
    # System text: account for every template expansion and every ticker source.
    system=load(WORK/'system/report.json');cd=decode_production(member('DATA/COMPDATA.BN')).output
    work_title_proof=verify_work_title_pool(cd,decode_production(st.read_disc_member('DATA/COMPDATA.BN')).output,readback,edition='sp')
    work_title_locations={r['source_offset']:r for r in work_title_proof['titles']}
    shared={r['id']:r for r in system['tail_shared']}
    rows=load(ROOT/'corpus/zh/special-disc/system-text.json')['entries']
    for row in load(ROOT/'corpus/zh/special-disc/frame-text.json')['entries']:
        for target in row['locations']:
            if target.startswith(('sd/exe/','sd/compdata/')):rows.append({**row,'id':target})
    source_stage=(ROOT/'work/build/special-disc/components/flow/DATA/STAGE.BIN').read_bytes()
    ticker_places=collections.defaultdict(list)
    for i in range(1,68):
        for at,text in tickers(decode_production(source_stage[off[i]:off[i+1]]).output,table):ticker_places[text].append((i,at))
    for row in rows:
        target=row['id'];expected=two_byte_visible_spaces(normalize_original_fullwidth_ascii(row['translation']))
        expected=TEXT_OVERRIDES.get(target,expected)
        if target=='sd/exe/wallpaper-names':
            original_exe=st.read_disc_member('SLPS_259.20')
            for at in row['locations']:
                source=decode_text(original_exe,at,table).text;number=int(source.translate(FULLWIDTH_DIGITS)[-3:])
                actual=decode_text(exe,at,readback);formatted=expected.format(n=number)
                require(actual.text==formatted,'wallpaper template ISO reread')
                counts['system_native_controls']+=len(verify_runtime_control_bytes(exe[at:actual.end],readback,formatted))
                counts['system_writes']+=1
        elif target.startswith('sd/stage-location/'):
            for chunk, at in row['stage_slots'].items():
                actual = decode_text(stage_data[int(chunk)], at, readback, end=at + row['capacity_bytes'])
                require(actual.terminator == 'nul' and actual.text == expected,
                        f'STAGE {chunk} location ISO reread: {target}')
                counts['system_writes'] += 1
        elif target.startswith('sd/ticker/'):
            places=ticker_places[row['source_text']];require(bool(places),f'ticker has no native occurrence: {target}')
            for i,at in places:
                actual=decode_text(stage_data[i],at,readback)
                require(actual.text==expected,'ticker ISO reread')
                counts['system_native_controls']+=len(verify_runtime_control_bytes(stage_data[i][at:actual.end],readback,expected))
                counts['ticker_slots']+=1
            counts['ticker_sources']+=1
        else:
            require(target.startswith(('sd/exe/','sd/compdata/')),'unknown system source kind')
            at=int(shared[target]['now'],16) if target in shared else int(target.rsplit('/',1)[1],16)
            if target.startswith('sd/exe/') and at in tm_slots:
                continue  # The executable lookup table was verified byte for byte above.
            data=exe if target.startswith('sd/exe/') else cd
            if target.startswith('sd/compdata/') and at in work_title_locations:
                binding=work_title_locations[at]
                # This source binding now resolves through its locked relocated table.
                at=binding['offset'];expected=binding['stored_translation']
            actual=decode_text(data,at,readback)
            require(actual.text==expected,f'system ISO reread: {target}')
            from special_disc.writeback.battle_viewer_descriptions import verify_name_marker
            counts['battle_viewer_name_substitutions']+=verify_name_marker(
                data[at:actual.end],target,row['source_text'],expected)
            controls=verify_runtime_control_bytes(data[at:actual.end],readback,expected)
            counts['system_native_controls']+=len(controls)
            counts['system_writes']+=1
            for site in shared.get(target,{}).get('pointer_slots',[]):require(struct.unpack_from('<I',data,int(site,16))[0]==st.sd.COMPDATA_BASE+at,'shared system title pointer')
    result=dict(status='all_bound_text_reread_from_final_iso',iso=manifest['iso'],counts=dict(counts),component_hashes_verified=True,scope='STAGE dialogue/speakers/conditions/formations; frame physical records; system writes/templates/tickers. SRVC and indexed image component readbacks are bound to exact ISO member hashes.')
    result['instruction_overrides']=instructions
    result['scope']+=' Reviewed fixed instructions, Q&A metadata and explicit tutorial/Q&A page records.'
    result['weapon_detail_labels']=weapon_labels
    result['weapon_detail_parentheses']=weapon_parentheses
    result['spirit_cost_templates']=spirit_costs
    result['library_body_metrics']=library_body_metrics
    result['library_optical_metrics']=library_optical_metrics
    result['library_button_labels']=library_button_labels
    result['native_parentheses']=native_parentheses
    result['data_link_bonus']=link_bonus
    result['battle_square_skip']=skip_report
    result['style_slot_scissor']=style_scissor
    if gallery is not None:
        result['event_gallery']=gallery
        result['scope']+=' Event gallery hooks, payload segment and subtitled effect chunks.'
    result['scope']+=' Weapon category/effect-2 MIPS strings and surrounding native instructions.'
    write_json(WORK/'independent-readback.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--iso',type=Path)
    parser.add_argument('--work-directory',type=Path)
    args=parser.parse_args();main(args.iso,args.work_directory)
