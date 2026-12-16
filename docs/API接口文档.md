# 车间助手 REST API 接口文档

## 1. 概述

- Base URL：开发环境 `http://127.0.0.1:8000`，生产环境为实际 HTTPS 域名。
- 数据格式：请求体 `application/json`；响应统一为 `{"code": 0, "msg": "ok", "data": ...}`。
- 认证：除登录接口外，所有接口需在请求头携带 `Authorization: Bearer <token>`。
- 分页：`?page=1&page_size=20`（`page_size` 最大 100），响应 `data.total` / `data.has_more`。
- 错误码：`0` 成功，`400` 参数错误，`401` 未登录/令牌失效，`403` 无权限，`404` 资源不存在，`429` 登录尝试过于频繁。
- Token 有效期 7 天；停用账号的 Token 立即失效。登录连续失败 5 次将锁定 15 分钟。

## 2. 认证

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/login/` | 登录，body `{"username":"...","password":"..."}`，返回 token 与用户角色 |
| POST | `/api/logout/` | 登出并销毁 token |
| GET | `/api/user-info/` | 当前用户信息与角色标签 |

登录成功响应示例：

```json
{"code":0,"msg":"登录成功","data":{"token":"<random-token>","user_id":1,"username":"admin","name":"系统管理员","roles":["admin"]}}
```

## 3. 级联查询

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/factories/` | 工厂列表 |
| GET | `/api/workshops-by-factory/<id>/` | 工厂下车间 |
| GET | `/api/lines-by-workshop/<id>/` | 车间下产线 |
| GET | `/api/equipment-by-line/<id>/` | 产线下设备 |
| GET | `/api/equipment-select-data/` | 工厂-车间-产线-设备级联扁平数据 |
| GET | `/api/line-leader/<id>/` | 产线班长 |
| GET | `/api/assigned-users/<id>/` | 产线可接单人员 |
| GET | `/api/templates-for-equipment/<id>/` | 设备关联的点检/保养模板 |

> 网页端请使用会话认证的 `/web/lines-by-workshop/<id>/`、`/web/equipment-by-line/<id>/`、`/web/workshops-by-factory/<id>/`。

## 4. 我的任务

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/my-tasks/?status=pending` | 当前用户任务；status 支持 `pending` / `in_progress` / `resolved`，留空为全部 |

响应 `data` 为任务数组，字段含 `id`、`type`（production/maintenance/inspection/repair/fives/redcard/gamba）、`title`、`status`、`label`、`workshop`、`line`、`equipment`、`date`。

### 4.1 班组任务分配与主动接单

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/team/info/` | 当前用户的班组长/班组成员身份、负责产线、成员产线与可分配成员 |
| GET | `/api/team/tasks/?scope=assign` | 任务分配池：当前用户可分配/查看的待处理任务及可选成员 |
| GET | `/api/team/tasks/?scope=available` | 主动接单池：当前用户可主动接取的待处理任务及可选成员 |
| POST | `/api/team/assign/` | 班长分配任务，body `{"task_type":"production","task_id":1,"assignee_id":2}` |
| POST | `/api/team/claim/` | 员工主动接单，body `{"task_type":"production","task_id":1}` |

任务列表字段在通用任务字段基础上增加 `uid`、`is_pool`（是否属于任务池）、`can_assign`（当前用户是否可分配）、`can_claim`（当前用户是否可接单）、`assigned_name`、`suggested_name`、`assigned_group` 等。任务池规则：`pending` 状态且未分配，或默认挂在产线班长名下的待处理任务。分配/接单会校验任务域权限、任务状态、用户组限制、工厂租户、班组归属与重复操作；设备班组长可按本工厂范围分配保养/维修任务。Web 端对应会话接口为 `GET /my-tasks/team-tasks/`、`POST /my-tasks/team-assign/`、`POST /my-tasks/team-claim/`。

## 5. 任务模块

| 模块 | 列表 | 详情 | 操作 |
| --- | --- | --- | --- |
| 生产 | GET `/api/production/list/` | GET `/api/production/<id>/` | POST `/api/production/<id>/update-status/` |
| 保养 | GET `/api/maintenance/list/` | GET `/api/maintenance/<id>/` | POST `/api/maintenance/<id>/execute/` |
| 点检 | GET `/api/inspection/list/` | GET `/api/inspection/<id>/` | POST `/api/inspection/<id>/execute/` |
| 维修 | GET `/api/repair/list/` | GET `/api/repair/<id>/` | POST `/api/repair/<id>/action/`（accept/feedback/start/stop/transfer/suspend/resume/acceptance） |
| 5S | GET `/api/fives/list/` | GET `/api/fives/<id>/` | POST `/api/fives/<id>/update-status/` |
| 红牌 | GET `/api/redcard/list/` | GET `/api/redcard/<id>/` | POST `/api/redcard/<id>/update-status/` |
| 巡线 | GET `/api/gamba/list/` | GET `/api/gamba/<id>/` | POST `/api/gamba/<id>/action/` |

### 巡线接口示例

创建：`POST /api/gamba/create/`

```json
{"title":"A车间巡线","workshop_id":1,"line_id":2,"route":"入口→冲压线","assigned_to":5}
```

操作：`POST /api/gamba/<id>/action/`

```json
{"action":"save_checklist","results":{"12":"pass","13":"fail"}}
{"action":"add_finding","description":"工具车未定位","severity":"medium","assigned_to":5,"due_date":"2026-12-20"}
{"action":"finding_status","finding_id":9,"status":"closed","resolution":"已整改"}
{"action":"complete"}
```

## 6. 数据复盘

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/data-review/stats/?week_start=all` | 故障统计、Top5、红牌 Top3、工程师绩效 |
| GET | `/api/data-review/fault-breakdown/?type=workshop\|line\|equipment&id=<id>&week_start=all` | 故障下钻 |

`week_start` 为 `all` 表示全部时间，也可传 `YYYY-MM-DD` 表示从该周起。

## 7. 通知中心

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/notifications/` | 未读数与最近 100 条通知 |
| POST | `/api/notifications/read/` | `{"id": 12}` 单条已读；`{"all": true}` 全部已读 |

## 8. 后台管理（需管理权限）

| 资源 | 列表 | 保存 | 删除 |
| --- | --- | --- | --- |
| 工厂 | GET `/api/admin/factories/` | POST `/api/admin/save-factory/` | POST `/api/admin/delete-factory/<id>/` |
| 车间 | GET `/api/admin/workshops/` | POST `/api/admin/save-workshop/` | POST `/api/admin/delete-workshop/<id>/` |
| 产线 | GET `/api/admin/lines/` | POST `/api/admin/save-line/` | POST `/api/admin/delete-line/<id>/` |
| 设备 | GET `/api/admin/equipment/` | POST `/api/admin/save-equipment/` | POST `/api/admin/delete-equipment/<id>/` |
| 用户 | GET `/api/admin/users/` | POST `/api/admin/save-user/` | POST `/api/admin/delete-user/<id>/` |
| 角色/部门/用户组 | GET `/api/admin/roles/`、`/api/admin/departments/`、`/api/admin/groups/` | — | — |

保存接口 body 为对应模型的字段字典，例如 `{"name":"新设备","code":"E100","production_line_id":3}`。

权限说明：
- 只读接口需要 `admin_data.view` 权限，非超管仅返回本厂数据。
- 保存用户与删除用户仅超级管理员可调用；保存时只有超管可写入 `is_superuser` / `can_manage` / `factory_id`。
- 删除用户为软停用，禁止删除自己，且必须保留至少一名启用状态的超级管理员。

## 9. 多租户说明

普通用户的查询会自动按 `User.factory` 过滤；访问其他工厂的任务详情返回 `403`（API）或 `404`（网页）。管理员（超级用户或 `can_manage`）可跨厂访问。

## 10. 变更记录

| 版本 | 说明 |
| --- | --- |
| v2.0 | 新增巡线、通知、数据复盘租户过滤、用户管理保护、Token 有效期与登录限流说明 |
| v1.0 | 初版，覆盖任务、级联、后台基础数据接口 |
