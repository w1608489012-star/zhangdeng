const path=require('node:path');
for(const candidate of ['typescript',path.resolve(__dirname,'../tauri_rust_ts/node_modules/typescript'),'/opt/nvm/versions/node/v22.16.0/lib/node_modules/typescript']){
 try{return module.exports=require(candidate)}catch(e){if(e.code!=='MODULE_NOT_FOUND')throw e;}
}
throw new Error('TypeScript not installed. In tauri_rust_ts run npm install, then re-run.');
