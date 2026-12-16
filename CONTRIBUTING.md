# 贡献指南

感谢参与车间助手项目。提交代码前请确认：

1. Fork 仓库并基于 `main` 创建功能分支。
2. 本地环境：
   ```bash
   python3 -m venv env && source env/bin/activate
   pip install -r requirements.txt
   export SHOPFLOOR_DEBUG=True
   export SHOPFLOOR_SECRET_KEY=dev-only-local-secret
   python manage.py migrate
   python manage.py init_demo
   ```
3. 代码风格：遵循现有 Django 结构与中文注释习惯；新增模型需提供迁移文件。
4. 新增或修改业务逻辑必须补充 `core/tests.py` 用例，并保证全部通过：
   ```bash
   python manage.py test core --verbosity 2
   python manage.py check
   ```
5. 涉及权限、租户、上传、认证的改动，请同步更新 `docs/安全测评报告.md` 相关条目。
6. 提交信息使用 `feat:` / `fix:` / `docs:` / `test:` / `refactor:` 前缀。
7. 发起 Pull Request 时说明变更目的、影响范围与验证方式。

## 目录约定

- `core/`：业务模型、视图、API、测试、管理命令
- `templates/`：Web 模板（浅蓝工业风）
- `static/`：CSS / JS / 本地依赖
- `miniapp/`：微信小程序
- `docs/`：需求、架构、测试、安全、部署、用户与 API 文档

请勿提交 `db.sqlite3`、`media/uploads/`、`.env` 或任何密钥。
