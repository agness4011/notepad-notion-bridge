"""Notepad–Notion Bridge. Run locally; Python 3.10+ with tkinter."""
import os, sys, json, ctypes, queue, threading, subprocess, pathlib, base64
from ctypes import wintypes as W
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import webbrowser
from urllib.parse import urlparse
from memo_core import *
from windows_capture import copy_notepad,CaptureError,ClipboardBackupError

APP = pathlib.Path(__file__).resolve().parent
LOCAL = pathlib.Path(os.environ.get("LOCALAPPDATA", str(pathlib.Path.home()))) / "Notepad-Notion-Bridge"
CFG = LOCAL / "config.json"
HISTORY = LOCAL / "sent.json"
CAPTURE_CFG = LOCAL / "capture.json"

def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    os.replace(temp,path)

def read_json(path, default):
    try: return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError): return default

def dpapi(data, encrypt):
    class BLOB(ctypes.Structure):
        _fields_=[("cbData",W.DWORD),("pbData",ctypes.POINTER(ctypes.c_ubyte))]
    buf=(ctypes.c_ubyte*len(data)).from_buffer_copy(data)
    inp=BLOB(len(data),buf); out=BLOB()
    crypt=ctypes.WinDLL("crypt32",use_last_error=True)
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.LocalFree.argtypes=[ctypes.c_void_p]; kernel.LocalFree.restype=ctypes.c_void_p
    fn=crypt.CryptProtectData if encrypt else crypt.CryptUnprotectData
    # Null entropy/description, no UI; defaults to protecting under current Windows user.
    fn.argtypes=[ctypes.POINTER(BLOB),ctypes.c_void_p,ctypes.POINTER(BLOB),ctypes.c_void_p,ctypes.c_void_p,W.DWORD,ctypes.POINTER(BLOB)]
    fn.restype=W.BOOL
    if not fn(ctypes.byref(inp),None,None,None,None,1,ctypes.byref(out)):
        raise OSError("Windows 암호화 저장소에 접근할 수 없습니다.")
    try: return ctypes.string_at(out.pbData,out.cbData)
    finally: kernel.LocalFree(out.pbData)

def save_config(token, target):
    write_json(CFG,{"target":target,"token_dpapi":base64.b64encode(dpapi(token.encode(),True)).decode()})

def load_config():
    c=read_json(CFG,{})
    if not c or "target" not in c: return DEFAULT_DB,""
    try: token=dpapi(base64.b64decode(c["token_dpapi"]),False).decode()
    except (KeyError, ValueError, OSError): token=""
    return c["target"],token

class Hotkeys:
    def __init__(self, events):
        self.events=events
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.tid=0
        self.thread.start()
    def run(self):
        user=ctypes.WinDLL("user32",use_last_error=True)
        kernel=ctypes.WinDLL("kernel32",use_last_error=True)
        user.GetForegroundWindow.restype=W.HWND
        user.GetWindowThreadProcessId.argtypes=[W.HWND,ctypes.POINTER(W.DWORD)]
        user.GetWindowThreadProcessId.restype=W.DWORD
        user.RegisterHotKey.argtypes=[W.HWND,ctypes.c_int,W.UINT,W.UINT]
        user.RegisterHotKey.restype=W.BOOL
        user.UnregisterHotKey.argtypes=[W.HWND,ctypes.c_int]
        kernel.GetCurrentThreadId.restype=W.DWORD
        kernel.OpenProcess.argtypes=[W.DWORD,W.BOOL,W.DWORD];kernel.OpenProcess.restype=W.HANDLE
        kernel.QueryFullProcessImageNameW.argtypes=[W.HANDLE,W.DWORD,W.LPWSTR,ctypes.POINTER(W.DWORD)]
        kernel.QueryFullProcessImageNameW.restype=W.BOOL
        kernel.CloseHandle.argtypes=[W.HANDLE]
        user.GetMessageW.argtypes=[ctypes.POINTER(W.MSG),W.HWND,W.UINT,W.UINT];user.GetMessageW.restype=ctypes.c_int
        user.PeekMessageW.argtypes=[ctypes.POINTER(W.MSG),W.HWND,W.UINT,W.UINT,W.UINT]
        self.tid=kernel.GetCurrentThreadId()
        msg=W.MSG()
        user.PeekMessageW(ctypes.byref(msg),None,0,0,0)
        bound=[]
        # Ctrl+Alt+N: selection; Ctrl+Alt+M: current document. MOD_NOREPEAT.
        for i,vk in [(1,0x4E),(2,0x4D)]:
            if user.RegisterHotKey(None,i,0x4000|0x0002|0x0001,vk): bound.append(i)
        if len(bound)!=2: self.events.put(("warning","단축키 일부가 다른 앱에 사용 중입니다. 해당 앱을 종료한 후 다시 시작하거나 직접 붙여넣기를 사용하세요."))
        try:
            while user.GetMessageW(ctypes.byref(msg),None,0,0)>0:
                if msg.message!=0x0312: continue
                hwnd=user.GetForegroundWindow()
                pid=W.DWORD()
                user.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
                h=kernel.OpenProcess(0x1000,False,pid.value)
                if not h: continue
                try:
                    buf=ctypes.create_unicode_buffer(32768); n=W.DWORD(len(buf))
                    if not kernel.QueryFullProcessImageNameW(h,0,buf,ctypes.byref(n)): continue
                    if pathlib.PureWindowsPath(buf.value).name.casefold()!="notepad.exe": continue
                finally: kernel.CloseHandle(h)
                self.events.put(("capture",(int(hwnd),"selection" if msg.wParam==1 else "document")))
        finally:
            for i in bound: user.UnregisterHotKey(None,i)
    def close(self):
        if self.tid:
            user=ctypes.WinDLL("user32",use_last_error=True)
            user.PostThreadMessageW(self.tid,0x0012,0,0)

def capture(hwnd,mode):
    ps=pathlib.Path(os.environ["SystemRoot"])/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
    # Run the bundled helper without changing the system execution policy.
    script=(APP/"read_notepad.ps1").read_text(encoding="utf-8")
    command="& {\n"+script+"\n} -WindowHandle "+str(int(hwnd))+" -Mode "+mode
    encoded=base64.b64encode(command.encode("utf-16-le")).decode("ascii")
    p=subprocess.run([str(ps),"-NoProfile","-NonInteractive","-EncodedCommand",encoded],
      stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=10,creationflags=subprocess.CREATE_NO_WINDOW)
    if p.returncode!=0: raise ValueError("메모장 본문에 커서를 두거나 내용을 선택하세요. 계속 안 되면 Ctrl+C 후 직접 붙여넣기를 사용하세요.")
    text=p.stdout.decode("utf-8").replace("\r\n","\n")
    if not text.strip(): raise ValueError("선택된 메모가 없습니다.")
    return text

class App:
    def __init__(self, root):
        self.root=root; self.events=queue.Queue(); self.busy=False; self.preview=None;self.allow_replace_once=False
        self.target,self.token=load_config(); self.schema=None
        root.title("Notepad–Notion Bridge · 메모 보내기 v1.1");root.geometry("600x375")
        root.minsize(540,335)
        wrap=ttk.Frame(root,padding=22);wrap.pack(fill="both",expand=True)
        ttk.Label(wrap,text="Notepad–Notion Bridge",font=("Segoe UI",21,"bold")).pack(anchor="w")
        ttk.Label(wrap,text="Windows 메모장 → 통합 메모",font=("맑은 고딕",12)).pack(anchor="w",pady=(0,15))
        ttk.Label(wrap,text="Ctrl + Alt + N   선택한 텍스트\nCtrl + Alt + M   현재 메모장 탭 전체\n메모장에서 직접 단축키를 누르세요.",justify="left").pack(anchor="w")
        self.state=tk.StringVar(value="Notion 연결 설정 필요" if not self.token else "설정 저장됨 · 등록할 때 연결 확인")
        ttk.Label(wrap,textvariable=self.state,wraplength=480).pack(anchor="w",pady=12)
        buttons=ttk.Frame(wrap); buttons.pack(anchor="w")
        ttk.Button(buttons,text="Notion 연결 / Connect",command=self.settings).pack(side="left",padx=(0,6))
        ttk.Button(buttons,text="직접 붙여넣기 / Paste",command=self.manual).pack(side="left",padx=(0,6))
        ttk.Button(buttons,text="Inbox 열기 / Open",command=self.open_inbox).pack(side="left")
        self.copy_mode=tk.BooleanVar(value=bool(read_json(CAPTURE_CFG,{}).get("enabled",False)))
        ttk.Checkbutton(wrap,text="Ctrl+C 호환 모드 / Compatibility mode",variable=self.copy_mode,command=self.save_capture_mode).pack(anchor="w",pady=(12,0))
        ttk.Label(wrap,text="호환 모드는 단축키를 누를 때만 복사합니다.\nWindows 클립보드 기록·동기화에 선택 내용이 남을 수 있습니다.",justify="left").pack(anchor="w",pady=(3,0))
        ttk.Label(wrap,text="이 창을 최소화한 뒤 사용하세요. 종료하면 단축키도 해제됩니다.").pack(anchor="w",pady=(10,0))
        # Obtain the actual Windows HWND from the main UI thread.
        root.update_idletasks()
        self.bridge_hwnd=int(root.winfo_id())
        self.hotkeys=Hotkeys(self.events)
        root.protocol("WM_DELETE_WINDOW",self.close)
        root.after(80,self.poll)
    def open_inbox(self):
        if not self.target:
            messagebox.showinfo("Notion / 연결 필요","Set up a Notion database first. 먼저 Notion 연결을 설정하세요.",parent=self.root);return
        u=urlparse(self.target)
        if u.scheme=="https" and u.hostname in ("notion.so","www.notion.so","notion.com","www.notion.com","app.notion.com"):
            webbrowser.open(self.target)
        else:
            try: webbrowser.open("https://www.notion.so/"+validate_id(self.target).replace("-",""))
            except ValueError: messagebox.showinfo("Notion","Please enter a valid database link.",parent=self.root)

    def save_capture_mode(self):
        try: write_json(CAPTURE_CFG,{"enabled":bool(self.copy_mode.get())})
        except OSError: self.state.set("호환 모드 설정은 이번 실행에만 적용됩니다.")
    def close(self):
        if self.busy and not messagebox.askyesno("종료","작업 진행 중입니다. 종료할까요?",parent=self.root): return
        self.hotkeys.close();self.root.destroy()
    def poll(self):
        try:
            while True:
                kind,payload=self.events.get_nowait()
                if kind=="warning": self.state.set(payload)
                elif kind=="capture":
                    if self.busy or self.preview is not None: continue
                    self.busy=True
                    replace=self.allow_replace_once
                    self.allow_replace_once=False
                    threading.Thread(target=self.capture_worker,args=(*payload,bool(self.copy_mode.get()),self.bridge_hwnd,replace),daemon=True).start()
                elif kind=="note":
                    self.busy=False;self.show_preview(payload)
                elif kind=="backup_error":
                    self.busy=False;self.root.deiconify();self.state.set(payload)
                    if messagebox.askyesno("기존 클립보드 보호",payload+"\n\n다음 한 번의 단축키에서 클립보드를 새 메모로 교체해도 될까요? 이전 복사 내용은 사라질 수 있습니다. 허용 후 메모장에 돌아가 다시 단축키를 누르세요.",parent=self.root):
                        self.allow_replace_once=True
                elif kind=="capture_error":
                    self.busy=False
                    self.state.set(payload)
                    self.root.deiconify()
                    if not self.copy_mode.get():
                        if messagebox.askyesno("호환 모드 사용","메모장의 접근성 기능으로 선택 영역을 읽지 못했습니다. Ctrl+C 호환 모드를 사용할까요?\n\nWindows 클립보드 기록 또는 장치 간 동기화에 선택된 내용이 남을 수 있습니다. 민감정보가 담긴 메모는 사용하지 마세요.\n\n허용 후 메모장에 돌아가 단축키를 다시 누르세요.",parent=self.root):
                            self.copy_mode.set(True);self.save_capture_mode()
                    else: messagebox.showinfo("확인 필요",payload,parent=self.root)
                elif kind=="settings_ok":
                    target,token,schema=payload
                    self.busy=False
                    try:
                        save_config(token,target)
                    except OSError:
                        messagebox.showwarning("저장 실패","연결은 확인했지만 토큰을 암호화 저장하지 못했습니다.",parent=self.root)
                    self.target=target;self.token=token;self.schema=schema
                    self.state.set("Notion 연결 확인 완료")
                    messagebox.showinfo("연결됨","통합 메모 데이터베이스의 속성을 읽었습니다. 메모는 아직 전송하지 않았습니다.",parent=self.root)
                elif kind=="settings_error":
                    self.busy=False;self.state.set(payload);messagebox.showerror("연결 실패",payload,parent=self.root)
                elif kind=="submit_ready":
                    self.finish_submit_preview(*payload)
                elif kind=="submit_done":
                    self.busy=False
                    url,bodyhash=payload
                    h=read_json(HISTORY,{})
                    h[bodyhash]=url
                    try: write_json(HISTORY,h)
                    except OSError: pass
                    if self.preview: self.preview.destroy();self.preview=None
                    self.root.deiconify()
                    self.state.set("등록 완료")
                    if messagebox.askyesno("등록 완료","Notion에 새 메모를 등록했습니다. 열어볼까요?",parent=self.root):
                        if url.startswith(("https://www.notion.so/","https://www.notion.com/","https://app.notion.com/")): webbrowser.open(url)
                elif kind=="submit_error":
                    self.busy=False
                    if self.preview: self.submit_button.state(["!disabled"])
                    messagebox.showerror("등록 실패",payload,parent=self.preview or self.root)
        except queue.Empty: pass
        self.root.after(80,self.poll)
    def capture_worker(self,hwnd,mode,copy_mode,bridge_hwnd,allow_replace):
        try:
            value=copy_notepad(hwnd,mode,bridge_hwnd,allow_replace) if copy_mode else capture(hwnd,mode)
            self.events.put(("note",value))
        except ClipboardBackupError as e:
            self.events.put(("backup_error",str(e)))
        except CaptureError as e:
            self.events.put(("capture_error",str(e)))
        except (OSError,ValueError,subprocess.SubprocessError):
            self.events.put(("capture_error","메모장 선택 영역을 읽을 수 없습니다. 본문에 포커스를 둔 뒤 다시 시도하거나 Ctrl+C 후 직접 붙여넣기를 사용하세요."))
    def settings(self):
        if self.busy or self.preview: return
        target=simpledialog.askstring("Notion 설정","통합 메모 Inbox 데이터베이스 링크 또는 data_source ID",initialvalue=self.target,parent=self.root)
        if not target: return
        token=simpledialog.askstring("Notion 설정","Notion 내부 연결 토큰을 입력하세요.\n이 PC의 Windows 암호화 저장소에만 저장됩니다.",show="*",parent=self.root)
        if token is None: return
        token=token.strip() or self.token
        if "\r" in token or "\n" in token:
            messagebox.showerror("토큰 확인","토큰은 한 줄이어야 합니다.",parent=self.root);return
        if not token: return
        self.busy=True; self.state.set("데이터베이스 연결 확인 중…")
        def worker():
            try: self.events.put(("settings_ok",(target,token,Notion(token).schema(target))))
            except (NotionError,ValueError) as e:self.events.put(("settings_error",str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def manual(self):
        if self.busy or self.preview: return
        # Only an explicit click reads clipboard; never watch the clipboard.
        try: value=self.root.clipboard_get()
        except tk.TclError: value=""
        self.show_preview(value)
    def show_preview(self,text):
        if self.preview: return
        title,cat,projects=classify(text)
        win=tk.Toplevel(self.root);self.preview=win
        win.title("Notepad–Notion Bridge · 보내기 전 확인");win.geometry("650x540")
        win.transient(self.root if self.root.state()=="normal" else None)
        f=ttk.Frame(win,padding=16);f.pack(fill="both",expand=True)
        ttk.Label(f,text="보낼 제목과 분류를 확인하세요",font=("맑은 고딕",13,"bold")).pack(anchor="w")
        self.title=tk.StringVar(value=title)
        ttk.Label(f,text="제목").pack(anchor="w",pady=(10,0));ttk.Entry(f,textvariable=self.title).pack(fill="x")
        ttk.Label(f,text="분류").pack(anchor="w",pady=(8,0))
        self.category=tk.StringVar(value=cat)
        self.category_box=ttk.Combobox(f,textvariable=self.category,values=list(CATEGORIES),state="readonly")
        self.category_box.pack(fill="x")
        self.metadata=tk.StringVar(value="관련 프로젝트: "+(", ".join(projects) or "없음"))
        ttk.Label(f,textvariable=self.metadata).pack(anchor="w",pady=5)
        ttk.Label(f,text="본문 · 필요하면 민감정보를 삭제하세요 (원본 메모장에는 반영되지 않음)").pack(anchor="w")
        self.body=tk.Text(f,wrap="word",height=13,font=("맑은 고딕",10),undo=True);self.body.pack(fill="both",expand=True)
        self.body.insert("1.0",text)
        self.safety=tk.StringVar()
        ttk.Label(f,textvariable=self.safety,foreground="#a33c17",wraplength=600).pack(anchor="w",pady=5)
        def check(_=None):
            draft=self.body.get("1.0","end-1c"); bad=sensitive(self.title.get()+"\n"+draft)
            self.safety.set("민감정보 의심: "+", ".join(bad)+" (등록 차단)" if bad else "수동 검토 필요: 탐지 규칙이 모든 개인정보를 찾아내는 것은 아닙니다.")
            if not self.busy:
                self.submit_button.state(["disabled" if bad or not draft.strip() or not self.title.get().strip() else "!disabled"])
        self.body.bind("<KeyRelease>",check);self.title.trace_add("write",lambda *_:check())
        bar=ttk.Frame(f);bar.pack(fill="x")
        ttk.Button(bar,text="분류 다시 계산",command=lambda:self.reclassify()).pack(side="left")
        self.submit_button=ttk.Button(bar,text="Notion에 등록 / Save",command=self.submit)
        self.submit_button.pack(side="right")
        def close():
            if self.busy: return
            win.destroy();self.preview=None
        ttk.Button(bar,text="취소",command=close).pack(side="right",padx=6)
        win.protocol("WM_DELETE_WINDOW",close)
        check()
        win.lift();win.attributes("-topmost",True);win.after(250,lambda:win.attributes("-topmost",False)); self.body.focus_set()
    def reclassify(self):
        title,cat,projects=classify(self.body.get("1.0","end-1c"))
        self.category.set(cat); self.title.set(title)
        self.metadata.set("관련 프로젝트: "+(", ".join(projects) or "없음"))
    def submit(self):
        if self.busy:return
        if not self.token:
            messagebox.showwarning("설정 필요","먼저 메인 창에서 Notion 연결 설정을 완료하세요. 메모 원본은 메모장에 그대로 남아 있습니다.",parent=self.preview);return
        title=self.title.get();cat=self.category.get();body=self.body.get("1.0","end-1c")
        if sensitive(title+"\n"+body):
            messagebox.showwarning("민감정보 차단","민감정보로 의심되는 부분을 제거하세요.",parent=self.preview);return
        if not title.strip() or not body.strip(): return
        _,_,projects=classify(body); bodyhash=note_id(body)
        if bodyhash in read_json(HISTORY,{}):
            if not messagebox.askyesno("중복 등록 확인","이미 이 도구로 동일 내용이 등록됐습니다. 그래도 새 페이지로 등록할까요?",parent=self.preview):return
        self.busy=True; self.submit_button.state(["disabled"])
        def worker():
            try:
                schema=Notion(self.token).schema(self.target)
                self.schema=schema
                self.events.put(("submit_ready",(build_payload(schema,title,cat,projects,body),bodyhash,cat,body,title,projects)))
            except (NotionError,ValueError) as e:self.events.put(("submit_error",str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def finish_submit_preview(self,result,bodyhash,category,body,title,projects):
        (payload,warnings)=result
        if warnings:
            # If an existing category field has different labels, offer the actual options.
            key,p=category_prop(self.schema); choices=options(p)
            if choices:
                modal=tk.Toplevel(self.preview);modal.title("Notion 분류 연결");modal.transient(self.preview);modal.grab_set()
                ttk.Label(modal,text="Notion의 실제 분류 옵션을 선택하세요:",padding=12).pack()
                v=tk.StringVar(value=choices[0]);ttk.Combobox(modal,textvariable=v,values=choices,state="readonly",width=35).pack(padx=12,pady=4)
                selected=[]
                def accept(): selected.append(v.get());modal.destroy()
                ttk.Button(modal,text="선택",command=accept).pack(pady=12)
                self.root.wait_window(modal)
                if not selected:
                    self.busy=False;self.submit_button.state(["!disabled"]);return
                payload,warnings=build_payload(self.schema,title,category,projects,body,selected[0])
            elif not messagebox.askyesno("분류 확인","\n".join(warnings)+"\n이대로 등록할까요?",parent=self.preview):
                self.busy=False;self.submit_button.state(["!disabled"]);return
        def worker():
            try:
                page=Notion(self.token).request("pages",payload)
                if not page.get("id") or page.get("object")!="page":
                    raise NotionError("응답에서 생성된 페이지를 확인하지 못했습니다. Inbox를 확인하세요.")
                self.events.put(("submit_done",(page.get("url",""),bodyhash)))
            except (NotionError,ValueError) as e:self.events.put(("submit_error",str(e)))
        threading.Thread(target=worker,daemon=True).start()

def main():
    if sys.platform!="win32": raise SystemExit("Windows에서 실행하세요.")
    root=tk.Tk()
    App(root)
    root.mainloop()
if __name__=="__main__": main()
