# 操作手册：改仪表 UI 资源并产出可刷包

> 面向：会用命令行、但不了解本项目内部的研究过程的读者。
> 只讲**怎么做**；"为什么是这样"见 `docs/analysis/T9/T12/T13/T14/T15`。
> 所有命令都在 2026-11-01 用 `v1_09` 原包实测跑通过。

**先读这一句**：原始固件始终**只读**。所有改动都在副本上做，产出写到新目录。

---

## 0. 工具总览

| 我想…… | 用这个 |
|---|---|
| 看 ROMA 里有什么文件 | `scripts/roma_extract.py --list` |
| 把 ROMA 全解出来 | `scripts/roma_extract.py --extract DIR` |
| 换 ROMA 里的一个文件 | `scripts/roma_repack.py --replace … --with …` |
| 看 UI 控件树 | `scripts/awtk_bin2tree.py` |
| 改控件位置/属性 | `scripts/awtk_bin2bin.py --set-layout / --set` |
| 算/修三处校验 | `scripts/updf_checksum.py [--all] [--fix]` |
| 一条命令出完整包 | `scripts/build_instrument.py` |
| 校验配置字段 | `scripts/build_instrument.py --check-config` |

参数不确定时先看 `python3 scripts/<tool>.py --help`。

---

## 场景 1：换一张仪表图标

最常见、也最安全。PNG 是标准格式，尺寸建议与原图一致（不一致不会报错，但可能显示变形）。

```bash
# 1) 找到目标路径
python3 scripts/roma_extract.py update.bin --list | grep ADAS_ACCSetB
#    4   0x96b3c0      1223 PNG      assets/default/raw/images/xx/ADAS_ACCSetB.png

# 2) 替换并重建（自动重排 offset、更新 UPDF 条目与总长、修 BANI/ROMA/UPDF 三处 CRC）
python3 scripts/roma_repack.py \
    --replace assets/default/raw/images/xx/ADAS_ACCSetB.png \
    --with my_new_icon.png \
    --in update.bin --out update_new.bin

# 3) 验证三处校验
python3 scripts/updf_checksum.py update_new.bin --all
```

实测输出（v1_09，1223 B → 130 B）：

```
替换 assets/default/raw/images/xx/ADAS_ACCSetB.png: 1223 -> 130 字节
ROMA: 0x25E55C0 -> 0x25E5180  文件: 44717504 -> 44716416
UPDF 头校验 [+0x0C]: ... OK
BANI 校验 [+0x24]: ... OK
ROMA 头校验 [+0x0C]: ... OK
```

文件变小时 ROMA 与整个 update.bin 都会变短，这是正常的（64 字节对齐取整）。

---

## 场景 2：改控件位置 / 属性

UI 是 AWTK 的二进制控件树（`home_window.bin` 61,106 B，386 个控件）。
路径用**索引**表示：`0` 是根，`0/0` 是根的第 1 个子控件，`0/0/2` 是第 1 个子控件的第 3 个子控件。

```bash
# 1) 把 ROMA 解出来（只需要 ui 下的 bin，但整包解也很快）
python3 scripts/roma_extract.py update.bin --extract ./roma

# 2) 看树结构，确定要改的路径
python3 scripts/awtk_bin2tree.py ./roma/assets/default/raw/ui/home_window.bin
#    文件: ... home_window.bin
#    大小: 61106   magic: 0x11221212 (OK)   消耗字节: 61106 / 61106 (完整)
#    根控件: 1   控件总数: 386

# 3a) 改布局（x,y,w,h）
python3 scripts/awtk_bin2bin.py ./roma/assets/default/raw/ui/home_window.bin \
    --set-layout '0/0/2' 100,50,300,80 --out home_new.bin

# 3b) 或改/新增一个属性（属性名里可以有冒号，键取最后一个点之后的部分）
python3 scripts/awtk_bin2bin.py ./roma/assets/default/raw/ui/home_window.bin \
    --set '0/0/2.name=ADAS_Test' --out home_new.bin

# 4) 换回 ROMA
python3 scripts/roma_repack.py --replace assets/default/raw/ui/home_window.bin \
    --with home_new.bin --in update.bin --out update_new.bin

# 5) 验证
python3 scripts/updf_checksum.py update_new.bin --all
```

`--set` 的语法是 `路径.属性名=值`；属性名本身带冒号（如 `style:normal:bg_color`）也没问题，
因为工具只按**最后一个点**拆分路径与属性名。属性不存在时是**新增**，会打印
`新增属性 …`。

改造后的 bin 仍可被解析：工具会打印 `M2 重写: … 解析消耗 N/N OK`。

---

## 场景 3：改开机/升级动画（BANI 块）

BANI 块在 update.bin 的 `0x3C0000`，结构：

```
+0x00 "BANI"   +0x0C 帧数(90)   +0x10 宽(1280)  +0x14 高(480)
+0x18 帧率(30，推测)            +0x20 块大小    +0x24 CRC-32/MPEG-2
+0x30 首帧跨度                  +0x38 第一帧 JPEG 起
每帧 = 完整 JPEG；每帧 SOI 前 8 字节 = 到下一帧的距离；帧间 0xFF 填充
```

**当前工具只支持"等长替换"**：新帧字节数必须与原帧完全相同，直接在原位置覆盖。

```bash
# 1) 查看块信息与各帧位置
python3 - <<'EOF'
import sys; sys.path.insert(0,'scripts')
from updf_checksum import parse_updf_entries, find_entry
d=open('update.bin','rb').read(); e=find_entry(parse_updf_entries(d),'BANI')
off,sz=e['offset'],e['size']; blk=d[off:off+sz]
soi=[]; i=0
while True:
    j=blk.find(b'\xff\xd8\xff',i)
    if j<0: break
    soi.append(j); i=j+3
print('BANI@0x%X size=0x%X 帧数=%d' % (off,sz,len(soi)))
for k in range(min(5,len(soi))):
    end = soi[k+1] if k+1<len(soi) else sz
    print('  帧%2d 文件偏移 0x%X  长度 %d' % (k, off+soi[k], end-soi[k]))
EOF

# 2) 用等长的 JPEG 覆盖某一帧（示例：覆盖第 0 帧）
#    长度不要手抄，脚本里现算：帧 0 长度 = 帧 1 的 SOI 偏移 - 0x38
python3 - <<'EOF'
import sys; sys.path.insert(0,'scripts')
from updf_checksum import parse_updf_entries, find_entry
d=bytearray(open('update.bin','rb').read())
e=find_entry(parse_updf_entries(d),'BANI'); off,sz=e['offset'],e['size']
blk=bytes(d[off:off+sz])
soi=[]; i=0
while True:
    j=blk.find(b'\xff\xd8\xff',i)
    if j<0: break
    soi.append(j); i=j+3
old = soi[1]-soi[0]                 # 第 0 帧长度（v1_09 = 3896）
new = open('frame0.bin','rb').read()
assert len(new)==old, '长度必须一致：%d != %d' % (len(new), old)
d[off+0x38:off+0x38+old]=new
open('update_bani.bin','wb').write(d)
print('覆盖第 0 帧: %d 字节' % old)
EOF

# 3) 修三处 CRC
python3 scripts/updf_checksum.py update_bani.bin --fix --all -o update_bani_fixed.bin
```

**警告（实测）**：

- 改 BANI 只会让 **BANI 与 UPDF** 两处失配，ROMA 不受影响（它是兄弟块）——
  但 `--fix --all` 会统一修三处，仍然正确。
- **帧数、尺寸、单帧长度变化目前不支持**：BANI 变长会移动 ROMA 的偏移，
  需要同时重写 UPDF 条目表里的 BANI/ROMA 偏移与大小。`roma_repack.py`
  只处理 ROMA 内部，不做这种重排。要改帧长，需先扩展工具，别手工改。

---

## 场景 4：完整出包（产出可刷的 instrument.zip）

一条命令走完：改资源 → 重打 ROMA → 重组 update.bin → 修三处 CRC → 打包 zip → 生成 md5/版本/配置。

```bash
python3 scripts/build_instrument.py \
    --base update.bin \
    --mcuapp mcuapp.bin \
    --replace assets/default/raw/images/xx/ADAS_ACCSetB.png=my_icon.png \
    --target-version V3.0.15 \
    --out-dir ./out
```

产出（与原包 `update/` 目录同构，注意是 **out/update/** 子目录）：

```
out/update/instrument.zip            mcuapp.bin + update.bin
out/update/md5.txt                   MD5(instrument.zip)，大写、无文件名、无换行
out/update/instrument_versions.txt   "SW:V3.0.15"，无换行
out/update/update_config.txt         CRLF + 制表符，字段名已规范化
```

常用附加参数：

| 参数 | 说明 |
|---|---|
| `--replace 路径=文件` | 可重复多次 |
| `--roma-dir DIR` | 用整个目录替换 ROMA（按原条目顺序） |
| `--target-version V…` | 必填才能生成配置与版本文件 |
| `--ecu-name` | 默认 `ICsystem` |
| `--time-needed` | 默认 15（只影响"预计用时"显示） |
| `--part-number` | 默认 `"*"` + `"0000"`，可重复 |
| `--keep-loose` | 额外在 `out/update/` 留一份 update.bin 方便调试 |

实测尾部输出：

```
自检 UPDF/BANI/ROMA  OK
自检 total_size      0x2AA5180 = 实际
自检 zip 内容与磁盘一致 OK (成员 ['mcuapp.bin', 'update.bin'])
自检 md5.txt 与 zip 一致 OK
```

> `--target-version` 要写成**比车上当前版本更高**的值，否则车端可能判定无需升级。

---

## 5. 刷入车机（U 盘手动，仅仪表）

> 依据 T25（反编译 SGMWFota）+ 用户实机观察。**仪表端行为不可见，首次刷写请自担风险。**

1. **U 盘根目录**建 `update/`（必须是根目录，不能套子目录）；
2. 把 `build_instrument.py` 产出的 **`out/update/` 下的文件**拷进去：
   - `update_config.txt`（必需）
   - `instrument.zip`（必需，名字必须与 `update_config.txt` 的 `upgradeFile` 一致）
   - `md5.txt`、`instrument_versions.txt`：**仪表路径不读**，可留可不留
3. 插入车机 USB，等待约 12 秒（`App.java` 的定时器）→ 自动弹窗；
   没弹窗就手动进「升级」页；
4. 选择「**仪表升级**」按钮（不是"系统升级"）；
5. 进度条：**0–80% 是 TCP 传输**（1,024,000 字节/包），**80–100% 是仪表自装**
   （车机侧是 240 秒假进度条，期间不要断电）；
6. 成功后仪表重启；失败会弹错误码（7000 响应异常 / 7011 超时 / 7111 连接失败 /
   7999 回显不匹配，其余为仪表返回码）。

补充事实（T25）：

- **同版本、甚至低版本都能刷**：车机对 `ICsystem` 的版本比较恒不生效，也没有回滚逻辑；
- **传输中断可续传**：仪表记录已收偏移，重连后从断点继续；
  但安装阶段（80% 后）断电的后果在仪表侧，看不出来 `[推测]`。
- 整车包（soc+mcu）走「系统升级」按钮，且**需要** `md5.txt`，与仪表路径不同。

## 6. 验证清单（改完必跑）

```bash
# 1) 三处 CRC —— 三行都必须是 OK（zip 不能直接读，先解开）
unzip -o out/update/instrument.zip -d /tmp/pkg >/dev/null
python3 scripts/updf_checksum.py /tmp/pkg/update.bin --all

# 2) 配置字段
python3 scripts/build_instrument.py --check-config out/update/update_config.txt

# 3) 解包比对：确认只有预期文件变了
python3 scripts/roma_extract.py update.bin     --extract /tmp/check_orig >/dev/null
python3 scripts/roma_extract.py /tmp/pkg/update.bin --extract /tmp/check_new >/dev/null
diff -rq /tmp/check_orig /tmp/check_new
```

第 3 步的正常输出只有你要改的那几行，例如：

```
Files /tmp/check_orig/assets/default/raw/images/xx/ADAS_ACCSetB.png and /tmp/check_new/... differ
```

**出现其它行就是改坏了**，回退重做。

---

## 7. 失败怎么办

| 现象 | 原因 | 处理 |
|---|---|---|
| `不是 UPDF 文件（魔数 …）` | 把 mcuapp.bin 或别的文件当 update.bin 传了 | 检查输入文件 |
| `magic 不符: 0x........`（awtk 工具） | 给 UI 工具传了样式表 | 样式表用 `scripts/t13_style_roundtrip.py` |
| `解析消耗 != 文件大小` | UI bin 被别的工具写坏 | 回退，改用 `awtk_bin2bin.py` 写 |
| `校验 MISMATCH` | 改了内容但没修 CRC | `python3 scripts/updf_checksum.py x.bin --fix --all -o y.bin` |
| `ROMA 条目越界` / `BANI +0x20 与条目 size 不一致` | 手工改过块长度 | 用 `roma_repack.py`，不要手工改 offset/size |
| `ROMA 之后还有 N 字节内容，本工具不支持` | update.bin 尾部结构与预期不同 | 确认用的是完整包，不是裁剪过的 |
| `ROMA 里没有: <路径>` | 路径写错或大小写不符 | 先用 `--list` 复制精确路径 |
| `路径过长(>63)` | ROMA 条目路径限 64 字节 | 改短文件名或换位置 |
| 配置 `[错误] partNumber[0] 为空` | 车端 `checkPartNumber()` 会走到精确比对 | 改成 `["*","0000"]` |
| 配置 `[建议] … erroContinue` | 原包的历史拼写，会被静默忽略 | 用 `errorContinue` |

通用原则：**任何一步报错都不要继续往下做**；每步产出都保留了上一版，回退即可。

---

## 8. 还不能做的（诚实清单）

| 想做的事 | 状态 |
|---|---|
| 换 PNG / 改 UI 布局 / 改属性 | ✅ 已打通，内部自洽 |
| 等长替换 BANI 帧 | ✅ 需要手工定位，然后 `--fix --all` |
| 改 BANI 帧数/尺寸 | ❌ 需要重排 UPDF 条目，工具未实现 |
| 同时存在两套可切换皮肤 | ❌ ROMA 只有一套主题 |
| 实车刷写验证 | ❌ 未做（无设备） |

> 所有产出包都只保证**包内部自洽**（三处 CRC + 结构 + md5），
> 车端是否接受还取决于版本号、零件号等外部条件。
