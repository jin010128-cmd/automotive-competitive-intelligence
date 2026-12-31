const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const r=path.join(__dirname,'..'),html=fs.readFileSync(path.join(r,'docs/index.html'),'utf8'),payload=html.match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/)[1],js=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const nodes=new Map();function el(s){if(!nodes.has(s))nodes.set(s,{textContent:'',innerHTML:'',value:'',dataset:{}});return nodes.get(s)}
el('#data').textContent=payload;el('#cutoff').value='2026-12-31';const ctx=vm.createContext({document:{querySelector:el,querySelectorAll:()=>[]}});vm.runInContext(js,ctx);
assert.match(el('#detail').innerHTML,/E08/);
el('#cutoff').value='2025-12-31';vm.runInContext('render()',ctx);assert(!el('#rows').innerHTML.includes('E08'));assert.match(el('#rows').innerHTML,/E06/);
const cases=JSON.parse(fs.readFileSync(path.join(r,'data/eval_cases.json')));for(const x of cases){ctx.sample=x.text;assert.equal(vm.runInContext('classifyDraft(sample)',ctx),x.expected,x.id)}
console.log('PASS: cutoff filter, evidence selection, 20 JS classifier fixtures; DOM shim, not visual browser test.')
