import ctypes,json,os,sys,tempfile,threading,time,tkinter as tk
from pathlib import Path
from ctypes import wintypes
from PIL import Image
ROOT=Path(r"D:\codex\zd-final-uat-source-5ed9ab2-20261103-2230");OUT=Path(r"D:\codex\zd-final-uat-evidence-20261103")
TMP=Path(tempfile.mkdtemp(prefix="zd-modal-",dir=str(OUT)));DATA=TMP/"data";DATA.mkdir()
for k in ("LOCALAPPDATA","APPDATA","TEMP","TMP"):
 p=TMP/k.lower();p.mkdir(exist_ok=True);os.environ[k]=str(p)
tempfile.tempdir=os.environ["TEMP"];sys.path.insert(0,str(ROOT/"src"))
from super_brain import app as am
from super_brain.config import load_config,write_default_config
from super_brain.device_profile import DeviceProfileService
from super_brain.single_instance import SingleInstanceGuard
from super_brain.storage import LocalStore
from super_brain.ui_preferences import UIPreferences
from super_brain.window_gui import WindowCenterWindow
class NoSample:
 def sample(self):raise RuntimeError("sampling disabled")
def no_windows(self):self._listing=None;self.status.set("合成验收：未读取本机窗口")
am.create_system_sampler=lambda:NoSample();am.default_data_dir=lambda:DATA
am.SuperBrainApp._initial_scenario_advice=lambda self:None
DeviceProfileService.initialize_profile=lambda self:None
WindowCenterWindow.refresh_windows=no_windows
write_default_config(DATA/"config.ini");store=LocalStore(DATA/"synthetic.sqlite3");guard=SingleInstanceGuard(am.INSTANCE_MUTEX_NAME)
if not guard.acquire():raise SystemExit("STOP: instance lock exists")
root=tk.Tk();root.geometry("900x620+50+50");app=None;captured=[];errors=[]
u=ctypes.windll.user32;g=ctypes.windll.gdi32;WM_COMMAND=0x0111;IDNO=7
class BIH(ctypes.Structure):
 _fields_=[("biSize",wintypes.DWORD),("biWidth",wintypes.LONG),("biHeight",wintypes.LONG),("biPlanes",wintypes.WORD),("biBitCount",wintypes.WORD),("biCompression",wintypes.DWORD),("biSizeImage",wintypes.DWORD),("biXPelsPerMeter",wintypes.LONG),("biYPelsPerMeter",wintypes.LONG),("biClrUsed",wintypes.DWORD),("biClrImportant",wintypes.DWORD)]
class BI(ctypes.Structure):_fields_=[("bmiHeader",BIH),("bmiColors",wintypes.DWORD*3)]
def save_hwnd(hwnd,path):
 rect=wintypes.RECT();u.GetWindowRect(wintypes.HWND(hwnd),ctypes.byref(rect));w,h=rect.right-rect.left,rect.bottom-rect.top
 dc=u.GetWindowDC(wintypes.HWND(hwnd));mem=g.CreateCompatibleDC(dc);bmp=g.CreateCompatibleBitmap(dc,w,h);old=g.SelectObject(mem,bmp)
 try:
  if not g.BitBlt(mem,0,0,w,h,dc,0,0,0x00CC0020|0x40000000):raise OSError("BitBlt")
  info=BI();info.bmiHeader.biSize=ctypes.sizeof(BIH);info.bmiHeader.biWidth=w;info.bmiHeader.biHeight=-h;info.bmiHeader.biPlanes=1;info.bmiHeader.biBitCount=32;info.bmiHeader.biCompression=0
  buf=ctypes.create_string_buffer(w*h*4);n=g.GetDIBits(mem,bmp,0,h,buf,ctypes.byref(info),0)
  if n!=h:raise OSError(f"GetDIBits {n}/{h}")
  Image.frombuffer("RGB",(w,h),buf,"raw","BGRX",0,1).save(path)
 finally:
  g.SelectObject(mem,old);g.DeleteObject(bmp);g.DeleteDC(mem);u.ReleaseDC(wintypes.HWND(hwnd),dc)
 return [w,h]
def cancel_dialog():
 ctype=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
 for _ in range(120):
  found=[]
  def visit(hwnd,_):
   if not u.IsWindowVisible(hwnd):return True
   pid=wintypes.DWORD();u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
   if pid.value==os.getpid():
    n=u.GetWindowTextLengthW(hwnd);buf=ctypes.create_unicode_buffer(n+1);u.GetWindowTextW(hwnd,buf,n+1)
    if buf.value=="恢复界面默认设置":found.append(int(hwnd))
   return True
  cb=ctype(visit);u.EnumWindows(cb,0)
  if found:
   hwnd=found[0]
   try: size=save_hwnd(hwnd,OUT/"dialog-reset-confirmation-cancelled.png");captured.append({"title":"恢复界面默认设置","pixels":size})
   except Exception as e:errors.append("capture: "+repr(e))
   u.SendMessageW(wintypes.HWND(hwnd),WM_COMMAND,IDNO,0)
   return
  time.sleep(.05)
 errors.append("confirmation dialog was not located within 6 seconds")
try:
 app=am.SuperBrainApp(root,DATA,load_config(DATA),store);root.update_idletasks();root.update()
 app._save_ui_preferences(UIPreferences(theme="dark",density="compact"))
 before=app.ui_preferences
 app.open_settings_center();root.update_idletasks();root.update()
 worker=threading.Thread(target=cancel_dialog,daemon=True);worker.start()
 app._settings_window.reset_preferences()
 worker.join(2)
 after=app.ui_preferences
 print(json.dumps({"source_sha":"5ed9ab2ea1f173cd6ce1e2db099764628d6b2edc","dialog_captured":captured,"errors":errors,"cancel_kept_preferences":before==after,"theme_before_after":[before.theme,after.theme],"density_before_after":[before.density,after.density],"data_scope":"synthetic isolated preferences/database"},ensure_ascii=False))
finally:
 try:
  if app is not None:app.close()
  root.update()
 except Exception:pass
 try:store.close()
 except Exception:pass
 guard.release()
