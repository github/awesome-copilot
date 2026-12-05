#!/usr/bin/env python3
"""Comprehensive unit and engineering gate tests for ai_lint_zh.py (29 patterns + structure gates)."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ai_lint_zh  # noqa: E402


class TestAiLintZh(unittest.TestCase):
    def test_scan_detects_new_patterns(self):
        orig = (
            "作为一名资深架构师，我认为业界普遍认为该方案也许可能会极大地提升效率。\n"
            "数据告诉我们，通过引入缓存的方式来实现性能翻倍，一种更优雅的方式受到开发者们欢迎。\n"
            "他说\"下周上线\"，但这并不意味着零风险。\n"
            "- **高效性**：系统很快。\n"
            "- **稳定性**：系统很稳。\n"
            "- **扩展性**：方便扩展。\n"
            "结果很意外。\n"
        )
        res = ai_lint_zh.scan_text(orig)
        hit_ids = {h["id"] for h in res["hits"]}
        for expected in ("P15", "P16", "P17", "P18", "P07", "P19", "P20", "P24", "P25", "P26", "P28"):
            self.assertIn(expected, hit_ids, f"Missing expected pattern {expected}")

    def test_scan_detects_p29_parallel_verb_object_without_false_positive(self):
        ai_text = "本次改版旨在提高效率、降低成本，同时优化体验、保障安全。"
        res = ai_lint_zh.scan_text(ai_text)
        hit_ids = {h["id"] for h in res["hits"]}
        self.assertIn("P29", hit_ids)

        normal_text = "本周主要负责项目管理、财务核算两件事。"
        res_normal = ai_lint_zh.scan_text(normal_text)
        self.assertNotIn("P29", {h["id"] for h in res_normal["hits"]})

    def test_verify_passes_clean_office_rewrite(self):
        orig = (
            "随着数字化转型的不断发展，本周我们对核心系统进行了全面优化，赋能业务闭环。"
            "处理耗时降低了35%，预计12月5日上线，尚未完成压测。"
            "详见 https://example.com/doc 。总而言之，如有任何问题欢迎随时联系！"
        )
        clean = (
            "本周我们优化了核心系统，处理耗时降了 35%。"
            "目前尚未完成压测，预计 12月5日 上线，具体方案看 https://example.com/doc 。"
        )
        res = ai_lint_zh.verify_texts(orig, clean, fail_above=15)
        self.assertTrue(res["passed"], f"Expected pass, got failures: {res['gate_failures']}")
        self.assertLessEqual(res["ai_score_after"], 15)

    def test_gate_blocks_uniform_baguwen_paragraphs(self):
        orig = "本周完成接口开发、前端联调和数据库备份三件事。"
        uniform_bagu = (
            "第一阶段我们顺利完成了后端接口的基础开发与本地测试工作，整体进展十分顺利。\n\n"
            "第二阶段我们按时推进了前端页面的接口联调与样式适配工作，页面交互已经基本可用。\n\n"
            "第三阶段我们认真落实了数据库表的日常备份与回滚演练工作，数据安全得到有效保障。"
        )
        res = ai_lint_zh.verify_texts(orig, uniform_bagu, fail_above=50)
        self.assertFalse(res["passed"])
        self.assertTrue(any("结构节奏门禁失败：S01" in f for f in res["gate_failures"]))

    def test_gate_blocks_uniform_numbered_list(self):
        orig = "本周完成三项任务。"
        uniform_list = (
            "1. 本周完成了后端接口的基础开发工作。\n"
            "2. 本周完成了前端页面的联调适配工作。\n"
            "3. 本周完成了测试环境的部署验证工作。"
        )
        res = ai_lint_zh.verify_texts(orig, uniform_list, fail_above=50)
        self.assertFalse(res["passed"])
        self.assertTrue(any("结构节奏门禁失败：S02" in f for f in res["gate_failures"]))

    def test_profile_extracts_few_shot_anchors(self):
        sample = "这周把对账脚本跑通了，大概省一半时间。不过还有两个脏数据，我先拉清单。"
        prof = ai_lint_zh.profile_text(sample)
        self.assertGreaterEqual(len(prof["few_shot_anchors"]), 1)
        self.assertTrue(any("few_shot_anchors" in r for r in prof["rewrite_rules"]))

    def test_gate_blocks_density_overflow(self):
        orig = "系统优化了，效率提升，成本降低，体验更好，团队很满意。"
        too_dense = (
            "- **高效性**：系统很快。\n"
            "- **稳定性**：系统很稳。\n"
            "- **扩展性**：方便扩展。\n"
        )
        res = ai_lint_zh.verify_texts(orig, too_dense, fail_above=50)
        self.assertFalse(res["passed"])
        self.assertTrue(any("密度门禁失败：P25" in f for f in res["gate_failures"]))

    def test_gate_blocks_dropped_number_or_date(self):
        orig = "处理耗时降低了 35%，预计 12月5日 上线。"
        bad_rewrite = "处理耗时明显降低，很快上线。"
        res = ai_lint_zh.verify_texts(orig, bad_rewrite, fail_above=15)
        self.assertFalse(res["passed"])
        self.assertIn("35%", res["missing_numbers"])
        self.assertIn("12月5日", res["missing_dates"])

    def test_gate_blocks_modality_drift(self):
        orig = "离线编辑计划在Q4推出，目前尚未完成测试。"
        bad_rewrite = "离线编辑已经在 Q4 推出并完成测试。"
        res = ai_lint_zh.verify_texts(orig, bad_rewrite, fail_above=15)
        self.assertFalse(res["passed"])
        self.assertIn("尚未", res["missing_modality"])
        self.assertIn("计划", res["missing_modality"])

    def test_gate_blocks_high_severity_cliche_even_if_short(self):
        orig = "作为一名产品经理，总而言之，周五前会给出结果。"
        bad_rewrite = "作为一名产品经理，周五前给结果。"
        res = ai_lint_zh.verify_texts(orig, bad_rewrite, fail_above=15)
        self.assertFalse(res["passed"])
        self.assertTrue(any("红线AI腔门禁失败" in f for f in res["gate_failures"]))

    def test_cli_exit_code_on_gate_failure(self):
        script = str(Path(__file__).parent / "ai_lint_zh.py")
        with tempfile.TemporaryDirectory() as tmp:
            p_orig = Path(tmp) / "orig.txt"
            p_bad = Path(tmp) / "bad.txt"
            p_orig.write_text("耗时降了35%，尚未压测。", encoding="utf-8")
            p_bad.write_text("耗时降了，已经压测完成。", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, script, "verify", str(p_orig), str(p_bad), "--fail-above", "15"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)


if __name__ == "__main__":
    unittest.main()
