# 安全策略

## 支持的版本

| 版本 | 安全更新 |
| --- | --- |
| 2.x | 支持 |
| 1.x | 不再支持 |

## 报告安全问题

请不要通过公开 Issue 披露安全漏洞。请将问题描述、复现步骤、影响范围发送至项目维护者邮箱（在仓库主页配置），我们会在 3 个工作日内确认并跟进。

## 部署安全基线

1. 设置强随机 `SHOPFLOOR_SECRET_KEY`，禁止提交到代码仓库。
2. 生产环境必须 `SHOPFLOOR_DEBUG=False`，并正确配置 `SHOPFLOOR_ALLOWED_HOSTS` 与 `SHOPFLOOR_CSRF_ORIGINS`。
3. 使用 HTTPS，`SHOPFLOOR_SSL_REDIRECT=True`，反向代理传递 `X-Forwarded-Proto`。
4. 删除或修改所有演示账号（`init_demo` 生成），生产环境不要执行 `init_demo`。
5. 定期备份数据库与 `media/`，并对上传目录做病毒扫描。
6. 将登录限流缓存切换为 Redis/Memcached 以支持多进程部署。
7. 关注 `python manage.py check --deploy` 与依赖漏洞扫描结果。

## 已知边界

本项目为车间协同管理系统参考实现，默认按“同厂员工可查看本厂任务”的模型设计；如需更细的任务级可见性，请在 `views.py` 与 `api_views.py` 的查询集中叠加归属条件。
