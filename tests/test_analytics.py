import unittest

from mediaforge.analytics import normalize_analytics_records


class NormalizedAnalyticsTests(unittest.TestCase):
    def test_metric_aliases_are_normalized_and_source_is_preserved(self):
        result = normalize_analytics_records([{
            "platform": "wechat", "account_label": "公众号 A",
            "date": "2026-12-20", "metric": "阅读量", "value": 123,
            "source": "official_export",
        }])[0]
        self.assertEqual(result["metric_name"], "reads")
        self.assertEqual(result["metric_value"], 123.0)
        self.assertEqual(result["metric_unit"], "次")
        self.assertEqual(result["source"], "official_export")
        self.assertEqual(len(result["record_hash"]), 64)

    def test_unique_reader_and_sharer_metrics_keep_people_units(self):
        reader = normalize_analytics_records([{
            "platform": "wechat", "date": "2026-12-20",
            "metric": "阅读人数", "value": 80,
        }])[0]
        sharer = normalize_analytics_records([{
            "platform": "wechat", "date": "2026-12-20",
            "metric": "分享人数", "value": 12,
        }])[0]
        self.assertEqual((reader["metric_name"], reader["metric_unit"]), ("readers", "人"))
        self.assertEqual((sharer["metric_name"], sharer["metric_unit"]), ("sharers", "人"))

    def test_same_observation_has_stable_deduplication_hash(self):
        record = {"platform": "douyin", "date": "2026-12-20",
                  "metric": "views", "value": 100}
        a = normalize_analytics_records([record])[0]
        b = normalize_analytics_records([record])[0]
        self.assertEqual(a["record_hash"], b["record_hash"])

    def test_date_requires_extended_iso_calendar_format(self):
        with self.assertRaises(ValueError):
            normalize_analytics_records([{
                "platform": "wechat", "date": "20261220",
                "metric": "views", "value": 1,
            }])

    def test_import_is_bounded_and_rejects_non_finite_values(self):
        with self.assertRaises(ValueError):
            normalize_analytics_records([])
        with self.assertRaises(ValueError):
            normalize_analytics_records([{
                "platform": "wechat", "date": "2026-12-20",
                "metric": "views", "value": float("inf"),
            }])
        with self.assertRaises(ValueError):
            normalize_analytics_records([{}] * 501)


if __name__ == "__main__":
    unittest.main()
