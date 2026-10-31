# T2: INSTRUMENT_THEME 的写入方与合法值域

> 执行方式：Codewhale 用 jadx 反编译 `SGMWSetting.apk`（78MB）与 `SGMWEngMode.apk`（19MB）
> 定位，Claude 未参与本任务的反编译（为节省其上下文）。
> 反编译产物在 `/tmp/jadx_set`、`/tmp/jadx_eng`（临时，未入库）。

## 结论（先看这里）

1. **合法值只有 1 和 2**：`1 = 夜间/暗色主题`，`2 = 日间/亮色主题`。代码中不存在 0、3 的用法。
2. **写入方是 PATEO 的 `settingservice`**（`com.pateo.sgmw.settingservice`），不是用户可见的设置页；
   它由 **ACC 状态变化** 和 **时区变化** 触发。
3. **改这个属性是可逆的**：值不落在 MCU，而是每次 ACC 状态变化时从
   `Settings.Global` 重新读取并下发，覆盖任何外部改动。
4. 链路已完整闭合到 T1 的反汇编结论（同一报文 0x53F、同一位域 bit15/3bit）。

## 完整链路（已验证）

```
ACC 状态变化 (VHAL 561008706)  ─┐
时区变化                        ─┴→ DisplayManagerImpl.syncThemeMode()
                                        ↓
                                   getThemeMode()
                                   = Settings.Global["SETTINGS_UI_THEME_MODE"]  (默认 0)
                                        ↓
                                   setThemeMode(mode)
                                     mode 0 → changeUiMode(!SunriseSunset.isDay())   自动
                                     mode 1 → changeUiMode(false)                    日间
                                     mode 2 → changeUiMode(true)                     夜间
                                        ↓
                                   changeUiMode(isNight)
                                     isNight=true :
                                        Settings.Global["SWMG_SETTINGS_UI_MODE"] = 1
                                        persist.sgmw.settings.ui_mode = "1"
                                        syncMeterThemeMode(1)      ← 仪表主题 = 1
                                     isNight=false:
                                        Settings.Global["SWMG_SETTINGS_UI_MODE"] = 0
                                        persist.sgmw.settings.ui_mode = "0"
                                        syncMeterThemeMode(2)      ← 仪表主题 = 2
                                        ↓
                                   CarServiceManager.setMeterTheme(i)
                                   = sendCarPropertyMessage(VehiclePropertyIds.INSTRUMENT_THEME, i)
                                        ↓
                                   CarPropertyCombineManager:
                                     INSTRUMENT_THEME → 报文 1343 (0x53F)
                                     CanUtil.setValueFromTail(buf, 15, 3, value)
                                        ↓
                                   VHAL (见 T1): 打包 10 字节 → RpcLib_Notify2(0xfff) → PATEO RPC
                                        ↓
                                   CAN 0x53F  →  整车主控  →  仪表
```

## 合法值域

| 值 | 含义 | 证据 |
|---|---|---|
| **1** | 夜间 / 暗色 | `DisplayManagerImpl.java:1107` `syncMeterThemeMode(1, false)` 在 `isNight=true` 分支 |
| **2** | 日间 / 亮色 | `DisplayManagerImpl.java:1112` `syncMeterThemeMode(2, false)` 在 `isNight=false` 分支 |
| 0 | **未被使用** | 全仓库无 `syncMeterThemeMode(0)`。3 bit 位宽允许 0，但代码不下发 |
| 3–7 | **未被使用** | 同上；写入会被 `CanUtil` 掩码保留（`value & 7`），不会报错，但含义未知 |

**注意反向关系**：UI 模式 `1=日间 / 2=夜间`，而仪表主题 `1=夜间 / 2=日间`。
两套编号方向相反，容易搞错。

## 持久化与可逆性（关键）

**不在 MCU 持久化。** 主题状态有两个宿主，都在 Android 侧：

- `Settings.Global["SWMG_SETTINGS_UI_MODE"]`（0=日间 / 1=夜间）
- system property `persist.sgmw.settings.ui_mode`（"0" / "1"）

下发时机（`CarServiceManager.java:836`、`DisplayManagerImpl.java:992`）：

- `onChangeEvent` 收到 ACC 状态属性 `561008706` 变化，且新旧值不同时 → `syncThemeMode()`
- 时区设置变更后 → `syncThemeMode()`

**推论**：直接改 VHAL `INSTRUMENT_THEME` 只是临时凑效——
下一次 ACC 变化（熄火/上电）或改时区，系统会从 `Settings.Global` 重新读值并覆盖。
**因此改这个属性是可逆的，重启或开关 ACC 即可恢复。**

这一点也解释了为什么 T1 里看到 `hal.setroperty.0x53f_buff` 读-改-写：
0x53F 是整帧状态报文，theme 只是其中 3 bit，其余字节要保持。

## 证据位置

| 结论 | 文件 : 行 |
|---|---|
| `setMeterTheme(i)` → `sendCarPropertyMessage(INSTRUMENT_THEME, i)` | `SGMWSetting/sources/com/pateo/sgmw/settingservice/impl/CarServiceManager.java:712` |
| handler 1023 → `setMeterTheme(arg1)` | `.../DisplayManagerImpl.java:282` |
| `MSG_SYNC_METER_THEME_MODE = 1023` | `.../DisplayManagerImpl.java:57` |
| `syncMeterThemeMode(i, z)` 发 1023 | `.../DisplayManagerImpl.java:593` |
| 夜间 → `syncMeterThemeMode(1)` / 日间 → `(2)` | `.../DisplayManagerImpl.java:1107 / 1112` |
| `changeUiMode` 里同时写 Settings 与 system property | `.../DisplayManagerImpl.java:1104-1111` |
| UI 主题 0/1/2 三态 | `.../DisplayManagerImpl.java:303-307` |
| `getThemeMode()` 读 Settings | `.../DisplayManagerImpl.java:402` |
| ACC 变化触发 `syncThemeMode()` | `CarServiceManager.java:836` |
| 常数 ID | `.../DisplayManagerImpl.java:57`、`CarServiceManager.java:712` |
| CAN 报文 1343 与 bit15/3bit | `SGMWEngMode/sources/android/car/hardware/property/CarPropertyCombineManager.java:114,360` |
| `CanUtil.setValueFromTail` 掩码表 | `.../CanUtil.java:40-60` |
| 工程模式暴露 `setMeterTheme` | `SGMWEngMode/sources/com/sgmw/lingos/engmode/util/CarServiceManager.java:320` |

## 与 T1 的交叉验证

| 项 | T1（VHAL 反汇编） | T2（APK 反编译） | 一致 |
|---|---|---|---|
| 报文 ID | 0x53F | 1343 = 0x53F | ✅ |
| 位偏移 | bit 15 | `setValueFromTail(buf, 15, 3, v)` | ✅ |
| 位宽 | 3 bit | 3 | ✅ |
| 截断方式 | `value & 0x7` | `value & iArr2[len-1]`，`iArr2[2]=7` | ✅ |
| 报文体长 | 10 字节 | 0x53F 单帧 | ✅ |

两条独立路径得出同一组数字，可信度高。

## 仍然未知

1. **值 0 与 3–7 在仪表侧的行为**：VHAL 不校验，会原样发出去，仪表怎么反应未知（需 T3）。
2. **`INSTRUMENT_SCREEN_TYPE`**：APK 常量表里有，但 VHAL 二进制不处理（T1 已确认），
   疑似只存在于框架层、未接通。
3. **是否有其他 APK 也写这个属性**：本次只反编译了 `SGMWSetting` 与 `SGMWEngMode`。
   另有 6 个 APK 含该常量（`SGMWIQY`/`SGMWPersonalizedMap`/`CarService`/`SGMWVehicleSetting`/
   `SGMWAuto`/`SGMWLyraView`），未逐个验证是否真调用 `set`。
4. **`changeUiMode` 与 `changeUiModeSilence` 的关系**：`DisplayManagerImpl:1096` 的方法名是
   `changeUiMode` 但日志打印 `"changeUiModeSilence , isNight="`，形似改名的遗留，未深究。

## 对"要不要实测"的直接影响

改动**可逆**（重启/ACC 循环即恢复），**值域明确**（1 或 2），**不会越界崩溃**（掩码截断）。
风险比预期低得多。但收益也降低了：
实测只能验证"车机 → 仪表"这一段是否真的生效，**无法借此绕开固件重打包**——
因为 1/2 只是日夜配色，不是换整套主题包。

真正的主题换肤仍取决于仪表是否支持加载多套 ROMA 资源（→ T3）。
