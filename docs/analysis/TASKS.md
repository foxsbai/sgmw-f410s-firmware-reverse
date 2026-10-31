# 静态分析任务序列：INSTRUMENT_THEME 语义

> 目标：在不碰车的前提下，判断 `INSTRUMENT_THEME`（VHAL `0x21405139`）
> 的写入链路、合法值域、是否持久化，从而评估「改它来换仪表主题」是否可行。
>
> **执行纪律**：T1–T6 逐个派发，一次只做一个。每个任务结束必须
> ①写产出文件 ②commit ③停止等下一指令。不要顺手做下一个任务。
> 输出文件一律写 `docs/analysis/`，不要贴大段反编译产物进对话。

## 已确认的事实（不用重复验证）

从实车 `dumpsys car_service`（`collected/20261031-2142/D-vehicle/D02-car-service.txt:703`）：

```
Property:0x21405139, name:INSTRUMENT_THEME, access:0x3, changeMode:0x1
config:0x[], i min:0, i max:0, mAreaType=0, mType=class java.lang.Integer
```

- ID 解码：INT32、全局（areaType=0）、厂商区（vendor bit 置位）、可读写
- `CarPropertyConfig{mPropertyId=557863225, mAccess=3, mAreaType=0,
  mChangeMode=1, mConfigArray=[], mSupportedAreas={0=CarAreaConfig{mMinValue=0, mMaxValue=0}},
  mType=class java.lang.Integer}`
- **dump 不含任何属性当前值**（已逐字段核验，`value=` 全是 min/max）
- 写权限：`android.car.permission.CAR_INSTRUMENT_CLUSTER_CONTROL`，
  保护级别 `signature|privileged`

VHAL 二进制里已确认的双向日志字符串：
```
come in prop is INSTRUMENT_THEME.value is %d      ← CarService/HAL 下发方向
INSTRUMENT_THEME recv value is %d                  ← 从 MCU 回传方向
```

同族属性：`INSTRUMENT_SCREEN_BACKLIGHT(0x21405035, access 0x3)`、
`INSTRUMENT_SCREEN_BACKLIGHT_SYNC(0x2140e307, access 0x2)`、
`INSTRUMENT_SCREEN_TYPE`（在 APK 常量表出现，未在 VHAL dump 中确认）。

已确认：`SGMWVehicleSetting.apk` 里 `INSTRUMENT_THEME` 只是 CarService SDK
常量表的一项，**没有对应 UI 选项**，中文资源里也没有"仪表主题"字样。

## 素材

| 用途 | 路径 |
|---|---|
| VHAL 实现 (ELF, 1.2MB) | `extracted/tice/fs/bin/android.hardware.automotive.vehicle@2.0-service` |
| 94 个 APK | `extracted/tice/fs/apks/` |
| 仪表固件 | `extracted/instrument/v1_09/update.bin`（主固件块 @0x40000） |
| 车机侧属性全表 | `collected/20261031-2142/D-vehicle/D02-car-service.txt` |

## 工具

- `capstone 5.0.7`（python）—— ARM/ARM64/Thumb 反汇编
- `jadx-run`（`~/.local/bin/jadx-run`，已配好 JAVA_HOME 指向 mise 的 JDK 21）—— APK 反编译
- `strings` / `xxd` / `python3`

> **jadx 使用注意**：244MB 的 `SGMWVehicleSetting.apk` 全量反编译会产生
> 数 GB 输出并跑很久。优先用 `strings` 定位符号，再对单个 APK
> 用 `--single-class` 或 `--classes` 限定范围，或用 `unzip` 取出 dex 后
> 只 grep 常量池。

## 任务

### T1 — VHAL 二进制：定位 INSTRUMENT_THEME 的 set 路径

**只做这一件事。** 产出 `docs/analysis/T1-vhal-set-path.md`。

1. 确认 ELF 架构（`file`、`readelf -h`），判断是否需要 capstone 的 ARM/ARM64
2. 定位字符串 `come in prop is INSTRUMENT_THEME.value is %d` 的文件偏移
3. 用 `.rodata` 段地址换算虚拟地址，在 `.text` 里搜索对该地址的
   字面量引用（ARM 的 `ADR`/`LDR literal`/`MOVW+MOVT`，ARM64 的 `ADRP+ADD`）
4. 回溯到所在函数起始，反汇编该函数
5. 回答：
   - 这个函数是不是 `set()`/`onPropertySet()` 的分发入口？
   - `INSTRUMENT_THEME` 分支里做了什么：直接转 CAN？存变量？调别的函数？
   - **有没有值域检查**（cmp / 查表）？如果有，把界限值记下来
   - 有没有对应 CAN 报文 ID / 信号名的常量
6. 同一函数里顺带看 `INSTRUMENT_SCREEN_TYPE`、`SCREEN_BACKLIGHT` 是否同族处理

**不要**在这个任务里反编译 APK。

### T2 — 找写入方（哪个 APK 写这个属性）

**只做这一件事。** 产出 `docs/analysis/T2-writers.md`。

1. 先按名字缩小范围：`SGMWVehicleSetting`、`SGMWSetting`、`SGMWIQY`、
   `SGMWPersonalizedMap`、`CarStateService`、`CarPolicyService`、`CarService`、
   `SGMWFota`
2. 对每个候选，用 `strings classes*.dex` 判断是否同时出现
   `INSTRUMENT_THEME` 与 `setProperty`/`CarPropertyManager`
3. 对命中的 APK，用 `jadx-run` **只反编译相关类**（`--single-class` 或
   `--classes`），找方法体里是否真调 `set()`
4. 回答：
   - 谁在写？（可能是系统服务，也可能是某个设置页）
   - 写入时传入的**字面量值**是什么（如果有硬编码，那就是合法枚举）
   - 有没有映射表（如 `is Sport -> 3`）

### T3 — 仪表固件侧接收代码

**只做这一件事。** 产出 `docs/analysis/T3-instrument-side.md`。

素材：`update.bin` 主固件块（0x40000 起，3.5MB ARM）。

1. 在块内搜 `INSTRUMENT_THEME`、`THEME`、`theme` 相关字符串
2. 若找到，回溯引用，看仪表侧如何处理这个值
3. 回答：仪表是查表选资源包？还是切换某个 AWTK 样式？
   —— 这决定「换主题」是换 ROMA 资源还是只改运行时样式

### T4 — 合法值域

**只做这一件事。** 产出 `docs/analysis/T4-enum.md`。

汇总 T1/T2/T3 得出的所有值域线索：
- 硬编码字面量
- 查表
- 值域比较指令
- 资源名里的主题标识（如 `assets/default/raw/styles/` 下是否有多套主题目录）

给出「候选合法值清单」和每个值的证据强度（已证实 / 推测）。

### T5 — 持久化判断

**只做这一件事。** 产出 `docs/analysis/T5-persistence.md`。

判断改了之后重启是否恢复：
1. VHAL 里该属性是否写入 NVRAM / 参数分区（找 NVRAM、`nvram`、
   `persist.`、参数读写函数）
2. 是否由 MCU 侧保存（CAN 下发后 MCU 存 EEPROM）
3. 车机侧是否记在 `Settings.Global` / `Settings.Secure` / 某个 xml
4. 结论：可逆 / 不可逆 / 不确定，并说明依据

### T6 — 汇总与建议

**只做这一件事。** 产出 `docs/analysis/T6-conclusion.md`。

- 更新 `docs/UNKNOWNS.md`（新增或更新对应条目）
- 更新 `docs/ARCHITECTURE.md` 的仪表章节
- 给出「是否值得实测」的判断与前提条件
- 明确写出仍然未知的部分

## 上下文保护

- 每个任务产出一个文件就 commit，不要在一个任务里攒多个文件
- 反编译/反汇编的原始输出写进 `docs/analysis/logs/`（gitignore 或体积控制）
- 对话里只说结论，不贴大段 hexdump / 反汇编
- 若某任务预计输出会很大，先 grep 收敛再深入
