// Run actual compiled TypeScript state under Node, no Tauri native runtime.
const fs=require('node:fs');
const path=require('node:path');
const os=require('node:os');
const assert=require('node:assert/strict');
const ts=require('./resolve_ts.cjs');
const root=path.resolve(__dirname,'..');
const src=fs.readFileSync(path.join(root,'tauri_rust_ts/src/state.ts'),'utf8');
const result=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext},reportDiagnostics:true});
if((result.diagnostics||[]).some(d=>d.category===ts.DiagnosticCategory.Error))throw new Error('TS transpile failed');
const file=path.join(os.tmpdir(),'zd-archlab-state-'+process.pid+'.mjs');
fs.writeFileSync(file,result.outputText);
async function main(){
  try{
    const {DemoModel}=await import('file://'+file);
    const fixture=JSON.parse(fs.readFileSync(path.join(root,'common/fixture.json'),'utf8'));
    const cases=JSON.parse(fs.readFileSync(path.join(root,'common/contract_cases.json'),'utf8')).cases;
    const output=[];
    for(const c of cases){
      const m=new DemoModel(fixture);
      for(const step of c.steps){
        const v=step.value;
        switch(step.op){
          case 'edit':m.edit(v);break;case 'save':m.save();break;
          case 'preview_workspace':m.previewWorkspace();break;
          case 'search':m.search(v);break;case 'preview_rename':m.previewRename(v===undefined?undefined:v);break;
          case 'confirm_rename':m.confirmRename();break;case 'cancel':m.cancelDemo();break;
          case 'set_theme':m.setTheme(v);break;case 'set_density':m.setDensity(v);break;
          case 'reset_settings':m.resetSettings();break;
          default:throw new Error('unexpected operation '+step.op);
        }
      }
      const snap=m.snapshot();
      for(const [key,expected] of Object.entries(c.expect)){
        if(key.endsWith('_contains'))assert.ok(snap[key.slice(0,-9)].includes(expected),c.id+': '+key);
        else if(key.endsWith('_length'))assert.equal(snap[key.slice(0,-7)].length,expected,c.id+': '+key);
        else assert.deepEqual(snap[key],expected,c.id+': '+key);
      }
      output.push({id:c.id,snapshot:snap});
    }
    process.stdout.write(JSON.stringify(output,null,2));
    process.stderr.write('TYPESCRIPT CONTRACT: '+output.length+'/'+cases.length+' PASS\n');
  } finally {try{fs.unlinkSync(file)}catch{}}
}
main().catch(e=>{console.error(e);process.exitCode=1});
