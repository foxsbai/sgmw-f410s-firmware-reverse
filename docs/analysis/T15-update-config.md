# T15: update_config 字段名定论

> 对象：`SGMWFota.apk`（priv-app，19.3 MB）反编译 + 三份原始 `update_config.txt`
> 工具：`jadx-run -d /tmp/jadx_fota --no-res`（5,719 个 java 文件）
> **状态：定论。两条"大小写不匹配"的猜测都被代码否定。**

## 结论（先写）

| 问题 | 定论 | 代码依据 |
|---|---|---|
| 车端期望的 `ecuName` | **`ICsystem`**，但比较用 `equalsIgnoreCase` → **`ICSystem` 也能工作** | `InstallChain.java:50` |
| 车端期望的超时键 | **`timeNeeded`**，但 fastjson 1.2.61 字段匹配走**小写哈希** → **`TimeNeeded` 也能工作** | `JavaBeanDeserializer.java:1183` + `TypeUtils.java:2183` |
| 写错字段名会怎样 | **静默忽略**（不报错、不拒绝），字段保持默认值（int=0） | `JavaBeanDeserializer.java:1071-1075`，`JSON.java:57` 默认开 `IgnoreNotMatch` |
| 三份包的实际结果 | **三份都能正常解析**。"V1.09 因字段名不匹配而不生效"的假设**不成立** | 见 §3 |
| 真正可疑的差异 | `仪表盘V1.09` 的 `partNumber` 是 `["","0000"]`，另两份是 `["*","0000"]` → 可能过不了零件号校验 | `UsbUpdateTips.java:462-490`，`[推测]` |

**给自制包的规范写法**：`ecuName = "ICsystem"`、`"timeNeeded": "15"`、
`"errorContinue": false`（注意**不是**原包里的 `erorContinue`）。

## 1. 反编译证据

### 1.1 解析入口：不是 Gson，是 fastjson

```
com/sgmw/lingos/fota/fota/UnzipChain.java:273
    ManifestBean manifestBean = (ManifestBean) JSONUtils.parseObject(readFile2String, ManifestBean.class);

com/framework/base/utils/JSONUtils.java
    public static <T> T parseObject(String str, Class<T> cls) {
        return (T) JSON.parseObject(str, cls);   // com.alibaba.fastjson.JSON
    }
```

`com/alibaba/fastjson/JSON.java:48` → `VERSION = "1.2.61"`。
版本号是本次定论的关键：**fastjson 1.x 的 JavaBean 反序列化默认开启"智能匹配"**。

### 1.2 数据类：字段名是小驼峰，没有 @SerializedName

```
com/sgmw/lingos/fota/data/bean/ConfigBean.java:14
    public int timeNeeded;

com/sgmw/lingos/fota/data/bean/ManifestBean.java
    public List<ConfigBean> ecus;
    public String[] partNumber;
```

没有任何注解改写键名，所以键名 → 字段名就是 Java 字段名本身
（除 §1.3 的智能匹配外）。

### 1.3 关键：fastjson 的智能匹配是**大小写不敏感**的

```
com/alibaba/fastjson/parser/deserializer/JavaBeanDeserializer.java:1029-1034
    if (jSONLexer2.isEnabled(Feature.DisableFieldSmartMatch) ...) {
        fieldDeserializer = getFieldDeserializer(str);      // 精确匹配
    } else {
        fieldDeserializer = smartMatch(str, iArr);          // 默认走这里
    }
```

```
JavaBeanDeserializer.java:1183-1206
    long fnv1a_64_lower = TypeUtils.fnv1a_64_lower(str);        // 键 → 小写哈希
    ...
    jArr[i2] = TypeUtils.fnv1a_64_lower(fieldDeserializerArr[i2].fieldInfo.name);  // 字段名 → 小写哈希
    Arrays.binarySearch(this.smartMatchHashArray, fnv1a_64_lower);
```

```
com/alibaba/fastjson/util/TypeUtils.java:2183-2195
    public static long fnv1a_64_lower(String str) {
        ...
        if (charAt >= 'A' && charAt <= 'Z') charAt = (char) (charAt + ' ');   // 转小写
        if (charAt != '_' && charAt != '-') j = (j ^ charAt) * 1099511628211L; // 忽略 _ 和 -
    }
```

**推论（实测可验）**：

- `timeNeeded` 与 `TimeNeeded` → 哈希都是 `timeneeded` → **都匹配到 `timeNeeded` 字段**。
- `time_needed`、`time-needed` 也会匹配（下划线与连字符被跳过）。
- 但 `erorContinue`（少一个 r）→ `erorcontinue` ≠ `errorcontinue` → **不匹配**。

### 1.4 未知字段：静默忽略

```
JavaBeanDeserializer.java:1071-1075
    if (fieldDeserializer == null) {
        if (!jSONLexer.isEnabled(Feature.IgnoreNotMatch)) {
            throw new JSONException("setter not found, ...");
        }
        ... // 跳过该键
```

```
JSON.java:57
    DEFAULT_PARSER_FEATURE = ... | Feature.IgnoreNotMatch.getMask();
```

应用没有改 `ParserConfig`/`DEFAULT_PARSER_FEATURE`（`grep ParserConfig` 在 app 代码里 0 命中），
所以**默认就是忽略**：写错键名不会报错，也不会导致整包被拒，只是该字段取默认值。

### 1.5 ECU 名：大小写不敏感 + 规范化为 `ICsystem`

```
InstallChain.java:50-53
    if (nowEcu.ecuName.equalsIgnoreCase("ICsystem")) {
        nowEcu.ecuName = "ICsystem";
        this.nowEcuName = "ICsystem";
    } else {
        this.nowEcuName = nowEcu.ecuName;
    }
    ...
    InstallFactory.getOp(nowEcu.ecuName).install(...)
```

```
InstallFactory.java:13-17
    roleOperationMap.put("soc",    new SocOp("soc"));
    roleOperationMap.put("display",new DisplayOp("display"));
    roleOperationMap.put("ICsystem",new MeterOp("ICsystem"));
    roleOperationMap.put("ICDisplay",new MeterOp("ICsystem"));
    roleOperationMap.put("antares",new AntaresOp("antares"));
```

所以 `ICSystem` 会在进入 `getOp` **之前**被改写成 `ICsystem`，分发不受影响。
支持列表（`UnzipChain.java:39`）= `{"soc","mcu","display","ICsystem","antares"}`。

> 唯一一处精确比较是 `UnzipChain.java:235`
> `!ecuName.equals("display") && !ecuName.equals("ICsystem")`，
> 但它只影响"是否为该 ECU 拷贝 md5 文件"：`ICSystem` 进分支后既不等于 `soc`
> 也不等于 `mcu`，最终不拷贝任何 md5 → **无副作用**。

### 1.6 超时字段的实际用途：只用于"预计用时"显示

```
ChooseUpdateWayPage.java:371   i += next.timeNeeded;
ChooseUpdateWayPage.java:379   int i2 = next == null ? 0 : next.timeNeeded;
UsbUpdateTips.java:185         i2 += next.timeNeeded;
```

没有任何 `Handler.postDelayed` / `timeout = timeNeeded * 60000` 的用法。
**它不是硬超时**，只是给用户看的"预计需要 N 分钟"。因此字段缺失（=0）的后果是
**显示 0 分钟**，不会导致升级失败。

## 2. fastjson 未知字段行为小结

| 情形 | 行为 |
|---|---|
| 键大小写不同 | 匹配成功（小写哈希） |
| 键里有 `_` / `-` | 匹配成功（被忽略） |
| 键拼写错误（如 `erorContinue`） | **静默忽略**，字段保持默认值 |
| 整个键缺失 | 同上，默认值 |
| 值类型是字符串但字段是 int（`"15"`） | 正常转换 |

## 3. 三份包的核对

| 包 | ecuName | 超时键 | 解析结果 | 实际影响 |
|---|---|---|---|---|
| `仪表盘/` | `ICSystem` | `timeNeeded` | ✅ 全部绑定 | 无 |
| `仪表盘V1.09/` | `ICsystem` | `TimeNeeded` | ✅ 全部绑定（智能匹配） | **无** |
| `仪表盘3.0.14ota版本/` | `ICSystem` | `timeNeeded` | ✅ 全部绑定 | 无 |

三份都有同一个**历史拼写错误**：`"erorContinue": false`。
因为值是 `false`，与字段默认值相同，所以三份都没有实际差别；
但若将来有人想改成 `true` 并沿用旧拼写，**该开关会静默失效**。

### 3.1 三份包的真正差异在 partNumber（[推测]）

```
UsbUpdateTips.java:462-490  checkPartNumber()
    if (ecuName.equalsIgnoreCase("display")) return true;   // display 直接放行
    String partNum = VehicleUtils.getPartNum();              // persist.PartNum
    String str = jsonObj.partNumber[0];
    if (!TextUtils.isEmpty(str) && str.equals("*")) return true;   // "*" 直接放行
    for (String str2 : jsonObj.partNumber)
        if (!TextUtils.isEmpty(str2) && partNum.equals(str2)) return true;
    return false;
```

| 包 | partNumber | 结果 |
|---|---|---|
| `仪表盘/` | `["*","0000"]` | 首项 `*` → **放行** |
| `仪表盘3.0.14` | `["*","0000"]` | 放行 |
| `仪表盘V1.09/` | `["","0000"]` | 首项为空 → 退化为"要求 `persist.PartNum == "0000"`" → 大概率**不匹配** |

`checkPartNumber()` 失败会弹 "upgrade program part number does not match"，
即**整包不进入升级流程**。这与"V1.09 不生效"的现场现象比字段名假说吻合得多，
但**我们没有 `persist.PartNum` 的实车值**，所以只能标 `[推测]`。
下一步：`adb shell getprop persist.PartNum`。

## 4. 流水线改动

`scripts/build_instrument.py` 新增：

```bash
--target-version V1.09        # 生成 instrument_versions.txt 与 update_config.txt
--ecu-name ICsystem           # 默认 ICsystem
--time-needed 15              # 默认 15
--part-number "*" --part-number "0000"   # 默认 "*","0000"（比 V1.09 的写法更安全）
--check-config <file>         # 只校验，不构建
--keep-loose                  # 额外在 update/ 下保留 update.bin
```

输出目录改为与原包一致的 `update/`：

```
<out>/update/instrument.zip            (mcuapp.bin + update.bin)
<out>/update/md5.txt                   MD5(instrument.zip)，大写、无文件名、无换行
<out>/update/instrument_versions.txt   "SW:<version>"，无换行
<out>/update/update_config.txt         CRLF + 制表符
```

`update_config.txt` 是按原包**逐字节排版**生成的（CRLF、`\t`、那行 `\t \t` 的怪空行都保留），
唯一有意的差异是把 `erorContinue` 改成了 `errorContinue`：

```
原包:  <TAB><TAB><TAB>"erorContinue": false,
生成:  <TAB><TAB><TAB>"errorContinue": false,
```

其余 292 字节完全一致（`difflib` 比对只有这一行差异）。

`--check-config` 的检查项：

| 检查 | 级别 |
|---|---|
| JSON 可解析、有 `ecus` 数组、有 `partNumber` | 错误 |
| `ecuName` 在支持列表（大小写不敏感） | 错误 |
| 缺 `timeNeeded`/`TimeNeeded` | 错误（会显示 0 分钟） |
| `ecuName="ICSystem"` 非规范写法 | 建议 |
| `TimeNeeded` 非规范写法 | 建议 |
| `erorContinue` 历史拼写 | 建议（该键会被忽略） |

## 5. 端到端验证

从 `v1_09` 出发，替换一个 PNG（211B → 130B），`--target-version V1.09`：

```
ROMA 重组完成: update.bin 44717440 字节
写出 update/instrument.zip (17,414,902 字节)
写出 update/md5.txt: BA80664F47767A7E41180780D24F7025
写出 update/instrument_versions.txt: SW:V1.09
写出 update/update_config.txt (293 字节, CRLF)
自检 UPDF/BANI/ROMA   全部 OK
自检 total_size       0x2AA5580 = 实际
自检 zip 内容与磁盘一致 OK (成员 ['mcuapp.bin','update.bin'])
自检 md5.txt 与 zip 一致 OK
```

独立复检（不经过构建脚本）：

| 检查 | 结果 |
|---|---|
| zip 内 update.bin 三处 CRC | UPDF ✅ BANI ✅ ROMA ✅ |
| `md5.txt` == MD5(instrument.zip) | ✅ `BA80664F…` |
| 配置字段 | `ecuName=ICsystem, timeNeeded="15", errorContinue=false, partNumber=["*","0000"]` |
| 配置排版 | 17 个 CRLF、36 个 TAB ✅ |
| `--check-config` 对生成文件 | ✅ 字段名全部规范 |
| 目标 PNG == 新文件 | ✅（130 B） |
| 其余 845 个文件 | 逐字节一致 ✅ |

## 未确定

1. **`persist.PartNum` 实车值**未知 → `仪表盘V1.09` 的 `partNumber=["","0000"]`
   是否真的导致不匹配，仍是 `[推测]`。下一步：`adb shell getprop persist.PartNum`。
2. 车端对 `instrument.zip` 内部**压缩方式**（deflate/store）是否挑剔，未验证。
3. 版本比较规则（`targetVersion` 必须大于当前版本）只在部分页面看到
   `equals` 判同，完整比较逻辑未逐行还原；自制包建议把版本号写成明显更高的值。
4. 未上车验证。

## 补正（T16）：`--check-config` 漏检了 partNumber

T15 的 `check_config_text()` 只检查 `partNumber` **是否存在**，没有检查首项，
而这正是三份包之间唯一有功能意义的差异。T16 已补上：

```
checkPartNumber() 的判定顺序（UsbUpdateTips.java:462-490）
1. ecus 里任意一项 ecuName == "display"（忽略大小写） → 直接返回 true（partNumber 无关）
2. partNumber[0] == "*"                              → 返回 true
3. 否则 persist.PartNum 必须精确等于 partNumber 中某一项 → 否则返回 false
   false 的后果：弹 "part number does not match"，整包不进入升级流程
```

三份包实测（`--check-config` 输出）：

| 包 | partNumber | 判定 |
|---|---|---|
| `仪表盘/` | `["*","0000"]` | 放行，仅建议项 |
| `仪表盘3.0.14ota版本/` | `["*","0000"]` | 放行，仅建议项 |
| `仪表盘V1.09/` | `["","0000"]` | **[错误] partNumber[0] 为空** |

**结论修正**：`仪表盘V1.09` 可能不生效的**真正原因**是 `partNumber` 首项为空，
而不是字段名大小写（T15 已证明大小写两种写法都能被解析）。该结论的前提仍是
"实车 `persist.PartNum` 不等于 `0000`"，需 `adb shell getprop persist.PartNum` 最终确认。

同时新增了 `display` 短路：若 `ecus` 里有 `ecus[0].ecuName == "display"`，
则 partNumber 不参与判定，检查器**不会误报**（已用构造用例验证）。
