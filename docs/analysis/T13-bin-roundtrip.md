# T13: AWTK UI bin 往返序列化 —— 改布局已打通

> 对象：`extracted/instrument/{v1_06,v1_09,v3_0_14}/roma/assets/default/raw/{ui,styles}/*.bin`
> 工具：`scripts/awtk_bin2bin.py`（解析 / 原样回写 / 编辑 / XML 互转）、
> `scripts/t13_style_roundtrip.py`（样式表往返，加分项）
> **状态：M1 / M2 / M3 全部通过；另外样式表往返也通过。**

## 结论

- **M1 原样往返：通过，10/10 文件 byte-identical**（v1_06 4 个、v1_09 2 个、v3_0_14 4 个）。
- **M2 编辑后重写：通过**。改布局 + 新增属性后，重写的 bin 能被自己的解析器完整读回
  （消耗字节 == 文件大小），且改动只落在预期位置（插入属性会让其后字节整体平移）。
- **M3 XML 往返：通过，且是 byte-identical**（不是"语义等价"——顺序与换行都完整保留）。
- **加分项：`styles/default.bin` 往返通过，3/3 byte-identical**（三版本同一文件，md5 相同）。
- 由此，**「改控件位置/属性 → 写回 .bin → 重打包 ROMA → 修 BANI/ROMA/UPDF 校验」
  这条路已经没有任何未知格式**。剩下的只是实车验证。

## 1. 格式精确定义（逐字段，实测）

```
文件 := u32 magic(0x11221212) + widget_list
widget_list := widget*
widget :=
    char type[32]         // NUL 补齐；为空表示列表结束（**只在子列表里出现**）
    int32 x, y, w, h      // 布局；整型可为负
    (key\0 value\0)*      // 属性对
    0x00                  // 属性表结束
    widget_list           // 子控件表；空表 = 单个 0x00
```

三个此前"靠猜"的细节，本次由往返测试逼出来：

| 细节 | 结论 | 怎么确定的 |
|---|---|---|
| **顶层列表没有结束符** | 文件在根控件的「子列表结束符」之后就 EOF；**不要**再补一个 0x00 | 第一版序列化器多写 1 字节，`home_window.bin` 61106→61107，差异正好在文件末尾 |
| 子列表结束符 | 每个 widget 的子控件表都以一个 0x00 结尾，空表也占 1 字节 | 叶子控件尾部是 `value\0 + 0x00(属性结束) + 0x00(空子表)`，与文件尾连续多个 0 吻合 |
| type 槽 | 固定 32 字节，不足补 NUL；>31 字节直接报错（不截断） | 上游 `char type[TK_NAME_LEN+1]`，TK_NAME_LEN=31 |
| layout | 4×int32，**不省略全 0**（很多容器控件由父布局排布，恒为 0） | 全量往返通过；去掉 0 字段会立刻失配 |
| 文件尾 padding | **没有**。最后一个字节就是根控件子表的结束符 | 10/10 文件长度精确吻合 |

## 2. M1 结果表

| 文件 | 大小 | 控件数 | 往返一致 | 首个差异 |
|---|---:|---:|---|---|
| v1_06 ui/driving_page.bin | 47,700 | 304 | ✅ | — |
| v1_06 ui/home_page.bin | 99 | 1 | ✅ | — |
| v1_06 ui/IgOff_page.bin | 10,046 | 60 | ✅ | — |
| v1_06 ui/upgrade_page.bin | 2,077 | 14 | ✅ | — |
| v1_09 ui/home_window.bin | 61,106 | 386 | ✅ | — |
| v1_09 ui/upgrade_window.bin | 2,192 | 14 | ✅ | — |
| v3_0_14 ui/driving_page.bin | 47,700 | 304 | ✅ | — |
| v3_0_14 ui/home_page.bin | 99 | 1 | ✅ | — |
| v3_0_14 ui/IgOff_page.bin | 10,046 | 60 | ✅ | — |
| v3_0_14 ui/upgrade_page.bin | 2,077 | 14 | ✅ | — |

复现：`python3 scripts/awtk_bin2bin.py <file> --check`

> 注意 `home_page.bin` 只有 99 字节 / 1 个控件——它不是"主页"，更像占位页
> （真实主页在 v1_09 里叫 `home_window.bin`）。

## 3. 遇到的问题与解法

### 3.1 顶层终止符（唯一一次 M1 失败）

第一版按「列表 = 元素* + 0x00」统一处理，包括顶层，结果每个文件都多 1 字节：

```
原始  ... 69 73 69 62 6c 65 00 74 72 75 65 00 00 00 00 00
重写  ... 69 73 69 62 6c 65 00 74 72 75 65 00 00 00 00 00 00
```

改为「顶层列表写到 EOF 为止」后 10/10 通过。这条与上游读取逻辑一致：
顶层 `while (cursor + 48 <= capacity)` 到容量用完即止，不依赖终止符。

### 3.2 XML 属性值里的换行被规范化

M3 第一版导出再导入后，`home_window.bin` 在 `0xB000` 处出现差异：
原始是 `...\xe6\xbf\x80\xe6\xb4\xbb\x0a...`（值里含**换行**），
重写变成空格。原因是 **XML 解析器会把属性值里的裸换行/制表符规范化成空格**。

解法：导出时把 `\n\r\t` 写成字符引用 `&#10; &#13; &#9;`。改完后 XML 往返
也从"语义等价"变成 **byte-identical**。

### 3.3 样式表条目偏移的"错位 1"

首版重建把条目偏移写成 `records[i]` 的基址，结果每个条目都指向了前一条记录
（差异在 `0x70`：原 `0x49CE`，新 `0x497C`）。实测发现：

- 记录区 188 条，条目区只有 **187 条**；
- `entries[i].offset == records[i+1].base`（187/187 全中）；
- `records[0]` 是**无条目引用的默认记录**（`bg_color`/`border_color`/`round_radius`/`text_color`）。

按 `i+1` 映射后，三份 `default.bin` 全部 byte-identical。

## 4. M2 编辑测试

在 `upgrade_window.bin` 的副本上：

```
--set-layout "0/0" 5,6,700,480      # 第一个子控件（view）改布局
--set "0/0.style:normal:bg_color=#112233"   # 新增一个属性
```

结果：

```
改布局 0/0: (0,0,1280,480) -> (5,6,700,480)
新增属性 0/0.style:normal:bg_color = '#112233'
M2 重写: 2222 字节, 解析消耗 2222/2222, OK
```

- 文件 2192 → 2222（+30 字节，正是新增属性 `key\0value\0` 的长度）；
- 重写结果再用 `--check` 跑一次，仍然 byte-identical（说明写出的就是规范形态）；
- 插入属性会让其后所有字节整体后移，因此"改动字节数 1770"是正常的物理平移，
  不是数据被破坏。

> 路径语法说明：`0/0` = 根控件的第 0 个子控件（**不是根控件本身**）。
> 根控件是 `0`。

## 5. 样式表往返（加分项）

| 文件 | 大小 | 记录数 | 条目数 | 往返 |
|---|---:|---:|---:|---|
| v1_06 styles/default.bin | 32,156 | 188 | 187 | ✅ |
| v1_09 styles/default.bin | 32,156 | 188 | 187 | ✅ |
| v3_0_14 styles/default.bin | 32,156 | 188 | 187 | ✅ |

复现：`python3 scripts/t13_style_roundtrip.py [file...]`

## 6. 能否改布局的最终判断

**能。** 判定依据不是"能解析"，而是"能原样写回且逐字节相同"：

| 环节 | 状态 |
|---|---|
| 读 UI .bin | ✅ 10/10 完整解析，消耗字节 == 文件大小 |
| 写 UI .bin | ✅ 10/10 byte-identical |
| 改布局 / 改属性 | ✅ M2 通过，结果可被再次解析 |
| XML 互转 | ✅ 导出 → 导入 → byte-identical |
| 样式表写回 | ✅ 3/3 byte-identical |
| ROMA/UPDF 校验 | ✅ T9 已解 |
| BANI 校验（改开机图时） | ✅ T12 已解 |

**改一个控件位置的最小工作流**：

```bash
# 1) 改并写回
python3 scripts/awtk_bin2bin.py home_window.bin \
    --set-layout "0/2/1" 100,50,300,80 --out /tmp/home_window.new.bin
# 2) 换进 ROMA（重建资源包）
# 3) 修 ROMA -> 修 UPDF（如需改 BANI 则 BANI 最先）
python3 scripts/updf_checksum.py /tmp/update.bin --fix --all
```

## 7. 未完成 / 风险

1. **未上车验证**。往返正确只说明"格式自洽"，不说明运行时行为正确
   （新增控件可能触发字体/图片资源缺失、布局约束冲突等）。
2. **XML 只是本工具自己的格式**，不是 AWTK 官方 `ui_xml_writer` 的输出；
   若要与官方工具互通，需要按上游 XML 语法（`<view x=...>`、`<property>` 或属性直写）
   再对齐一次。当前 XML 用于人工编辑已经够用。
3. **字符串编码**：属性值里有中文（UTF-8）与新行，已按 UTF-8 原样搬运；
   未验证超出 BMP 的字符（本包内未出现）。
4. **type 槽 >31 字节**会直接报错而不是截断——与上游 `strncpy(…, TK_NAME_LEN)` 的行为
   可能不同（上游会截断）。当前包里没有这种控件，不影响往返。
