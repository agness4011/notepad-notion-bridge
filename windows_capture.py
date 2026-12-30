"""Explicit hotkey-triggered Windows copy fallback; never monitors the clipboard.
It preserves previous clipboard text formats where possible. Complex clipboard
objects are not overwritten. Windows clipboard history/sync may retain copies.
"""
import ctypes as C
from ctypes import wintypes as W
import time

# Pointer-sized Windows message/input fields, on both 32- and 64-bit Python.
UPTR = C.c_size_t
class MOUSEINPUT(C.Structure):
    _fields_=[("dx",W.LONG),("dy",W.LONG),("mouseData",W.DWORD),("dwFlags",W.DWORD),("time",W.DWORD),("dwExtraInfo",UPTR)]
class KEYBDINPUT(C.Structure):
    _fields_=[("wVk",W.WORD),("wScan",W.WORD),("dwFlags",W.DWORD),("time",W.DWORD),("dwExtraInfo",UPTR)]
class HARDWAREINPUT(C.Structure):
    _fields_=[("uMsg",W.DWORD),("wParamL",W.WORD),("wParamH",W.WORD)]
class InputUnion(C.Union):
    _fields_=[("mi",MOUSEINPUT),("ki",KEYBDINPUT),("hi",HARDWAREINPUT)]
class INPUT(C.Structure):
    _fields_=[("type",W.DWORD),("u",InputUnion)]

def keystroke(vk):
    """A Ctrl+key chord: press Ctrl/key then release in reverse order."""
    return (INPUT*4)(*[INPUT(1,InputUnion(ki=KEYBDINPUT(key,0,flags,0,0)))
        for key,flags in ((0x11,0),(vk,0),(vk,2),(0x11,2))])

class CaptureError(Exception): pass
class ClipboardBackupError(CaptureError): pass

class WinCopy:
    def __init__(self, owner):
        self.owner=owner
        self.u=C.WinDLL("user32",use_last_error=True); self.k=C.WinDLL("kernel32",use_last_error=True)
        definitions=[
          (self.u,"GetForegroundWindow",[],W.HWND),
          (self.u,"GetWindowThreadProcessId",[W.HWND,C.POINTER(W.DWORD)],W.DWORD),
          (self.u,"GetAsyncKeyState",[C.c_int],C.c_short),
          (self.u,"SendInput",[W.UINT,C.POINTER(INPUT),C.c_int],W.UINT),
          (self.u,"GetClipboardSequenceNumber",[],W.DWORD),
          (self.u,"GetClipboardOwner",[],W.HWND),
          (self.u,"OpenClipboard",[W.HWND],W.BOOL),
          (self.u,"CloseClipboard",[],W.BOOL),
          (self.u,"EnumClipboardFormats",[W.UINT],W.UINT),
          (self.u,"GetClipboardFormatNameW",[W.UINT,W.LPWSTR,C.c_int],C.c_int),
          (self.u,"IsClipboardFormatAvailable",[W.UINT],W.BOOL),
          (self.u,"GetClipboardData",[W.UINT],W.HANDLE),
          (self.u,"EmptyClipboard",[],W.BOOL),
          (self.u,"SetClipboardData",[W.UINT,W.HANDLE],W.HANDLE),
          (self.k,"GlobalSize",[W.HANDLE],C.c_size_t),
          (self.k,"GlobalLock",[W.HANDLE],C.c_void_p),
          (self.k,"GlobalUnlock",[W.HANDLE],W.BOOL),
          (self.k,"GlobalAlloc",[W.UINT,C.c_size_t],W.HANDLE),
          (self.k,"GlobalFree",[W.HANDLE],W.HANDLE),
        ]
        for dll,name,args,ret in definitions:
            f=getattr(dll,name);f.argtypes=args;f.restype=ret
    def ensure_foreground(self, hwnd):
        if self.u.GetForegroundWindow()!=hwnd:
            raise CaptureError("메모장 포커스가 바뀌었습니다. 다시 메모장에 커서를 두고 단축키를 눌러 주세요.")
    def pid(self,hwnd):
        result=W.DWORD()
        if hwnd: self.u.GetWindowThreadProcessId(hwnd,C.byref(result))
        return result.value
    def open(self):
        deadline=time.monotonic()+0.8
        while not self.u.OpenClipboard(self.owner):
            if time.monotonic()>deadline: raise CaptureError("다른 프로그램이 클립보드를 사용 중입니다. 잠시 후 다시 시도하세요.")
            time.sleep(.025)
    def bytes_of(self, fmt, max_bytes=4*1024*1024):
        handle=self.u.GetClipboardData(fmt)
        if not handle: raise CaptureError("클립보드 데이터를 읽지 못했습니다.")
        size=self.k.GlobalSize(handle)
        if not size or size>max_bytes: raise CaptureError("클립보드 데이터가 너무 크거나 지원되지 않는 형식입니다.")
        addr=self.k.GlobalLock(handle)
        if not addr: raise CaptureError("클립보드 데이터를 읽지 못했습니다.")
        try: return C.string_at(addr,size)
        finally: self.k.GlobalUnlock(handle)
    def format_name(self,fmt):
        name=C.create_unicode_buffer(256)
        count=self.u.GetClipboardFormatNameW(fmt,name,len(name))
        return name.value if count else ""
    def backup(self):
        """Read restorable data only, without logging or persisting it."""
        self.open()
        try:
            formats={}; fmt=0
            while True:
                C.set_last_error(0)
                fmt=self.u.EnumClipboardFormats(fmt)
                if not fmt:
                    if C.get_last_error(): raise CaptureError("기존 클립보드 형식을 확인하지 못했습니다.")
                    break
                # handle-backed images/files/custom formats are deliberately refused.
                if fmt not in (1,7,13,16) and self.format_name(fmt) not in ("HTML Format","Rich Text Format","Rich Text Format Without Objects","CanIncludeInClipboardHistory","CanUploadToCloudClipboard","ExcludeClipboardContentFromMonitorProcessing"):
                    raise ClipboardBackupError("기존 클립보드에 특수 데이터가 있어 원본을 안전하게 복원할 수 없습니다.")
                try: formats[fmt]=self.bytes_of(fmt)
                except CaptureError as e: raise ClipboardBackupError(str(e)) from None
                if sum(map(len,formats.values()))>8*1024*1024:
                    raise ClipboardBackupError("기존 클립보드가 너무 커 안전하게 복원할 수 없습니다.")
            return formats,self.u.GetClipboardSequenceNumber()
        finally: self.u.CloseClipboard()
    def restore_locked(self,formats):
        """Clipboard is open. Pre-allocate before clearing so failures are safe."""
        handles={}
        try:
            for fmt,data in formats.items():
                h=self.k.GlobalAlloc(0x0002,len(data)) # GMEM_MOVEABLE
                if not h: raise CaptureError("기존 클립보드를 복원할 메모리가 부족합니다.")
                handles[fmt]=h
                addr=self.k.GlobalLock(h)
                if not addr: raise CaptureError("기존 클립보드를 복원하지 못했습니다.")
                try: C.memmove(addr,data,len(data))
                finally: self.k.GlobalUnlock(h)
            if not self.u.EmptyClipboard(): raise CaptureError("기존 클립보드를 복원하지 못했습니다.")
            for fmt in list(handles):
                if not self.u.SetClipboardData(fmt,handles[fmt]): raise CaptureError("이전 클립보드 일부를 복원하지 못했습니다.")
                del handles[fmt] # Windows owns it now.
        finally:
            for h in handles.values(): self.k.GlobalFree(h)
    def chord(self,hwnd,vk):
        self.ensure_foreground(hwnd)
        keys=keystroke(vk)
        if self.u.SendInput(len(keys),keys,C.sizeof(INPUT))!=len(keys):
            # Release keys in case the send was partial.
            ups=(INPUT*2)(keys[2],keys[3])
            self.u.SendInput(2,ups,C.sizeof(INPUT))
            raise CaptureError("Windows가 자동 복사 키 입력을 허용하지 않았습니다.")
    def capture(self,hwnd,mode,allow_replace=False):
        self.ensure_foreground(hwnd)
        deadline=time.monotonic()+2
        # The user's Ctrl+Alt hotkey chord must be fully released first.
        while any(self.u.GetAsyncKeyState(key)&0x8000 for key in (0x10,0x11,0x12,0x4E,0x4D)):
            if time.monotonic()>deadline: raise CaptureError("단축키를 놓은 후 다시 시도하세요.")
            self.ensure_foreground(hwnd);time.sleep(.025)
        expected_pid=self.pid(hwnd)
        if not expected_pid: raise CaptureError("메모장 창을 확인하지 못했습니다.")
        try:
            old,seq=self.backup()
        except ClipboardBackupError:
            if not allow_replace: raise
            # The user explicitly allowed replacing the previous clipboard for this capture.
            old=None;seq=self.u.GetClipboardSequenceNumber()
        self.ensure_foreground(hwnd)
        if self.u.GetClipboardSequenceNumber()!=seq:
            raise CaptureError("클립보드 내용이 변경되었습니다. 다시 선택하고 시도하세요.")
        if mode=="document":
            self.chord(hwnd,0x41) # Ctrl+A: select active document
            time.sleep(.12)
        self.chord(hwnd,0x43) # Ctrl+C: no edit/write to Notepad.
        deadline=time.monotonic()+2
        while self.u.GetClipboardSequenceNumber()==seq:
            if time.monotonic()>deadline: raise CaptureError("복사할 내용이 없습니다. 먼저 메모장 본문의 텍스트를 선택하세요.")
            self.ensure_foreground(hwnd);time.sleep(.025)
        # Read and restore atomically while we hold the clipboard open.
        self.open()
        try:
            owner=self.u.GetClipboardOwner()
            if not owner or self.pid(owner)!=expected_pid:
                raise CaptureError("메모장에서 복사된 내용을 확인하지 못했습니다. 직접 복사 후 붙여넣기를 사용하세요.")
            if not self.u.IsClipboardFormatAvailable(13):
                # Restore only if the copy is attributable to the verified Notepad window.
                if old is not None: self.restore_locked(old)
                raise CaptureError("메모장의 텍스트를 읽지 못했습니다.")
            try:
                raw=self.bytes_of(13,max_bytes=1024*1024)
                # Decode UTF-16 without truncating at an odd byte boundary.
                text=raw[:len(raw)//2*2].decode("utf-16-le",errors="replace").split("\x00",1)[0]
            finally:
                if old is not None: self.restore_locked(old)
        finally: self.u.CloseClipboard()
        if not text.strip(): raise CaptureError("선택된 메모가 없습니다.")
        return text.replace("\r\n","\n")

def copy_notepad(hwnd,mode,bridge_hwnd,allow_replace=False):
    return WinCopy(bridge_hwnd).capture(hwnd,mode,allow_replace)
