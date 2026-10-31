# T21: 日夜主题切换调用链 —— 已查清

> 对象：`extracted/tice/fs/apks/` 全部 94 个 APK 的 dex + `/vendor/theme/{day,night}`
> 工具：`scripts/t21_scan_dex.py`（全量 dex 字符串扫描）、jadx（Launcher / SystemUIPlugin /
> ThemeStore / Setting）
> **状态：调用链完整，机制不是 RRO、不是 pm enable/disable、不是重装。**

## 结论

**切换机制 = 厂商自定义换肤框架 `com.qg.skin`，把主题 APK 当"资源压缩包"直接加载。**

```
DisplayManagerImpl.changeUiMode(isNight)                [SGMWSetting, DisplayManagerImpl.java:1096-1116]
  ├─ IActivityManager.updateConfiguration(uiMode = 32/16)
  ├─ Settings.Global["com_qg_skin_custom_path"] = "/vendor/theme/night" 或 "/vendor/theme/day"
  ├─ Settings.Global["SWMG_SETTINGS_UI_MODE"]   = 1 / 0
  ├─ persist.sgmw.settings.ui_mode              = "1" / "0"
  └─ syncMeterThemeMode(1 夜间 / 2 日间)         → 仪表（T1/T2）
        ↓ ContentObserver 监听 com_qg_skin_custom_path
  13 个应用内的 SkinManager
        ├─ load("/vendor/theme/night" 或 "/vendor/theme/day")
        ├─ getSkinResource(): AssetManager.newInstance() + 反射 addAssetPath(APK 路径)
        │                     + new Resources(assetManager, …)
        └─ notifySkinUpdate() → 各 View 重新取颜色/图片
```

**关键点：那 26 个主题 APK 从不被安装。** 它们只是被 `AssetManager.addAssetPath()`
挂成资源源，资源按「**条目名 + 类型 + 主题包声明的包名**」查找
（`SkinManager.java:340/359/377` 用 `getIdentifier(entryName, type, skinPackageName)`）。

## 1. 包的安装形态（步骤 1）

`/vendor/theme/day/` 与 `/night/` 下是 **26 个散装 APK**，文件名
`<应用名>_ThemeDay.apk` / `_ThemeNight.apk`：

| 证据 | 结果 |
|---|---|
| 目录内容 | 只有 `.apk` 文件，没有 `oat/`、`lib/`、`base.apk` 等安装后结构 |
| 是否为 PackageManager 扫描目录 | 否（标准扫描目录是 `/system/app|priv-app`、`/vendor/app|overlay`、`/product/…`；`/vendor/theme` 不在其中） |
| 代码如何打开 | `SkinManager.getSkinResource()`：`getPackageArchiveInfo(path, 1)` 取包名，再 `AssetManager.addAssetPath(path)` —— **只读解析，不安装** |

所以「10 对包名不同、3 对同名」这个差异**与切换机制无关**：它们从头到尾都不是已安装应用。

## 2. init / 启动脚本（步骤 2）

对 `extracted/tice/fs` 下所有 `.rc / .sh / .xml / .prop / .txt` 搜索
`theme/day`、`theme/night`、`ThemeDay`、`ThemeNight`、`theme_day`、`theme_night`：

**0 命中。** 没有安装脚本、没有绑定挂载、没有符号链接切换。

## 3. 属性监听排查（步骤 3）

`scripts/t21_scan_dex.py` 扫了 94 个 APK 的全部 `classes*.dex`，结果（节选）：

| APK | 关键命中 |
|---|---|
| SGMWLauncher / Setting / Hvac / MediaMusic / MediaVideo / MessageBox / Weather / BTPhone / UserCenter / VehicleSetting / Fota / PersonalizedMap / SystemUIPlugin | 均含 `com/qg/skin`（45–101 处）、`SkinManager`、`com_qg_skin_custom_path` |
| SGMWSetting | 另含 `theme_day=3, theme_night=3`、`sgmw.settings.ui_mode` |
| SGMWThemeStore | 有 `setApplicationEnabledSetting=4`，但反编译确认这些命中来自**打包进来的 AOSP framework 类**，业务代码里没有主题切换 |

**写方找到了**：`SGMWSetting` 的 `DisplayManagerImpl.changeUiMode()`：

```java
// DisplayManagerImpl.java:1096
public void changeUiMode(boolean z) {
    Configuration configuration = iActivityManager.getConfiguration();
    configuration.uiMode = z ? 32 : 16;          // UI_MODE_NIGHT_YES / NO
    iActivityManager.updateConfiguration(configuration);
    if (z) {
        SettingUtils.setStringToSettings(SkinConfig.CUSTOM_SKIN_PATH, SkinConfig.NIGHT_PATH);
        SettingUtils.setIntToSettings(DisplayConstants.SWMG_SETTINGS_UI_MODE, 1);
        SystemProperties.set("persist.sgmw.settings.ui_mode", "1");
        syncMeterThemeMode(1, false);
    } else {
        SettingUtils.setStringToSettings(SkinConfig.CUSTOM_SKIN_PATH, SkinConfig.DEFAULT_SKIN);
        SettingUtils.setIntToSettings(DisplayConstants.SWMG_SETTINGS_UI_MODE, 0);
        SystemProperties.set("persist.sgmw.settings.ui_mode", "0");
        syncMeterThemeMode(2, false);
    }
}
```

`SkinConfig`（`com/qg/skin/manager/config/SkinConfig.java`）：

```java
public static final String CUSTOM_SKIN_PATH = "com_qg_skin_custom_path";
public static final String DEFAULT_SKIN = "/vendor/theme/day";
public static final String NIGHT_PATH   = "/vendor/theme/night";
```

## 4. 反编译结果（步骤 4）

| APK | 证据 | 作用 |
|---|---|---|
| **SGMWLauncher** | `com/qg/skin/manager/**` 完整框架；`ArchApp.java:26` `init(this, "SGMWLauncher_ThemeNight.apk", "SGMWLauncher_ThemeDay.apk")`；`ArchApp.java:27` 启动时 `load()` | 宿主应用，注册监听并按当前设置加载 |
| **SGMWSystemUIPlugin** | `SampleOverlayPlugin.java:90` init；`Clock.java:361` 等 4 处**直接**加载 `SkinConfig.NIGHT_PATH + "/SGMWSystemUIPlugin_ThemeNight.apk"` | 同样接入框架，另有几处硬编码夜间资源 |
| **SGMWSetting** | `BaseApp.java:35` init；`DisplayManagerImpl` 是**唯一写方** | 车端设置服务，日夜切换的发起者 |
| **SGMWThemeStore** | 业务代码无切换逻辑；只做主题商店/壁纸 UI | **与日夜切换无关**（T10 的推测需修正） |
| 其余 10 个 | 均内嵌 `com.qg.skin` 且有 `init(...)` | 各自作为宿主 |

`SkinManager` 的加载实现（`SkinManager.java:199-220`）：

```java
String str3 = str + "/" + str2;                  // /vendor/theme/day/SGMWLauncher_ThemeDay.apk
PackageInfo packageArchiveInfo = pm.getPackageArchiveInfo(str3, 1);
AssetManager assetManager = (AssetManager) AssetManager.class.newInstance();
assetManager.getClass().getMethod("addAssetPath", String.class).invoke(assetManager, str3);
return new SkinResources(new Resources(assetManager, metrics, config), packageArchiveInfo.packageName, str);
```

资源查找（`SkinManager.java:340/359/377`）：

```java
resources.getIdentifier(resources2.getResourceEntryName(id), "color"/"drawable", skinPackageName)
```

→ **按条目名 + 类型 + 主题包自己的包名**定位，找不到就回退默认资源。
所以主题 APK 的资源 ID 不必与宿主一致，但**资源条目名必须一致**。

## 5. 三对同名包怎么处理

`Music / MessageBox / UserCenter` 两版包名相同（`com.sgmw.lingos.music` 等），
版本串也都还是 `1.0`。

**但不是"覆盖安装"**——它们从不安装，包名相同不产生冲突。之前 T10 里
"必然涉及卸载重装"的推断被推翻。同名只是同一套源码的两个构建变体。

## 6. 对「自制主题」的结论

### 能做什么（且比预想简单）

| 问题 | 答案 |
|---|---|
| 需要平台签名吗？ | **不需要。** 加载路径是 `addAssetPath`，不做签名校验；也不经过 PackageManager 安装。 |
| 需要什么权限？ | 只需要能**写 `/vendor/theme/{day,night}/`**（系统分区，root/remount） |
| 要改什么？ | 直接替换/修改对应应用的 `*_ThemeDay.apk` / `*_ThemeNight.apk` 里的资源（图片、颜色、尺寸） |
| 文件名能改吗？ | **不能**。每个应用在 `init()` 里硬编码了文件名（如 `SGMWLauncher_ThemeDay.apk`），改名会加载失败并回退默认 |
| 资源 ID 要对上吗？ | ID 不用对上；**资源条目名 + 类型**要对上（`getIdentifier(entryName, type, pkg)`） |
| 包名能改吗？ | 能（`skinPackageName` 从 APK 清单读），但没必要——保持原包名最稳 |

**最稳的做法**：拿现成的 `X_ThemeDay.apk`，只改里面的资源（不改资源名、不改包名、不改文件名），
放回 `/vendor/theme/day/`。这样无需签名、无需改代码、无需改系统服务。

### 不能做什么

| 想法 | 卡点 |
|---|---|
| 新增第三套主题（不受日夜控制） | 每个应用的 `init()` 只接受 night/day 两个文件名，且 `DisplayManagerImpl` 只写两个值；要加第三套得改 13 个应用 + 设置服务（平台签名） |
| 让主题在运行时被系统安装/卸载 | 框架不安装，只加载；`pm` 里看不到这些包 |
| 通过主题包改代码逻辑 | 框架只用它的**资源**；`classes.dex` 从不执行 |

### 对我们现有工作的影响

- 车机侧换肤**不需要碰 ROMA/UPDF**，也不需要平台签名——但要动 `/vendor` 分区。
- 与仪表侧（ROMA）是两条完全独立的路径，互不影响。
- `SGMWThemeStore` 不是切换器，之后不必再查它。

## 未确定

1. `SkinManager` 的资源回退与 `notifySkinUpdate()` 的完整实现未逐行读完（当前结论只依赖
   加载与查找两段，已足够回答切换机制）。
2. `DisplayManagerImpl.changeUiMode` 的上游触发（ACC/灯光/CAN 信号）沿用 T2 结论，
   本次未重新验证。
3. 主题 APK 里的 `classes.dex` 在运行时是否被任何组件加载，未验证（框架只用资源）。
4. 实车未验证。
