'use strict';
const $ = id => document.getElementById(id);
const token = document.querySelector('meta[name=session-token]').content;
let active = null, browseTarget = null, browsePath = '', browseParents = [], lastRecipe = null;
function defaultCamera(){return {yaw:-60,pitch:25,zoom:1,line_width:1.5,show_slices:true,show_brain:true,show_masks:true,brain_opacity:.2,slice_opacity:.35,mask_opacities:{}};}
let camera = defaultCamera();
let generation = 0;
let displayedResult = null;
let atlasChoices = new Map();
let previewSettings = {sample_size:2000,seed:0};
async function api(path, data) {
  const r = await fetch(path, data === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json','X-Session-Token':token},body:JSON.stringify(data)});
  const value = await r.json(); if (!r.ok) throw Error(typeof value.detail === 'string' ? value.detail : JSON.stringify(value)); return value;
}
function message(s) {$('jobStatus').textContent=s;}
function report(e) {message('Could not complete: '+e.message);}
function stale() {generation++;displayedResult=null;$('previewState').textContent='Settings changed · Preview again';$('inputSummary').textContent=$('tractogram').value.split('/').pop()||'';}
function syncViewControls(){
  $('showSlices').checked=camera.show_slices;
  $('showBrain').checked=camera.show_brain;$('showMasks').checked=camera.show_masks;
  $('brainOpacity').value=camera.brain_opacity;$('sliceOpacity').value=camera.slice_opacity;
  $('lineWidth').value=camera.line_width;
  syncMaskLayers();
}
function syncMaskLayers(override=null){
  const names=new Map();
  if(override){for(const [name,spec] of Object.entries(override))names.set(name,spec.derived_from?.label? .55:.05);}
  else{
    for(const node of document.querySelectorAll('.region')){const name=node.querySelector('.region-name').value.trim();if(name)names.set(name,.05);}
    for(const id of ['pairA','pairB']){const choice=atlasChoices.get($(id).value);if(choice)names.set(choice.region+' / label '+choice.label,.55);}
  }
  $('maskLayers').replaceChildren();camera.mask_opacities??={};
  for(const [name,initial] of names){
    const row=document.createElement('div');row.className='mask-layer';
    const label=document.createElement('label');label.textContent=name;
    const slider=document.createElement('input');slider.type='range';slider.min=0;slider.max=1;slider.step=.05;
    slider.setAttribute('aria-label','Opacity '+name);slider.value=camera.mask_opacities[name]??initial;
    const output=document.createElement('span');output.className='opacity-value';output.textContent=Math.round(Number(slider.value)*100)+'%';
    slider.oninput=()=>{output.textContent=Math.round(Number(slider.value)*100)+'%';};
    slider.onchange=()=>{camera.mask_opacities[name]=Number(slider.value);updateCamera();};
    row.append(label,slider,output);$('maskLayers').append(row);
  }
}
function options() {
  atlasChoices = new Map();
  const rows = [...document.querySelectorAll('.region')];
  $('noRegions')?.remove();
  if(!rows.length){const empty=document.createElement('p');empty.id='noRegions';empty.className='hint';empty.textContent='No regions added.';$('regions').append(empty);}
  for(const node of rows){
    node.querySelector('.region-title').textContent=node.querySelector('.region-name').value.trim()||'Unnamed region';
    const type=node.querySelector('.region-type').selectedOptions[0].textContent;
    const rule=node.querySelector('.region-rule').value;
    node.querySelector('.region-description').textContent=type+(rule==='include'?' · Must pass through':rule==='exclude'?' · Must avoid':'');
  }
  let named = false;
  for (const id of ['pairA','pairB']) {
    const old=$(id).value; $(id).replaceChildren(new Option('None',''));
    for(const node of rows){
      const name=node.querySelector('.region-name').value.trim();if(!name) continue;
      const type=node.querySelector('.region-type').value;
      if(type!=='labels'){$(id).add(new Option(name,name));continue;}
      const group=document.createElement('optgroup');group.label=name;
      group.append(new Option(name+' — all configured labels',name));
      const labelNames=JSON.parse(node.dataset.labelNames||'{}');
      const labels=[...new Set(node.querySelector('.region-values').value.split(',').map(x=>Number(x.trim())).filter(x=>Number.isInteger(x)&&x>0))];
      for(const label of labels){
        const key=JSON.stringify([name,label]);
        atlasChoices.set(key,{region:name,label});
        const prefix=/^left\b/i.test(name)?'Left':/^right\b/i.test(name)?'Right':name;
        const text=prefix+' · '+(labelNames[label]?labelNames[label]+' (ID '+label+')':'label '+label);
        if(labelNames[label]) named=true;
        group.append(new Option(text,key));
      }
      $(id).append(group);
    }
    $(id).value=old;
  }
  $('atlasNameNotice').hidden=!named;syncMaskLayers();
}
function addRegion(name='', spec={}, rule='none') {
  const node=$('regionTemplate').content.firstElementChild.cloneNode(true);
  node.dataset.labelNames=JSON.stringify(spec.label_names||{});
  node.dataset.labelNamesSource=spec.label_names_source||'';
  node.querySelector('.region-name').value=name;
  node.querySelector('.region-path').value=spec.path||'';
  node.querySelector('.region-type').value=spec.labels?'labels':spec.threshold!==undefined?'threshold':'binary';
  node.querySelector('.region-values').value=spec.labels?spec.labels.join(','):spec.threshold??'';
  node.querySelector('.region-rule').value=rule;
  node.open=!spec.path;
  node.querySelector('.region-browse').onclick=()=>openBrowser(node.querySelector('.region-path'));
  node.querySelector('.remove-region').onclick=()=>{node.remove();options();stale();};
  node.querySelector('.region-name').onchange=options;
  node.addEventListener('change',options);
  node.addEventListener('input',stale); $('regions').append(node); options();
}
function recipe() {
  const regions={}, selection={mode:$('mode').value,include:[],exclude:[]};
  for (const node of document.querySelectorAll('.region')) {
    const name=node.querySelector('.region-name').value.trim();
    if (!name || regions[name]) throw Error('Give every region a unique name.');
    const spec={path:node.querySelector('.region-path').value};
    const type=node.querySelector('.region-type').value, raw=node.querySelector('.region-values').value;
    if(type==='labels'){spec.labels=raw.split(',').map(s=>Number(s.trim()));const names=JSON.parse(node.dataset.labelNames||'{}');if(Object.keys(names).length){spec.label_names=names;spec.label_names_source=node.dataset.labelNamesSource;}}
    if(type==='threshold') {if(raw==='') throw Error('Enter a probability threshold.');spec.threshold=Number(raw);}
    regions[name]=spec;
    const rule=node.querySelector('.region-rule').value; if(rule!=='none') selection[rule].push(name);
  }
  if ($('pairA').value || $('pairB').value) {
    if (!$('pairA').value || !$('pairB').value) throw Error('Choose both pair regions.');
    selection.pair=[$('pairA').value,$('pairB').value].map(key=>{
      const choice=atlasChoices.get(key);if(!choice) return key;
      const name=choice.region+' / label '+choice.label;
      if(regions[name]) throw Error('Region name conflicts with a generated atlas selection: '+name);
      regions[name]={...regions[choice.region],labels:[choice.label],derived_from:choice};
      return name;
    });
  }
  for(const key of ['min_length','max_length','min_tortuosity','max_tortuosity']) if($(key).value!=='') selection[key]=Number($(key).value);
  return {version:1,name:$('name').value,tractogram:$('tractogram').value,reference:$('reference').value,space:$('space').value,
    alignment_confirmed:$('aligned').checked,brain_mask:$('brainMask').value||undefined,regions,selection,density:$('density').checked,preview:{...previewSettings,camera}};
}
function populate(r) {
  for(const key of ['name','tractogram','reference','space']) $(key).value=r[key]||'';
  $('brainMask').value=r.brain_mask||'';
  $('inputSettings').open=!(r.tractogram && r.reference && r.alignment_confirmed);
  $('inputSummary').textContent=r.tractogram?r.tractogram.split('/').pop():'';
  camera={...defaultCamera(),...(r.preview?.camera||{})};
  $('aligned').checked=r.alignment_confirmed===true; $('density').checked=!!r.density;
  previewSettings=r.preview||{sample_size:2000,seed:0}; $('regions').replaceChildren();
  const s=r.selection||{};
  for(const [n,v] of Object.entries(r.regions||{})) if(!v.derived_from) addRegion(n,v,(s.include||[]).includes(n)?'include':(s.exclude||[]).includes(n)?'exclude':'none');
  options();
  ['pairA','pairB'].forEach((id,i)=>{const name=s.pair?.[i]||'';const derived=r.regions?.[name]?.derived_from;$(id).value=derived?JSON.stringify([derived.region,derived.label]):name;});
  $('mode').value=s.mode||'endpoints';
  for(const key of ['min_length','max_length','min_tortuosity','max_tortuosity']) $(key).value=s[key]??'';
  $('filterSettings').open=['min_length','max_length','min_tortuosity','max_tortuosity'].some(key=>s[key]!==undefined);
  syncViewControls();stale();message('Recipe loaded. Validate the inputs before running.');
}
async function openBrowser(target) {browseTarget=target;browseParents=[];await listFiles('');$('browser').showModal();}
async function listFiles(path) {
  const data=await api('/api/browse?path='+encodeURIComponent(path));browsePath=data.path;$('browserPath').textContent=path||'Configured data roots';$('files').replaceChildren();
  for(const entry of data.entries) {
    const b=document.createElement('button');b.textContent=(entry.directory?'▸ ':'')+entry.name;
    b.onclick=async()=>{try{if(entry.directory){browseParents.push(browsePath);await listFiles(entry.path);}else{if(browseTarget==='recipe'){populate(await api('/api/recipe?path='+encodeURIComponent(entry.path)));}else{browseTarget.value=entry.path;stale();}$('browser').close();}}catch(e){report(e);}};
    $('files').append(b);
  }
}
function artifact(id,name) {return `/api/artifacts/${id}/${name}`;}
function busy(value) {for(const id of ['validate','preview','run','compare']) $(id).disabled=value;document.querySelectorAll('.camera-controls button,.camera-controls input,.slice-controls input,.layer-controls input').forEach(n=>n.disabled=value);$('cancel').hidden=!value;}
async function start(kind,payload,resultContext=null) {
  if(active) throw Error('A job is already running.');
  const job=await api('/api/jobs/'+kind,payload);active={id:job.id,kind,generation,resultContext};busy(true);message('Starting '+kind+'…');await refresh();
}
async function preview(useDisplayed=false) {
  if(useDisplayed && displayedResult && displayedResult.generation===generation){
    await start('preview',{recipe:displayedResult.recipe,camera},displayedResult.context);return;
  }
  displayedResult=null;lastRecipe=recipe();await start('preview',{recipe:lastRecipe,camera});
}
async function showRun(id, summary=null) {
  if(active) throw Error('Wait for the active job before viewing another result.');
  const result=summary||await api(artifact(id,'summary.json'));
  const count=result.counts.retained||0, total=result.counts.examined||0;
  $('resultDetail').replaceChildren(table([['Examined',total],['Retained',count],['Rejected',result.counts.rejected||0],['Invalid',result.counts.invalid||0]]));
  if(!count){
    displayedResult=null;$('previewImage').hidden=true;$('previewImage').removeAttribute('src');$('empty').hidden=false;
    $('empty').querySelector('h3').textContent='No matching streamlines';
    $('empty').querySelector('p').textContent=`0 of ${total} routes in the loaded tractogram match these rules. This result applies only to that input, which may be a small subset of the full dataset.`;
    $('previewState').textContent='Run complete · 0 matches';$('sampleInfo').textContent=`0 retained / ${total} examined · Saved run ${id.slice(0,8)}`;
    message(`Run complete: 0 matching streamlines out of ${total}. The previous preview has been cleared.`);
    return;
  }
  const resultRecipe=await api('/api/runs/'+id+'/preview-recipe');
  if(!resultRecipe.brain_mask && $('reference').value===resultRecipe.reference && $('space').value===resultRecipe.space && $('brainMask').value) resultRecipe.brain_mask=$('brainMask').value;
  const context={id,retained:count,examined:total};
  $('previewImage').hidden=true;$('previewImage').removeAttribute('src');$('empty').hidden=false;
  $('empty').querySelector('h3').textContent='Preparing selected result';
  $('empty').querySelector('p').textContent=`${count} matching streamlines selected from ${total} input routes.`;
  $('previewState').textContent='Loading saved result';
  displayedResult={recipe:resultRecipe,context,generation};syncMaskLayers(resultRecipe.regions);
  message(`Run complete: ${count} retained / ${total} examined. Preparing the selected-result preview…`);
  await start('preview',{recipe:resultRecipe,camera},context);
}
async function poll() {
  if(!active) return;
  try {
    const s=await api('/api/jobs/'+active.id);
    message(s.status==='running'?`${s.progress?.stage||'Starting'} · ${s.progress?.examined??0} examined${s.progress?.rss_bytes?' · '+Math.round(s.progress.rss_bytes/1048576)+' MB Python RSS':''}`:s.status+(s.error?': '+s.error:''));
    if(s.status!=='running') {
      const done=active;active=null;busy(false);
      if(s.status==='complete') {
        const result=await api(artifact(done.id,'result.json'));
        if(done.kind==='preview') {
          $('previewImage').src=artifact(done.id,'preview.png');$('previewImage').hidden=false;$('empty').hidden=true;
          const ctx=done.resultContext;
          $('previewState').textContent=done.generation===generation?(ctx?'Selected result · '+ctx.id.slice(0,8):'Sample preview'):'Settings changed · Preview again';
          $('sampleInfo').textContent=ctx?`${result.retained_sampled} displayed / ${ctx.retained} selected from ${ctx.examined} input routes · Saved result ${ctx.id.slice(0,8)}`:`${result.retained_sampled} retained / ${result.sampled} sampled · ${result.display_points} displayed points · Not full-run counts`;
          if(ctx) message(`Run complete: ${ctx.retained} retained / ${ctx.examined} examined. Showing the selected result.`);
          $('surfaceInfo').textContent=result.surface_notice||'';
          result.shape.forEach((n,i)=>{const input=$(['sliceX','sliceY','sliceZ'][i]);input.max=n-1;if(result.slices) input.value=result.slices[i];});
        } else if(done.kind==='compare') showComparison(result);
        else if(done.kind==='validate') message('Inputs validated. '+result.notice);
        else if(done.kind==='select') await showRun(done.id,result);
      }
      await refresh();
    }
  } catch(e){report(e);active=null;busy(false);}
}
function table(rows) {
  const t=document.createElement('table');for(const row of rows){const tr=document.createElement('tr');for(const v of row){const td=document.createElement('td');td.textContent=v??'Not defined';tr.append(td);}t.append(tr);}return t;
}
function showComparison(r) {
  $('resultDetail').replaceChildren();const h=document.createElement('h3');h.textContent=r.same_source?'Same-source comparison':'Different-source spatial comparison';$('resultDetail').append(h);
  const rows=[['Measure','Experiment A','Experiment B'],['Retained',r.a.counts.retained||0,r.b.counts.retained||0],['Mean length · mm',r.a.length_mm.mean,r.b.length_mm.mean],['Mean tortuosity',r.a.tortuosity.mean,r.b.tortuosity.mean],['Spatial occupancy Dice',r.occupancy_dice,'']];
  if(r.same_source) rows.push(['Shared streamlines',r.shared,''],['Unique streamlines',r.unique_a,r.unique_b],['Streamline Jaccard',r.jaccard,'']);
  $('resultDetail').append(table(rows));
}
async function refresh() {
  const runs=await api('/api/runs');$('runs').replaceChildren();const previous=[$('compareA').value,$('compareB').value];$('compareA').replaceChildren();$('compareB').replaceChildren();
  const running = runs.find(r=>r.status==='running');
  if(running && !active){active={id:running.id,kind:running.kind,generation:-1};busy(true);}
  for(const run of runs) {
    if(!['select','compare'].includes(run.kind)) continue;
    const card=document.createElement('article');card.className='run-entry';card.dataset.runId=run.id;
    const header=document.createElement('div');header.className='run-header';
    const title=document.createElement('h3');title.textContent=run.name;
    const status=document.createElement('span');status.className='run-state';status.textContent=run.status;header.append(title,status);card.append(header);
    if(run.error){const error=document.createElement('p');error.textContent=run.error;card.append(error);}
    const links=document.createElement('div');links.className='links';
    const files=document.createElement('details');files.className='run-files';
    const filesHeading=document.createElement('summary');filesHeading.textContent='Files and run ID';files.append(filesHeading);
    const runId=document.createElement('p');runId.className='run-id';runId.textContent=run.id;files.append(runId);
    const fileLinks=document.createElement('div');fileLinks.className='links';files.append(fileLinks);
    if(run.status==='complete') {
      if(run.kind==='select') {
        for(const id of ['compareA','compareB']) $(id).add(new Option(run.name+' · '+run.id.slice(0,8),run.id));
        const summary=await api(artifact(run.id,'summary.json'));
        const count=document.createElement('p');count.className='run-count';count.textContent=`${summary.counts.retained||0} retained / ${summary.counts.examined||0} examined${summary.counts.retained?'':' · No matches'}`;card.append(count);
        const viewResult=document.createElement('button');viewResult.textContent='View result';viewResult.onclick=()=>showRun(run.id).catch(report);links.append(viewResult);
        const reuse=document.createElement('button');reuse.textContent='Reuse recipe';reuse.onclick=async()=>{try{populate(await api(artifact(run.id,'recipe.json')));}catch(e){report(e);}};links.append(reuse);
        const details=document.createElement('button');details.textContent='Summary';details.onclick=async()=>{try{const v=await api(artifact(run.id,'summary.json'));$('resultDetail').replaceChildren(table([['Examined',v.counts.examined],['Retained',v.counts.retained||0],['Retained %',v.retained_percentage],['Mean length · mm',v.length_mm.mean],['Mean tortuosity',v.tortuosity.mean]]));const pre=document.createElement('pre');pre.textContent=JSON.stringify({length_mm:v.length_mm,tortuosity:v.tortuosity},null,2);$('resultDetail').append(pre);}catch(e){report(e);}};links.append(details);
        const reveal=document.createElement('button');reveal.textContent='Show in Finder';reveal.onclick=()=>api('/api/reveal/'+run.id,{}).catch(report);fileLinks.append(reveal);
      }
      if(run.kind==='compare'){const view=document.createElement('button');view.textContent='View comparison';view.onclick=async()=>{try{showComparison(await api(artifact(run.id,'result.json')));}catch(e){report(e);}};links.append(view);}
      for(const name of run.artifacts.filter(n=>n!=='preview.png')) {const a=document.createElement('a');a.href=artifact(run.id,name)+'?download=true';a.textContent=name==='selected.trk'?'Download TRK':name;a.download=name;(name==='selected.trk'?links:fileLinks).append(a);}
    }
    card.append(links,files);$('runs').append(card);
  }
  previous.forEach((v,i)=>{if([...$(i?'compareB':'compareA').options].some(o=>o.value===v)) $(i?'compareB':'compareA').value=v;});
}
$('addRegion').onclick=()=>addRegion('Region '+(document.querySelectorAll('.region').length+1));
for(const b of document.querySelectorAll('[data-browse]')) b.onclick=()=>openBrowser($(b.dataset.browse)).catch(report);
$('loadRecipe').onclick=()=>openBrowser('recipe').catch(report);
$('saveRecipe').onclick=async()=>{try{const saved=await api('/api/recipes',recipe());message('Recipe saved: '+saved.path+'. Use Load recipe → inputs → recipes to reopen it.');}catch(e){report(e);}};
$('closeBrowser').onclick=()=>$('browser').close();$('browserUp').onclick=()=>listFiles(browseParents.pop()||'').catch(report);
$('validate').onclick=()=>{try{start('validate',recipe()).catch(report);}catch(e){report(e);}};
$('preview').onclick=()=>preview().catch(report);
$('run').onclick=()=>{try{start('select',recipe()).catch(report);}catch(e){report(e);}};
$('cancel').onclick=()=>{if(active) api('/api/jobs/'+active.id+'/cancel',{}).then(()=>message('Cancellation requested…')).catch(report);};
$('refresh').onclick=()=>refresh().catch(report);
$('compare').onclick=()=>start('compare',{run_a:$('compareA').value,run_b:$('compareB').value}).catch(report);
function updateCamera() {if($('previewImage').hidden) return;preview(true).catch(report);}
for(const b of document.querySelectorAll('[data-preset]')) b.onclick=()=>{const p={axial:[0,85],coronal:[-90,0],sagittal:[0,0]}[b.dataset.preset];[camera.yaw,camera.pitch]=p;updateCamera();};
$('rotateLeft').onclick=()=>{camera.yaw-=20;updateCamera();};$('rotateRight').onclick=()=>{camera.yaw+=20;updateCamera();};
$('zoomIn').onclick=()=>{camera.zoom=Math.min(3,camera.zoom*1.2);updateCamera();};$('zoomOut').onclick=()=>{camera.zoom=Math.max(.5,camera.zoom/1.2);updateCamera();};
$('resetCamera').onclick=()=>{camera=defaultCamera();syncViewControls();if(displayedResult)syncMaskLayers(displayedResult.recipe.regions);updateCamera();};
$('view3D').onclick=()=>{camera.yaw=-60;camera.pitch=25;camera.show_brain=true;$('showBrain').checked=true;updateCamera();};
$('lineWidth').onchange=()=>{camera.line_width=Number($('lineWidth').value);updateCamera();};$('showSlices').onchange=()=>{camera.show_slices=$('showSlices').checked;updateCamera();};
$('showBrain').onchange=()=>{camera.show_brain=$('showBrain').checked;updateCamera();};
$('showMasks').onchange=()=>{camera.show_masks=$('showMasks').checked;updateCamera();};
$('brainOpacity').onchange=()=>{camera.brain_opacity=Number($('brainOpacity').value);updateCamera();};
$('sliceOpacity').onchange=()=>{camera.slice_opacity=Number($('sliceOpacity').value);updateCamera();};
for(const id of ['pairA','pairB'])$(id).addEventListener('change',()=>syncMaskLayers());
['sliceX','sliceY','sliceZ'].forEach((id,i)=>$(id).onchange=()=>{camera['slice_'+'xyz'[i]]=Number($(id).value);updateCamera();});
$('regions').addEventListener('change',stale);document.querySelector('.builder').addEventListener('input',stale);
setInterval(poll,1000);refresh().catch(report);
