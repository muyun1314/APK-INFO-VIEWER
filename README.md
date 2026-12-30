<div align="center">

# APK INFO VIEWER

**Windows 桌面 APK 信息查看器 · APK Info Viewer for Windows · Windows 向け APK 情報ビューア · Windows용 APK 정보 뷰어**

[简体中文](#简体中文) · [English](#english) · [日本語](#日本語) · [한국어](#한국어)

![最新版本](https://img.shields.io/badge/最新版本-v2.1.20-blue)
![平台](https://img.shields.io/badge/平台-Windows%2010%2F11-0078D4)
![语言](https://img.shields.io/badge/界面语言-16%20种-4CAF50)

<br>

<img src="docs/images/readme_main.png" alt="主界面 — APK 基本信息" width="440">
&nbsp;&nbsp;
<img src="docs/images/readme_settings.png" alt="设置窗口 — 主题配色 / 关联格式 / 语言" width="300">

<sub>主界面（左）与设置窗口（右）· 实际运行截图 v2.1.20</sub>

</div>

---

## 简体中文

**APK INFO VIEWER** 是一款纯 Python 编写的 Windows 桌面工具：把 `.apk` 文件关联到它之后，双击文件即可查看 APK 的详细信息——只做只读解析，不安装、不运行。安装版与绿色版都自带运行时，普通用户无需安装 Python。

### 主要功能

- **基本信息**：应用名称（多语言资源，优先简体中文）、包名、版本名 / 版本号、min / target / maxSdk 及对应 Android 版本、CPU 架构（ABI）、启动 Activity、文件哈希（SHA-256 / MD5 / SHA-1）等
- **应用图标**：按 `resources.arsc` 真实指向提取最高分辨率图标，支持自适应图标、矢量 / 渐变绘制与资源名混淆的包
- **容器与改名包**：除 `.apk` 外，支持 `.xapk` / `.apks` / `.apkm`，以及 `app.apk.1` 这类被重命名的 APK
- **权限与清单**：权限列表（附中文说明）、硬件特性、屏幕支持、入口 Application 类
- **查壳 / 加固检测**：识别 360 加固保、爱加密、梆梆安全、腾讯乐固等 20+ 家厂商特征，并提示仿冒壳
- **签名 / 校验**：v1 / v2 / v3 / v3.1 / v4 签名方案，证书主体 / 有效期 / 指纹，重签名、破解版、运行时注入检测
- **实用操作**：复制全部、导出报告（TXT / JSON）、导出图标 PNG、改回 `.apk`、按应用名命名、自定义命名、资源管理器右键一键改名
- **界面体验**：16 种界面语言（含简体中文、English、日本語、한국어）、7 套主题配色、跟随系统深浅色、高分屏 DPI 适配、检查更新

### 下载

到 [Releases](https://github.com/muyun1314/APK-INFO-VIEWER/releases/latest) 下载最新版本：

- `APK-INFO-VIEWER-2.1.20-Setup.exe` — 安装版（Windows 10/11，无需 Python）
- `APK-INFO-VIEWER-2.1.20-portable.zip` — 绿色免安装版（解压即用）

---

## English

**APK INFO VIEWER** is a lightweight Windows desktop utility written in pure Python. Once `.apk` files are associated with it, just double-click an APK to inspect it — read-only metadata parsing, without installing or running the package. Both the installer and the portable package bundle the runtime, so end users do not need Python installed.

### Features

- **Basic information**: app name (localized, Simplified Chinese preferred), package name, versionName / versionCode, min / target / max SDK with Android version names, CPU ABIs, launch activity, file hashes (SHA-256 / MD5 / SHA-1) and more
- **App icon**: extracts the highest-resolution icon from the actual `resources.arsc` reference, including adaptive icons, vector / gradient drawables and obfuscated resource names
- **Containers & renamed APKs**: `.apk`, `.xapk`, `.apks`, `.apkm`, as well as renamed files such as `app.apk.1`
- **Permissions & manifest**: permission list with descriptions, uses-feature, supports-screens, application class
- **Packer / hardening detection**: identifies signatures of 20+ protectors (Qihoo 360, Ijiami, Bangcle, Tencent Legu, etc.) and flags fake packer names
- **Signature & integrity**: v1 / v2 / v3 / v3.1 / v4 signing schemes, certificate subject / validity / fingerprints, re-sign / cracked build / runtime-injection detection
- **Handy tools**: copy all, export report (TXT / JSON), export icon as PNG, restore `.apk` extension, rename by app name or custom name, one-click right-click rename
- **Interface**: 16 UI languages (including Simplified Chinese, English, 日本語, 한국어), 7 color themes, follow system light / dark mode, high-DPI support, update checker

### Download

Get the latest build from [Releases](https://github.com/muyun1314/APK-INFO-VIEWER/releases/latest):

- `APK-INFO-VIEWER-2.1.20-Setup.exe` — installer (Windows 10/11, no Python required)
- `APK-INFO-VIEWER-2.1.20-portable.zip` — portable edition (extract and run)

---

## 日本語

**APK INFO VIEWER** は、純粋な Python で書かれた Windows 向けの軽量デスクトップツールです。`.apk` ファイルを関連付けてダブルクリックするだけで、APK をインストール・実行せずに情報を読み取り専用で表示します。インストーラー版・ポータブル版とも実行環境を同梱しているため、Python のインストールは不要です。

### 主な機能

- **基本情報**：アプリ名（多言語リソース、簡体字中国語を優先）、パッケージ名、versionName / versionCode、min / target / maxSdk と対応 Android バージョン、CPU アーキテクチャ（ABI）、起動 Activity、ファイルハッシュ（SHA-256 / MD5 / SHA-1）など
- **アプリアイコン**：`resources.arsc` の実際の参照から最高解像度のアイコンを抽出。アダプティブアイコン、ベクター／グラデーション描画、リソース名の難読化にも対応
- **コンテナ形式・名前変更ファイル**：`.apk` のほか、`.xapk` / `.apks` / `.apkm`、`app.apk.1` のように名前が変更された APK にも対応
- **権限・マニフェスト**：権限一覧（説明付き）、uses-feature、supports-screens、Application クラス
- **パッカー／保護検出**：360加固保、愛加密、梆梆安全、Tencent Legu など 20 社以上の特徴を検出し、偽装パッカー名も通知
- **署名・検証**：v1 / v2 / v3 / v3.1 / v4 署名スキーム、証明書の主体／有効期限／フィンガープリント、再署名・改ざん版・ランタイムインジェクション検出
- **便利な機能**：全文コピー、レポート出力（TXT / JSON）、アイコン PNG 書き出し、`.apk` 拡張子の復元、アプリ名／任意名でのリネーム、右クリック一発リネーム
- **インターフェース**：16 言語対応（简体中文・English・日本語・한국어 を含む）、7 種類のテーマ、OS のダーク／ライトモード追従、高 DPI 対応、アップデート確認

### ダウンロード

[Releases](https://github.com/muyun1314/APK-INFO-VIEWER/releases/latest) から最新版を取得してください：

- `APK-INFO-VIEWER-2.1.20-Setup.exe` — インストーラー版（Windows 10/11、Python 不要）
- `APK-INFO-VIEWER-2.1.20-portable.zip` — ポータブル版（解凍してすぐ実行）

---

## 한국어

**APK INFO VIEWER**는 순수 Python으로 작성된 Windows 데스크톱 유틸리티입니다. `.apk` 파일을 연결한 뒤 더블 클릭하면 APK를 설치하거나 실행하지 않고 읽기 전용으로 정보를 확인할 수 있습니다. 설치 버전과 포터블 버전 모두 실행 환경을 포함하고 있어 Python을 따로 설치할 필요가 없습니다.

### 주요 기능

- **기본 정보**: 앱 이름(다국어 리소스, 중국어 간체 우선), 패키지명, versionName / versionCode, min / target / maxSdk와 Android 버전, CPU 아키텍처(ABI), 시작 Activity, 파일 해시(SHA-256 / MD5 / SHA-1) 등
- **앱 아이콘**: `resources.arsc`의 실제 참조에서 최고 해상도 아이콘을 추출. 어댑티브 아이콘, 벡터 / 그라데이션 드로어블, 난독화된 리소스 이름 지원
- **컨테이너 형식 및 이름 변경 파일**: `.apk` 외에 `.xapk` / `.apks` / `.apkm`, 이름이 변경된 `app.apk.1` 등 지원
- **권한 및 매니페스트**: 권한 목록(설명 포함), uses-feature, supports-screens, Application 클래스
- **패커 / 보호 탐지**: 360加固保, 爱加密, 梆梆安全, Tencent Legu 등 20여 개 보호 솔루션의 특징 탐지 및 위장 패커 이름 경고
- **서명 / 검증**: v1 / v2 / v3 / v3.1 / v4 서명 방식, 인증서 주체 / 유효기간 / 지문, 재서명 / 변조 버전 / 런타임 인젝션 탐지
- **편의 기능**: 전체 복사, 보고서 내보내기(TXT / JSON), 아이콘 PNG 내보내기, `.apk` 확장자 복원, 앱 이름 / 사용자 지정 이름으로 변경, 우클릭 원클릭 이름 변경
- **인터페이스**: 16개 언어 지원(简体中文, English, 日本語, 한국어 포함), 7가지 테마, 시스템 다크 / 라이트 모드 연동, 고해상도 DPI 지원, 업데이트 확인

### 다운로드

[Releases](https://github.com/muyun1314/APK-INFO-VIEWER/releases/latest)에서 최신 버전을 받으세요:

- `APK-INFO-VIEWER-2.1.20-Setup.exe` — 설치 버전 (Windows 10/11, Python 불필요)
- `APK-INFO-VIEWER-2.1.20-portable.zip` — 포터블 버전 (압축 해제 후 바로 실행)

---

## 详细说明（简体中文）

一个 **纯 Python（零第三方依赖）** 的 Windows 桌面小程序：把 `.apk` 文件关联到它，
双击或右键即可 **查看 APK 的信息**（而不是安装或运行它）。

界面为 **米色暖色主题**，紧凑布局；当 Windows 处于深色模式时自动切换为深色配色。
**标题栏显示当前版本号**（`APK INFO VIEWER 2.1.20`）。界面支持 **16 种语言**（中文默认，另有英、日、韩、法、德、西、葡、俄、意、荷、印地、泰、越南、印尼、土耳其），切换即时生效、无需重启，全部为从左往右书写的语言。同时打开多个窗口会依次错开，
全部关掉后再打开回到屏幕正中间。

打开文件的方式有三种：**双击关联的 APK 文件**、点击顶部 **「打开 APK」** 按钮，
或者**把 apk 直接拖进主窗口**（2.0.0 新增，和点按钮效果完全一样）。

**2.0.7 新增设置窗口**（顶部按钮栏最右侧「设置」）：

- **主题颜色**：经典米色、经典深空蓝、清爽工程蓝、护眼深色、低饱和青灰、琥珀暖橙、淡紫科技，
  每套都有配色预览图，切换后界面立即换肤；
- **深浅色自动切换（跟随系统）**：勾选后界面严格按「深色时」「浅色时」两套配色取色，
  系统深浅色一变就自动换过去；此时上方那排主题配色卡片**置灰不可选**（避免两套规则打架），
  取消勾选才恢复手选，并记住取消时正在用的那套配色。
- **语言**：中文（默认）、English、日本語、한국어、Français、Deutsch、Español、Português、Русский、Italiano、Nederlands、हिन्दी、ไทย、Tiếng Việt、Bahasa Indonesia、Türkçe（16 种，均为从左往右书写）；下拉选择即时重译界面（就地改文字、不重建窗口），写入注册表并在下次启动沿用。
- **关联格式**：可选「不关联任何格式（恢复系统默认）」「只关联 .apk」或「.apk + .1」，下方直接说明取舍；
- **导出报告按钮**已移到「签名 / 校验」标签后面；APK Logo 下方那圈黑底已去掉。
- 设置窗口以主窗口为中心弹出、始终在其上方，且全局只有一个；四项设置**选择即生效**，
  主题预览为图片在上、文字在下、横向滚动，窗口高度自适应。

配色预览见 `docs/theme-previews/`。

除 `.apk` 外，也支持打开 **被重命名的 APK**（`app.apk.1`、`专注力对战_M0.apk(3).1`
这类文件，或任意无扩展名的 APK 内容文件），以及 **`.xapk` / `.apks` / `.apkm`**
安装包集合 —— 这三种会把里面的 base 分包读出来解析，并列出各分包的 ABI / 语言 /
密度与 OBB 数据包。顶栏提供 6 个操作按钮 + 最右侧「设置」，
「导出报告」位于标签栏末尾、「签名 / 校验」之后：

> **2.0.7 关联规则**：`.apk` 直接打开查看器；`.0`~`.9` 走智能分发——只有文件名剥掉末尾的
> `.数字` / `(数字)` 后以 `apk` 结尾，**且**文件内容确实是 ZIP/APK 时才打开查看器。
> `model.prt.1` 这类文件不会被抢走，会转给它原来的默认程序；找不到原程序则弹系统「打开方式」。
> 支持 `base.apk`、`base.apk.1`、`base.apk(1).1`、`base.apk.1.1`、`base.apk.0`、
> `base.apk(3).1`、`base.apk(15).1`、`base.apk.1(3).1`、`base.apk.1.1.1`、`base.apk(1)(1).1` 等格式。
> **2.1.20 起**：`.xapk` / `.apks` / `.apkm` 也可双击查看、右键改名（设置里可单独关掉）。

- **打开 APK**：选择文件加载
- **复制全部**：把完整信息文本复制到剪贴板
- **导出图标**：把解析出来的应用 Logo 另存为 **PNG**（WebP/JPEG 自动转换，需已装 Pillow）
- **改回 .apk**：`app.apk.1` / `xxx.apk(3).1` → `xxx.apk` 一键还原（自动避免重名冲突）
- **按应用名命名**：`base.apk` → `应用名_版本名.apk`（**优先使用中文名称**）
- **自定义命名**：输入任意名称，保存为 `名称.apk`（自动清理 Windows 非法字符、重名自动加序号）
- **导出报告**（标签栏末尾）：另存为 `.txt` / `.json`，含路径、生成时间与全部字段

它能读取并显示：

- 应用名称（自动从 `resources.arsc` 解析多语言 label，**优先中文名称**，同时显示默认名称，
  并在「查壳 / 清单」页列出**全部语言的应用名清单**）
- 包名（package name）
- 版本名 `versionName` / 版本号 `versionCode`
- `minSdkVersion`、`targetSdkVersion`、`maxSdkVersion` 及对应的 Android 版本名
- **软件 Logo（应用图标）**（按 `resources.arsc` 里 `application@icon` 的真实指向取图，自动选最大分辨率；
  兼容 MT / NP 管理器这类**资源名混淆**的包——文件名被改成乱码、丢了扩展名、甚至写成非法 UTF-8 字节，
  也能按"条目名原始字节"对上并靠文件头识别 PNG/WebP/JPEG，自适应图标 xml 同样可解析；
  **纯矢量图标也能画出来**——图标链路只有 `<vector>` / `<adaptive-icon>` / `<layer-list>`、
  全包一张位图都没有的包（如 So Novel），内置渲染器会按 `pathData` 自绘成 216×216 的 PNG）
- 支持的 **CPU 架构 / ABI**（arm64-v8a、armeabi-v7a、x86、x86_64 …）
- 启动 Activity、**入口 Application 类**
- `supports-screens`（屏幕支持）、`localeList`（语言清单）、`uses-feature`（特性声明）
- **权限列表**（并附常见权限的中文说明）
- **文件哈希**：SHA-256、**MD5**、**SHA-1**
- **签名信息**：签名方案 v1/v2/v3/v3.1/v4、签名证书的主体/颁发者/序列号/有效期/签名算法、
  **证书 MD5 / SHA-1 / SHA-256 指纹**、公钥 SHA-256
- **破解版/重签名检测**：比对各签名渠道证书指纹 + 证书占位符/可疑命名（含 `CherryPatch` 这类粘连词）/新鲜度/签名方案缺失等启发式证据；同时扫 `lib/` 下的**运行时注入框架**（Frida Gadget、Xposed、LSPosed、Substrate、Epic 算强证据，SandHook/YAHFA/Dobby 等内联 hook 库算弱证据），结论按证据分成「重签名」「运行时注入」「重签名 + 注入」三类。异常时界面弹出**橙色醒目警示**（英雄卡徽章 + 签名页警示条，附证据明细）
- **查壳 / 加固检测**：识别 360加固保、爱加密、梆梆安全、腾讯乐固、阿里安全、百度加固、
  娜迦、顶象、通付盾、网秦、几维安全、网易易盾、爱加密/御安全、DexGuard、Ijiami、
  AppSealing、Verimatrix 等 **20+ 家厂商**的 so / 资源文件 / dex 字符串 / 入口类特征，
  输出**置信度 + 命中证据**，并能识别**仿冒壳名的恶意包**（如随机数字后缀的假 360 入口类）
- debuggable / allowBackup / 是否自适应图标、文件大小等

## 目录结构

```
apksee/
├── build.py           # 三阶段构建 -> 单 exe 安装包 + 绿色免安装 zip
├── install.bat        # 一键安装 + 关联 .apk（双击运行，源码方式）
├── uninstall.bat      # 一键卸载关联
├── install.ps1        # 安装脚本（HKCU 注册，不需要管理员）
├── uninstall.ps1      # 卸载脚本
├── README.md          # 本文件
├── dist/
│   ├── APK-INFO-VIEWER-Setup.exe            # ★ 发布物一：单文件安装包，约 40 MB，免 Python
│   └── APK-INFO-VIEWER-2.1.20-绿色版.zip      # ★ 发布物二：绿色免安装版，解压即用
├── docs/              # 宣传/使用说明稿
│   ├── APK-INFO-VIEWER-使用说明.html   # 公众号用：图片 base64 内联，整页复制即可
│   ├── APK-INFO-VIEWER-使用说明.md     # Markdown 站点用
│   ├── forum/                          # 论坛(Discuz)用：BBCode / 纯文本，勾「纯文本」再粘
│   └── images/                         # 6 张配图原件（论坛需手动上传，粘贴带不过去）
├── _payload/          # 构建中间产物：目录版那棵树（被打进安装包，不用手动分发）
└── ApkSee/            # 程序本体
    ├── apksee.pyw     # 图形界面入口 + 安装器 / 卸载器
    ├── apk_cli.py     # 命令行查看（python apk_cli.py xxx.apk [--json]）
    ├── version.txt
    ├── assets/app.ico       # 窗口图标
    ├── assets/apk_file.ico  # .apk / .apk.N 文件在资源管理器中的图标
    └── apkparse/      # 自研 APK 解析引擎（AXML + resources.arsc + PKCS#7 + 签名块）
        ├── res.py   axml.py   arsc.py   sig.py   perms.py   packer.py   reader.py
```

**发布给用户两种选择**：想要关联 .apk、有开始菜单和卸载项就用单 exe 安装包；
想解压到一个文件夹随手带着走就用绿色版 zip。安装完成后安装目录里长这样：

```
D:\Program Files\APK-INFO-VIEWER\
├── APK-INFO-VIEWER.exe     # 主程序
├── uninstall.exe           # 卸载器（与主程序是硬链接，同一份数据、不额外占空间）
├── install.info            # 安装清单（7 行元数据 + 全部文件的相对路径，卸载就按它删）
└── _internal\              # 运行时依赖（Python / Tcl / PIL 等，约 1000 个文件）
```

## 运行前提

只需要 **Python 3.8+**（推荐 3.10/3.11/3.12）。安装脚本会自动在系统里寻找
`pythonw.exe`。若未安装，请先到 <https://www.python.org/downloads/> 安装并勾选
“Add to PATH”。程序不依赖任何 pip 包即可运行。

> 可选增强：`pip install pillow`。装了之后：WebP/JPEG 格式的应用图标可正常显示；
> **导出图标时 WebP/JPEG 会被自动转换为 PNG**。不装也能正常显示和导出最常见的 PNG 图标。

## 安装 / 关联

### 方式一：双击安装包（推荐，目标机器不需要 Python）

`dist\APK-INFO-VIEWER-2.1.20-Setup.exe` —— **单个文件，约 40 MB**，发给别人只需要这一个。

双击它直接进**标准安装流程**（没有"绿色模式"）：选安装路径 → 点「安装」→
装到 `…\APK-INFO-VIEWER`，建桌面/开始菜单快捷方式，登记 `.apk` / `.apk.1~.9` 关联与右键菜单，
并在「程序和功能」里登记卸载项，装完自动启动程序。

命令行也行：`APK-INFO-VIEWER-Setup.exe --install-to "<目录>"` 静默安装。

> **每次双击都会弹安装界面**。本机装过旧版的话，安装位置会**自动填成旧版所在目录**，
> 界面上也会提示「直接点安装即可覆盖升级」，不用重新选路径。
> 安装前会先按旧版自己的 `install.info` 清单把旧文件精确卸载干净
> （外来文件不动、空目录才删、注册表关联还原），再铺新版文件，不需要你先手动卸载。

### 方式二：绿色免安装版（2.0.0 新增）

`dist\APK-INFO-VIEWER-2.1.20-绿色版.zip` —— **解压到任意目录，双击里面的
`APK-INFO-VIEWER.exe` 直接用**。适合不想改系统设置、U 盘随身携带、公司电脑不给装软件的场景。

绿色版与安装版**功能完全一样**，区别只在"不动系统"：

- 不弹安装界面，双击 exe 直接进主界面
- 不写注册表、不建桌面/开始菜单快捷方式、不登记卸载项
- 目录里的 `portable.txt` 是模式标记，请不要删除；删掉它就回到安装版行为（双击会弹安装界面）
- 支持把 apk 拖到 exe 上打开、拖到已打开的窗口里打开，也支持
  `APK-INFO-VIEWER.exe xxx.apk`、`--rename` 等参数

绿色版里另附两个脚本，按需要自己决定要不要写注册表：

| 脚本 | 作用 |
|---|---|
| **添加注册表.bat** | 关联 `.apk` / `.apk.1~.9`，加桌面右键两项（查看信息、一键改名），设置专属图标。先备份原来的 `.apk` 默认程序。只写 HKCU，不需要管理员。 |
| **卸载注册表.bat** | 撤销上面写入的关联和右键菜单，还原备份的 `.apk` 默认程序。**不删绿色版文件本身。** |

> 也就是说：点了「添加注册表.bat」之后，绿色版的安装版体验（双击打开、右键改名）就有；
> 点「卸载注册表.bat」就把系统设置复原，文件夹里的程序照用。

### 方式三：源码运行 + install.bat

1. 双击 **`install.bat`**
2. 看到 `Done.` 即安装完成：
   - 程序被复制到 `%LOCALAPPDATA%\Programs\ApkSee`
   - `.apk` 扩展名与右键菜单“查看 APK 信息”已注册（**仅写入当前用户 HKCU，无需管理员权限**）

之后：

- **双击** 任意 `.apk` 文件 → 直接打开查看
- **双击** 被重命名的 APK（`app.apk.1`、`xxx.apk(3).1`、`base.apk.2` …）→ 同样直接打开查看
  （Windows 只把最后一个点之后的部分当作扩展名，所以这些文件的扩展名都是 `.1`/`.2`…，
  安装脚本已把 `.1` ~ `.9` 全部关联）
- `.apk` / `.apk.1` 等文件在资源管理器中会显示 **专属图标**（蓝紫放大镜）
- **右键** `.apk` / `.apk.1` 等 → 菜单第一项“查看 APK 信息 (APK Info Viewer)”，
  第二项“一键改名 (APK Info Viewer)”（2.0.0 新增）
- 窗口顶部按钮：**打开 APK / 复制全部 / 导出报告 / 导出图标 / 改回 .apk / 按应用名命名 / 自定义命名**
- 四个标签页：**基本信息 / 查壳 · 清单 / 权限列表 / 签名 · 校验**
- 界面内**双击任意条目**（应用名、包名、路径、徽章、信息行、权限、签名指纹等）即复制到剪贴板
- 操作反馈为**窗口底部主题色横幅**（复制/导出/改名成功、解析失败等），不遮挡按钮行，自动消失，无需点击关闭

> 说明：Windows 10/11 对“默认应用”有用户级保护。首次在资源管理器里双击 `.apk` 时，
> 可能弹一次“打开方式”选择框——请选择 APK INFO VIEWER 并勾选“始终使用此应用”一次即可；
> 或在右键“打开方式”里选择。注册表关联与右键菜单本身已经生效。

## 打包（安装包 + 绿色版一次出）

```bat
python build.py              :: 三阶段全做
python build.py payload      :: 只重建目录版 payload
python build.py setup        :: 只重建单 exe 安装包
python build.py portable     :: 只重建绿色版 zip（复用现有 payload）
```

产物两个：

- **`dist\APK-INFO-VIEWER-2.1.20-Setup.exe`（约 40 MB，单个文件）**
- **`dist\APK-INFO-VIEWER-2.1.20-绿色版.zip`（约 40 MB，解压即用）**

文件名带版本号，重新构建不会覆盖 2.0.0 及更早的发布物。

### 为什么要分阶段

PyInstaller 的 `--onefile` 产物本身就是"自解压包"，里面**没有一个"裸的" exe**。
如果直接拿它当安装后的主程序，每次启动都要往 `%TEMP%` 解 41 MB —— 正是要避免的。

所以 `build.py` 做三件事：

| 阶段 | 命令 | 产物 | 作用 |
|---|---|---|---|
| 1 | `pyinstaller --onedir` | `_payload\APK-INFO-VIEWER\`（约 1005 文件） | 真正的程序，运行时零解压 |
| 2 | `pyinstaller --onefile --add-data "…\APK-INFO-VIEWER;payload"` | `dist\APK-INFO-VIEWER-2.1.20-Setup.exe` | 单文件安装包，把上面那棵树整个塞进去 |
| 3 | 复制阶段 1 的树 + 写入 `portable.txt` → 压缩 | `dist\APK-INFO-VIEWER-2.1.20-绿色版.zip` | 绿色版，解压即用、不写系统 |

安装时从 `sys._MEIPASS\payload` 铺到安装目录，所以：

- **分发给用户的**：1 个 exe
- **安装后的**：`APK-INFO-VIEWER.exe` + `_internal\`（目录形态）
- **日常运行**：零解压

这和 Inno Setup / NSIS 生成的单文件安装包是同一个原理。

单文件安装包启动时确实要解一次（41 MB → 临时目录），但那是**安装那一次**，
装完临时目录自动清掉（实测 `%TEMP%` 里 `_MEI*` 数量为 0）。

### 打包参数要点

- **路径必须写绝对路径**。PyInstaller 会把脚本所在目录加进搜索路径，相对的 `--add-data`
  会被解析成 `build\ApkSee\assets` 而报 `Unable to find`。
- `--exclude-module numpy` 不能省：PIL 的钩子会把 numpy 一起拖进来（+27 MB），
  而本程序从不使用它。`yaml` 同理。
- 打包根目录用 `os.path.dirname(sys.executable)`（目录版），
  或 `sys._MEIPASS\payload`（单文件安装包）—— 代码里的 `_bundle_dir()` 已经按这两种布局判别。
  **不要**无脑用 `sys._MEIPASS`：PyInstaller 6 在目录版里把它指向了 `_internal`，
  拿它当根会把 `_internal` 里的 1004 个文件全铺到安装目录根上。
- 构建要用装了 PyInstaller 的那个 Python（本机是 3.12）。`build.py` 里用的是 `sys.executable`，
  所以要用对应解释器去启动它。

## 安装 / 卸载

**安装**：双击 `bin\APK-INFO-VIEWER\APK-INFO-VIEWER.exe` → 弹出安装界面 → 安装路径可改
（默认 `D:\Program Files`；只有 C 盘时用 `C:\Program Files`）。
选完路径后**会自动再建一层 `APK-INFO-VIEWER`**，实际装到 `D:\Program Files\APK-INFO-VIEWER`，
界面实时显示"实际安装到: …"。这样目标目录基本是空的，覆盖安装只覆盖自己的文件。

安装会创建**桌面快捷方式**和**开始菜单程序项**，并在「程序和功能」登记卸载项。

**卸载**（两种都行）：

- 双击安装目录里的 **`uninstall.exe`**
- 「控制面板 → 程序和功能」里卸载 **APK INFO VIEWER**

卸载界面会**逐条滚动显示正在删除的文件**（`  242/1007  _internal\tcl_data\...`）。
如果主程序还开着，会先问一句「APK INFO VIEWER 正在运行，是否关闭后卸载？」，
同意就把它关掉再继续。

静默安装/卸载（脚本用）：`APK-INFO-VIEWER.exe --install-to "<目录>"`、`uninstall.exe --silent`。

### 只删自己的文件（重要）

安装和卸载都**不会清空目录**，也不会因为目录里有别的东西就拒绝执行。
能否删某个文件，只看它**在不在安装清单里**：

- `install.info` 是清单本体：头部记录 path / version / install_date / file_count /
  total_bytes / 两个快捷方式路径，之后逐条列出全部文件的相对路径（约 1007 条）。
- 卸载严格按清单逐条删。清单里没有的，一个都不动。
- 整个目录要交给 `rmdir /s` 的前提是**里面每个文件都在清单里** —— 不是看目录名像不像自家的。
  这条是硬约束：`_internal` 下面若被塞了用户的文件，目录就留下，只删里面自家的文件。
- 删完目录空了 → 连目录一起删；还剩别人的东西 → 目录和它们原样保留，并在提示框里列出来。

卸载后如果还剩正在运行的卸载器本身（Windows 不允许进程删自己），关掉窗口后
2~3 秒由外部清理进程收尾；万一仍在，重启即消失。清理期间请不要运行目录里的程序。

### 除了安装目录，还会在哪里产生文件

全部在 `%TEMP%`（即 `C:\Users\<你>\AppData\Local\Temp`），不写系统目录、不写注册表以外的位置：

| 文件 | 用途 | 体积 |
| --- | --- | --- |
| `apksee_diag.log` | 安装/卸载诊断日志（排查"卸载删不掉"这类问题时用） | 封顶 256 KB，超出截断 |
| `apkinfoviewer_instances.json` | 单实例索引（双击已打开的同一个 APK 时唤回原窗口） | 通常 < 1 KB |

这两个都是临时文件，Windows 磁盘清理会收走；卸载时也会顺手清掉。

## 右键一键改名（2.0.0 新增）

安装版会在 `.apk` 的右键菜单里写两项，顺序固定：

1. **查看 APK 信息 (APK Info Viewer)** —— 打开界面查看
2. **一键改名 (APK Info Viewer)** —— 不弹界面，直接改名

改名规则：解析 apk 的应用名与版本名，改成 `应用名_版本名.apk`；**优先中文应用名**，
文件名里的 Windows 非法字符会被替换掉；目标已存在就自动加 `(1)`、`(2)` 序号；
没有版本名时只用应用名；文件名本来就是目标名则什么都不做。

解析失败或改不动时才会弹一个错误提示，成功时**静默完成**，不打断操作。
绿色版不会写右键菜单，但命令行参数同样可用：

```bat
APK-INFO-VIEWER.exe --rename "D:\下载\base.apk"
```

## 命令行用法（可选）

```bat
:: 输出可读文本报告
python ApkSee\apk_cli.py D:\path\app.apk

:: 输出 JSON（便于脚本处理）
python ApkSee\apk_cli.py D:\path\app.apk --json

:: 直接打开 GUI 并加载某文件
pythonw ApkSee\apksee.pyw D:\path\app.apk

:: 按应用名一键改名（安装版右键菜单调用的就是这个参数）
pythonw ApkSee\apksee.pyw --rename "D:\path\base.apk"
```

## 实现原理（要点）

- **APK = ZIP**。用标准库 `zipfile` 读取。
- **`AndroidManifest.xml` 是二进制 AXML**：自研解码器解析其字符串池、
  资源 ID 表与元素/属性节点，取出 package、version、SDK、权限、label/icon 的
  资源引用等。
- **`resources.arsc` 二进制资源表**：解析 package / type / entry，用于把 manifest
  里的 `@string/..`、`@mipmap/..` 这类 **资源引用**还原成真实的**应用名**和**图标文件路径**
  （现代 APK 的资源文件名被混淆成 `res/xx.png`，必须走 ARSC 才能定位图标）。
- **架构**：扫描 `lib/<abi>/` 目录。
- **文件哈希**：`hashlib` **流式**计算整文件 SHA-256 / MD5 / SHA-1（分块读取，不会把几个 G 的包读进内存）。
- **查壳 / 加固**（`apkparse/packer.py`）：对每个厂商特征做**四维加权计分**——
  `lib/*.so` 文件名（2 分）、`assets/` 等资源文件（2 分）、`application` 入口类前缀（3 分）、
  `classes*.dex` 内特征字符串（每个 1 分，至多 2 分）。总分 ≥2 判为检出，
  ≥5 高可信、≥3 中等、≥2 偏低。像 `libjni.so` / `libsec.so` / `libloader.so` 这类**通用文件名**
  只算 1 分弱证据，单独不足以判定（必须再有入口类或 dex 特征佐证）。dex 采用**按需扫描**
  （每个 dex 取头尾各 4MB——`string_data_item` 位于文件尾部，只看头部会漏掉大 dex 的全部字符串；
  结果缓存），避免大包耗时。另检测**仿冒壳**：入口类形如 `com.qihoo.util.stub<随机数>`
  且缺少 360 正规标志文件 `.appkey`、或 `com.secoen.*`（拼写仿冒梆梆 `secneo`）时单独告警。
- **多语言应用名**：ARSC 解析 package/type/entry 与各配置的 locale，`app_names_all`
  列出该 label 资源在所有语言下的取值；界面主名按 `zh-CN > 简体中文 > 繁体中文 > 默认` 取值。
- **签名**：
  - v1（JAR）：从 `META-INF/*.RSA|DSA|EC` 里用**自研极简 DER 解析器**取出 X.509 证书，
    得到主体/颁发者/序列号/有效期/算法/指纹。
  - v2/v3/v3.1：定位 ZIP 末尾的 **APK Signing Block**（`size + ID-value pairs + size + magic`），
    逐个 ID 识别签名方案，并取出各渠道的签名人证书做一致性比对。
  - v4：v4 签名不在 APK 内部，检测同目录下是否存在 `<文件名>.idsig` 伴生文件。
  - 读签名时只取文件尾部片段，不重复读整包。

## 已知限制

- 图标以 APK 内位图为准；若某应用仅含矢量（VectorDrawable）自适应图标而无任何位图，
  则显示占位图。
- 仅解析元数据，不解包 dex/不反编译代码，也不能安装或运行 APK。
- 个别被特殊加固/混淆的极老 APK，AXML/ARSC 可能存在解析边界情况；解析失败会在界面提示原因。
- **查壳基于公开特征库**：能识别主流加固与常见的仿冒壳，但**未收录的自定义壳/新型壳**
  可能只给出“未检出 + 结构可疑”提示；加固结果仅供参考，不等于安全性结论。
- **重签名/破解检测是启发式判断**：证据（证书主体、签发时间、签名方案缺失等）会全部列出，
  最终判断请结合官方渠道指纹比对。

## 许可 / 用途

仅供学习与合法地查看你自己拥有的 APK 信息。





