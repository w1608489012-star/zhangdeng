import os,sys,tempfile,tkinter as tk,time,json
from pathlib import Path
ROOT=Path(r"D:\codex\zd-final-uat-source-5ed9ab2-20261103-2230"); TMP=Path(tempfile.mkdtemp(prefix="zd-exit-",dir=r"D:\codex\zd-final-uat-evidence-20261103")); DATA=TMP/"data"; DATA.mkdir()
for k in ("LOCALAPPDATA","APPDATA","TEMP","TMP"):
 p=TMP/k.lower();p.mkdir(exist_ok=True);os.environ[k]=str(p)
tempfile.tempdir=os.environ["TEMP"];sys.path.insert(0,str(ROOT/"src"))
from super_brain import app as am
from super_brain.config import load_config,write_default_config
from super_brain.device_profile import DeviceProfileService
from super_brain.single_instance import SingleInstanceGuard
from super_brain.storage import LocalStore
from super_brain.window_gui import WindowCenterWindow
class NoSample:
 def sample(self): raise RuntimeError("hardware sample disabled")
def no_windows(self): self._listing=None; self.status.set("合成验收：未枚举本机窗口")
am.create_system_sampler=lambda:NoSample();am.default_data_dir=lambda:DATA
am.SuperBrainApp._initial_scenario_advice=lambda self:None;DeviceProfileService.initialize_profile=lambda self:None
WindowCenterWindow.refresh_windows=no_windows
write_default_config(DATA/"config.ini");store=LocalStore(DATA/"synthetic.sqlite3");guard=SingleInstanceGuard(am.INSTANCE_MUTEX_NAME)
if not guard.acquire():raise SystemExit("STOP: lock exists")
root=tk.Tk();app=None
try:
 app=am.SuperBrainApp(root,DATA,load_config(DATA),store);root.update_idletasks();root.update()
 app.close()
 deadline=time.time()+8
 while time.time()<deadline:
  try:
   if not root.winfo_exists():break
   root.update()
  except tk.TclError:break
  time.sleep(.05)
 try: closed=not bool(root.winfo_exists())
 except tk.TclError:closed=True
 print(json.dumps({"source_sha":"5ed9ab2ea1f173cd6ce1e2db099764628d6b2edc","normal_close":"PASS" if closed else "FAIL","waited_seconds":round(8-(deadline-time.time()),2),"isolated_data":str(DATA)},ensure_ascii=False))
finally:
 try:
  if root.winfo_exists():root.destroy()
 except Exception:pass
 try:store.close()
 except Exception:pass
 guard.release()
