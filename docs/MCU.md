# mcuapp.bin 分析（仪表盘 MCU 固件）

> 对象：`extracted/instrument/{v1_06,v1_09}/mcuapp.bin`
> 工具：`strings`、自写向量表解析、capstone 5.0.7（ARM/Thumb 反汇编尝试）
> 原始输出：`logs/P1-mcu*.log`

## 1. 身份信息（决定性证据）

两家包的 mcuapp 里都有一段明文身份串：

| 版本 | 身份串 | 机型串 |
|---|---|---|
| v1_06（来自 `仪表盘/`） | `410S00600HA0140002F410S--SBH--26154258` | `F410S 8.8 INCH EV` / `F410S 8.8 INCH PHEV` |
| v1_09（来自 `仪表盘V1.09/`） | `Z410S00600HA0240003F411S--SBH--27139674` | `F411S 8.8 INCH EV` / `F411S 8.8 INCH PHEV` |

这与 UPDF 头里的 `hw_string` 完全对应：

| 版本 | UPDF `hw_string` | 机型 |
|---|---|---|
| v1_06 / v3_0_14 | `HV10410S` | F410S |
| v1_09 | `HV10411S` | F411S |

**结论：两份负载不是同一硬件的"新旧版本"，而是 F410S 与 F411S 两个硬件变体。**
一个是 8.8 寸 EV/PHEV 仪表，另一个是 8.8 寸 EV/PHEV 仪表的新板型。
版本号混乱（见 `docs/OTA-FLOW.md`）的根源在这里：两套包本来就服务于不同硬件。

## 2. 文件级事实

> **T22 补充**：`mcuapp.bin` 不是扁平镜像，而是自带 front/back 的容器：
> `0x000–0x200` front（向量表）、`0x200–0x210` 头部
> `{backfilesize, backfilecrc, frontsize=0x208, frontcrc}`、`0x210–EOF` back。
> 校验是 **zlib 同款 CRC-32**（不是 T9 的 MPEG-2），两版本 front/back 全部 PASS。
> 详见 `docs/analysis/T22-mcuapp-frontback.md`。

| 项 | v1_06 (F410S) | v1_09 (F411S) |
|---|---:|---:|
| 大小 | 210 128 | 209 792 |
| md5 | `5d2486ce3af895a7448bb4d41e14ba1e` | `61cab8209110ae94ca468459950f3373` |
| 首字（word 0） | `0x10010000` | `0x10010000` |
| 第二字（word 1） | `0x00034fe8` | `0x0001a5a8` |
| 第 8 字（word 7） | `0xEFF02E90` | `0xEFFA5332` |

- `word 0 = 0x10010000`：典型的 **RAM 顶部栈指针**（RAM 基址 0x10000000），
  指向 Cortex-M 类内核的初始 SP。
- `word 1` 是复位入口，是 **flash 绝对地址**（不是文件偏移）。v1_09 的 `0x1A5A8`
  与 v1_06 的 `0x34FE8` 在减去加载基址后都落在文件内（基址 0x10000 时全部向量均成立）。
  **T22 已证文件未被截断**（front/back CRC 自洽）。`[推测]` 基址待链接脚本确认。
- `word 7 = 0xEFxxxxxx` 不是任何有效的代码地址，更像标签/校验值；
  在标准 Cortex-M 异常向量表里第 7 项是保留位（应为 0）。
  因此这**不是教科书式的 Cortex-M 异常向量表**，而是厂商自定义的启动表 `[推测]`。

## 3. 头部表结构（前 0x200 字节）

前 0x100 字节是一张 32 位指针表，绝大多数指向 `0x0001xxxx` 区间：

```
+0x00 0x10010000   +0x04 0x0001a5a8   +0x08 0x00010260   +0x0c 0x00010262
+0x10 0x00000000   +0x14 0x00010264   +0x18 0x00000000   +0x1c 0xEFFA5332
+0x20 0x00000000   +0x24 0x00000000   +0x28 0x00000000   +0x2c 0x00010266
...
```

`0x00010260` / `0x00010262` / `0x00010264` / `0x00010266` 这类连续小地址
（步长 2）很像 **Thumb 入口点集合**，进一步支持 ARM Cortex-M 判断。
`0x22A` 处开始是身份串 `Z410S00600HA0240003F411S--SBH--27139674`，
`0xDB0` 起是启动日志串，`0xDF0` 起是 `IO IS LOCK !!!` / `GDC Is Burning` /
`GDC Startup Error~~!`。

## 4. 代码区反汇编尝试（未成功）

对 0x10000–0x18000 做 capstone 解码：

| 模式 | 连续解码指令数 | 结论 |
|---|---:|---|
| Thumb（LE） | 105 条后中断（0x100D0） | 不成立 |
| ARM（LE） | 3 条后中断 | 不成立 |
| ARM（BE）/ Thumb（BE） | 60 / 99 条后中断 | 不成立 |

进一步统计 128 KB 代码区的 Thumb `push` 前导字节 `0xB5`（偶地址）：
仅 50 处；ARM `push` 前导 `2D E9`（4 字节对齐）：**0 处**。
正态分布的 ARM/Thumb 代码不可能出现这种密度。

已排除：

- 不是标准压缩流：无 gzip/bzip2/xz/lz4/zstd 魔数，zlib/lz4 试解全部失败。
- 不是字节序问题：大端、32 位/16 位整体交换均无改善。
- 不是简单 XOR：0xFF/0x55/0xAA/0x5A/0xA5/0xF0/0x0F/0xCC/0x33 逐一测试均不成立。
- 不是位反转/半字节交换。

**当时的结论 `[推测]`：代码区经过厂商自定义的编码或加密（也可能是先用私有工具
"GDC" 烧录前处理的镜像）。** 头部与字符串保持明文，因为引导阶段需要直接读取。

> **T8 更正**：该判断被部分推翻。信息论测量显示 **既不是压缩、也不是加密**：
> 一阶条件熵 H1=4.49（与同厂商明文 Thumb 代码 4.48 几乎相同，压缩输出应 ≈7.7–8.0），
> 且同一段字节出现在两版文件的**不同偏移**处（位置相关密钥被排除）。
> 剩下的解释是「内容相关的带状态重映射」或「该区域本就不是代码」。
> 仍未解出可执行代码，见 `docs/analysis/T8-mcuapp-decompress.md`。

> 注意：这不影响 P1 的其他结论。HMI 主程序在 `update.bin` 的 0x40000 块里，
> 那一块是**明文 ARM 代码 + FreeRTOS + AWTK**，与 `mcuapp.bin` 是两套东西。

## 4.5 SoC↔显示 MCU 的 UART 帧格式（T23 已解）

主固件块里有一套完整的 UART 文件传输实现（vaddr `0x2006DED4` 组帧、
`0x2006CC58` 校验、`0x2006E078` 接收分发）：

```
55 | 81 D6 | len(=1+payload) | cmd | payload | CRC16/MODBUS 低 | 高
```

- CRC-16/MODBUS（poly `0xA001` 反射、init `0xFFFF`），校验范围从 `0x81` 起 `len+4` 字节；
- 数据按 **128 字节**分块，载荷 `[0x02, 块号, data*128]`；
- 段信息载荷 `[0x01, 序号, 块数(BE16), 总长(BE32)]`。

详见 `docs/analysis/T23-uart-protocol.md`。波特率与 front/back 的段序号映射尚未确定。

## 5. mcuapp 的职责（从字符串推断）

| 字符串 | 偏移（v1_09） | 含义 |
|---|---:|---|
| `Z410S00600HA0240003F411S--SBH--27139674` | 0x22A | 零件号 + 板型 + 批次/序列 |
| `F411S 8.8 INCH EV` / `F411S 8.8 INCH PHEV` | — | 8.8 寸屏，EV/PHEV 两种车型配置 |
| `App Start Wakeup  %d~~~ %08x` | 0xDB0 | 唤醒启动日志 |
| `App Start Reset  %d~~~ %08x` | 0xDD0 | 复位启动日志 |
| `IO IS LOCK !!!` | 0xDF0 | IO 锁定保护 |
| `GDC Is Burning` | 0xE07 | GDC（显示/栅极驱动相关）烧录状态 |
| `GDC Startup Error~~!` | — | GDC 启动失败 |

所以 mcuapp 是**显示模组上的 MCU 应用**：负责上电/唤醒/复位时序、IO 锁定、
GDC 烧录与启动自检；不是 HMI 渲染程序，也不负责 AWTK 界面。

## 6. 与 `update.bin` 的分工

| 文件 | 运行的核 | 内容 | 证据 |
|---|---|---|---|
| `mcuapp.bin` | 显示模组 MCU（Cortex-M 类） | 启动/电源/GDC 时序 | 向量表 + `F411S 8.8 INCH` + `GDC` 串 |
| `update.bin` | 主 SoC（AMT630HV100，ARM） | FreeRTOS + AWTK HMI + ROMA 资源 | UPDF 内 0x40000 块的 AWTK/FreeRTOS 源码路径与 `AWTK Simulator` 串 |

两者在同一 `instrument.zip` 里一起升级，但**互相独立**，刷写地址与校验方式不同。

## 7. 待办

> **T7 已做**：v1_06/v1_09 差分、单字节/周期 XOR、分区边界测绘全部否定；
> 字符串经确认是**明文**。详见 `docs/analysis/T7-mcuapp-decrypt.md`。

1. ~~确定代码区编码算法（建议：对 v1_06 / v1_09 同偏移做差分；找重复度高的
   常量区倒推 XOR/置换表）。~~ → T7 已做、T8 已判定性质，**仍未解**。下一步需已知明密文对、
   或 bootloader、或 SoC 侧 `net_update.c` 的 front/back 封装解析。
2. 确认 v1_06 的 `word 1 = 0x34FE8` 为何超出文件尾（是否存在尾部截断）。
3. 找到 mcuapp 的升级协议（UART/CAN？）与固件头校验算法。
