from __future__ import annotations
import base64, hashlib, io, json, os, re, zipfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from . import packer
from .arsc import ResourceTable
from .axml import ANDROID_NS, Attrib, Element, parse_axml
from .res import TYPE_INT_BOOLEAN
from .sig import parse_certificate, parse_pkcs7_certs
try:                                # 矢量图标渲染(可选, 缺 Pillow 时为 None)
    from .vector import render_icon as _render_vector_icon
    from .vector import icon_source as _vector_icon_source
except Exception:
    _render_vector_icon=None; _vector_icon_source=None
SIGNING_MAGIC=b"APK Sig Block 42"   # 规范固定 16 字节, 紧贴中央目录之前
class _ApkZip(zipfile.ZipFile):
    """容忍错误 CRC 的 ZIP 读取器。

    有些重打包/魔改过的 APK(如 电工计算器专业版) 有几百个条目的 CRC 值是错的, 但压缩
    数据本身完好; 标准库读这些条目会抛 BadZipFile("Bad CRC-32"), 之前 resources.arsc
    读失败 -> 整张资源表为空 -> 图标、应用名全都解析不出来。Android 自己的读取并不依赖
    CRC, 这里也把校验跳过, 数据照常解压。
    """
    def open(self, name, mode="r", pwd=None, *, force_zip64=False):
        ef = super().open(name, mode, pwd, force_zip64=force_zip64)
        try:
            ef._expected_crc = None        # ZipExtFile 读完时不再比对 CRC
        except Exception:
            pass
        return ef
# 容器格式: 外面是一层 ZIP, 里面再装 base.apk / split APK / OBB
CONTAINER_KINDS={".xapk":"XAPK", ".apks":"APKS", ".apkm":"APKM"}
_DENSITY_DP={"ldpi":120, "mdpi":160, "tvdpi":213, "hdpi":240, "xhdpi":320,
             "xxhdpi":480, "xxxhdpi":640}
_ABI_TOKENS={"arm64_v8a":"arm64-v8a", "arm64-v8a":"arm64-v8a",
             "armeabi_v7a":"armeabi-v7a", "armeabi-v7a":"armeabi-v7a",
             "armeabi":"armeabi", "x86":"x86", "x86_64":"x86_64",
             "mips":"mips", "mips64":"mips64"}
def human_size(n):
    x=float(n)
    for u in ("B","KB","MB","GB"):
        if x<1024 or u=="GB": return f"{x:.0f} {u}" if u=="B" else f"{x:.2f} {u}"
        x/=1024
    return f"{n} B"
def _split_dims(text):
    """从 split 名 / android:split 值里认出 ABI、语言、密度。

    形如 config.arm64_v8a / config.zh / config.zh.rCN / config.xxhdpi。"""
    abi=lang=den=""
    low=(text or "").lower()
    # ABI 名里本身带下划线/连字符(arm64_v8a), 按整段匹配, 长的优先, 免得
    # 先把 x86_64 认成 x86。
    for tok in sorted(_ABI_TOKENS,key=len,reverse=True):
        key=tok.replace("-","_")
        if re.search(r"(^|[._-])"+re.escape(key)+r"($|[._-])",low):
            abi=_ABI_TOKENS[tok]; break
    for tok in re.split(r"[.\-_]",text or ""):
        low=tok.lower()
        if low in _DENSITY_DP:
            den=low
        elif re.fullmatch(r"[a-z]{2,3}",tok) and tok not in ("and","for"):
            if not lang: lang=tok
        elif re.fullmatch(r"r[A-Z]{2}",tok) and lang:
            lang=lang+"-"+tok[1:]
    return abi,lang,den
def split_line(s):
    """一行描述一个分包: 名字 + 明确的 ABI/语言/密度/类型。

    这里刻意只用中性词(config / feature / standalone): 界面有 16 种语言,
    中文写死会混进英文界面; ABI/密度本来就是英文术语, 各语言都这么叫。"""
    attrs=[]
    if s.get("kind"):attrs.append(s["kind"])
    if s.get("abi"):attrs.append("ABI "+s["abi"])
    if s.get("lang"):attrs.append(s["lang"])
    if s.get("density"):
        d=s["density"]; dp=_DENSITY_DP.get(d)
        attrs.append("%s%s"%(d, " (%ddpi)"%dp if dp else ""))
    if s.get("required") is True:attrs.append("required")
    return "%s%s"%(s.get("name",""), ("  ["+", ".join(attrs)+"]") if attrs else "")
def _attr(el,name,ns=ANDROID_NS):
    for a in el.attrs:
        if a.name==name and a.ns==ns: return a
    return None
@dataclass
class ApkInfo:
    path:str=""; file_size:int=0; sha256:str=""; package:str=""; app_name:str=""
    app_name_default:str=""
    version_name:str=""; version_code:str=""; min_sdk:Optional[int]=None; target_sdk:Optional[int]=None
    max_sdk:Optional[int]=None; compile_sdk:str=""; build_version:str=""; permissions:List[str]=field(default_factory=list)
    features:List[str]=field(default_factory=list); architectures:List[str]=field(default_factory=list)
    launchable_activity:str=""; debuggable:Optional[bool]=None; allow_backup:Optional[bool]=None
    icon_bytes:Optional[bytes]=None; icon_path:str=""; icon_kind:str=""; adaptive_icon:bool=False
    sign_v1:bool=False; sign_v2:bool=False; sign_v3:bool=False; sign_v31:bool=False; sign_v4:bool=False
    cert:Dict[str,str]=field(default_factory=dict); sdk_level_name:str=""; error:str=""
    signing_consistency:Optional[dict]=None
    md5:str=""; sha1:str=""
    app_class:str=""
    packers:List[dict]=field(default_factory=list)
    fake_packers:List[str]=field(default_factory=list)
    packer_hint:str=""
    supports_screens:str=""; locale_list:str=""
    app_names_all:List[list]=field(default_factory=list)
    phase:str="full"
    # 容器格式(xapk/apks/apkm)专用; 普通 apk 全为空
    container_kind:str=""
    inner_apk:str=""
    splits:List[dict]=field(default_factory=list)
    obb:List[dict]=field(default_factory=list)
    # 图标来源(内部用, 不进报告): 声明的资源 id / 是否真的从资源里取到了 /
    # 图标来自哪个分包
    icon_rid:int=0
    round_rid:int=0
    icon_from_resource:bool=False
    icon_split:str=""
    def signatures_summary(self):
        p=[]
        if self.sign_v1:p.append("v1 (JAR)")
        if self.sign_v2:p.append("v2")
        if self.sign_v3:p.append("v3")
        if self.sign_v31:p.append("v3.1")
        if self.sign_v4:p.append("v4 (.idsig)")
        return ", ".join(p) if p else "未检测到签名 (unsigned)"
    def to_text(self):
        import datetime
        L=["=" * 50, "  APK 信息报告 · APK INFO VIEWER", "=" * 50]
        if self.path:L.append(f"文件路径      : {self.path}")
        L.append(f"生成时间      : {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        if self.app_name:
            L.append(f"应用名称      : {self.app_name}")
            if self.app_name_default and self.app_name_default!=self.app_name:
                L.append(f"应用名称(默认): {self.app_name_default}")
        L.append(f"包名          : {self.package}"); L.append(f"版本名        : {self.version_name}")
        L.append(f"版本号        : {self.version_code}")
        if self.container_kind:
            L.append(f"打包格式      : {self.container_kind}")
            if self.inner_apk:L.append(f"主包          : {self.inner_apk}")
            if self.splits:
                L.append(f"分包 ({len(self.splits)}):")
                for s in self.splits:L.append("  - " + split_line(s))
            else:
                L.append("分包          : 无 (单 APK 容器)")
            if self.obb:
                L.append(f"OBB 数据包 ({len(self.obb)}):")
                for o in self.obb:L.append(f"  - {o.get('name','')} ({human_size(o.get('size',0))})")
        L.append(f"minSdkVersion : {self.min_sdk if self.min_sdk is not None else '-'}")
        L.append(f"targetSdk     : {self.target_sdk if self.target_sdk is not None else '-'}")
        if self.max_sdk is not None:L.append(f"maxSdkVersion : {self.max_sdk}")
        if self.sdk_level_name:L.append(f"SDK 版本      : {self.sdk_level_name}")
        L.append(f"ABI 架构      : {', '.join(self.architectures) or '无'}")
        if self.launchable_activity:L.append(f"启动 Activity : {self.launchable_activity}")
        if self.app_class:L.append(f"入口 Application: {self.app_class}")
        L.append(f"文件大小      : {human_size(self.file_size)}"); L.append(f"文件 SHA-256  : {self.sha256}")
        if self.md5:L.append(f"文件 MD5      : {self.md5}")
        if self.sha1:L.append(f"文件 SHA-1    : {self.sha1}")
        if self.supports_screens:L.append(f"屏幕支持      : {self.supports_screens}")
        if self.locale_list:L.append(f"语言清单      : {self.locale_list}")
        if self.app_names_all:
            L.append(f"应用名多语言  : {len(self.app_names_all)} 种")
            for l,v in self.app_names_all[:12]:L.append(f"  - [{l}] {v}")
            if len(self.app_names_all)>12:
                L.append(f"  … 其余 {len(self.app_names_all)-12} 种见「查壳 / 清单」页")
        if self.packers:
            L.append("");L.append("查壳结果:")
            for p in self.packers:
                L.append(f"  - {p['vendor']} (置信度 {p['confidence']}, 分值 {p['score']}) — {', '.join(p['evidence'])}")
            if self.fake_packers:
                for f in self.fake_packers:L.append(f"  [!!] {f}")
            L.append("  说明: 检测到加固 = 业务代码被壳保护, 静态信息仍完整但代码不可见")
        elif self.packer_hint:
            L.append("");L.append(f"查壳结果: 未识别厂商特征, 但 {self.packer_hint}")
        elif not self.error:
            L.append("");L.append("查壳结果: 未检测到已知加固/壳特征 (未加固或自定义壳)")
        L.append(f"签名方案      : {self.signatures_summary()}")
        if self.signing_consistency:
            sc=self.signing_consistency
            mark={"ok":"[OK]","mismatch":"[!!]","suspicious":"[!!]","single":"[--]","none":"[--]"}.get(sc.get("status",""),"")
            tag={"ok":"各渠道证书一致","mismatch":"证书不一致, 疑似重签名/破解版","suspicious":"疑似破解版(重签名)",
                 "single":"仅单一签名渠道","none":"未签名"}.get(sc.get("status",""),"")
            L.append(f"签名一致性    : {mark} {tag} — {sc.get('detail','')}")
        for k,cn in (("subject","证书主体"),("issuer","颁发者"),("serial","序列号"),("sig_alg","签名算法"),("not_before","生效时间"),("not_after","到期时间"),("cert_md5","证书 MD5"),("cert_sha1","证书 SHA-1"),("cert_sha256","证书 SHA-256")):
            if self.cert.get(k):L.append(f"{cn:<13}: {self.cert[k]}")
        if self.permissions:
            L.append("");L.append(f"权限列表 ({len(self.permissions)}):")
            for x in self.permissions:L.append(f"  - {x}")
        return "\n".join(L)
    def to_dict(self,include_icon_base64=False):
        d={"path":self.path,"file_size":self.file_size,"sha256":self.sha256,"package":self.package,"app_name":self.app_name,
        "app_name_default":self.app_name_default,"version_name":self.version_name,"version_code":self.version_code,"min_sdk":self.min_sdk,"target_sdk":self.target_sdk,
        "max_sdk":self.max_sdk,"compile_sdk":self.compile_sdk,"build_version":self.build_version,"sdk_level_name":self.sdk_level_name,
        "permissions":self.permissions,"features":self.features,"architectures":self.architectures,"launchable_activity":self.launchable_activity,
        "debuggable":self.debuggable,"allow_backup":self.allow_backup,"icon_path":self.icon_path,"icon_kind":self.icon_kind,
        "adaptive_icon":self.adaptive_icon,"signatures":self.signatures_summary(),"sign_v1":self.sign_v1,"sign_v2":self.sign_v2,
        "sign_v3":self.sign_v3,"sign_v31":self.sign_v31,"sign_v4":self.sign_v4,
        "signing_consistency":self.signing_consistency,
        "md5":self.md5,"sha1":self.sha1,"app_class":self.app_class,
        "packers":self.packers,"fake_packers":self.fake_packers,"packer_hint":self.packer_hint,
        "supports_screens":self.supports_screens,"locale_list":self.locale_list,
        "app_names_all":self.app_names_all,
        "container_kind":self.container_kind,"inner_apk":self.inner_apk,
        "splits":self.splits,"obb":self.obb,
        "certificate":{k:v for k,v in self.cert.items() if k!="cert_der"},"error":self.error}
        if include_icon_base64 and self.icon_bytes: d["icon_base64"]=base64.b64encode(self.icon_bytes).decode("ascii")
        return d
class ApkReader:
    def __init__(self,path): self.path=path
    def read(self):
        return self._safe(True)
    def read_quick(self):
        return self._safe(False)
    def _safe(self,full):
        """兜底: 任何意料之外的解析异常都折叠成 info.error, 绝不向调用方抛出。
        (畸形/加密/截断的 APK 只会得到一条错误信息, 不会打断 CLI 或子进程)"""
        try:
            return self._read(full)
        except Exception as e:
            info=ApkInfo(path=self.path); info.phase="full" if full else "quick"
            info.error="解析失败: %s: %s"%(type(e).__name__,e)
            try: info.file_size=os.path.getsize(self.path)
            except OSError: pass
            return info
    def _read(self,full):
        info=ApkInfo(path=self.path); info.phase="full" if full else "quick"
        try:
            zf=_ApkZip(self.path)
        except (OSError,zipfile.BadZipFile):
            info.error="文件不是有效的 APK (非 ZIP 容器)"; return info
        try:
            names=zf.namelist()
            kind=_container_kind(self.path,names)
            if kind:
                return self._read_bundle(info,zf,names,full,kind)
            return self._parse_zip(info,zf,names,full)
        finally:
            zf.close()
    def _read_bundle(self,info,zf,names,full,kind):
        """xapk / apks / apkm: 外层是 ZIP, 真正的包在里面。

        两种布局都要认: xapk / apkm 是根目录平铺(base.apk + split_config.*.apk);
        bundletool 的 .apks 分 splits/(base-master.apk) 与 standalones/ 两个子目录。
        主包解析失败就换下一个内层 APK 重试 —— 用户不该被赶去手动解包。"""
        inner=[n for n in names if n.lower().endswith(".apk") and not n.endswith("/")]
        obb=[]
        for n in names:
            if n.lower().endswith(".obb") and not n.endswith("/"):
                try: sz=zf.getinfo(n).file_size
                except Exception: sz=0
                obb.append({"name":n,"size":sz})
        if not inner:
            info.error="容器里没有找到任何 APK"; return info
        order=self._bundle_order(zf,names,inner)
        last=None
        for cand in order:
            try: blob=zf.read(cand)
            except Exception: continue
            try: izf=_ApkZip(io.BytesIO(blob))
            except Exception: continue
            try:
                inames=izf.namelist()
                if "AndroidManifest.xml" not in inames: continue
                sub=ApkInfo(path=self.path); sub.phase=info.phase
                aout={}
                res=self._parse_zip(sub,izf,inames,full,sig_blob=blob,arsc_out=aout)
                if getattr(res,"error",""):
                    last=res; continue
                res.container_kind=kind
                res.inner_apk=cand
                res.obb=obb
                res.splits=self._split_meta(zf,inner,cand,parse=full)
                # 有的包把启动图标只放进某个密度 split(高德地图这个 .apks 就是:
                # base 的资源表里查不到 icon 那个 id, xxhdpi split 里才有)。
                # base 取不到图标时, 把各 split 的资源表合起来再找一次。
                # quick 不做: 要读/解析好几个 split 资源表, 会把首屏拖慢一秒多;
                # 完整解析在后台进程里跑, 图标很快会补上。
                if (res.icon_rid or res.round_rid) and not res.icon_from_resource:
                    try: self._icon_from_splits(res,zf,inner,cand,base_blob=blob,
                                                density_only=not full,base_arsc=aout.get("arsc"))
                    except Exception: pass
                # base 里没有本地库时, ABI 由各 split 提供; 合并后徽章行才不会写"通用"
                if res.splits:
                    got=[s["abi"] for s in res.splits if s.get("abi")]
                    if got:
                        merged=list(res.architectures or [])
                        for a in got:
                            if a not in merged: merged.append(a)
                        res.architectures=merged
                return res
            finally:
                izf.close()
        if last is not None:
            last.container_kind=kind; last.inner_apk=order[0] if order else ""
            last.obb=obb; last.splits=self._split_meta(zf,inner,last.inner_apk,parse=False)
            return last
        info.error="容器里没有可解析的 APK (内层文件损坏或缺少清单)"; return info
    @staticmethod
    def _bundle_order(zf,names,inner):
        """选主包的优先级; 越靠前越可能是 base。"""
        cands=[]
        def add(p):
            if p and p in inner and p not in cands: cands.append(p)
        add("base.apk"); add("splits/base-master.apk"); add("base-master.apk")
        for n in inner:
            if n.count("/")<=1 and n.lower().rsplit("/",1)[-1]=="base.apk": add(n)
        # xapk / apkm 的 manifest.json 里通常写着哪个文件是 base
        try:
            raw=zf.read("manifest.json")
            data=json.loads(raw.decode("utf-8","replace"))
            for k in ("split_apks","apks","files"):
                for it in (data.get(k) or []) if isinstance(data,dict) else []:
                    if isinstance(it,dict):
                        fid=str(it.get("id") or it.get("split") or "")
                        fn=str(it.get("file") or it.get("name") or "")
                        if fid in ("base","") and fn:
                            add(fn)
                            for n in inner:
                                if n.rsplit("/",1)[-1]==fn: add(n)
        except Exception:
            pass
        for n in inner:
            if n.lower().endswith("base.apk") or "/base-" in n.lower(): add(n)
        for n in inner:
            if n.count("/")<=1: add(n)
        for n in sorted(inner,key=lambda x:(-zf.getinfo(x).file_size,x)):
            add(n)
        return cands
    @staticmethod
    def _icon_from_splits(info,outer,inner,base,base_blob=None,density_only=False,base_arsc=None):
        """base 的资源表里没有图标, 就到各 split 的资源表里找。

        density_only=True(quick 阶段)只翻密度分包 —— 启动图标只可能按密度分发,
        语言/ABI 分包不会有, 少读几个包能让首屏快一秒多。

        base_blob 是已经读进内存的 base APK, 传进来就不必再把 130MB 解压一遍。

        代价: 要把 split 的整包读进内存(ZIP 不能随机读清单)。所以只在内层
        APK 不超过 200MB、累计不超过 256MB 时做, 且只在本就需要兜底时做。"""
        tables=[]; zips=[]; split_names=[]
        base_zf=None
        try:
            if base_blob is not None:
                base_zf=_ApkZip(io.BytesIO(base_blob))
            else:
                base_zf=_ApkZip(io.BytesIO(outer.read(base)))
            zips.append(base_zf)
            cached=getattr(info,"_arsc_cache",None)
            if base_arsc is not None:
                tables.append(base_arsc)
            elif cached is not None:
                tables.append(cached)
            else:
                try:
                    t=ResourceTable(); t.parse(base_zf.read("resources.arsc")); tables.append(t)
                except Exception: pass
            budget=256*1024*1024
            for n in inner:
                if n==base: continue
                if density_only and not _split_dims(n.rsplit("/",1)[-1])[2]:
                    continue
                try: size=outer.getinfo(n).file_size
                except Exception: size=0
                if size<=0 or size>200*1024*1024 or size>budget: continue
                budget-=size
                try:
                    z=_ApkZip(io.BytesIO(outer.read(n)))
                except Exception:
                    continue
                zips.append(z); split_names.append(n)
                try:
                    if "resources.arsc" in z.namelist():
                        t=ResourceTable(); t.parse(z.read("resources.arsc")); tables.append(t)
                except Exception: pass
            if len(tables)<=1:
                return False
            mz=_MultiZip(zips)
            ApkReader._load_icon(info,mz,_MultiArsc(tables),
                                 info.icon_rid,info.round_rid,mz.namelist(),None)
            if info.icon_from_resource and info.icon_bytes:
                # 记下图标实际来自哪个分包(报告里可以说明)
                path=info.icon_path
                try: in_base=path in base_zf.namelist()
                except Exception: in_base=False
                if not in_base:
                    for z,n in zip(zips[1:],split_names):
                        try:
                            if path in z.namelist():
                                info.icon_split=n; break
                        except Exception: pass
                return True
            return False
        finally:
            for z in zips:
                try: z.close()
                except Exception: pass
    @staticmethod
    def _split_meta(zf,inner,base,parse=False):
        """分包清单: 先用名字识别维度, 完整解析时再读每个 split 的清单校正。"""
        out=[]
        parsed=0
        for n in inner:
            if n==base: continue
            short=n.rsplit("/",1)[-1]
            stem=short[:-4] if short.lower().endswith(".apk") else short
            d={"name":n,"size":0,"kind":"","abi":"","lang":"","density":"","required":None,"split":""}
            try: d["size"]=zf.getinfo(n).file_size
            except Exception: pass
            abi,lang,den=_split_dims(stem)
            d["abi"],d["lang"],d["density"]=abi,lang,den
            if short.lower().startswith("standalone"): d["kind"]="standalone"
            elif short.lower().startswith("feature"): d["kind"]="feature"
            # 只读清单, 但 ZIP 不支持随机读, 只能把整个条目读进来。给个上限:
            # 超过 64MB 的 split 基本是大资源包, 按文件名判断已经够用, 别为它吃内存。
            if parse and (d["size"] or 0) <= 64*1024*1024 and parsed < 80:
                parsed+=1
                try:
                    blob=zf.read(n)
                    with _ApkZip(io.BytesIO(blob)) as iz:
                        doc=parse_axml(iz.read("AndroidManifest.xml"))
                    root=doc.root
                    sp=_attr(root,"split")
                    if sp is not None:
                        val=sp.as_string() or sp.raw_value or ""
                        d["split"]=val
                        a2,l2,d2=_split_dims(val)
                        d["abi"]=a2 or d["abi"]; d["lang"]=l2 or d["lang"]; d["density"]=d2 or d["density"]
                    fs=_attr(root,"isFeatureSplit")
                    if fs is not None and fs.data: d["kind"]="feature"
                    elif not d["kind"]: d["kind"]="config"
                    cfg=_attr(root,"configForSplit")
                    if cfg is not None and (cfg.as_string() or cfg.raw_value):
                        d["for"]=cfg.as_string() or cfg.raw_value
                    app=_attr(root,"application")
                    if app is not None:
                        rq=_attr(app,"isSplitRequired")
                        if rq is not None: d["required"]=bool(rq.data)
                except Exception:
                    d["kind"]=d["kind"] or "config"
            else:
                d["kind"]=d["kind"] or "config"
            out.append(d)
        return out
    def _parse_zip(self,info,zf,names,full,sig_blob=None,arsc_out=None):
        try:
            try: info.file_size=os.path.getsize(self.path)
            except OSError: info.file_size=0
            zmap=_zip_map(zf)
            man=self._first(zf,"AndroidManifest.xml")
            if man is None:
                info.error=("AndroidManifest.xml 读取失败 (ZIP 条目损坏)"
                            if "AndroidManifest.xml" in names else "APK 内缺少 AndroidManifest.xml")
                return info
            try:
                doc=parse_axml(man)
            except Exception as e:
                info.error="AndroidManifest.xml 解析失败 (AXML): %s"%e; return info
            root=doc.root
            if root is None or root.tag!="manifest": info.error="AndroidManifest.xml 解析失败"; return info
            icon_id=None; round_id=None; label_ref=None
            if full:
                try: info.sha256,info.md5,info.sha1,size=self._hashes()
                except OSError as e: info.error="无法读取文件: %s"%e; return info
                info.file_size=size
                arsc=ResourceTable(); ab=self._first(zf,"resources.arsc")
                if ab is not None:
                    try: arsc.parse(ab)
                    except Exception: arsc=ResourceTable()
            else:
                arsc=ResourceTable()
            # 应用名/图标往往都是资源引用, 必须先把资源表读出来再解析文字,
            # 否则 quick 阶段只能拿到包名(或 activity 里某个占位字符串)。
            _pre_app=next(iter(doc.elements("application")),None)
            if _pre_app is not None:
                _al=_attr(_pre_app,"label"); _ai=_attr(_pre_app,"icon"); _ar=_attr(_pre_app,"roundIcon")
                if _al is not None and _al.resource_ref: label_ref=_al.resource_ref
                if _ai is not None and _ai.resource_ref: icon_id=_ai.resource_ref
                if _ar is not None and _ar.resource_ref: round_id=_ar.resource_ref
            if not full and (label_ref or icon_id or round_id):
                try:
                    ab=self._first(zf,"resources.arsc")
                    if ab is not None: arsc.parse(ab)
                except Exception: pass
            def res(a,prefer=None):
                if a is None: return None
                if a.resolved is not None: return a.resolved
                if a.raw_value is not None: return a.raw_value
                if a.resource_ref: return arsc.resolve_string(a.resource_ref,prefer)
                return None
            info.package=self._text(root,"package",ns="")
            info.version_name=self._text(root,"versionName") or ""
            info.version_code=self._coded(_attr(root,"versionCode"))
            info.build_version=self._text(root,"platformBuildVersionName") or ""
            pbc=self._text(root,"platformBuildVersionCode")
            if pbc: info.compile_sdk=pbc
            for us in doc.elements("uses-sdk"):
                a=_attr(us,"minSdkVersion")
                if a: info.min_sdk=a.as_int()
                a=_attr(us,"targetSdkVersion")
                if a: info.target_sdk=a.as_int()
                a=_attr(us,"maxSdkVersion")
                if a: info.max_sdk=a.as_int()
            perms=[]
            for tag in ("uses-permission","uses-permission-sdk-23"):
                for el in doc.elements(tag):
                    v=res(_attr(el,"name"))
                    if v: perms.append(v)
            info.permissions=sorted(set(perms))
            feats=[]
            for el in doc.elements("uses-feature"):
                v=res(_attr(el,"name"))
                if v: feats.append(v)
            info.features=sorted(set(feats))
            app_name=""; app_name_default=""
            for app in doc.elements("application"):
                lab=_attr(app,"label")
                app_name=res(lab,"zh") or ""
                app_name_default=res(lab) or ""
                if lab is not None and lab.resource_ref: label_ref=lab.resource_ref
                na=_attr(app,"name")
                if na is not None:
                    v=na.as_string() or na.resolved or na.raw_value
                    if v: info.app_class=(info.package+v) if v.startswith(".") else v
                ll=_attr(app,"localeList")
                if ll is not None:
                    info.locale_list=ll.as_string() or ll.resolved or ll.raw_value or ""
                ic=_attr(app,"icon")
                if ic and ic.resource_ref: icon_id=ic.resource_ref
                ri=_attr(app,"roundIcon")
                if ri and ri.resource_ref: round_id=ri.resource_ref
                dbg=_attr(app,"debuggable")
                if dbg: info.debuggable=(dbg.data_type==TYPE_INT_BOOLEAN and dbg.data!=0)
                ab2=_attr(app,"allowBackup")
                if ab2: info.allow_backup=(ab2.data_type==TYPE_INT_BOOLEAN and ab2.data!=0)
                break
            if not app_name:
                for act in doc.elements("activity"):
                    v=res(_attr(act,"label"),"zh")
                    if v: app_name=v; break
            info.app_name=app_name or info.package
            info.app_name_default=app_name_default
            info.launchable_activity=self._find_launcher(doc,info.package)
            if full and label_ref:
                try: info.app_names_all=[[l,v] for l,v in arsc.names_all(label_ref)]
                except Exception: pass
            if full:
                for el in doc.elements("supports-screens"):
                    tags=[]
                    for a,cn in (("smallScreens","小屏"),("normalScreens","普通屏"),
                                 ("largeScreens","大屏"),("xlargeScreens","特大屏")):
                        at=_attr(el,a)
                        if at is not None:
                            truthy=(at.data!=0) if at.data_type==TYPE_INT_BOOLEAN else True
                            if truthy: tags.append(cn)
                    extras=[]
                    for a,cn in (("anyDensity","任意密度"),("resizeable","可调整大小"),("compatibleWidthLimitDp","宽度上限")):
                        if _attr(el,a) is not None: extras.append(cn)
                    info.supports_screens=(", ".join(tags) if tags else "未声明 (默认支持全部)")
                    if extras: info.supports_screens+="; "+", ".join(extras)
            archs=set()
            for n in names:
                if n.startswith("lib/") and len(n.split("/"))>=3: archs.add(n.split("/")[1])
            order=["arm64-v8a","armeabi-v7a","armeabi","x86","x86_64","mips"]
            info.architectures=[a for a in order if a in archs]+sorted(archs-set(order))
            if icon_id or round_id:
                self._load_icon(info,zf,arsc,icon_id,round_id,names,zmap)
            elif not full:
                fb=_fallback_icon(names)
                if fb:
                    try: info.icon_bytes=zf.read(fb); info.icon_path=fb; info.icon_kind=_kind_of(fb,info.icon_bytes)
                    except Exception: pass
            if full:
                self._read_signatures(info,self.path,names,zf,blob=sig_blob)
                self._detect_packers(info,zf,names)
                info.sdk_level_name=_sdk_level_name(info.target_sdk or info.min_sdk)
            if arsc_out is not None: arsc_out["arsc"]=arsc   # 容器兜底找图标时复用, 不重新解析
            return info
        finally:
            zf.close()
    def _hashes(self,chunk=1024*1024):
        """流式算三种哈希, 避免把整个 APK 读进内存 (2GB 的包不会撑爆内存)。"""
        h256=hashlib.sha256(); hmd5=hashlib.md5(); h1=hashlib.sha1(); n=0
        with open(self.path,"rb") as f:
            while True:
                b=f.read(chunk)
                if not b: break
                n+=len(b); h256.update(b); hmd5.update(b); h1.update(b)
        return h256.hexdigest(),hmd5.hexdigest(),h1.hexdigest(),n
    @staticmethod
    def _detect_packers(info,zf,names):
        try:
            so_names={n.rsplit("/",1)[-1].lower() for n in names
                      if n.startswith("lib/") and n.lower().endswith(".so")}
            paths="\n".join(n.lower() for n in names)
            scout=_DexScout(zf,names)
            info.packers,info.fake_packers=packer.detect(so_names,paths,info.app_class,scout.hit)
            if not info.packers:
                h=packer.structure_hint(scout.total,info.file_size,0)
                info.packer_hint=h or ""
        except Exception as e:
            info.packer_hint=f"查壳扫描异常: {e}"
    @staticmethod
    def _first(zf,name):
        # 损坏的 ZIP 条目会抛 BadZipFile / zlib.error / RuntimeError, 不能只 catch KeyError
        try: return zf.read(name)
        except Exception: return None
    def _text(self,el,name,ns=ANDROID_NS):
        a=_attr(el,name,ns)
        if a is None: return None
        return a.resolved if a.resolved is not None else a.raw_value
    @staticmethod
    def _coded(a):
        if a is None: return ""
        if a.resolved is not None: return a.resolved
        if a.raw_value is not None: return a.raw_value
        i=a.as_int(); return "" if i is None else str(i)
    def _resolved_or_ref(self,a,arsc,prefer=None):
        if a is None: return None
        if a.resolved is not None: return a.resolved
        if a.raw_value is not None: return a.raw_value
        if a.resource_ref: return arsc.resolve_string(a.resource_ref,prefer)
        return None
    @staticmethod
    def _find_launcher(doc,package):
        for act in list(doc.elements("activity"))+list(doc.elements("activity-alias")):
            for flt in act.children:
                if flt.tag!="intent-filter": continue
                hm=any(_attr(c,"name") and _attr(c,"name").as_string()=="android.intent.action.MAIN" for c in flt.children if c.tag=="action")
                hl=any(_attr(c,"name") and _attr(c,"name").as_string()=="android.intent.category.LAUNCHER" for c in flt.children if c.tag=="category")
                if hm and hl:
                    na=_attr(act,"name"); comp=na.as_string() if na else None
                    if comp: return package+comp if comp.startswith(".") else comp
        return ""
    @staticmethod
    def _bitmap_head(zf,p):
        """按文件头认位图。资源路径被混淆掉扩展名时只能靠这个。"""
        try:
            with zf.open(p) as f: return f.read(12)
        except Exception:
            return b""
    @staticmethod
    def _load_icon(info,zf,arsc,icon_id,round_id,names,zmap=None):
        #  MT 管理器这类包把资源名改成无扩展名的乱码(如 ۧ֨ܶ), 且没有 res/ 目录。
        #  只认扩展名 / 只认 /anydpi-v26/ 的做法会全部落空, 这里改为:
        #  自适应图标 -> 直接解析 ARSC 指向的 xml 看根标签;
        #  位图 -> 文件头识别, 在 icon/roundIcon 的全部 density 变体里挑最大的。
        #  NP 管理器这类包更进一步: ZIP 条目名的字节本身就不是合法 UTF-8(如 \xdb\xa6\xdb\xa7),
        #  zipfile 按 cp437 解码后拿到 "█ª█º", 而 ARSC 里存的是同样字节的 UTF-8 文本,
        #  两边字符串永远不相等 —— 所以再按"原始字节"兜一次。
        info.icon_rid=int(icon_id or 0); info.round_rid=int(round_id or 0)
        def hit(p):
            return _zip_name(zmap,names,p)
        def is_adaptive(rid):
            if not rid: return False
            for e in arsc.entries(rid):
                p=e.value
                if not p: continue
                q=hit(p)
                if not q: continue
                # 不靠扩展名判: 资源名可能被混淆成没有 .xml 的乱码, 直接看内容。
                # 位图在这类包里也常被改成无扩展名, 先按大小排除巨物, 再试解析 AXML,
                # 解析失败(比如其实是 PNG)自然跳过。
                try:
                    if zf.getinfo(q).file_size > (4<<20): continue
                    d=parse_axml(zf.read(q))
                    if getattr(getattr(d,"root",None),"tag","")=="adaptive-icon":
                        return True
                except Exception: pass
            return False
        icon_ad=is_adaptive(icon_id)
        round_ad=is_adaptive(round_id)
        # android:icon 才是启动器实际显示的图标, roundIcon 只是圆形图标的兜底。
        # 有的包把 icon 换成了新位图, roundIcon 却还留着旧的 adaptive-icon(数据清理
        # 就是这样: icon=Slime 位图, roundIcon=绿色机器人自适应图标), 手机上看到的是
        # Slime, 所以只有 icon 本身是自适应图标时才优先渲染它; 否则优先 icon 的位图。
        if icon_ad:
            info.adaptive_icon=True
            if ApkReader._maybe_vector_icon(
                    info,zf,arsc,icon_id,round_id,names,zmap,force=True,ids=(icon_id,)):
                return
        def pick_bitmap(rids):
            chosen=None; chosen_zip=None; best=-1
            for rid in rids:
                if not rid: continue
                for e in arsc.entries(rid):
                    p=e.value
                    if not p: continue
                    q=hit(p)
                    if not q: continue
                    head=b"" if _is_bitmap(p) else ApkReader._bitmap_head(zf,q)
                    ok=(head[:8]==b"\x89PNG\r\n\x1a\n" or
                        (head[:4]==b"RIFF" and head[8:12]==b"WEBP") or
                        head[:3]==b"\xff\xd8\xff")
                    if not (_is_bitmap(p) or ok): continue
                    try: fs=zf.getinfo(q).file_size
                    except Exception: continue
                    if fs>best: best,chosen,chosen_zip=fs,p,q
            return chosen, chosen_zip
        chosen=None; chosen_zip=None
        if icon_id:
            chosen,chosen_zip=pick_bitmap((icon_id,))
        if chosen is None and not icon_ad:
            if round_ad:
                info.adaptive_icon=True
                if ApkReader._maybe_vector_icon(
                        info,zf,arsc,icon_id,round_id,names,zmap,force=True,ids=(round_id,)):
                    return
            if round_id:
                chosen,chosen_zip=pick_bitmap((round_id,))
        if chosen is None:
            # 这里不再退回 _fallback_icon: 清单里声明了 icon 却解析不出来时,
            # 随便挑一张 res/ 里的图只会显示成"进度条关闭按钮"这类错图。
            # 容器包会由 _read_bundle 再去各 split 的资源表里找一次。
            chosen=None
        if chosen:
            try:
                info.icon_bytes=zf.read(chosen_zip or chosen)
                info.icon_path=chosen; info.icon_kind=_kind_of(chosen,info.icon_bytes)
                info.icon_from_resource=True
            except Exception: pass
        # 位图没有 / 太小(如混淆包里 12x12 的空白九宫格)时, 把矢量图标渲染成位图。
        # So Novel 这类包 application@icon 一条位图都没有, 链路全是 <vector>/<adaptive-icon>。
        ApkReader._maybe_vector_icon(info,zf,arsc,icon_id,round_id,names,zmap)
    @staticmethod
    def _maybe_vector_icon(info,zf,arsc,icon_id,round_id,names,zmap=None,force=False,ids=None):
        """图标字节缺失 / 小到没法看 / 只是一张纯色图时, 用 <vector>/<adaptive-icon>/<layer-list>
        渲染一张 216px PNG。Moon Reader Pro 这类包的图标是"自适应图标 + 纯色背景 PNG",
        按位图取只会拿到那块底色, 必须合成 foreground 才看得出是图标。"""
        if (not force and not _icon_is_blank(info.icon_bytes)) or _render_vector_icon is None:
            return False
        for rid in (ids if ids is not None else (icon_id,round_id)):
            if not rid: continue
            try:
                png=_render_vector_icon(zf,arsc,lambda p:_zip_name(zmap,names,p),rid)
            except Exception:
                png=None
            if not png: continue
            info.icon_bytes=png; info.icon_kind="png"
            try:
                src=_vector_icon_source(arsc,rid)
            except Exception:
                src=None
            if src: info.icon_path=src
            info.icon_from_resource=True
            return True
        return False
    @staticmethod
    def _read_signatures(info,path,names,zf,blob=None):
        sig=[n for n in names if n.startswith("META-INF/") and n.upper().endswith((".RSA",".DSA",".EC"))]
        v1_certs=[]
        if sig:
            info.sign_v1=True
            for sf in sig:
                try: blob=zf.read(sf)
                except Exception: continue
                for cder in parse_pkcs7_certs(blob):
                    v1_certs.append(cder)
                    if not info.cert:
                        try:
                            p=parse_certificate(cder); p.pop("cert_der",None); info.cert=dict(p)
                        except Exception: pass
        found,blocks,scan_ok=_scan_signing_block_file(path)
        if blob is not None:
            # 容器包: 签名块在内层 APK 里, 不能拿外层 xapk 的字节去找
            try: found,blocks,scan_ok=_scan_signing_block(blob,0,len(blob),cd_hint=getattr(zf,"start_dir",None))
            except Exception: found,blocks,scan_ok=set(),{},False
        info.sign_v2=V2_BLOCK in found; info.sign_v3=V3_BLOCK in found
        info.sign_v31=V31_BLOCK in found
        # v4 签名不在签名块里: 它是与 APK 同目录的独立 .idsig 文件
        info.sign_v4=_has_idsig(path) if blob is None else False
        # 收集 v2/v3(v3.1) 各渠道的签名人证书
        block_certs={}
        for pid,v3 in ((V2_BLOCK,False),(V3_BLOCK,True),(V31_BLOCK,True)):
            blk=blocks.get(pid)
            if not blk: continue
            der=_extract_block_cert(blk,v3)
            if der: block_certs[pid]=der
        # 只有 v2+ 签名的包(Google Play 常见)没有 META-INF/*.RSA, 证书得从签名块里取,
        # 否则签名页的证书栏是空的, 下面的启发式也没有主体可用
        if not info.cert and block_certs:
            for pid in (V31_BLOCK,V3_BLOCK,V2_BLOCK):
                der=block_certs.get(pid)
                if not der: continue
                try:
                    p=parse_certificate(der); p.pop("cert_der",None); info.cert=dict(p); break
                except Exception: pass
        info.signing_consistency=_check_signing_consistency(
            v1_certs,block_certs,
            target_sdk=info.target_sdk,
            cert_info=dict(info.cert,_has_v2=info.sign_v2 or info.sign_v3 or info.sign_v31,
                           _scan_ok=scan_ok),
            injection=_scan_injection(names))
def _zip_raw_key(zi):
    """ZIP 条目名的原始字节。未置 UTF-8 标志位(0x800)时 zipfile 按 cp437 解码, 再编码回去即原字节。"""
    try:
        if zi.flag_bits & 0x800: return zi.filename.encode("utf-8", "replace")
        return zi.orig_filename.encode("cp437")
    except Exception:
        return zi.filename.encode("utf-8", "replace")


def _zip_map(zf):
    """建两张对照: 实际条目名 -> 自己, 条目名原始字节 -> 实际条目名。

    有些加固/混淆工具把文件名字节直接写成 UTF-8 的"半截"序列(如 \\xdb\\xa6\\xdb\\xa7),
    但没置 UTF-8 标志位, zipfile 就会按 cp437 解成 "█ª█º"; 而 resources.arsc 的字符串池
    里存的是同样字节对应的 UTF-8 文本, 字符串比较永远不相等。按字节比对才能对上。
    """
    m={}
    try: infos=zf.infolist()
    except Exception: return m
    for zi in infos:
        try: m.setdefault(zi.filename, zi.filename)
        except Exception: pass
        try: m.setdefault(_zip_raw_key(zi), zi.filename)
        except Exception: pass
    return m


def _zip_name(zmap,names,p):
    """资源表里的路径 -> ZIP 实际条目名; 先按字符串, 再按原始字节。"""
    if p in names: return p
    if not zmap: return None
    return zmap.get(p.encode("utf-8", "replace"))


def _container_kind(path,names):
    """判断是不是 xapk / apks / apkm 这类外壳。

    先看扩展名; 再兜底看结构: 根目录没有清单, 但里面装着 *.apk。"""
    low=(path or "").lower()
    for ext,kind in CONTAINER_KINDS.items():
        if low.endswith(ext): return kind
    if "AndroidManifest.xml" not in names:
        for n in names:
            if n.lower().endswith(".apk") and not n.endswith("/"):
                return "ZIP"
    return ""


class _MultiZip:
    """把容器里的多个内层 APK 当成一个虚拟 ZIP 读。

    bundletool / 各种重打包工具会把 base 的资源表留在 base, 而把某个密度的
    启动图标只放进 split_config.<dpi>.apk —— 只读 base 就找不到图标。
    """
    def __init__(self,zips):
        self.zips=[z for z in zips if z is not None]
        self._names=None

    def namelist(self):
        if self._names is None:
            seen=[]; got=set()
            for z in self.zips:
                try: names=z.namelist()
                except Exception: continue
                for n in names:
                    if n not in got:
                        got.add(n); seen.append(n)
            self._names=seen
        return self._names

    def _find(self,name):
        for z in self.zips:
            try:
                if name in z.namelist(): return z
            except Exception:
                continue
        return None

    def read(self,name):
        z=self._find(name)
        if z is None: raise KeyError(name)
        return z.read(name)

    def open(self,name):
        z=self._find(name)
        if z is None: raise KeyError(name)
        return z.open(name)

    def getinfo(self,name):
        z=self._find(name)
        if z is None: raise KeyError(name)
        return z.getinfo(name)


class _MultiArsc:
    """多张资源表按顺序查找同一个资源 id(先 base, 再各 split)。"""
    def __init__(self,tables):
        self.tables=[t for t in tables if t is not None]

    def entries(self,rid):
        out=[]
        for t in self.tables:
            try: out.extend(t.entries(rid))
            except Exception: pass
        return out


def _too_small_icon(raw):
    """图标字节为空 / 尺寸过小时返回 True。PNG 直接看像素宽高, 其它按体积粗判。"""
    if not raw: return True
    try:
        if raw[:8]==b"\x89PNG\r\n\x1a\n" and len(raw)>=24:
            w=int.from_bytes(raw[16:20],"big"); h=int.from_bytes(raw[20:24],"big")
            return min(w,h)<32
    except Exception:
        pass
    return len(raw)<1024


def _icon_is_blank(raw):
    """图标等于"没有": 缺失 / 尺寸极小 / 或干脆是一张纯色图。

    自适应图标的 background 层常被存成 512×512 的纯色 PNG(几百字节), 它本身完全
    合法, 但把它当图标显示就只剩一块底色(Moon Reader Pro 就是这种情况)。
    这类图体积很小, 只有几十~几千字节, 解码一次很便宜。
    """
    if _too_small_icon(raw): return True
    if len(raw) > 4096: return False                # 有内容的图不会这么小
    try:
        from PIL import Image
        im=Image.open(io.BytesIO(raw)).convert("RGBA")
        im.thumbnail((16,16))
        cols=im.getcolors(256)
        if cols is None: return False               # 颜色数 >256, 肯定有内容
        return len(cols)<=2
    except ImportError:
        # 没装 Pillow 时不能直接说"不是空白", 否则 Moon Reader 这类包照旧只显示底色。
        # 退一步用标准库解 PNG: 纯色图压出来几乎全是同一个字节。
        return _png_is_flat(raw)
    except Exception:
        return False


def _png_is_flat(raw):
    """只用标准库判断 PNG 是否整张同色(≤2 种颜色)。

    注意: 不能拿"解压后字节的种类数"当判据 —— 每行开头有 1 个 filter 字节,
    RGBA 每像素 4 个通道, 即便是纯色图, 字节种类也可能有四五种。必须按 filter
    逐行还原成真实像素, 再数颜色。
    """
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        return False
    try:
        import struct, zlib
        pos = 8; idat = []; ihdr = None
        while pos + 8 <= len(raw):
            ln = struct.unpack(">I", raw[pos:pos + 4])[0]
            typ = raw[pos + 4:pos + 8]
            body = raw[pos + 8:pos + 8 + ln]
            if typ == b"IHDR":
                ihdr = struct.unpack(">IIBBBBB", body[:13])
            elif typ == b"IDAT":
                idat.append(body)
            elif typ == b"IEND":
                break
            pos += 12 + ln
        if not ihdr:
            return False
        w, h, bd, ct, _comp, _filt, inter = ihdr
        if bd != 8 or ct not in (0, 2, 4, 6) or inter != 0:
            return False                   # 调色板/低位深/隔行: 让调用方回退(极小概率)
        if w <= 0 or w > 4096:
            return False
        ch = {0: 1, 2: 3, 4: 2, 6: 4}[ct]   # 每像素字节数(灰度/RGB/灰度+A/RGBA)
        rows = min(h, 64)                  # 只看前 64 行足够判断纯色, 也省时间
        need = (w * ch + 1) * rows
        data = zlib.decompressobj().decompress(b"".join(idat), need)
        if len(data) < need:
            return False
        prev = bytes(w * ch)
        colors = set()
        p = 0
        for _r in range(rows):
            ft = data[p]; p += 1
            line = bytearray(data[p:p + w * ch]); p += w * ch
            if ft == 1:                                  # Sub
                for i in range(ch, len(line)):
                    line[i] = (line[i] + line[i - ch]) & 0xFF
            elif ft == 2:                                # Up
                for i in range(len(line)):
                    line[i] = (line[i] + prev[i]) & 0xFF
            elif ft == 3:                                # Average
                for i in range(len(line)):
                    a = line[i - ch] if i >= ch else 0
                    line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
            elif ft == 4:                                # Paeth
                for i in range(len(line)):
                    a = line[i - ch] if i >= ch else 0
                    b = prev[i]
                    c = prev[i - ch] if i >= ch else 0
                    pp = a + b - c
                    pa, pb, pc = abs(pp - a), abs(pp - b), abs(pp - c)
                    pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                    line[i] = (line[i] + pr) & 0xFF
            elif ft != 0:
                return False
            prev = line
            for x in range(0, w * ch, ch):
                colors.add(bytes(line[x:x + ch]))
                if len(colors) > 2:
                    return False
        return len(colors) <= 2
    except Exception:
        return False


def _is_bitmap(p): return p.lower().endswith((".png",".webp",".jpg",".jpeg",".gif",".bmp"))
class _DexScout:
    """classes*.dex 壳特征字符串按需扫描, 结果缓存避免重复扫描。
    dex 的 string_data_item 位于 data 段(靠近文件尾部), 所以头尾各取 4MB:
    只读头部会让大 dex (加固包的典型形态) 的特征串全部漏扫。

    332MB 的包常有十几个 classes*.dex, 每个头尾各留 4MB 会堆到一百多 MB,
    所以总量封顶 _BUDGET: 超了就把单个窗口按剩余预算均分, 宁可少扫也不撑爆内存。"""
    _MAX=4*1024*1024
    _BUDGET=24*1024*1024
    def __init__(self,zf,names):
        self.blobs=[]; self.total=0; self.cache={}
        dex=[]
        for n in names:
            base=n.rsplit("/",1)[-1]
            if re.fullmatch(r"classes\d*\.dex",base):
                try: size=zf.getinfo(n).file_size
                except Exception: size=0
                self.total+=size
                if size: dex.append((n,size))
        win_cap = self._MAX
        budget = self._BUDGET                 # 这是硬上限: 减到 0 就彻底停读
        n = len(dex)
        for i, (name, size) in enumerate(dex):
            allot = budget // (n - i)         # 余量均分给还没扫的 dex
            per = min(win_cap, allot // 2)    # 头尾各 per 字节
            if per <= 0:
                break                         # 预算见底, 剩下的 dex 宁可不扫
            read = 0
            try:
                with zf.open(name) as fh:
                    head = fh.read(min(size, per))
                    self.blobs.append(head)
                    read += len(head)
                    if size > per and budget > read:
                        rest = min(per, budget - read, size - per)
                        if rest > 0:
                            fh.seek(size - rest)
                            tail = fh.read(rest)
                            self.blobs.append(tail)
                            read += len(tail)
            except Exception:
                pass
            budget -= read
    def hit(self,pat):
        r=self.cache.get(pat)
        if r is None:
            r=any(pat in b for b in self.blobs)
            self.cache[pat]=r
        return r
def _kind_of(path,raw):
    if raw[:8]==b"\x89PNG\r\n\x1a\n": return "png"
    if raw[:4]==b"RIFF" and raw[8:12]==b"WEBP": return "webp"
    if raw[:3]==b"\xff\xd8\xff": return "jpeg"
    if path.lower().endswith(".xml"): return "xml"
    return path.rsplit(".",1)[-1].lower() if "." in path else "unknown"
def _fallback_icon(names):
    c=[n for n in names if n.startswith("res/") and _is_bitmap(n)]
    if not c: return None
    order=["xxxhdpi","xxhdpi","xhdpi","hdpi","mdpi","ldpi"]
    def sc(n):
        s=n.lower(); v=0
        if "launcher" in s: v+=1000
        if "ic_launcher" in s: v+=500
        for i,t in enumerate(order):
            if t in s: v+=100-i*10; break
        return v
    return max(c,key=sc)
def _scan_signing_block(data,base=0,total=None,cd_hint=None):
    """返回 (签名方案 ID 集合, {ID: block bytes}, 是否可信定位到签名块)。

    data 可以是文件尾部片段, base 是该片段在文件中的起始偏移(默认整文件)。
    第三个值用于区分「签名块里确实没有 v2/v3」和「根本没找到签名块」:
    后者不能当作“此 APK 仅 v1”的证据, 否则正常包会被误判为重新打包。

    cd_hint 是中央目录的绝对偏移, 已知时直接用, 不必在尾部找 EOCD ——
    ZIP 注释里恰好含 "PK\\x05\\x06" 时 rfind 会认错位置。"""
    import struct
    found=set(); blocks={}; end=total if total is not None else base+len(data)
    if end<24: return found, blocks, False
    if cd_hint:
        cd=int(cd_hint)
    else:
        eoc=data.rfind(b"PK\x05\x06")
        if eoc<0 or eoc+22>len(data): return found, blocks, False
        cd=struct.unpack_from("<I",data,eoc+16)[0]      # 绝对偏移
    loc=cd-base                                     # 片段内偏移
    if cd<24 or cd>end or loc<24 or loc>len(data): return found, blocks, False
    if data[loc-16:loc]!=SIGNING_MAGIC: return found, blocks, False
    # 块结构: [size(8)][ID-value pairs...][size(8)][magic(16)][中央目录]
    # 块起始 = 中央目录偏移 - (size + 8); size 与尾部 size 字段相等
    size=struct.unpack_from("<Q",data,loc-24)[0]
    bs=loc-size-8
    if bs<8 or size+8>loc-24: return found, blocks, False
    i=bs+8; pe=loc-24; ok=True
    while i+12<=pe:
        ps=struct.unpack_from("<Q",data,i)[0]
        if ps<4 or i+8+ps>pe: ok=False; break
        pid=struct.unpack_from("<I",data,i+8)[0]
        found.add(pid); blocks[pid]=data[i+12:i+8+ps]
        i+=8+ps
    return found, blocks, ok

def _scan_signing_block_file(path,tail_size=8*1024*1024):
    """只读文件尾部再定位签名块, 不必为签名把整包读进内存。

    优先拿 zipfile 算出来的中央目录偏移(容错 zip64 与超大中央目录), 失败才退回
    "尾部找 EOCD" 的老办法。"""
    try:
        total=os.path.getsize(path)
    except OSError:
        return set(), {}, False
    cd=None
    try:
        with _ApkZip(path) as zf:
            cd=zf.start_dir or None
    except Exception:
        cd=None
    if cd:
        for win in (128*1024, 2*1024*1024, tail_size):
            off=max(0,int(cd)-win)
            try:
                with open(path,"rb") as f:
                    f.seek(off)
                    buf=f.read(max(0,total-off))
            except OSError:
                break
            r=_scan_signing_block(buf,off,total,cd_hint=cd)
            if r[2] or r[0]:
                return r
            if off==0:
                break
    try:
        off=max(0,total-tail_size)
        with open(path,"rb") as f:
            if off: f.seek(off)
            buf=f.read()
    except OSError:
        return set(), {}, False
    return _scan_signing_block(buf,off,total)

def _has_idsig(path):
    """v4 签名存放在与 APK 同目录的 .idsig 文件里(不在 APK 内部)。

    被重命名过的包 (xxx.apk.1 / xxx.apk.1.1.1) 旁边对应的签名文件也是
    xxx.apk.1.idsig 或 xxx.apk(1).1.idsig, 所以先把后缀剥回 .apk 再试。"""
    cands=[path+".idsig"]
    stem=_idsig_stem(path)
    if stem and stem!=path:
        cands.append(stem+".idsig")
    for cand in cands:
        try:
            if os.path.getsize(cand)>0: return True
        except OSError:
            pass
    return False

_COPY_TAIL_RE=re.compile(r"\(\d+\)$")
_NUM_TAIL_RE=re.compile(r"\.\d+$")

def _idsig_stem(path):
    """把末尾的 .数字 / (数字) 一层层剥掉, 得到原本的 apk 名。"""
    s=path
    while True:
        m=_COPY_TAIL_RE.search(s) or _NUM_TAIL_RE.search(s)
        if not m: break
        s=s[:m.start()]
    return s

# v2/v3 签名块里的 signer 证书偏移量
V2_BLOCK=0x7109871a; V3_BLOCK=0xF05368C0; V31_BLOCK=0x1B93AD61

def _extract_block_cert(block, v3=False):
    """从 v2/v3/v3.1 签名 block 提取第一个 signer 的证书 DER。失败返回 None。

    结构(三级长度前缀):
      block       = [len signers][signers...]
      signer      = [len signedData][signedData][...]        <- v3 的 min/max SDK 在
                                                               signedData 之后, 故与 v2 相同
      signedData  = [len digests][digests][len certs][certs][len attrs][attrs]
    注意: 证书区长度是第三级前缀(l3), 不是附加属性长度。"""
    import struct
    def _lp(b,o):
        n=struct.unpack_from("<I",b,o)[0]
        return b[o+4:o+4+n], o+4+n
    try:
        signers,_=_lp(block,0)
        signer,_=_lp(signers,0)
        signed_data,_=_lp(signer,0)
        _,o=_lp(signed_data,0)          # digests
        certs,_=_lp(signed_data,o)      # certificates
        der,_=_lp(certs,0)              # 第一张 X.509 证书
        return der or None
    except Exception:
        return None
def _check_signing_consistency(v1_certs,block_certs,target_sdk=None,cert_info=None,
                               injection=()):
    """比对各签名渠道的证书 + 破解版启发式。返回 dict:
    status: 'ok' 一致 / 'mismatch' 渠道证书不一致 / 'suspicious' 疑似重签名(破解版)
            / 'single' 仅一种渠道 / 'none' 无签名
    kind:   'resign' 自签/重签名 / 'inject' 运行时注入 / 'both' 两者都有
    detail: 人类可读说明 (证据列表)"""
    import hashlib
    # 同一种框架的多个 so 合成一条, 否则 Frida 一装就刷 6 行
    grouped={}
    for p,fw,strong in injection:
        grouped.setdefault(fw,[strong,[]])[1].append(p)
    inj=[]; inj_weak=[]
    for fw,(strong,ps) in grouped.items():
        head=", ".join(ps[:2]) + (f" 等 {len(ps)} 个文件" if len(ps)>2 else "")
        line=f"检测到运行时注入框架: {fw} — {head}"
        (inj if strong else inj_weak).append(line)
    fps={}
    if v1_certs:
        fps["v1"]=frozenset(hashlib.sha256(c).hexdigest() for c in v1_certs)
    names={V2_BLOCK:"v2",V3_BLOCK:"v3",V31_BLOCK:"v3.1"}
    for pid,der in block_certs.items():
        fps[names.get(pid,hex(pid))]=frozenset({hashlib.sha256(der).hexdigest()})
    if not fps:
        if inj:
            return {"status":"suspicious","kind":"inject","detail":"; ".join(inj),"lines":inj}
        d0="未检测到任何签名 (未签名 APK)"
        return {"status":"none","detail":d0,"lines":[d0]}
    strong,weak,flags=_heuristic_evidence(target_sdk,cert_info,
                                          has_v1=bool(v1_certs))
    weak=weak+inj_weak
    if inj:
        flags["inject"]=True
    kind=("both" if (flags.get("inject") and flags.get("resign"))
          else "inject" if flags.get("inject")
          else "resign" if flags.get("resign") else None)
    ev=inj+strong+weak
    if len(fps)==1:
        if ev and (strong or inj or len(weak)>=2):
            return {"status":"suspicious","kind":kind,"detail":"; ".join(ev),"lines":ev}
        if weak:
            return {"status":"single","detail":f"仅 {list(fps)[0]} 签名; {weak[0]}","lines":[f"仅 {list(fps)[0]} 签名",weak[0]]}
        return {"status":"single","detail":f"仅 {list(fps)[0]} 签名","lines":[f"仅 {list(fps)[0]} 签名"]}
    sets=list(fps.values())
    if all(s==sets[0] for s in sets[1:]):
        if ev and (strong or inj or len(weak)>=2):
            return {"status":"suspicious","kind":kind,"detail":"; ".join(ev),"lines":ev}
        return {"status":"ok","detail":"所有签名渠道证书一致: " + "+".join(fps),"lines":["所有签名渠道证书一致: " + "+".join(fps)]}
    common=sets[0]
    diff=[k for k,s in fps.items() if s!=common]
    d0=f"签名证书不一致: {'+'.join(diff)} 与 {'+'.join(k for k in fps if k not in diff)} 的证书不同 (疑似重签名/破解版)"
    return {"status":"mismatch","kind":"both" if inj else "resign",
            "detail":"; ".join(inj+[d0]),"lines":inj+[d0]}

_SUSPECT_WORDS=("patch","crack","debug","fake","mod","keygen","sign")
_SUSPECT_SUFFIX=("patch","crack","cracked","keygen","hack","unlock")
def _subject_suspect(subj):
    """证书主体里的可疑命名。返回命中的词或 None。
    先按词边界找 _SUSPECT_WORDS(避免 "Design Studio" 里的 sign 误报);
    再找 CamelCase 尾巴, 如 "CherryPatch" / "AppCrack" ——这类整词粘连的只能按后缀认。"""
    low=(subj or "").lower()
    for w in _SUSPECT_WORDS:
        if re.search(r"(?<![a-z])"+w+r"(?![a-z])",low):
            return w
    for tok in re.findall(r"[a-z0-9]+",low):
        for w in _SUSPECT_SUFFIX:
            if len(tok)>len(w)+1 and tok.endswith(w):
                return w
    return None
_PLACEHOLDER_VALS={"x","xx","xxx","x x","test","tests","testonly","abc","null","none",
                   "unknown","n/a","?","-"}
_PLACEHOLDER_NUMS={"0","1"}      # 只有 CN/OU/ST 之类的字段才把 "1" 当占位符
_RDN_KEYS_NUMOK={"CN","OU","ST","L"}
_RDN_SPLIT=re.compile(r",\s*|\s+(?=[A-Za-z]{1,3}=)")
def _placeholder_fields(subject):
    """证书主体里被写成占位符的字段。一键签名工具常用 ST=X, L=X, O=X, OU=X 这种。

    注意 RDN 之间的分隔符不一定是逗号: 有的证书解析出来是
    "CN=rockz5555 OU=Droid Freedom Unit O=... L=Unknown S=Unknown C=LK"(空格分隔),
    只按逗号切会把整串当成一个值, 一个占位符都发现不了。

    "0"/"1" 这类纯数字只在 CN/OU/ST/L 上算占位符, 免得 O=1(公司编号) 被误判。
    """
    hits=[]
    for part in _RDN_SPLIT.split(subject or ""):
        if "=" not in part: continue
        k,v=part.split("=",1)
        key=k.strip(); val=v.strip().lower()
        if val in _PLACEHOLDER_VALS or (val in _PLACEHOLDER_NUMS and key.upper() in _RDN_KEYS_NUMOK):
            hits.append(key)
    return hits

_HOOK_LIBS={          # 文件名(小写) -> (框架名, 是否强证据)
    "libgadget.so":("Frida Gadget",True),"libgadget.config.so":("Frida Gadget",True),
    "libgadget.hook.so":("Frida Gadget",True),"libgadget.script.so":("Frida Gadget",True),
    "libfrida-gadget.so":("Frida Gadget",True),
    "libfrida-gadget.config.so":("Frida Gadget",True),
    "libfrida-gadget.script.so":("Frida Gadget",True),
    "libxposed.so":("Xposed",True),"libxposed_art.so":("Xposed",True),
    "libedxposed.so":("Xposed",True),"libxposed_bridge.so":("Xposed",True),
    "liblspd.so":("LSPosed",True),
    "libsubstrate.so":("Substrate",True),"libepic.so":("Epic",True),
    # 内联 hook 库: 加固/风控 SDK 也会带, 只算弱证据
    "libsandhook.so":("SandHook",False),"libyahfa.so":("YAHFA",False),
    "libhookzz.so":("HookZz",False),"libdobby.so":("Dobby",False),
    "libpine.so":("Pine",False),
}
def _scan_injection(names):
    """扫 lib/ 下的运行时注入/内联 hook 框架。返回 [(路径, 框架名, 是否强证据)]。"""
    hits=[]
    for n in names or ():
        base=n.rsplit("/",1)[-1].lower()
        fw=_HOOK_LIBS.get(base)
        if not fw and base.endswith(".so"):
            if base.startswith("libgadget") or base.startswith("libfrida-gadget"):
                fw=("Frida Gadget",True)
            elif base.startswith("libfrida"):
                fw=("Frida",True)
        if fw: hits.append((n,fw[0],fw[1]))
    return hits
def _heuristic_evidence(target_sdk,cert_info,has_v1=False):
    """破解版启发式证据。返回 (强证据, 弱证据, 标志位)。
    强: 证书主体占位符 / 主体可疑词; 弱: 证书新鲜(<180天), 仅 v1 缺 v2+。
    单条弱证据不定罪 (F-Droid 等官方构建也可能只有 v1; 新上架应用证书也可能新)。"""
    strong=[]; weak=[]; flags={"resign":False,"inject":False}
    ci=cert_info or {}
    nb=ci.get("not_before","")
    if nb:
        try:
            import datetime
            # 证书里的 not_before 是 GMT(UTCTime 末尾的 Z), 拿本地 now() 去减会在
            # 东八区凭空多算 8 小时、跨日就多一天, 所以两边都按 UTC 算。
            t=datetime.datetime.strptime(nb,"%Y-%m-%d %H:%M:%S")
            days=(datetime.datetime.utcnow()-t).days
            if 0<=days<180:
                weak.append(f"签名证书 {days} 天前刚生成 (正式应用证书通常在发布多年前签发)")
        except Exception:
            pass
    subj=ci.get("subject","") or ""
    ph=_placeholder_fields(subj)
    if ph:
        strong.append(f"证书主体是占位符 ({subj}), 一键签名/重打包工具的典型特征")
        flags["resign"]=True
    elif ci:
        w=_subject_suspect(subj)
        if w:
            strong.append(f"证书主体含可疑词 '{w}' ({subj})")
            flags["resign"]=True
    if (target_sdk is not None and target_sdk>=24 and cert_info
            and not cert_info.get("_has_v2") and cert_info.get("_scan_ok",True)):
        # 仅在「确实定位到签名块、块内没有 v2/v3」时才作为证据;
        # 压根没找到签名块(自定义签名/异常结构)不能拿来定罪
        weak.append(f"targetSdk {target_sdk} 的正式应用通常带 v2+ 签名, 此 APK 仅 v1 (重新打包工具常见行为)")
    return strong,weak,flags
def _sdk_level_name(sdk):
    t={21:"Android 5.0 Lollipop",22:"Android 5.1 Lollipop",23:"Android 6.0 Marshmallow",24:"Android 7.0 Nougat",
    25:"Android 7.1 Nougat",26:"Android 8.0 Oreo",27:"Android 8.1 Oreo",28:"Android 9 Pie",29:"Android 10",
    30:"Android 11",31:"Android 12",32:"Android 12L",33:"Android 13",34:"Android 14",35:"Android 15",36:"Android 16"}
    return t.get(sdk or 0,"")
