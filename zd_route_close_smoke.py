import os,sys,tempfile,tkinter as tk,json
from pathlib import Path
ROOT=Path(r"D:\codex\zd-final-uat-source-5ed9ab2-20261103-2230")
TMP=Path(tempfile.mkdtemp(prefix="zd-route-close-",dir=r"D:\codex\zd-final-uat-evidence-20261103"))
DATA=TMP/"data"; DATA.mkdir()
for k in ("LOCALAPPDATA","APPDATA","TEMP","TMP"):
 p=TMP/k.lower(); p.mkdir(exist_ok=True); os.environ[k]=str(p)
tempfile.tempdir=os.environ["TEMP"]
sys.path.insert(0,str(ROOT/"src"))
from super_brain import app as am
from super_brain.config import load_config,write_default_config
from super_brain.device_profile import DeviceProfileService
from super_brain.single_instance import SingleInstanceGuard
from super_brain.storage import LocalStore
from super_brain.window_gui import WindowCenterWindow
class NoSample:
 def sample(self): raise RuntimeError("real sampling disabled")
def no_windows(self):
 self._listing=None
 self.status.set("合成验收：未读取本机窗口")
am.create_system_sampler=lambda:NoSample()
am.default_data_dir=lambda:DATA
am.SuperBrainApp._initial_scenario_advice=lambda self:None
DeviceProfileService.initialize_profile=lambda self:None
WindowCenterWindow.refresh_windows=no_windows
write_default_config(DATA/"config.ini")
store=LocalStore(DATA/"synthetic.sqlite3")
guard=SingleInstanceGuard(am.INSTANCE_MUTEX_NAME)
if not guard.acquire(): raise SystemExit("STOP: instance lock exists")
root=tk.Tk(); root.geometry("1000x650+40+40"); app=None; rows=[]
def close_and_check(w):
 try:
  p=w.protocol("WM_DELETE_WINDOW")
  if p: root.tk.call(p)
  else: w.destroy()
  root.update_idletasks(); root.update()
  return not bool(w.winfo_exists())
 except tk.TclError: return True
try:
 app=am.SuperBrainApp(root,DATA,load_config(DATA),store); root.update_idletasks(); root.update()
 routes=[
 ("navigation",lambda:app.open_feature_navigation(),lambda:app._navigation_window.window),
 ("quick_control",lambda:app.open_quick_control_panel(),lambda:app._quick_control_panel.window),
 ("settings",lambda:app.open_settings_center(),lambda:app._settings_window.window),
 ("skills",lambda:app.open_skills_center(tab="skills"),lambda:app._skills_window),
 ("apps",lambda:app.open_skills_center(tab="apps"),lambda:app._skills_window),
 ("tasks",lambda:app.open_skills_center(tab="tasks"),lambda:app._skills_window),
 ("workspace",lambda:app.open_automation_center(tab="workspace"),lambda:app._automation_window.window),
 ("favorites",lambda:app.open_automation_center(tab="favorites"),lambda:app._automation_window.window),
 ("clipboard",lambda:app.open_automation_center(tab="clipboard"),lambda:app._automation_window.window),
 ("files",lambda:app.open_file_workspace(),lambda:app._file_workspace.window),
 ("running_windows",lambda:app.open_window_center(),lambda:app._window_center.window),
 ("automation_rules",lambda:app.open_automation_rules(),lambda:app._automation_rules_window.window),
 ("workflow",lambda:app.open_workflow_center(),lambda:app._workflow_window.window),
 ("coordination",lambda:app.open_coordination_center(),lambda:app._coordination_window.window),
 ("diagnostics",lambda:app.open_diagnostic_center(),lambda:app._diagnostics_window.window),
 ("personal_knowledge",lambda:app.open_personal_knowledge_center(),lambda:app._personal_knowledge_window.window),
 ("personal_skills",lambda:app.open_personal_skill_center(),lambda:app._personal_skill_window.window),
 ("insights",lambda:app.open_insight_center(),lambda:app._insight_window.window),
 ("scenario",lambda:app.open_scenario_center(),lambda:app._scenario_window.window),
 ("proactive",lambda:app.open_proactive_coordination(),lambda:app._proactive_window.window),
 ("device_profile",lambda:app.open_device_profile(),lambda:app._simple_windows["device_profile"]),
 ("trends",lambda:app.open_trends(),lambda:app._simple_windows["device_trends"]),
 ("health",lambda:app.open_health_records(),lambda:app._simple_windows["health_records"]),
 ("quick_commands",lambda:app.open_quick_command_center(),lambda:app._quick_command_window.window),
 ]
 for name,open_page,getter in routes:
  try:
   open_page(); root.update_idletasks(); root.update(); w=getter()
   ok=isinstance(w,tk.Toplevel) and bool(w.winfo_exists())
   closed=close_and_check(w) if ok else False
   row={"route":name,"opened":ok,"closed":closed}
  except Exception as e: row={"route":name,"opened":False,"closed":False,"error":type(e).__name__+": "+str(e)}
  rows.append(row)
 root.update_idletasks(); root.update()
try:
 app.close()
except Exception as e: rows.append({"route":"app_shutdown","error":type(e).__name__+": "+str(e)})
try: alive=bool(root.winfo_exists())
except tk.TclError: alive=False
rows.append({"route":"root_shutdown","closed":not alive})
print(json.dumps({"source_sha":"5ed9ab2ea1f173cd6ce1e2db099764628d6b2edc","runtime":"Python3.12.4/Tk8.6.14","data_scope":"synthetic isolated DB/config only","routes":rows,"pass":sum(bool(r.get("opened")) and bool(r.get("closed")) for r in rows if "route" in r and r["route"] not in ("root_shutdown","app_shutdown")),"total":len(routes),"root_closed":not alive},ensure_ascii=False))
finally:
 try:
  if root.winfo_exists(): root.destroy()
 except Exception: pass
 try: store.close()
 except Exception: pass
 guard.release()
