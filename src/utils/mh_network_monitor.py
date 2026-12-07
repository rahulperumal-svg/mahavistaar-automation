"""Network and AG-UI diagnostics for MahaVistaar tests."""
from __future__ import annotations
import json, re, time
from dataclasses import dataclass, field
from loguru import logger

@dataclass
class NetworkEvent:
    kind:str; url:str=""; method:str=""; status:int|None=None; body:str=""; ts:float=field(default_factory=time.time)

class NetworkMonitor:
    def __init__(self,page):
        self.page=page; self.events=[]; self.websocket_messages=[]
        page.on("request", self._request)
        page.on("response", self._response)
        page.on("websocket", self._websocket)
    def _request(self,r):
        self.events.append(NetworkEvent("request",r.url,r.method))
    def _response(self,r):
        if r.status>=400 or any(k in r.url.lower() for k in ("suggest","ag-ui","chat","agent","video","search_terms","marqo")):
            body=""
            try: body=r.text()[:10000]
            except Exception: pass
            self.events.append(NetworkEvent("response",r.url,r.request.method,r.status,body))
    def _websocket(self,ws):
        def received(msg):
            text=msg if isinstance(msg,str) else str(msg)
            self.websocket_messages.append({"url":ws.url,"message":text,"ts":time.time()})
        ws.on("framereceived", received)
    def reset(self): self.events.clear(); self.websocket_messages.clear()
    def dump(self):
        return {"events":[e.__dict__ for e in self.events],"websocket_messages":self.websocket_messages}
    def contains(self,*terms):
        hay=json.dumps(self.dump(),ensure_ascii=False).lower()
        return any(t.lower() in hay for t in terms)
    def urls(self): return [e.url for e in self.events]
