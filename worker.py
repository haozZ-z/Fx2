"""Private Fx2 subprocess. No sockets, no persistent translation history."""
import threading, queue, time, sys, os, re
from pathlib import Path
from collections import OrderedDict
import windows as w
from selection import KEYMSG,BASE
from scope import Scope
from core import LANGS

ROOT=Path(__file__).resolve().parent
class Translate:
    def __init__(self):
        self.lock=threading.Condition()
        self.page=()
        self.cache=OrderedDict()
        self.epoch=0
        self.done=False
        self.ready=False

    def submit(self,page,language):
        wanted=tuple((word,language) for _,word in page)
        with self.lock:
            if wanted!=self.page:
                self.page=wanted
                self.epoch+=1
                self.lock.notify_all()
            return [(i,self.cache[(word,language)]) for i,word in page if self.cache.get((word,language))]

    def pause(self):
        with self.lock:
            self.page=()
            self.epoch+=1
            self.cache.clear()

    def loop(self,model):
        while True:
            with self.lock:
                if self.done:return
                key=next((k for k in self.page if k not in self.cache),None)
                if key is None:
                    self.lock.wait(.3)
                    continue
                generation=self.epoch
            stale=lambda:self.done or generation!=self.epoch
            word,language=key
            value=model.translate(word,LANGS[language],stale)
            with self.lock:
                if not stale():
                    self.cache[key]=' '.join(value.split())
                    if len(self.cache)>512:self.cache.popitem(last=False)

def main():
    import comtypes,comtypes.client
    comtypes.client.gen_dir=None
    from native import Model
    w.set_dpi(-4)
    commands=queue.SimpleQueue()
    translations=Translate()
    def read():
        try:
            for line in sys.stdin:
                commands.put(line.strip())
        finally:commands.put('exit')
    threading.Thread(target=read,daemon=True).start()
    def infer():
        try:
            model=Model('--cpu' not in sys.argv)
            try:
                model.translate('你好','俄语')
                translations.ready=True
                print('ready',flush=True)
                translations.loop(model)
            finally:model.close()
        except Exception as error:
            print(type(error).__name__,file=sys.stderr)
            commands.put('fail')
    runner=threading.Thread(target=infer,daemon=True)
    runner.start()
    ribbon=w.Ribbon()
    lang='ru'
    stop=threading.Event()
    stop.set()
    reader=None
    active=False
    current=None
    last=0
    events=queue.SimpleQueue()
    try:
        while True:
            msg=w.w.MSG()
            while w.u.PeekMessageW(w.c.byref(msg),None,0,0,1):
                if msg.message==KEYMSG:
                    ribbon.picker.key(msg.wParam-BASE)
                    continue
                w.u.TranslateMessage(w.c.byref(msg))
                w.u.DispatchMessageW(w.c.byref(msg))
            try: line=commands.get(timeout=.032)
            except queue.Empty:line=''
            if line=='exit':break
            if line=='fail':return 3
            if line.startswith('set '):
                fields=line.split()
                if len(fields)!=7 or fields[1] not in LANGS or not all(re.fullmatch('[0-9a-fA-F]{6}',n) for n in fields[3:]):continue
                lang=fields[1]
                ribbon.hide()
                ribbon.palette=tuple(fields[3:])
                active=fields[2]=='1'
                if not active:
                    stop.set()
                    current=None
                    translations.pause()
            if line=='reload':
                stop.set()
                current=None
                ribbon.hide()
                translations.pause()
            if not active or not translations.ready:continue
            if not reader or not reader.is_alive():
                if reader and not stop.is_set():
                    print('reader_error',flush=True)
                    active=False
                    ribbon.hide()
                    translations.pause()
                    continue
                stop=threading.Event()
                events=queue.SimpleQueue()
                allowed=Scope.read(ROOT/'apps.txt')
                reader=threading.Thread(target=w.worker,args=(events,stop,allowed,ribbon.picker),daemon=True)
                reader.start()
            if stop.is_set():continue
            while not events.empty(): last,current,_=events.get_nowait()
            if time.monotonic()-last>1.2:current=None
            if current and (w.fg()!=current[0] or not w.visible(current[1])):current=None
            pairs=translations.submit(current[3] if current else (),lang)
            if current and pairs and pairs[0][0]!=current[3][0][0]:pairs=[]
            ribbon.update(current,pairs)
    finally:
        stop.set()
        translations.done=True
        ribbon.close()
        if reader:reader.join(.45)
        runner.join(9)
        if runner.is_alive():os._exit(0)
    return 0

if __name__=='__main__':
    sys.exit(main())
