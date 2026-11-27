# 买前想想

面向大学生的购买讨论社区。用户发布购买意向，其他人给出建议，作者记录决定并分享后续体验。支持评论串回复和 6 个内置表情包。发起时可先记下自己的初始倾向，决定前仅自己可见。作出决定后，再与最终状态并列回看，检视讨论是否改变判断。旧帖子保留为未记录，不补造历史选择。

2026-11-12 迭代新增决策依据卡、建议引用、站内回访计划和完整思考记录导出。依据卡整理已有发言，保留使用经验和模拟标记，不调用模型给商品评分。手机详情页可在标题下直接记录决定与反馈。

## 买前小实验

打开自己发起的讨论，可以从一条同学的文字建议开始，也可以自己写个试用计划。例如借用室友的平板一周，先写下预计使用次数，试完记录实际次数和发现。出结果前可以修改计划，出结果后可更正实际次数和发现。其他成员可以看到前后对照。发帖人单独记录最终购买决定，导出的思考记录会保留实验和原评论编号。发帖时替代品可留空。

## 官网注册与登录

打开 [买前想想官网](https://lexxiang11037.pythonanywhere.com/)，填写昵称、用户名和密码即可注册，注册成功后会自动登录。社区帖子和评论需要登录后查看。已有成员可继续用原用户名和密码登录。

## 第一次在本机运行

1. 安装 Python 3.11 或更新版本，Windows 安装时勾选 Add Python to PATH。
2. 在项目目录双击 `start.bat`，首次启动会联网安装依赖。
3. 打开 `http://127.0.0.1:8765` 进入比赛演示版，右上角可以切换演示账号。演示版与官网独立运行，本机数据写入各自的 `instance/`。
4. 完成后关闭启动窗口，或者在窗口按 Ctrl+C。

测试命令在项目目录的 PowerShell 中运行：

```powershell
& .\.venv\Scripts\python.exe -m pytest -q
node --test tests/test_decision_journal.cjs
```

浏览器检查需另装开发依赖 `pip install playwright` 和浏览器 `python -m playwright install chromium`，再运行 `python scripts/browser_check.py`、`python scripts/journal_browser_check.py` 和 `python scripts/trial_browser_check.py`。三组脚本均使用临时数据库。2026 年 11 月 25 日复测通过 74 项 Python 测试、5 项 JavaScript 测试和 24 组浏览器检查。Node 仅用于开发测试，网站运行不依赖 Node。

## 本轮验证记录

参赛要求对应关系见 [参赛要求核对](docs/参赛要求核对.md)。PPT 和视频由团队指定成员负责，本仓库只同步网站功能与验证记录；额外生成的草稿已另存，不替换负责人的成果。

## 团队协作

- 从更新后的 `main` 新建功能分支。一个分支集中做一件事。
- 本地试用后提交并推送分支，在 GitHub 发 Pull Request，写清改动和验证结果。
- 由另一位同学检查。合并后，维护者把合并版本部署到 PythonAnywhere。
- 程序和静态资源存 GitHub，SQLite 和会话密钥留在各自的运行环境。

页面结构、样式、交互分别在 `static/index.html`、`static/style.css`、`static/app.js`。接口与权限在 `app.py`，数据库结构和迁移在 `db.py`。

官网运行于 PythonAnywhere。[部署和数据迁移说明](deploy/部署说明.md) 面向维护者。更新已有网站时先备份云端 SQLite，再更新源码并 Reload。每次线上发布使用同一份云端数据库。
