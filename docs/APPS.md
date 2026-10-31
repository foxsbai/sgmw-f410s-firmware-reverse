# APK 清单

> 对象：`system.img` 的 `/system/app`、`/system/priv-app`，`vendor.img` 的
> `/vendor/overlay`、`/vendor/theme/{day,night}`。
> 方法：只从每个 APK 的 `AndroidManifest.xml`（二进制 AXML）读取
> `package` / `versionName` / `versionCode`，不执行 APK、不联网。
> 工具：`scripts/apk_info.py`；原始数据：`logs/P3-apks.csv`、`logs/P3-apk-info.log`。
>
> **注意**：仪表（IC）的 HMI **不是 APK**，是 AWTK C 应用 + ROMA 资源包，
> 见 `docs/ARCHITECTURE.md` §4.1。本文件只覆盖 Android 车机侧。

## 1. 总览

| 分组 | APK 数 | APK 总大小 | 是否系统应用 |
|---|---:|---:|---|
| `/system/app` | 20 | 264,928,846 B | 是（普通系统应用） |
| `/system/priv-app` | 47 | 2,470,697,890 B | 是（特权系统应用） |
| `/vendor/overlay` | 1 | 16,818 B | 否（RRO 叠加包） |
| `/vendor/theme/day` | 13 | 154,934,357 B | 否（日间主题应用，非 RRO） |
| `/vendor/theme/night` | 13 | 192,534,869 B | 否（夜间主题应用，非 RRO） |
| **合计** | **94** | **3,083,112,780 B（约 2.87 GiB）** | |

- 94 个 APK 全部解析成功（0 个错误）。
- `/system/priv-app` 占 APK 总体积的 **80%**（2.30 GiB），大头是语音、
  车辆设置、AVM、媒体应用。
- `/vendor/theme` 的 26 个包**不是 RRO 叠加包**（T10 更正）。它们是日夜两套
  完整应用：各含 `classes.dex`（7.9–8.1 MB）与完整 `resources.arsc`，
  `AndroidManifest.xml` 里没有 `<overlay>`/`targetPackage`。包名带
  `.day` / `.night` / `.baojun_theme_*` 后缀。
- 所有系统 APK 都带预编译产物（`oat/arm64/*.odex|*.vdex`），
  所以目录体积大于 APK 本身。

## 2. 重点应用（HMI / 车辆 / OTA）

### 2.1 HMI 与车辆交互

| 应用 | 包名 | 版本 | 作用 | 证据 |
|---|---|---|---|---|
| SGMWLauncher | `com.sgmw.lingos.launcher` | `20251208-1905-9e72530` | 车机主界面/桌面 | 包名 + 应用名；DEX 含 `liblibpag.so`（动效） |
| SGMWSetting | `com.sgmw.lingos.setting` | `20251208-1910-65211e8` | 系统设置 | 包名 |
| SGMWHvac | `com.sgmw.lingos.hvac` | `20251208-1902-3f1cf43` | 空调 | 包名 |
| SGMWVehicleSetting | `com.sgmw.lingos.vehiclesetting` | `20251208-1904-fc587592` | 车辆设置 | 包名；255 MB（含资源） |
| SGMWMediaMusic | `com.sgmw.lingos.music` | `20251208-2037-97649c2ce` | 音乐 | 包名 |
| SGMWMediaVideo | `com.sgmw.lingos.mediavideo` | `20251208-1906-2c4544d` | 视频 | 包名 |
| SGMWBTPhone | `com.sgmw.lingos.btcall` | `20251208-1901-c2616d2` | 蓝牙电话 | 包名 |
| SGMWWeather | `com.sgmw.lingos.weather` | `20251208-1913-50def06` | 天气 | 包名 |
| SGMWMessageBox | `com.sgmw.lingos.messagebox` | `20251208-1909-1d25e28` | 消息中心 | 包名 |
| SGMWUserCenter | `com.sgmw.lingos.usercenter` | `20251208-1911-2701ddb` | 用户中心 | 包名 |
| SGMWSmartReminder | `com.sgmw.lingos.smartreminder` | `20251208-1912-7a4bf11` | 智能提醒 | 包名 |
| SGMWPersonalizedMap | `com.sgmw.psmap` | `V1.0.0 Release.202512051015` | 个性化地图/桌面卡片 | 包名 |
| SGMWSystemUIPlugin | `com.android.systemui.plugin` | `20251208-1903-612c5fb` | SystemUI 插件 | 包名 |
| SGMWThemeStore | `com.sgmw.themestore` | `0.1.0.251103_hprod` | 主题商店/主题下发 | 包名；`/vendor/theme` 下主题应用的启停可能由它管理 `[推测]` |
| SGMWEngMode | `com.sgmw.lingos.engmode` | `20251208-1912-3cacd3d` | 工程模式 | 包名 |
| FactoryTest | `com.sgmw.lingos.factorytest` | `20251208-1913` | 工厂测试 | 包名 |
| SGMWAuto | `com.dji.autoivi` | `F410S0autoivi10332` | AVM/行车影像（大疆） | 包名；FOTA 中 `AutoIviAgent`、`/otadata/data_fota/unzip/autoivi/`、`AutoIvi.apk` |
| SGMWLyraDaemon | `com.aispeech.lyra.daemon` | `lingyu.release.4.0_251203.2.f410s_ota` | 语音守护进程（思必驰） | 包名；784 MB（模型） |
| SGMWLyraView | `com.sgmw.voice_engine` | 同上 | 语音 UI | 包名 |
| SGMWIQY | `com.arcvideo.car.iqy.video` | `3.4.251203(124RC)` | 爱奇艺车机版 | 包名 |
| SGMWSogouInput | `com.sohu.inputmethod.sogou.oem` | `1.0.android_car_wuling_f710c.20250725114113` | 搜狗车机输入法 | 包名 |
| tianshuang.globalmain | `tianshuang.globalmain` | `1.0` | 天双 AVM 主程序 | 包名；与 `/system/*_tianshuang` 对应 |
| CarStateService | `com.sgmw.carstate.service` | `251208.e99e0fc` | 电源/开机动画/MCU 状态 | DEX 含 `sendPowerStateToMCU`、`CAN_SIGNAL_LOST_STATE`、`isBootAnimationRunning` |
| CarPolicyService | `sgmw.car.service` | `9` | 车辆策略/AVM 速度提示 | DEX 含 `mSupportAvmVehicle`、`updateViewByTheme`、`day_avm_speed_tips` |
| SGMWSystemPolicyService | `com.sgmw.systempolicy` | `20251208-1913-56fe829c` | 系统策略 | 包名 |

> `CarStateService` 的 versionName `251208.e99e0fc` 与
> `docs/ANDROID-MANIFEST.md` 中 `packages/apps/CarStateService` 的
> revision `e99e0fc76a44…` 前 7 位一致，说明 APK 版本号确实编码了源码 SHA。

### 2.2 OTA / 升级

| 应用 | 包名 | 版本 | 作用 | 证据 |
|---|---|---|---|---|
| SGMWFota | `com.sgmw.lingos.fota` | `20251208-1912-923f02a` | **整车 FOTA 客户端**：soc / mcu / 显示屏 / autoivi | DEX 字符串：`/otadata/data_fota/unzip/{soc,mcu,socmcu,autoivi}/`、`persist.pateo.mcu_update.path`、`setprop vendor.update.display 1`、`sys.sgmw.update.display.path`、`/display_update.bin`、`SOCMCU upgrade task is triggered`、`Instrument screen installation`；类：`SocMcuAgent`、`McuHandler`、`DisplayAgent`、`DisplayOp`、`AutoIviAgent` |
| SGMWCarota | `com.carota.sgmw` | `1.0.3.2513` | SOTA（应用/内容升级，CarOTA SDK） | DEX 字符串：`Carota_Sota onDownloading/onInstalling`、`com.carota.protobuf.*`、`AgentService`、`SOTA is not Enabled` |
| SystemUpdater | `com.android.car.systemupdater` | `9` | AOSP Car 系统更新 UI | 包名；A/B `update_engine` 的原生前端 |
| （原生）`update_engine` | — | — | A/B payload 写入与校验 | `/system/bin/update_engine`、`update_engine.rc`、`docs/PARTITIONS.md` |

**分工（按现有证据）**：

- `SGMWFota` 负责**整车大包**（`update_config.txt` 里的 `soc` / `mcu`），
  以及显示屏与 AVM 模块；它把包解到 `/otadata/data_fota/unzip/`。
- `SGMWCarota` 是 **CarOTA 的 SOTA 客户端**，走 protobuf/服务端，
  面向应用与内容，不是 A/B 系统分区。
- `com.android.car.systemupdater` + `update_engine` 是 **A/B 全量包**的
  实际执行者（`payload.bin`）。
- 三者是否互相调用、谁先谁后，现有静态证据不足 → `docs/UNKNOWNS.md` U-17 `[推测]`。

## 3. `/system/app`（20 个）

| APK 路径 | 包名 | versionName | versionCode | 大小 |
|---|---|---|---:|---:|
| `/system/app/Bluetooth/Bluetooth.apk` | `com.android.bluetooth` | `9` | 28 | 2,295,555 |
| `/system/app/BluetoothMidiService/BluetoothMidiService.apk` | `com.android.bluetoothmidiservice` | `9` | 28 | 20,887 |
| `/system/app/CaptivePortalLogin/CaptivePortalLogin.apk` | `com.android.captiveportallogin` | `9` | 28 | 377,498 |
| `/system/app/CarMapsPlaceholder/CarMapsPlaceholder.apk` | `com.android.car.mapsplaceholder` | `9` | 28 | 687,253 |
| `/system/app/CarPolicyService/CarPolicyService.apk` | `sgmw.car.service` | `9` | 28 | 174,508 |
| `/system/app/CertInstaller/CertInstaller.apk` | `com.android.certinstaller` | `9` | 28 | 242,573 |
| `/system/app/CompanionDeviceManager/CompanionDeviceManager.apk` | `com.android.companiondevicemanager` | `9` | 28 | 25,352 |
| `/system/app/ExtShared/ExtShared.apk` | `android.ext.shared` | `1` | 1 | 8,599 |
| `/system/app/KeyChain/KeyChain.apk` | `com.android.keychain` | `9` | 28 | 82,624 |
| `/system/app/LPPeService/LPPeService.apk` | `com.mediatek.location.lppe.main` | `1.0` | 1 | 70,289 |
| `/system/app/MTKLogger/MTKLogger.apk` | `com.mediatek.mtklogger` | `5.0.0` | 40000 | 461,002 |
| `/system/app/NfcNci/NfcNci.apk` | `com.android.nfc` | `9` | 28 | 1,239,423 |
| `/system/app/NlpService/NlpService.apk` | `com.mediatek.nlpservice` | `1.0` | 1 | 29,255 |
| `/system/app/SGMWIQY/SGMWIQY.apk` | `com.arcvideo.car.iqy.video` | `3.4.251203(124RC)` | 251203 | 75,640,020 |
| `/system/app/SGMWSogouInput/SGMWSogouInput.apk` | `com.sohu.inputmethod.sogou.oem` | `1.0.android_car_wuling_f710c.20250725114113` | 29223581 | 53,244,628 |
| `/system/app/SecureElement/SecureElement.apk` | `com.android.se` | `9` | 28 | 69,971 |
| `/system/app/SystemUpdater/SystemUpdater.apk` | `com.android.car.systemupdater` | `9` | 28 | 679,517 |
| `/system/app/YGPS/YGPS.apk` | `com.mediatek.ygps` | `1.1` | 2 | 312,385 |
| `/system/app/globalmain/globalmain.apk` | `tianshuang.globalmain` | `1.0` | 10 | 1,863,545 |
| `/system/app/webview/webview.apk` | `com.android.webview` | `66.0.3359.158` | 336015855 | 127,403,962 |

## 4. `/system/priv-app`（47 个）

| APK 路径 | 包名 | versionName | versionCode | 大小 |
|---|---|---|---:|---:|
| `/system/priv-app/Baidu_Location/Baidu_Location.apk` | `com.baidu.map.location` | `5.1.0` | 51 | 2,231,429 |
| `/system/priv-app/CalendarProvider/CalendarProvider.apk` | `com.android.providers.calendar` | `9` | 28 | 672,566 |
| `/system/priv-app/CarMediaApp/CarMediaApp.apk` | `com.android.car.media` | `9` | 28 | 8,742,535 |
| `/system/priv-app/CarService/CarService.apk` | `com.android.car` | `9` | 28 | 8,026,241 |
| `/system/priv-app/CarStateService/CarStateService.apk` | `com.sgmw.carstate.service` | `251208.e99e0fc` | 28 | 1,497,013 |
| `/system/priv-app/ContactsProvider/ContactsProvider.apk` | `com.android.providers.contacts` | `9` | 28 | 1,119,139 |
| `/system/priv-app/DefaultContainerService/DefaultContainerService.apk` | `com.android.defcontainer` | `9` | 28 | 24,990 |
| `/system/priv-app/DownloadProvider/DownloadProvider.apk` | `com.android.providers.downloads` | `9` | 28 | 697,224 |
| `/system/priv-app/ExtServices/ExtServices.apk` | `android.ext.services` | `1` | 1 | 45,470 |
| `/system/priv-app/FactoryTest/FactoryTest.apk` | `com.sgmw.lingos.factorytest` | `20251208-1913` | 1 | 20,538,979 |
| `/system/priv-app/FusedLocation/FusedLocation.apk` | `com.android.location.fused` | `9` | 28 | 29,086 |
| `/system/priv-app/InputDevices/InputDevices.apk` | `com.android.inputdevices` | `9` | 28 | 175,862 |
| `/system/priv-app/ManagedProvisioning/ManagedProvisioning.apk` | `com.android.managedprovisioning` | `9` | 28 | 3,065,349 |
| `/system/priv-app/MediaProvider/MediaProvider.apk` | `com.android.providers.media` | `9` | 900 | 272,168 |
| `/system/priv-app/MmsService/MmsService.apk` | `com.android.mms.service` | `9` | 28 | 238,050 |
| `/system/priv-app/PackageInstaller/PackageInstaller.apk` | `com.android.packageinstaller` | `9` | 28 | 6,758,644 |
| `/system/priv-app/ProxyHandler/ProxyHandler.apk` | `com.android.proxyhandler` | `9` | 28 | 20,894 |
| `/system/priv-app/SGMWAuto/SGMWAuto.apk` | `com.dji.autoivi` | `F410S0autoivi10332` | 10332 | 232,948,635 |
| `/system/priv-app/SGMWBTPhone/SGMWBTPhone.apk` | `com.sgmw.lingos.btcall` | `20251208-1901-c2616d2` | 416 | 24,863,905 |
| `/system/priv-app/SGMWCarota/SGMWCarota.apk` | `com.carota.sgmw` | `1.0.3.2513` | 29052485 | 12,336,968 |
| `/system/priv-app/SGMWEngMode/SGMWEngMode.apk` | `com.sgmw.lingos.engmode` | `20251208-1912-3cacd3d` | 59 | 19,561,808 |
| `/system/priv-app/SGMWFota/SGMWFota.apk` | `com.sgmw.lingos.fota` | `20251208-1912-923f02a` | 14 | 19,288,770 |
| `/system/priv-app/SGMWHvac/SGMWHvac.apk` | `com.sgmw.lingos.hvac` | `20251208-1902-3f1cf43` | 1 | 46,134,481 |
| `/system/priv-app/SGMWLauncher/SGMWLauncher.apk` | `com.sgmw.lingos.launcher` | `20251208-1905-9e72530` | 1 | 47,368,535 |
| `/system/priv-app/SGMWLyraDaemon/SGMWLyraDaemon.apk` | `com.aispeech.lyra.daemon` | `lingyu.release.4.0_251203.2.f410s_ota` | 726 | 783,920,684 |
| `/system/priv-app/SGMWLyraView/SGMWLyraView.apk` | `com.sgmw.voice_engine` | `lingyu.release.4.0_251203.2.f410s_ota` | 726 | 166,409,797 |
| `/system/priv-app/SGMWMediaMusic/SGMWMediaMusic.apk` | `com.sgmw.lingos.music` | `20251208-2037-97649c2ce` | 1 | 213,177,754 |
| `/system/priv-app/SGMWMediaVideo/SGMWMediaVideo.apk` | `com.sgmw.lingos.mediavideo` | `20251208-1906-2c4544d` | 1 | 16,430,353 |
| `/system/priv-app/SGMWMessageBox/SGMWMessageBox.apk` | `com.sgmw.lingos.messagebox` | `20251208-1909-1d25e28` | 1 | 42,730,113 |
| `/system/priv-app/SGMWPersonalizedMap/SGMWPersonalizedMap.apk` | `com.sgmw.psmap` | `V1.0.0 Release.202512051015` | 1560 | 192,661,789 |
| `/system/priv-app/SGMWSetting/SGMWSetting.apk` | `com.sgmw.lingos.setting` | `20251208-1910-65211e8` | 1 | 81,966,747 |
| `/system/priv-app/SGMWSmartReminder/SGMWSmartReminder.apk` | `com.sgmw.lingos.smartreminder` | `20251208-1912-7a4bf11` | 1 | 16,654,082 |
| `/system/priv-app/SGMWSystemPolicyService/SGMWSystemPolicyService.apk` | `com.sgmw.systempolicy` | `20251208-1913-56fe829e` | 1 | 3,268,162 |
| `/system/priv-app/SGMWSystemUIPlugin/SGMWSystemUIPlugin.apk` | `com.android.systemui.plugin` | `20251208-1903-612c5fb` | 1 | 26,293,203 |
| `/system/priv-app/SGMWThemeStore/SGMWThemeStore.apk` | `com.sgmw.themestore` | `0.1.0.251103_hprod` | 251103 | 66,323,990 |
| `/system/priv-app/SGMWUserCenter/SGMWUserCenter.apk` | `com.sgmw.lingos.usercenter` | `20251208-1911-2701ddb` | 156 | 35,859,779 |
| `/system/priv-app/SGMWVehicleSetting/SGMWVehicleSetting.apk` | `com.sgmw.lingos.vehiclesetting` | `20251208-1904-fc587592` | 1 | 255,585,785 |
| `/system/priv-app/SGMWWeather/SGMWWeather.apk` | `com.sgmw.lingos.weather` | `20251208-1913-50def06` | 76 | 45,836,600 |
| `/system/priv-app/Settings/Settings.apk` | `com.android.settings` | `9` | 28 | 32,196,413 |
| `/system/priv-app/SettingsProvider/SettingsProvider.apk` | `com.android.providers.settings` | `9` | 28 | 299,977 |
| `/system/priv-app/Shell/Shell.apk` | `com.android.shell` | `9` | 28 | 725,727 |
| `/system/priv-app/StatementService/StatementService.apk` | `com.android.statementservice` | `1.0` | 1 | 74,142 |
| `/system/priv-app/StorageManager/StorageManager.apk` | `com.android.storagemanager` | `9` | 28 | 4,623,021 |
| `/system/priv-app/SystemUI/SystemUI.apk` | `com.android.systemui` | `9` | 28 | 15,368,927 |
| `/system/priv-app/TeleService/TeleService.apk` | `com.android.phone` | `9` | 28 | 8,189,498 |
| `/system/priv-app/Telecom/Telecom.apk` | `com.android.server.telecom` | `9` | 28 | 5,036,096 |
| `/system/priv-app/TelephonyProvider/TelephonyProvider.apk` | `com.android.providers.telephony` | `9` | 28 | 406,510 |

## 5. `/vendor/overlay`（1 个）

| APK 路径 | 包名 | versionName | versionCode |
|---|---|---|---:|
| `/vendor/overlay/SysuiDarkTheme/SysuiDarkThemeOverlay.apk` | `com.android.systemui.theme.dark` | `1.0` | 1 |

## 6. `/vendor/theme/day`（13 个）

| APK 路径 | 包名 | versionName | versionCode |
|---|---|---|---:|
| `/vendor/theme/day/SGMWFota_ThemeDay.apk` | `com.sgmw.lingos.fota.baojun.theme_day` | `1.0` | 1 |
| `/vendor/theme/day/SGMWHvac_ThemeDay.apk` | `com.sgmw.lingos.hvac.baojun_theme_day` | `20251208-1853-3f1cf43` | 1 |
| `/vendor/theme/day/SGMWLauncher_ThemeDay.apk` | `com.sgmw.lingos.launcher.day` | `1.0` | 1 |
| `/vendor/theme/day/SGMWMediaMusic_ThemeDay.apk` | `com.sgmw.lingos.music` | `1.0` | 1 |
| `/vendor/theme/day/SGMWMediaVideo_ThemeDay.apk` | `com.sgmw.lingos.mediavideo.baojun_theme_day` | `20251208-1856-2c4544d` | 1 |
| `/vendor/theme/day/SGMWMessageBox_ThemeDay.apk` | `com.sgmw.lingos.messagebox` | `1.0` | 1 |
| `/vendor/theme/day/SGMWPersonalizedMap_ThemeDay.apk` | `com.sgmw.psmap.theme.baojun.day` | `—` | 1560 |
| `/vendor/theme/day/SGMWSetting_ThemeDay.apk` | `com.sgmw.lingos.setting.baojun.day` | `1.0` | 1 |
| `/vendor/theme/day/SGMWSystemUIPlugin_ThemeDay.apk` | `com.android.systemui.baojun.day` | `20251208-1854-612c5fb` | 1 |
| `/vendor/theme/day/SGMWUserCenter_ThemeDay.apk` | `com.sgmw.lingos.usercenter` | `1.0` | 1 |
| `/vendor/theme/day/SGMWVehicleSettings_ThemeDay.apk` | `com.pateo.sgmw.vehiclesetting.baojun_theme_day` | `1.0` | 1 |
| `/vendor/theme/day/SGMWWeather_ThemeDay.apk` | `com.sgmw.lingos.weather.baojun_theme_day` | `1.0` | 1 |
| `/vendor/theme/day/SGMW_BTPhone_ThemeDay.apk` | `com.sgmw.lingos.btcall.baojun.theme_day` | `20251208-1852-c2616d2` | 1 |

## 7. `/vendor/theme/night`（13 个）

| APK 路径 | 包名 | versionName | versionCode |
|---|---|---|---:|
| `/vendor/theme/night/SGMWFota_ThemeNight.apk` | `com.sgmw.lingos.fota.baojun.theme_night` | `1.0` | 1 |
| `/vendor/theme/night/SGMWHvac_ThemeNight.apk` | `com.sgmw.lingos.hvac.baojun_theme_night` | `20251208-1853-3f1cf43` | 1 |
| `/vendor/theme/night/SGMWLauncher_ThemeNight.apk` | `com.sgmw.lingos.launcher.night` | `1.0` | 1 |
| `/vendor/theme/night/SGMWMediaMusic_ThemeNight.apk` | `com.sgmw.lingos.music` | `1.0` | 1 |
| `/vendor/theme/night/SGMWMediaVideo_ThemeNight.apk` | `com.sgmw.lingos.mediavideo.baojun_theme_night` | `20251208-1856-2c4544d` | 1 |
| `/vendor/theme/night/SGMWMessageBox_ThemeNight.apk` | `com.sgmw.lingos.messagebox` | `1.0` | 1 |
| `/vendor/theme/night/SGMWPersonalizedMap_ThemeNight.apk` | `com.sgmw.psmap.theme.baojun.night` | `—` | 1560 |
| `/vendor/theme/night/SGMWSetting_ThemeNight.apk` | `com.sgmw.lingos.setting.baojun.night` | `1.0` | 1 |
| `/vendor/theme/night/SGMWSystemUIPlugin_ThemeNight.apk` | `com.android.systemui.baojun.night` | `20251208-1854-612c5fb` | 1 |
| `/vendor/theme/night/SGMWUserCenter_ThemeNight.apk` | `com.sgmw.lingos.usercenter` | `1.0` | 1 |
| `/vendor/theme/night/SGMWVehicleSettings_ThemeNight.apk` | `com.pateo.sgmw.vehiclesetting.baojun_theme_night` | `1.0` | 1 |
| `/vendor/theme/night/SGMWWeather_ThemeNight.apk` | `com.sgmw.lingos.weather.baojun_theme_night` | `1.0` | 1 |
| `/vendor/theme/night/SGMW_BTPhone_ThemeNight.apk` | `com.sgmw.lingos.btcall.baojun.theme_night` | `20251208-1852-c2616d2` | 1 |

## 8. 主题叠加包对照

| 功能 | day 包名 | night 包名 |
|---|---|---|
| Launcher | `com.sgmw.lingos.launcher.day` | `com.sgmw.lingos.launcher.night` |
| Setting | `com.sgmw.lingos.setting.baojun.day` | `com.sgmw.lingos.setting.baojun.night` |
| Hvac | `com.sgmw.lingos.hvac.baojun_theme_day` | `com.sgmw.lingos.hvac.baojun_theme_night` |
| VehicleSetting | `com.pateo.sgmw.vehiclesetting.baojun_theme_day` | `com.pateo.sgmw.vehiclesetting.baojun_theme_night` |
| MediaMusic | `com.sgmw.lingos.music` | `com.sgmw.lingos.music` |
| MediaVideo | `com.sgmw.lingos.mediavideo.baojun_theme_day` | `com.sgmw.lingos.mediavideo.baojun_theme_night` |
| MessageBox | `com.sgmw.lingos.messagebox` | `com.sgmw.lingos.messagebox` |
| BTPhone | `com.sgmw.lingos.btcall.baojun.theme_day` | `com.sgmw.lingos.btcall.baojun.theme_night` |
| Weather | `com.sgmw.lingos.weather.baojun_theme_day` | `com.sgmw.lingos.weather.baojun_theme_night` |
| UserCenter | `com.sgmw.lingos.usercenter` | `com.sgmw.lingos.usercenter` |
| SystemUIPlugin | `com.android.systemui.baojun.day` | `com.android.systemui.baojun.night` |
| PersonalizedMap | `com.sgmw.psmap.theme.baojun.day` | `com.sgmw.psmap.theme.baojun.night` |
| Fota | `com.sgmw.lingos.fota.baojun.theme_day` | `com.sgmw.lingos.fota.baojun.theme_night` |

- 3 对包名完全相同（Music / MessageBox / UserCenter），
  可能是同一 APK 内的日/夜资源由运行期切换，也可能只是出包时没改名 `[推测]`。
- 其余 10 对是包名各异的完整应用，可并存、分别启用/禁用（**不是 RRO**，T10）。

## 9. 说明与限制

- versionName 直接来自二进制 manifest；个别为空（`SGMWPersonalizedMap_ThemeDay`）
  是 APK 本身没写，不是解析失败。
- "是否系统应用"按所在分区判定：`/system/app`、`/system/priv-app` 为系统应用；
  `/vendor/overlay` 才是 RRO 叠加包；`/vendor/theme` 是**完整应用**（T10 已核对清单）。
  `/vendor/theme` 的签名与 `sharedUserId` 未逐一检查（已知 SystemUIPlugin 声明
  `android.uid.systemui`，因此需平台签名）。
- 未解析 APK 的 `resources.arsc`，因此没有应用中文名；上表的"作用"来自
  包名、目录名与 DEX 字符串，凡无直接字符串支撑的均已在正文标 `[推测]`。
- 94 个 APK 中未发现 `com.android.vending`（Google Play）、`com.google.*`
  （GMS）等；这是一套**无 GMS** 的车机固件。
