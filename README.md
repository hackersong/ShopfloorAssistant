# 车间助手 ShopfloorAssistant

面向制造业车间的**任务闭环协同管理系统**。一套代码提供 Web 网页端、微信小程序端与 REST API：派单后任务实时触达执行人，执行过程在线反馈、全程留痕，并基于任务数据做复盘分析。

> 界面风格：浅蓝色工业商务简约风，左侧可折叠菜单 + 右侧内容区。

## 功能特性

- **七类任务**：生产、设备保养、设备点检、设备维修、5S、红牌、巡线（Gemba Walk 走动管理）。
- **我的任务**：按周查看待执行/进行中/已解决任务，支持筛选、排序、日历视图与 Excel 导出。
- **任务分配与主动接单**：班长可将任务池中的待处理任务分配给本班组成员；普通员工可主动接取本班组任务池中的待处理任务（含默认挂在班长名下的任务）。设备/维修班长可按本工厂范围分配保养、维修任务，支持用户组限制、工厂租户隔离、并发防重与完成状态校验。
- **模板驱动**：保养/点检/5S 模板 + 标准检查清单，按日/周/月/季度自动生成工单；5S 采用整理、整顿、清扫、清洁、素养、安全 6 类共 14 项标准清单。
- **维修闭环**：报修 → 改派 → 接单 → 时长/备件反馈 → 开始/结束自动计时 → 转单/协作/挂起 → 班长验收（通过或退回重修 + 故障原因 + 1~5 服务分）→ 多次维修工时自动累计。
- **巡线管理**：自定义路线和检查清单，现场逐项记录，发现问题生成整改项并跟踪关闭。
- **数据复盘**：设备档案（级联筛选 + 保养/点检/维修三页签）、故障统计下钻、Top5 故障、红牌 Top3 区域、维修工程师绩效。
- **后台管理**：工厂/车间/产线/设备、部门角色、用户组权限（接单/派单/看板/管理）、用户与所属工厂。
- **多工厂租户**：以 `Factory` 为边界，普通员工仅可见本厂数据，管理员可跨厂。
- **通知中心**：任务指派与维修待验收自动生成站内消息，Web 与小程序同步。
- **三端协同**：Django 模板网页端 + 微信小程序 + Bearer Token REST API。

## 技术栈

| 层次 | 技术 |
| --- | --- |
| 后端 | Python 3.10+ / Django 5+（验证版本 6.1） |
| 前端 | Django Templates + 原生 JavaScript + Chart.js 4 |
| 移动端 | 微信小程序原生 WXML / WXSS / JS |
| 数据库 | SQLite（开发演示），可切换 PostgreSQL / MySQL |
| 数据处理 | pandas、openpyxl（Excel 导入导出） |
| 认证 | Django Session（Web）+ Bearer Token（小程序/API） |

## 快速开始

```bash
# 1. 准备虚拟环境
python3 -m venv env
source env/bin/activate          # Windows: env\Scripts\activate

# 2. 安装依赖
pip install -r requirements.txt

# 3. 配置本地演示环境（生产请写入 .env 或系统环境变量）
export SHOPFLOOR_DEBUG=True
export SHOPFLOOR_SECRET_KEY="dev-only-local-secret"

# 4. 初始化数据库与演示数据
python manage.py migrate
python manage.py init_demo
python manage.py seed_review_data   # 可选：8 周复盘统计数据

# 5. 启动
python manage.py runserver 0.0.0.0:8000
```

浏览器打开 <http://127.0.0.1:8000/>。

### 演示账号

| 账号 | 密码 | 角色 |
| --- | --- | --- |
| admin | 123456 | 系统管理员（跨厂） |
| planner | 123456 | 计划员 |
| prod_leader | 123456 | 生产班长 |
| equip_admin | 123456 | 设备管理员 |
| mtn_engineer | 123456 | 保养工程师 |
| repair_engineer | 123456 | 维修工程师 |
| repair_leader | 123456 | 维修班长 |
| lean_engineer | 123456 | 精益工程师 |
| group_leader_1~12 | 123456 | 生产组长 |
| factory2_user | 123456 | 二号工厂员工（仅见本厂数据） |

> 演示密码仅用于本地体验，生产环境请立即修改并通过环境变量配置密钥。

## 目录结构

```
ShopfloorAssistant/
├── core/                   # 业务应用：模型/视图/API/表单/信号/测试/管理命令
│   ├── models.py           # 25+ 数据模型，含 Gemba Walk 与通知
│   ├── views.py            # Web 视图与 JSON 数据接口
│   ├── api_views.py        # 小程序 REST API
│   ├── api_auth.py         # Token 认证
│   ├── signals.py          # 任务指派自动通知
│   ├── tests.py            # 75 个自动化测试用例
│   └── management/commands/# init_demo / seed_review_data
├── shopfloor/              # Django 项目配置（settings/urls/wsgi）
├── templates/              # 网页模板（浅蓝工业风格）
├── static/                 # CSS / JS
├── miniapp/                # 微信小程序源码
├── docs/                   # 全套项目文档
├── manage.py
└── requirements.txt
```

## 测试

```bash
export SHOPFLOOR_DEBUG=True
export SHOPFLOOR_SECRET_KEY="dev-only-local-secret"
python manage.py check
python manage.py test core --verbosity 2
```

当前状态：75 个测试全部通过。

## 配置

所有敏感项通过环境变量配置，见 `.env.example`：

| 变量 | 说明 | 默认值 |
| --- | --- | --- |
| `SHOPFLOOR_SECRET_KEY` | Django 密钥 | 无（非 DEBUG 必填） |
| `SHOPFLOOR_DEBUG` | 调试开关 | `False` |
| `SHOPFLOOR_ALLOWED_HOSTS` | 允许域名，逗号分隔 | `localhost,127.0.0.1` |
| `SHOPFLOOR_CSRF_ORIGINS` | CSRF 可信来源 | 空 |
| `SHOPFLOOR_SSL_REDIRECT` | 强制 HTTPS | `True` |
| `SHOPFLOOR_SESSION_AGE` | 会话有效期（秒） | `86400` |

## 文档索引

- [开发需求规格说明书](docs/开发需求规格说明书.md)
- [产品架构设计文档](docs/产品架构设计文档.md)
- [项目管理 Todolist](docs/项目管理Todolist.md)
- [测试报告](docs/测试报告.md)
- [安全测评报告](docs/安全测评报告.md)
- [部署指南](docs/部署指南.md)
- [用户手册](docs/用户手册.md)
- [API 接口文档](docs/API接口文档.md)
- [更新日志](CHANGELOG.md)
- [GitHub 发布清单](docs/GitHub发布清单.md)
- [贡献指南](CONTRIBUTING.md) · [安全策略](SECURITY.md)

## 小程序接入

用微信开发者工具导入 `miniapp/` 目录即可启动模拟器：项目已配置 AppID 并关闭域名校验以便连接本地后端。将 `miniapp/app.js` 中的 `baseUrl` 改为后端地址（真机调试需使用局域网 IP 或已备案域名并配置 HTTPS），使用演示账号登录即可。若你使用自己的小程序 AppID，可把 `miniapp/project.config.json` 中的 `appid` 替换掉，并在开发者工具中勾选“不校验合法域名”。

登录后默认进入“我收的任务”。底部导航固定为“我收的任务 / 我发的任务 / 发起新任务 / 档案 / 我的”，其中“发起新任务”居中；任务类型筛选采用书签式标签。“我发的任务”仅展示当前账号创建的任务，支持删除，便于跟踪派单结果。

点击“发起新任务”进入派单中心，系统会根据当前账号权限组动态显示允许创建的任务类型；选择类型后进入对应的下单页面，提交到 `/api/tasks/create/` 统一接口，成功后自动回到“我发的任务 / 待执行”。所有任务的检查清单均按“内容 / 标准 / 结果”表格展示并支持新增行，不再要求模板名称；任务支持上传照片和视频；巡线任务可选全部产线，并按用户组或指定个人接单。“档案”页提供统计与下钻，维修工程师档案仅维修班长和管理员可见。“我的”页头像可查看姓名、部门、上级与电话，并显示任务总数、关闭率和有效工时。

## 许可

MIT License，详见 [LICENSE](LICENSE)。演示账号仅用于本地体验，生产环境请修改密码并通过环境变量配置密钥。
