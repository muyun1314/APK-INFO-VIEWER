from __future__ import annotations
from typing import Dict, List, Optional, Tuple
from .res import (RES_TABLE_TYPE,RES_TABLE_PACKAGE_TYPE,RES_TABLE_TYPE_TYPE,RES_STRING_POOL_TYPE,
    TYPE_STRING,TYPE_DYN_STRING,check_size,decode_string_pool,u16,u32)
FLAG_SPARSE=0x01
FLAG_OFFSET16=0x02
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
            if c==RES_TABLE_TYPE_TYPE:
                try: self._pt(buf,cur,pkg,kp)
                except Exception: pass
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
        tid=buf[off+8]; flags=buf[off+9]; ec=u32(buf,off+12); es=u32(buf,off+16); csize=u32(buf,off+20)
        _,hs,chunk_size=check_size(buf,off); chunk_end=off+chunk_size
        den,sdk,lang,reg=self._cfg(buf,off+20); po=off+20+csize; vp=self._global_pool or kp
        try:
            pt,_,_=check_size(buf,po)
            if pt==RES_STRING_POOL_TYPE: vp=decode_string_pool(buf,po)
        except Exception: pass
        if es>chunk_size or es<hs:
            return
        if flags&FLAG_SPARSE:
            # Sparse type chunks store (entry index, offset/4) pairs. The
            # 0x0204 chunk id is overlayable metadata, not a sparse type.
            table_off=off+hs
            if ec>(es-hs)//4:
                return
            slots=[]
            for j in range(ec):
                idx=u16(buf,table_off+j*4); rel=u16(buf,table_off+j*4+2)*4
                slots.append((idx,rel))
        elif flags&FLAG_OFFSET16:
            table_off=off+hs
            if ec>(es-hs)//2:
                return
            slots=[]
            for idx in range(ec):
                short=u16(buf,table_off+idx*2)
                if short!=0xFFFF:
                    slots.append((idx,short*4))
        else:
            table_off=off+es-ec*4
            if table_off<off+hs or table_off+ec*4>off+es or off+es>chunk_end:
                return
            slots=[]
            for idx in range(ec):
                rel=u32(buf,table_off+idx*4)
                if rel!=0xFFFFFFFF:
                    slots.append((idx,rel))
        for idx,rel in slots:
            e=off+es+rel
            if e+8>chunk_end: continue
            try: entry_size=u16(buf,e); vo=e+entry_size
            except Exception: continue
            if entry_size<8 or vo+8>chunk_end: continue
            dt,data,val=self._val(buf,vo,vp)
            self._entries.setdefault((pkg<<24)|(tid<<16)|idx,[]).append(Entry(dt,data,val,den,sdk,lang,reg))
    def entries(self,rid): return self._entries.get(rid,[])
    def resolve_string(self,rid,prefer=None):
        """取字符串资源。prefer='zh' 时按 简体中文(CN/SG) > 通用 zh > 默认值 > 繁体(TW/HK/MO) > 其他语言。
        繁体排在默认值之后: 很多应用没有简体资源, 默认值本来就是简体中文(如欧路词典
        默认"欧路词典", 只有 zh-TW 是"歐路翻譯"), 拿繁体顶替反而显示错名字。"""
        _zh=("zh","hz"); _zhcn=("CN","NC","SG","GS"); _zhtw=("TW","WT","HK","KH","MO","OM")
        best=None; bs=-10**9
        for e in self._entries.get(rid,[]):
            if e.value is None: continue
            if prefer=="zh":
                if e.lang in _zh:
                    if e.region in _zhcn: s=9
                    elif e.region in _zhtw: s=3
                    else: s=8                       # 通用 zh(无地区)按简体优先
                elif e.lang=="": s=5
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
