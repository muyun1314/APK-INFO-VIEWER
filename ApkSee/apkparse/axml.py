from __future__ import annotations
from typing import List, Optional
from .res import (RES_XML_START_ELEMENT_TYPE,RES_XML_TYPE,RES_XML_RESOURCE_MAP_TYPE,
    TYPE_INT_BOOLEAN,TYPE_INT_DEC,TYPE_INT_HEX,TYPE_REFERENCE,TYPE_STRING,
    TYPE_DYN_REFERENCE,TYPE_ATTRIBUTE,check_size,decode_string_pool,s32,u16,u32)
ANDROID_NS="http://schemas.android.com/apk/res/android"
class Attrib:
    __slots__=("ns","name","data_type","data","raw_value","resolved","resource_ref")
    def __init__(self): self.ns=""; self.name=""; self.data_type=0; self.data=0; self.raw_value=None; self.resolved=None; self.resource_ref=None
    def as_string(self): return self.resolved if self.resolved is not None else self.raw_value
    def as_int(self):
        if self.data_type in (TYPE_INT_DEC,TYPE_INT_HEX,TYPE_INT_BOOLEAN): return self.data
        if self.resolved is not None:
            s=self.resolved.strip()
            try: return int(s,16) if s.lower().startswith("0x") else int(s)
            except ValueError:
                dg="".join(c for c in s if c.isdigit())
                if dg: return int(dg)
        return None
class Element:
    __slots__=("tag","attrs","children")
    def __init__(self,tag): self.tag=tag; self.attrs=[]; self.children=[]
def _idx(pool,v):
    try: return pool.index(v)
    except ValueError: return None
class AxmlDocument:
    def __init__(self): self.root=None; self.strings=[]; self.resource_ids=[]
    def elements(self,tag):
        if self.root is None: return
        st=[self.root]
        while st:
            e=st.pop()
            if e.tag==tag: yield e
            st.extend(e.children)
def parse_axml(buf):
    doc=AxmlDocument(); t,_,_=check_size(buf,0)
    if t!=RES_XML_TYPE: raise ValueError("not AXML")
    off=8; c,_,_=check_size(buf,off)
    if c!=0x0001: raise ValueError("AXML missing string pool")
    strings=decode_string_pool(buf,off); doc.strings=strings; off+=u32(buf,off+4)
    if off+8<=len(buf):
        c2,_,c2s=check_size(buf,off)
        if c2==RES_XML_RESOURCE_MAP_TYPE:
            hs=u16(buf,off+2); doc.resource_ids=[u32(buf,off+hs+i*4) for i in range((c2s-hs)//4)]; off+=c2s
    ui=_idx(strings,ANDROID_NS); st=[]
    while off+8<=len(buf):
        try: t,h,cs=check_size(buf,off)
        except Exception: break
        if t==RES_XML_START_ELEMENT_TYPE:
            e=_rse(buf,off,h,strings,ui)
            if e is not None:
                if st: st[-1].children.append(e)
                else: doc.root=e
                st.append(e)
            off+=cs
        elif t in (0x0103,0x0101):
            if t==0x0103 and st: st.pop()
            off+=cs
        else: off+=cs if cs>0 else 8
    return doc
def _rse(buf,off,h,strings,ui):
    ext=off+h; name_idx=u32(buf,ext+4); astart=u16(buf,ext+8); acount=u16(buf,ext+12)
    tag=strings[name_idx] if 0<=name_idx<len(strings) else ""; el=Element(tag); ap=ext+astart
    for _ in range(acount):
        a=Attrib(); ns=s32(buf,ap); nm=u32(buf,ap+4); rw=s32(buf,ap+8)
        a.data_type=buf[ap+15]; a.data=u32(buf,ap+16)
        if 0<=ns<len(strings): a.ns=strings[ns]
        if 0<=nm<len(strings): a.name=strings[nm]
        if 0<=rw<len(strings): a.raw_value=strings[rw]
        if a.data_type==TYPE_STRING and 0<=a.data<len(strings): a.resolved=strings[a.data]
        elif a.data_type in (TYPE_REFERENCE,TYPE_DYN_REFERENCE,TYPE_ATTRIBUTE): a.resource_ref=a.data
        elif a.data_type==TYPE_INT_BOOLEAN: a.resolved="true" if a.data!=0 else "false"
        el.attrs.append(a); ap+=20
    return el
