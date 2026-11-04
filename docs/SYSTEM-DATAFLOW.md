# 系统数据流与因果链

> 本文把按任务编号（T1–T17）散落的知识，按**系统结构**重新串起来。
> 每个环节都标注证据强度：**[已验证] / [推测] / [未解]**，并指向出处。
> 与文档的关系见 §4。

---

## 1. 链 1：仪表升级包的完整生命周期

```
① 生产 instrument.zip（厂商打包器）
   └─ [未解] 打包器本身不在镜像里；能确定的是产物结构（见 ②）
② update/ 目录四件套
   ├─ instrument.zip  （内含 update.bin + mcuapp.bin）
   ├─ md5.txt         （32 位大写、无文件名、无换行，只覆盖 instrument.zip）
   ├─ instrument_versions.txt （"SW:x.y.z"，无换行）
   └─ update_config.txt       （CRLF + 制表符）
   └─ [已验证] docs/OTA-FLOW.md §1；三份原包实测（其中 3.0.14 那份 zip md5 与
      md5.txt 不符，说明厂商出包流程本身就出过校验错误）
③ 传到车上（U 盘手动，T25 已核实）
   ├─ U 盘根目录/update/ 下放 update_config.txt + instrument.zip
   ├─ UsbReceiver 枚举 StorageManager 挂载点作为 usbPath（UsbReceiver.java:106）
   └─ UI「仪表升级」按钮 → parseManifest(usbPath+"/update/", "ICsystem")
      （ChooseUpdateWayPage.java:118）
④ 入口校验（SGMWFota）
   ├─ checkPartNumber()      [已验证 T16] partNumber[0]=="*" 或命中 persist.PartNum
   ├─ targetVersion 比对      [部分验证] 部分页面用 equals 判同；"必须更大"未逐行还原
   └─ 任一失败 → 弹错误框、整包不进入升级
⑤ 解析 update_config.txt
   └─ [已验证 T15] fastjson 1.2.61；未解析 → IgnoreNotMatch 静默忽略
⑥ 分发到仪表：**TCP 点对点以太网**（T24 已解）
   ├─ SocketClient: bind 192.168.2.99:10003 → connect 192.168.2.100:10003
   ├─ 帧: FF 5A FF A5 | cmd | sub | len | payload | FF A5 FF 5A   [已验证 T24]
   └─ 命令 112/113(1..4)/115/116；1 MB 分块；MD5 校验；断点续传
⑦ 仪表侧接收并烧写 update.bin / mcuapp.bin
   ├─ 仪表端行为未观测（写入方式/是否允降级）                       [未解]
   ├─ SoC→显示模组 MCU 另有 UART 通道: 55 | 81 D6 | len | cmd | payload | CRC16/MODBUS  [T23]
   └─ mcuapp 自带 front/back 结构，SoC 读 0x200 头校验 CRC-32        [已验证 T22]
⑧ 包完整性校验
   └─ [已验证 T9/T12] UPDF +0x0C / BANI +0x24 / ROMA +0x0C = CRC-32/MPEG-2
      修复顺序 BANI → ROMA → UPDF
⑨ 运行
   └─ [已验证 T3/T11/T13] AWTK 从 ROMA 加载 assets/default/；UI .bin 即控件树
```

**断点集中在 ⑥–⑦**：包在车机侧被解析、校验，但"怎么送到仪表"没有静态证据。
这是 U-16，也是唯一挡住"自制包能否真的刷进去"的环节。

---

## 2. 链 2：日/夜切换

```
ACC/灯光状态变化
   ↓ [已验证 T2]
DisplayManagerImpl.syncThemeMode()
   ├─ 写 Settings.Global["SETTINGS_UI_THEME_MODE"]  （持久化）
   └─ changeUiMode(isNight)
        ↓
┌───────────────────────────────┬────────────────────────────────────┐
│ 车机（Android）                │ 仪表（FreeRTOS + AWTK）             │
│                               │                                    │
│ /vendor/theme/{day,night}     │ VHAL INSTRUMENT_THEME(0x21405139)   │
│   13+13 个主题 APK            │   ← CAN 0x53F, bit15 起 3 bit       │
│   [已验证：不是 RRO，T10]      │   [已验证 T1/T2]                    │
│   切换 = com.qg.skin 框架     │        ↓                           │
│   addAssetPath 加载，不安装    │ byte[struct+0x68] & 0x3f == 1 ?     │
│                               │   资源名后缀 "1" : "2"              │
│                               │   [已验证 T3，3 个独立函数重复验证]   │
└───────────────────────────────┴────────────────────────────────────┘
```

**车机侧切换已查清（T21）**：`DisplayManagerImpl.changeUiMode()` 写
`Settings.Global["com_qg_skin_custom_path"]`（`/vendor/theme/day` 或 `/night`），
13 个应用内的 `SkinManager` 通过 ContentObserver 收到后，用
`AssetManager.addAssetPath()` 把对应 APK 当**资源包**加载 —— **不安装、不校验签名**。
详见 `analysis/T21-theme-switch.md`。

**两个必须记住的坑**：

1. **映射方向相反**：UI 模式 `1=日间 / 2=夜间`，仪表主题 `1=夜间 / 2=日间`。
2. **仪表侧只有一个 bit 的语义**：`==1` 取变体 1，其余任何值都取变体 2；
   不存在第三套皮肤。`docs/analysis/T3-instrument-side.md` §4。

> **T26 旁注（2026-11-02 动态数据）**：车机 VHAL 的 314 回调通道上解出 25 个 CAN ID
> 和 7 个信号（车速、仪表显示车速、里程、12V、动力电池电压/电流/功率），
> 但在 23,639 + 6,156 帧里**没有 0x53F**。因此 T26 只能作旁证，
> **不能验证本条链路的 CAN 段**，也不解决 U-19。见
> [T26](analysis/T26-can-314-dynamic-signals.md)。

车机侧"切到另一套应用"的具体机制（`pm enable/disable`？换装？）尚未验证——
这是 T10 留下的唯一悬空点，`docs/analysis/T10-rro-theme.md` §6。

---

## 3. 链 3：二次开发改动 → 生效

```
① 改内容
   ├─ 换 PNG                       [已验证 T14]
   ├─ 改 UI 控件位置/属性           [已验证 T13：往返 10/10 byte-identical]
   └─ 等长替换 BANI 帧              [已验证 T12，需手工定位]

② roma_repack 重建 ROMA
   ├─ 保持原条目顺序
   ├─ 每个文件起点 = prev + align64(size)      ← 64，不是 32（T14 更正）
   ├─ 间隙与块尾填 0xFF
   └─ [已验证 T14] 原样重建 3/3 byte-identical

③ 重组 update.bin
   ├─ 更新 UPDF 条目表里 ROMA 的 size
   ├─ 更新 UPDF 头 +0x08 total_size
   └─ [已验证 T14] 场景 B（变长替换）size/offset 全部同步

④ 修三处 CRC（BANI → ROMA → UPDF）
   └─ [已验证 T9/T12] scripts/updf_checksum.py --fix --all

⑤ 出包
   ├─ instrument.zip（mcuapp.bin + update.bin）
   ├─ md5.txt（覆盖 zip）
   ├─ instrument_versions.txt
   └─ update_config.txt（ecuName=ICsystem, timeNeeded, errorContinue,
                         partNumber=["*","0000"]）    [已验证 T15/T16]
   └─ 一条命令：scripts/build_instrument.py

⑥ 刷写
   └─ [未验证] 无实车；⑥ 之后的行为全部未知
```

**结论**：①–⑤ 全部有工具、有实测；唯一的空白是 ⑥（以及链 1 的 ⑥–⑦）。

---

## 4. 系统全景图

```
                          ┌──────────────────────── CAN 总线 ────────────────────────┐
                          │  (0x53F 主题/灯光等整车信号；DBC 未获得)                    │
                          └───────────────┬──────────────────────────┬────────────────┘
                                          │                          │
                     ┌────────────────────▼───────┐      ┌───────────▼──────────────┐
                     │ 整车 MCU（S32K 类）          │      │ 车身/动力其它 ECU        │
                     │ CAN NM / 电源 / 唤醒         │      │ （本研究未涉及）          │
                     │ [已验证职责/推测型号]         │      └──────────────────────────┘
                     └─────────────────────────────┘
                                          │
┌─────────────────────────────────────────▼───────────────────────────────────────────┐
│ 车机 SoC：MT8666P（MT6771）+ Android 9 + A/B                                          │
│                                                                                      │
│  SGMWLauncher / Setting / Hvac / 媒体 / 语音 …（com.sgmw.lingos.*）  [已验证]           │
│      ↕  /vendor/theme/{day,night}：13+13 个**完整应用**，非 RRO（T10）                  │
│  CarService / VHAL                                                                   │
│      ↕ cis_can_mpu / libxrpc                                                          │
│  SGMWFota（APK）                                                                     │
│      ├─ 读 USB 包、解析 update_config.txt（fastjson 1.2.61）        [已验证 T15]        │
│      └─ MeterHandler ──TCP 192.168.2.99:10003 → 192.168.2.100:10003──→ 仪表 [T24]   │
└──────────────────────────────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────────────────────────────┐
│ 仪表 SoC：AMT630HV100 + FreeRTOS + AWTK 1.7–1.8 [已验证 T3/T11]                         │
│   update.bin（UPDF v3）                                                               │
│     ├─ 0x00000  UPDF 头（+0x0C CRC）                                                   │
│     ├─ 0x40000  主固件块（明文 ARM，入口 0x245D0C）                                      │
│     ├─ 0x3C0000 BANI（90 帧 JPEG，+0x24 CRC）                                          │
│     └─ 0x4C0000 ROMA（846 个资源，+0x0C CRC，64 字节对齐）                                │
│   显示模组 MCU：mcuapp.bin（Cortex-M，代码区编码未解 U-06）                               │
│      └─ 负责 GDC 时序 / IO 锁定 / 唤醒；SoC 经 UART 转发升级包 [已验证 SoC 侧]            │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

> **地址换算（T19 更正）**：主固件块加载基址 **0x20000000**，即
> `vaddr = 0x20000000 + 块内偏移`，文件偏移 = 块内偏移 + 0x40000。
> 复位入口 **0x20245D0C**（块内 `0x245D0C`）来自块首 `ldr pc,[pc,#0x30]`
> 指向的字面量池（`+0x38`）；该处是 ARM 典型启动序列。
> 早期写的“入口 0x20258400”是错的（那处是 `.rodata` 字符串），已更正，见 `UNKNOWNS.md` U-10。

证据图例：`[已验证]` 有命令输出/文件内容直接支撑；`[推测]` 间接证据；
`[未解]` 见 `UNKNOWNS.md` 对应编号。

---

## 5. 与既有文档的索引关系

| 我关心 | 先看 | 再深入 |
|---|---|---|
| 系统怎么分层 | 本文 §4、`ARCHITECTURE.md` | `PARTITIONS.md` |
| 升级包怎么构成 | 本文链 1、`OTA-FLOW.md` | `analysis/T15`、`T16` |
| 日/夜怎么切 | 本文链 2、`ARCHITECTURE.md` §6–7 | `analysis/T1/T2/T3/T6/T10` |
| 怎么改 UI/资源 | `WORKFLOW.md` | `analysis/T9/T12/T13/T14` |
| 哪些还没解 | `GAPS.md`、`UNKNOWNS.md` | `AUDIT.md` |

### T-xx 与 P-xx 的对应

| 阶段（PROGRESS） | 任务（analysis/） | 主题 |
|---|---|---|
| P1 | T1 | UPDF/ROMA 格式、VHAL 主题 set 路径 |
| P2 | T2–T3 | 主题写入方、仪表侧处理 |
| P3 | T4–T6 | 枚举、持久化、结论 |
| P4–P5 | — | 车机侧 manifest/分区/抽取 |
| P6 | — | ADB 只读采集 |
| P7–P12 | T7–T10 | mcuapp 解密/解压判定、校验算法、车机主题 |
| P13–P15 | T11–T13 | AWTK 版本、CI 脚手架、bin 往返 |
| P16–P17 | T14–T17 | 重打包、配置字段、操作手册 |
| P18 | T18 | 一致性审计、知识串联、缺口分析（本文） |
