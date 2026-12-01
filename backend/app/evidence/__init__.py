"""证据读取领域：图册版本、同版阅读凭据、遗迹发表校验与回执。

业务背景（与需求用语对应）：

- 图册（DrawingAtlas）是取数口，绘图档案的图号、比例、出处和原稿解释
  统一从这里读取，绘图档案与遗迹记录共享同一份证据读取能力。
- 同一图号可存在多个稿号版本；一次证据读取（ReadingSession）交付的
  比例和稿号必须来自同一个版本，混版可被显式识别。
- 遗迹记录依据阅读凭据发起发表校验：已发表的旧回执按原图解释保存，
  在途请求在图册换版后需要重新读图；已归档旧稿在切换期间仍可读取。
"""
from __future__ import annotations

from app.evidence.atlas import DrawingAtlas, ReadingSession
from app.evidence.models import (
    DrawingVersion,
    EvidenceRead,
    FeatureRecord,
    PendingRequest,
    PublicationCheck,
    PublicationReceipt,
    R6PublicationResult,
)
from app.evidence.publication import (
    EvidenceError,
    FeatureNotReady,
    MissingEvidenceRead,
    PublicationService,
    UnknownFeature,
    UnknownFigure,
)
from app.evidence.repository import atlas, publication_service

__all__ = [
    "DrawingAtlas",
    "ReadingSession",
    "DrawingVersion",
    "EvidenceRead",
    "FeatureRecord",
    "PendingRequest",
    "PublicationCheck",
    "PublicationReceipt",
    "R6PublicationResult",
    "EvidenceError",
    "FeatureNotReady",
    "MissingEvidenceRead",
    "PublicationService",
    "UnknownFeature",
    "UnknownFigure",
    "atlas",
    "publication_service",
]
