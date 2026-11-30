const pageKey = document.body.dataset.page;
const pageTitles = {home:"工作台",workspace:"工作空间",automation:"自动化",workflow:"工作流中心"};
const navIcons = {
  home:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 10.8 12 4l8.5 6.8M5.5 9.8V20h5v-5h3v5h5V9.8"/></svg>',
  workspace:'<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="11" height="13" rx="2"/><path d="M9 20h9a2 2 0 0 0 2-2V8"/></svg>',
  files:'<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.8" cy="10.8" r="6.3"/><path d="m16 16 4.3 4.3"/></svg>',
  automation:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19.5 8A8 8 0 0 0 5 6L3.5 8M3.5 4.5V8H7M4.5 16A8 8 0 0 0 19 18l1.5-2M20.5 19.5V16H17"/></svg>',
  knowledge:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.8v16.4M3.8 12h16.4M6.2 6.2l11.6 11.6M17.8 6.2 6.2 17.8"/></svg>',
  all:'<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="6" height="6" rx="1"/><rect x="14" y="4" width="6" height="6" rx="1"/><rect x="4" y="14" width="6" height="6" rx="1"/><rect x="14" y="14" width="6" height="6" rx="1"/></svg>',
  settings:'<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 13.5a7.7 7.7 0 0 0 0-3l1.6-1.2-1.6-2.8-1.9.7a7.5 7.5 0 0 0-2.6-1.5L14.6 3h-3.2l-.3 2.7a7.5 7.5 0 0 0-2.6 1.5l-1.9-.7L5 9.3l1.6 1.2a7.7 7.7 0 0 0 0 3L5 14.7l1.6 2.8 1.9-.7a7.5 7.5 0 0 0 2.6 1.5l.3 2.7h3.2l.3-2.7a7.5 7.5 0 0 0 2.6-1.5l1.9.7 1.6-2.8z"/></svg>',
  work:'<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="6" width="16" height="13" rx="2"/><path d="M9 6V4h6v2M4 11h16M10 11v2h4v-2"/></svg>',
  device:'<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="16" height="13" rx="2"/><path d="M8 21h8M12 17v4M7 11h2l1.5-3 2.2 6 1.4-3H17"/></svg>'
};
const flame = '<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M20 3c3.7 5.1 7.5 9.2 7.5 15.3A7.5 7.5 0 1 1 12.5 18C12.5 12.4 16 7.8 20 3Z" fill="var(--gold)"/><path d="M20 14c2.5 3.1 4 5.1 4 8.2a4 4 0 1 1-8 0c0-2.8 1.7-5.6 4-8.2Z" fill="var(--red)"/></svg>';
const previewNames = [["home","工作台"],["workspace","工作空间"],["automation","自动化"],["workflow","工作流中心"]];
const params = new URLSearchParams(location.search);
const app = document.getElementById("app-window");

function navItem(key, label, settings=false){
  return `<button class="navitem${settings ? " settings-link" : ""}" data-nav="${key}" aria-current="${key===pageKey ? "page" : "false"}"><span class="navicon">${navIcons[key]}</span><span>${label}</span></button>`;
}
function shell(content){
  return `<aside class="rail">
    <div class="brand"><span class="brandmark">${flame}</span><span class="brandcopy"><strong>掌灯</strong><small>四次元 · 本地工作台</small></span></div>
    <button class="search-shortcut" type="button" aria-label="搜索页面与对象，样板仅作展示"><span>搜索页面与对象</span><kbd>Ctrl K</kbd></button>
    <div class="nav-label">工作空间</div>
    <nav class="nav" aria-label="主导航">${navItem("home","工作台")}${navItem("workspace","工作空间")}${navItem("files","文件")}${navItem("automation","自动化")}${navItem("knowledge","资料与技能")}${navItem("all","全部工具")}</nav>
    <div class="rail-spacer"></div><div class="rail-note">此处是<strong>独立设计预览</strong>，所有页面内容均为合成示例。</div>${navItem("settings","设置",true)}
  </aside>
  <main class="main"><header class="topbar"><div class="top-actions"><button class="icon-button" type="button" data-toggle="theme" aria-label="切换主题">◐</button><button class="icon-button" type="button" data-toggle="density" aria-label="切换密度">↕</button></div></header><section class="page-scroll"><div class="page">${content}</div></section></main>`;
}
function pageHead(title, tools=""){
  return `<header class="page-head"><h1>${title}</h1><div class="head-tools">${tools}</div></header>`;
}
function homePage(){
  return `${pageHead("工作台",'<button class="btn quiet" type="button">查看全部工具</button>')}
    <div class="home-intro">
      <section class="surface welcome"><div><div class="status-line"><span class="chip">合成预览</span><span>本机工作状态</span></div><h2>让手边的工作，自然地向前一步。</h2><p>工作空间、资料和自动化在同一处衔接。状态与权限在实际产品中始终以业务服务回读为准。</p></div><div class="welcome-actions"><button class="btn primary" type="button">继续：资料整理空间</button><button class="btn" type="button">新建工作空间</button></div></section>
      <section class="surface pocket"><div class="section-head"><div><h2>四次元口袋</h2><p>四向入口围绕原创灯火标识，布局保持居中。</p></div></div><div class="pocket-grid" aria-label="四向工具入口预览">
        <button class="pocket-link top" type="button">${navIcons.workspace}<span>工作空间</span></button>
        <button class="pocket-link left" type="button">${navIcons.knowledge}<span>资料与技能</span></button>
        <div class="pocket-core" aria-label="原有灯火标志">${flame}</div>
        <button class="pocket-link right" type="button">${navIcons.automation}<span>自动化与工作流</span></button>
        <button class="pocket-link bottom" type="button">${navIcons.device}<span>设备与协同</span></button>
      </div></section>
    </div>
    <div class="home-lower"><section class="surface"><div class="section-head"><h2>继续工作</h2><span class="quiet small">示例记录</span></div><div class="list">
      <div class="list-row"><div class="list-copy"><strong>资料整理空间</strong><small>已保存 v3 · 2 个合成目标 · 上次查看 10:24</small></div><span class="chip ok">可继续</span></div>
      <div class="list-row"><div class="list-copy"><strong>设备观察</strong><small>最近读取 10:20 · 合成状态</small></div><span class="chip">只读摘要</span></div>
      <div class="list-row"><div class="list-copy"><strong>待核查运行</strong><small>只读核验后才可继续处理</small></div><span class="chip warn">需核查</span></div>
    </div></section><section class="surface"><div class="section-head"><h2>常用入口</h2><button class="btn quiet" type="button">管理</button></div><div class="favorite-row"><span class="favorite-icon">${navIcons.files}</span><strong>文件搜索</strong></div><div class="favorite-row"><span class="favorite-icon">${navIcons.knowledge}</span><strong>个人技能</strong></div><div class="favorite-row"><span class="favorite-icon">${navIcons.automation}</span><strong>近期任务</strong></div></section></div>`;
}
function workspacePage(){
  return `${pageHead("工作空间",'<button class="btn" type="button">刷新</button><button class="btn primary" type="button">新建空间</button>')}
    <div class="notice">预览只显示计划，不会启动应用或打开目录。每个目标的身份、授权及执行结果在正式产品中分别核验。</div>
    <section class="workspace-layout">
      <nav class="workspace-list" aria-label="工作空间列表"><button class="workspace-item" aria-current="true"><span class="list-copy"><strong>资料整理演示</strong><small>v3 · 2 个目标</small></span><span class="chip">当前</span></button><button class="workspace-item" aria-current="false"><span class="list-copy"><strong>设备观察演示</strong><small>v1 · 1 个目标</small></span><span class="quiet small">打开</span></button></nav>
      <div class="workspace-detail"><div class="detail-head"><div class="detail-head-main"><h2>资料整理演示</h2><div class="status-line"><span>已保存 v3</span><span>·</span><span>草稿未修改</span><span class="chip">停用</span></div></div><span class="chip warn">计划需复核</span></div>
        <div class="form-grid"><div class="field"><label>名称</label><div class="field-value">资料整理演示</div></div><div class="field"><label>说明</label><div class="field-value">两个合成目标，按已保存顺序逐项核验</div></div></div>
        <div class="target-section"><div class="target-title"><h3>启动目标</h3><button class="btn" type="button">添加目标</button></div>
          <div class="target-header"><span>顺序</span><span>名称与类型</span><span>身份与版本</span><span>状态</span><span>操作</span></div>
          <div class="target-row"><span class="target-order">01</span><span class="target-cell target-name"><strong>合成记录程序</strong><br><span class="muted">应用 · 用户登记</span></span><span class="target-cell target-id">登记身份 A12 · 指纹已核验</span><span class="target-cell target-state"><span class="chip ok">可用</span></span><span class="target-actions"><button class="btn quiet" type="button" aria-label="合成记录程序目标操作">⋯</button></span></div>
          <div class="target-row"><span class="target-order">02</span><span class="target-cell target-name"><strong>合成资料目录</strong><br><span class="muted">授权目录 · 只读</span></span><span class="target-cell target-id">目录身份 D07 · 权限待复核</span><span class="target-cell target-state"><span class="chip warn">待确认</span></span><span class="target-actions"><button class="btn quiet" type="button" aria-label="合成资料目录目标操作">⋯</button></span></div>
        </div><footer class="action-bar"><div class="action-group"><button class="btn primary" type="button">保存修改</button><button class="btn" type="button">预览计划</button><button class="btn quiet" type="button">查看历史</button></div><button class="btn danger" type="button">删除空间…</button></footer>
      </div>
    </section>`;
}
function automationPage(){
  return `${pageHead("自动化",'<button class="btn primary" type="button">新建规则</button>')}
    <section class="surface"><div class="status-line"><span class="chip warn">总开关关闭</span><span>规则仍须逐条授权 · 预览内容为合成示例</span></div>
      <nav class="tabs" aria-label="自动化视图"><button class="tab" aria-current="page">规则</button><button class="tab">活动</button><button class="tab">运行记录</button><button class="tab">待确认计划</button></nav>
      <div class="automation-toolbar"><span class="small muted">示例规则：2 条</span><div class="head-tools"><div class="search-box">搜索规则名称</div><button class="btn" type="button">状态：全部</button></div></div>
      <div class="table-wrap"><table class="data-table"><thead><tr><th class="rule-col">规则</th><th class="trigger-col">触发</th><th class="action-col">动作</th><th class="state-col">状态</th><th class="date-col">最近运行</th></tr></thead><tbody>
        <tr><td><strong>整理后记录摘要</strong><br><span class="muted">v2 · 本地事件记录</span></td><td>手动</td><td>生成本地活动</td><td><span class="chip">已停用</span></td><td>暂无记录</td></tr>
        <tr><td><strong>工作日计划提醒</strong><br><span class="muted">v1 · 示例计划</span></td><td>一次性</td><td>本地提醒</td><td><span class="chip warn">待授权</span></td><td>未运行</td></tr>
      </tbody></table></div>
      <footer class="action-bar"><span class="small muted">自动调度关闭；不会领取或执行规则。</span><button class="btn quiet" type="button">查看活动</button></footer>
    </section>`;
}
function workflowPage(){
  return `${pageHead("工作流中心",'<button class="btn" type="button">配置列表</button><button class="btn primary" type="button">新建工作流</button>')}
    <section class="surface"><nav class="tabs" aria-label="工作流视图"><button class="tab">配置</button><button class="tab" aria-current="page">编辑</button><button class="tab">历史</button></nav>
      <div class="workflow-head"><div class="workflow-title"><h2>本机设备信息整理</h2><div class="workflow-meta"><span class="small muted">版本 v3</span><span class="chip">已保存 · 停用</span><span class="chip warn">未获运行授权</span></div></div><button class="btn" type="button">更多操作</button></div>
      <div class="form-grid"><div class="field"><label>工作流名称</label><div class="field-value">本机设备信息整理</div></div><div class="field"><label>说明</label><div class="field-value">读取本地摘要并形成工作流记录</div></div></div>
      <div class="section-head"><div><h3>步骤顺序</h3><p>仅展示当前合同允许的步骤；失败后遵循既有停止策略。</p></div><button class="btn" type="button">添加步骤</button></div>
      <div class="step-list"><div class="step-row"><span class="step-number">1</span><div><strong>读取设备状态摘要</strong><small>device_status · 只读本地事实</small></div><button class="btn quiet" type="button" aria-label="步骤一操作">⋯</button></div><div class="step-row"><span class="step-number">2</span><div><strong>读取诊断摘要</strong><small>diagnostic_summary · 隔离示例</small></div><button class="btn quiet" type="button" aria-label="步骤二操作">⋯</button></div><div class="step-row"><span class="step-number">3</span><div><strong>形成执行摘要</strong><small>execution_summary · 本地记录</small></div><button class="btn quiet" type="button" aria-label="步骤三操作">⋯</button></div></div>
      <div class="safety-note">配置已保存、执行授权、人工审批与工作流运行是不同状态。此样板不保存、不授权、不执行。</div>
      <footer class="action-bar"><span class="small muted">草稿有效 · 保存前可预览版本差异</span><div class="action-group"><button class="btn" type="button">取消草稿</button><button class="btn primary" type="button">预览并保存</button></div></footer>
    </section>`;
}
const pageRenderers={home:homePage,workspace:workspacePage,automation:automationPage,workflow:workflowPage};
function setPref(name,value){
  const html=document.documentElement;
  if(name==="theme")html.dataset.theme=value;
  if(name==="density")html.dataset.density=value;
  if(name==="size"){
    app.dataset.size=value;
    const [width,height]=value.split("x");
    document.getElementById("size-label").textContent=`应用逻辑视口 ${width} × ${height} CSS px`;
  }
  params.set(name,value);
  history.replaceState(null,"",`${location.pathname}?${params.toString()}`);
  document.querySelectorAll(`[data-pref="${name}"]`).forEach(button=>button.setAttribute("aria-pressed",String(button.dataset.value===value)));
}
function start(){
  document.title=`掌灯 V2 · ${pageTitles[pageKey]} · 独立设计预览`;
  app.dataset.page=pageKey;
  app.innerHTML=shell(pageRenderers[pageKey]());
  for(const name of ["theme","density","size"]){
    const defaultValue=name==="theme"?"sky":name==="density"?"standard":"900x650";
    setPref(name,params.get(name)||defaultValue);
  }
  document.querySelectorAll("[data-pref]").forEach(button=>button.addEventListener("click",()=>setPref(button.dataset.pref,button.dataset.value)));
  document.querySelectorAll("[data-toggle]").forEach(button=>button.addEventListener("click",()=>{
    const name=button.dataset.toggle;
    const current=document.documentElement.dataset[name];
    const next=name==="theme"?(current==="sky"?"night":"sky"):(current==="standard"?"compact":"standard");
    setPref(name,next);
  }));
  document.querySelectorAll("[data-preview-page]").forEach(link=>{
    const next=new URL(`${link.dataset.previewPage}.html`,location.href);
    for(const key of ["theme","density","size"]){if(params.has(key))next.searchParams.set(key,params.get(key));}
    link.href=next.href;
  });
}
start();
