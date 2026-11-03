from __future__ import annotations
import ctypes, json, os, platform, sys, tempfile, time, tkinter as tk
from pathlib import Path
from ctypes import wintypes
from PIL import Image

SOURCE_SHA = "5ed9ab2ea1f173cd6ce1e2db099764628d6b2edc"
SOURCE_ROOT = Path(r"D:\codex\zd-final-uat-source-5ed9ab2-20261103-2230")
OUT = Path(r"D:\codex\zd-final-uat-evidence-20261103")
OUT.mkdir(parents=True, exist_ok=True)
RUN_ROOT = Path(tempfile.mkdtemp(prefix="zd-final-uat-", dir=str(OUT)))
DATA = RUN_ROOT / "data"
LOCAL = RUN_ROOT / "localappdata"
APPDATA = RUN_ROOT / "appdata"
TEMP = RUN_ROOT / "temp"
for p in (DATA, LOCAL, APPDATA, TEMP):
    p.mkdir(parents=True, exist_ok=True)
os.environ["LOCALAPPDATA"] = str(LOCAL)
os.environ["APPDATA"] = str(APPDATA)
os.environ["TEMP"] = str(TEMP)
os.environ["TMP"] = str(TEMP)
tempfile.tempdir = str(TEMP)
sys.path.insert(0, str(SOURCE_ROOT / "src"))

from super_brain import app as app_module
from super_brain.config import load_config, write_default_config
from super_brain.device_profile import DeviceProfileService
from super_brain.single_instance import SingleInstanceGuard
from super_brain.storage import LocalStore
from super_brain.ui_preferences import UIPreferences
from super_brain.window_gui import WindowCenterWindow

class NoSystemSampler:
    def sample(self):
        raise RuntimeError("Synthetic acceptance disables actual hardware sampling.")

def no_window_enumeration(self):
    self._listing = None
    self.status.set("合成验收：未读取本机窗口")
app_module.create_system_sampler = lambda: NoSystemSampler()
app_module.default_data_dir = lambda: DATA
app_module.SuperBrainApp._initial_scenario_advice = lambda self: None
DeviceProfileService.initialize_profile = lambda self: None
WindowCenterWindow.refresh_windows = no_window_enumeration

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
SRCCOPY = 0x00CC0020
CAPTUREBLT = 0x40000000
class BIH(ctypes.Structure):
    _fields_=[("biSize",wintypes.DWORD),("biWidth",wintypes.LONG),("biHeight",wintypes.LONG),
              ("biPlanes",wintypes.WORD),("biBitCount",wintypes.WORD),("biCompression",wintypes.DWORD),
              ("biSizeImage",wintypes.DWORD),("biXPelsPerMeter",wintypes.LONG),("biYPelsPerMeter",wintypes.LONG),
              ("biClrUsed",wintypes.DWORD),("biClrImportant",wintypes.DWORD)]
class BI(ctypes.Structure):
    _fields_=[("bmiHeader",BIH),("bmiColors",wintypes.DWORD*3)]
def hwnd_for(widget):
    raw = int(widget.winfo_id())
    hwnd = user32.GetAncestor(wintypes.HWND(raw), 2) or raw
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    if pid.value != os.getpid():
        raise RuntimeError("Capture target is not owned by this test process.")
    return int(hwnd)
def capture(widget, name, theme):
    for _ in range(3):
        root.update_idletasks()
        root.update()
    widget.deiconify()
    widget.lift()
    root.update_idletasks()
    root.update()
    hwnd = hwnd_for(widget)
    rect = wintypes.RECT()
    if not user32.GetClientRect(wintypes.HWND(hwnd), ctypes.byref(rect)):
        raise OSError("GetClientRect failed.")
    width, height = rect.right-rect.left, rect.bottom-rect.top
    if width <= 0 or height <= 0:
        raise RuntimeError(f"Non-drawable window: {width}x{height}")
    dc = user32.GetDC(wintypes.HWND(hwnd))
    if not dc: raise OSError("GetDC failed.")
    mem = gdi32.CreateCompatibleDC(dc)
    bmp = gdi32.CreateCompatibleBitmap(dc, width, height)
    old = gdi32.SelectObject(mem,bmp)
    try:
        if not gdi32.BitBlt(mem,0,0,width,height,dc,0,0,SRCCOPY|CAPTUREBLT):
            raise OSError("BitBlt failed.")
        info=BI(); info.bmiHeader.biSize=ctypes.sizeof(BIH); info.bmiHeader.biWidth=width
        info.bmiHeader.biHeight=-height; info.bmiHeader.biPlanes=1; info.bmiHeader.biBitCount=32
        info.bmiHeader.biCompression=0
        raw=ctypes.create_string_buffer(width*height*4)
        copied=gdi32.GetDIBits(mem,bmp,0,height,raw,ctypes.byref(info),0)
        if copied!=height: raise OSError(f"GetDIBits copied {copied}/{height} rows.")
        path=OUT/name
        Image.frombuffer("RGB",(width,height),raw,"raw","BGRX",0,1).save(path)
    finally:
        gdi32.SelectObject(mem,old); gdi32.DeleteObject(bmp); gdi32.DeleteDC(mem); user32.ReleaseDC(wintypes.HWND(hwnd),dc)
    dpi=int(user32.GetDpiForWindow(wintypes.HWND(hwnd))) if hasattr(user32,"GetDpiForWindow") else None
    captures.append({"file":name,"title":widget.title(),"client_px":[width,height],"tk_geometry":widget.winfo_geometry(),
                     "window_dpi_api":dpi,"theme":theme,"source_sha":SOURCE_SHA,
                     "capture":"owned Tk HWND client only; no desktop capture"})
    return path

def close_widget(widget):
    try:
        if widget.winfo_exists():
            protocol=widget.protocol("WM_DELETE_WINDOW")
            if protocol: root.tk.call(protocol)
            elif widget is not root: widget.destroy()
            root.update_idletasks(); root.update()
    except tk.TclError:
        pass

def take(name, widget, theme):
    try:
        path=capture(widget,name,theme)
        return {"file":name,"status":"CAPTURED","path":str(path)}
    except Exception as exc:
        return {"file":name,"status":"CAPTURE_FAILED","error":f"{type(exc).__name__}: {exc}"}

def set_theme(theme):
    pref=UIPreferences(theme=theme,density="standard")
    if not app._save_ui_preferences(pref):
        raise RuntimeError("Isolated UI preference save failed.")
    root.update_idletasks(); root.update()

write_default_config(DATA / "config.ini")
store=LocalStore(DATA / "synthetic.sqlite3")
guard=SingleInstanceGuard(app_module.INSTANCE_MUTEX_NAME)
if not guard.acquire():
    store.close()
    raise SystemExit("A SuperBrain instance lock exists; acceptance stopped without bypass.")
root=tk.Tk()
root.title("掌灯 · 合成数据内部验收")
root.geometry("1366x768+35+25")
app=None
captures=[]
results=[]
try:
    app=app_module.SuperBrainApp(root,DATA,load_config(DATA),store)
    root.geometry("1366x768+35+25")
    root.update_idletasks(); root.update()
    results.append(take("home-light-1366x768.png",root,"light"))
    set_theme("dark")
    results.append(take("home-dark-1366x768.png",root,"dark"))

    route_specs=[
      ("navigation",lambda:app.open_feature_navigation(),lambda:app._navigation_window.window),
      ("quick-control",lambda:app.open_quick_control_panel(),lambda:app._quick_control_panel.window),
      ("settings",lambda:app.open_settings_center(),lambda:app._settings_window.window),
      ("skills",lambda:app.open_skills_center(tab="skills"),lambda:app._skills_window),
      ("apps-permissions",lambda:app.open_skills_center(tab="apps"),lambda:app._skills_window),
      ("tasks-permissions-audit",lambda:app.open_skills_center(tab="tasks"),lambda:app._skills_window),
      ("workspace",lambda:app.open_automation_center(tab="workspace"),lambda:app._automation_window.window),
      ("favorites",lambda:app.open_automation_center(tab="favorites"),lambda:app._automation_window.window),
      ("clipboard",lambda:app.open_automation_center(tab="clipboard"),lambda:app._automation_window.window),
      ("file-tools",lambda:app.open_file_workspace(),lambda:app._file_workspace.window),
      ("running-windows",lambda:app.open_window_center(),lambda:app._window_center.window),
      ("automation-rules",lambda:app.open_automation_rules(),lambda:app._automation_rules_window.window),
      ("workflow-center",lambda:app.open_workflow_center(),lambda:app._workflow_window.window),
      ("coordination",lambda:app.open_coordination_center(),lambda:app._coordination_window.window),
      ("diagnostics",lambda:app.open_diagnostic_center(),lambda:app._diagnostics_window.window),
      ("personal-knowledge",lambda:app.open_personal_knowledge_center(),lambda:app._personal_knowledge_window.window),
      ("personal-skills",lambda:app.open_personal_skill_center(),lambda:app._personal_skill_window.window),
      ("insights",lambda:app.open_insight_center(),lambda:app._insight_window.window),
      ("scenario-suggestions",lambda:app.open_scenario_center(),lambda:app._scenario_window.window),
      ("proactive-coordination",lambda:app.open_proactive_coordination(),lambda:app._proactive_window.window),
      ("device-profile",lambda:app.open_device_profile(),lambda:app._simple_windows["device_profile"]),
      ("device-trends",lambda:app.open_trends(),lambda:app._simple_windows["device_trends"]),
      ("health-records",lambda:app.open_health_records(),lambda:app._simple_windows["health_records"]),
      ("quick-commands",lambda:app.open_quick_command_center(),lambda:app._quick_command_window.window),
    ]
    for slug, opener, getter in route_specs:
        try:
            set_theme("light")
            opener()
            root.update_idletasks(); root.update()
            widget=getter()
            if not isinstance(widget,tk.Toplevel):
                raise TypeError(f"Expected owned Toplevel, got {type(widget).__name__}")
            result=take(f"{slug}-light.png",widget,"light")
            results.append(result)
            close_widget(widget)
        except Exception as exc:
            results.append({"file":f"{slug}-light.png","status":"NOT_CAPTURED","error":f"{type(exc).__name__}: {exc}"})
            try:
                w=getter()
                if isinstance(w,tk.Toplevel): close_widget(w)
            except Exception: pass
    for slug, opener, getter in [
      ("settings-dark",lambda:app.open_settings_center(),lambda:app._settings_window.window),
      ("workspace-dark",lambda:app.open_automation_center(tab="workspace"),lambda:app._automation_window.window),
      ("file-tools-dark",lambda:app.open_file_workspace(),lambda:app._file_workspace.window),
      ("workflow-center-dark",lambda:app.open_workflow_center(),lambda:app._workflow_window.window),
      ("device-trends-dark",lambda:app.open_trends(),lambda:app._simple_windows["device_trends"]),
    ]:
        try:
            set_theme("dark")
            opener(); root.update_idletasks(); root.update()
            w=getter()
            if not isinstance(w,tk.Toplevel): raise TypeError(type(w).__name__)
            results.append(take(f"{slug}.png",w,"dark"))
            close_widget(w)
        except Exception as exc:
            results.append({"file":f"{slug}.png","status":"NOT_CAPTURED","error":f"{type(exc).__name__}: {exc}"})
            try:
                w=getter()
                if isinstance(w,tk.Toplevel): close_widget(w)
            except Exception: pass

    metadata={
      "product_source_sha":SOURCE_SHA,
      "pr_head": "9ace3afd27a652eae3cbe110e557f3fb97fb1de6 (docs-only descendant; product files unchanged)",
      "source_verification":"base archive 05757caca69c8e86ced627250c488fac116b4138 plus 12/12 changed product/test blobs matched GitHub commit 5ed9ab2ea1f173cd6ce1e2db099764628d6b2edc using git hash-object --no-filters",
      "environment":{"os_platform":platform.platform(),"windows_build":sys.getwindowsversion().build,
                     "python":sys.version,"python_bits":ctypes.sizeof(ctypes.c_void_p)*8,
                     "tk":root.tk.call("info","patchlevel"),"screen_pixels":[root.winfo_screenwidth(),root.winfo_screenheight()],
                     "root_tk_scaling":root.tk.call("tk","scaling")},
      "display_scope":"current Codex desktop session; Windows system 100/125/150 percent DPI modes were not changed or certified",
      "data_scope":"synthetic LocalStore/config/preferences and empty services in unique D:\\codex evidence temp; hardware sampling, OS-window enumeration and external launches disabled",
      "data_root":str(DATA),
      "default_user_data_access":"not used; SuperBrainApp received explicit isolated data_dir",
      "capture_scope":"real Tk/ttk owned-window client pixels only; window IDs/PIDs not stored",
      "captures":captures,
      "results":results
    }
    (OUT/"capture-meta.json").write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"output":str(OUT),"data_root":str(DATA),"captured":sum(1 for x in results if x.get("status")=="CAPTURED"),
                      "not_captured":[x for x in results if x.get("status")!="CAPTURED"],"environment":metadata["environment"]},ensure_ascii=False))
finally:
    try:
        if app is not None: app.close()
        elif root.winfo_exists(): root.destroy()
    except Exception: pass
    try: store.close()
    except Exception: pass
    guard.release()
