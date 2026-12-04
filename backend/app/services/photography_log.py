"""摄影记录 -- 遗物和遗迹的专业摄影档案管理。上游依赖遗迹或遗物。

底片合并处置：同一实际底片（同遗迹、同比例尺、同拍摄角度）的多条副本可发起
批量合并，生成底片合并处置单；审核生效后只保留一个当前可用归档主件，其余副本
标记「已并入」并记录主件编号，旧编号沿转承链仍可取到验证通过的字节。
外业补传登记为新副本，不得静默替换已审定影像；无法读取的原件可在同源补传
核验通过后补回完整字节。
"""
from __future__ import annotations

from datetime import date
from typing import Any

from app.services.base import BaseModuleService
from app.services.negative_merge_order import negative_key, next_order_no
from app.store import store

MERGE_MODULES = ["photography_log", "negative_merge_order"]


class PhotographyLogService(BaseModuleService):
    MODULE = "photography_log"
    ENTITY = "照片档案"
    LIST_FIELDS = ["拍摄对象", "拍摄类型", "拍摄角度", "比例尺", "存储位置", "底片编号", "拍摄人", "拍摄日期", "备注说明"]
    REQUIRED_FIELDS = ["拍摄对象", "拍摄类型", "拍摄角度"]
    STATUS_ORDER = ["待整理", "已整理", "已归档", "需重拍"]
    ACTION_RULES = {"整理归档": "已整理", "添加标注": "已归档", "申请重拍": "需重拍"}
    NEGATIVE_ACTIONS = []
    LINK_FIELD = "拍摄对象"
    LINK_TARGET = "feature_record"
    LINK_TARGET_FIELD = "遗迹编号"
    CROSS_CHECK = [
        {"actions": ["整理归档"], "module": "feature_record",
         "link_field": "拍摄对象", "target_field": "遗迹编号",
         "require_statuses": ["已记录", "已绘图"], "require_exists": True},
    ]

    # ---- 登记 ----

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        number = str(values.get("底片编号") or "").strip()
        if number and self._photo_by_number(number) is not None:
            return None, ["底片编号（与既有记录重复）"]
        entry, missing = super()._create_entry(values)
        if entry is None:
            return None, missing
        if not number:
            entry["底片编号"] = f"IMG-{entry['id']:04d}X"
        entry["字节核验"] = entry.get("字节核验") or "待核验"
        entry["合并角色"] = entry.get("合并角色") or "独立副本"
        entry["主件编号"] = entry.get("主件编号") or ""
        entry["同源编号"] = entry.get("同源编号") or ""
        entry["来源证据"] = entry.get("来源证据") or []
        return entry, []

    # ---- 底片编号检索 ----

    def _photo_by_number(self, number: str) -> dict[str, Any] | None:
        number = str(number)
        return next(
            (p for p in store.rows(self.MODULE) if str(p.get("底片编号", "")) == number),
            None,
        )

    # ---- 批量合并：生成底片合并处置单（待审核） ----

    def create_merge_order(
        self,
        photo_ids: list[int],
        operator: str,
        master_no: str = "",
        disposition: str = "合并转承",
    ) -> tuple[dict[str, Any] | None, str]:
        ids = list(dict.fromkeys(int(i) for i in photo_ids))
        if len(ids) < 2:
            return None, "批量合并至少需要两条底片副本"
        with store.edit_many(MERGE_MODULES):
            photos = [store.find(self.MODULE, i) for i in ids]
            absent = [str(i) for i, p in zip(ids, photos) if p is None]
            if absent:
                return None, f"照片档案 {'、'.join(absent)} 不存在或已归档"
            group = [p for p in photos if p is not None]
            if len({negative_key(p) for p in group}) > 1:
                return None, "不同遗迹、比例尺或拍摄角度的图片不得归为同一底片，即使文件名相同"
            numbers = [str(p.get("底片编号", "")) for p in group]
            for p in group:
                points_to = str(p.get("主件编号", ""))
                if p.get("合并角色") == "已并入" and points_to not in numbers:
                    return None, (
                        f"底片 {p.get('底片编号')} 已并入主件 {points_to}，"
                        "请以其主件所在底片组办理合并"
                    )
            masters = [p for p in group if p.get("合并角色") == "归档主件"]
            if len(masters) > 1:
                return None, "所选副本中存在多个归档主件，需人工核查后再合并"
            master_no = str(master_no or "").strip()
            if master_no:
                if master_no not in numbers:
                    return None, f"指定主件 {master_no} 不在合并副本内"
            elif masters:
                master_no = str(masters[0].get("底片编号", ""))
            else:
                # 默认取字节已核验的副本为主件，均未核验时取第一条
                verified = [p for p in group if p.get("字节核验") == "已核验"]
                master_no = str((verified[0] if verified else group[0]).get("底片编号", ""))
            rows = store.rows("negative_merge_order")
            order = {
                "id": max((int(o.get("id", 0)) for o in rows), default=0) + 1,
                "处置单号": next_order_no(),
                "遗迹编号": str(group[0].get("拍摄对象", "")),
                "合并副本": "、".join(numbers),
                "主件编号": master_no,
                "处置方式": disposition,
                "转承关系": "",
                "经办人": operator or "档案员",
                "处置日期": date.today().isoformat(),
                "备注说明": "批量合并待审核",
                "status": "待审核",
                "pending": True,
                "abnormal": False,
            }
            rows.append(order)
        return order, f"已生成底片合并处置单 {order['处置单号']}，待审核生效"

    # ---- 取图：沿旧编号追到当前归档主件已核验的字节 ----

    def retrieve_image(self, number: str) -> dict[str, Any]:
        number = str(number or "").strip()
        target = self._photo_by_number(number)
        if target is None:
            return {"ok": False, "message": f"底片 {number} 不存在", "trace": []}
        trace: list[dict[str, Any]] = []
        current = target
        visited: set[str] = set()
        while True:
            no = str(current.get("底片编号", ""))
            if no in visited:
                return {"ok": False, "message": "转承链存在循环，需人工核查", "trace": trace}
            visited.add(no)
            role = str(current.get("合并角色", "独立副本"))
            step = {
                "底片编号": no,
                "合并角色": role,
                "字节核验": current.get("字节核验", "待核验"),
            }
            if role == "已并入":
                master_no = str(current.get("主件编号", ""))
                step["说明"] = f"已并入主件 {master_no}，旧编号转承续用"
                trace.append(step)
                nxt = self._photo_by_number(master_no)
                if nxt is None:
                    return {"ok": False, "message": f"主件 {master_no} 缺失，转承链中断", "trace": trace}
                current = nxt
                continue
            step["说明"] = "当前可用归档主件" if role == "归档主件" else "独立副本（未合并），即为当前可用归档主件"
            trace.append(step)
            break
        if current.get("字节核验") != "已核验":
            return {
                "ok": False,
                "message": (
                    f"当前归档主件 {current.get('底片编号')} 字节{current.get('字节核验', '待核验')}，"
                    "未通过核验，不能取图"
                ),
                "trace": trace,
                "master": current,
            }
        return {
            "ok": True,
            "master": current,
            "trace": trace,
            "存储位置": current.get("存储位置", ""),
            "message": (
                f"底片 {number} 沿转承链取到当前归档主件 {current.get('底片编号')}"
                if len(trace) > 1
                else f"底片 {number} 即为当前可用归档主件"
            ),
        }

    # ---- 外业补传：登记同源新副本，不改动已审定影像 ----

    def supplement_scan(
        self,
        number: str,
        values: dict[str, Any],
        operator: str,
    ) -> tuple[dict[str, Any] | None, str]:
        number = str(number or "").strip()
        source = self._photo_by_number(number)
        if source is None:
            return None, f"底片 {number} 不存在，无法补传"
        location = str(values.get("存储位置", "") or "").strip()
        if not location:
            return None, "补传扫描缺少存储位置"
        with store.edit(self.MODULE):
            rows = store.rows(self.MODULE)
            seq = sum(1 for p in rows if str(p.get("同源编号", "")) == number) + 1
            entry = {
                "id": max((int(p.get("id", 0)) for p in rows), default=0) + 1,
                "拍摄对象": source.get("拍摄对象", ""),
                "拍摄类型": source.get("拍摄类型", ""),
                "拍摄角度": source.get("拍摄角度", ""),
                "比例尺": source.get("比例尺", ""),
                "存储位置": location,
                "底片编号": f"{number}-S{seq}",
                "拍摄人": operator or str(values.get("拍摄人", "") or "外业补报"),
                "拍摄日期": str(values.get("拍摄日期", "") or "") or date.today().isoformat(),
                "备注说明": f"外业补传扫描，同源底片 {number}；待核验后方可使用",
                "字节核验": "待核验",
                "合并角色": "独立副本",
                "主件编号": "",
                "同源编号": number,
                "来源证据": [{
                    "时间": date.today().isoformat(),
                    "动作": "补传登记",
                    "说明": f"外业补报 {number} 的底片扫描，登记为同源副本",
                }],
                "status": "待整理",
                "pending": True,
                "abnormal": False,
            }
            rows.append(entry)
        return entry, f"已登记补传扫描 {entry['底片编号']}，待核验；已审定影像不受影响"

    # ---- 字节核验 ----

    def verify_bytes(self, photo_id: int, operator: str) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            photo = store.find(self.MODULE, photo_id)
            if photo is None:
                return None, f"{self.ENTITY} {photo_id} 不存在或已归档"
            state = photo.get("字节核验", "待核验")
            if state == "已核验":
                return None, f"底片 {photo.get('底片编号')} 字节已核验，无需重复核验"
            if state == "无法读取":
                return None, f"底片 {photo.get('底片编号')} 无法读取，请先补回完整字节"
            photo["字节核验"] = "已核验"
            photo.setdefault("来源证据", []).append({
                "时间": date.today().isoformat(),
                "动作": "字节核验",
                "说明": f"{operator or '档案员'}核验字节通过",
            })
            return photo, f"底片 {photo.get('底片编号')} 字节核验通过"

    # ---- 补回完整字节：仅限未在用的原件，取自同源已核验补传 ----

    def replenish_bytes(self, photo_id: int, operator: str) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            photo = store.find(self.MODULE, photo_id)
            if photo is None:
                return None, f"{self.ENTITY} {photo_id} 不存在或已归档"
            number = str(photo.get("底片编号", ""))
            if photo.get("字节核验") == "已核验":
                return None, f"底片 {number} 已核验在用，补传不得静默替换已审定影像"
            sources = [
                p for p in store.rows(self.MODULE)
                if str(p.get("同源编号", "")) == number and p.get("字节核验") == "已核验"
            ]
            if not sources:
                return None, f"底片 {number} 没有已核验的同源补传扫描，无法补回字节"
            latest = sources[-1]
            photo["存储位置"] = latest.get("存储位置", "")
            photo["字节核验"] = "已核验"
            photo.setdefault("来源证据", []).append({
                "时间": date.today().isoformat(),
                "动作": "补回字节",
                "说明": f"由同源补传 {latest.get('底片编号')} 补回完整字节，{operator or '档案员'}确认",
            })
            return photo, f"底片 {number} 已补回完整字节并通过核验；合并角色不变"

    # ---- 从案卷办理归档：沿引用编号找到当前主件并推进到已归档 ----

    def archive_for_feature(
        self,
        feat_code: str,
        number: str,
        operator: str,
    ) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            resolution = self.retrieve_image(number)
            if not resolution.get("ok"):
                return None, resolution.get("message", "取图失败，无法归档")
            current = store.find(self.MODULE, resolution["master"]["id"])
            if current is None:
                return None, "归档主件缺失，无法归档"
            for action in ("整理归档", "添加标注"):
                if current.get("status") == "已归档":
                    break
                if action == "整理归档" and current.get("status") != "待整理":
                    continue
                if action == "添加标注" and current.get("status") != "已整理":
                    continue
                updated, message = self._run_action(int(current["id"]), action)
                if updated is None:
                    return None, message
                current = updated
            if current.get("status") != "已归档":
                return None, f"主件 {current.get('底片编号')} 当前状态为{current.get('status')}，不能归档"
            current.setdefault("来源证据", []).append({
                "时间": date.today().isoformat(),
                "动作": "案卷归档",
                "说明": f"案卷 {feat_code} 办理归档，{operator or '档案员'}经办",
            })
            return current, f"案卷 {feat_code} 引用 {number} 的归档主件 {current.get('底片编号')} 已归档"
