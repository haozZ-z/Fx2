"""Read visible TextInputHost UI only. No keyboard hooks, clipboard or screenshots."""
import ctypes as c
from ctypes import wintypes as w
import os, time, re, functools, sys
from ime_events import CandidateEvents
from selection import Picker,commit
from core import Node, parse, position
from scope import PROTECTED, Scope

u = c.WinDLL('user32',use_last_error=True)
k = c.WinDLL('kernel32',use_last_error=True)
g = c.WinDLL('gdi32',use_last_error=True)
P, I, D, S, H = c.c_void_p, c.c_int, w.DWORD, w.LPCWSTR, w.HWND
def bind(lib, name, ret, *args):
    f = getattr(lib,name)
    f.argtypes, f.restype = args, ret
    return f

enum_cb = c.WINFUNCTYPE(w.BOOL,H,w.LPARAM)
enum = bind(u,'EnumWindows',I,enum_cb,w.LPARAM)
visible = bind(u,'IsWindowVisible',I,H)
fg = bind(u,'GetForegroundWindow',H)
get_pid = bind(u,'GetWindowThreadProcessId',D,H,c.POINTER(D))
get_rect = bind(u,'GetWindowRect',I,H,c.POINTER(w.RECT))
open_proc = bind(k,'OpenProcess',P,D,I,D)
path_of = bind(k,'QueryFullProcessImageNameW',I,P,D,w.LPWSTR,c.POINTER(D))
close = bind(k,'CloseHandle',I,P)
dpi = bind(u,'GetDpiForWindow',D,H)
set_dpi = bind(u,'SetProcessDpiAwarenessContext',I,P)
monitor = bind(u,'MonitorFromRect',P,c.POINTER(w.RECT),D)
get_info = bind(u,'GetMonitorInfoW',I,P,P)
create = bind(u,'CreateWindowExW',H,D,S,S,D,I,I,I,I,H,P,P,P)
move = bind(u,'SetWindowPos',I,H,H,I,I,I,I,D)
show = bind(u,'ShowWindow',I,H,I)
destroy = bind(u,'DestroyWindow',I,H)
font = bind(g,'CreateFontW',P,I,I,I,I,I,D,D,D,D,D,D,D,D,S)
delete = bind(g,'DeleteObject',I,P)
select = bind(g,'SelectObject',P,P,P)
measure = bind(g,'GetTextExtentPoint32W',I,P,S,I,c.POINTER(w.SIZE))
set_text = bind(u,'SetWindowTextW',I,H,S)
class MI(c.Structure):
    _fields_ = [('size',D),('screen',w.RECT),('work',w.RECT),('flags',D)]

def rect(r):
    return (r.left,r.top,r.right,r.bottom)
def pid(h):
    n=D()
    get_pid(h,c.byref(n))
    return n.value

def exe(n):
    handle=open_proc(0x1000,False,n)
    if not handle: return ''
    try:
        buf=c.create_unicode_buffer(1024)
        if path_of(handle,0,buf,c.byref(D(1024))):
            return os.path.basename(buf.value).lower()
        return ''
    finally:
        close(handle)

INPUT_HOSTS={'textinputhost.exe','windowsinternal.composableshell.experiences.textinput.inputapp.exe','chsime.exe'}

def hosts():
    result=[]
    lookup=functools.lru_cache(None)(exe)
    @enum_cb
    def visit(h,_):
        if visible(h) and lookup(pid(h)) in INPUT_HOSTS:
            box=w.RECT()
            if get_rect(h,c.byref(box)) and box.right>box.left and box.bottom>box.top:
                result.append((h,rect(box)))
        return True
    enum(visit,0)
    return result

def safe_focus(api,focus,active,process,allowed):
    if not focus or focus.CurrentIsPassword or not focus.CurrentProcessId: return False
    if focus.CurrentProcessId==process: return True
    # WebViews, Chromium and packaged apps may expose a child process.
    if not isinstance(allowed,Scope): return False
    child=exe(focus.CurrentProcessId)
    if not child or child in PROTECTED or child in allowed.excluded: return False
    parent=focus
    for _ in range(32):
        if not parent or parent.CurrentIsPassword: return False
        hwnd=parent.CurrentNativeWindowHandle
        if hwnd and (hwnd & 0xffffffff)==active and parent.CurrentProcessId==process:
            return True
        parent=api.RawViewWalker.GetParentElement(parent)
    return False

def scan(api, allowed, listener=None):
    active=fg()
    process=pid(active) if active else 0
    name=exe(process) if process else ''
    if listener and (not name or name not in allowed): listener.clear()
    if process and not name:
        return None,'无法核实前台应用，已暂停。请以普通权限运行目标应用。'
    if not process or name not in allowed:
        return None,'等待切换到已启用的应用'
    windows=hosts()
    if not windows:
        if listener: listener.clear()
        return None,'已就绪，等待微软拼音候选窗'
    focus=api.GetFocusedElement()
    if not safe_focus(api,focus,active,process,allowed):
        if listener: listener.clear()
        return None,'焦点不明确或为密码框，已暂停'
    event_panel=None
    if listener:
        try:
            event_panel=listener.current(active)
        except Exception:
            listener.clear()
    status=f'检测到输入宿主 {len(windows)} 个，未识别候选面板'
    checks=[(h,box,None) for h,box in windows]
    if event_panel:
        checks[:0]=[(h,box,event_panel[1]) for h,box in windows if pid(h)==event_panel[0]]
    for h,box,panel in checks:
        try:
            page,anchor,reason=read_panel(api,h,box,panel)
        except (OSError,ValueError,AttributeError,getattr(c,'COMError',OSError)):
            status='候选窗已切换，正在重试'
            continue
        if reason and not status.startswith('可见控件'): status=reason
        if page and active==fg() and visible(h):
            latest=api.GetFocusedElement()
            if not safe_focus(api,latest,active,process,allowed) or not api.CompareElements(focus,latest):
                if listener: listener.clear()
                return None,'焦点不明确或为密码框，已暂停'
            via='事件' if panel is not None else '窗口'
            return (active,h,anchor,page),f'已识别 {len(page)} 个候选（{via}）'
    if listener:
        status+=f' · 订阅 {len(listener.registered)} / 事件 {min(99,listener.received)}'
    return None,status

def read_panel(api,h,box,panel=None):
    """Prefer the IME accessibility contract, then try compact legacy hosts."""
    if panel is None:
        root=api.ElementFromHandle(h)
        if not root: return (),box,'检测到输入宿主，无可用控件根节点'
        # UIA_AutomationIdPropertyId, TreeScope_Subtree (including the root).
        for panel_id in ('IME_Candidate_Window','CandidateList'):
            panel=root.FindFirst(5,api.CreatePropertyCondition(30011,panel_id))
            if panel: break
        if not panel and root.CurrentIsOffscreen: return (),box,'检测到输入宿主，窗口被标记为屏幕外'
    exact=bool(panel)
    if exact:
        if panel.CurrentIsOffscreen: return (),box,None
        root=panel
        bounds=rect(root.CurrentBoundingRectangle)
        if bounds[2]>bounds[0] and bounds[3]>bounds[1]: box=bounds
    elements=root.FindAll(4,api.CreateTrueCondition()) # descendants of this input window only
    count=elements.Length
    if count>180: return (),box,'检测到输入宿主，控件数超过检测上限'
    controls=[root]+[elements.GetElement(i) for i in range(count)]
    tags=' '.join((e.CurrentAutomationId or '')+' '+(e.CurrentClassName or '') for e in controls).lower()
    if re.search('clipboard|emojipanel|gifpanel|voiceinput|handwriting|kaomoji|ime_prediction_window',tags):
        return (),box,'检测到输入宿主，已排除非拼音面板'
    marked=exact or bool(re.search('candidate|imepanel|imewindow|候选',tags))
    scale=(dpi(h) or 96)/96
    if not marked and (box[3]-box[1]>180*scale or box[2]-box[0]>1130*scale):
        return (),box,f'检测到输入宿主，子控件 {count} 个，未定位候选列表'
    nodes=[]
    for e in controls[1:]:
        role=e.CurrentControlType
        if role not in (50007,50020,50000,50011,50029,50025) or e.CurrentIsOffscreen or e.CurrentIsPassword:
            continue
        b=rect(e.CurrentBoundingRectangle)
        if b[2]>b[0] and b[3]>b[1]:
            nodes.append(Node(e.CurrentName or '',b,role))
    page=parse(nodes,marked)
    if exact and not page and nodes and all(n.role in (50000,50020,50025) for n in nodes):
        page=parse([Node(n.text,n.box,50007) for n in nodes],True)
    return page,box,None if page else f'可见控件 {len(nodes)} / {count} 个，候选标记 {int(marked)}，未读到可靠编号'

def _watch(client, events, stop, allowed, picker=None):
    lib=client.GetModule(os.path.join(os.environ['SystemRoot'],'System32','UIAutomationCore.dll'))
    api=client.CreateObject(lib.CUIAutomation,interface=lib.IUIAutomation)
    try:
        listener=CandidateEvents(api,lib,allowed,sys.modules[__name__])
    except Exception:
        listener=None
    try:
        previous=focus=None
        while not stop.is_set():
            try:
                data,status=scan(api,allowed,listener)
            except Exception as e:
                data,status=None,'候选窗已变化或不可读 · '+type(e).__name__
            if picker is not None:
                try:
                    current=api.GetFocusedElement() if data else None
                    choice=picker.take(data)
                    if choice:
                        text,revision=choice
                        def same():
                            if stop.is_set() or revision!=picker.revision or fg()!=data[0]:return False
                            latest=api.GetFocusedElement()
                            return (previous==data and focus and latest and
                                    safe_focus(api,latest,data[0],pid(data[0]),allowed)
                                    and api.CompareElements(focus,latest) and fg()==data[0])
                        def opened():
                            if not visible(data[1]):return False
                            fresh,_=scan(api,allowed,listener)
                            return bool(fresh)
                        if previous==data and same() and visible(data[1]):
                            commit(text,same,opened)
                        data=current=None
                except Exception:
                    data=current=None
                previous,focus=data,current
            events.put((time.monotonic(),data,status))
            if data:
                if picker:
                    picker.wake.wait(.11)
                    picker.wake.clear()
                else:stop.wait(.11)
            elif status.startswith(('等待切换','无法核实')):
                stop.wait(.35)
            else:
                stop.wait(.18)
    finally:
        if listener: listener.close()

def worker(events, stop, allowed, picker=None):
    try:
        import comtypes, comtypes.client
        # COM apartments are per-thread. Importing a cached module on resume
        # does not initialize the new reader thread.
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        try:
            _watch(comtypes.client,events,stop,allowed,picker)
        finally:
            comtypes.CoUninitialize()
    except Exception as e:
        code=getattr(e,'winerror',None)
        info=type(e).__name__ + (f' 0x{code & 0xffffffff:08X}' if code else '')
        events.put((time.monotonic(),None,'初始化失败，请检查 comtypes 和 Windows 版本 · '+info))


# Render the complete bar offscreen, then present it in one non-activating update.
import struct
import math
import winreg
new_dc=bind(g,'CreateCompatibleDC',P,P)
free_dc=bind(g,'DeleteDC',I,P)
dib=bind(g,'CreateDIBSection',P,P,P,D,c.POINTER(P),P,D)
flush=bind(g,'GdiFlush',I)
text_color=bind(g,'SetTextColor',D,P,D)
bg_mode=bind(g,'SetBkMode',I,P,I)
draw=bind(u,'DrawTextW',I,P,S,I,c.POINTER(w.RECT),D)
present=bind(u,'UpdateLayeredWindow',I,H,P,P,P,P,P,D,P,D)

def dark_mode():
    try:
        path=r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,path) as key:
            return not winreg.QueryValueEx(key,'AppsUseLightTheme')[0]
    except OSError:
        return True

def ink(value):
    return int.from_bytes(bytes.fromhex(value),'little')

def pixels(value):
    return bytes.fromhex(value)[::-1]+b'\xff'

def rounded(ptr,width,height,radius):
    """Apply coverage only at the four corners, using premultiplied BGRA."""
    buf=(c.c_ubyte*(width*height*4)).from_address(ptr)
    for y in range(radius):
        for x in range(radius):
            t=radius+.5-math.hypot(radius-x-.5,radius-y-.5)
            if t>=1: break
            a=round(255*max(t,0))
            for row in (y,height-1-y):
                for col in (x,width-1-x):
                    pos=4*(row*width+col)
                    for j in range(3):
                        buf[pos+j]=(buf[pos+j]*a+127)//255
                    buf[pos+3]=a

def paint(dc,face,small,pairs,scale,limit,dark,output,palette=None,selected=False):
    bg,fg_color,accent,rule=palette or (
        ('303136','F4F5F7','8EDBFF','505157') if dark else
        ('F5F6F8','23262C','076993','D8DCE2'))
    def px(v): return max(1,round(v*scale))
    def extent(label,f):
        select(dc,f)
        size=w.SIZE()
        if not measure(dc,label,len(label.encode('utf-16-le'))//2,c.byref(size)):
            raise c.WinError(c.get_last_error())
        return size.cx
    pad,margin,gap=px(11),px(10),px(5)
    width,height=2*pad,px(30)
    spans=[]
    lines=[]
    for number,word in pairs:
        n=str(number)
        a,b=extent(n,small),extent(word,face)
        available=limit-width-a-gap-(2*margin if spans else 0)
        if available<px(8):break
        if spans and (b>available or b>px(280)):break
        if not spans and b>available:
            remaining=word
            while remaining:
                lo,hi=0,len(remaining)
                while lo<hi:
                    mid=(lo+hi+1)//2
                    if extent(remaining[:mid],face)<=available:lo=mid
                    else:hi=mid-1
                if not lo:return False
                if lo<len(remaining):
                    split=remaining.rfind(' ',0,lo)
                    if split>lo//2:lo=split+1
                lines.append(remaining[:lo])
                remaining=remaining[lo:]
            height+=px(21)*(len(lines)-1)
            b=max(extent(v,face) for v in lines)
        width+=(2*margin if spans else 0)+a+gap+b
        spans.append((n,word,a,b))
        if lines or b>px(240) or len(word)>30:break
    if not spans: return False
    header=struct.pack('<IiiHHIIiiII',40,width,-height,1,32,0,0,0,0,0,0)
    ptr=P()
    bmp=dib(dc,header,0,c.byref(ptr),None,0)
    if not bmp: raise c.WinError(c.get_last_error())
    old=select(dc,bmp)
    try:
        surface=(c.c_ubyte*(width*height*4)).from_address(ptr.value)
        raw=memoryview(surface).cast('B')
        raw[:]=pixels(bg)*(width*height)
        if selected:
            end=width if len(spans)==1 else pad+spans[0][2]+gap+spans[0][3]+margin
            stripe=pixels(accent)*end
            for row in range(height):
                offset=row*width*4
                raw[offset:offset+len(stripe)]=stripe
        bg_mode(dc,1)
        left=pad
        for idx,(n,word,a,b) in enumerate(spans):
            if idx:
                left+=margin
                flush()
                for y in range(px(9),height-px(9)):
                    i=4*(y*width+left)
                    raw[i:i+4]=pixels(rule)
                left+=margin
            for value,fmt,clr,length in ((n,small,accent,a),(word,face,fg_color,b)):
                select(dc,fmt)
                text_color(dc,ink(bg if selected and idx==0 else clr))
                for row,line in enumerate(lines if lines and fmt==face else [value]):
                    y=row*px(21)
                    r=w.RECT(left,y,left+length+px(2),y+px(30))
                    draw(dc,line,-1,c.byref(r),0x824)
                left+=length
                if fmt==small: left+=gap
        flush()
        raw[3::4]=b'\xff'*(width*height)
        if palette:
            # One-pixel light-catching edge on the floating ribbon.
            rim=pixels(rule)
            raw[:4*width]=rim*width
            raw[-4*width:]=rim*width
        rounded(ptr.value,width,height,min(px(12),width//2,height//2))
        output(dc,width,height,ptr.value,spans)
        return True
    finally:
        select(dc,old)
        delete(bmp)

class Ribbon:
    """Mouse-selectable layered window that does not take focus."""
    def __init__(self):
        self.h=create(0x08080088,'STATIC','',0x80000100,0,0,1,1,None,None,None,None)
        if not self.h: raise c.WinError(c.get_last_error())
        self.last=None
        self.dark=dark_mode()
        self.palette=None
        self.picker=Picker()
        self.zones=[]
        self.down=None
        self.refresh=0
        proc=c.WINFUNCTYPE(c.c_ssize_t,H,w.UINT,w.WPARAM,w.LPARAM)
        self.forward=bind(u,'CallWindowProcW',c.c_ssize_t,P,H,w.UINT,w.WPARAM,w.LPARAM)
        self.subclass=bind(u,'SetWindowLongPtrW',P,H,I,P)
        self.callback=proc(self.on_message)
        self.old=self.subclass(self.h,-4,c.cast(self.callback,P))
        if not self.old:raise c.WinError(c.get_last_error())

    def on_message(self,h,msg,wp,lp):
        if msg==0x21:return 3  # MA_NOACTIVATE
        if msg in (0x201,0x202):
            hit=next((n for end,n in self.zones if (lp&65535)<end),None)
            if msg==0x201:
                self.down=(hit,self.picker.revision)
            elif self.down==(hit,self.picker.revision) and hit is not None:
                self.picker.choose(hit)
                self.down=None
            return 0
        return self.forward(self.old,h,msg,wp,lp)

    def hide(self):
        if self.last:
            self.picker.reset()
            self.zones=[]
            self.down=None
            show(self.h,0)
            set_text(self.h,'')
            self.last=None

    def update(self,data,pairs):
        if not data or not pairs or fg()!=data[0] or not visible(data[1]):
            self.hide()
            return
        _,host,box,_=data
        if (data,pairs,self.picker.mode)==self.last:
            if time.monotonic()-self.refresh>1:
                move(self.h,-1,0,0,0,0,0x0053)
                self.refresh=time.monotonic()
            return
        if data!=self.picker.page:self.picker.reset()
        mi=MI()
        mi.size=c.sizeof(mi)
        bounds=w.RECT(*box)
        if not get_info(monitor(c.byref(bounds),2),c.byref(mi)):
            self.hide()
            return
        work=rect(mi.work)
        scale=(dpi(data[0]) or dpi(host) or 96)/96
        def display(dc,width,height,ptr,spans):
            x,y=position(box,work,width,height,round(3*scale))
            blend=(w.BYTE*4)(0,0,255,1)
            line='     '.join(n+'  '+v for n,v,_,_ in spans)
            set_text(self.h,line)
            if not present(self.h,None,c.byref(w.POINT(x,y)),c.byref(w.SIZE(width,height)),
                           dc,c.byref(w.POINT()),0,blend,2):
                raise c.WinError(c.get_last_error())
            move(self.h,-1,0,0,0,0,0x0053)
            self.zones=[]
            edge=round(11*scale)-round(10*scale)
            for n,word,a,b in spans:
                edge+=2*round(10*scale)+a+round(5*scale)+b
                self.zones.append((edge,int(n)))
            self.zones[-1]=(width,self.zones[-1][1])
            self.picker.bind(data,pairs[:len(spans)])
            self.last=(data,pairs,self.picker.mode)
            self.refresh=time.monotonic()
        dc=new_dc(None)
        if not dc: raise c.WinError(c.get_last_error())
        face=font(-round(13.5*scale),0,0,0,400,0,0,0,1,0,0,4,0,'Segoe UI')
        small=font(-round(12*scale),0,0,0,600,0,0,0,1,0,0,4,0,'Segoe UI')
        try:
            limit=min(work[2]-work[0],max(round(580*scale),box[2]-box[0]))
            if not paint(dc,face,small,pairs,scale,limit,self.dark,display,self.palette,self.picker.mode):
                self.hide()
        finally:
            free_dc(dc)
            if face: delete(face)
            if small: delete(small)

    def close(self):
        self.hide()
        self.subclass(self.h,-4,self.old)
        destroy(self.h)
