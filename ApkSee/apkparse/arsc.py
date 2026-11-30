from __future__ import annotations
from typing import Dict, List, Optional, Tuple
from .res import (RES_TABLE_TYPE,RES_TABLE_PACKAGE_TYPE,RES_TABLE_TYPE_TYPE,RES_STRING_POOL_TYPE,
    TYPE_STRING,TYPE_DYN_STRING,check_size,decode_string_pool,u16,u32)
RES_TABLE_SPARSE_TYPE_TYPE=0x0204
class Entry:
    __slots__=("data_type","data","value","density","sdk","lang","region")
    def __init__(self,dt,data,val,den,sdk,lang="",region=""):
        self.data_type=dt; self.data=data; self.value=val; self.density=den; self.sdk=sdk
        self.lang=lang; self.region=region
class ResourceTable:
    def __init__(self): self._entries={}; self._global_pool=[]
    def parse(self,buf):
        t,h,_=check_size(buf,0)
        if t!=RES_TABLE_TYPE: raise ValueError("not a resource table")
        off=h; c,_,cs=check_size(buf,off)
        if c==RES_STRING_POOL_TYPE: self._global_pool=decode_string_pool(buf,off); off+=cs
        while off+8<=len(buf):
            try: c,h,cs=check_size(buf,off)
            except Exception: break
            if cs<=0: break
            if c==RES_TABLE_PACKAGE_TYPE: self._pp(buf,off,cs)
            off+=cs
    def _pp(self,buf,off,csize):
        end=off+csize; pkg=u32(buf,off+8)
        try:
            ts=off+u32(buf,off+268); ks=off+u32(buf,off+276)
            _,_,tc=check_size(buf,ts); _,_,kc=check_size(buf,ks); kp=decode_string_pool(buf,ks)
        except Exception: return
        cur=max(ts+tc,ks+kc)
        while cur+8<=end:
            try: c,h,cs=check_size(buf,cur)
            except Exception: break
            if cs<=0: break
            if c==RES_TABLE_TYPE_TYPE: self._pt(buf,cur,pkg,kp)
            elif c==RES_TABLE_SPARSE_TYPE_TYPE: self._ps(buf,cur,pkg,kp)
            cur+=cs
    @staticmethod
    def _cfg(buf,co):
        """读取 ResTable_config 的 density/sdk/语言/地区 (兼容个别工具的字节序颠倒)。"""
        if co+28>len(buf): return 0,0,"",""
        den=u16(buf,co+14); sdk=u16(buf,co+24)
        try: lang=buf[co+8:co+10].decode("ascii","ignore")
        except Exception: lang=""
        try: reg=buf[co+10:co+12].decode("ascii","ignore")
        except Exception: reg=""
        if not lang.isalpha():
            r=lang[::-1]; lang=r if r.isalpha() else ""
        if not reg.isalpha():
            r=reg[::-1]; reg=r if r.isalpha() else ""
        return den,sdk,lang,reg
    def _val(self,buf,vo,pool):
        dt=buf[vo+3] if vo+4<=len(buf) else 0; data=u32(buf,vo+4); val=None
        if dt in (TYPE_STRING,TYPE_DYN_STRING) and 0<=data<len(pool): val=pool[data]
        return dt,data,val
    def _pt(self,buf,off,pkg,kp):
        tid=buf[off+8]; ec=u32(buf,off+12); es=u32(buf,off+16); csize=u32(buf,off+20)
        den,sdk,lang,reg=self._cfg(buf,off+20); po=off+20+csize; vp=self._global_pool or kp
        try:
            pt,_,_=check_size(buf,po)
            if pt==RES_STRING_POOL_TYPE: vp=decode_string_pool(buf,po)
        except Exception: pass
        tb=off+es-ec*4
        for i in range(ec):
            if tb<0 or tb+i*4+4>len(buf): break
            eo=u32(buf,tb+i*4)
            if eo==0xFFFFFFFF: continue
            e=off+es+eo; vo=e+u16(buf,e); dt,data,val=self._val(buf,vo,vp)
            self._entries.setdefault((pkg<<24)|(tid<<16)|i,[]).append(Entry(dt,data,val,den,sdk,lang,reg))
    def _ps(self,buf,off,pkg,kp):
        tid=buf[off+8]; ec=u32(buf,off+12); es=u32(buf,off+16)
        den,sdk,lang,reg=self._cfg(buf,off+20); vp=self._global_pool or kp
        tb=off+es-ec*4
        for i in range(ec):
            idx=u16(buf,tb+i*4); eo=u16(buf,tb+i*4+2); e=off+es+eo; vo=e+u16(buf,e)
            dt,data,val=self._val(buf,vo,vp)
            self._entries.setdefault((pkg<<24)|(tid<<16)|idx,[]).append(Entry(dt,data,val,den,sdk,lang,reg))
    def entries(self,rid): return self._entries.get(rid,[])
    def resolve_string(self,rid,prefer=None):
        """取字符串资源。prefer='zh' 时按 zh-CN > zh > 默认值 > 其他语言 优先。"""
        _zh=("zh","hz"); _zhcn=("CN","NC"); _zhtw=("TW","WT","HK","KH","MO","OM")
        best=None; bs=-10**9
        for e in self._entries.get(rid,[]):
            if e.value is None: continue
            if prefer=="zh":
                if e.lang in _zh:
                    s=7
                    if e.region in _zhcn: s=8
                    elif e.region in _zhtw: s=6
                elif e.lang=="": s=4
                else: s=2
            else:
                s=0 if e.lang=="" else -1
            if s>bs: bs=s; best=e
        return best.value if best else None
    def names_all(self,rid):
        """资源 id 在全部语言环境下的值列表 [(语言标签, 文本)], 默认语言标签为 '(默认)'。"""
        out=[]
        for e in self._entries.get(rid,[]):
            if e.value is None: continue
            if not e.lang: loc="(默认)"
            else: loc=e.lang+"-"+e.region if e.region else e.lang
            out.append((loc,e.value))
        seen={}
        for l,v in out: seen.setdefault(l,v)
        return list(seen.items())
    _IMG=(".png",".webp",".jpg",".jpeg",".gif",".bmp")
    def resolve_file_path(self,rid,prefer_bitmap=True):
        cs=[e for e in self._entries.get(rid,[]) if e.value and "." in e.value and "/" in e.value]
        if not cs: return None
        if prefer_bitmap:
            bm=[e for e in cs if e.value.lower().endswith(self._IMG)]
            if bm: cs=bm
        cs.sort(key=lambda e:e.density,reverse=True); return cs[0].value
