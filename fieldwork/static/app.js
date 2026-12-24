'use strict';
const $=id=>document.getElementById(id);
let key='',busy=false, datasets=[],lastResult=null;
function status(text,error=false){$('status').textContent=text;$('status').classList.toggle('error',error)}
async function request(path,data,raw=false){
 const options=data===undefined?{}:{method:'POST',headers:{'X-Fieldwork-Key':key,'Content-Type':raw?'application/octet-stream':'application/json'},body:raw?data:JSON.stringify(data)};
 const r=await fetch(path,options);
 if(!r.ok){let j=await r.json();throw Error(j.error||'Request failed')}
 return r;
}
async function json(path,data,raw=false){return (await request(path,data,raw)).json()}
function node(tag,text,cls){let n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
function button(text,action){const b=node('button',text);b.type='button';b.addEventListener('click',action);return b}
function quote(n){return '"'+n.replaceAll('"','""')+'"'}
function renderTable(id,columns,rows){
 const table=$(id);table.replaceChildren();const head=node('thead'),tr=node('tr');
 for(const name of columns){const th=node('th',name);th.scope='col';tr.append(th)}head.append(tr);table.append(head);
 const body=node('tbody');for(const row of rows){const line=node('tr');for(const value of row){const text=value===null?'NULL':typeof value==='object'?JSON.stringify(value):String(value);const td=node('td',text,value===null?'null':'');td.title=text;line.append(td)}body.append(line)}table.append(body);
}
async function refresh(){
 const data=await json('/api/state');key=data.key;datasets=data.datasets;refreshExplore();$('datasets').replaceChildren();$('queries').replaceChildren();
 if(!data.datasets.length)$('datasets').append(node('p','No datasets yet.','muted'));
 for(const d of data.datasets){
  const item=node('div',undefined,'dataset'),info=node('div');info.append(node('strong',d.name),node('span',d.rows.toLocaleString()+' rows · '+d.columns.length+' fields','muted'));
  const actions=node('div',undefined,'dsactions');
  actions.append(button('View',()=>{$('sql-panel').open=true;$('sql').value='SELECT * FROM '+quote(d.name)+' LIMIT 250;';run()}),button('Profile',()=>task(async()=>{const p=await json('/api/profile',{name:d.name});$('profile-title').textContent=d.name+' / column profile';renderTable('profile-table',['Column','Type','Missing','Distinct','Minimum','Maximum','Mean'],p.columns.map(c=>[c.name,c.type,c.missing,c.distinct,c.min,c.max,c.mean]));$('profile').hidden=false;status('Profile completed.')})));
  item.append(info,actions);$('datasets').append(item);
 }
 for(const q of data.queries)$('queries').append(button(q.name,()=>{$('sql-panel').open=true;$('sql').value=q.sql;$('query-name').value=q.name;run()}));
 for(const b of $('queries').querySelectorAll('button'))b.className='query-link';
}
async function task(fn){
 if(busy||!key)return;busy=true;document.querySelectorAll('button').forEach(b=>b.disabled=true);
 status('Working…');try{await fn()}catch(e){status(e.message,true)}finally{busy=false;document.querySelectorAll('button').forEach(b=>b.disabled=false);syncExplore()}
}
async function renderQuery(){
 const r=await json('/api/query',{sql:$('sql').value,limit:250});lastResult=r;fillOptions('preview-sort',[['-1','Query order'],...r.columns.map((c,i)=>[String(i),c])],'-1');$('preview-search').value='';$('preview-direction').value='asc';$('result-tools').hidden=false;renderPreview();renderChart(r);
 $('row-count').textContent=r.rows.length.toLocaleString()+' rows'+(r.truncated?' · preview limited':'');
 $('lineage').textContent=r.datasets.length?'Source tables: '+r.datasets.map(d=>d.name+' · '+d.sha256.slice(0,12)).join(' | '):'No source tables.';
 status('Query completed.');
}
function renderPreview(){
 if(!lastResult)return;
 const rows=FieldworkExplore.previewRows(lastResult.rows,$('preview-search').value,Number($('preview-sort').value),$('preview-direction').value);
 renderTable('result',lastResult.columns,rows);
 $('preview-note').textContent=rows.length+' / '+lastResult.rows.length+' preview rows. Search and sorting affect only this table, not the chart or exports.';
}
for(const id of ['preview-search','preview-sort','preview-direction'])$(id).addEventListener(id==='preview-search'?'input':'change',renderPreview);
$('preview-reset').onclick=()=>{$('preview-search').value='';$('preview-sort').value='-1';$('preview-direction').value='asc';renderPreview()};
async function run(){await task(renderQuery)}
$('run').addEventListener('click',run);$('sql').addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();run()}});
$('file').addEventListener('change',()=>{if(!$('table-name').value&&$('file').files[0]){let n=$('file').files[0].name.replace(/\.csv$/i,'').replace(/[^a-zA-Z0-9_]/g,'_');$('table-name').value=(/^[a-zA-Z]/.test(n)?n:'data_'+n).slice(0,48)}});
$('import').addEventListener('submit',e=>{e.preventDefault();task(async()=>{
 const file=$('file').files[0];if(!file)throw Error('Select a CSV file.');if(file.size>16*1024*1024)throw Error('File exceeds 16 MiB.');
 const name=$('table-name').value;
 await json('/api/import?'+new URLSearchParams({name,infer:$('infer').checked?'1':'0'}),await file.arrayBuffer(),true);
 await refresh();$('sql').value='SELECT * FROM '+quote(name)+' LIMIT 250;';await renderQuery();
})});
$('save').addEventListener('click',()=>task(async()=>{await json('/api/save',{name:$('query-name').value,sql:$('sql').value});await refresh();status('Saved query.')}));
$('demo').addEventListener('click',()=>task(async()=>{let d=await json('/api/demo',{});$('sql-panel').open=true;$('sql').value=d.sql;$('query-name').value='Monthly_energy';await refresh();await renderQuery()}));
$('export').addEventListener('click',()=>task(async()=>{let response=await request('/api/export',{sql:$('sql').value,sources:$('sources').checked});let url=URL.createObjectURL(await response.blob());let a=node('a');a.href=url;a.download='fieldwork-result.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);status('Exported query, results and integrity manifest.')}));
$('csv-export').addEventListener('click',()=>task(async()=>{
 let response=await request('/api/csv',{sql:$('sql').value});
 let url=URL.createObjectURL(await response.blob());let a=node('a');a.href=url;a.download='fieldwork-result.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 status('Downloaded '+response.headers.get('X-Result-Rows')+' rows'+(response.headers.get('X-Result-Truncated')==='1'?' (export limited).':'.'));
}));
$('close-profile').addEventListener('click',()=>$('profile').hidden=true);
initExplore();refresh().then(()=>status('Ready.')).catch(e=>status(e.message,true));

function fillOptions(id,items,previous){
 const select=$(id);select.replaceChildren();for(const [value,label] of items){const opt=node('option',label);opt.value=value;select.append(opt)}
 if(items.some(([v])=>v===previous))select.value=previous;
}
function selectedDataset(){return datasets.find(d=>d.name===$('exp-table').value)}
function updateExplore(){
 const d=selectedDataset(), cols=d?.columns??[], priorGroup=$('exp-group').value, priorMeasure=$('exp-measure').value, priorFilter=$('exp-filter').value;
 fillOptions('exp-group',cols.map(c=>[c.name,c.name]),priorGroup);
 fillOptions('exp-measure',cols.filter(c=>['REAL','INTEGER'].includes(c.type)).map(c=>[c.name,c.name]),priorMeasure);
 fillOptions('exp-filter',[['','No filter'],...cols.map(c=>[c.name,c.name])],priorFilter);
 syncExplore();
}
function joinDataset(id){return datasets.find(d=>d.name===$(id).value)}
function updateJoinColumns(){
 for(const [side,prefix] of [['left','l'],['right','r']]){
  const d=joinDataset('join-'+side),items=(d?.columns??[]).map(c=>[c.name,c.name+' ('+c.type+')']);
  for(const type of ['key','value']){const id='join-'+prefix+type;fillOptions(id,items,$(id).value)}
 }
}
function refreshJoin(){
 const items=datasets.map(d=>[d.name,d.name]);
 const left=$('join-left').value,right=$('join-right').value;
 fillOptions('join-left',items,left);
 fillOptions('join-right',items.filter(([name])=>name!==$('join-left').value),right);
 updateJoinColumns();
}
function refreshExplore(){
 fillOptions('exp-table',datasets.map(d=>[d.name,d.name+' ('+d.rows.toLocaleString()+' rows)']),$('exp-table').value);updateExplore();refreshJoin();
}
function syncExplore(){
 $('exp-measure').disabled=$('exp-metric').value==='count';
 $('exp-rule').disabled=!$('exp-filter').value;
 $('exp-value').disabled=!$('exp-filter').value||['missing','present'].includes($('exp-rule').value);
 $('join-run').disabled=datasets.length<2||busy;
}
function svgNode(tag,attrs,text){
 const n=document.createElementNS('http://www.w3.org/2000/svg',tag);
 for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));
 if(text!==undefined)n.textContent=text;return n;
}
function renderChart(result){
 const d=FieldworkExplore.chartRows(result.columns,result.rows), svg=$('bars');svg.replaceChildren();$('chart').hidden=!d;
 if(!d)return;
 const rows=d.rows.slice(0,30),x=230,w=415,height=rows.length*30+18;
 svg.setAttribute('viewBox','0 0 790 '+height);
 svg.setAttribute('aria-label','Bar chart: '+result.columns[1]+' by '+result.columns[0]);
 $('chart-note').textContent=(rows.length<d.rows.length?'Showing first '+rows.length+' of '+d.rows.length+' returned groups. ':'')+(result.truncated?'Query preview was truncated. ':'')+'Bars share a zero baseline; missing values are not plotted.';
 const baseline=x+w*d.zero;
 svg.append(svgNode('line',{x1:baseline,x2:baseline,y1:0,y2:height,stroke:'#aebabb','stroke-width':1}));
 const fmt=new Intl.NumberFormat(undefined,{maximumSignificantDigits:7});
 for(const [i,r] of rows.entries()){
  const y=8+i*30;
  const label=svgNode('text',{x:0,y:y+15,class:'chart-label'},r.label.length>30?r.label.slice(0,29)+'…':r.label);
  label.append(svgNode('title',{},r.label));svg.append(label);
  if(r.position!==null){const p=x+w*r.position;svg.append(svgNode('rect',{x:Math.min(p,baseline),y:y+2,width:Math.abs(p-baseline),height:16,rx:2,fill:r.value<0?'#a96a49':'#2d777d'}))}
  svg.append(svgNode('text',{x:660,y:y+15,class:'chart-value'},r.value===null?'NULL':fmt.format(r.value)));
 }
}
function initExplore(){
 $('exp-table').addEventListener('change',updateExplore);
 $('join-left').addEventListener('change',()=>{fillOptions('join-right',datasets.filter(d=>d.name!==$('join-left').value).map(d=>[d.name,d.name]),$('join-right').value);updateJoinColumns()});
 $('join-right').addEventListener('change',updateJoinColumns);
 $('join-run').addEventListener('click',()=>task(async()=>{
  $('sql').value=FieldworkExplore.buildJoin(joinDataset('join-left'),joinDataset('join-right'),{leftKey:$('join-lkey').value,rightKey:$('join-rkey').value,leftValue:$('join-lvalue').value,rightValue:$('join-rvalue').value,kind:$('join-kind').value,limit:Number($('join-limit').value)});
  await renderQuery();$('sql-panel').open=false;
 }));
 for(const id of ['exp-metric','exp-filter','exp-rule'])$(id).addEventListener('change',syncExplore);
 $('exp-run').addEventListener('click',()=>task(async()=>{
  const sql=FieldworkExplore.buildSummary(selectedDataset(),{group:$('exp-group').value,metric:$('exp-metric').value,measure:$('exp-measure').value,filterColumn:$('exp-filter').value||null,filterMode:$('exp-rule').value,filterValue:$('exp-value').value,order:$('exp-order').value,limit:Number($('exp-limit').value)});
  $('sql').value=sql;await renderQuery();$('sql-panel').open=false;
 }));
}

$('assistant-propose').addEventListener('click',()=>task(async()=>{
 $('assistant-status').textContent='Preparing a local proposal; no query is being executed.';
 $('assistant-plan').hidden=true;
 try{
  const r=await json('/api/assistant',{question:$('assistant-question').value});
  $('assistant-plan').textContent=JSON.stringify(r.plan,null,2);
  $('assistant-plan').hidden=false;$('sql-panel').open=true;$('sql').value=r.sql;
  $('assistant-status').textContent='Draft ready. Review the generated SQL, then use Run query.';
  status('AI draft only; results have not changed.');
 }catch(e){$('assistant-status').textContent=e.message;throw e;}
}));
$('assistant-question').addEventListener('input',()=>{$('assistant-plan').hidden=true;$('assistant-status').textContent='Question changed. Draft again before using a proposal.';});
