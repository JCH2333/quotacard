# 参与

## 加一个新的数据源

看 [docs/CUSTOM-PROVIDER.md](docs/CUSTOM-PROVIDER.md) 的 B 节。
流程是：写 `src_xxx(card)` → 注册进 `SOURCES` → 配置里用 `"source": "xxx"`。

提交前请确认：

- 函数只**读**本地文件或调用你配的接口，不改任何供应商的配置
- 返回的 `resets_at` 是**绝对 Unix 秒**，不是"还剩多久"
- 失败时返回 `{"ok": False, "error": "中文原因"}`，不要抛异常

## 加一个主题

`android/src/online/jianchihu/quotacard/Theme.java` 里加一个 `case`。
注意背景要用半透明（alpha < 255），否则桌面壁纸透不出来。

## 加一个 logo

`assets/icons-src/` 里放矢量源，改 `make_logos.py` 的 `VARIANTS`，
跑两个脚本就装好了。**注意 even-odd 填充规则**，否则空心区域会被填实。

## 代码风格

- Java：不写 lambda（`android.jar` 里没有 `LambdaMetafactory`），用匿名内部类
- Python：标准库优先，不加第三方依赖
- 注释用中文，写"为什么"而不是"做了什么"

## 提交

```bash
git checkout -b feat/your-thing
# 改代码
python android/build_apk.py   # 确保能编过
git commit -m "feat: 一句话说明"
```
