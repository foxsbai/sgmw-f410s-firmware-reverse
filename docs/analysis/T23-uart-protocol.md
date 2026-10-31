# T23: SoC 侧 UART 协议（mcuapp 转发链路）

> 对象：`extracted/instrument/v1_09/update.bin` 主固件块（ARM32）
> 工具：`scripts/t23_xref.py`（字符串交叉引用）、`scripts/t9_dis.py`
> 反汇编全文：`docs/analysis/logs/T23-dis-*.txt`
> **状态：帧格式、CRC、分块大小已解出；波特率与 front/back 索引映射未确定。**

## 结论

**UART 文件传输帧格式（已验证，逐字段来自组帧函数 `0x2006DED4`）：**

```
偏移  内容
0x00  0x55                  同步字
0x01  0x81 0xD6             帧头（固定）
0x03  len = 1 + 载荷长度     （只含 cmd + payload，不含头尾）
0x04  cmd                   命令字节（接收端 switch 0..5）
0x05  payload[len-1]        载荷
+len  CRC16/MODBUS 低字节   （校验范围：0x81 开始，共 len+4 字节）
+len+1 CRC16/MODBUS 高字节
```

- **校验 = CRC-16/MODBUS**（poly `0xA001` 反射、init `0xFFFF`、无最终取反），
  **低字节在前**。已用固件里的双字节表反推并验证（见 §2.2）。
- **数据分块 = 128 字节/包**（`fread(buf,1,0x80,file)`）。
- **波特率**：主固件块内没有 115200/921600 的常量，未确定（多半在板级配置里）。

**给自制包的最小答案（在链路上要发的字节序列）**：

```
55 81 D6 <len> <cmd> <payload...> <crc_lo> <crc_hi>
```

其中 `cmd=1` + `payload[0]=0x02` + 1 字节块号 + 128 字节数据 = 一个数据块；
`cmd=1` + `payload[0]=0x01` + 序号 + 块数(BE16) + 总长(BE32) = 段信息。

## 1. 定位到的函数

| 地址（vaddr） | 作用 | 证据 |
|---|---|---|
| `0x2006DED4` | **通用组帧 + 发送**：加 `55 81 D6`、长度、CRC | 直接看到全部字段写入 |
| `0x2006D724` | UART 写（带超时/重试：`[ctx+0x2c]` 等） | 循环 + 超时比较 |
| `0x2006CC58` | **CRC-16/MODBUS**（双 256 字节表 @ `0x20245148` / `0x20245248`） | 反推多项式，验证见表 |
| `0x2006E078` | **接收分发**：校验 `81 D6`，按第 4 字节（cmd）switch 0..5 | 跳表 6 项 |
| `0x2006E01C` | 数据块打包（`payload[0]=0x02`、块号、128B 数据） | 见 §4 |
| `0x2006DFC8` | 段信息打包（`payload[0]=0x01`、序号、块数、总长） | 见 §4 |
| `0x2006DFA8` | 空载荷 ACK（`payload[0]=0x00`） | 见 §4 |
| `0x2006E6D0` | 另一套帧：`55 80 C5 1C 40 …`，日志 "tell the mcu to start the upgrade" | 见 §5 |
| `0x2006A548` | USB 升级入口（读 `/usb/{emmcldr,stepldr,lnchemmc,mcuapp}.bin`） | T22 已用 |

字符串位置（块内偏移）：`Msg1SerialsProcess` `0x267534`、`Msg2SerialsProcess` `0x267584`、
`mcu uart send fileinfo` `0x27252C`、`to mcu data package idx` `0x26E250`、
`tell the mcu to start the upgrade` `0x263D5C`、`net_update.c` `0x253CEE`。

## 2. 帧结构

### 2.1 组帧函数原文（`0x2006DED4`）

```
buf[0] = 0x55
buf[1] = 0x81
buf[2] = 0xD6
buf[3] = (payload_len + 1) & 0xff        ; 含 cmd
buf[4] = cmd
memcpy(buf+5, payload, payload_len)
零填充 1 字节，然后被 CRC 覆盖
crc = crc16(buf+1, payload_len + 4)      ; 0x81 … payload
buf[5+len] = crc >> 8
buf[6+len] = crc & 0xff
发送 7 + len 字节
```

### 2.2 CRC 验证

固件里 `0x2006CC58` 用两张 256 字节表（`0x245148`、`0x245248`）做逐字节更新。
把两张表拼成 16 位表后与标准算法比对：

| 拼法 | 结果 |
|---|---|
| `T[i] = tableA[i]<<8 \| tableB[i]` | 与任何常见多项式都不匹配 |
| `T[i] = tableB[i]<<8 \| tableA[i]` | **完全匹配 CRC-16/MODBUS（poly 0xA001，反射）** |

模拟结果：`crc("123456789") = 0x374B`，恰好是标准校验值 `0x4B37` 的字节交换
（因为函数返回时高低字节的顺序是反的）。**线路上按低字节、高字节发送**，
与 MODBUS 规范一致。

样例帧（可用来对拍）：

```
ack : 55 81 d6 02 01 00 80 06          (cmd=1, payload=[00], CRC=0x0680)
info: 55 81 d6 09 01 01 01 00 00 02 00 00 54 21
```

## 3. 命令码

接收分发（`0x2006E078`）先检查 `buf[0]==0x81 && buf[1]==0xD6 && buf[3]<=5`，
然后 `switch(buf[3])`：

| cmd | 分支地址 | 已知行为 |
|---|---|---|
| 0 | `0x6E0C4` | 短响应/状态 |
| 1 | `0x6E0F8` | 日志 **"mcu uart send fileinfo"**；`fopen(path,"rb")` 打开被传文件，回段信息 |
| 2 | `0x6E208` | 日志 **"to mcu data package idx: %d"**；`fread(…,1,0x80,…)` 读 128B 并转发 |
| 3 | `0x6E4A8` | 收尾（日志 "mcu burn app file success." 所在区） |
| 4 | `0x6E4D8` | 未细读 |
| 5 | `0x6E558` | 未细读 |

载荷首字节是子类型：`0x00` = 空 ACK，`0x01` = 段信息，`0x02` = 数据块。

## 4. 载荷布局与传输时序

**段信息（`0x2006DFC8`，payload 8 字节）**

```
[0] 0x01
[1] 序号/索引
[2..3] 块数（BE16 = ceil(size/128)）
[4..7] 总长度（BE32）
```

**数据块（`0x2006E01C`，payload = 2 + 128 字节）**

```
[0]     0x02
[1]     块号
[2..129] 128 字节数据
```

**进度计算**（`0x6E290` 附近）：`percent = 100 - (50 * idx / total)`，
说明进度条按块号推进。

**时序（[推测]，由函数调用关系推得）**：

```
上位 → 设备  cmd=1 (fileinfo 请求)
设备 → 上位  cmd=1 payload[0]=0x01 (段信息：块数、总长)
设备 → 上位  cmd=1 payload[0]=0x02 × N (128B 数据块，块号递增)
设备 → 上位  cmd=1 payload[0]=0x00 (ACK/结束)
```

## 5. front/back 如何被转发

T22 已确认 mcuapp.bin = `front[0:0x200] + 16B 头 + back[0x210:]`，
且 SoC 的 USB 入口（`0x2006A548`）会校验头部里的 front/back 大小与 CRC-32。

本次在 UART 帧层面**没有看到把头部 16 字节原样发出去**的代码：

- 段信息里只有「块数 + 总长」，没有 CRC 字段；
- 数据块是连续 128B 读取，没有在 0x200/0x210 处切分的分支。

因此 `[推测]`：**SoC 把 front 与 back 作为两段分别发送**（段信息里带序号），
或者把整个文件当成一段连续发送，由 MCU 侧按固件内的 0x200 头自行处理。
两种都符合现有代码；需要实车抓包或 MCU 侧解析代码才能二选一。

> 另一处帧构造（`0x2006E6D0`）固定写入 `55 80 C5 1C 40`，载荷是 18 字节身份串
> （`410S00600HA0240003F`）+ 若干状态字节，日志为 "tell the mcu to start the upgrade"。
> 它与 `81 D6` 文件传输帧**不是同一套头**，两者关系未确定。

## 6. 对 U-15 / U-16 的结论

| 项 | 结论 |
|---|---|
| **U-15（MCU 刷写传输）** | **部分已解**：帧格式、CRC、128B 分块、命令空间已还原。仍缺：波特率、ACK/重传细节、front/back 如何映射到段序号、MCU 侧是否校验 CRC-32 |
| **U-16（仪表包物理链路）** | 仍是"未观测"。本次证明 **SoC 侧确实有一套完整的 UART 文件传输实现**，且 `net_update.c` 模块就在同一地址区间（`0x6A548` 起）。但"仪表包经 USB 到 SoC、再由 SoC 经 UART 转给 MCU"这一物理路径仍需实车抓包确认 |

## 未确定

1. **波特率**：块内无 115200/921600 常量；可能来自板级配置结构（`ctx+0x2c` 附近）。
2. **两套帧头的关系**：`55 81 D6`（文件传输）vs `55 80 C5`（start upgrade），
   可能是不同协议版本或不同对端。
3. **front/back 的段序号映射**：未找到按 0x200/0x210 切分的代码。
4. **ACK/重传**：发送函数有超时与重试，但重传条件未逐行还原。
5. 未实车抓包验证。
