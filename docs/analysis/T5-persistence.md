# T5: INSTRUMENT_THEME 的持久化与可逆性

> 执行者：Codewhale（基于 T1/T2/T3 已有证据汇总）
> 证据来源：`T2-writers.md`（APK 反编译）、`T3-instrument-side.md`（固件反汇编）

## 结论

**可逆。不改 MCU，不改 NVRAM，下次 ACC 循环即恢复。**

## 状态宿主的完整清单

主题状态存在**两个 Android 侧位置**，都在 `DisplayManagerImpl.changeUiMode()` 里同步写入：

| 位置 | 键 | 值 | 写入点 |
|---|---|---|---|
| Settings.Global | `SWMG_SETTINGS_UI_MODE` | `0=日间 / 1=夜间` | `DisplayManagerImpl.java:1105 / 1110` |
| system property | `persist.sgmw.settings.ui_mode` | `"0"` / `"1"` | `DisplayManagerImpl.java:1106 / 1111` |

另有用户可选的模式本身：

| 位置 | 键 | 值 |
|---|---|---|
| Settings.Global | `SETTINGS_UI_THEME_MODE` | `0=自动 / 1=日间 / 2=夜间` |

## 为什么可逆

VHAL 收到 `set(INSTRUMENT_THEME)` 时**不保存任何东西**（T1 反汇编确认：分支内不写 `this`
的任何字段，只读 `hal.setroperty.0x53f_buff` 拼整帧后 RPC 发走）。

下发时机有两个触发点，都从 Settings 重新读值：

```
onChangeEvent(VHAL 561008706, ACC 状态)  且新旧值不同 → syncThemeMode()
时区设置变更                                          → syncThemeMode()
                                                          ↓
                                                    getThemeMode()
                                                    = Settings.Global["SETTINGS_UI_THEME_MODE"]
                                                          ↓
                                                    changeUiMode(isNight)
                                                          ↓
                                                    syncMeterThemeMode(1 或 2)
```

**因此：直接改 VHAL `INSTRUMENT_THEME` 的值只是临时覆盖。**
下一次 ACC 状态变化（熄火再上电，或开门唤醒）就会按 Settings 里的值重写一遍。

## 所以「改了能不能恢复」分两种情况

| 场景 | 结果 |
|---|---|
| 改 VHAL 属性值后，不做其他操作 | 仪表按新值显示，直到下次 ACC 变化 |
| 熄火再上电（ACC 循环） | **自动恢复**为 Settings 记录的日夜状态 |
| 想永久改变 | 必须改 `Settings.Global["SETTINGS_UI_THEME_MODE"]`（或走 UI 设置页） |
| 想临时验证 | 直接改 VHAL 属性，验证完 ACC 循环即可复原 |

**结论：这是本次分析里风险最低的一个可写属性。没有 NVRAM 写入，没有 MCU 持久化，
恢复手段明确（ACC 循环）。**

## 与其它可写属性的对比

同样是可写 VHAL 属性，风险等级差别很大：

| 属性 | 是否持久化 | 风险 |
|---|---|---|
| `INSTRUMENT_THEME` | **否**（ACC 循环恢复） | 低 |
| `INSTRUMENT_SCREEN_BACKLIGHT` | 否，但 UI 层也写 Settings | 低 |
| `SUBTOTAL_MILEAGE_CLEAR` | 疑似写 MCU EEPROM | **高，不可逆** |
| HVAC / ADAS 类 | 取决于 MCU 实现，多数下发即生效不保存 | 中，会影响车辆行为 |

> 上表后两行基于 VHAL 字符串与常识推断，**未做专项验证**，标为 `[推测]`。
> 任何写操作前都应独立确认。

## 未确定

1. `Settings.Global` 的值在恢复出厂设置后是否重置 —— 未验证。
2. MCU 是否缓存 0x53F 的当前值（T1 只确认 Android 侧不持久化）。
   即使 MCU 缓存，ACC 循环也会被 Android 重新下发覆盖，所以不影响"可逆"结论。
