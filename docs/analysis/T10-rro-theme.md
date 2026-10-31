# T10: 车机「主题包」分析 —— 不是 RRO，是整套日/夜应用

> 对象：`extracted/tice/fs/apks/vendor/theme/{day,night}/`（各 **13** 个 APK，非 15）
> 工具：`scripts/t10_scan.py`（自带极简 AXML 字符串池解析，无需 androguard/aapt）
> 原始输出：`docs/analysis/logs/T10-scan.txt`、`docs/analysis/T10-overlay-map.csv`
> 纯静态分析，未连车机。

## 结论（先看这里）

1. **这批包不是 RRO 叠加包。** 每个 APK 的 `AndroidManifest.xml` 里**没有 `<overlay>` 元素**，
   也**没有 `targetPackage` 属性**（字符串池里两个词都不存在），反之每个包都自带
   `classes.dex`（7.9–8.1 MB）和完整的 `resources.arsc`（1.2 MB）。
   RRO 包按定义无代码、只有一个空的 overlay 清单。
2. 它们是**同一应用的「日/夜两套完整构建」**：各自有独立包名
   （`…theme_day` / `…theme_night`、`.day` / `.night`），并排安装、整套切换。
   因此换肤深度是「整套应用替换」，颜色、图片、布局、字符串、代码全都可以不同。
3. 镜像里**唯一真正的 RRO** 是 `vendor/overlay/SysuiDarkTheme/SysuiDarkThemeOverlay.apk`，
   包名 `com.android.systemui.theme.dark`，目标 `com.android.systemui`。
4. 日/夜差异实测（zip CRC 比对）：同名条目大量**内容不同**（如 Launcher 432 个），
   且夜间版常有大量**新增资源**（Music 仅 night 739 个、Map 622 个、Setting 338 个）。
   所以不是「只换颜色」——是两套独立美工与布局。
5. **自制新主题不能走 RRO 路径**（原假设不成立）；要么改这两套包本身（需要平台签名），
   要么另想办法。详见 §4。

## 1. 清点：13 对（更正「15 个」）

| 应用 | Day 包 | Night 包 | 大小 Day/Night | 包名（Day → Night） | 主 APK 位置 |
|---|---|---|---:|---|---|
| Fota | `SGMWFota_ThemeDay.apk` | `…ThemeNight.apk` | 9.8 / 9.8 MB | `…fota.baojun.theme_day` → `…theme_night` | `priv-app/SGMWFota/` |
| Hvac | `SGMWHvac_ThemeDay.apk` | 〃 | 13.7 / 13.3 MB | `…hvac.baojun_theme_day` → `…_theme_night` | `priv-app/SGMWHvac/` |
| Launcher | `SGMWLauncher_ThemeDay.apk` | 〃 | 11.5 / 13.4 MB | `…launcher.day` → `…launcher.night` | `priv-app/SGMWLauncher/` |
| MediaMusic | `SGMWMediaMusic_ThemeDay.apk` | 〃 | 10.7 / 15.8 MB | `com.sgmw.lingos.music`（**同名**） | `priv-app/SGMWMediaMusic/` |
| MediaVideo | `SGMWMediaVideo_ThemeDay.apk` | 〃 | 9.5 / 10.0 MB | `…mediavideo.baojun_theme_day` → `…_night` | `priv-app/SGMWMediaVideo/` |
| MessageBox | `SGMWMessageBox_ThemeDay.apk` | 〃 | 9.8 / 10.0 MB | `com.sgmw.lingos.messagebox`（**同名**） | `priv-app/SGMWMessageBox/` |
| PersonalizedMap | `SGMWPersonalizedMap_ThemeDay.apk` | 〃 | 2.1 / 4.4 MB | `com.sgmw.psmap.theme.baojun.day` → `.night` | `priv-app/SGMWPersonalizedMap/` |
| Setting | `SGMWSetting_ThemeDay.apk` | 〃 | 20.4 / 41.9 MB | `…setting.baojun.day` → `.night` | `priv-app/SGMWSetting/` |
| SystemUIPlugin | `SGMWSystemUIPlugin_ThemeDay.apk` | 〃 | 10.6 / 11.6 MB | `sharedUserId="android.uid.systemui"` | `priv-app/SGMWSystemUIPlugin/` |
| UserCenter | `SGMWUserCenter_ThemeDay.apk` | 〃 | 9.6 / 9.9 MB | `com.sgmw.lingos.usercenter`（**同名**） | `priv-app/SGMWUserCenter/` |
| VehicleSettings | `SGMWVehicleSettings_ThemeDay.apk` | 〃 | 27.5 / 31.2 MB | `com.pateo.sgmw.vehiclesetting.baojun_theme_day` → `_night` | `priv-app/SGMWVehicleSetting/` |
| Weather | `SGMWWeather_ThemeDay.apk` | 〃 | 10.0 / 11.1 MB | `…weather.baojun_theme_day` → `…_night` | `priv-app/SGMWWeather/` |
| BTPhone | `SGMW_BTPhone_ThemeDay.apk` | 〃 | 9.8 / 10.2 MB | `com.sgmw.lingos.btcall.baojun.theme_day` → `.theme_night` | `priv-app/SGMWBTPhone/` |

**关键分化：三个应用（MediaMusic / MessageBox / UserCenter）日夜版包名完全相同**，
说明它们无法并存——只能装其中一个，切换时是「换包」而不是「启停包」。
其余 10 个包名不同，可以并存、按需启用。

完整机器可读表：`docs/analysis/T10-overlay-map.csv`。

## 2. 覆盖范围：不只是颜色

证据（详见 `T10-scan.txt` 末段）：

| 应用 | 同名同内容 | 同名异内容 | 仅 day | 仅 night |
|---|---:|---:|---:|---:|
| Launcher | 368 | **432** | 51 | **243** |
| Setting | 397 | **496** | 47 | 338 |
| SystemUIPlugin | 393 | **504** | 67 | 290 |
| VehicleSettings | 363 | **463** | 174 | 326 |
| Music | 708 | 259 | 49 | **739** |
| PersonalizedMap | 19 | 77 | 49 | **622** |

- 「同名异内容」= 同一资源路径下图片/布局内容不同 → **图片被替换**。
- 「仅 night」= 夜间版独有的资源（多为额外背景/动效帧）→ **资源集本身不同**。
- 包体差异也能说明：Setting 夜间版 41.9 MB vs 日间 20.4 MB（翻倍）。
- 资源路径是混淆后的短名（`res/6q.png`、`res/y41.png`），是 AAPT2 资源优化 +
  名称混淆（`resources.arsc` 里仍是原始资源名，可用于定位）。

**判定：overlay（准确说是「主题应用」）覆盖的是整套 UI —— 颜色、图片、布局、字符串，
连代码都可能不同（两版 dex 大小不一致）。**

## 3. 启用机制

### 3.1 已确认

| 项 | 结论 |
|---|---|
| RRO 机制 | 本批包**不用**。真正的 RRO 只有 `vendor/overlay/SysuiDarkTheme/`（→ `com.android.systemui`），那是系统自带深色模式，与 SGMW 主题无关 |
| 静态启用配置 | 在 `fs` 里搜 `theme_day` / `theme_night` / `ThemeDay`（xml/rc/prop/json/txt）→ **0 处命中**。说明没有静态 enable 列表 |
| 权限线索 | `SGMWSetting.apk` 声明 `android.Manifest.permission.MODIFY_DAY_NIGHT_MODE`（平台自定义权限），说明日夜切换由系统级组件驱动 |
| 组件线索 | `priv-app/SGMWThemeStore/` 存在 → 主题商店/主题管理端 `[推测]`。**T21 更正**：ThemeStore 业务代码里没有切换逻辑，与日夜切换无关；真机制是 `com.qg.skin` 换肤框架，见 `T21-theme-switch.md` |

### 3.2 切换方式（T21 已查清，推翻此前的两种推断）

**此前的推断（作废）**：包名不同 → 两套应用并存、`pm enable/disable` 启停；
包名相同 → 换装。**两条都错**——这些 APK **从未被安装**。

**实际机制（T21）**：厂商换肤框架 `com.qg.skin`。`DisplayManagerImpl.changeUiMode()`
写 `Settings.Global["com_qg_skin_custom_path"]`（`/vendor/theme/day|night`），
每个应用内嵌的 `SkinManager` 收到变化后用 `AssetManager.addAssetPath()` 把对应 APK
作为**资源包**加载。不安装、不校验签名、不涉及 PackageManager。
详见 `docs/analysis/T21-theme-switch.md`。

验证方法（需连设备，本轮不做）：`pm list packages | grep lingos`、
`adb shell pm list packages -d`（看被 disable 的那一套）、
`dumpsys package com.sgmw.lingos.launcher.day | grep enabled`。

## 4. 自制主题可行性

**先说结论：这不是「做一个 RRO 包」的问题，原计划的技术路径不成立。**

| 问题 | 回答 |
|---|---|
| overlay 需要什么签名？ | 不适用——本批不是 RRO。它们作为 priv-app 安装，`SystemUIPlugin` 还声明了 `sharedUserId="android.uid.systemui"`，**必须平台签名**才能装进 priv-app 并拿到 systemui uid。 |
| userdebug + test-keys 能否用自签 key？ | 普通应用可以；但要**替换**这些包需要 platform 签名。若手上有该镜像的 platform 密钥（test-keys 通常随源码树可得），就能签。`[未验证]` |
| 改一个颜色要几步？ | 不能只改一个颜色：要解包对应主题 APK → 改资源 → 重打包 → **平台重签** → 推回 `/system/priv-app` 或 `/vendor` → 重启（priv-app 变更通常需要 remount + 重启，且会破坏 OTA 校验）。 |
| 更简单的替代？ | 见下。 |

替代路径对比：

| 方案 | 风险 | 可行性 |
|---|---|---|
| 只改**真正的 RRO** `SysuiDarkThemeOverlay.apk`（控制 systemui 深色） | 低（RRO 可随时 enable/disable） | 高，但只能改 systemui 的深色配色，管不到 SGMW 应用 |
| 新建自己的 RRO 去覆盖 SGMW 应用资源 | 低 | **不可行**：RRO 只能覆盖**已存在**的资源；而这些应用资源名已混淆，且 RRO 需要同签名才能覆盖 `signature` 级资源。`[推测]` |
| 直接改主题 APK（推荐度最低） | 高：平台签名 + 系统分区写入 + OTA 校验 | 理论可行 |
| 走 SGMWThemeStore 的官方主题接口 | 低 | 未知，需实机看该应用是否支持导入主题包 `[未确定]` |

**如果目标只是「换颜色」**：优先看主题 APK 里 `resources.arsc` 的颜色资源（资源名未混淆），
在**同一签名体系**下改一个版本最省事；但任何改动都要过平台签名与分区写入这两关。

## 5. 与仪表侧换肤的对比

| 维度 | 车机（本任务） | 仪表（T3/T8/T9） |
|---|---|---|
| 机制 | 两套完整应用 / 一个真 RRO（systemui） | 单一 ROMA 资源包 + 运行时切图片后缀 |
| 换肤深度 | 整套 UI（图片、布局、颜色、代码） | 仅日/夜图片变体 |
| 改动成本 | 平台签名 + 系统分区 | 重打包 ROMA（已解 UPDF/ROMA 校验，见 T9） |
| 是否有现成第二套 | **有**（vendor/theme/night 就是） | 无（只有一套 ROMA） |
| 落地难度 | 中（签名是硬门槛） | 低（T9 已解决校验） |

## 6. 未确定 / 下一步

1. **日夜切换的实际调用链未定位**：`fs` 里没有 `theme_day/night` 配置，也没有
   `setApplicationEnabledSetting` 的静态痕迹（可能在 dex 里，需反编译 SGMWThemeStore
   或 SystemUI/DisplayManager 相关服务）。需实机 `pm list packages -d` 佐证。
2. **三个同名包（Music/MessageBox/UserCenter）的切换方式**未验证：换装 or 多用户/多路径。
3. **平台签名私钥是否可得**未验证——这是「自制主题」能否落地的一票否决项。
4. 资源名混淆表（`arsc` 原始名 ↔ `res/xx.png`）未导出，做主题时需要先做这步。
5. RRO `SysuiDarkTheme` 的实际启用状态（`cmd overlay list`）需实机确认。

## 7. 复现

```bash
python3 scripts/t10_scan.py > docs/analysis/logs/T10-scan.txt
```

脚本只读 zip 中央目录（CRC 比对，不解包）并用自带的 AXML 字符串池解析器读清单，
全量 26 个 APK 约 1 分钟，无需 androguard / aapt / apktool。
