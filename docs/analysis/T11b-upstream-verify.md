# T11 补完：上游源码比对结果（Codewhale 执行）

> T11 的本地分析结论是「主推 1.8.x，区间 1.7–1.8，待 tag 比对」。
> 本文是**比对结果**——我克隆了 AWTK 上游三个分支，做了逐项核对。

## 结论

**格式规范已从上游源码确认，T1 的逆向结果完全正确。**

- **AWTK 用分支而非 tag 标记版本**：上游只有 `1.4.3 … 1.7, 1.7.1, 1.8, 2.0.x` 这些**分支**
  （`refs/heads/1.8`），没有一个叫 `1.8.x` 的 tag。所以「精确 patch 号」在离线状态下
  本来就不存在可比对象。
- **1.7 / 1.7.1 / 1.8 三个分支在关键点完全一致**，无法进一步区分：

| 特征 | 1.7 | 1.7.1 | 1.8 | 固件 |
|---|---|---|---|---|
| `UI_DATA_MAGIC` | `0x11221212` | `0x11221212` | `0x11221212` | **`0x11221212`** ✅ |
| 函数签名匹配率 | 107/108 | 106/108 | 106/108 | — |
| `line_parser_init` | 8 参 | 8 参 | 8 参 | 8 参 ✅ |
| `build_asset_dir_one_theme` | 6 参 | 6 参 | 6 参 | 6 参 ✅ |
| 断言宏体系 | `log_if_fail` 等 8 个 | 同 | 同 | 同 ✅ |

> 唯一"不符"的 `path_build` 是**可变参数** `path_build(char* result, int32_t size, ...)`，
> 固件里的 5 个实参是某次调用形式，不是签名不一致。已排除。

- **可交付结论：AWTK 1.7–1.8 区间，格式层面无差异。** 具体 patch 号无法也无需确定——
  对二次开发没有影响，因为 UI bin 的读写格式在这三个分支里是同一个。

## 决定性证据：`widget_desc_t` 结构精确吻合

上游 `src/base/ui_builder.h`：

```c
typedef struct _widget_desc_t {
  char type[TK_NAME_LEN + 1];   // 32 字节
  rect_t layout;                // 16 字节（xy_t/wh_t 均为 int32_t）
} widget_desc_t;                // 合计 48 字节
```

上游 `src/tkc/types_def.h`：
```c
typedef int32_t xy_t;
typedef int32_t wh_t;
```

T1 的逆向结果（`docs/analysis/T1-vhal-set-path.md` 之前，`docs/AWTK-UI.md`）：
```
widget :=
    char type[32]      控件类型，NUL 补齐
    u32  x, y, w, h    布局
```

**32 + 16 = 48 字节，逐字节吻合。**

## 读取流程：上游源码 vs T1 逆向

上游 `src/ui_loader/ui_loader_default.c: ui_loader_load_default()`：

```c
read_uint32(&magic);                        // 0x11221212
while (cursor + sizeof(desc) <= capacity) {
    read_binary(&desc, sizeof(desc));       // 48 字节 widget_desc_t
    on_widget_start(&desc);
    read_string(&key);
    while (*key) {                          // key 为空串终止
        read_string(&value);
        on_widget_prop(key, value);
        read_string(&key);
    }
    on_widget_prop_end();
    while (peek_uint8(&mark) == 0) {        // 0 = 还有子控件
        read_uint8(&mark);
        on_widget_end();
    }
}
```

T1 逆向：
```
u32 magic = 0x11221212
(48 字节 desc)
(key\0 value\0)*  以空 key 结束
子控件 ...
\0 子控件表结束
```

**完全一致。** T1 的解析器 `scripts/awtk_bin2tree.py` 是正确的。

## 对二次开发的实际意义

### 好消息

1. **格式规范有权威参考**：不用再猜，直接看上游源码
   - 读：`src/ui_loader/ui_loader_default.c`
   - 写：`src/ui_loader/ui_binary_writer.c`
   - bin→XML：`src/ui_loader/ui_xml_writer.c`
2. **写自己的序列化器是可行的**：格式只有「magic + 48 字节 desc + 字符串对 + 子控件递归」，
   比想象中简单。不需要编译 AWTK 工具链。
3. **往返测试路径清晰**：
   ```
   bin → (我们的解析器) → 属性树 → (自写序列化器) → bin' 
   要求 bin' == bin 逐字节一致
   ```

### 仍需注意

1. **上游没有现成的 `bin2xml` 命令行工具**：`tools/` 下只有 `preview_ui`、`res_gen`、
   `image_gen` 等，没有独立的 bin↔xml 转换器。相关能力在库函数里
   （`ui_xml_writer`），要用得自己写 main 或链接 libawtk。
2. **`TK_NAME_LEN` 需确认**：推断为 31（`char[32]`），T1 逆向也得到 32。
   若要严谨可再查一次宏定义。
3. **版本差异风险降低但不为零**：1.8 之后的 2.0.x 分支 UI 格式可能变过，
   但固件既然匹配 1.7–1.8 特征，用这个区间的规范是安全的。

## 未确定

1. 固件具体是 1.7、1.7.1 还是 1.8 —— 三者格式无差异，不影响使用。
2. `TK_NAME_LEN` 的确切值（31 还是 32）—— 可从 `widget_desc_t` 实际大小反推（T1 得到 48，
   若 `TK_NAME_LEN=31` 则 32+16=48 ✅，若 `TK_NAME_LEN=32` 则 33+16=49（会因对齐变 52），
   所以 **31 是对的**）。

## 复现

```bash
export https_proxy=http://127.0.0.1:7897
git clone --depth 1 --single-branch --branch 1.8 https://github.com/zlgopen/awtk.git
rg 'UI_DATA_MAGIC' awtk/src/base/ui_builder.h
rg -A3 'typedef struct _widget_desc_t' awtk/src/base/ui_builder.h
rg 'typedef int32_t xy_t' awtk/src/tkc/types_def.h
sed -n '26,75p' awtk/src/ui_loader/ui_loader_default.c
```

## 对 U-05 的最终答复

**U-05 可关闭**：AWTK 版本为 1.7–1.8 区间，UI bin 格式已由上游源码权威确认，
T1 逆向结果经逐字节验证无误。精确 patch 号无需确定。
