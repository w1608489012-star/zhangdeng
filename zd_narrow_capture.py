import ctypes,json,os,sys,tempfile,tkinter as tk
from pathlib import Path
from ctypes import wintypes
from PIL import Image
SRC=Path(r"D:\codex\zd-final-uat-source-5ed9ab2-20261103-2230");OUT=Path(r"D:\codex\zd-final-uat-evidence-20261103")
TMP=Path(tempfile.mkdtemp(prefix="zd-narrow-",dir=str(OUT)));DATA=TMP/"data";DATA.mkdir()
for k in ("LOCALAPPDATA","APPDATA","TEMP","TMP"):
 p=TMP/k.lower();p.mkdir(exist_ok=True);os.environ[k]=str(p)
tempfile.tempdir=os.environ["TEMP"];sys.path.insert(0,str(SRC/"src"))
from super_brain import app as am
from super_brain.config import load_config,write_default_config
from super_brain.device_profile import DeviceProfileService
from super_brain.single_instance import SingleInstanceGuard
from super_brain.storage import LocalStore
from super_brain.window_gui import WindowCenterWindow
class NoSample:
 def sample(self):raise RuntimeError("real sampling disabled")
def no_windows(self):self._listing=None;self.status.set("合成验收：未读取本机窗口")
am.create_system_sampler=lambda:NoSample();am.default_data_dir=lambda:DATA
am.SuperBrainApp._initial_scenario_advice=lambda self:None
DeviceProfileService.initialize_profile=lambda self:None
WindowCenterWindow.refresh_windows=no_windows
user=ctypes.windll.user32;gdi=ctypes.windll.gdi32
class H(ctypes.Structure):
 _fields_=[("biSize",wintypes.DWORD),("biWidth",wintypes.LONG),("biHeight",wintypes.LONG),("biPlanes",wintypes.WORD),("biBitCount",wintypes.WORD),("biCompression",wintypes.DWORD),("biSizeImage",wintypes.DWORD),("biXPelsPerMeter",wintypes.LONG),("biYPelsPerMeter",wintypes.LONG),("biClrUsed",wintypes.DWORD),("biClrImportant",wintypes.DWORD)]
class B(ctypes.Structure):_fields_=[("bmiHeader",H),("bmiColors",wintypes.DWORD*3)]
def snap(w,name):
 for _ in range(2):root.update_idletasks();root.update()
 hwnd=user.GetAncestor(wintypes.HWND(int(w.winfo_id())),2);pid=wintypes.DWORD();user.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
 if pid.value!=os.getpid():raise RuntimeError("capture owner mismatch")
 rect=wintypes.RECT();user.GetClientRect(hwnd,ctypes.byref(rect));W,Hh=rect.right,rect.bottom
 dc=user.GetDC(hwnd);mem=gdi.CreateCompatibleDC(dc);bmp=gdi.CreateCompatibleBitmap(dc,W,Hh);old=gdi.SelectObject(mem,bmp)
 try:
  if not gdi.BitBlt(mem,0,0,W,Hh,dc,0,0,0x40000000|0x00CC0020):raise OSError("BitBlt")
  inf=B();inf.bmiHeader.biSize=ctypes.sizeof(H);inf.bmiHeader.biWidth=W;inf.bmiHeader.biHeight=-Hh;inf.bmiHeader.biPlanes=1;inf.bmiHeader.biBitCount=32
  raw=ctypes.create_string_buffer(W*Hh*4);n=gdi.GetDIBits(mem,bmp,0,Hh,raw,ctypes.byref(inf),0)
  if n!=Hh:raise OSError(f"DIBits {n}")
  Image.frombuffer("RGB",(W,Hh),raw,"raw","BGRX",0,1).save(OUT/name)
 finally:gdi.SelectObject(mem,old);gdi.DeleteObject(bmp);gdi.DeleteDC(mem);user.ReleaseDC(hwnd,dc)
 return {"file":name,"client_px":[W,Hh],"requested":"863x620","actual_geometry":w.winfo_geometry(),"title":w.title(),"tk_scaling":root.tk.call("tk","scaling")}
write_default_config(DATA/"config.ini");store=LocalStore(DATA/"synthetic.sqlite3");guard=SingleInstanceGuard(am.INSTANCE_MUTEX_NAME)
if not guard.acquire():raise SystemExit("STOP lock")
root=tk.Tk();app=None;rows=[]
try:
 app=am.SuperBrainApp(root,DATA,load_config(DATA),store);root.geometry("863x620+20+20");root.update()
 rows.append(snap(root,"home-863x620.png"))
 app.open_settings_center();root.update();w=app._settings_window.window;w.geometry("863x620+20+20");root.update();rows.append(snap(w,"settings-863x620.png"))
 p=w.protocol("WM_DELETE_WINDOW");root.tk.call(p);root.update()
 app.open_automation_center(tab="workspace");root.update();w=app._automation_window.window;w.geometry("863x620+20+20");root.update();rows.append(snap(w,"workspace-863x620.png"))
 p=w.protocol("WM_DELETE_WINDOW");root.tk.call(p);root.update()
 app.open_file_workspace();root.update();w=app._file_workspace.window;w.geometry("863x620+20+20");root.update();rows.append(snap(w,"file-tools-863x620.png"))
 print(json.dumps({"source_sha":"5ed9ab2ea1f173cd6ce1e2db099764628d6b2edc","display":[root.winfo_screenwidth(),root.winfo_screenheight()],"dpi_scale":"125% via GetScaleFactorForMonitor; Tk scaling separate","captures":rows},ensure_ascii=False))
finally:
 try:
  if app:app.close()
 except Exception:pass
 try:store.close()
 except Exception:pass
 guard.release()
