from __future__ import annotations
import struct
from typing import List
RES_STRING_POOL_TYPE=0x0001; RES_XML_TYPE=0x0003; RES_XML_START_ELEMENT_TYPE=0x0102
RES_XML_RESOURCE_MAP_TYPE=0x0180; RES_TABLE_TYPE=0x0002; RES_TABLE_PACKAGE_TYPE=0x0200
RES_TABLE_TYPE_TYPE=0x0201; TYPE_REFERENCE=0x01; TYPE_ATTRIBUTE=0x02; TYPE_STRING=0x03
TYPE_INT_DEC=0x10; TYPE_INT_HEX=0x11; TYPE_INT_BOOLEAN=0x12; TYPE_DYN_STRING=0x1C; TYPE_DYN_REFERENCE=0x1D
POOL_UTF8_FLAG=0x00000100
def u8(b,o): return b[o]
def u16(b,o): return struct.unpack_from("<H",b,o)[0]
def u32(b,o): return struct.unpack_from("<I",b,o)[0]
def s32(b,o): return struct.unpack_from("<i",b,o)[0]
class ChunkError(Exception): pass
def check_size(buf,off):
    if off+8>len(buf): raise ChunkError("header past buffer")
    t=u16(buf,off); h=u16(buf,off+2); s=u32(buf,off+4)
    if s<h or off+s>len(buf): raise ChunkError(f"bad chunk {s} type 0x{t:04x} at {off}")
    return t,h,s
def decode_string_pool(buf,off):
    t,h,s=check_size(buf,off)
    if t!=RES_STRING_POOL_TYPE: raise ChunkError("not a string pool")
    cnt=u32(buf,off+8); flags=u32(buf,off+16); start=u32(buf,off+20)
    base=off+start; utf8=bool(flags&POOL_UTF8_FLAG); out=[]
    for i in range(cnt):
        p=base+u32(buf,off+28+i*4)
        try: out.append(_du8(buf,p) if utf8 else _du16(buf,p))
        except Exception: out.append("")
    return out
def _l8(b,p):
    n=b[p]
    if n&0x80: n=((n&0x7F)<<8)|b[p+1]; p+=2
    else: p+=1
    return n,p
def _l16(b,p):
    n=u16(b,p)
    if n&0x8000: n=((n&0x7FFF)<<16)|u16(b,p+2); p+=4
    else: p+=2
    return n,p
def _du8(b,p):
    _,p=_l8(b,p); bl,p=_l8(b,p)
    return b[p:p+bl].decode("utf-8","replace").split("\x00")[0]
def _du16(b,p):
    cl,p=_l16(b,p)
    return b[p:p+cl*2].decode("utf-16-le","replace").split("\x00")[0]
