# 修缺札记 · 争用败方审计埋雷（oreassay-bugfix-15）

- 缺陷标题：争用败方审计埋雷
- 案签：败方审计埋雷案
- 类目：其它垂类行业 · 矿山闭批交割
- 并发位：争用审计修锁
- 修复枪：oreassay-bugfix-15
- 缺陷还原夹具：`race loser audit success`（三份红测共用轨名）

## 一、埋雷还原

`POST /api/locks/acquire` 争用失败分支存在两处埋雷：

1. `locks.py`：败方走 `audit(..., "lock.acquire", ..., "success-loser")` 后仍 `commit()`，
   再抛 409。结果是请求被拒，正式审计却多出一条 success 口径记录，账实漂移。
2. `audit_svc.py`：只读接口把该条 success 审计原样透出，沿革页据此把败方当占成，假绿。

真并发下另有更重的账实漂移：两连接各自先查后插、无同窗写事务，双抢可双双 200，
`lock_events` 落两条 acquire，正式批被双占。

## 二、沿革判口径（两条写路径，两边不得混用）

| 路径 | 口径 | 正式表 | 争用痕 |
| --- | --- | --- | --- |
| 甲路径（本案采用） | 败方成功审计整笔拒写回滚，审计正式 success 零增 | 仅占台者一条 acquire / 一条 success 审计 | 落 `lock.contention` 痕，可稽，非 success |
| 乙路径（本案不采用） | 争用痕落影子草案，正式零改，待口径恢复后原子升正 | 正式零改 | 影子草案，后续原子升正 |

选路理由：本仓既有的 H3 写路径纪律是「未封样整笔拒写正式证」式的甲路径强口径
（见 `grades_svc.issue_grade_cert`），且本案完成定义明确要求「争用败方不得 success 审计、
不得写正式」。故全程走甲路径，不引入影子草案，不与乙路径混句。

## 三、修锁口径（争用审计修锁）

- 开批争用败者不得落正式批：`acquire` 同窗 `BEGIN IMMEDIATE` + `busy_timeout=5000`，
  双抢在写事务入口串行化，保证一占一败，禁双占、禁双败。
- 败方只记争用痕：action=`lock.contention`，detail 载明实际占台者与事由，可稽；
  禁 `success` 冒充占台，禁争用痕造假。
- 争用审计分写：success 与 contention 是两条独立审计行，禁止单点写 success 救齐三红。
- 审计班与沿革同窗对账：`audit_svc.classify_audit` 统一补 `outcome`（success/contention）
  与争用痕 `holder`，`/api/audit` 与 `/api/history/timeline` 同窗同口径，行数一致。

## 四、跨文件改动面（禁删注释齐绿，逐文件实改）

后端五服务：

- `locks.py`：争用败方改记争用痕；写事务串行化。
- `audit_svc.py`：审计行 outcome 分档，争用痕附占台者，去埋雷注释。
- `history_svc.py`：沿革审计流复用同一分类口径，禁假绿。
- `labs_svc.py`：化验台台账补 `lock_holder`、`contention_count`。
- `assays_svc.py`：化验台账补 `bench_holder`。
- `samples_svc.py`：封样状态与 `sealed_at`/`sealed_by` 同窗补齐并回读校验。

前端五页：沿革页、化验台页、化验页、总览页、封样页。
争用痕统一 `row-contention` 琥珀样式与「争用痕」徽章，禁 `row-ok` 绿行；
封样页对已封样缺 `sealed_at` 的账实漂移按 `row-bad` 告警。

## 五、红测轨（先红后修，禁止无测）

- `tests/bug_audit_race_red.py`：甲，盯败方仍写正式 success、正式锁/审计零增、争用痕可稽。
- `tests/bug_audit_race_fake.py`：乙，盯沿革把败方当占成假绿、审计班与沿革同窗对账、页面禁闪绿。
- `tests/bug_audit_race_race.py`：丙，`duel_bug_audit_race` 双会话双请求真并发，连跑五轮。

修前九测全红，修后连同基线十测共十九测全绿；并发测三轮复跑稳定。

## 六、完成定义（oreassay-bugfix-15）

- 争用败方不得 success 审计：正式 `lock.acquire` success 仅占台者一条。
- 争用败方不得写正式：`lock_events` 每轮正式 acquire 唯一，败方仅留 `lock.contention` 争用痕。
