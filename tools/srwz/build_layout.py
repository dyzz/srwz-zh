"""Production layout bridge to the exact browser/Node scene engine.

Resource owners retain source binding, timing decisions, encoding and capacity.
Stored dialogue is validated, never silently rewrapped by a build.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import hashlib
import math
import re
from pathlib import Path
from .js_layout import ROOT, layout_batch, request_layout, JsLayoutError
from .typography_policy import options as typography_options, candidate_enabled

LIBRARY_SCENES={'CHAR':'library_character','ROBO':'library_robot','KYWD':'library_glossary'}
RUNTIME_FILES=('engine.mjs','contracts.mjs','cli.mjs','cli-handler.mjs','proportional-selection.mjs','proportional-metrics.mjs','story-ink.mjs','story-ink-data.mjs')

def runtime_inputs(root:Path=ROOT):
    return {f'shared_js_{Path(name).stem.replace("-","_")}':dict(path='shared/text-layout/'+name,
        sha256=hashlib.sha256((root/'shared/text-layout'/name).read_bytes()).hexdigest(),size=(root/'shared/text-layout'/name).stat().st_size)for name in RUNTIME_FILES}

def library_input(text):
    from .library_typography import normalize_body_controls
    # The shared prose engine distinguishes physical wraps from indented
    # paragraph starts and blank separators. Do not erase that ownership here.
    text=normalize_body_controls(text).replace('\r','')
    baseline='<width:15><space:15>'
    if re.search(r'<(?:width|space):',text) and not text.startswith(baseline):text=baseline+text
    return text

ENV_LAYOUT_CACHE='SRWZ_LAYOUT_CACHE'
ENV_LAYOUT_CACHE_REFRESH='SRWZ_LAYOUT_CACHE_REFRESH'
LAYOUT_CACHE_SCHEMA=1
_ENGINE_IDENTITY=None

def _engine_identity():
    """Everything besides the request that decides a layout answer: engine bytes and Node."""
    global _ENGINE_IDENTITY
    if _ENGINE_IDENTITY is None:
        import os,shutil,subprocess
        node=os.environ.get('SRWZ_NODE') or shutil.which('node')
        if not node:raise RuntimeError('Node.js required for shared JS layout; set SRWZ_NODE')
        version=subprocess.run([node,'--version'],text=True,capture_output=True,check=True,timeout=30).stdout.strip()
        _ENGINE_IDENTITY=[LAYOUT_CACHE_SCHEMA,version,sorted((key,row['sha256'])for key,row in runtime_inputs().items())]
    return _ENGINE_IDENTITY

class _LibraryLayoutCache:
    """Content-addressed answers of the library scene layout, one small file each.

    The key binds the exact engine files, the Node version and the complete
    request, so an entry is the answer the same engine gives again. A forced
    rebuild sets the refresh variable: nothing is read, every answer is
    recomputed and rewritten.
    """
    def __init__(self):
        import os
        raw=os.environ.get(ENV_LAYOUT_CACHE,'').strip()
        self.root=Path(raw)/'library' if raw else None
        self.read=self.root is not None and os.environ.get(ENV_LAYOUT_CACHE_REFRESH,'') in ('','0')
    def path(self,request):
        import json
        digest=hashlib.sha256(json.dumps([_engine_identity(),request],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        return self.root/digest[:2]/(digest+'.json')
    def get(self,path):
        import json
        if not self.read:return None
        try:value=json.loads(path.read_text(encoding='utf-8'))
        except (OSError,ValueError):return None
        if not isinstance(value,list) or len(value)!=2:return None
        ok,answer=value
        if ok is False and isinstance(answer,str):return (False,answer)
        if (ok is True and isinstance(answer,list) and len(answer)==2 and isinstance(answer[0],str)
                and isinstance(answer[1],list) and all(type(cell) is int for cell in answer[1])):
            return (True,(answer[0],tuple(answer[1])))
        return None
    def put(self,path,value):
        import json,os
        try:
            path.parent.mkdir(parents=True,exist_ok=True)
            temporary=path.with_name(f'.{path.name}.{os.getpid()}.tmp')
            temporary.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
            temporary.replace(path)
        except OSError:
            pass  # The cache is an optimization only.

def _library_protected_terms(kind, text):
    """Keep names intact after the engine joins physical corpus rows."""
    plain=text.replace('\n','')
    if kind=='ROBO':
        # Limit these rules to the Z Gundam descriptions comparing both weapons.
        for pair in (('米加火箭发射器','超级米加发射器'),('米加火箭發射器','超級米加發射器')):
            if all(term in plain for term in pair):
                return [*pair,'敏锐的反应','敏銳的反應','敏鋭的反應']
    if kind=='CHAR':
        for names in (('夏尔雷·费里贝','乌鲁古斯克','乌布斯','加埃拉'),
                      ('夏爾雷·費里貝','烏魯古斯克','烏布斯','加埃拉')):
            if names[0] in plain:
                return list(names)
    return []

def library_batch(keys, *, typography=None, chinese_punctuation=None):
    typography,chinese_punctuation=typography_options(typography,chinese_punctuation)
    keys=list(keys);result={}
    batch_size=64 if typography=='proportional' else 256
    from .library_typography import library_typography
    from .parallel import worker_count
    cache=_LibraryLayoutCache()
    pending=[]
    for key in dict.fromkeys(keys):
        kind,text=key
        prepared=library_input(text)
        if typography=='proportional':
            prepared=library_typography(prepared,'DSCR',domain={'CHAR':'character','ROBO':'robot','KYWD':'glossary'}[kind],typography=typography)
        options=dict(typography=typography,chinesePunctuation=chinese_punctuation)
        terms=_library_protected_terms(kind, prepared)
        if terms:
            options.update(protectWords=True,protectedTerms=terms)
        request=dict(scene=LIBRARY_SCENES[kind],text=prepared,options=options)
        path=cache.path(request) if cache.root is not None else None
        known=cache.get(path) if path is not None else None
        if known is not None:result[key]=known
        else:pending.append((key,request,path))
    groups=[pending[start:start+batch_size] for start in range(0,len(pending),batch_size)]
    batches=[[request for _,request,_ in group] for group in groups]
    timeout=120 if typography=='proportional' else 30
    # The work runs in the Node child processes, so threads are enough here.
    with ThreadPoolExecutor(max_workers=worker_count(len(batches) or 1)) as pool:
        responses=list(pool.map(lambda requests:layout_batch(requests,timeout=timeout),batches))
    for group,answers in zip(groups,responses):
        for (key,request,path),response in zip(group,answers,strict=True):
            if not response['ok']:
                result[key]=(False,response['error']['message'])
            else:
                value=response['result']
                expected=request['text']
                if typography=='proportional':expected=expected.replace('<z>','').replace('</z>','')
                if value['text'].replace('\n','')!=expected.replace('\n',''):raise ValueError('JS library layout changed authored content')
                result[key]=(True,(value['text'],tuple(math.ceil(r['occupiedPx']/value['step'])for r in value['rows'])))
            if path is not None:cache.put(path,result[key])
    return {key:result[key] for key in keys}

def reflow_story(text,*,profile,protected_terms=(),stage_keyword_links=False,**_):
    from .chinese_layout import ChineseLayoutError,ReflowResult
    if (profile.profile_id,profile.default_advance_px,profile.maximum_width,profile.first_line_maximum_width,profile.continuation_indent)!=('story_dialogue',21,22,23,'　'):
        raise ChineseLayoutError('Shared JS story scene/profile drift')
    try:r=request_layout(text,'story',options=dict(maxLines=profile.maximum_lines,protectedTerms=list(protected_terms),keywordLinks=stage_keyword_links,typography=typography_options()[0],chinesePunctuation=typography_options()[1]))
    except JsLayoutError as error:raise ChineseLayoutError(str(error))from error
    return ReflowResult(text,r['text'],'shared_js',tuple(math.ceil(row['occupiedPx']/21)-(1 if i else 0)for i,row in enumerate(r['rows'])))

def reflow_prose(text,*,scene,maximum_lines=None,resource_id=None,typography=None,chinese_punctuation=None):
    typography,chinese_punctuation=typography_options(typography,chinese_punctuation)
    options={"typography":typography,"chinesePunctuation":chinese_punctuation}
    if maximum_lines is not None:options['maxLines']=maximum_lines
    if resource_id is not None:options['resourceId']=resource_id
    return request_layout(text,scene,options=options)

# Block 1 of a stage script runs on the tactical map: the portrait pushes the
# box right, so text starts near x=212 and the screen ends at 640.
MAP_DIALOGUE_SECTION=re.compile(r'/dialogue/01\.')
SCENE_WIDTH_LIMITS={'battle':462,'story_map':420,'sp_story_map':420}

def dialogue_scene(entry_id, *, edition=None):
    if MAP_DIALOGUE_SECTION.search(entry_id):
        return 'sp_story_map' if edition == 'sp' else 'story_map'
    return 'story'

def stored_geometry_issues(rows,scene,*,batch_size=256,typography=None,chinese_punctuation=None,
                           ink_font=None,story_ink=True):
    """Rows are (identity, text, keyword_links); reject geometry without reflow.

    Special aligned/choice owners keep their source structure. This gate checks
    physical widths/row count; existing owner gates still check their indents.
    """
    typography,chinese_punctuation=typography_options(typography,chinese_punctuation)
    rows=list(rows);issues={}
    from .parallel import worker_count
    groups=[rows[start:start+batch_size] for start in range(0,len(rows),batch_size)]
    calibrated = (story_ink and scene in ('story','story_map') and
                  typography=='proportional' and chinese_punctuation=='compact')
    from .build_language import corpus_language
    if calibrated and ink_font is None:
        ink_font = 'hant' if corpus_language(ROOT) == 'zh-Hant' else 'hans'
    options = dict(typography=typography, chinesePunctuation=chinese_punctuation)
    if calibrated:
        options['inkFont']=ink_font
    batches = [[dict(action='geometry' if calibrated else 'measure', scene=scene, text=text.replace('\\n','\n'),
                     options=dict(options, keywordLinks=links)) for _,text,links in group]
               for group in groups]
    # The measuring runs in Node child processes, so threads are enough; answers keep batch order.
    if len(batches)>1:
        with ThreadPoolExecutor(max_workers=worker_count(len(batches))) as pool:
            answers=list(pool.map(layout_batch,batches))
    else:
        answers=[layout_batch(requests) for requests in batches]
    for group,responses in zip(groups,answers):
        for (identity,_,_),response in zip(group,responses):
            if not response['ok']:
                issues[identity]=(f'JS {response["error"]["message"]}',)
                continue
            if not calibrated:
                measured=response['result']
                limit=SCENE_WIDTH_LIMITS.get(scene,483)
                maximum=2 if scene=='battle' else 3
                if len(measured['rows'])>maximum or any(
                    row.get('fitPx',row['occupiedPx'])>limit and
                    not (scene=='battle' and battle_trailing_hangs(row,limit))
                    for row in measured['rows']
                ):
                    issues[identity]=(f'shared JS {scene} geometry exceeds {maximum} rows / {limit}px',)
                continue
            problems=[]
            for issue in response['result']['issues']:
                if 'status' in issue:
                    problems.append(f"shared JS {scene} geometry row {issue['row']}: "
                                    f"{issue['status']}" + (f" (ink margin {issue['marginPx']:.2f}px)"
                                    if issue['marginPx'] is not None else " (ink bound unavailable)"))
                elif issue['code']=='rows':
                    problems.append(f"shared JS {scene} geometry exceeds row limit")
                else:
                    problems.append(f"shared JS {scene} geometry exceeds {issue['limitPx']}px")
            if problems:
                issues[identity]=tuple(problems)
    return issues

# Battle subtitles clip at screen X=640. Measured per trailing glyph on Metal 4x, then 2px of margin.
BATTLE_TRAILING_ALLOWANCE_PX = {'？':20,'》':20,'：':21,'】':21,'”':22,'）':22,'。':23,'、':24,'，':26,'；':26,'！':27}

def battle_trailing_hangs(row,limit):
    glyphs=[g for g in row['glyphs'] if g['text'] not in (' ','　')]
    allowance=BATTLE_TRAILING_ALLOWANCE_PX.get(glyphs[-1]['text']) if glyphs else None
    return allowance is not None and row['advancePx']<=limit+allowance

def verify_stored(rows,scene,*,batch_size=256,typography=None,chinese_punctuation=None,story_ink=True):
    rows=list(rows)
    issues=stored_geometry_issues(rows,scene,batch_size=batch_size,
        typography=typography,chinese_punctuation=chinese_punctuation,story_ink=story_ink)
    if issues:
        identity=next(iter(issues))
        raise ValueError(f'{identity}: {"; ".join(issues[identity])}')
    return len(rows)


def fit_sp_map_dialogue(rows):
    """Preserve authored breaks in a tactical portrait box, adding breaks as needed."""
    rows = list(rows)
    typography, punctuation = typography_options()
    options = dict(typography=typography, chinesePunctuation=punctuation, packing='balanced_width')
    result = []
    for start in range(0, len(rows), 128):
        group = rows[start:start+128]
        requests = [dict(scene='sp_story_map', text=text, options=options) for _, text in group]
        for (identity, _), response in zip(group, layout_batch(requests), strict=True):
            if not response['ok']:
                error = response['error']
                raise ValueError(f"{identity}: {error['message']} ({error.get('details', {})})")
            result.append(response['result']['compiledText'])
    return result

PROSE_HANGING_PX = 12
PROSE_HANGING_PUNCTUATION = frozenset('，。、；：？！')


def prose_row_width(row, hanging_px):
    """Count the full body and discount only eligible final punctuation."""
    glyphs = row['glyphs']
    occupied = row['occupiedPx']
    if not hanging_px or not glyphs or glyphs[-1]['text'] not in PROSE_HANGING_PUNCTUATION:
        return occupied
    body_edge = max((glyph['x'] + glyph['width'] for glyph in glyphs[:-1]
                     if glyph['text'] not in (' ', '　')), default=0)
    body_advance = row['advancePx'] - glyphs[-1]['advance']
    return max(body_edge, body_advance, occupied - hanging_px)


def prose_widths(rows, scene, *, hanging_px=0):
    """Measure and validate stored prose with its native scene and row budget."""
    typography, punctuation = typography_options()
    rows = list(rows)
    widths_by_id = {}
    for start in range(0, len(rows), 256):
        group = rows[start:start + 256]
        options = [dict(resourceId=identity, typography=typography, chinesePunctuation=punctuation)
                   for identity, _, _ in group]
        limits = layout_batch([dict(scene=scene, text='中', options=opts) for opts in options])
        measurements = layout_batch([
            dict(action='measure', scene=scene, text=text, options=opts)
            for (_, text, _), opts in zip(group, options, strict=True)
        ])
        for (identity, _, max_rows), limit, response in zip(group, limits, measurements, strict=True):
            if not limit['ok'] or not response['ok']:
                raise ValueError(f'{identity}: unsupported JS prose contract')
            width = limit['result']['widthPx']
            widths = tuple(prose_row_width(row, hanging_px) for row in response['result']['rows'])
            if max(widths, default=0) > width or (max_rows is not None and len(widths) > max_rows):
                raise ValueError(f'{identity}: shared JS prose geometry exceeds {width}px / {max_rows} rows')
            widths_by_id[identity] = widths
    return widths_by_id


def verify_prose(rows, scene, *, hanging_px=0):
    return len(prose_widths(rows, scene, hanging_px=hanging_px))


def fit_story(text,*,profile,protected_terms=(),stage_keyword_links=False,**kwargs):
    from .chinese_layout import dialogue_layout_issues,ReflowResult,dialogue_line_widths,fit_chinese_dialogue_layout
    if candidate_enabled():
        structured=text.startswith((' ','　')) or bool(re.search(r'”\n[　 ]*“',text))
        r=request_layout(text,'story',action='measure' if structured else 'layout',options=dict(typography='proportional',chinesePunctuation='compact',keywordLinks=stage_keyword_links,maxLines=profile.maximum_lines))
        final=r.get('compiledText') if not structured else '\n'.join(row['text'] for row in r['rows'])
        verify_stored([('candidate-dialogue',final,stage_keyword_links)],'story')
        return ReflowResult(text,final,'shared_js_proportional',tuple(math.ceil(row['occupiedPx']/21) for row in r['rows']))
    if not dialogue_layout_issues(text,profile=profile,stage_keyword_links=stage_keyword_links):
        return ReflowResult(text,text,'already_final',dialogue_line_widths(text,default_advance_px=profile.default_advance_px,stage_keyword_links=stage_keyword_links))
    # These are source-structured owners; the ordinary JS paragraph must reject them.
    if text.startswith((' ','　'))or re.search(r'”\n[　 ]*“',text):
        return fit_chinese_dialogue_layout(text,profile=profile,protected_terms=protected_terms,stage_keyword_links=stage_keyword_links,**kwargs)
    return reflow_story(text,profile=profile,protected_terms=protected_terms,stage_keyword_links=stage_keyword_links)

def fit_candidate_stories(texts,*,profile,scenes=None,story_ink=True):
    """Batch candidate dialogue; authored rows that fit stay, structured owners always keep theirs."""
    if not candidate_enabled():raise ValueError('Candidate dialogue policy is not enabled')
    texts=list(texts);result=[];scenes=list(scenes) if scenes is not None else ['story']*len(texts)
    if len(scenes) != len(texts):raise ValueError('Dialogue texts and scenes must have equal lengths')
    for start in range(0,len(texts),128):
        group=texts[start:start+128];requests=[]
        owners=scenes[start:start+128];fitting=set()
        for scene in sorted(set(owners)):
            indexed=[(str(i),text,False) for i,text in enumerate(group) if owners[i]==scene]
            overflowing=stored_geometry_issues(indexed,scene,story_ink=story_ink)
            fitting.update(int(i) for i,_,_ in indexed if i not in overflowing)
        for i,(text,scene) in enumerate(zip(group,scenes[start:start+128])):
            structured=i in fitting or text.startswith((' ','　')) or bool(re.search(r'”\n[　 ]*“',text))
            requests.append(dict(text=text,scene=scene,action='measure' if structured else 'layout',options=dict(**({'packing':'balanced_width'} if scene=='story_map' and not structured else {}),typography='proportional',chinesePunctuation='compact',storyInk=story_ink,maxLines=profile.maximum_lines)))
        for request,response in zip(requests,layout_batch(requests)):
            if not response['ok']:raise JsLayoutError(response['error'])
            r=response['result'];result.append(r['compiledText'] if request['action']=='layout' else '\n'.join(row['text'] for row in r['rows']))
    for scene in sorted(set(scenes)):
        verify_stored([(str(i),text,False)for i,(text,own) in enumerate(zip(result,scenes)) if own==scene],scene,story_ink=story_ink)
    return result

def check_runtime(root:Path=ROOT):
    """All edition entry points require the shared engine before build I/O."""
    import json,os,shutil,subprocess
    node=os.environ.get('SRWZ_NODE')or shutil.which('node')
    if not node:raise RuntimeError('Node.js required for production shared JS layout')
    scenes=('story','battle','main_flow','sp_flow','main_scroll','sp_scroll','main_scroll_strip','library_character','library_robot','library_glossary')
    requests=[dict(scene=scene,text='目标<z>MS-013</z>已锁定。',options=dict(preserveLineCount=False))for scene in scenes]
    raw=subprocess.run([node,str(root/'shared/text-layout/cli.mjs')],input=json.dumps(requests,ensure_ascii=False)+'\n',text=True,capture_output=True,check=True,timeout=30)
    responses=json.loads(raw.stdout)
    if len(responses)!=len(scenes)or any(not r['ok']or not r['result']['valid']for r in responses):raise RuntimeError('Shared JS production scene self-check failed')
    return dict(scenes=len(scenes),engine_version=responses[0]['result']['version'],inputs=runtime_inputs(root))
