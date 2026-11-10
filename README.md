# 买前想想

面向大学生的购买讨论社区。用户发布购买意向，其他人给出建议，作者记录决定并分享后续体验。支持评论串回复和 6 个内置表情包。

## 第一次在本机运行

1. 安装 Python 3.11 或更新版本，Windows 安装时勾选 Add Python to PATH。
2. 在项目目录双击 `start.bat`，首次启动会联网安装依赖。
3. 打开 `http://127.0.0.1:8765`。右上角可以切换演示账号。本机数据写入各自的 `instance/`。
4. 完成后关闭启动窗口，或者在窗口按 Ctrl+C。

测试命令在项目目录的 PowerShell 中运行：

```powershell
& .\.venv\Scripts\python.exe -m pytest -q
```

## 团队协作

- 从更新后的 `main` 新建功能分支。一个分支集中做一件事。
- 本地试用后提交并推送分支，在 GitHub 发 Pull Request，写清改动和验证结果。
- 由另一位同学检查。合并后，维护者把合并版本部署到 PythonAnywhere。
- 程序和静态资源存 GitHub；SQLite、邀请码、会话密钥留在各自的运行环境。

页面结构、样式、交互分别在 `static/index.html`、`static/style.css`、`static/app.js`。接口与权限在 `app.py`，数据库结构和迁移在 `db.py`。

[当前线上网站](https://lexxiang11037.pythonanywhere.com/) 运行于 PythonAnywhere。[部署和数据迁移说明](deploy/部署说明.md) 面向维护者。更新已有网站时先备份云端 SQLite，再更新源码并 Reload。每次线上发布使用同一份云端数据库。
