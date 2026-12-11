# 盐刻 · 海盐晒场卤水转池排程

顾桥晒盐合作社有 12 名轮班成员，浓缩池与接收池分在两个堤段。取样员上午抄录各池盐浓度与留样瓶号，下午班长开闸前核对。过去各堤段各有一张表，遇到缺测仍用直线外推，池容从昨天的纸账估算，交接后两边的转移量也容易对不上。现在取样记录、时序预测、转池单和双边过账统一从 API 留档，南堤接班员按已过账的池量复核。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://127.0.0.1:18370/health
curl -fsS http://127.0.0.1:18370/openapi.json
```

网关使用 18370，后端直连使用 19370，PostgreSQL 使用 17870，均绑定回环地址。启动时自动部署迁移并安装演示数据。seed 可重跑，已有池位和样本保持原样。工作结束后可运行 `docker compose down`，加 `-v` 会清除本地演示库与 Redis。

| 服务或目录 | 职责 |
|---|---|
| 网关，`gateway/` | Nginx HTTP 反代 |
| API，`backend/main.py` | Python 3.11 和 FastAPI，提供 OpenAPI 契约 |
| Worker，`backend/core/queue_worker.py` | 异步处理预测，PostgreSQL 保存结果，Redis 保存心跳 |
| 数据库，`backend/migrations/` | PostgreSQL 16，迁移维护池组、日测、预测及闸账 |
| 业务代码，`backend/domain/` | 从留样、推算到开闸结算 |
| 演示脚本，`backend/scripts/` | 初始账号与盐池样本，为各表生成幂等校验摘要 |

本地开发可修改 `backend/` 后执行 `docker compose up -d --build --wait`，API 和 Worker 共用重建后的镜像。若直接在宿主运行，准备可访问的 PostgreSQL 和 Redis，安装 `backend/requirements.txt`，设置 `DATABASE_URL`、`REDIS_URL`、`PROJECT_ID` 和 `JWT_SECRET`，在 `backend/` 运行 `uvicorn main:app --reload` 与 `python -m core.queue_worker`。端口和 `DB_PASSWORD`、`JWT_SECRET`、`SEED_DEMO` 可在 Compose 的环境文件配置。部署时设置自己的数据库口令和 JWT 密钥。

## 值班角色

| 账号 | 演示密码 | 典型动作 |
|---|---|---|
| admin | `admin-hexin-demo` | 建池、撤销排程、过账、查看审计 |
| operator | `operator-hexin-demo` | 登记留样、排预测和转池单 |
| viewer | `viewer-hexin-demo` | 核对池位、预测、闸单和借贷记录 |

使用 `POST /auth/login` 请求 `{"username":"operator","password":"operator-hexin-demo"}`，后续操作在 Authorization 请求头带返回的 Bearer 凭证。

## 晒场工作剧本

以下日期和读数供模拟验收演练使用。编号对应内置的浓缩池和接收池。

1. 10 月 12 日 08:30，东堤查 `GET /ponds/EAST-C03/gauges`，核对 10 月 1 日起连续 12 瓶数据，留样记录从 164 到 201 kg/m³。
2. 09:10，取样员用 `POST /ponds/EAST-C03/projections` 预约计算，请求包含 `through_day=2026-10-12` 和 `horizon_days=7`。查看 `GET /jobs/{id}` 和 `GET /projections/{id}`。
3. 09:15，另一口池 EAST-C07 的序列缺 10 月 2 日。值班员看到预测任务失败，把这一口池先从排程板撤下。
4. 10:00，按 EAST-C03 的可转日用 `POST /sluice-orders` 安排转入 SOUTH-R02，填写 `ticket`、`projection_id`、`receiver_code`、`transfer_day` 和 `volume_m3`。
5. 10 月 13 日 07:45，操作员用各池的 `POST /ponds/{code}/gauges` 录入发出和接收两份留样，字段为 `gauge_day`、`salinity_kg_m3` 和 `retained_sample`。若出池实测只有 199.5 kg/m³，班长取消这张单并排到次日。
6. 10 月 14 日 08:00，两口池分别登记 215 和 182 kg/m³。SOUTH-R02 已有 55 m³，若转 50 m³ 会超过其 100 m³ 的测绘容量，账务回滚并返回冲突。
7. 08:20，班长对正确的 20 m³ 闸单调用 `POST /sluice-orders/{ticket}/post`。两条账目分别记录 −20 和 +20 m³，接收池新液位折合 75 m³，按混合近似得到 190.8 kg/m³。
8. 08:45，南堤以 `GET /sluice-orders/{ticket}` 核验已过账闸单和双方留样瓶号。重复提交同一单返回同一份结果。班长用 `POST /sluice-orders/{ticket}/cancel` 只可撤销尚未过账的单，表单携带 `reason`。

## 预测与规则

- Holt 加性阻尼趋势最多使用截止日向前 28 瓶。序列至少连续 7 日，缺天即失败。水平平滑系数 0.48，斜率平滑系数 0.28，阻尼系数 0.90。每次水平值混合实际浓度和上一步预测，斜率混合相邻水平差与阻尼后的旧斜率。未来第 `h` 日把 `0.9^1 + … + 0.9^h` 倍斜率加到最后水平。
- 两班轮流取样会在瓶签上留下周期为 2 的班次分量（例如静池复验 199.8，瓶签却在 197.8 与 201.8 间交替）。预测前先按相邻日差分的奇偶分组识别该交替签名：两组差分均值反号、幅度一致且几乎处处交替时，把相邻两班的两瓶配成一对、取相邻配对均值作为去班次的日序列再走同一套 Holt。该处理与哪一班先取样无关，相位相反的静池次日预报都回到复验值 ±0.1 以内且低于 200 kg/m³ 开闸线；没有交替签名的序列（持续升浓、恒定、单日跳变等）仍按原始 Holt 出报，参数与数值不变。
- 预约时把截止日窗口内的瓶签内容、指纹和缺测日期钉进作业回执（`jobs.payload.snapshot`）。原回执永远按预约时刻的快照出报：窗口缺天（如第 19 天留样晚到）时回执终态为失败，错误以 `[missing_measurement] 缺测：…` 标明缺失日期；即使预测中断后由 Worker 恢复重放，或晚到记录随后补齐，原回执也不会改用新数据。晚到的留样只对之后的新预约生效，新回执可查到补齐后的次日读数。
- 预约接口在同一事务内完成快照留档与预报结算，`POST /ponds/{code}/projections` 返回的回执可用 `GET /jobs/{id}` 轮询到终态，`result` 即完整预报；队列 Worker 仍处理其余排队作业并按同一快照逻辑重放。连续八口池的次日预约从第一笔请求到八份结果齐活在回环实测约 0.1 秒量级，验收上限 500 毫秒。
- 输出为 1 至 14 天的预测、训练期一步预测 MAE、可转日期及样本指纹。浓度限制在本应用的模拟量程内。同样的输入及样本内容重用同一版本，预测从历史资料快照重现。
- 过账从同一天的原始留样开始核算。若当天已有流水，则沿用上笔过账浓度继续混合。收池浓度按两股卤水的体积加权，忽略混合后的体积收缩及外部补水，按 0.001 kg/m³ 记账。
- 系统采用顺序闸账，同一池晚于当前单日期的已过账记录存在时会拦截补记。排程不预占池容，班长结算时以锁定的双池余额复核重量浓度和可用量。

角色枚举在 `core/access.py` 与 `migrations/001_core.sql` 的约束及依赖中使用。池型枚举在 `domain/ponds.py` 和 `migrations/010_saltern.sql`，闸单状态在 `domain/orders.py` 和 `migrations/030_sluice_book.sql`。

软件许可见 LICENSE。
