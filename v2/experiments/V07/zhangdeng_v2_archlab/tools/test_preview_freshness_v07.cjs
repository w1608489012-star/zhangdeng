// V07 Node execution test of the real transpiled TypeScript model.
// No Tauri runtime or native window; all file data is synthetic.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const assert=require('node:assert/strict');
const ts=require('./resolve_ts.cjs');
const root=path.resolve(__dirname,'..');
const src=fs.readFileSync(path.join(root,'tauri_rust_ts/src/state.ts'),'utf8');
const compiled=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext},reportDiagnostics:true});
if((compiled.diagnostics||[]).some(d=>d.category===ts.DiagnosticCategory.Error)) throw Error('TS compile failed');
const temp=path.join(os.tmpdir(),'zd_v07_'+process.pid+'.mjs');
fs.writeFileSync(temp,compiled.outputText);
(async()=>{
  try{
    const {DemoModel}=await import('file://'+temp);
    const original=JSON.parse(fs.readFileSync(path.join(root,'common/fixture.json'),'utf8'));
    const setup=()=>{
      const data=JSON.parse(JSON.stringify(original));
      const model=new DemoModel(data);
      model.search('季度报告.pdf');
      assert.ok(model.previewRename('归档_').length);
      return {data,model};
    };
    let count=0;
    {
      const {model}=setup();assert.equal(model.confirmRename(),true);
      assert.equal(model.confirmRename(),false);count++;
    }
    {
      const {data,model}=setup();data.files.push({name:'归档_季度报告.pdf',folder:'演示',size:'1 KB'});
      assert.equal(model.confirmRename(),false);assert.equal(model.plan.length,0);count++;
    }
    {
      const {data,model}=setup();data.files=data.files.filter(f=>f.name!=='季度报告.pdf');
      assert.equal(model.confirmRename(),false);count++;
    }
    {
      const {data,model}=setup();data.files.push({name:'other.txt',folder:'演示',size:'1 KB'});
      assert.equal(model.confirmRename(),false);assert.ok(model.status.includes('预览已失效'));count++;
    }
    {
      const {model}=setup();model.plan=[['季度报告.pdf','X-evil.pdf']];
      assert.equal(model.confirmRename(),false);count++;
    }
    {
      const {model}=setup();model.results=['other.pdf'];
      assert.equal(model.confirmRename(),false);count++;
    }
    {
      const {data,model}=setup();data.files.push({name:'other.txt',folder:'演示',size:'1 KB'});
      assert.equal(model.confirmRename(),false);assert.ok(model.previewRename('归档_').length);
      assert.equal(model.confirmRename(),true);count++;
    }
    {
      const {model}=setup();model.search('季度报告.pdf');
      assert.equal(model.confirmRename(),false);count++;
    }
    process.stdout.write('V07 TYPESCRIPT PREVIEW FRESHNESS: '+count+'/8 PASS\n');
  } finally{try{fs.unlinkSync(temp)}catch{}}
})().catch(e=>{console.error(e);process.exitCode=1});
