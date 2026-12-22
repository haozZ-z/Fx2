"""Optional UIA candidate notifications. No keyboard or text-change listeners."""
import threading
import time

PANEL_IDS = {'ime_candidate_window', 'candidatelist', 'candidatewindow',
             'imecandidatewindow', 'imecandidatelist'}
OPEN, CLOSE, SELECT = 20003, 20007, 20012


class CandidateEvents:
    def __init__(self, api, lib, allowed, desktop):
        import comtypes
        self.api = api
        self.lock = threading.Lock()
        self.latest = None
        self.received = 0
        self.registered = []
        self.root = api.GetRootElement()
        self.closed = False
        state = self

        class Handler(comtypes.COMObject):
            _com_interfaces_ = [lib.IUIAutomationEventHandler]

            def HandleAutomationEvent(self, this, sender, event_id):
                try:
                    if state.closed or not sender:
                        return 0
                    active = desktop.fg()
                    if not active or desktop.exe(desktop.pid(active)) not in allowed:
                        return 0
                    host = sender.CurrentProcessId
                    if desktop.exe(host) not in desktop.INPUT_HOSTS:
                        return 0
                    # Retain our own COM reference only until the next scan.
                    ref = None if event_id == CLOSE else sender.QueryInterface(lib.IUIAutomationElement)
                    with state.lock:
                        if not state.closed:
                            state.received += 1
                            state.latest = (time.monotonic(), active, host, ref)
                except Exception:
                    # A menu may disappear even before the callback starts.
                    pass
                return 0

        self.handler = Handler()
        self.panel = None
        for event_id in (OPEN, CLOSE, SELECT):
            try:
                api.AddAutomationEventHandler(event_id, self.root, 4, None, self.handler)
                self.registered.append(event_id)
            except Exception:
                pass

    def current(self, active):
        with self.lock:
            event, self.latest = self.latest, None
        if event:
            stamp, owner, host, node = event
            self.panel = None
            if owner == active and time.monotonic()-stamp < 1 and node:
                walker = self.api.RawViewWalker
                for _ in range(7):
                    if not node or node.CurrentProcessId != host:
                        break
                    if (node.CurrentAutomationId or '').lower() in PANEL_IDS:
                        self.panel = stamp, owner, host, node
                        break
                    node = walker.GetParentElement(node)
        if self.panel:
            stamp, owner, host, node = self.panel
            if owner == active and node.CurrentProcessId == host and not node.CurrentIsOffscreen:
                return host, node
            self.panel = None
        return None

    def clear(self):
        with self.lock:
            self.latest = None
        self.panel = None

    def close(self):
        self.closed = True
        for event_id in self.registered:
            try:
                self.api.RemoveAutomationEventHandler(event_id, self.root, self.handler)
            except Exception:
                pass
        self.clear()
        self.handler = None
        self.api = self.root = None
