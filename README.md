# 河岸口述影像节放映服务

街道文化站的社区采编组提交短片素材、素材时长与片段。节目编辑定稿后，版权联络员登记单次许可，值班员按开放厅台试算并签发放映单。各厅台凭实收单办理本地放映，场记按实际首执汇总并封册。下一班从交接清单续办欠项。

## 运行

需要 Python 3.11，使用标准库。回归入口由运行平台随项目提供。在项目根目录执行 `python3 -B check_project.py`。用 `python3 -B -m tests.test_workflow` 在临时目录中启动目录及两个真实 HTTP 厅台，演示开班、定稿、调拨、离线实播、封册和重开复领。

值班部署可分别启动三个服务。以下端口和密钥用于本机演示。实际部署使用同一组私下配置的密钥，HTTP 入口供可信局域网内的值班台使用。

```sh
python3 -B -m screen.intake --db east.sqlite --hall east --port 8101 --key local-demo
python3 -B -m screen.intake --db west.sqlite --hall west --port 8102 --key local-demo
python3 -B -m shift.opening --db directory.sqlite --port 8100 --key local-demo --peer east=http://127.0.0.1:8101 --peer west=http://127.0.0.1:8102
```

目录按 `fixtures/two_halls.json` 注册厅台。目录和各厅分别落库，重开时用原数据库。目录地址通过 `--host` 和 `--port` 配置，各厅同样支持这两个参数。各厅用 `--hall` 固定本库厅别。目录与各厅使用的正式凭据带签名。厅端实播事务记录本业务的实际放映事实，可在目录离线时办理。

## 目录 HTTP

请求为 UTF-8 JSON 对象，使用 `POST /动作`。下表内的名字是 JSON 字段。标识与来源为非空字符串。

| 动作 | 输入 | 结果 |
| --- | --- | --- |
| `seed` | `{}` | 补建样例对象，保留既有内容及启用厅 |
| `open` | `shift`, `venues` | 开放班次及实际启用厅，未知厅整笔拒绝 |
| `shift` | `shift` | 读取班次状态与启用厅 |
| `set-venues` | `shift`, `venues` | 更新开放班次的启用厅，已有原单保留 |
| `draft` | `draft`, `asset`, `source_ms`, `segments` | 保存素材工作稿，片段为按送审顺序排列的 `[start,end]` 数组 |
| `approve` | `draft`, `version` | 固定版本，给出素材、源区间、成片区间和净时长 |
| `revision` | `version` | 读取固定稿 |
| `grant` | `grant`, `version`, `halls`, `source` | 登记授权编号、固定稿、适用厅和授权出处 |
| `preview` / `issue` | `shift`, `version`, `hall`, `order` | 只读试算候选或签发 `credential` |
| `transfer` | `request`, `from_order`, `shift`, `version`, `hall`, `order` | 从已领原单向目标原单调拨，返回 `pending`、`played` 或 `switched` |
| `transfer-status` | `request` | 读取目录已知的调拨结果 |
| `close` | `shift`, `request` | 封存已核实场次，记录并返回欠项，`request` 同时是场册号 |
| `archive` | `archive` | 原样领取封存场册 |
| `handover` | `shift` | 读取当前交接项 |
| `continue` | `shift`, `kind`, `item` | 按旧号接办 `order` 或 `transfer` 欠项 |

校样以整数毫秒解释左闭右开区间，源区间可以相接。校样拒绝缺界、非整数、空片、重叠、负值、越界及零长。以排序副本检查重叠，以送审原序计算 `timeline`，累计每段的 `end - start`。素材 1400 毫秒，送审 `[0,800)` 和 `[900,1200)` 时，成片坐标依次为 `[0,800)` 和 `[800,1100)`。发单凭据携带批准片段，实播首执及场册使用这份固定稿的净时长。试算先检验班次、固定版本、厅别及余量，再按许可号排序。无候选时正式发单返回 `no_grant`，不生成凭据。

目录收到调拨申请后为甲厅保留替代许可。若甲厅以原许可实播，目录结为 `played` 并返回甲厅原首执。现场换据查实后，`switched` 给出甲厅的 `replacement` 及乙厅的 `target.credential`。待查只返回 `status` 和 `request`，可用相同调拨号及原参续办。调拨查实前乙厅不能以待查单开映。甲厅旧单仍以原号查询当前有效凭据或实播首执。

## 厅台 HTTP

| 动作 | 输入 | 结果 |
| --- | --- | --- |
| `receive` | `hall`, `credential` | 实收本厅正式初始凭据 |
| `play` | `hall`, `order`, `credential` | 办理首次实播或复领成功首执 |
| `lookup` | `hall`, `order` | 返回 `ready` 及当前凭据，或 `played` 及原首执 |
| `transfer` | `hall`, `request`, `old`, `replacement` | 目录与厅台的换据接口，携带双方凭据 |
| `transfer-status` | `hall`, `request` | 查询本厅保存的现场裁决 |

同一厅台按持久实播序号排场次。同号同参的成功请求复领原结果，换参返回冲突。换据完成后，迟到的旧凭据无法首次执行，原单可用新凭据离线放映。已播首执包含 `hall`、`shift`、`order`、`version`、`grant`、`source`、`sequence` 和 `duration_ms`。场册以厅为单位累计已核实首执。空厅总时长为 0，未播及证据暂缺的单进入交接清单。重新联系厅台后可回收迟到首执并结清欠项，已封册的内容仍保持封存时的值。

错误响应为 `{"error":"错误码"}`。400 表示格式或字段非法，404 表示未知标识，409 表示冲突、闭班、无合规许可或旧资格失效。调拨和交接允许成功返回待查形态。确定性回归使用有限样例、已知实播顺序及显式的断连、扣留、失答位置。
