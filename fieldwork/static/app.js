'use strict';
const $=id=>document.getElementById(id);
let key='',busy=false;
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
 const data=await json('/api/state');key=data.key;$('datasets').replaceChildren();$('queries').replaceChildren();
 if(!data.datasets.length)$('datasets').append(node('p','No datasets yet.','muted'));
 for(const d of data.datasets){
  const item=node('div',undefined,'dataset'),info=node('div');info.append(node('strong',d.name),node('span',d.rows.toLocaleString()+' rows · '+d.columns.length+' fields','muted'));
  const actions=node('div',undefined,'dsactions');
  actions.append(button('View',()=>{$('sql').value='SELECT * FROM '+quote(d.name)+' LIMIT 250;';run()}),button('Profile',()=>task(async()=>{const p=await json('/api/profile',{name:d.name});$('profile-title').textContent=d.name+' / column profile';renderTable('profile-table',['Column','Type','Missing','Distinct','Minimum','Maximum','Mean'],p.columns.map(c=>[c.name,c.type,c.missing,c.distinct,c.min,c.max,c.mean]));$('profile').hidden=false;status('Profile completed.')})));
  item.append(info,actions);$('datasets').append(item);
 }
 for(const q of data.queries)$('queries').append(button(q.name,()=>{$('sql').value=q.sql;$('query-name').value=q.name;run()}));
 for(const b of $('queries').querySelectorAll('button'))b.className='query-link';
}
async function task(fn){
 if(busy||!key)return;busy=true;document.querySelectorAll('button').forEach(b=>b.disabled=true);
 status('Working…');try{await fn()}catch(e){status(e.message,true)}finally{busy=false;document.querySelectorAll('button').forEach(b=>b.disabled=false)}
}
async function renderQuery(){
 const r=await json('/api/query',{sql:$('sql').value,limit:250});renderTable('result',r.columns,r.rows);
 $('row-count').textContent=r.rows.length.toLocaleString()+' rows'+(r.truncated?' · preview limited':'');
 $('lineage').textContent=r.datasets.length?'Source tables: '+r.datasets.map(d=>d.name+' · '+d.sha256.slice(0,12)).join(' | '):'No source tables.';
 status('Query completed.');
}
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
$('demo').addEventListener('click',()=>task(async()=>{let d=await json('/api/demo',{});$('sql').value=d.sql;$('query-name').value='Monthly_energy';await refresh();await renderQuery()}));
$('export').addEventListener('click',()=>task(async()=>{let response=await request('/api/export',{sql:$('sql').value,sources:$('sources').checked});let url=URL.createObjectURL(await response.blob());let a=node('a');a.href=url;a.download='fieldwork-result.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);status('Exported query, results and integrity manifest.')}));
$('close-profile').addEventListener('click',()=>$('profile').hidden=true);
refresh().then(()=>status('Ready.')).catch(e=>status(e.message,true));
