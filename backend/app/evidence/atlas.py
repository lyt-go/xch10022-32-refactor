"""图册：版本化绘图档案的取数口与同版证据读取会话。"""
from __future__ import annotations

from dataclasses import dataclass

from app.evidence.models import DrawingVersion, EvidenceRead


class DrawingAtlas:
    """图册保存每个图号的全部稿号版本。

    - ``register`` 登记新稿；标记归档的旧稿不会被删除，切换期间仍可读取。
    - ``replace_current`` 用另一比例的新版替换当前稿，旧稿转入归档。
    - 图号一律按字典序返回，保持旧客户端依赖的旧图号排序。
    """

    def __init__(self) -> None:
        # 图号 -> 稿号 -> 版本（含已归档旧稿）
        self._versions: dict[str, dict[str, DrawingVersion]] = {}
        # 图号 -> 当前稿号
        self._current: dict[str, str] = {}
        self._session_seq = 0

    # ---- 写入侧 ----------------------------------------------------------

    def register(self, version: DrawingVersion, *, make_current: bool = True) -> None:
        figures = self._versions.setdefault(version.图号, {})
        figures[version.稿号] = version
        if make_current or version.图号 not in self._current:
            self._current[version.图号] = version.稿号

    def replace_current(
        self, 图号: str, 新版: DrawingVersion
    ) -> DrawingVersion:
        """用新版替换当前稿；被替换的旧稿标记为已归档但仍可读。"""
        if 图号 not in self._versions:
            raise KeyError(f"图号 {图号} 不在图册中")
        if 新版.图号 != 图号:
            raise ValueError("新版的图号必须与被替换图号一致")
        旧稿号 = self._current[图号]
        旧版 = self._versions[图号][旧稿号]
        归档旧版 = DrawingVersion(
            图号=旧版.图号,
            稿号=旧版.稿号,
            绘图比例=旧版.绘图比例,
            出处=旧版.出处,
            原稿解释=旧版.原稿解释,
            已归档=True,
        )
        self._versions[图号][旧稿号] = 归档旧版
        self.register(新版, make_current=True)
        return 归档旧版

    # ---- 读取侧 ----------------------------------------------------------

    def figure_numbers(self) -> list[str]:
        """旧图号排序：字典序，和旧客户端查询一致。"""
        return sorted(self._versions)

    def current_version(self, 图号: str) -> DrawingVersion:
        if 图号 not in self._current:
            raise KeyError(f"图号 {图号} 不在图册中")
        return self._versions[图号][self._current[图号]]

    def version(self, 图号: str, 稿号: str) -> DrawingVersion:
        """按稿号读取，已归档旧稿仍可读取。"""
        try:
            return self._versions[图号][稿号]
        except KeyError:
            raise KeyError(f"图号 {图号} 不存在稿号 {稿号}") from None

    def versions_of(self, 图号: str) -> list[DrawingVersion]:
        """同一图号的全部版本（含已归档），按稿号字典序。"""
        if 图号 not in self._versions:
            raise KeyError(f"图号 {图号} 不在图册中")
        return [self._versions[图号][稿号] for 稿号 in sorted(self._versions[图号])]

    def has_manuscript(self, 图号: str, 稿号: str) -> bool:
        return 图号 in self._versions and 稿号 in self._versions[图号]

    def open_session(self) -> "ReadingSession":
        """开始一次图册读取；同一次阅读内部可检测混版。"""
        self._session_seq += 1
        return ReadingSession(self, self._session_seq)

    def full_archive_rows(self) -> list[dict[str, object]]:
        """按旧方式查询整本档案：每个图号的全部稿号各出一行普通记录。"""
        rows: list[dict[str, object]] = []
        for 图号 in self.figure_numbers():
            for 稿号 in sorted(self._versions[图号]):
                rows.append(self._versions[图号][稿号].as_row())
        return rows

    def mixed_figures(self) -> list[str]:
        """同一图号同时存在多个稿号版本（含归档）的图号，按旧排序返回。"""
        return [
            图号
            for 图号 in self.figure_numbers()
            if len(self._versions[图号]) > 1
        ]


@dataclass
class ReadingSession:
    """一次证据读取：交付的比例和稿号必须同版，并能识别混版。"""

    atlas: DrawingAtlas
    会话序号: int
    读取记录: list[EvidenceRead] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        self.读取记录 = []

    @property
    def 阅读凭据(self) -> str:
        return f"READ-{self.会话序号:04d}"

    def _deliver(self, version: DrawingVersion) -> EvidenceRead:
        序号 = len(self.读取记录) + 1
        read = EvidenceRead.from_version(version, 序号, self.阅读凭据)
        self.读取记录.append(read)
        return read

    def read_current(self, 图号: str) -> EvidenceRead:
        """读图号当前稿：一次返回同版的图号、稿号、比例、出处与解释。"""
        return self._deliver(self.atlas.current_version(图号))

    def read_manuscript(self, 图号: str, 稿号: str) -> EvidenceRead:
        """按指定稿号读取（允许读取已归档旧稿）。"""
        return self._deliver(self.atlas.version(图号, 稿号))

    def read_full_archive(self) -> list[EvidenceRead]:
        """按旧方式把整本档案读一遍，沿用旧图号排序。"""
        rows = [
            self._deliver(version)
            for 图号 in self.atlas.figure_numbers()
            for version in self.atlas.versions_of(图号)
        ]
        return rows

    def is_mixed(self) -> bool:
        """同一次阅读里是否出现了同一图号的两个稿号（混版）。"""
        seen: dict[str, set[str]] = {}
        for read in self.读取记录:
            seen.setdefault(read.图号, set()).add(read.稿号)
        return any(len(稿号集合) > 1 for 稿号集合 in seen.values())

    def mixed_figures(self) -> list[str]:
        seen: dict[str, set[str]] = {}
        for read in self.读取记录:
            seen.setdefault(read.图号, set()).add(read.稿号)
        return sorted(图号 for 图号, 稿号集合 in seen.items() if len(稿号集合) > 1)

    def rows(self) -> list[dict[str, object]]:
        return [read.as_row() for read in self.读取记录]
