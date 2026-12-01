"""证据读取领域单元测试：同版凭据、混版识别、发表校验与 R6 编排。"""
from __future__ import annotations

import unittest
from datetime import datetime

from app.evidence.atlas import DrawingAtlas
from app.evidence.models import (
    DrawingVersion,
    FeatureRecord,
    PublicationReceipt,
)
from app.evidence.publication import (
    FeatureNotReady,
    MissingEvidenceRead,
    PublicationService,
    UnknownFeature,
    fresh_services,
)


def version(图号, 稿号, 比例, *, 已归档=False, 出处=None, 解释=None):
    return DrawingVersion(
        图号=图号,
        稿号=稿号,
        绘图比例=比例,
        出处=出处 or f"图册/{图号}/{稿号}",
        原稿解释=解释 or f"{图号}-{稿号} 解释",
        已归档=已归档,
    )


class FixedClock:
    def __init__(self):
        self.value = datetime(2026, 12, 1, 8, 0, 0)

    def __call__(self):
        return self.value


class AtlasReadingTests(unittest.TestCase):
    def setUp(self):
        self.atlas, self.service = fresh_services(clock=FixedClock())
        self.atlas.register(version("R6", "G1", "1:20"))
        self.atlas.register(version("R9", "G1", "1:50"))
        self.atlas.register(version("R3", "G1", "1:100"))
        self.service.register_feature(
            FeatureRecord("FEAT-R6", "T01", "房址", "R6")
        )

    def test_evidence_read_delivers_same_version_scale_and_manuscript(self):
        session = self.atlas.open_session()
        read = session.read_current("R6")
        self.assertEqual(read.图号, "R6")
        self.assertEqual(read.稿号, "G1")
        self.assertEqual(read.绘图比例, "1:20")
        self.assertEqual(read.阅读凭据, session.阅读凭据)
        # 每条证据交付自身的比例与稿号必须同版。
        current = self.atlas.current_version("R6")
        self.assertEqual(read.稿号, current.稿号)
        self.assertEqual(read.绘图比例, current.绘图比例)

    def test_figure_numbers_keep_legacy_sorting(self):
        self.assertEqual(self.atlas.figure_numbers(), ["R3", "R6", "R9"])
        session = self.atlas.open_session()
        rows = session.read_full_archive()
        self.assertEqual([row.图号 for row in rows], ["R3", "R6", "R9"])

    def test_full_archive_rows_are_plain_rows(self):
        rows = self.atlas.full_archive_rows()
        self.assertTrue(all("绘图比例" in row and "出处" in row for row in rows))
        self.assertEqual(rows[1]["绘图比例"], "1:20")

    def test_replace_archives_old_manuscript_but_keeps_it_readable(self):
        archived = self.atlas.replace_current("R6", version("R6", "G2", "1:10"))
        self.assertTrue(archived.已归档)
        self.assertEqual(archived.绘图比例, "1:20")
        self.assertEqual(self.atlas.current_version("R6").稿号, "G2")
        # 已归档旧稿仍可读取。
        old = self.atlas.version("R6", "G1")
        self.assertTrue(old.已归档)
        self.assertEqual(old.绘图比例, "1:20")
        self.assertIn("R6", self.atlas.mixed_figures())

    def test_mixed_version_is_identified_within_one_reading(self):
        session = self.atlas.open_session()
        self.atlas.replace_current("R6", version("R6", "G2", "1:10"))
        session.read_manuscript("R6", "G1")  # 归档旧稿
        session.read_current("R6")          # 新版
        self.assertTrue(session.is_mixed())
        self.assertEqual(session.mixed_figures(), ["R6"])
        # 但每条证据交付仍各自同版。
        self.assertEqual(session.读取记录[0].绘图比例, "1:20")
        self.assertEqual(session.读取记录[1].绘图比例, "1:10")


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.atlas, self.service = fresh_services(clock=FixedClock())
        self.atlas.register(version("R6", "G1", "1:20"))
        self.atlas.register(version("R9", "G1", "1:50", 已归档=True))
        self.atlas.register(version("R9", "G2", "1:25"))
        self.atlas.register(version("R3", "G1", "1:100"))
        self.service.register_feature(
            FeatureRecord("FEAT-R6", "T01", "房址", "R6")
        )
        self.service.register_feature(
            FeatureRecord("FEAT-FLY", "T02", "灰坑", "R9", 状态="校验中")
        )
        self.service.register_feature(
            FeatureRecord("FEAT-OK", "T03", "柱洞", "R3", 状态="校验中")
        )
        self.published = FeatureRecord(
            "FEAT-OLD", "T02", "灰坑", "R9", 状态="已发表"
        )
        self.published.回执 = PublicationReceipt(
            回执号="RCP-0001",
            遗迹编号="FEAT-OLD",
            图号="R9",
            稿号="G1",
            绘图比例="1:50",
            出处="图册/R9/G1",
            原稿解释="R9 原图灰坑轮廓",
            阅读凭据="READ-SEED",
            发表时间="2026-11-01T09:00:00",
        )
        self.service.register_feature(self.published)

    def test_publish_requires_an_evidence_read(self):
        empty = self.atlas.open_session()
        with self.assertRaises(MissingEvidenceRead):
            self.service.publish("FEAT-R6", empty)

    def test_publish_uses_the_actual_read_even_after_switch(self):
        # 换版前先读到旧稿，再换版后读新版并发表。
        session = self.atlas.open_session()
        session.read_manuscript("R6", "G1")
        self.atlas.replace_current("R6", version("R6", "G2", "1:10"))
        session.read_current("R6")
        receipt = self.service.publish("FEAT-R6", session)
        self.assertEqual(receipt.稿号, "G2")
        self.assertEqual(receipt.绘图比例, "1:10")
        self.assertEqual(receipt.阅读凭据, session.阅读凭据)
        self.assertEqual(self.service.get_feature("FEAT-R6").状态, "已发表")

    def test_republish_is_rejected_and_old_receipt_unchanged(self):
        session = self.atlas.open_session()
        session.read_current("R9")  # 当前是 G2
        with self.assertRaises(FeatureNotReady):
            self.service.publish("FEAT-OLD", session)
        # 重新查询不得把回执写成当时未采用的图（G2）。
        receipt = self.service.recheck_receipt("FEAT-OLD")
        self.assertEqual(receipt.稿号, "G1")
        self.assertEqual(receipt.绘图比例, "1:50")
        self.assertEqual(receipt.原稿解释, "R9 原图灰坑轮廓")

    def test_validate_old_reference_still_eligible_while_archived_readable(self):
        session = self.atlas.open_session()
        session.read_manuscript("R9", "G1")  # 归档旧稿仍可读
        check = self.service.validate("FEAT-OLD", session)
        self.assertTrue(check.合格)
        self.assertEqual(check.引用稿号, "G1")
        self.assertIn("仍有资格", check.结论)

    def test_validate_pending_request_needs_reread_after_switch(self):
        # FEAT-FLY 的在途请求指向已被替换的 G1。
        self.service.get_feature("FEAT-FLY").在途请求 = type(
            "P",
            (),
            {
                "稿号": "G1",
                "图号": "R9",
                "绘图比例": "1:50",
                "阅读凭据": "READ-OLD",
                "发起时间": "2026-11-02T10:00:00",
            },
        )()
        session = self.atlas.open_session()
        session.read_current("R9")  # 当前是 G2
        check = self.service.validate("FEAT-FLY", session)
        self.assertFalse(check.合格)
        self.assertEqual(check.本次稿号, "G2")
        self.assertEqual(check.引用稿号, "G1")
        self.assertIn("重新读图", check.结论)
        self.assertEqual(
            self.service.get_feature("FEAT-FLY").状态, "需重新读图"
        )

    def test_validate_pending_request_still_eligible_on_same_version(self):
        self.service.get_feature("FEAT-OK").在途请求 = type(
            "P",
            (),
            {
                "稿号": "G1",
                "图号": "R3",
                "绘图比例": "1:100",
                "阅读凭据": "READ-OLD",
                "发起时间": "2026-11-02T11:00:00",
            },
        )()
        session = self.atlas.open_session()
        session.read_current("R3")
        check = self.service.validate("FEAT-OK", session)
        self.assertTrue(check.合格)
        self.assertEqual(check.本次稿号, "G1")

    def test_r6_publish_reads_then_pushes_new_version_then_reads_scale(self):
        result = self.service.r6_publish(
            "FEAT-R6", version("R6", "G2", "1:10")
        )
        self.assertTrue(result.替换发生)
        self.assertEqual(result.旧稿号, "G1")
        self.assertEqual(result.新版稿号, "G2")
        self.assertEqual(result.新版比例, "1:10")
        # 预置回执已占用 RCP-0001，新回执不得重号。
        self.assertEqual(result.回执号, "RCP-0002")
        self.assertEqual(result.回执.回执号, "RCP-0002")
        self.assertEqual(result.回执.绘图比例, "1:10")
        # 同一次阅读碰到两个版本：首读旧稿、再读新版。
        self.assertEqual(
            [(row["稿号"], row["绘图比例"]) for row in result.证据行],
            [("G1", "1:20"), ("G2", "1:10")],
        )
        self.assertEqual(len({row["阅读凭据"] for row in result.证据行}), 1)
        feature = self.service.get_feature("FEAT-R6")
        self.assertEqual(feature.状态, "已发表")
        self.assertEqual(feature.回执.稿号, "G2")
        # 旧稿归档但仍可读。
        self.assertTrue(self.atlas.version("R6", "G1").已归档)

    def test_r6_publish_with_same_version_does_not_replace(self):
        result = self.service.r6_publish(
            "FEAT-R6", version("R6", "G1", "1:20")
        )
        self.assertFalse(result.替换发生)
        self.assertEqual(result.新版稿号, "G1")
        self.assertEqual(result.回执.绘图比例, "1:20")

    def test_archive_review_reports_mixing_receipts_and_pending(self):
        session = self.atlas.open_session()
        review = self.service.archive_review(session)
        self.assertEqual(review["图号排序"], ["R3", "R6", "R9"])
        # R9 同册两版，整本读取必然混版。
        self.assertTrue(review["同次阅读混版"])
        self.assertIn("R9", review["混版图号"])
        self.assertIn("RCP-0001", review["可复核旧回执"])
        pending_ids = {item["遗迹编号"] for item in review["待校验遗迹"]}
        self.assertIn("FEAT-R6", pending_ids)
        self.assertIn("FEAT-FLY", pending_ids)

    def test_feature_rows_are_emitted_per_feature_with_legacy_order(self):
        rows = self.service.feature_rows()
        # 按引用图号旧排序（R3、R6、R9），同图号再按遗迹编号。
        self.assertEqual(
            [row["遗迹编号"] for row in rows],
            ["FEAT-OK", "FEAT-R6", "FEAT-FLY", "FEAT-OLD"],
        )
        old_row = next(row for row in rows if row["遗迹编号"] == "FEAT-OLD")
        self.assertEqual(old_row["回执"]["绘图比例"], "1:50")

    def test_unknown_feature_raises_domain_error(self):
        session = self.atlas.open_session()
        session.read_current("R6")
        with self.assertRaises(UnknownFeature):
            self.service.validate("FEAT-NOPE", session)


class SeedRepositoryTests(unittest.TestCase):
    def test_seed_scenario_matches_r6_story(self):
        from app.evidence.repository import atlas as seeded_atlas
        from app.evidence.repository import publication_service as svc

        self.assertEqual(seeded_atlas.current_version("R6").绘图比例, "1:20")
        self.assertEqual(seeded_atlas.current_version("R6").稿号, "G1")
        self.assertEqual(seeded_atlas.figure_numbers(), ["R3", "R6", "R9"])
        # R9 换版期间旧稿已归档仍可读。
        self.assertTrue(seeded_atlas.version("R9", "G1").已归档)
        self.assertEqual(seeded_atlas.current_version("R9").稿号, "G2")
        # 已发表旧回执保持原图 1:50 解释。
        receipt = svc.recheck_receipt("FEAT-OLD")
        self.assertEqual(receipt.绘图比例, "1:50")
        self.assertEqual(receipt.稿号, "G1")


if __name__ == "__main__":
    unittest.main()
