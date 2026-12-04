"""考古发掘资料管理系统 后端服务入口。

启动：uvicorn app.main:app --host 127.0.0.1 --port 8000
健康检查：GET /api/health
跨模块查询：GET /api/cross-ref/{module}/{id}, GET /api/link-chain/{module}/{id}, GET /api/module-stats/{module}
"""
from __future__ import annotations
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import ROUTERS
from app.schemas import (
    FeatureArchivePayload,
    MergePayload,
    PhotoOperatePayload,
    SupplementPayload,
)
from app.services import service_for
from app.store import store

app = FastAPI(title="考古发掘资料管理系统", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, object]:
    return {"ok": True, "app": settings.app_name, "modules": len(store.module_names())}


@app.get("/api/overview")
def overview() -> dict[str, object]:
    return store.overview()


# --- 跨模块数据链路 API ---


@app.get("/api/cross-ref/{module}/{entry_id}")
def cross_ref(
    module: str, entry_id: int, direction: str = "downstream"
) -> dict[str, Any]:
    """查询指定记录的上游/下游关联记录。direction=upstream|downstream"""
    svc = service_for(module)
    if svc is None:
        raise HTTPException(status_code=404, detail=f"未知模块：{module}")
    result = svc.cross_ref(entry_id, direction)
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail=result.get("message", "查询失败"))
    return result


@app.get("/api/link-chain/{module}/{entry_id}")
def link_chain(module: str, entry_id: int) -> dict[str, Any]:
    """构建从当前记录出发的完整数据链路。"""
    svc = service_for(module)
    if svc is None:
        raise HTTPException(status_code=404, detail=f"未知模块：{module}")
    result = svc.link_chain(entry_id)
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail=result.get("message", "链路构建失败"))
    return result


@app.get("/api/module-stats/{module}")
def module_stats(module: str) -> dict[str, Any]:
    """返回模块统计摘要（含跨模块引用计数）。"""
    svc = service_for(module)
    if svc is None:
        raise HTTPException(status_code=404, detail=f"未知模块：{module}")
    return svc.module_stats()


# --- 领域专用跨模块查询 ---


@app.get("/api/trench-grid")
def trench_grid(site_code: str = "") -> dict[str, Any]:
    """探方布局网格数据（供前端可视化）。"""
    svc = service_for("trench_layout")
    if svc is None:
        raise HTTPException(status_code=500, detail="探方服务未注册")
    return svc.generate_trench_grid(site_code)


@app.get("/api/stratum-profile")
def stratum_profile(trench_code: str = "") -> dict[str, Any]:
    """地层柱状图数据（供前端可视化）。"""
    svc = service_for("stratum_record")
    if svc is None:
        raise HTTPException(status_code=500, detail="地层服务未注册")
    return svc.stratum_profile(trench_code)


@app.get("/api/restoration-progress")
def restoration_progress() -> dict[str, Any]:
    """文物修复全局进度（供前端进度条可视化）。"""
    svc = service_for("restoration_record")
    if svc is None:
        raise HTTPException(status_code=500, detail="修复服务未注册")
    return svc.restoration_progress()


@app.get("/api/site-overview/{site_id}")
def site_complete_overview(site_id: int) -> dict[str, Any]:
    svc = service_for("site_register")
    if svc is None:
        raise HTTPException(status_code=500, detail="遗址服务未注册")
    return svc.site_complete_overview(site_id)


@app.get("/api/trench-overview/{trench_id}")
def trench_strata_overview(trench_id: int) -> dict[str, Any]:
    svc = service_for("trench_layout")
    if svc is None:
        raise HTTPException(status_code=500, detail="探方服务未注册")
    return svc.trench_strata_overview(trench_id)


@app.get("/api/artifact-lifecycle/{artifact_id}")
def artifact_lifecycle(artifact_id: int) -> dict[str, Any]:
    svc = service_for("artifact_register")
    if svc is None:
        raise HTTPException(status_code=500, detail="遗物服务未注册")
    return svc.artifact_lifecycle(artifact_id)


@app.get("/api/feature-media/{feature_id}")
def feature_media_overview(feature_id: int) -> dict[str, Any]:
    svc = service_for("feature_record")
    if svc is None:
        raise HTTPException(status_code=500, detail="遗迹服务未注册")
    return svc.feature_media_overview(feature_id)


# --- 底片合并处置：批量合并、取图、补传、核验、补回、案卷归档 ---


@app.post("/api/photography-merge")
def photography_merge(payload: MergePayload) -> dict[str, Any]:
    """批量合并底片副本，生成底片合并处置单（待审核）。"""
    svc = service_for("photography_log")
    if svc is None:
        raise HTTPException(status_code=500, detail="摄影服务未注册")
    order, message = svc.create_merge_order(
        payload.photo_ids, payload.operator, payload.master_no)
    return {"ok": order is not None, "message": message, "order": order}


@app.get("/api/photography-retrieve")
def photography_retrieve(number: str) -> dict[str, Any]:
    """取图：沿旧编号追到当前归档主件验证通过的字节。"""
    svc = service_for("photography_log")
    if svc is None:
        raise HTTPException(status_code=500, detail="摄影服务未注册")
    return svc.retrieve_image(number)


@app.post("/api/photography-supplement")
def photography_supplement(payload: SupplementPayload) -> dict[str, Any]:
    """外业补传扫描：登记同源新副本，不改动已审定影像。"""
    svc = service_for("photography_log")
    if svc is None:
        raise HTTPException(status_code=500, detail="摄影服务未注册")
    entry, message = svc.supplement_scan(payload.number, payload.values, payload.operator)
    return {"ok": entry is not None, "message": message, "entry": entry}


@app.post("/api/photography-verify")
def photography_verify(payload: PhotoOperatePayload) -> dict[str, Any]:
    """字节核验：补传或新登记副本核验通过后才能参与合并与取图。"""
    svc = service_for("photography_log")
    if svc is None:
        raise HTTPException(status_code=500, detail="摄影服务未注册")
    entry, message = svc.verify_bytes(payload.photo_id, payload.operator)
    return {"ok": entry is not None, "message": message, "entry": entry}


@app.post("/api/photography-replenish")
def photography_replenish(payload: PhotoOperatePayload) -> dict[str, Any]:
    """补回完整字节：仅限无法读取的原件，取自同源已核验补传。"""
    svc = service_for("photography_log")
    if svc is None:
        raise HTTPException(status_code=500, detail="摄影服务未注册")
    entry, message = svc.replenish_bytes(payload.photo_id, payload.operator)
    return {"ok": entry is not None, "message": message, "entry": entry}


@app.post("/api/feature-media/{feature_id}/archive")
def feature_media_archive(feature_id: int, payload: FeatureArchivePayload) -> dict[str, Any]:
    """从案卷办理归档：沿引用编号找到当前主件并推进到已归档。"""
    feat_svc = service_for("feature_record")
    photo_svc = service_for("photography_log")
    if feat_svc is None or photo_svc is None:
        raise HTTPException(status_code=500, detail="遗迹或摄影服务未注册")
    feature = feat_svc.get_entry(feature_id)
    if feature is None:
        raise HTTPException(status_code=404, detail=f"遗迹 {feature_id} 不存在或已归档")
    entry, message = photo_svc.archive_for_feature(
        str(feature.get("遗迹编号", "")), payload.number, payload.operator)
    return {"ok": entry is not None, "message": message, "entry": entry}


@app.get("/api/sample-dating/{sample_id}")
def sample_dating_pipeline(sample_id: int) -> dict[str, Any]:
    svc = service_for("soil_sample_tag")
    if svc is None:
        raise HTTPException(status_code=500, detail="土样服务未注册")
    return svc.sample_dating_pipeline(sample_id)


@app.get("/api/survey-binding/{survey_id}")
def survey_coordinate_binding(survey_id: int) -> dict[str, Any]:
    svc = service_for("survey_mapping")
    if svc is None:
        raise HTTPException(status_code=500, detail="测绘服务未注册")
    return svc.survey_coordinate_binding(survey_id)


@app.get("/api/journal-export")
def journal_report_export(trench_code: str = "") -> dict[str, Any]:
    svc = service_for("daily_journal")
    if svc is None:
        raise HTTPException(status_code=500, detail="日志服务未注册")
    return svc.journal_report_export(trench_code)


@app.get("/api/report-aggregation/{report_id}")
def report_aggregation(report_id: int) -> dict[str, Any]:
    svc = service_for("field_report")
    if svc is None:
        raise HTTPException(status_code=500, detail="报告服务未注册")
    return svc.report_aggregation(report_id)


@app.get("/api/env-alerts")
def env_alert_summary() -> dict[str, Any]:
    svc = service_for("conservation_env")
    if svc is None:
        raise HTTPException(status_code=500, detail="环境服务未注册")
    return svc.env_alert_summary()


@app.get("/api/paper-materials/{paper_id}")
def paper_research_materials(paper_id: int) -> dict[str, Any]:
    svc = service_for("academic_paper")
    if svc is None:
        raise HTTPException(status_code=500, detail="论文服务未注册")
    return svc.paper_research_materials(paper_id)


@app.get("/api/team-contribution/{team_id}")
def team_contribution_map(team_id: int) -> dict[str, Any]:
    svc = service_for("cooperation_team")
    if svc is None:
        raise HTTPException(status_code=500, detail="团队服务未注册")
    return svc.team_contribution_map(team_id)


@app.get("/api/outreach-sources/{outreach_id}")
def outreach_material_sources(outreach_id: int) -> dict[str, Any]:
    svc = service_for("public_outreach")
    if svc is None:
        raise HTTPException(status_code=500, detail="传播服务未注册")
    return svc.outreach_material_sources(outreach_id)


@app.get("/api/ceramic-matrix")
def typology_matrix() -> dict[str, Any]:
    svc = service_for("ceramic_typology")
    if svc is None:
        raise HTTPException(status_code=500, detail="陶器服务未注册")
    return svc.typology_matrix()


@app.get("/api/dating-summary")
def dating_summary() -> dict[str, Any]:
    svc = service_for("dating_test")
    if svc is None:
        raise HTTPException(status_code=500, detail="测年服务未注册")
    return svc.dating_summary()


# 资源路由含 /api/{module}，必须放在固定路径之后注册，
# 否则固定路径会被动态路径抢先匹配。
for module in ROUTERS:
    app.include_router(module.router)
