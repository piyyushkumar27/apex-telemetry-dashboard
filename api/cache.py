"""Thread-safe TTL cache backed by memory and atomic on-disk pickle snapshots."""
from __future__ import annotations
import hashlib, os, pickle, threading, time
from pathlib import Path
from typing import Any

class HybridCache:
    def __init__(self, directory: str|Path|None=None, max_items: int=256):
        # APEX_CACHE_DIR lets hosts with ephemeral disks (Render) use a temp dir instead of the repo.
        self.directory=Path(directory) if directory else Path(os.getenv("APEX_CACHE_DIR","cache"))/"api";self.max_items=max_items;self._memory={};self._lock=threading.RLock()
    def _path(self,key:str)->Path:
        return self.directory/(hashlib.sha256(key.encode()).hexdigest()+".pkl")
    def get(self,key:str,ttl:float=86400)->Any|None:
        now=time.time()
        with self._lock:
            item=self._memory.get(key)
            if item and now-item[0]<ttl:return item[1]
            self._memory.pop(key,None)
        path=self._path(key)
        try:
            with path.open("rb") as f: timestamp,value=pickle.load(f)
            if now-timestamp<ttl:
                with self._lock:self._remember(key,timestamp,value)
                return value
            path.unlink(missing_ok=True)
        except (OSError,EOFError,pickle.PickleError,ValueError,AttributeError):return None
        return None
    def set(self,key:str,value:Any)->Any:
        now=time.time()
        with self._lock:self._remember(key,now,value)
        try:
            self.directory.mkdir(parents=True,exist_ok=True);path=self._path(key);tmp=path.with_suffix(".tmp")
            with tmp.open("wb") as f:pickle.dump((now,value),f,protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(tmp,path)
        except OSError:pass
        return value
    def _remember(self,key,timestamp,value):
        if len(self._memory)>=self.max_items:self._memory.pop(next(iter(self._memory)))
        self._memory[key]=(timestamp,value)
    def clear(self):
        with self._lock:self._memory.clear()

cache=HybridCache()
def cached(key:str,loader,ttl:float=86400):
    value=cache.get(key,ttl)
    if value is not None:return value
    return cache.set(key,loader())
