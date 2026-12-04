"""底片合并处置单 -- 同一实际底片多条副本的合并、转承与重办手续。

遗迹案卷取图和归档共用本处置单：审核生效后一张实际底片只保留一个当前可用
归档主件，其余副本标记「已并入」并记录主件编号，旧编号沿转承链续用；
驳回时各原件仍可查；重办生成新单，已核验的来源证据保留在各副本上不丢失。
"""
from __future__ import annotations

from datetime import date
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

PHOTO_MODULE = "photography_log"


def next_order_no() -> str:
    rows = store.rows("negative_merge_order")
    seq = 0
    for row in rows:
        no = str(row.get("处置单号", ""))
        if no.startswith("MRG-") and no[4:].isdigit():
            seq = max(seq, int(no[4:]))
    return f"MRG-{seq + 1:04d}"


def negative_key(photo: dict[str, Any]) -> tuple[str, str, str]:
    """同一实际底片的判定键：遗迹、比例尺、拍摄角度三者必须一致。"""
    return (
        str(photo.get("拍摄对象", "")),
        str(photo.get("比例尺", "")),
        str(photo.get("拍摄角度", "")),
    )


class NegativeMergeOrderService(BaseModuleService):
    MODULE = "negative_merge_order"
    ENTITY = "底片合并处置单"
    LIST_FIELDS = ["处置单号", "遗迹编号", "合并副本", "主件编号", "处置方式", "转承关系", "经办人", "处置日期", "备注说明"]
    REQUIRED_FIELDS = ["遗迹编号", "合并副本", "主件编号"]
    STATUS_ORDER = ["待审核", "已生效", "合并失败"]
    ACTION_RULES = {"审核生效": "已生效", "登记驳回": "合并失败", "重办": "待审核"}
    NEGATIVE_ACTIONS = ["登记驳回"]

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super()._create_entry(values)
        if entry is None:
            return None, missing
        if not str(entry.get("处置单号") or "").strip():
            entry["处置单号"] = next_order_no()
        if not str(entry.get("处置方式") or "").strip():
            entry["处置方式"] = "合并转承"
        if not str(entry.get("处置日期") or "").strip():
            entry["处置日期"] = date.today().isoformat()
        if not str(entry.get("转承关系") or "").strip():
            entry["转承关系"] = ""
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "审核生效":
            return self._approve(entry_id)
        if action == "登记驳回":
            return self._reject(entry_id)
        if action == "重办":
            return self._redo(entry_id)
        return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

    def _approve(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        """审核生效：办理转承，一张实际底片只留一个当前可用归档主件。"""
        with store.edit_many([self.MODULE, PHOTO_MODULE]):
            order = store.find(self.MODULE, entry_id)
            if order is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            if order.get("status") != "待审核":
                return None, f"处置单 {order.get('处置单号')} 当前状态为{order.get('status')}，不能审核生效"
            photos = {str(p.get("底片编号", "")): p for p in store.rows(PHOTO_MODULE)}
            numbers = [n.strip() for n in str(order.get("合并副本", "")).split("、") if n.strip()]
            missing = [n for n in numbers if n not in photos]
            if missing:
                return None, f"合并副本 {'、'.join(missing)} 已不存在，处置单无法生效"
            group = [photos[n] for n in numbers]
            if len({negative_key(p) for p in group}) > 1:
                return None, "不同遗迹、比例尺或拍摄角度的图片不得归为同一底片，即使文件名相同"
            master_no = str(order.get("主件编号", ""))
            if master_no not in numbers:
                return None, f"主件 {master_no} 不在合并副本内，处置单无法生效"
            for p in group:
                role = str(p.get("合并角色", "独立副本"))
                points_to = str(p.get("主件编号", ""))
                if role == "已并入" and points_to not in numbers:
                    return None, (
                        f"底片 {p.get('底片编号')} 已并入组外主件 {points_to}，"
                        "请以其主件所在底片组办理合并"
                    )
            # 同一实际底片在组外不得另有归档主件，保证只形成一个当前可用主件
            key = negative_key(group[0])
            outsiders = [
                str(p.get("底片编号", "")) for p in store.rows(PHOTO_MODULE)
                if str(p.get("底片编号", "")) not in numbers
                and p.get("合并角色") == "归档主件"
                and negative_key(p) == key
            ]
            if outsiders:
                return None, f"同一底片在组外已存在归档主件 {'、'.join(outsiders)}，需一并纳入合并"
            today = date.today().isoformat()
            transfers: list[str] = []
            for p in group:
                no = str(p.get("底片编号", ""))
                p.setdefault("来源证据", [])
                if no == master_no:
                    if p.get("合并角色") != "归档主件":
                        p["合并角色"] = "归档主件"
                        p["主件编号"] = ""
                        p["来源证据"].append({
                            "时间": today, "动作": "合并转承",
                            "说明": f"处置单 {order['处置单号']} 生效，定为归档主件",
                        })
                    continue
                p["合并角色"] = "已并入"
                p["主件编号"] = master_no
                p["来源证据"].append({
                    "时间": today, "动作": "合并转承",
                    "说明": f"处置单 {order['处置单号']} 生效，并入主件 {master_no}",
                })
                transfers.append(f"{no}→{master_no}")
            order["转承关系"] = "、".join(transfers)
            order["status"] = "已生效"
            order["pending"] = False
            order["abnormal"] = False
            order["处置日期"] = today
            order["备注说明"] = (
                f"合并生效：{len(transfers)} 条副本并入主件 {master_no}，旧编号沿转承链续用"
            )
            return order, f"处置单 {order['处置单号']} 已生效，主件 {master_no}，办理转承 {len(transfers)} 条"

    def _reject(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        """登记驳回：合并失败，各原件保持独立副本，仍可查询取图。"""
        with store.edit(self.MODULE):
            order = store.find(self.MODULE, entry_id)
            if order is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            if order.get("status") != "待审核":
                return None, f"处置单 {order.get('处置单号')} 当前状态为{order.get('status')}，不能驳回"
            order["status"] = "合并失败"
            order["pending"] = False
            order["abnormal"] = True
            order["处置日期"] = date.today().isoformat()
            order["备注说明"] = "合并驳回：各原件保持独立副本，仍可查询取图"
            return order, f"处置单 {order['处置单号']} 已驳回，各原件仍可查"

    def _redo(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        """重办：由失败的处置单生成新单，已核验来源证据保留在各副本。"""
        with store.edit(self.MODULE):
            order = store.find(self.MODULE, entry_id)
            if order is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            if order.get("status") != "合并失败":
                return None, f"处置单 {order.get('处置单号')} 当前状态为{order.get('status')}，仅合并失败可重办"
            rows = store.rows(self.MODULE)
            new_order = {
                "id": max((int(o.get("id", 0)) for o in rows), default=0) + 1,
                "处置单号": next_order_no(),
                "遗迹编号": order.get("遗迹编号", ""),
                "合并副本": order.get("合并副本", ""),
                "主件编号": order.get("主件编号", ""),
                "处置方式": "重办合并",
                "转承关系": "",
                "经办人": order.get("经办人", ""),
                "处置日期": date.today().isoformat(),
                "备注说明": f"重办自 {order.get('处置单号')}；各副本已核验的来源证据保留不丢",
                "status": "待审核",
                "pending": True,
                "abnormal": False,
            }
            rows.append(new_order)
            return new_order, f"已重办生成处置单 {new_order['处置单号']}，来源证据保留在各副本"
