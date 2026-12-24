/* Pure query builder: no eval, no remote code or user-supplied SQL fragments. */
'use strict';
(function(root){
  const ident = name => '"'+name.replaceAll('"','""')+'"';
  const literal = value => "'"+value.replaceAll("'","''")+"'";
  function buildSummary(dataset, options) {
    if(!dataset || typeof dataset.name!=='string' || !Array.isArray(dataset.columns)) throw Error('Select a dataset.');
    const col = new Map(dataset.columns.map(c=>[c.name,c.type]));
    const {group,metric,measure,filterColumn,filterMode,filterValue,order,limit} = options;
    if(!col.has(group)) throw Error('Select a grouping column.');
    if(!['count','sum','avg','min','max'].includes(metric)) throw Error('Invalid calculation.');
    if(metric!=='count' && !['INTEGER','REAL'].includes(col.get(measure))) throw Error('Select a numeric column. Import with numeric inference if needed.');
    if(!['highest','lowest','group'].includes(order)) throw Error('Invalid order.');
    if(!Number.isInteger(limit)||limit<1||limit>100) throw Error('Limit must be 1–100.');
    let where='';
    if(filterColumn!==null){
      if(!col.has(filterColumn)||!['equals','contains','missing','present'].includes(filterMode)) throw Error('Invalid filter.');
      const f=ident(filterColumn);
      if(filterMode==='missing') where=' WHERE '+f+' IS NULL';
      else if(filterMode==='present') where=' WHERE '+f+' IS NOT NULL';
      else {
        if(typeof filterValue!=='string'||filterValue.length>256||filterValue.includes('\0')) throw Error('Filter text must be at most 256 characters and contain no NUL.');
        where=' WHERE '+(filterMode==='equals'?'CAST('+f+' AS TEXT) = '+literal(filterValue):'instr(CAST('+f+' AS TEXT), '+literal(filterValue)+') > 0');
      }
    }
    const groupExpr=ident(group);
    const value=metric==='count'?'count(*)':metric+'('+ident(measure)+')';
    // Positional ordering avoids ambiguity if input names equal output aliases.
    const ordering=order==='group'?'1 ASC': '2 '+(order==='highest'?'DESC':'ASC')+', 1 ASC';
    return 'SELECT '+groupExpr+' AS "group", '+value+' AS "value"\nFROM '+ident(dataset.name)+where+'\nGROUP BY '+groupExpr+'\nORDER BY '+ordering+'\nLIMIT '+limit+';';
  }
  function chartRows(columns,rows){
    if(columns.length!==2||!rows.length||rows.length>100) return null;
    if(!rows.every(r=>Array.isArray(r)&&r.length===2&&(r[1]===null||(typeof r[1]==='number'&&Number.isFinite(r[1]))))) return null;
    const numeric=rows.filter(r=>r[1]!==null);
    if(!numeric.length)return null;
    const lo=Math.min(0,...numeric.map(r=>r[1])),hi=Math.max(0,...numeric.map(r=>r[1]));
    const divisor=Math.max(1,Math.abs(lo),Math.abs(hi));
    const a=lo/divisor,b=hi/divisor,span=(b-a)||1;
    const zero=(0-a)/span;
    return {zero,rows:rows.map(r=>({label:r[0]===null?'NULL':typeof r[0]==='object'?JSON.stringify(r[0]):String(r[0]),value:r[1],position:r[1]===null?null:(r[1]/divisor-a)/span}))};
  }
  // Sort and search the returned preview only. Never change the SQL or exported rows.
  function previewRows(rows,query='',column=-1,direction='asc'){
    const cell=v=>v===null?'NULL':typeof v==='object'?JSON.stringify(v):String(v);
    const q=query.trim().toLocaleLowerCase();
    const filtered=rows.filter(r=>!q||r.some(v=>cell(v).toLocaleLowerCase().includes(q)));
    if(column<0)return filtered;
    return filtered.map((r,i)=>({r,i})).sort((a,b)=>{
      const x=a.r[column],y=b.r[column];
      if(x===null||y===null)return x===y?a.i-b.i:x===null?1:-1;
      const order=typeof x==='number'&&typeof y==='number'?(x>y?1:x<y?-1:0):cell(x).localeCompare(cell(y),undefined,{numeric:true,sensitivity:'base'});
      return (direction==='desc'?-order:order)||a.i-b.i;
    }).map(x=>x.r);
  }
  function buildJoin(left,right,options){
    if(!left||!right||typeof left.name!=='string'||typeof right.name!=='string'||left.name.toLowerCase()===right.name.toLowerCase()||!Array.isArray(left.columns)||!Array.isArray(right.columns))throw Error('Select two different datasets.');
    const l=new Map(left.columns.map(c=>[c.name,c.type])),r=new Map(right.columns.map(c=>[c.name,c.type]));
    const {leftKey,rightKey,leftValue,rightValue,kind,limit}=options;
    if(!l.has(leftKey)||!r.has(rightKey)||!l.has(leftValue)||!r.has(rightValue))throw Error('Select existing join and output columns.');
    if(l.get(leftKey)!==r.get(rightKey))throw Error('Join keys must have matching declared types.');
    if(!['left','inner'].includes(kind)||!Number.isSafeInteger(limit)||limit<1||limit>100)throw Error('Invalid join type or row limit.');
    return 'SELECT l.'+ident(leftKey)+' AS "left_key", l.'+ident(leftValue)+' AS "left_value", r.'+ident(rightKey)+' AS "right_key", r.'+ident(rightValue)+' AS "right_value"\nFROM '+ident(left.name)+' AS l '+kind.toUpperCase()+' JOIN '+ident(right.name)+' AS r ON l.'+ident(leftKey)+' = r.'+ident(rightKey)+'\nORDER BY 1, 2, 3, 4\nLIMIT '+limit+';';
  }
  const api={buildSummary,chartRows,previewRows,buildJoin};
  if(typeof module==='object'&&module.exports)module.exports=api;
  else root.FieldworkExplore=api;
})(typeof globalThis==='object'?globalThis:this);
