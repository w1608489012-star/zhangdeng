"""Generate V0.14 prototype data from the stable V2 feature catalog."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CATALOG = ROOT / "v2/app/qml/pages/FeatureCatalog.js"
OUTPUT = ROOT / "v2/design-research/prototypes/zhangdeng-v2-four-dimensional-v14.html"

DETAIL_OVERRIDES = {
    "workspace-clipboard": "持久化工作空间可关联收藏对象、剪贴板安全转换预设与快捷入口；关联不授予执行权限。",
    "workspace-launch-preview": "多目标按保存顺序核验身份和权限；取消只阻止尚未开始的目标，已提交外部操作不伪装成回滚。",
    "file-rename-preview": "保留持久化批量重命名预览规则；真实写入仍受 FILE-CORE03 LOCKED 限制。",
    "files": "本地授权目录内支持名称、类型、大小和时间筛选；定位需再次校验身份与授权，真实资源管理器验收未做。",
    "personal-knowledge-index": "目录搜索权与正文读取权分开；撤权后独立核对授权和缓存，来源文件不删除。真实文件关联验收未做。",
    "personal-skill-editor": "持久化技能模板复用 V1 定义校验，支持合法 2–8 步编辑；新工作流配置保持停用且未授权。",
    "personal-skill-invocation-preview": "预览绑定技能与目标版本；确认继续使用对应业务服务权限，不代替应用或工作流授权。",
    "automation-rule-editor": "规则和触发配置复用 V1 校验；手动、一次性/周期日程及设备事件受授权合同约束。",
    "automation-rules": "自动化可形成真实本地规则与运行事实；工作流联动、审批和外部副作用仍需各自授权。",
    "automation-rules-activity": "只读本地活动；通知动作是掌灯内持久活动，不是 Windows 系统通知。",
    "automation-rules-runs": "只读 V1 运行记录；UNKNOWN 需独立核验，不自动重试。",
    "automation-workspace-plan": "自动化触发仅形成计划；工作空间目标逐项复核，尚未开始的项目可取消，不能暗中授予执行许可。",
    "workflow": "配置复用 V1 WorkflowService；自动化来源需独立核验，审批与工作空间外部执行维持独立授权。",
    "workflow-approval-preview": "预览展示版本与步骤；用户批准不替代目标权限，拒绝、取消及等待状态不得表示成功。",
    "workflow-editor": "V1 合法步骤按序编辑和版本保存；文件/信息整理步骤仍未开放，不运行任意脚本。",
    "coordination": "跨模块事项使用真实运行/任务来源；权限、审批与建议分开处理，UNKNOWN 不自动重试。",
    "insights": "只读摘要需标明事实来源、时效和未知；推断及建议不当作设备诊断事实。",
    "proactive-coordination": "事件回调有节流并保存处理状态；忽略不等于解决，不开启无必要轮询。",
    "scenario-editor": "情境条件由 V1 校验并绑定对象身份；建议只导航或预览，不自行授权或执行。",
    "settings": "已接入偏好真实保存并回读；未接入设置显示限制，恢复外观默认不清理业务数据。",
    "settings-shortcut-editor": "掌灯窗口内快捷键有冲突校验并持久生效；不注册系统级全局热键。",
}

GROUP_RE = re.compile(
    r'\{\s*key:\s*"([^"]+)"\s*,\s*title:\s*"([^"]+)"\s*,\s*'
    r'subtitle:\s*"([^"]+)"\s*,\s*items:\s*\[(.*?)\n\s*\]',
    re.S,
)
ITEM_RE = re.compile(
    r'\{\s*id:\s*"([^"]+)"\s*,\s*label:\s*"([^"]+)"\s*,\s*'
    r'kind:\s*"([^"]+)"\s*,\s*route:\s*"([^"]+)"(.*?)'
    r'detail:\s*"([^"]+)"\s*\}',
    re.S,
)


def catalog_data() -> list[dict[str, object]]:
    source = CATALOG.read_text(encoding="utf-8")
    groups: list[dict[str, object]] = []
    for group_match in GROUP_RE.finditer(source):
        items: list[dict[str, str]] = []
        for item_match in ITEM_RE.finditer(group_match.group(4)):
            tail = item_match.group(5)
            capability = re.search(r'capability:\s*"([^"]*)"', tail)
            partial = bool(re.search(r'partial:\s*true', tail))
            entry_id = item_match.group(1)
            items.append(
                {
                    "id": entry_id,
                    "label": item_match.group(2),
                    "kind": item_match.group(3),
                    "route": item_match.group(4),
                    "capability": capability.group(1) if capability else "",
                    "partial": partial,
                    "detail": DETAIL_OVERRIDES.get(entry_id, item_match.group(6)),
                }
            )
        groups.append(
            {
                "key": group_match.group(1),
                "title": group_match.group(2),
                "subtitle": group_match.group(3),
                "items": items,
            }
        )
    flat = [item for group in groups for item in group["items"]]
    if len(groups) != 9 or len(flat) != 43:
        raise SystemExit(
            f"stable catalog shape changed: groups={len(groups)}, entries={len(flat)}"
        )
    ids = [item["id"] for item in flat]
    if len(set(ids)) != 43:
        raise SystemExit("stable catalog contains duplicate UI IDs")
    return groups


def main() -> None:
    html = OUTPUT.read_text(encoding="utf-8-sig")
    marker = "__CATALOG_JSON__"
    group_pattern = re.compile(r"const GROUPS=.*?;\nconst NAV=", re.S)
    data = json.dumps(catalog_data(), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    if html.count(marker) == 1:
        html = html.replace(marker, data)
    if group_pattern.search(html):
        html = group_pattern.sub(lambda _: "const GROUPS=" + data + ";\nconst NAV=", html, count=1)
    else:
        raise SystemExit("prototype catalog data block missing or malformed")
    boot_marker = "const bootParams=new URLSearchParams(location.search);"
    if boot_marker not in html:
        target = "render();requestAnimationFrame(()=>requestAnimationFrame"
        if html.count(target) != 1:
            raise SystemExit("prototype initial render hook missing or ambiguous")
        boot = (
            "const bootParams=new URLSearchParams(location.search);"
            "if([\"sky\",\"night\"].includes(bootParams.get(\"theme\")))state.theme=bootParams.get(\"theme\");"
            "if([\"standard\",\"compact\"].includes(bootParams.get(\"density\")))state.density=bootParams.get(\"density\");"
        )
        html = html.replace(target, boot + target)
    css_old = ".quiet{border:1px solid transparent;background:transparent;color:var(--blue)}"
    css_new = ".quiet{border:1px solid var(--control);background:transparent;color:var(--blue)}"
    html = html.replace(css_old, css_new)
    feature_new = """function feature(x){return '<button class=\"feature\" data-id=\"'+x.id+'\"><strong>'+escapeHtml(x.label)+'</strong><small>'+escapeHtml(x.kind)+' · '+(x.partial?\"部分接入 / 需核验\":\"依真实服务状态显示\")+'</small><small class=\"feature-detail\">'+escapeHtml(x.detail)+'</small></button>'}"""
    feature_pattern = re.compile(r"function feature\(x\)\{.*?\}")
    if not feature_pattern.search(html):
        raise SystemExit("feature renderer missing")
    html = feature_pattern.sub(lambda _: feature_new, html, count=1)
    invalid_test_old = 'let before=state.automation.errors;state.automation.name="";state.automation.time="bad";state.automation.action="";let errors=validateAutomation();a.push({name:"P1 invalid fields return field-level errors",pass:["name","time","action"].every(k=>!!errors[k])});state.automation.dirty=false;state.automation.errors=before;state.dialog=null;'
    invalid_test_new = (
        'let savedAutomation={...state.automation};state.automation.name="";state.automation.time="bad";state.automation.action="";state.automation.dirty=true;'
        'state.page="automation";state.activeId="automation-rule-editor";openDialog("automation-editor");let invalidRejected=!saveAutomation();'
        'let errorsVisible=["name","time","action"].every(k=>$("err"+k[0].toUpperCase()+k.slice(1)).textContent.length>0&&$("auto"+k[0].toUpperCase()+k.slice(1)).getAttribute("aria-invalid")==="true");'
        'a.push({name:"P1 invalid fields remain visible in editor",pass:invalidRejected&&errorsVisible&&state.automation.dirty});state.dialog=null;$("overlay").hidden=true;Object.assign(state.automation,savedAutomation);'
    )
    if invalid_test_old in html:
        html = html.replace(invalid_test_old, invalid_test_new, 1)
    elif "P1 invalid fields remain visible in editor" not in html:
        raise SystemExit("automation field validation test missing or ambiguous")
    close_guard_old = 'state.dialog={kind:"automation-editor"};requestClose();a.push({name:"P1 Escape requests explicit discard choice",pass:state.dialog?.kind==="automation-discard"});state.dialog=null;'
    close_guard_new = (
        'state.dialog={kind:"automation-editor"};requestClose();a.push({name:"P1 Escape requests explicit discard choice",pass:state.dialog?.kind==="automation-discard"});'
        'state.dialog={kind:"automation-editor"};$("overlay").hidden=false;$("overlay").dispatchEvent(new MouseEvent("click",{bubbles:true}));'
        'a.push({name:"P1 backdrop click keeps discard guard",pass:state.dialog?.kind==="automation-discard"});state.dialog=null;$("overlay").hidden=true;'
    )
    if close_guard_old in html:
        html = html.replace(close_guard_old, close_guard_new, 1)
    elif "P1 backdrop click keeps discard guard" not in html:
        raise SystemExit("automation close guard test missing or ambiguous")
    if "let renderCount=0;function render(){" not in html:
        if html.count("function render(){") != 1:
            raise SystemExit("prototype render function missing or ambiguous")
        html = html.replace("function render(){", "let renderCount=0;function render(){renderCount++;", 1)
    if "get renderCount(){return renderCount}" not in html:
        html = html.replace("window.ZDPrototype={", "window.ZDPrototype={get renderCount(){return renderCount},", 1)
    target_checks = 'a.push({name:"P2 version has one source",pass:$("versionLabel").textContent.includes(VERSION)});return a}'
    extra_checks = (
        'a.push({name:"P2 version has one source",pass:$("versionLabel").textContent.includes(VERSION)});'
        'let prevPage=state.page,prevId=state.activeId,prevDirty=state.automation.dirty;state.automation.dirty=false;'
        'let allRoutesReachable=ITEMS.every(x=>navigateId(x.id)&&!!$("pageTitle"));state.page=prevPage;state.activeId=prevId;state.automation.dirty=prevDirty;render();'
        'a.push({name:"43 stable IDs each reach a page surface",pass:allRoutesReachable});'
        'let origin=state.page,originId=state.activeId;state.page="home";state.activeId="home";state.returnContext=null;'
        'let fav=state.favorites.find(x=>x.valid&&x.kind==="工作空间");let opened=fav&&openFavorite(fav.key);let returned=returnFavorite();'
        'a.push({name:"P1 cross-page favorite return restores source",pass:!!opened&&!!returned&&state.page==="home"&&state.activeId==="home"});'
        'state.page="knowledge";state.activeId="personal-knowledge";state.knowledge.body=true;state.knowledge.directory=true;state.knowledge.rows=23;state.knowledge.permission="授权有效";state.knowledge.cache="23 条缓存";render();openDialog("revoke-body");clickAction("close-dialog");'
        'a.push({name:"P1 revoke cancellation has zero synthetic state change",pass:state.knowledge.body&&state.knowledge.directory&&state.knowledge.rows===23});'
        'a.push({name:"P1 permission and cache have separate visible readbacks",pass:!!document.querySelector("#permissionResult")&&!!document.querySelector("#cacheResult")});'
        'openDialog("revoke-body");confirmRevoke();a.push({name:"P1 revoke blocks permission before cache readback",pass:!state.knowledge.body&&state.knowledge.rows===23&&state.knowledge.cache.includes("等待")});'
        'let muted=getComputedStyle(document.documentElement).getPropertyValue("--muted").trim(),bg=getComputedStyle(document.documentElement).getPropertyValue("--bg").trim();'
        'function lum(hex){let c=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255).map(x=>x<=.04045?x/12.92:Math.pow((x+.055)/1.055,2.4));return .2126*c[0]+.7152*c[1]+.0722*c[2]}let ll=[lum(muted),lum(bg)].sort((x,y)=>y-x);'
        'a.push({name:"P2 light secondary text contrast reaches 4.5 to 1",pass:(ll[0]+.05)/(ll[1]+.05)>=4.5});'
        'let borders=[...document.querySelectorAll("button.primary,button.secondary,button.quiet,button.danger")].map(x=>getComputedStyle(x).borderTopWidth);'
        'a.push({name:"P2 action button border widths are consistent",pass:borders.length>0&&borders.every(x=>x==="1px")});'
        'let beforeRender=renderCount;state.automation.dirty=false;state.returnContext=null;navigateId("settings");'
        'a.push({name:"P2 one route change renders once",pass:renderCount===beforeRender+1});'
        'a.push({name:"P2 capture waits for stable frame",pass:document.documentElement.dataset.captureReady==="true"});'
        'state.page=origin;state.activeId=originId;return a}'
    )
    if target_checks in html:
        html = html.replace(target_checks, extra_checks, 1)
    elif "P2 one route change renders once" not in html:
        raise SystemExit("prototype negative test insertion point missing")
    route_check = (
        'let prevPage=state.page,prevId=state.activeId,prevDirty=state.automation.dirty;state.automation.dirty=false;'
        'let allRoutesReachable=ITEMS.every(x=>navigateId(x.id)&&!!$("pageTitle"));state.page=prevPage;state.activeId=prevId;state.automation.dirty=prevDirty;render();'
        'a.push({name:"43 stable IDs each reach a page surface",pass:allRoutesReachable});'
    )
    route_marker = 'a.push({name:"P2 version has one source",pass:$("versionLabel").textContent.includes(VERSION)});'
    if "43 stable IDs each reach a page surface" not in html:
        if html.count(route_marker) != 1:
            raise SystemExit("stable route regression insertion point missing or ambiguous")
        html = html.replace(route_marker, route_marker + route_check, 1)
    revoke_check = 'openDialog("revoke-body");confirmRevoke();a.push({name:"P1 revoke blocks permission before cache readback",pass:!state.knowledge.body&&state.knowledge.rows===23&&state.knowledge.cache.includes("等待")});'
    revoke_marker = 'a.push({name:"P1 permission and cache have separate visible readbacks",pass:!!document.querySelector("#permissionResult")&&!!document.querySelector("#cacheResult")});'
    if "P1 revoke blocks permission before cache readback" not in html:
        if html.count(revoke_marker) != 1:
            raise SystemExit("private cache state regression insertion point missing")
        html = html.replace(revoke_marker, revoke_marker + revoke_check, 1)
    old_hook_marker = "render();requestAnimationFrame(()=>requestAnimationFrame("
    new_hook_marker = "render();let testFinalized=false;function finalizeAfterRender()"
    hook_marker = old_hook_marker if old_hook_marker in html else new_hook_marker
    if html.count(hook_marker) != 1:
        raise SystemExit("prototype stable-frame hook missing or ambiguous")
    hook_start = html.index(hook_marker)
    hook_end = html.index("</script>", hook_start)
    test_hook = (
        'render();let testFinalized=false;function finalizeAfterRender(){if(testFinalized)return;testFinalized=true;'
        'document.documentElement.dataset.captureReady="true";if(location.hash==="#test"){try{let all=runOfflineRegression().concat(runTargetedNegatives());setTimeout(()=>{'
        'all.push({name:"P1 confirmed revoke independently reads cleared cache",pass:!state.knowledge.body&&state.knowledge.rows===0&&state.knowledge.cache.includes("独立回读"),diagnostic:{body:state.knowledge.body,rows:state.knowledge.rows,cache:state.knowledge.cache}});'
        'document.body.dataset.regression=all.filter(x=>x.pass).length+"/"+all.length;document.body.dataset.regressionDetails=JSON.stringify(all)},700)'
        '}catch(error){document.body.dataset.regressionError=String(error&&error.stack||error)}}}'
        'requestAnimationFrame(()=>requestAnimationFrame(finalizeAfterRender));setTimeout(finalizeAfterRender,300);'
    )
    html = html[:hook_start] + test_hook + html[hook_end:]
    OUTPUT.write_text(html, encoding="utf-8", newline="\n")
    print(f"generated {OUTPUT.relative_to(ROOT)} with 9 groups / 43 stable UI IDs")


if __name__ == "__main__":
    main()
