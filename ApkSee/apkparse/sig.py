from __future__ import annotations
import hashlib
from typing import List, Tuple
def _rl(b,i):
    f=b[i]; i+=1
    if f<0x80: return f,i
    n=f&0x7F
    if n==0 or n>4: raise ValueError("bad len")
    return int.from_bytes(b[i:i+n],"big"), i+n
def _rtlv(b,i):
    tag=b[i]; i+=1
    if tag&0x1F==0x1F:
        while b[i]&0x80: i+=1
        i+=1
    ln,s=_rl(b,i); e=s+ln
    if e>len(b): raise ValueError("past buffer")
    return tag,s,e,e
def _ch(b,s,e):
    out=[]; i=s
    while i<e:
        t,cs,ce,n=_rtlv(b,i); out.append((t,cs,ce)); i=n
    return out
def _ri(b,s,e): return int.from_bytes(b[s:e],"big")
_ON={"2.5.4.3":"CN","2.5.4.6":"C","2.5.4.7":"L","2.5.4.8":"ST","2.5.4.10":"O","2.5.4.11":"OU","1.2.840.113549.1.9.1":"E"}
_AN={"1.2.840.113549.1.1.11":"SHA256-RSA","1.2.840.113549.1.1.12":"SHA384-RSA","1.2.840.113549.1.1.13":"SHA512-RSA",
"1.2.840.113549.1.1.10":"RSA-PSS","1.2.840.10045.4.3.2":"SHA256-ECDSA","1.2.840.10045.4.3.3":"SHA384-ECDSA",
"1.2.840.10045.4.3.4":"SHA512-ECDSA","1.2.840.113549.1.1.5":"SHA1-RSA"}
def _oid(b,s,e):
    if e==s: return ""
    d=b[s:e]; f=d[0]; parts=[str(f//40),str(f%40)]; v=0
    for x in d[1:]:
        v=(v<<7)|(x&0x7F)
        if x&0x80: continue
        parts.append(str(v)); v=0
    return ".".join(parts)
def _txt(b,s,e):
    for enc in ("utf-8","utf-16-be"):
        try: return b[s:e].decode(enc)
        except Exception: continue
    return b[s:e].decode("latin-1","replace")
def _name(b,s,e):
    parts=[]
    for t,cs,ce in _ch(b,s,e):
        if t!=0x31: continue
        for t2,c2,e2 in _ch(b,cs,ce):
            if t2!=0x30: continue
            k=_ch(b,c2,e2)
            if len(k)<2 or k[0][0]!=0x06: continue
            o=_oid(b,k[0][1],k[0][2]); parts.append(_ON.get(o,o)+"="+_txt(b,k[1][1],k[1][2]))
    return ", ".join(parts)
def _time(tag,b,s,e):
    sp=b[s:e].decode("ascii","replace").rstrip("Z")
    if tag==0x17 and len(sp)>=6:
        yy=int(sp[0:2]); sp=f"{(1900+yy if yy>=70 else 2000+yy):04d}"+sp[2:]
    if len(sp)>=14: return f"{sp[0:4]}-{sp[4:6]}-{sp[6:8]} {sp[8:10]}:{sp[10:12]}:{sp[12:14]}"
    if len(sp)>=8: return f"{sp[0:4]}-{sp[4:6]}-{sp[6:8]}"
    return sp
def parse_certificate(cd):
    info={}; _,cs,ce,_=_rtlv(cd,0); tb=_ch(cd,cs,ce)[0]; f=_ch(cd,tb[1],tb[2]); i=0
    if f and f[0][0]==0xA0:
        vi=_ch(cd,f[0][1],f[0][2])
        if vi: info["version"]=_ri(cd,vi[0][1],vi[0][2])+1
        i+=1
    info["serial"]=format(_ri(cd,f[i][1],f[i][2]),"X"); i+=1
    ao=_ch(cd,f[i][1],f[i][2])
    if ao and ao[0][0]==0x06:
        o=_oid(cd,ao[0][1],ao[0][2]); info["sig_alg"]=_AN.get(o,o)
    i+=1
    info["issuer"]=_name(cd,f[i][1],f[i][2]); i+=1
    vk=_ch(cd,f[i][1],f[i][2])
    if len(vk)==2:
        info["not_before"]=_time(vk[0][0],cd,vk[0][1],vk[0][2]); info["not_after"]=_time(vk[1][0],cd,vk[1][1],vk[1][2])
    i+=1
    info["subject"]=_name(cd,f[i][1],f[i][2]); i+=1
    if i<len(f): info["pubkey_sha256"]=hashlib.sha256(cd[f[i][1]:f[i][2]]).hexdigest()
    info["cert_sha256"]=hashlib.sha256(cd).hexdigest(); info["cert_md5"]=hashlib.md5(cd).hexdigest(); info["cert_sha1"]=hashlib.sha1(cd).hexdigest(); info["cert_der"]=cd
    return info
def parse_pkcs7_certs(blob):
    certs=[]
    try: _,cs,ce,_=_rtlv(blob,0)
    except Exception: return certs
    k=_ch(blob,cs,ce)
    if len(k)<2: return certs
    for t3,a3,b3 in _ch(blob,k[1][1],k[1][2]):
        if t3!=0x30: continue
        for tc,cac,cbc in _ch(blob,a3,b3):
            if tc==0xA0:
                i=cac
                while i<cbc:
                    t,a,b,n=_rtlv(blob,i)
                    if t==0x30: certs.append(blob[i:b])
                    i=n
    return certs
