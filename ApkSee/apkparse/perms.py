PERMS={
"android.permission.INTERNET":"访问网络(联网)","android.permission.ACCESS_NETWORK_STATE":"查看网络连接状态",
"android.permission.ACCESS_WIFI_STATE":"查看 Wi-Fi 状态","android.permission.CHANGE_WIFI_STATE":"修改 Wi-Fi 连接",
"android.permission.CHANGE_NETWORK_STATE":"修改网络连接","android.permission.ACCESS_FINE_LOCATION":"精确地理位置(GPS)",
"android.permission.ACCESS_COARSE_LOCATION":"粗略地理位置","android.permission.ACCESS_BACKGROUND_LOCATION":"后台持续获取位置",
"android.permission.CAMERA":"使用相机拍照/录像","android.permission.RECORD_AUDIO":"录音(麦克风)",
"android.permission.MODIFY_AUDIO_SETTINGS":"修改音频设置","android.permission.READ_PHONE_STATE":"读取手机状态/设备标识",
"android.permission.CALL_PHONE":"直接拨打电话","android.permission.READ_CONTACTS":"读取通讯录",
"android.permission.WRITE_CONTACTS":"写入通讯录","android.permission.GET_ACCOUNTS":"获取账户列表",
"android.permission.READ_SMS":"读取短信","android.permission.SEND_SMS":"发送短信","android.permission.RECEIVE_SMS":"接收短信",
"android.permission.READ_CALL_LOG":"读取通话记录","android.permission.WRITE_EXTERNAL_STORAGE":"写入外部存储(旧)",
"android.permission.READ_EXTERNAL_STORAGE":"读取外部存储(旧)","android.permission.ACCESS_MEDIA_LOCATION":"访问媒体文件位置信息",
"android.permission.READ_MEDIA_IMAGES":"读取图片","android.permission.READ_MEDIA_VIDEO":"读取视频","android.permission.READ_MEDIA_AUDIO":"读取音频",
"android.permission.POST_NOTIFICATIONS":"发送通知(Android 13+)","android.permission.VIBRATE":"控制振动",
"android.permission.FLASHLIGHT":"使用闪光灯","android.permission.WAKE_LOCK":"保持设备唤醒",
"android.permission.FOREGROUND_SERVICE":"运行前台服务","android.permission.REQUEST_INSTALL_PACKAGES":"请求安装应用",
"android.permission.SYSTEM_ALERT_WINDOW":"显示悬浮窗","android.permission.RECEIVE_BOOT_COMPLETED":"开机自启动",
"android.permission.GET_TASKS":"获取运行中的应用","android.permission.QUERY_ALL_PACKAGES":"查询设备上全部应用",
"android.permission.BLUETOOTH":"使用蓝牙(旧)","android.permission.BLUETOOTH_ADMIN":"管理蓝牙(旧)",
"android.permission.BLUETOOTH_CONNECT":"连接蓝牙设备","android.permission.BLUETOOTH_SCAN":"扫描蓝牙设备",
"android.permission.BLUETOOTH_ADVERTISE":"广播蓝牙","android.permission.NFC":"使用 NFC",
"android.permission.SCHEDULE_EXACT_ALARM":"安排精确闹钟","android.permission.USE_EXACT_ALARM":"使用精确闹钟",
"android.permission.READ_CALENDAR":"读取日历","android.permission.WRITE_CALENDAR":"写入日历",
"android.permission.ACCESS_LOCAL_NETWORK":"访问局域网设备","android.permission.ACTIVITY_RECOGNITION":"识别身体活动(计步等)",
"android.permission.BODY_SENSORS":"读取身体传感器数据","android.permission.READ_LOGS":"读取系统日志"}
def describe(name):
    d=PERMS.get(name)
    if d: return d
    if name and "." in name: return "应用/自定义权限"
    return ""
