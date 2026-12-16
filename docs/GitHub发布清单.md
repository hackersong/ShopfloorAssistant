# GitHub 开源发布清单

> 当前状态：**已获用户确认并发布至 GitHub**（2026-12-17）。
> 仓库地址：<https://github.com/hackersong/ShopfloorAssistant>

## 1. 仓库信息

- 仓库名：`ShopfloorAssistant`
- 仓库所有者：`hackersong`
- 描述：`车间助手 · 面向制造业车间的任务闭环协同管理系统（Django + Web + 微信小程序 + REST API）`
- 主页：可留空或填写演示地址
- Topics：`django` `manufacturing` `shopfloor` `mes` `lean` `5s` `gemba-walk` `andonsystem` `wechat-miniprogram` `python`
- 可见性：Public
- 许可证：MIT
- 当前版本：`V2.0.5`

## 2. 发布前检查

- [x] 75 个自动化测试全部通过
- [x] `manage.py check` 无问题
- [x] 安全测评报告无严重/高危阻断项
- [x] README、LICENSE、CHANGELOG、CONTRIBUTING、SECURITY 齐备
- [x] 需求规格、架构设计、项目管理、测试报告、安全报告、部署指南、用户手册、API 文档齐备
- [x] `.gitignore` 已排除 `db.sqlite3`、`media/uploads/`、`.env`、`__pycache__`
- [x] 已移除 `.DS_Store`、旧 docx、临时脚本等无关文件
- [x] 演示账号仅存在于文档与 `init_demo`（受 DEBUG 限制）
- [x] 用户已明确确认开源发布
- [x] 已确定 GitHub 账号/组织与仓库名（`hackersong/ShopfloorAssistant`）
- [x] 产品中文名称统一为“车间助手”，代码与全部文档已同步更名

## 3. 已执行发布命令

```bash
cd /Users/admin/Desktop/code/ShopfloorManager/ShopfloorAssistant
git init
git add .
git commit -m "feat: 车间助手 v2.0.5 首次开源发布"
git branch -M main
gh repo create ShopfloorAssistant --public --source=. --remote=origin --push
```

## 4. 发布后建议

1. 在仓库 Settings → Secrets 中配置 `SHOPFLOOR_SECRET_KEY`（如接入 CI）。
2. 创建 `v2.0.5` Release，粘贴 `CHANGELOG.md` 的 V2.0.5 段落。
3. 开启 Issues / Discussions，添加 `bug`、`enhancement`、`documentation` 标签。
4. 如需在线演示，使用 Docker/云主机部署并更新 README 演示地址。
5. 在 About 中补充 Topics 与许可证标识。

## 5. 不建议提交的内容

- `db.sqlite3`（含演示数据）
- `media/uploads/`（用户上传文件）
- `.env`、私钥、证书
- `__pycache__/`、`.DS_Store`
- 生产环境账号与密码
