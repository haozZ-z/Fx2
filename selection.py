"""Temporary IME actions. Never read or store the contents of the editor."""
import ctypes as c
from ctypes import wintypes as w
import time,threading
u=c.WinDLL('user32',use_last_error=True)
DOWN,UP,SPACE,ENTER=40,38,32,13
KEYMSG=0x312
BASE=0x3510

class Key(c.Structure):
    _fields_=[('vk',w.WORD),('scan',w.WORD),('flags',w.DWORD),
              ('time',w.DWORD),('extra',c.c_size_t)]
class Input(c.Structure):
    _fields_=[('kind',w.DWORD),('key',Key),('padding',c.c_byte*8)]
assert c.sizeof(Input)==40

def send(text=None):
    # Escape cancels the unfinished composition. Unicode packets do not
    # need a matching keyboard layout or the user's clipboard.
    if text is None:
        keys=[(27,0,0)]
    else:
        raw=text.encode('utf-16-le')
        keys=[(0,int.from_bytes(raw[i:i+2],'little'),4) for i in range(0,len(raw),2)]
    events=[Input(1,Key(vk,sc,flags|up)) for vk,sc,flags in keys for up in (0,2)]
    return u.SendInput(len(events),(Input*len(events))(*events),c.sizeof(Input))==len(events)

def commit(text,same_focus,still_open,emit=send):
    if not text or any(ord(ch)<32 for ch in text) or not same_focus():return False
    if not emit():return False
    deadline=time.monotonic()+.5
    while time.monotonic()<deadline:
        time.sleep(.016)
        if not same_focus():return False
        if not still_open():
            time.sleep(.012)
            if same_focus() and not still_open() and same_focus():return emit(text)
            return False
    return False

class Picker:
    def __init__(self):
        self.wake=threading.Event()
        self.keys=set()
        self.mode=False
        self.page=None
        self.items=[]
        self.request=None
        self.blocked=None
        self.revision=0

    def register(self,wanted):
        for k in self.keys-wanted:
            u.UnregisterHotKey(None,BASE+k)
            self.keys.remove(k)
        for k in wanted-self.keys:
            if u.RegisterHotKey(None,BASE+k,0x4000,k):self.keys.add(k)

    def reset(self):
        self.register(set())
        self.mode=False
        self.page=None
        self.items=[]
        self.request=None
        self.blocked=None
        self.revision+=1

    def bind(self,page,items):
        if self.page!=page:
            self.reset()
            self.page=page
        self.items=items
        if self.blocked==page:return
        if self.mode:
            self.register({UP,SPACE,ENTER}|{48+i for i,_ in items if 1<=i<=9})
            if UP in self.keys and SPACE in self.keys:return
            self.mode=False
        self.register({DOWN})

    def key(self,k):
        if k not in self.keys or not self.items:return
        if k in (UP,DOWN):
            self.mode=k==DOWN
            self.bind(self.page,self.items)
        elif self.mode:
            self.choose(self.items[0][0] if k in (SPACE,ENTER) else k-48)

    def choose(self,index):
        if self.page is None or self.blocked is not None:return
        value=dict(self.items).get(index)
        if value:
            self.blocked=self.page
            self.register(set())
            self.request=(self.page,value,self.revision,time.monotonic())
            self.wake.set()

    def take(self,page):
        req,self.request=self.request,None
        if req and req[0]==page and req[2]==self.revision and time.monotonic()-req[3]<.4:
            return req[1],req[2]
        if req:self.blocked=None
        return None
