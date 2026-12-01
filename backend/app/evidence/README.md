# 证据读取模块（evidence）

把绘图档案的**图号、比例、出处、原稿解释**收拢成可共享的证据读取，
绘图档案与遗迹记录都从同一个图册取数；遗迹对读到的图发起发表校验。

## 领域对象

| 对象 | 含义 |
| --- | --- |
| `DrawingVersion` | 同一图号的一个稿号版本（比例、出处、原稿解释、是否已归档） |
| `DrawingAtlas` | 图册取数口：登记稿号、替换当前稿、按旧排序读取 |
| `ReadingSession` | 一次证据读取（凭据 `READ-xxxx`），每条交付保证比例与稿号同版，并能识别混版 |
| `PublicationReceipt` | 发表回执，保存发表当时实际读到的图版解释 |
| `PendingRequest` | 待校验遗迹的在途发表请求，记录发起时的阅读凭据 |
| `PublicationService` | 发表、复核、发表校验与 R6 编排 |

## 关键规则

1. **普通行返回**：图册每个稿号出一行，绘图比例与出处是行内普通字段；
   遗迹记录也按自己的行出具发表结果。
2. **同版交付**：一次证据读取交付的比例和稿号必须来自同一个版本。
3. **混版识别**：同一次阅读碰到同一图号的两个稿号（如先读归档旧稿、
   再读替换后的新版）会被标记为混版，但不阻断阅读——混版是切换期的正常状态。
4. **旧稿可读**：新版替换时旧稿只标记「已归档」，图册切换期间仍可按稿号读取。
5. **旧回执不被改写**：已发表回执始终按原图解释保存，重新查询不会把它
   写成当时未采用的新图；重复发表返回 409。
6. **发表校验**：
   - 已发表旧引用：回执所依稿号仍可读（含归档）→ 仍有资格复核；
   - 在途请求：本次读到的稿号与请求稿号同版 → 仍有资格，否则状态转
     「需重新读图」。
7. **旧排序不变**：图号一律字典序返回，遗迹行按引用图号再按遗迹编号排序。

## R6 编排

`r6_publish` 在同一次阅读内依次执行：读图号当前稿（原图 1:20/G1）→
推入新版（1:10/G2，旧稿归档）→ 再读比例 → 用这次读取结果发表，
回执只记录实际发表时读到的 G2/1:10。

## HTTP 接口（前缀 `/api/evidence`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/figures` | 旧排序图号清单与整本档案普通行 |
| GET | `/figures/{figure_no}` | 单图的当前稿与全部稿号（含归档） |
| POST | `/figures/{figure_no}/replace` | 用另一比例新版替换当前稿 |
| POST | `/sessions` | 开启一次证据读取，返回阅读凭据 |
| POST | `/sessions/{credential}/figures/{figure_no}/read` | 读当前稿 |
| POST | `/sessions/{credential}/figures/{figure_no}/manuscript` | 按稿号读（可读归档旧稿） |
| GET | `/sessions/{credential}` | 查看本次阅读的证据行与混版情况 |
| GET | `/features` | 遗迹记录按自己的行出具发表结果 |
| POST | `/features/{feature_id}/pending` | 依据阅读凭据登记在途请求 |
| POST | `/features/{feature_id}/publish` | 用本次读取结果发表 |
| POST | `/features/{feature_id}/validate` | 发表校验（旧引用资格 / 在途重读） |
| GET | `/features/{feature_id}/receipt` | 复核已发表旧回执（不改写） |
| POST | `/r6/{feature_id}/publish` | R6：先读、推新版、读比例、再发表 |
| POST | `/archive-review` | 按旧方式整本检查：混版、回执复核、待校验去向 |

> 路径参数使用 ASCII 名（Starlette 的路径转换器不接受中文参数名），
> 请求体与响应体字段仍为中文。

## 测试

```bash
# 单元测试（不依赖网络）
WORKBENCH_DB=/tmp/wb.sqlite3 .venv/bin/python -m unittest discover -s tests -v

# 端到端冒烟：先起服务再执行
WORKBENCH_DB=/tmp/wb.sqlite3 .venv/bin/uvicorn app.main:app --port 8011
.venv/bin/python -I tests/smoke_evidence.py
```
