# 放映单换厅

本文补充 README 中的 JSON HTTP 约定。`credential`、`handoff` 和 `evidence` 都是由业务接口给出的 JSON 对象，领取人按原件转交。

## 目录

| 请求 | JSON 字段 | 成功结果 |
| --- | --- | --- |
| `POST /issue` | 原字段 `shift`、`version`、`hall`、`order`，可选 `relocate_to` | 增加 `relocate_to` 时签发可换厅单，`hall` 指首厅，`relocate_to` 指另一厅。返回 `status: issued` 和 `credential`。 |
| `POST /relocation-reconcile` | `order`、`evidence` | 核实后返回 `status: verified` 和原实播 `receipt`。 |
| `POST /relocation-status` | `order` | 返回 `order`、首厅 `hall`、另一厅 `relocate_to`、初签 `credential` 和 `status`。目录尚未核实实播时为 `unverified`，核实后为 `verified`，附 `receipt` 和已核 `evidence`。 |

签发沿用原开班、首厅及固定稿条件。另一厅须已登记并与首厅不同。可用许可同时适用于两厅，按原许可号排序选用。普通发单和原调拨均不可再次分配这份许可。该原单也不可作为原 `/transfer` 的交出单。省略 `relocate_to` 时按普通原单办理。

核回材料可在目录恢复后交送。核回须认齐初签、实际发生的每程交接及终局实播，核对实际厅、原单、原许可、原授权出处、固定稿、净时长和厅内实播序。核回与查询都不办理实播。原 `/close` 按实际厅纳入已核结果，未获实据的 A 列为 `kind: order`、`item: A` 的欠项。目录可在封班后收核回件，再沿原 `/continue` 查询和结清该项。原 `/archive` 重领已封快照。

## 厅端

| 请求 | JSON 字段 | 成功结果 |
| --- | --- | --- |
| `POST /receive` | `hall`、初签 `credential` | 首厅实收，沿用原 `received` 应答。 |
| `POST /relocate-out` | `hall`、`order`、`credential`、`to`、`request` | 交出已成立，返回 `status: released`、原办理号 `request` 和 `handoff`。 |
| `POST /relocate-in` | `hall`、`order`、`handoff`、`request` | 实收本次交接，返回 `status: received`、原办理号 `request` 和本次 `credential`。 |
| `POST /play` | `hall`、`order`、`credential` | 办成后沿用原实播首执字段。 |
| `POST /lookup` | `hall`、`order` | 对本厅已知的可换厅单，返回 `status` 和本厅已交出的 `handoffs` 数组。可首映时为 `ready`，附当前 `credential`。已交出时为 `released`。已实播时为 `played`，附 `receipt` 和供目录核回的 `evidence`。 |

交出只面向签单指定的另一厅，回返也算一程。收件厅凭有效交接件实收时，无须等目录或交出厅恢复。成功办理按原号原参领回原应答。领回曾经有效的原件不恢复已结束的首映资格。重投普通实收或直接调用原 `/play` 均不能用过时原件重新取得资格。查询只说明本端已知事实。

格式错误返 400，未知标识返 404。已知单的错厅、串单、过时任次、超程、已映后首次交出、成功号改参或核回证据冲突返 409。可识别的核回材料欠实际交接依据时，不得核销。原接口的普通请求沿用 README 中的响应。

## 值班演练

`fixtures/relocation.json` 给出办理号和公开样例值。用目录 `/seed` 建开班样例，不登记替代许可 H。

- 签发 A，甲厅实收。目录停机后，甲办 `outward`，这次应答在交出成立后丢失。甲库重开，同号同参领回交接件。此时甲用初签件首映应冲突。甲厅停机后，乙用 `take-west` 和交接件实收。
- 在回返场景，乙保持未映并办 `return`。甲用 `take-east` 和本程交接件实收。迟到的初签件，以及乙用新办理号再次提交的去程旧件，都不能恢复原先的资格。甲凭本次实收取得的凭据开映，提交后失答再重开仍得到同一实播首执。实播先成立的持单厅随后首次交出应冲突。
- 在独立的乙厅首映场景，乙实收后直接凭本次凭据开映。目录核得乙厅查回的实播材料后封班，甲计 0，乙计 1100 毫秒，保留 A、G 与 `community-rights-01`。若封班时材料未到，先留 A 的欠项。晚到的合格材料可结清 A，原册的播放列表和时长保持封存时的值。别单材料不能用于结清 A。

`.pointwise-runtime.json` 提供环回启动命令和 `/ready` 就绪地址。启动入口输出目录和两厅地址，并使用独立的临时数据库。需要保留数据库的值班或重开演练可使用 README 中的三个原启动入口。清单中的 `verify` 运行原业务回归，`demo` 展示原调拨与封册流程的真实结果。
