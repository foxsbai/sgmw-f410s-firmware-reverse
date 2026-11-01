# T24: 仪表升级协议（TCP 192.168.2.100:10003）

> 对象：`SGMWFota.apk`（`/tmp/jadx_fota` 反编译）
> 关键文件：`com/sgmw/lingos/fota/utils/{MeterHandler,SocketClient,SocketDataWrapper}.java`、
> `com/sgmw/lingos/fota/fota/install/MeterOp.java`
> **状态：传输层、帧格式、命令表、分块、断点续传全部从代码读出。仪表端行为不可见。**

## 结论

**仪表升级走 TCP，不是 CAN/UART。**

```
车机 192.168.2.99:10003  ──点对点以太网──  仪表 192.168.2.100:10003
```

| 项 | 结论 |
|---|---|
| 传输层 | TCP（`Socket`，bind 本端 192.168.2.99:10003，connect 对端 192.168.2.100:10003） |
| 帧 | `FF 5A FF A5 \| u32LE cmd \| u32LE sub \| u32LE len \| payload \| FF A5 FF 5A` |
| 命令 | 112 版本 / 113 文件（sub 1 写请求、2 数据、3 结束、4 检验） / 115 安装条件 / 116 安装 |
| 分块 | 每包最多 **1,024,000 字节**（1 MB 缓冲区，实际按 read 返回值） |
| 校验 | **MD5 字符串**（32 字节 ASCII），由 `113/4` 请求检验 |
| 断点续传 | 支持：`113/1` 的响应倒数第二个 u32 是「已接收偏移」 |
| 版本/降级 | **客户端不做版本比较**，`112` 的返回值只用于检查结果码 |

## 1. 传输层与网络配置

```java
// SocketClient.connect()
socket.setTcpNoDelay(true); socket.setReuseAddress(true);
socket.setKeepAlive(true);  socket.setSoLinger(true, 0);
socket.bind(new InetSocketAddress("192.168.2.99", 10003));
socket.connect(new InetSocketAddress("192.168.2.100", 10003));
```

- 两个地址**硬编码**，没有配置项/属性读取。
- 全镜像里只有 `SGMWFota` 同时出现这两个地址；`SGMWEngMode` 也含有
  `192.168.2.100`（工程模式诊断用）。
- 车机侧哪块网卡承载 192.168.2.99 未确认（`extracted/tice/fs` 只有部分文件树，
  没有网络配置；需实车 `ip addr`）。

## 2. 帧格式（逐字节）

`SocketDataWrapper`：

```java
Head = {0xFF,0x5A,0xFF,0xA5}      // -1,90,-1,-91
Tail = {0xFF,0xA5,0xFF,0x5A}      // -1,-91,-1,90
ConvertData(payload, int... ints) = Head + Σ intToBytesLittle(ints) + payload + Tail
```

所以请求帧：

```
偏移 0    FF 5A FF A5          头
偏移 4    cmd   (u32 LE)
偏移 8    sub   (u32 LE)
偏移 12   len   (u32 LE)       注意：是调用方传的显式长度，不是自动计算
偏移 16   payload[len]
偏移 16+len  FF A5 FF 5A       尾
```

**没有 CRC/校验和字段**——完整性靠文件级 MD5。

## 3. 命令序列与响应解析

`MeterHandler.update()` 的顺序（括号内是超时守护 `startGuard`）：

| 步 | 发送 | 含义 | 超时 |
|---|---|---|---|
| 1 | `ConvertData(112,1,0)` | 请求版本号 | 60 s |
| 2 | `ConvertData(payload,113,1,len)` | 请求写入文件（带文件名/大小/MD5） | 60 s |
| 3 | `ConvertData(payload,113,2,len)` × N | 数据块 | 120 s/包 |
| 4 | `ConvertData(113,3,0)` | 结束传输 | 60 s |
| 5 | `ConvertData(payload,113,4,len)` | 请求检验（再带一遍文件名/大小/MD5） | 300 s |
| 6 | `ConvertData(115,1,0)` | 安装条件检查 | 60 s |
| 7 | `ConvertData(116,1,0)` | 安装 | 900 s |

**响应结构**：`SocketClient.readLine()` 每次读 **4 字节**压入 `List<byte[]>`，
直到最后 4 字节等于 `Tail`。`checkResult(list, flag)` 的判据：

```java
if (list.size() < 4) fail(7000)                      // 响应过短
if (list.get(1) != intToBytesLittle(flag)) fail(7999) // 回显的命令号不匹配
if (list.get(3) == {0,0,0,0}) {                       // BREAK = 失败
    code = bytes2IntLittle(list.get(5)); fail(code)   // 错误码在 list[5]
}
return true;
```

即响应形态为：

```
list[0]=Head | list[1]=cmd 回显 | list[2]=? | list[3]=状态(非0=成功, 0=失败)
             | list[4]=? | list[5]=错误码(失败时) | … | 最后一个=Tail
```

- **续传偏移**：`bytes2IntLittle(list.get(list.size()-2))`，即 Tail 前一个 u32。
- 错误码是客户端自定的：`7000` 响应过短、`7011` 超时、`7111` 连接失败、`7999` 回显不匹配；
  仪表返回的错误码直接透传（`checkResult` 里 `fail(bytes2IntLittle(list.get(5)))`）。
- `list[2]`、`list[4]` 的语义未从代码读出（代码从不使用）。

## 4. 分块传输细节

```java
byte[] buffer = new byte[1024000];                  // 1 MB
BufferedInputStream in = new BufferedInputStream(new FileInputStream(file));
long offset = resumeOffset;
while ((read = in.read(buffer)) != -1) {
    payload = name(128B 定长, NUL 补齐)
            + intToBytesLittle(fileLength)          // u32 LE
            + intToBytesLittle(read)                // 本次数据长度
            + intToBytesLittle(offset)              // 本包起始偏移
            + data[0..read)
    send(ConvertData(payload, 113, 2, payload.length));
    checkResult(...);                               // 阻塞等响应；失败即 return（不重传）
    offset += read;
}
```

- **块大小 = min(1 MB, 剩余)**；TCP 自己再分片，应用层不做 512/1024 的小块。
- `name` 固定 128 字节（`stringTobytesfixZero`）。
- **没有显式序号/ACK 重传**：每包同步等一个响应，失败就中止整个升级。
- 进度：`j / fileLength * (USB 模式 0.8 / 其它 0.99)`，因为后续还有安装阶段。

> **一处代码疑点（实测读代码所得，非推测）**：`transferFiles` 传入 `offset` 后只是
> 用它作为计数器起点，`FileInputStream` 仍从文件头读，**没有 `skip(offset)`**。
> 若仪表返回的偏移 > 0，车机会把从 0 开始的数据标成 offset 续传。
> 实际影响取决于仪表是否信任该字段——`[未确定]`。

## 5. 断点续传与状态记录

- `Recorder.flagMeterInstalling(bool)` → `MCache` → `DBCache`（SQLite），**跨重启持久**。
- 连接时若 `getMeterInstalling()` 为真（上次升级未完成），直接 `requestInstall()`
  并 `startGuard(900)`，跳过传输阶段。
- `UaesAidlUtils.shoudWait` 是全局「等待」标志：`MeterOp` 在成功/失败时置 false，
  `AntaresOp` 也会操作它（与仪表无关的其它 ECU 流程共享）。

## 6. 版本 / 降级策略

- 第 1 步请求版本号（`112`），但 `checkResult` **只校验回显与结果码，不比较版本值**；
  `MeterOp` 全文没有 version / rollback 逻辑。
- `VehicleUtils.getVersion("ICsystem")` 对 ICsystem 返回 `"ecuName:unknown"`（只实现 mcu/soc/ag35），
  所以即使想做版本门限也拿不到值。
- **结论（客户端侧）**：车机不会拒绝降级，也不会自动回滚。仪表端是否自行拒绝，`[未确定]`。

> **T25 补正**：更准确的说法是「**有版本比较代码，但对 ICsystem 恒不生效**」。
> `UsbUpdateTips.java:146` 会拿 `VehicleUtils.getVersion("ICsystem")` 比较，
> 而该函数对 ICsystem 返回 `"ecuName:unknown"`，所以比较恒不相等，
> 同版本重刷不会被拒。详见 `docs/analysis/T25-usb-upgrade.md` §6。

## 7. 三条链路的区分（重要）

| # | 链路 | 协议 | 帧 | 出处 |
|---|---|---|---|---|
| ① | **车机 → 仪表** | **TCP 192.168.2.99:10003 → 192.168.2.100:10003** | `FF 5A FF A5 \| cmd \| sub \| len \| payload \| FF A5 FF 5A` | **本文 T24** |
| ② | SoC → 显示模组 MCU | UART | `55 \| 81 D6 \| len \| cmd \| payload \| CRC16/MODBUS`，128 B/块 | T23 |
| ③ | 车机 → 整车 MCU | `/dev/ttyS1`，S19 | 标准 S-record，校验和 | U-15（未解） |

三条互相独立。之前"仪表升级走 CAN 或 UART"的推测（U-16）**已作废**。

## 未确定

1. **车机侧网卡**：192.168.2.99 配在哪块网卡、是否点对点直连，需实车 `ip addr`。
2. **仪表端行为**：写入方式、是否校验 MD5、是否允许降级——代码不可见。
3. **响应字段 `list[2]` / `list[4]`** 的语义。
4. **`offset` 疑点**的实际影响（见 §4）。
5. 实车未验证。
