# T1: VHAL 中 INSTRUMENT_THEME 的 set 路径

## 结论（先写这个，3-5 句）

1. `0x6bc88..0x6e308` 是 VHAL 的 set 侧属性分发实现：入参 `x1` 是 `VehiclePropValue`
   （`prop` 在 `+0xc`，`int32Values.data` 在 `+0x18`，`.size` 在 `+0x20`），按 prop id
   分发。它没有直接 `bl` 调用者，唯一静态引用是 `.data.rel.ro` 虚表槽 `0x13ea48`
   （`R_AARCH64_RELATIVE`，addend=0x6bc88），符合“经虚函数/间接调用进入”的 HAL 方法 [推测]。
2. `INSTRUMENT_THEME = 0x21405139` 的分支在 `0x6d9fc`：要求 `int32Values.size()==1`，
   把 `int32Values[0]` 打包成 **消息 0x53f、10 字节报文** 中的 **3 bit 字段（bit offset 15）**，
   经 `0xea858` 调用 **`RpcLib_Notify2`** 发往 PATEO RPC（service/id=0xfff，超时 5000ms）。
3. 分支内**没有值域检查**，只有“数组长度 == 1”；越界值被 `0xf8e60` 的掩码表静默截断
   （3 bit → 值 & 0x7），不报错、不拒绝。
4. 报文不是从零构造：发送前先从 Android 属性 `hal.setroperty.0x53f_buff` 读出 8 字节缓存
   （`0x6e3b8`），改掉对应位，发送时把缓存尾部 8 字节写回属性（`0x6e768`），
   即读-改-写式的“影子寄存器” [推测：用于未在本条消息中携带的字段保持旧值]。
5. `INSTRUMENT_SCREEN_BACKLIGHT`（`0x21405035`）与 `INSTRUMENT_SCREEN_BACKLIGHT_SYNC`
   （`0x2140e307`）**走同一族处理**：同一函数、同一消息 0x53f、同一发送尾部，
   只是 bit offset / 宽度不同（23/4 bit、39/1 bit），SYNC 额外做 `value-1` 变换。

## 段布局与地址换算

`objdump -h` 与自制 ELF 解析一致（AArch64、ELF64 LSB、stripped）：

| 段 | vaddr | file offset | size |
|---|---|---|---|
| `.plt` | `0x92b0` | `0x92b0` | `0x9c0` |
| `.text` | `0x9c70` | `0x9c70` | `0xf9598` |
| `.rodata` | `0x103210` | `0x103210` | `0x19362` |
| `.data.rel.ro` | `0x13dea0` | `0x12dea0` | `0x1660` |
| `.got` | `0x13f7e0` | `0x12f7e0` | `0x330` |

- `.text`、`.rodata`：**file offset == vaddr**。
- `.data.rel.ro` / `.got`：**file offset = vaddr − 0x10000**。

## 字符串定位

- `come in prop is INSTRUMENT_THEME.value is %d`：file offset **0x106706**，
  位于 `.rodata`，vaddr **0x106706**（同段内偏移相等，已实测）。
- 同族相邻串（均在同一片 `.rodata`）：
  - `0x1066b2` PEDESTRIAN_WARNING
  - `0x1066e1` EPS_MODE
  - `0x106733` INSTRUMENT_SCREEN_BACKLIGHT
  - `0x10676c` INSTRUMENT_SCREEN_BACKLIGHT_SYNC
  - `0x1067a9` INSTRUMENT_SCREEN_BACKLIGHT_SYNC 相关串（地址紧邻，未逐条展开）

## 引用点与函数边界

- ADRP+ADD 精确命中：**`0x6da28`**（`adrp x2,0x106000` + `add x2,x2,#0x706`）。
- 函数起点：**`0x6bc88`**（`stp x28,x27,[sp,#-0x60]!`；随后 `0x6bc9c` 保存 x29/x30）。
  注意：`0x6bca4` 的 `sub sp,sp,#0x240` 是同一函数内的第二次栈下移，**不是**函数起点；
  旧版“最近 prologue”启发式会误判到 0x6bca4，已修正。
- 函数终点：**`0x6e308`**（下一函数以 `sub sp,sp,#0x130` 开头）；函数内最后一个 `ret` 在
  `0x6e2c0`，其后是冷路径/`__stack_chk_fail`。
- 唯一静态引用：`.rela.dyn` 中 `r_offset=0x13ea48`、`type=0x403`（R_AARCH64_RELATIVE）、
  `addend=0x6bc88` → 该地址是 `.data.rel.ro` 里一个函数指针槽（虚表槽）[推测]。
- 同一日志串在 `.text` 共 34 处邻近引用、其中精确引用 7 处（`0x6da28`、`0x7d170`、
  `0x97dac`、`0xb5538`、`0xc9de0`、`0xd4c48`、`0xdd580`）；本次只展开 `0x6bc88` 这一函数，
  其余见“不确定的部分”。
- `INSTRUMENT_THEME` 的立即数比较**全二进制仅一处**：`0x6cc1c`（`mov w9,#0x5139` +
  `movk w9,#0x2140,lsl#16` + `cmp` + `b.eq 0x6d9fc`）。
- `INSTRUMENT_SCREEN_BACKLIGHT` 的比较在 `0x6c67c`（→ `0x6d85c`）。
- `INSTRUMENT_SCREEN_BACKLIGHT_SYNC` **没有立即数比较**：它在 0x2140e3xx 家族的跳转表里。
  `0x6c068` 计算 `w9 = prop - 0x2140e300`，`cmp w9,#0x46` 后查表 `0x112510`；
  索引 7（`0x2140e307`）的表项为 `0xfff5ae9c`，目标 **`0x6d3ac`**（实测表项）。

## 反汇编要点（只贴关键 10-30 行，其余放 logs/）

完整反汇编见 `docs/analysis/logs/T1-disasm.txt`（2464 行，由 `scripts/vhal_theme_xref.py` 生成）。

```
; 入口：x1 = VehiclePropValue*
6bcb8: ldr  w8, [x19, #0xc]      ; propId
6bcbc: and  w9, w8, #0xff0000    ; 属性组
6bce0: ldr  w9, [x19, #0x20]     ; int32Values.size
6bce4: cbz  w9, 0x6bda4          ; size==0 → 错误路径
6bcf0: add  x26, x19, #0x18      ; &int32Values.data
6bcf4: str  x0,  [sp, #0x28]     ; this
6cc1c: mov  w9, #0x5139
6cc20: movk w9, #0x2140, lsl #16 ; INSTRUMENT_THEME
6cc24: cmp  w8, w9
6cc28: b.eq 0x6d9fc
```

```
; INSTRUMENT_THEME 分支
6d9fc: cmp  w20, #1              ; 只检查个数
6da00: b.ne 0x6df50              ; → log "prop size is error and retrun."，返回 0
6da38: ldr  x0, [sp, #0x28]
6da3c: add  x1, sp, #0x38        ; 10 字节报文体
6da44: bl   0x6e3b8              ; 从属性读回 8 字节缓存
6da4c: bl   malloc               ; 10 x u32 暂存
6da60: mov  w1, #0xf             ; bit offset 15
6da64: mov  w2, #3               ; 宽度 3 bit
6da70: ldr  w3, [x9]             ; 值 = int32Values[0]
6da74: bl   0xf8e60              ; pack_bits(buf, 15, 3, value)
6da78: mov  w0, #0x53f           ; 报文 ID
```

```
; 公共尾部：打包 → 属性回写 → RPC 发送
6e13c: mov  w24, #0xa
6e14c: bl   0xf8f50              ; pack_msg(0x53f, buf, 10, out)
6e1a0: cmp  w8, #0x53f
6e1b0: bl   0x6e768              ; 回写属性 hal.setroperty.0x53f_buff
6e1c8: ldr  x0, [x8, #0x10]      ; RPC client
6e1d0: bl   0xea858              ; 发送封装
; ... 0xea858 内部：
eaa54: mov  w4, #0x1388          ; 5000 ms
eaa58: mov  w1, w20              ; = 0xfff
eaa64: bl   RpcLib_Notify2@plt   ; Notify2(ctx, 0xfff, payload, len, 5000)
```

同族对照（两条各 3 行）：

```
; SCREEN_BACKLIGHT (0x21405035 → 0x6d85c)
6d8bc: mov w1, #0x17   ; bit 23
6d8c4: mov w2, #4      ; 4 bit
6d8d0: b   0x6da70     ; 共用 pack+send 尾部
; SCREEN_BACKLIGHT_SYNC (跳转表 idx7 → 0x6d3ac)
6d408: mov w1, #0x27   ; bit 39
6d410: mov w2, #1      ; 1 bit
6d418: sub w3, w8, #1  ; 值-1
```

## 五个问题的回答

### 1. 这个函数是 `set()` 分发入口吗？

**是 set 侧的分发实现，但不是 HIDL 直接暴露的入口。** 证据：
入参形态是 `VehiclePropValue`（`+0xc` prop、`+0x18` int32 数组、`+0x20` size），
按 prop id 分派到各属性分支，返回值 0/1（失败路径 `mov w0,wzr`，成功路径
`cmp w21,#0; cset w0,eq`）。它在 `.text` 中没有任何 `bl` 调用者，唯一静态引用是
`.data.rel.ro` 的 `0x13ea48` 槽（RELATIVE 重定位）——因此只能是经函数指针/虚表进入。
是否为 HAL `IVehicle::set` / 内部 `VehicleHal::set` 的确切槽位，stripped 且无 RTTI 无法确认 [推测]。
但“这是 INSTRUMENT_THEME 的 set 路径”这一点由 `0x21405139` 的唯一立即数比较坐实。

### 2. `INSTRUMENT_THEME` 分支做了什么？直接调 RPC？存成员变量？转 CAN？

- **没有存成员变量**：分支内不写 `this` 的任何字段（只在 `[sp,#0x28]` 暂存 this）。
- **没有转 CAN**：函数体内没有 `write/sendto/ioctl/can` 调用，也没有 CAN 报文构造。
- **是直接 RPC 发送**，但**不是**经 `RpcDataLib_UsrData_Pack`：
  `0x6e1d0` 调用 `0xea858`，后者在 `0xeaa64` 调 **`RpcLib_Notify2`**。
- 具体动作链：读回属性缓存 → 改 3 bit 字段 → 打包成 0x53f/10 字节 → 回写属性缓存
  → `RpcLib_Notify2(ctx, 0xfff, payload, len, 5000ms)`。
- 消息中除 theme 外的字节来自属性缓存（`hal.setroperty.0x53f_buff`，属性名字面如此，
  疑似 `set.property` 的拼写错误），说明 0x53f 报文是一个**整体状态帧**，theme 只是其中 3 bit。

### 3. 有没有值域检查？

**没有值域检查。** 只有：
- 属性组过滤：`prop & 0xff0000` 属于 `0x200000 / 0x400000 / 0x410000`（`0x6bcbc`），
  以及 `>= 0x600000` 的另一条路径（`0x6bd7c`）。
- 数组长度检查：`int32Values.size == 1`（`0x6d9fc`，不等则 `0x6df50` 打日志并返回 0）。
- 位宽截断：`0xf8e60` 用掩码表（`0x11bfa8`：1/3/7/0xf/0x1f/...）做
  `value & mask[len]`，3 bit → `& 0x7`，4 bit → `& 0xf`，1 bit → `& 0x1`。
  即 **0..7 之外的值被静默截断**（如 8→0、9→1），不会返回错误。
- `SCREEN_BACKLIGHT_SYNC` 先做 `value-1` 再 `& 0x1`：`0` 会变成 `-1 & 1 == 1`，
  同样没有范围保护。

### 4. 该分支有没有调用 `RpcDataLib_UsrData_Pack`？参数里有硬编码报文/信号 ID 吗？

- **没有调用** `RpcDataLib_UsrData_Pack`（也没有 `From_DS_Pack` / `To_DS_UnPack`）。
  这三个符号的调用点都在别的函数：`UsrData_Pack` 仅 `0xeaaec`、`0xeb1fc`；
  `From_DS_Pack` 在 `0xe85c4/0xe878c/0xe9ef4/0xeb1fc`；`To_DS_UnPack` 在
  `0xe7b54/0xe80a0/0xeaaec/0xeb1fc`。它们属于其它属性族/其它收发路径。
- 硬编码常量（都在本分支/公共尾部）：
  - 报文 ID：**0x53f**
  - 报文体长度：**10**（`mov w24,#0xa`）
  - 字段：theme = **bit 15, 3 bit**；backlight = bit 23, 4 bit；sync = bit 39, 1 bit
  - RPC 服务/组 ID：**0xfff**（`0x6e164` 的 `orr w28,wzr,#0xfff`，经 `0xea858` 传给
    `RpcLib_Notify2` 的 `w1`）
  - 超时：**5000 ms**（`0xeaa54`）
  - 属性缓存名：`hal.setroperty.0x53f_buff`（`0x106c89`）
- 注：`0xea858` 内部还有一个长度表查询 `RpcIviMapGrpMirLenTbl`/`wuhRpcIviMsgPackUnPackDSBufLenTbl`
  （导入符号），`0xfff` 的查询结果决定 `Notify2` 的 `w3` 长度；按调用方给的 10 字节报文推测为 10，
  但表内容在运行时库，静态不可见 [推测]。

### 5. `INSTRUMENT_SCREEN_TYPE`、`SCREEN_BACKLIGHT` 是否同族？

- `INSTRUMENT_SCREEN_BACKLIGHT`：**同族**，比较在 `0x6c67c` → 分支 `0x6d85c`，
  与 theme 共用同一消息 0x53f、同一 `pack_msg`/属性回写/`Notify2` 尾部，
  差异只是 `bit 23, 4 bit`。
- `INSTRUMENT_SCREEN_BACKLIGHT_SYNC`：**同族**，经由 0x2140e3xx 跳转表（索引 7 → `0x6d3ac`），
  `bit 39, 1 bit`，并做 `value-1`。
- `INSTRUMENT_SCREEN_TYPE`：**二进制里没有该字符串，也没有对应的立即数/表项**
  （已对 `0x2140*` 常量与字符串全扫）。它只出现在 APK/框架侧常量中 [推测]，
  本 VHAL 不处理该属性。

## 不确定的部分

1. **入口语义**：`0x6bc88` 是 set 分发实现这一点由参数形态 + 唯一 id 比较 + 虚表槽引用确认；
   但它对应 `IVehicle::set` 还是厂商内部 `VehicleHal::set`/回调，无 RTTI 与符号，
   无法最终确认 [推测]。
2. **`0xea858` 的参数语义**：观测到 `Notify2(ctx, 0xfff, buf, len, 5000)`；
   `0xfff` 是服务号、组号还是报文类型，以及 `w3` 长度的最终值（表驱动，可能 10 或 66），
   需要 PATEO RPC 库（`librpc*.so`）才能定论 [推测]。
3. **属性缓存的作用**：`hal.setroperty.0x53f_buff` 的读-改-写是实测行为；
   “为了保持未携带字段的旧值”是推断 [推测]。属性名疑似拼写错误，按字面记录。
4. **其它精确引用点未展开**：同一 theme 日志串在 `0x7d170 / 0x97dac / 0xb5538 /
   0xc9de0 / 0xd4c48 / 0xdd580` 也被引用，且这些函数同样构造 0x53f；
   它们可能是其它属性族/其它调用场景的重复实现。由于 `0x21405139` 的立即数比较全二进制
   只有 `0x6cc1c` 一处，本次判定主题属性只经 `0x6bc88` 分发，但上述函数未逐一验证。
5. **`.rodata` 中的属性表**：`0x10ffc8 / 0x110398 / 0x110af0 / 0x111340 / 0x1119a0 /
   0x1120e0` 六处出现 `(0x21405139, 0x537)` 成对数据，形态像属性配置表（可能对应
   `VehiclePropConfig` 的 propId + 访问权限/区域）。未展开其消费者，未确认是否参与 set 路由。
6. **`0x6e3b8` 的解析细节**：确认按空格切分、`strtol` 最多解析 8 个 token 写入报文前 8 字节，
   但 `strtol` 的进制参数为 0（自动识别），属性串默认值是 `00 00 00 00 00 00 00 00`；
   未验证运行时属性实际内容与解析失败行为。
7. 工具边界：函数边界由“上一条 `ret`/`udf` 之后的第一条指令”启发式确定，
   对尾调用（`b` 而非 `ret`）结尾的相邻函数可能不准；本文用到的两个边界
   （`0x6bc88` 前有 `udf` 填充、`0x6e308` 有独立 `sub sp` 序言）均经人工核对。
