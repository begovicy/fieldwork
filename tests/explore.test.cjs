const test=require('node:test');
const assert=require('node:assert/strict');
const {buildSummary,chartRows}=require('../fieldwork/static/explore.js');
const dataset={name:'readings',columns:[{name:'site',type:'TEXT'},{name:'amount',type:'REAL'},{name:'a"b',type:'TEXT'}]};
const base={group:'site',metric:'sum',measure:'amount',filterColumn:null,order:'highest',limit:20};
test('builds aggregate SQL',()=>assert.equal(buildSummary(dataset,base),'SELECT "site" AS "group", sum("amount") AS "value"\nFROM "readings"\nGROUP BY "site"\nORDER BY 2 DESC, 1 ASC\nLIMIT 20;'));
test('quotes identifiers and data, including injection-like text',()=>{
 const sql=buildSummary(dataset,{...base,group:'a"b',filterColumn:'site',filterMode:'equals',filterValue:"O'Brien'; DROP TABLE readings; --"});
 assert.ok(sql.includes('"a""b"'));assert.ok(sql.includes("'O''Brien''; DROP TABLE readings; --'"));
});
test('rejects unknown fields, nonnumeric aggregate, invalid operations',()=>{
 for(const o of [{group:'abs(amount)'},{measure:'site'},{metric:'sum(x)'},{limit:101},{order:'other'},{filterColumn:'bad'}])assert.throws(()=>buildSummary(dataset,{...base,...o}));
});
test('count does not require numeric field',()=>assert.ok(buildSummary(dataset,{...base,metric:'count',measure:''}).includes('count(*)')));
test('null and substring filters',()=>{
 assert.ok(buildSummary(dataset,{...base,filterColumn:'site',filterMode:'missing'}).includes('"site" IS NULL'));
 assert.ok(buildSummary(dataset,{...base,filterColumn:'site',filterMode:'contains',filterValue:'%_'}).includes("instr(CAST(\"site\" AS TEXT), '%_')"));
});
test('signed and missing chart values',()=>{
 const result=chartRows(['group','value'],[['A',-3],['B',6],['C',null]]);
 assert.equal(result.zero,1/3);assert.equal(result.rows[0].position,0);assert.equal(result.rows[1].position,1);assert.equal(result.rows[2].position,null);
});
test('large values do not overflow chart scale',()=>assert.equal(chartRows(['a','b'],[['X',-1e308],['Y',1e308]]).zero,.5));
test('rejects nonnumeric and excessive chart results',()=>{
 assert.equal(chartRows(['a','b'],[['a','2']]),null);
 assert.equal(chartRows(['a','b'],Array(101).fill(['a',1])),null);
 assert.equal(chartRows(['a','b'],[['a',null]]),null);
});

test('preview search and stable sort never mutate results',()=>{
 const {previewRows}=require('../fieldwork/static/explore.js');
 const rows=[['A',2],['B',10],['a',2],['C',null]];
 assert.deepEqual(previewRows(rows,'a'),[['A',2],['a',2]]);
 assert.deepEqual(previewRows(rows,'',1,'desc'),[['B',10],['A',2],['a',2],['C',null]]);
 assert.deepEqual(rows,[['A',2],['B',10],['a',2],['C',null]]);
});


test('visual join uses fixed aliases, quoted identifiers and a bounded result',()=>{
 const {buildJoin}=require('../fieldwork/static/explore.js');
 const right={name:'s"ites',columns:[{name:'id',type:'TEXT'},{name:'name',type:'TEXT'}]};
 const options={leftKey:'site',rightKey:'id',leftValue:'amount',rightValue:'name',kind:'left',limit:50};
 assert.equal(buildJoin(dataset,right,options),'SELECT l."site" AS "left_key", l."amount" AS "left_value", r."id" AS "right_key", r."name" AS "right_value"\nFROM "readings" AS l LEFT JOIN "s""ites" AS r ON l."site" = r."id"\nORDER BY 1, 2, 3, 4\nLIMIT 50;');
 for(const change of [{kind:'cross'},{limit:101},{leftKey:'amount'},{rightValue:'bad'},{rightKey:'id; DROP TABLE readings'}])assert.throws(()=>buildJoin(dataset,right,{...options,...change}));
 assert.throws(()=>buildJoin(dataset,dataset,options));
 assert.match(buildJoin(dataset,right,{...options,kind:'inner'}),/ INNER JOIN /);
});
