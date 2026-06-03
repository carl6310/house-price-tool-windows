# 房价整理工作台 Windows 免安装版

## 使用方法

1. 解压整个压缩包。
2. 双击 `房价整理工作台.exe`。
3. 生成的整理表和分析表默认保存在同目录的 `outputs` 文件夹。

## 对使用者的要求

- 不需要安装 Python。
- 不需要安装 Node.js。
- 建议 Windows 10/11。

## 注意

- 不要只在压缩包里直接双击运行，请先完整解压。
- 不要删除 `_internal`、`outputs` 等同目录文件夹。
- 如果 Excel/WPS 正打开输出文件，生成分析可能失败；关闭文件后重试。
- 第一次运行如果 Windows 安全提示未知发布者，选择仍要运行即可。

## 构建说明

这个免安装包需要在 Windows 电脑上构建：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_windows_exe.ps1
```

构建成功后生成：

```text
dist\房价整理工作台-Windows-免安装.zip
```
