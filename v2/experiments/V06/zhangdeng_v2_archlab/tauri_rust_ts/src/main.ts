import { invoke } from '@tauri-apps/api/core';
import './style.css';
import { DemoModel, type Fixture, type Page } from './state';

let model:DemoModel;
let page:Page='首页';
let fileQueryInput='报告'; // UI-only text field value, even when blank
function escapeHtml(s:string):string{return s.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]??c));}
function statePanel():string{return `<div class="feedback"><strong>状态反馈</strong><p id="status-text">${escapeHtml(model.status)}</p><p id="result-text">${escapeHtml(model.result)}</p></div>`;}
function setFeedback():void {document.querySelector('#status-text')!.textContent=model.status;document.querySelector('#result-text')!.textContent=model.result;}
function updateDirty():void{const d=document.querySelector('#dirty');if(d)d.textContent=model.dirty?'存在未保存草稿':'草稿与已保存版一致';}
function render():void {
  document.documentElement.dataset.theme=model.theme;
  document.documentElement.dataset.density=model.density;
  const nav=(['首页','工作空间','文件工具','设置中心'] as Page[]).map(n=>`<button data-page="${n}" class="nav ${n===page?'selected':''}">${n}</button>`).join('');
  let content='';
  if(page==='首页')content=`<h2>研究基准 · B视觉秩序</h2><p>四页面与相同合成数据；本样机不执行真实文件操作或启动程序。</p><button data-action="cancel">查看任务停止演示</button>`;
  if(page==='工作空间')content=`<h2>工作空间</h2><p>已保存版本 v${model.version}：${escapeHtml(model.saved)}</p><p id="dirty">${model.dirty?'存在未保存草稿':'草稿与已保存版一致'}</p><label>工作空间名称<input id="draft-input" value="${escapeHtml(model.draft)}"/></label><div class="controls"><button data-action="save">保存配置</button><button data-action="preview-work">预览已保存版</button></div><p class="muted">不会启动浏览器或访问目录。</p>`;
  if(page==='文件工具')content=`<h2>文件工具</h2><p>合成目录：演示/资料（不是真实硬盘路径）</p><label>文件名关键词<input id="file-query" value="${escapeHtml(fileQueryInput)}" /></label><div class="controls"><button data-action="search">搜索演示数据</button><button data-action="rename-preview">重命名预览</button><button data-action="rename-confirm">模拟确认（不写文件）</button></div><button data-action="cancel">停止与部分完成结果演示</button>`;
  if(page==='设置中心')content=`<h2>设置中心</h2><p>主题（仅内存演示）</p><div class="controls"><button data-action="light">浅色</button><button data-action="dark">深色</button></div><p>布局密度</p><div class="controls"><button data-action="standard">标准</button><button data-action="compact">紧凑</button></div><button data-action="reset">恢复界面默认（模拟）</button>`;
  document.querySelector<HTMLDivElement>('#app')!.innerHTML=`<div class="shell"><aside><h1>掌灯</h1><div class="muted">独立技术验证样机</div><nav>${nav}</nav><small>合成数据 · 不接真实业务</small></aside><main><header><h2>${page}</h2><p class="muted">A/B/C技术路线使用同一任务规则</p></header><section>${content}</section>${statePanel()}</main></div>`;
  document.querySelector<HTMLInputElement>('#draft-input')?.addEventListener('input',e=>{model.edit((e.target as HTMLInputElement).value);updateDirty();setFeedback();});
  document.querySelector<HTMLInputElement>('#file-query')?.addEventListener('input',e=>{fileQueryInput=(e.target as HTMLInputElement).value;});
  document.querySelectorAll<HTMLButtonElement>('button[data-page]').forEach(b=>b.addEventListener('click',()=>{page=b.dataset.page as Page;render();}));
  document.querySelectorAll<HTMLButtonElement>('button[data-action]').forEach(b=>b.addEventListener('click',()=>{action(b.dataset.action!);render();}));
}
function action(id:string):void {
  switch(id){
    case 'save':model.save();break;
    case 'preview-work':model.previewWorkspace();break;
    case 'search':model.search(fileQueryInput);break;
    case 'rename-preview':model.previewRename();break;
    case 'rename-confirm':model.confirmRename();break;
    case 'cancel':model.cancelDemo();break;
    case 'light':model.setTheme('light');break;
    case 'dark':model.setTheme('dark');break;
    case 'standard':model.setDensity('standard');break;
    case 'compact':model.setDensity('compact');break;
    case 'reset':model.resetSettings();break;
  }
}
(async()=>{
  try {
    const json=await invoke<string>('fixture');
    model=new DemoModel(JSON.parse(json) as Fixture);
    render();
  }catch(e){document.querySelector('#app')!.textContent='Tauri合成数据加载失败：'+String(e);}
})();
