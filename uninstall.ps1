# =====================================================================
#  ApkSee - remove file association and installed files (HKCU only)
#  Run: uninstall.bat
#  NOTE: this file must stay UTF-8 WITH BOM (PowerShell 5.1 needs it).
# =====================================================================
$ErrorActionPreference = 'SilentlyContinue'
$base   = 'HKCU:\Software\Classes'
$appDir = Join-Path $env:LOCALAPPDATA 'Programs\ApkSee'
$progid = 'ApkSee.apk'
$backupKey = 'HKCU:\Software\ApkSee\backup'

Write-Host "Removing registry entries ..." -ForegroundColor Cyan

# our ProgID (description / icon / verbs)
Remove-Item -Recurse -Force "$base\$progid"

# explicit .apk context menu (legacy verb)
Remove-Item -Recurse -Force "$base\.apk\shell\ApkSee"

function Get-RegDefault([string]$path) {
    if (-not (Test-Path $path)) { return $null }
    $o = Get-ItemProperty -Path $path -ErrorAction SilentlyContinue
    if ($null -eq $o) { return $null }
    return $o.'(default)'
}

# .apk.1 ... .apk.9 是历史遗留的错误键 (资源管理器从不使用), 直接清掉
Remove-Item -Recurse -Force "$base\.apk.1","$base\.apk.2","$base\.apk.3","$base\.apk.4","$base\.apk.5","$base\.apk.6","$base\.apk.7","$base\.apk.8","$base\.apk.9" -ErrorAction SilentlyContinue

# 逐个扩展名: 恢复安装前的默认打开方式, 再只移除本程序添加的项,
# 绝不能整键删除 —— 用户原本可能把 .1 /.apk 关联给了别的程序
foreach ($ext in @('.apk') + (1..9 | ForEach-Object { ".$_" })) {
    $path = "$base\$ext"
    if (-not (Test-Path $path)) { continue }

    $saved = $null
    if (Test-Path $backupKey) {
        $saved = (Get-ItemProperty -Path $backupKey -ErrorAction SilentlyContinue).($ext.TrimStart('.'))
    }
    $cur = Get-RegDefault $path
    if ($null -ne $saved -and "$saved" -ne '') {
        Set-ItemProperty -Path $path -Name '(default)' -Value $saved      # 还原原来的关联
    } elseif ("$cur" -eq $progid) {
        Remove-ItemProperty -Path $path -Name '(default)' -ErrorAction SilentlyContinue
    }

    Remove-ItemProperty -Path "$path\OpenWithProgids" -Name $progid -ErrorAction SilentlyContinue

    $di = Get-RegDefault "$path\DefaultIcon"
    if ($di -and "$di".Contains('APK-INFO-VIEWER')) {
        Remove-Item -Recurse -Force "$path\DefaultIcon" -ErrorAction SilentlyContinue
    }

    # 空的子键 (我们自己建的) 才删除
    foreach ($sub in @('OpenWithProgids','shell')) {
        $sp = "$path\$sub"
        if (Test-Path $sp) {
            $k = Get-Item $sp
            if ($k.ValueCount -eq 0 -and $k.SubKeyCount -eq 0) {
                Remove-Item -Force $sp -ErrorAction SilentlyContinue
            }
        }
    }

    # 整个 .ext 键只在彻底空了之后才删
    $k = Get-Item $path
    if ($k.ValueCount -eq 0 -and $k.SubKeyCount -eq 0) {
        Remove-Item -Force $path -ErrorAction SilentlyContinue
    }
}

# 备份用完即删
Remove-Item -Recurse -Force $backupKey -ErrorAction SilentlyContinue

# notify shell to refresh icons & menus
try {
    Add-Type -Namespace Win32 -Name ShellNotify -MemberDefinition '[DllImport("shell32.dll")] public static extern void SHChangeNotify(int wEventId, int uFlags, System.IntPtr dwItem1, System.IntPtr dwItem2);'
    [Win32.ShellNotify]::SHChangeNotify(0x08000000, 0, [IntPtr]::Zero, [IntPtr]::Zero)
} catch { }

# legacy key from older ApkSee versions (was registered at a wrong path)
Remove-Item -Recurse -Force "$base\AppPath\apksee.pyw"
Remove-Item -Recurse -Force "$base\AppUserModelId\ApkSee.ApkInfoViewer.v2"
Remove-Item -Recurse -Force "$base\AppUserModelId\ApkSee.ApkInfoViewer.1"

if (Test-Path $appDir) {
    Write-Host "Removing program folder: $appDir" -ForegroundColor Cyan
    Remove-Item -Recurse -Force $appDir
}

Write-Host "Uninstalled. Explorer may need a restart to refresh the menu." -ForegroundColor Green
