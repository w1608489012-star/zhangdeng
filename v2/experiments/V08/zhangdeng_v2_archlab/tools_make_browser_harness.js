const fs=require('fs');
const ts=require('./tools/resolve_ts.cjs');
const mainPath=process.argv[2], fixturePath=process.argv[3], cssPath=process.argv[4], outPath=process.argv[5];
function compile(src){const r=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext},reportDiagnostics:true});
 const errors=(r.diagnostics||[]).filter(d=>d.category===ts.DiagnosticCategory.Error);
 if(errors.length)throw new Error(errors.map(x=>ts.flattenDiagnosticMessageText(x.messageText,'\n')).join('\n'));
 return r.outputText;}
let state=compile(fs.readFileSync(require('path').join(require('path').dirname(mainPath),'state.ts'),'utf8'));
state=state.replace(/^export /gm,'');
let main=compile(fs.readFileSync(mainPath,'utf8'));
main=main.replace(/^import \{ invoke \} from ['"]@tauri-apps\/api\/core['"];?\s*/m,'')
         .replace(/^import ['"]\.\/style\.css['"];?\s*/m,'')
         .replace(/^import \{ DemoModel \} from ['"]\.\/state['"];?\s*/m,'');
const fixture=fs.readFileSync(fixturePath,'utf8');
const css=fs.readFileSync(cssPath,'utf8');
const html=`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>掌灯V2 Tauri前端（仅浏览器测试）</title><style>${css}</style></head><body><div id="app"></div><script>window.__fixture=${fixture};</script><script type="module">const invoke=async()=>JSON.stringify(window.__fixture);\n${state}\n${main}</script></body></html>`;
fs.writeFileSync(outPath,html);
console.log('Transpile state.ts + main.ts: PASS; browser-only harness generated; no Rust/Tauri runtime');
