"""证据读取路由：图册版本、同版阅读凭据、遗迹发表校验与 R6 编排。

这些接口与原有通用资源路由并列，不改变任何现有查询的输入输出和排序：
图号列表沿用字典序（旧图号排序），绘图档案与遗迹记录都以普通行返回。
路径参数使用 ASCII 名（Starlette 路径转换器不接受中文参数名），
请求体与响应体仍保持中文字段。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.evidence.models import DrawingVersion, FeatureRecord
from app.evidence.publication import (
    EvidenceError,
    FeatureNotReady,
    MissingEvidenceRead,
    UnknownFeature,
    UnknownFigure,
)
from app.evidence.repository import atlas, publication_service

router = APIRouter(prefix="/api/evidence", tags=["证据读取"])


# ---- 请求契约 -------------------------------------------------------------


class VersionPayload(BaseModel):
    稿号: str
    绘图比例: str
    出处: str = ""
    原稿解释: str = ""
    已归档: bool = False


class ReplacePayload(BaseModel):
    新版: VersionPayload


class ManuscriptPayload(BaseModel):
    稿号: str


class SessionPayload(BaseModel):
    读全册: bool = False


class FeaturePayload(BaseModel):
    所属探方: str
    遗迹类型: str
    引用图号: str


class CredentialPayload(BaseModel):
    阅读凭据: str = Field(description="本次图册阅读的会话凭据，如 READ-0001")


class R6Payload(BaseModel):
    新版: VersionPayload | None = None


# ---- 会话与错误辅助 -------------------------------------------------------

# 演示期内会话保存在内存；凭据即会话身份，混版检测依赖同一会话的读取序列。
_SESSIONS: dict[str, Any] = {}


def _track(session) -> None:
    _SESSIONS[session.阅读凭据] = session


def _require_session(credential: str):
    session = _SESSIONS.get(credential)
    if session is None:
        raise HTTPException(
            status_code=404, detail=f"阅读凭据 {credential} 不存在或已过期"
        )
    return session


def _guard(call):
    try:
        return call()
    except UnknownFigure as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except UnknownFeature as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FeatureNotReady as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except MissingEvidenceRead as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EvidenceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _version_from(图号: str, payload: VersionPayload) -> DrawingVersion:
    return DrawingVersion(
        图号=图号,
        稿号=payload.稿号,
        绘图比例=payload.绘图比例,
        出处=payload.出处,
        原稿解释=payload.原稿解释,
        已归档=payload.已归档,
    )


# ---- 图册查询 -------------------------------------------------------------


@router.get("/figures")
def list_figures() -> dict[str, Any]:
    """旧图号排序的图号清单与整本档案普通行。"""
    return {
        "图号排序": atlas.figure_numbers(),
        "并存版本图号": atlas.mixed_figures(),
        "档案行": atlas.full_archive_rows(),
    }


@router.get("/figures/{figure_no}")
def get_figure(figure_no: str) -> dict[str, Any]:
    def action():
        return {
            "图号": figure_no,
            "当前稿": atlas.current_version(figure_no).as_row(),
            "全部稿号": [row.as_row() for row in atlas.versions_of(figure_no)],
        }

    return _guard(action)


@router.post("/figures/{figure_no}/replace")
def replace_figure(figure_no: str, payload: ReplacePayload) -> dict[str, Any]:
    """档案员用另一比例的新版替换当前稿，旧稿归档但仍可读。"""

    def action():
        if payload.新版.稿号 and atlas.has_manuscript(
            figure_no, payload.新版.稿号
        ):
            raise HTTPException(
                status_code=409,
                detail=f"图号 {figure_no} 已存在稿号 {payload.新版.稿号}",
            )
        归档旧稿 = atlas.replace_current(
            figure_no, _version_from(figure_no, payload.新版)
        )
        return {
            "ok": True,
            "图号": figure_no,
            "归档旧稿": 归档旧稿.as_row(),
            "当前稿": atlas.current_version(figure_no).as_row(),
        }

    return _guard(action)


# ---- 证据读取会话 ---------------------------------------------------------


@router.post("/sessions")
def open_session(payload: SessionPayload) -> dict[str, Any]:
    session = atlas.open_session()
    _track(session)
    if payload.读全册:
        session.read_full_archive()
    return {
        "阅读凭据": session.阅读凭据,
        "混版": session.is_mixed(),
        "混版图号": session.mixed_figures(),
        "证据行": session.rows(),
    }


@router.post("/sessions/{credential}/figures/{figure_no}/read")
def read_current(credential: str, figure_no: str) -> dict[str, Any]:
    session = _require_session(credential)

    def action():
        read = session.read_current(figure_no)
        return {
            "证据": read.as_row(),
            "混版": session.is_mixed(),
            "混版图号": session.mixed_figures(),
        }

    return _guard(action)


@router.post("/sessions/{credential}/figures/{figure_no}/manuscript")
def read_manuscript(
    credential: str, figure_no: str, payload: ManuscriptPayload
) -> dict[str, Any]:
    session = _require_session(credential)

    def action():
        read = session.read_manuscript(figure_no, payload.稿号)
        return {
            "证据": read.as_row(),
            "混版": session.is_mixed(),
            "混版图号": session.mixed_figures(),
        }

    return _guard(action)


@router.get("/sessions/{credential}")
def get_session(credential: str) -> dict[str, Any]:
    session = _require_session(credential)
    return {
        "阅读凭据": session.阅读凭据,
        "混版": session.is_mixed(),
        "混版图号": session.mixed_figures(),
        "证据行": session.rows(),
    }


# ---- 遗迹记录与发表 -------------------------------------------------------


@router.get("/features")
def list_features() -> dict[str, Any]:
    """遗迹记录按自己的行出具发表结果。"""
    return {"items": publication_service.feature_rows()}


@router.post("/features")
def register_feature(payload: FeaturePayload) -> dict[str, Any]:
    def action():
        序号 = len(publication_service.feature_rows()) + 1
        feature = FeatureRecord(
            遗迹编号=f"FEAT-{序号:03d}",
            所属探方=payload.所属探方,
            遗迹类型=payload.遗迹类型,
            引用图号=payload.引用图号,
        )
        publication_service.register_feature(feature)
        return {"ok": True, "entry": feature.as_row()}

    return _guard(action)


@router.post("/features/{feature_id}/pending")
def submit_pending(feature_id: str, payload: CredentialPayload) -> dict[str, Any]:
    session = _require_session(payload.阅读凭据)

    def action():
        pending = publication_service.submit_pending(feature_id, session)
        return {
            "ok": True,
            "message": "在途发表请求已登记",
            "在途请求": pending.as_row(),
            "entry": publication_service.get_feature(feature_id).as_row(),
        }

    return _guard(action)


@router.post("/features/{feature_id}/publish")
def publish_feature(feature_id: str, payload: CredentialPayload) -> dict[str, Any]:
    session = _require_session(payload.阅读凭据)

    def action():
        receipt = publication_service.publish(feature_id, session)
        return {
            "ok": True,
            "message": "遗迹已发表",
            "回执": receipt.as_row(),
            "entry": publication_service.get_feature(feature_id).as_row(),
        }

    return _guard(action)


@router.post("/features/{feature_id}/validate")
def validate_feature(feature_id: str, payload: CredentialPayload) -> dict[str, Any]:
    session = _require_session(payload.阅读凭据)

    def action():
        check = publication_service.validate(feature_id, session)
        return {"ok": True, "校验": check.as_row()}

    return _guard(action)


@router.get("/features/{feature_id}/receipt")
def recheck_receipt(feature_id: str) -> dict[str, Any]:
    def action():
        receipt = publication_service.recheck_receipt(feature_id)
        return {"ok": True, "回执": receipt.as_row()}

    return _guard(action)


# ---- R6 编排与整本检查 ----------------------------------------------------


@router.post("/r6/{feature_id}/publish")
def r6_publish(feature_id: str, payload: R6Payload) -> dict[str, Any]:
    """R6：先读图号、推新版并读比例，再用这次读取结果发表。"""

    def action():
        新版 = None
        if payload.新版 is not None:
            图号 = publication_service.get_feature(feature_id).引用图号
            新版 = _version_from(图号, payload.新版)
        result = publication_service.r6_publish(feature_id, 新版)
        return {"ok": True, "result": result.as_row()}

    return _guard(action)


@router.post("/archive-review")
def archive_review(payload: SessionPayload) -> dict[str, Any]:
    """按旧方式查询整本档案：混版、旧回执复核与待校验遗迹去向。"""
    session = atlas.open_session()
    _track(session)
    review = publication_service.archive_review(session)
    review["阅读凭据"] = session.阅读凭据
    return review
