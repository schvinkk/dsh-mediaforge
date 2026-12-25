import unittest

from mediaforge.performance import build_performance_report


def row(platform="wechat", metric="reads", unit="次", value=100,
        title="文章 A", post_id="p1", day="2026-12-20", source="manual_import",
        account="账号 A"):
    return {
        "platform": platform, "account_label": account,
        "metric_name": metric, "metric_unit": unit, "metric_value": value,
        "post_title": title, "post_id": post_id,
        "published_date": day, "source": source,
    }


class PerformanceReportTests(unittest.TestCase):
    def test_only_like_for_like_metrics_are_grouped(self):
        report = build_performance_report([
            row(value=100), row(value=150, day="2026-12-21"),
            row(metric="readers", unit="人", value=80),
            row(platform="douyin", metric="views", value=900),
            row(unit="人", value=70),
        ])
        self.assertEqual(len(report["metric_groups"]), 4)
        reads = next(item for item in report["metric_groups"]
                     if item["platform"] == "wechat" and item["metric_name"] == "reads"
                     and item["metric_unit"] == "次")
        self.assertEqual(reads["observations"], 2)
        self.assertEqual(reads["average_value"], 125)
        self.assertEqual(reads["latest_value"], 150)

    def test_platform_and_account_are_isolated(self):
        report = build_performance_report([
            row(), row(platform="douyin"), row(account="账号 B"),
        ])
        self.assertEqual(len(report["metric_groups"]), 3)

    def test_post_matching_uses_explicit_id_or_exact_title_only(self):
        report = build_performance_report([
            row(post_id="id-1", title="文章甲"),
            row(post_id="id-1", title="文章甲", value=200, day="2026-12-21"),
            row(post_id="", title="仅标题匹配", value=50),
            row(post_id="", title="", value=5),
        ])
        self.assertEqual(len(report["post_performance"]), 2)
        identified = next(item for item in report["post_performance"]
                         if item["post_id"] == "id-1")
        self.assertEqual(identified["observations"], 2)
        self.assertEqual(identified["latest_value"], 200)
        self.assertNotIn("仅标题匹配", [item["post_id"] for item in report["post_performance"]])

    def test_empty_data_is_explicit_and_safe(self):
        report = build_performance_report([])
        self.assertEqual(report["observation_count"], 0)
        self.assertEqual(report["metric_groups"], [])
        self.assertEqual(report["post_performance"], [])


if __name__ == "__main__":
    unittest.main()
