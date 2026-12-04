"""底片合并处置场景核验脚本。

用独立临时库跑通需求场景：
1. 旧案卷 FEAT-0875 正在取 IMG-875A（原件无法读取，取图失败）；
2. 档案员提交 A、B 批量合并并审核生效（B 成为归档主件，A 转承续用）；
3. 外业补报 A 的底片扫描（补传不静默替换已审定影像），核验后补回 A 的完整字节；
4. 补传副本经第二张处置单并档，一张实际底片只留一个当前可用归档主件；
5. 从案卷办理取图与归档，案卷可见处置结果；
6. 不同遗迹/比例尺/拍摄角度不得归为同一底片（即使文件名相同）；
7. 合并失败各原件仍可查，重办不丢已核验来源证据。

运行：WORKBENCH_DB=<临时路径> python3 -I tests/scenario_negative_merge.py
"""
from __future__ import annotations

import os
import sys

# 必须在导入 app 之前指向独立临时库
if "WORKBENCH_DB" not in os.environ:
    os.environ["WORKBENCH_DB"] = "/tmp/scenario_negative_merge.sqlite3"
if os.path.exists(os.environ["WORKBENCH_DB"]):
    os.remove(os.environ["WORKBENCH_DB"])

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services import service_for  # noqa: E402
from app.store import store  # noqa: E402

photo_svc = service_for("photography_log")
order_svc = service_for("negative_merge_order")
feat_svc = service_for("feature_record")

FAILURES: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    mark = "✓" if condition else "✗"
    print(f"  {mark} {label}" + (f" —— {detail}" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def photo_no(number: str) -> dict:
    return next(p for p in store.rows("photography_log") if p.get("底片编号") == number)


print("== 1. 旧案卷正在取 A：原件无法读取，取图失败 ==")
feat = next(f for f in store.rows("feature_record") if f.get("遗迹编号") == "FEAT-0875")
check("案卷 FEAT-0875 已引用 IMG-875A", feat.get("引用照片") == "IMG-875A")
res = photo_svc.retrieve_image("IMG-875A")
check("取 A 失败且说明无法读取", not res["ok"] and "无法读取" in res["message"], res.get("message"))

print("== 2. 合并底片副本 A、B：生成处置单并审核生效 ==")
id_a = photo_no("IMG-875A")["id"]
id_b = photo_no("IMG-875B")["id"]
order, msg = photo_svc.create_merge_order([id_a, id_b], "档案员甲")
check("批量合并生成处置单", order is not None and order["status"] == "待审核", msg)
check("主件自动定为已核验的 B", order and order["主件编号"] == "IMG-875B", str(order))
# 审核生效前取 A：仍是无法读取的独立副本，合并手续未办完不串号
res = photo_svc.retrieve_image("IMG-875A")
check("待审核期间取 A 仍按原件处理", not res["ok"] and "无法读取" in res["message"], res.get("message"))
order, msg = order_svc.run_action(order["id"], "审核生效")
check("处置单审核生效", order is not None and order["status"] == "已生效", msg)
check("转承关系记录 A→B", order and order["转承关系"] == "IMG-875A→IMG-875B", str(order))
check("A 已并入主件 B", photo_no("IMG-875A")["合并角色"] == "已并入"
      and photo_no("IMG-875A")["主件编号"] == "IMG-875B")
check("B 是当前归档主件", photo_no("IMG-875B")["合并角色"] == "归档主件")
res = photo_svc.retrieve_image("IMG-875A")
check("旧编号 A 沿转承链取到 B 的字节", res["ok"] and res["master"]["底片编号"] == "IMG-875B"
      and res["存储位置"] == "/archives/photos/2024/遗迹全景/0875B.tif", res.get("message"))
check("转承链两步可追", len(res["trace"]) == 2 and res["trace"][0]["底片编号"] == "IMG-875A")

print("== 3. 外业补报 A 的底片扫描：补传不静默换图，核验后补回 A 的完整字节 ==")
b_path_before = photo_no("IMG-875B")["存储位置"]
a_path_before = photo_no("IMG-875A")["存储位置"]
sup, msg = photo_svc.supplement_scan("IMG-875A", {"存储位置": "/field/rescan/0875A_recovered.tif"}, "外业小李")
check("补传登记为同源新副本 IMG-875A-S1", sup is not None and sup["底片编号"] == "IMG-875A-S1"
      and sup["同源编号"] == "IMG-875A" and sup["字节核验"] == "待核验", msg)
check("补传后 B 的存储位置未变", photo_no("IMG-875B")["存储位置"] == b_path_before)
check("补传后 A 的字节状态未变", photo_no("IMG-875A")["存储位置"] == a_path_before
      and photo_no("IMG-875A")["字节核验"] == "无法读取")
check("补传后 A 引用仍取到 B", photo_svc.retrieve_image("IMG-875A")["master"]["底片编号"] == "IMG-875B")
# 已核验在用的 B 不得被补回替换
_, msg = photo_svc.replenish_bytes(id_b, "档案员甲")
check("已核验在用的 B 拒绝补回（不静默换图）", "不得静默替换" in msg, msg)
# 未核验的补传不能用于补回
_, msg = photo_svc.replenish_bytes(id_a, "档案员甲")
check("补传未核验时不能补回 A", "没有已核验" in msg, msg)
sup, msg = photo_svc.verify_bytes(sup["id"], "档案员乙")
check("补传扫描核验通过", sup is not None and sup["字节核验"] == "已核验", msg)
a_replenished, msg = photo_svc.replenish_bytes(id_a, "档案员乙")
check("A 补回完整字节并通过核验", a_replenished is not None
      and a_replenished["字节核验"] == "已核验"
      and a_replenished["存储位置"] == "/field/rescan/0875A_recovered.tif", msg)
check("A 的合并角色不变（仍已并入 B）", photo_no("IMG-875A")["合并角色"] == "已并入"
      and photo_no("IMG-875A")["主件编号"] == "IMG-875B")
check("补回留痕来源证据", any(e["动作"] == "补回字节" for e in photo_no("IMG-875A")["来源证据"]))

print("== 4. 补传副本并档：一张实际底片只留一个当前可用归档主件 ==")
id_s1 = photo_no("IMG-875A-S1")["id"]
order2, msg = photo_svc.create_merge_order([id_b, id_s1], "档案员甲", disposition="补传并档")
check("补传并档生成第二张处置单", order2 is not None and order2["主件编号"] == "IMG-875B", msg)
order2, msg = order_svc.run_action(order2["id"], "审核生效")
check("第二张处置单生效", order2 is not None and order2["status"] == "已生效", msg)
masters = [p for p in store.rows("photography_log")
           if p.get("拍摄对象") == "FEAT-0875" and p.get("拍摄角度") == "正上方"
           and p.get("比例尺") == "1:10" and p.get("合并角色") == "归档主件"]
check("同一实际底片只有一个当前可用归档主件", len(masters) == 1
      and masters[0]["底片编号"] == "IMG-875B", str([m.get("底片编号") for m in masters]))
check("S1 已并入 B", photo_no("IMG-875A-S1")["合并角色"] == "已并入"
      and photo_no("IMG-875A-S1")["主件编号"] == "IMG-875B")
res = photo_svc.retrieve_image("IMG-875A-S1")
check("补传编号也可沿转承链取图", res["ok"] and res["master"]["底片编号"] == "IMG-875B", res.get("message"))

print("== 5. 从案卷办理取图与归档，案卷可见处置结果 ==")
ov = feat_svc.feature_media_overview(feat["id"])
ref = ov["references"][0]
check("案卷引用 IMG-875A 可取图", ref["可取图"] and ref["主件编号"] == "IMG-875B", ref.get("message"))
check("案卷可见两张已生效处置单", {d["处置单号"] for d in ov["dispositions"]}
      == {"MRG-0001", "MRG-0002"} and all(d["status"] == "已生效" for d in ov["dispositions"]),
      str(ov["dispositions"]))
archived, msg = photo_svc.archive_for_feature("FEAT-0875", "IMG-875A", "档案员甲")
check("从案卷归档主件 B", archived is not None and archived["status"] == "已归档", msg)
check("归档留痕案卷来源", any(e["动作"] == "案卷归档" for e in photo_no("IMG-875B")["来源证据"]))
res = photo_svc.retrieve_image("IMG-875A")
check("归档后旧 A 引用仍续用到 B", res["ok"] and res["master"]["底片编号"] == "IMG-875B", res.get("message"))

print("== 6. 不同遗迹、比例尺或拍摄角度不得归为同一底片（即使文件名相同） ==")
id_c = photo_no("IMG-875C")["id"]
id_d = photo_no("IMG-875D")["id"]
order_bad, msg = photo_svc.create_merge_order([id_b, id_c], "档案员甲")
check("拍摄角度不同不得合并", order_bad is None and "不得归为同一底片" in msg, msg)
order_bad, msg = photo_svc.create_merge_order([id_b, id_d], "档案员甲")
check("遗迹不同（文件名相同）不得合并", order_bad is None and "不得归为同一底片" in msg, msg)
order_bad, msg = photo_svc.create_merge_order([id_a], "档案员甲")
check("单条副本不能批量合并", order_bad is None and "至少" in msg, msg)

print("== 7. 合并失败各原件仍可查，重办不丢已核验来源证据 ==")
# 用 C 与一张新登记副本制造一张会被驳回的处置单
new_photo, missing = photo_svc.create_entry({
    "拍摄对象": "FEAT-0875", "拍摄类型": "遗迹全景", "拍摄角度": "45度斜角",
    "比例尺": "1:10", "存储位置": "/archives/photos/2024/遗迹全景/0875E.tif",
    "底片编号": "IMG-875E", "拍摄人": "摄影师P", "拍摄日期": "2024-12-02", "备注说明": "",
})
check("新副本 IMG-875E 登记成功", new_photo is not None, str(missing))
id_e = new_photo["id"]
photo_svc.verify_bytes(id_e, "档案员乙")
order3, msg = photo_svc.create_merge_order([id_c, id_e], "档案员甲")
check("C、E 合并单生成", order3 is not None and order3["status"] == "待审核", msg)
order3, msg = order_svc.run_action(order3["id"], "登记驳回")
check("处置单驳回为合并失败", order3 is not None and order3["status"] == "合并失败", msg)
check("驳回后 C 仍是可查的独立副本", photo_no("IMG-875C")["合并角色"] == "独立副本")
check("驳回后 E 仍是可查的独立副本", photo_no("IMG-875E")["合并角色"] == "独立副本")
check("驳回后取 C 正常", photo_svc.retrieve_image("IMG-875C")["ok"])
e_evidence_before = list(photo_no("IMG-875E")["来源证据"])
check("E 已有核验来源证据", any(e["动作"] == "字节核验" for e in e_evidence_before))
order4, msg = order_svc.run_action(order3["id"], "重办")
check("重办生成新处置单", order4 is not None and order4["status"] == "待审核"
      and order4["处置方式"] == "重办合并" and order4["处置单号"] != order3["处置单号"], msg)
check("重办后原失败单仍在", photo_no("IMG-875C") is not None
      and store.find("negative_merge_order", order3["id"])["status"] == "合并失败")
check("重办不丢已核验来源证据", photo_no("IMG-875E")["来源证据"] == e_evidence_before)
order4, msg = order_svc.run_action(order4["id"], "审核生效")
check("重办单审核生效", order4 is not None and order4["status"] == "已生效", msg)
check("重办生效后 E 并入 C", photo_no("IMG-875E")["合并角色"] == "已并入"
      and photo_no("IMG-875E")["主件编号"] == "IMG-875C")
check("重办后来源证据仍保留", any(e["动作"] == "字节核验" for e in photo_no("IMG-875E")["来源证据"]))

print("== 8. 主件转移：组内重定主件仍只留一个当前可用主件 ==")
# A 已补回字节，提交 A、B 重组并指定 A 为主件
order5, msg = photo_svc.create_merge_order([id_a, id_b], "档案员甲", master_no="IMG-875A")
check("A、B 重组单生成（A 已并入 B，可随组重定）", order5 is not None, msg)
order5, msg = order_svc.run_action(order5["id"], "审核生效")
check("重组生效，A 成为归档主件", order5 is not None and order5["status"] == "已生效"
      and photo_no("IMG-875A")["合并角色"] == "归档主件", msg)
check("B 转为已并入 A", photo_no("IMG-875B")["合并角色"] == "已并入"
      and photo_no("IMG-875B")["主件编号"] == "IMG-875A")
res = photo_svc.retrieve_image("IMG-875B")
check("旧 B 引用沿链取到 A", res["ok"] and res["master"]["底片编号"] == "IMG-875A", res.get("message"))
res = photo_svc.retrieve_image("IMG-875A-S1")
check("S1 经 B 中继取到 A（多跳链）", res["ok"] and res["master"]["底片编号"] == "IMG-875A"
      and len(res["trace"]) == 3, res.get("message"))
masters = [p for p in store.rows("photography_log")
           if p.get("拍摄对象") == "FEAT-0875" and p.get("拍摄角度") == "正上方"
           and p.get("比例尺") == "1:10" and p.get("合并角色") == "归档主件"]
check("重组后仍只有一个当前可用归档主件", len(masters) == 1
      and masters[0]["底片编号"] == "IMG-875A", str([m.get("底片编号") for m in masters]))

print()
if FAILURES:
    print(f"未通过 {len(FAILURES)} 项：")
    for item in FAILURES:
        print(f"  - {item}")
    sys.exit(1)
print(f"全部场景核验通过。")
