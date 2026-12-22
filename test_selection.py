"""Windows-only tests. Uses mocks for input and hotkey registration."""
from types import SimpleNamespace
import unittest

import selection as s
import windows as w
from ime_events import CandidateEvents
import threading

class Tests(unittest.TestCase):
    def test_event_panel_does_not_expire(self):
        events=CandidateEvents.__new__(CandidateEvents)
        events.lock=threading.Lock()
        events.latest=None
        node=SimpleNamespace(CurrentProcessId=85,CurrentIsOffscreen=False)
        events.panel=(-600,1,85,node)
        self.assertEqual(events.current(1),(85,node))
        node.CurrentIsOffscreen=True
        self.assertIsNone(events.current(1))

    def test_keys(self):
        self.addCleanup(setattr,s,'u',s.u)
        s.u=SimpleNamespace(RegisterHotKey=lambda *a:True,UnregisterHotKey=lambda *a:True)
        p=s.Picker()
        page=(14,15,(0,0,100,40),((1,'你好'),(3,'朋友')))
        p.bind(page,[(1,'Bonjour'),(3,'ami')])
        self.assertEqual(p.keys,{s.DOWN})
        p.key(s.DOWN)
        self.assertTrue(p.mode)
        p.key(s.UP)
        self.assertFalse(p.mode)
        p.key(s.DOWN)
        p.key(s.SPACE)
        self.assertEqual(p.take(page)[0],'Bonjour')
        self.assertFalse(p.keys)
        p.reset()
        p.bind(page,[(1,'Bonjour'),(3,'ami')])
        p.key(s.DOWN)
        p.key(51)
        self.assertEqual(p.take(page)[0],'ami')
        p.reset()
        p.bind(page,[(1,'Bonjour')])
        p.choose(1)
        self.assertIsNone(p.take(('changed',)))

    def test_focus(self):
        calls=[]
        def emit(t=None):
            calls.append(t)
            return True
        self.assertFalse(s.commit('A',lambda:False,lambda:False,emit))
        self.assertFalse(calls)
        stable=iter((True,False))
        self.assertFalse(s.commit('A',lambda:next(stable),lambda:False,emit))
        self.assertEqual(calls,[None])
        self.assertTrue(s.commit('Привет',lambda:True,lambda:False,emit))
        self.assertEqual(calls,[None,None,'Привет'])

    def test_wrap(self):
        word='Le dieu Kang a commencé à diffuser en direct. '*4
        for scale in (1,1.25,1.5,2):
            dc=w.new_dc(None)
            f=w.font(-round(14*scale),0,0,0,400,0,0,0,1,0,0,4,0,'Segoe UI')
            try:
                def verify(dc,width,height,ptr,spans):
                    self.assertEqual(len(spans),1)
                    self.assertEqual(spans[0][1],word)
                    self.assertLessEqual(width,420)
                    self.assertGreater(height,30*scale)
                self.assertTrue(w.paint(dc,f,f,[(1,word),(2,'ami')],scale,420,False,verify,selected=True))
            finally:
                w.free_dc(dc)
                w.delete(f)
if __name__=='__main__':unittest.main()
