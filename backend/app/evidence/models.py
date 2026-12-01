"""证据读取领域的值对象：图版、证据行、发表回执与校验结论。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class DrawingVersion:
    """同一图号下的一个稿号版本（新版或已归档旧稿）。"""

    图号: str
    稿号: str
    绘图比例: str
    出处: str
    原稿解释: str
    已归档: bool = False

    def as_row(self) -> dict[str, Any]:
        """按普通行返回，绘图比例与出处都是行内字段，不做特殊嵌套。"""
        return {
            "图号": self.图号,
            "稿号": self.稿号,
            "绘图比例": self.绘图比例,
            "出处": self.出处,
            "原稿解释": self.原稿解释,
            "已归档": self.已归档,
        }


@dataclass(frozen=True)
class EvidenceRead:
    """一次证据读取交付的凭据；比例和稿号保证同版。"""

    图号: str
    稿号: str
    绘图比例: str
    出处: str
    原稿解释: str
    版本已归档: bool
    阅读序号: int
    阅读凭据: str

    @classmethod
    def from_version(
        cls, version: DrawingVersion, 阅读序号: int, 阅读凭据: str
    ) -> "EvidenceRead":
        return cls(
            图号=version.图号,
            稿号=version.稿号,
            绘图比例=version.绘图比例,
            出处=version.出处,
            原稿解释=version.原稿解释,
            版本已归档=version.已归档,
            阅读序号=阅读序号,
            阅读凭据=阅读凭据,
        )

    def as_row(self) -> dict[str, Any]:
        return {
            "图号": self.图号,
            "稿号": self.稿号,
            "绘图比例": self.绘图比例,
            "出处": self.出处,
            "原稿解释": self.原稿解释,
            "版本已归档": self.版本已归档,
            "阅读序号": self.阅读序号,
            "阅读凭据": self.阅读凭据,
        }


@dataclass
class PublicationReceipt:
    """遗迹已发表回执；保存的是发表当时实际读到的图版解释。"""

    回执号: str
    遗迹编号: str
    图号: str
    稿号: str
    绘图比例: str
    出处: str
    原稿解释: str
    阅读凭据: str
    发表时间: str

    def as_row(self) -> dict[str, Any]:
        return {
            "回执号": self.回执号,
            "遗迹编号": self.遗迹编号,
            "图号": self.图号,
            "稿号": self.稿号,
            "绘图比例": self.绘图比例,
            "出处": self.出处,
            "原稿解释": self.原稿解释,
            "阅读凭据": self.阅读凭据,
            "发表时间": self.发表时间,
        }


@dataclass
class PendingRequest:
    """待校验的在途发表请求，记录发起时使用的阅读凭据。"""

    遗迹编号: str
    图号: str
    稿号: str
    绘图比例: str
    阅读凭据: str
    发起时间: str

    def as_row(self) -> dict[str, Any]:
        return {
            "遗迹编号": self.遗迹编号,
            "图号": self.图号,
            "稿号": self.稿号,
            "绘图比例": self.绘图比例,
            "阅读凭据": self.阅读凭据,
            "发起时间": self.发起时间,
        }


@dataclass
class FeatureRecord:
    """遗迹记录：发表结果按遗迹自己的行出具。"""

    遗迹编号: str
    所属探方: str
    遗迹类型: str
    引用图号: str
    状态: str = "待发表"
    回执: PublicationReceipt | None = None
    在途请求: PendingRequest | None = None

    def as_row(self) -> dict[str, Any]:
        row = {
            "遗迹编号": self.遗迹编号,
            "所属探方": self.所属探方,
            "遗迹类型": self.遗迹类型,
            "引用图号": self.引用图号,
            "状态": self.状态,
            "回执": self.回执.as_row() if self.回执 else None,
            "在途请求": self.在途请求.as_row() if self.在途请求 else None,
        }
        return row


@dataclass(frozen=True)
class PublicationCheck:
    """遗迹发表校验结论，依据本次阅读凭据判定资格。"""

    遗迹编号: str
    合格: bool
    结论: str
    图号: str
    本次稿号: str | None = None
    本次比例: str | None = None
    引用稿号: str | None = None
    阅读凭据: str | None = None

    def as_row(self) -> dict[str, Any]:
        return {
            "遗迹编号": self.遗迹编号,
            "合格": self.合格,
            "结论": self.结论,
            "图号": self.图号,
            "本次稿号": self.本次稿号,
            "本次比例": self.本次比例,
            "引用稿号": self.引用稿号,
            "阅读凭据": self.阅读凭据,
        }


@dataclass(frozen=True)
class R6PublicationResult:
    """R6「先读图号、推新版、读比例，再发表」一次编排的交付。"""

    遗迹编号: str
    图号: str
    替换发生: bool
    旧稿号: str | None
    新版稿号: str
    新版比例: str
    阅读凭据: str
    发表合格: bool
    回执号: str
    回执: PublicationReceipt
    证据行: list[dict[str, Any]] = field(default_factory=list)

    def as_row(self) -> dict[str, Any]:
        return {
            "遗迹编号": self.遗迹编号,
            "图号": self.图号,
            "替换发生": self.替换发生,
            "旧稿号": self.旧稿号,
            "新版稿号": self.新版稿号,
            "新版比例": self.新版比例,
            "阅读凭据": self.阅读凭据,
            "发表合格": self.发表合格,
            "回执号": self.回执号,
            "回执": self.回执.as_row(),
            "证据行": list(self.证据行),
        }
