# =====================================================================
#  APK INFO VIEWER - install / associate .apk and renamed .1 ... .9
#  Uses the packaged self-contained EXE at bin\APK-INFO-VIEWER.
#  HKCU only, no admin required. Run: install.bat
#  NOTE: keep this file UTF-8 WITH BOM (PowerShell 5.1 + Chinese).
# =====================================================================
$ErrorActionPreference = 'Stop'
$here     = $PSScriptRoot
$srcDir   = Join-Path $here 'bin\APK-INFO-VIEWER'          # onedir 布局
$srcFile  = Join-Path $here 'bin\APK-INFO-VIEWER.exe'      # onefile 布局
$appRoot  = Join-Path $env:LOCALAPPDATA 'Programs\ApkSee'
$dest     = Join-Path $appRoot 'APK-INFO-VIEWER'
$progid   = 'ApkSee.apk'
$base     = 'HKCU:\Software\Classes'
$backupKey= 'HKCU:\Software\ApkSee\backup'
$menuName = '查看 APK 信息 (APK Info Viewer)'
$aumid    = 'ApkSee.ApkInfoViewer.v2'

# 两种打包布局都支持: 有目录就整目录复制, 否则按单文件复制
if (Test-Path (Join-Path $srcDir 'APK-INFO-VIEWER.exe')) {
    $onefile = $false
} elseif (Test-Path $srcFile) {
    $onefile = $true
} else {
    Write-Host "[X] packaged exe not found. Looked for:" -ForegroundColor Red
    Write-Host "    $srcDir\APK-INFO-VIEWER.exe   (onedir)"
    Write-Host "    $srcFile                      (onefile)"
    exit 1
}

Write-Host "[1/4] Copying program files to $dest ..." -ForegroundColor Cyan
if (Test-Path $appRoot) {
    Remove-Item -Recurse -Force $appRoot -ErrorAction SilentlyContinue
}
New-Item -ItemType Directory -Force -Path $dest | Out-Null
if ($onefile) {
    Copy-Item -Path $srcFile -Destination $dest -Force
    Write-Host "      layout: onefile (single exe)"
} else {
    Copy-Item -Path (Join-Path $srcDir '*') -Destination $dest -Recurse -Force
    Write-Host "      layout: onedir (exe + _internal)"
}

$exe     = Join-Path $dest 'APK-INFO-VIEWER.exe'
$icon    = '"' + $exe + '",0'
$openCmd = '"' + $exe + '" "%1"'

function Set-Reg([string]$path, [string]$name, [string]$value) {
    if (-not (Test-Path $path)) { New-Item -Path $path -Force | Out-Null }
    Set-ItemProperty -Path $path -Name $name -Value $value
}

# 关联会覆盖用户原有的 .apk / .1-.9 默认打开方式, 先备份, 卸载时还原
function Get-RegDefault([string]$path) {
    if (-not (Test-Path $path)) { return $null }
    $o = Get-ItemProperty -Path $path -ErrorAction SilentlyContinue
    if ($null -eq $o) { return $null }
    return $o.'(default)'
}
function Backup-RegDefault([string]$ext) {
    $path = "$base\$ext"
    if (-not (Test-Path $path)) { return }
    $cur = Get-RegDefault $path
    if ($null -eq $cur -or "$cur" -eq '' -or "$cur" -eq $progid) { return }   # 空的/已是我们的, 无需备份
    if (-not (Test-Path $backupKey)) { New-Item -Path $backupKey -Force | Out-Null }
    $name = $ext.TrimStart('.')
    $old  = (Get-ItemProperty -Path $backupKey -ErrorAction SilentlyContinue).$name
    if ($null -eq $old) {      # 只在第一次安装时记录, 重装不覆盖原始值
        Set-ItemProperty -Path $backupKey -Name $name -Value $cur
    }
}

Write-Host "[2/4] Registering file association (HKCU\Software\Classes) ..." -ForegroundColor Cyan
Set-Reg "$base\$progid"                 '(default)' 'APK Info Viewer'
Set-Reg "$base\$progid\DefaultIcon"     '(default)' $icon
Set-Reg "$base\$progid\shell\open"             '(default)' $menuName
Set-Reg "$base\$progid\shell\open\command"     '(default)' $openCmd
# drop duplicate verbs left by older builds
Remove-Item -Recurse -Force "$base\$progid\shell\ViewInfo" -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force "$base\.apk\shell\ApkSee" -ErrorAction SilentlyContinue

# .apk plus .1 ... .9 (Windows uses only text after the LAST dot as the
# extension, so app.apk.1 and xxx.apk(3).1 are both seen as ".1")
foreach ($ext in @('.apk') + (1..9 | ForEach-Object { ".$_" })) {
    Backup-RegDefault $ext                      # 先备份用户原有的默认打开方式
    Set-Reg "$base\$ext" '(default)' $progid
    Set-Reg "$base\$ext\DefaultIcon" '(default)' $icon
    Set-Reg "$base\$ext\OpenWithProgids" $progid ''
}
Remove-Item -Recurse -Force "$base\.apk.1","$base\.apk.2","$base\.apk.3","$base\.apk.4","$base\.apk.5","$base\.apk.6","$base\.apk.7","$base\.apk.8","$base\.apk.9" -ErrorAction SilentlyContinue

# AppUserModelId icon hint (helps the taskbar / jump list; exe icon is primary)
Set-Reg "$base\AppUserModelId\$aumid" 'ApplicationName' 'APK INFO VIEWER'
Set-Reg "$base\AppUserModelId\$aumid" 'IconUri' $exe

Write-Host "[3/4] Refreshing shell (icons & menus) ..." -ForegroundColor Cyan
try {
    Add-Type -Namespace Win32 -Name ShellNotify -MemberDefinition @'
[DllImport("shell32.dll")]
public static extern void SHChangeNotify(int wEventId, int uFlags, System.IntPtr dwItem1, System.IntPtr dwItem2);
'@
    [Win32.ShellNotify]::SHChangeNotify(0x08000000, 0, [IntPtr]::Zero, [IntPtr]::Zero)
} catch { }

Write-Host "[4/4] Done." -ForegroundColor Green
Write-Host ""
Write-Host "  Installed : $exe"
Write-Host "  Open      : double-click any .apk (or renamed app.apk.1 ... .9)"
Write-Host "  Right-click -> $menuName"
Write-Host "  Tip       : if the taskbar/file icon still looks old, restart explorer"
Write-Host "              or sign out and back in (Windows icon cache)."
Write-Host ""
