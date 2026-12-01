"""证据读取演示数据与共享服务实例。

场景设计（R6 原图比例 1:20，档案员正用另一比例的新版替换）：

- R6：原图 G1（1:20），新版 G2（1:10）；FEAT-R6 待发表。
- R9：原图 G1（1:50）已被 G2（1:25）替换，G1 已归档仍可读；
  FEAT-OLD 已发表回执保留 1:50 的原图解释，FEAT-FLY 持有指向 G1 的在途请求。
- R3：只有一版，FEAT-OK 的在途请求与当前稿同版，校验应仍有资格。
"""
from __future__ import annotations

from app.evidence.atlas import DrawingAtlas
from app.evidence.models import DrawingVersion, FeatureRecord
from app.evidence.publication import PublicationService, 校验中, 已发表, 待发表


def build_demo_services() -> tuple[DrawingAtlas, PublicationService]:
    atlas = DrawingAtlas()

    # R6：当前仍是 1:20 原图，新版 1:10 由档案员在流程中推入。
    atlas.register(DrawingVersion(
        图号="R6", 稿号="G1", 绘图比例="1:20",
        出处="图册甲/R6/G1", 原稿解释="R6 原图（1:20）遗迹平面边界",
    ))

    # R9：换版已发生，旧稿归档但仍可读取。
    atlas.register(DrawingVersion(
        图号="R9", 稿号="G1", 绘图比例="1:50",
        出处="图册甲/R9/G1", 原稿解释="R9 原图（1:50）灰坑轮廓",
        已归档=True,
    ))
    atlas.register(DrawingVersion(
        图号="R9", 稿号="G2", 绘图比例="1:25",
        出处="图册甲/R9/G2", 原稿解释="R9 新版（1:25）灰坑轮廓修订",
    ))

    # R3：单一稿号，无换版。
    atlas.register(DrawingVersion(
        图号="R3", 稿号="G1", 绘图比例="1:100",
        出处="图册乙/R3/G1", 原稿解释="R3 房址柱洞分布图",
    ))

    service = PublicationService(atlas)

    feat_r6 = FeatureRecord(
        遗迹编号="FEAT-R6", 所属探方="T01", 遗迹类型="房址",
        引用图号="R6", 状态=待发表,
    )
    feat_old = FeatureRecord(
        遗迹编号="FEAT-OLD", 所属探方="T02", 遗迹类型="灰坑",
        引用图号="R9", 状态=已发表,
    )
    feat_fly = FeatureRecord(
        遗迹编号="FEAT-FLY", 所属探方="T02", 遗迹类型="灰坑",
        引用图号="R9", 状态=校验中,
    )
    feat_ok = FeatureRecord(
        遗迹编号="FEAT-OK", 所属探方="T03", 遗迹类型="柱洞",
        引用图号="R3", 状态=校验中,
    )
    for feature in (feat_r6, feat_old, feat_fly, feat_ok):
        service.register_feature(feature)

    # 已发表旧回执：按换版前的 R9/G1（1:50）原图解释保存。
    from app.evidence.models import PublicationReceipt

    feat_old.回执 = PublicationReceipt(
        回执号="RCP-0001",
        遗迹编号="FEAT-OLD",
        图号="R9",
        稿号="G1",
        绘图比例="1:50",
        出处="图册甲/R9/G1",
        原稿解释="R9 原图（1:50）灰坑轮廓",
        阅读凭据="READ-SEED",
        发表时间="2026-11-01T09:00:00",
    )

    # 在途请求：FEAT-FLY 引用已被替换的 G1；FEAT-OK 引用仍为当前稿。
    from app.evidence.models import PendingRequest

    feat_fly.在途请求 = PendingRequest(
        遗迹编号="FEAT-FLY", 图号="R9", 稿号="G1", 绘图比例="1:50",
        阅读凭据="READ-SEED", 发起时间="2026-11-02T10:00:00",
    )
    feat_ok.在途请求 = PendingRequest(
        遗迹编号="FEAT-OK", 图号="R3", 稿号="G1", 绘图比例="1:100",
        阅读凭据="READ-SEED", 发起时间="2026-11-02T11:00:00",
    )

    return atlas, service


atlas, publication_service = build_demo_services()
