"""遗迹发表服务：依据证据阅读凭据做发表校验，回执按原图解释长期保存。

混版（同一次图册读取碰到同一图号的两个稿号）是图册切换期的正常现象：
每条证据交付自身保证比例与稿号同版，发表校验通过资格结论识别
「仍有资格的旧引用」与「需要重新读图的在途请求」，而不是直接拒绝阅读。
"""
from __future__ import annotations

from datetime import datetime
from typing import Callable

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

# 遗迹状态
待发表 = "待发表"
校验中 = "校验中"
已发表 = "已发表"
需重新读图 = "需重新读图"


class EvidenceError(Exception):
    """证据读取相关错误基类。"""


class UnknownFigure(EvidenceError):
    """图号不在图册中。"""


class UnknownFeature(EvidenceError):
    """遗迹编号不存在。"""


class FeatureNotReady(EvidenceError):
    """遗迹当前状态不允许该操作。"""


class MissingEvidenceRead(EvidenceError):
    """发表前没有提供本次阅读凭据。"""


Clock = Callable[[], datetime]


class PublicationService:
    """遗迹记录的发表校验与回执管理。"""

    def __init__(self, atlas: DrawingAtlas, clock: Clock | None = None) -> None:
        self.atlas = atlas
        self._features: dict[str, FeatureRecord] = {}
        self._receipt_seq = 0
        self._clock = clock or datetime.now

    # ---- 遗迹登记 --------------------------------------------------------

    def register_feature(self, feature: FeatureRecord) -> None:
        if feature.引用图号 not in self.atlas.figure_numbers():
            raise UnknownFigure(
                f"遗迹 {feature.遗迹编号} 引用的图号 {feature.引用图号} 不在图册中"
            )
        self._features[feature.遗迹编号] = feature

    def feature_rows(self) -> list[dict[str, object]]:
        """遗迹记录按自己的行出具发表结果，图号按旧排序。"""
        ordered = sorted(
            self._features.values(),
            key=lambda item: (item.引用图号, item.遗迹编号),
        )
        return [feature.as_row() for feature in ordered]

    def get_feature(self, 遗迹编号: str) -> FeatureRecord:
        feature = self._features.get(遗迹编号)
        if feature is None:
            raise UnknownFeature(f"遗迹 {遗迹编号} 不存在")
        return feature

    # ---- 发表与在途请求 --------------------------------------------------

    def submit_pending(
        self, 遗迹编号: str, session: ReadingSession
    ) -> PendingRequest:
        """待校验遗迹依据本次阅读凭据发起在途发表请求。"""
        feature = self.get_feature(遗迹编号)
        read = self._latest_read(session, feature.引用图号)
        feature.状态 = 校验中
        feature.在途请求 = PendingRequest(
            遗迹编号=feature.遗迹编号,
            图号=read.图号,
            稿号=read.稿号,
            绘图比例=read.绘图比例,
            阅读凭据=read.阅读凭据,
            发起时间=self._now(),
        )
        return feature.在途请求

    def publish(
        self, 遗迹编号: str, session: ReadingSession
    ) -> PublicationReceipt:
        """用本次证据读取结果发表；取该图号最近一次同版交付出具回执。"""
        feature = self.get_feature(遗迹编号)
        if feature.状态 == 已发表:
            raise FeatureNotReady(
                f"遗迹 {遗迹编号} 已发表，旧回执仍按原图解释，不能重复发表"
            )
        read = self._latest_read(session, feature.引用图号)
        receipt = self._build_receipt(feature, read)
        feature.状态 = 已发表
        feature.回执 = receipt
        feature.在途请求 = None
        return receipt

    def recheck_receipt(self, 遗迹编号: str) -> PublicationReceipt:
        """复核已发表旧回执：重新查询不得改写回执，仍按原图解释。"""
        feature = self.get_feature(遗迹编号)
        if feature.回执 is None:
            raise FeatureNotReady(f"遗迹 {遗迹编号} 尚无发表回执")
        return feature.回执

    # ---- 发表校验 --------------------------------------------------------

    def validate(
        self, 遗迹编号: str, session: ReadingSession
    ) -> PublicationCheck:
        """依据此次阅读凭据识别仍有资格的旧引用，或需要重新读图的在途请求。"""
        feature = self.get_feature(遗迹编号)
        read = self._latest_read(session, feature.引用图号)
        current = self.atlas.current_version(feature.引用图号)

        if feature.状态 == 已发表 and feature.回执 is not None:
            # 已发表旧引用：回执所依稿号仍存在（含归档）即仍有资格复核。
            合格 = self.atlas.has_manuscript(read.图号, feature.回执.稿号)
            结论 = (
                "旧引用仍有资格，回执按原图解释复核"
                if 合格
                else "回执所依原稿已不可读，需要重新读图"
            )
            return PublicationCheck(
                遗迹编号=feature.遗迹编号,
                合格=合格,
                结论=结论,
                图号=feature.引用图号,
                本次稿号=read.稿号,
                本次比例=read.绘图比例,
                引用稿号=feature.回执.稿号,
                阅读凭据=read.阅读凭据,
            )

        pending = feature.在途请求
        if pending is None:
            return PublicationCheck(
                遗迹编号=feature.遗迹编号,
                合格=False,
                结论="没有在途发表请求，需先发起发表",
                图号=feature.引用图号,
                本次稿号=read.稿号,
                本次比例=read.绘图比例,
                引用稿号=None,
                阅读凭据=read.阅读凭据,
            )

        # 在途请求：本次读到的稿号与请求稿号同版才有资格；换版后需重新读图。
        合格 = read.稿号 == pending.稿号 and read.稿号 == current.稿号
        if not 合格 and feature.状态 != 需重新读图:
            feature.状态 = 需重新读图
        结论 = (
            "在途请求与本次阅读同版，仍有资格发表"
            if 合格
            else "图册已切换新版，在途请求需要重新读图"
        )
        return PublicationCheck(
            遗迹编号=feature.遗迹编号,
            合格=合格,
            结论=结论,
            图号=feature.引用图号,
            本次稿号=read.稿号,
            本次比例=read.绘图比例,
            引用稿号=pending.稿号,
            阅读凭据=read.阅读凭据,
        )

    # ---- R6 编排 ---------------------------------------------------------

    def r6_publish(
        self,
        遗迹编号: str,
        新版: DrawingVersion | None = None,
    ) -> R6PublicationResult:
        """R6 流程：先读图号、推新版并读比例，再用这次读取结果发表。

        两次读取落在同一次图册阅读中：每条证据交付的比例和稿号各自同版；
        若新版与当前稿同版则替换不发生，但仍重新读取一次比例。
        """
        feature = self.get_feature(遗迹编号)
        图号 = feature.引用图号

        session = self.atlas.open_session()
        首读 = session.read_current(图号)
        旧稿号 = 首读.稿号

        替换发生 = False
        if 新版 is not None:
            if 新版.图号 != 图号:
                raise ValueError("新版图号必须与遗迹引用图号一致")
            if 新版.稿号 != 旧稿号:
                self.atlas.replace_current(图号, 新版)
                替换发生 = True

        # 推新版后再读比例；同版时这一读与首读稿号一致，不产生变化。
        再读 = session.read_current(图号)

        receipt = self.publish(遗迹编号, session)
        return R6PublicationResult(
            遗迹编号=遗迹编号,
            图号=图号,
            替换发生=替换发生,
            旧稿号=旧稿号,
            新版稿号=再读.稿号,
            新版比例=再读.绘图比例,
            阅读凭据=session.阅读凭据,
            发表合格=True,
            回执号=receipt.回执号,
            回执=receipt,
            证据行=session.rows(),
        )

    # ---- 整本档案的旧方式检查 --------------------------------------------

    def archive_review(self, session: ReadingSession) -> dict[str, object]:
        """按旧方式查询整本档案，检查混版、旧回执复核与待校验遗迹去向。"""
        session.read_full_archive()
        待校验 = [
            feature
            for feature in self._features.values()
            if feature.状态 in (待发表, 校验中, 需重新读图)
        ]
        return {
            "图号排序": self.atlas.figure_numbers(),
            "同次阅读混版": session.is_mixed(),
            "混版图号": session.mixed_figures(),
            "图册内并存版本图号": self.atlas.mixed_figures(),
            "档案行": [read.as_row() for read in session.读取记录],
            "可复核旧回执": sorted(
                feature.回执.回执号
                for feature in self._features.values()
                if feature.状态 == 已发表
                and feature.回执 is not None
                and self.atlas.has_manuscript(
                    feature.引用图号, feature.回执.稿号
                )
            ),
            "待校验遗迹": [
                {
                    "遗迹编号": feature.遗迹编号,
                    "图号": feature.引用图号,
                    "状态": feature.状态,
                    "在途稿号": (
                        feature.在途请求.稿号 if feature.在途请求 else None
                    ),
                    "当前稿号": self.atlas.current_version(
                        feature.引用图号
                    ).稿号,
                }
                for feature in sorted(待校验, key=lambda item: item.遗迹编号)
            ],
        }

    # ---- 内部辅助 --------------------------------------------------------

    def _latest_read(
        self, session: ReadingSession, 图号: str
    ) -> EvidenceRead:
        if not session.读取记录:
            raise MissingEvidenceRead("尚未读取图册，不能发起发表校验")
        相关 = [read for read in session.读取记录 if read.图号 == 图号]
        if not 相关:
            raise MissingEvidenceRead(f"本次阅读未覆盖图号 {图号}")
        # 每条交付自身同版；取该图号最近一次阅读作为此次读取结果。
        return 相关[-1]

    def _build_receipt(
        self, feature: FeatureRecord, read: EvidenceRead
    ) -> PublicationReceipt:
        return PublicationReceipt(
            回执号=f"RCP-{self._next_receipt_seq():04d}",
            遗迹编号=feature.遗迹编号,
            图号=read.图号,
            稿号=read.稿号,
            绘图比例=read.绘图比例,
            出处=read.出处,
            原稿解释=read.原稿解释,
            阅读凭据=read.阅读凭据,
            发表时间=self._now(),
        )

    def _next_receipt_seq(self) -> int:
        """从现存回执（含外部预置回执）推导下一个序号，避免重号。"""
        max_seed = self._receipt_seq
        for feature in self._features.values():
            if feature.回执 is None:
                continue
            号 = feature.回执.回执号
            if 号.startswith("RCP-"):
                try:
                    max_seed = max(max_seed, int(号.removeprefix("RCP-")))
                except ValueError:
                    continue
        self._receipt_seq = max_seed + 1
        return self._receipt_seq

    def _now(self) -> str:
        return self._clock().isoformat(timespec="seconds")


# 便于测试构造隔离的演示数据。
def fresh_services(
    clock: Clock | None = None,
) -> tuple[DrawingAtlas, PublicationService]:
    atlas = DrawingAtlas()
    return atlas, PublicationService(atlas, clock=clock)
