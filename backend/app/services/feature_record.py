"""遗迹记录 -- 发掘中揭露的遗迹现象记录。上游依赖探方，下游供摄影和绘图引用。

案卷取图与归档共用底片合并处置单：案卷引用的旧底片编号沿转承链解析到
当前归档主件，处置结果随案卷可查。
"""
from __future__ import annotations
from typing import Any
from app.services.base import BaseModuleService, _get_service
from app.store import store


class FeatureRecordService(BaseModuleService):
    MODULE = "feature_record"
    ENTITY = "遗迹档案"
    LIST_FIELDS = ["遗迹编号", "所属探方", "遗迹类型", "开口层位", "打破关系", "记录人", "记录日期", "备注说明"]
    REQUIRED_FIELDS = ["遗迹编号", "所属探方", "遗迹类型"]
    STATUS_ORDER = ["待记录", "已记录", "已绘图", "已发表"]
    ACTION_RULES = {"确认遗迹": "已记录", "完成绘图": "已绘图", "发表记录": "已发表"}
    NEGATIVE_ACTIONS = []
    LINK_FIELD = "所属探方"
    LINK_TARGET = "trench_layout"
    LINK_TARGET_FIELD = "探方编号"
    CROSS_CHECK = [
        {"actions": ["确认遗迹"], "module": "trench_layout",
         "link_field": "所属探方", "target_field": "探方编号",
         "require_statuses": ["已布设", "发掘中"], "require_exists": True},
    ]

    def feature_media_overview(self, feature_id: int) -> dict[str, Any]:
        """遗迹媒体档案概览：关联摄影和绘图，并解析案卷引用照片的转承与处置结果。"""
        entry = store.find(self.MODULE, feature_id)
        if entry is None:
            return {"ok": False, "message": f"遗迹 {feature_id} 不存在"}
        feat_code = entry.get("遗迹编号", "")
        photos = [r for r in store.rows("photography_log")
                  if str(r.get("拍摄对象", "")) == feat_code]
        drawings = [r for r in store.rows("drawing_archive")
                    if str(r.get("绘图对象", "")) == feat_code]
        photo_svc = _get_service("photography_log")
        references = []
        referenced = [
            no.strip()
            for no in str(entry.get("引用照片", "") or "").replace("，", "、").split("、")
            if no.strip()
        ]
        for no in referenced:
            resolution = photo_svc.retrieve_image(no) if photo_svc else {"ok": False}
            master = resolution.get("master") or {}
            references.append({
                "编号": no,
                "可取图": bool(resolution.get("ok")),
                "主件编号": master.get("底片编号", ""),
                "字节核验": master.get("字节核验", ""),
                "存储位置": resolution.get("存储位置", ""),
                "trace": resolution.get("trace", []),
                "message": resolution.get("message", ""),
            })
        known_numbers = set(referenced) | {str(p.get("底片编号", "")) for p in photos}
        dispositions = [
            {
                "id": o.get("id"),
                "处置单号": o.get("处置单号"),
                "合并副本": o.get("合并副本"),
                "主件编号": o.get("主件编号"),
                "处置方式": o.get("处置方式"),
                "转承关系": o.get("转承关系", ""),
                "经办人": o.get("经办人"),
                "处置日期": o.get("处置日期"),
                "status": o.get("status"),
            }
            for o in store.rows("negative_merge_order")
            if str(o.get("遗迹编号", "")) == feat_code
            or any(no and no in str(o.get("合并副本", "")) for no in known_numbers)
        ]
        return {
            "ok": True, "feature": entry,
            "references": references,
            "photos": [{"id": p["id"], "底片编号": p.get("底片编号"),
                        "type": p.get("拍摄类型"), "angle": p.get("拍摄角度"),
                        "scale": p.get("比例尺"),
                        "合并角色": p.get("合并角色", "独立副本"),
                        "主件编号": p.get("主件编号", ""),
                        "字节核验": p.get("字节核验", "待核验"),
                        "date": p.get("拍摄日期"), "status": p.get("status")}
                       for p in photos],
            "drawings": [{"id": d["id"], "type": d.get("绘图类型"), "scale": d.get("绘图比例"),
                          "date": d.get("绘图日期"), "status": d.get("status")}
                         for d in drawings],
            "dispositions": dispositions,
            "full_documented": len(photos) >= 2 and len(drawings) >= 1,
        }