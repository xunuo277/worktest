"""anomaly_parsing 纯逻辑单测。

这些用例不依赖 LangChain / LLM / 数据库，可以直接 `pytest tests` 运行，
用于守住"模型输出 -> 结构化表格"这一段最容易出错的转换逻辑。
"""

import pytest

from graphs.nodes import anomaly_parsing as ap


class TestExtractJsonObject:
    def test_plain_json(self):
        assert ap.extract_json_object('{"channels": []}') == '{"channels": []}'

    def test_fenced_json(self):
        text = '好的，结果如下：\n```json\n{"channels": [{"channel_name": "天猫"}]}\n```\n以上。'
        assert ap.extract_json_object(text) == '{"channels": [{"channel_name": "天猫"}]}'

    def test_json_with_chatter(self):
        text = '分析完成 {"channels": [{"channel_name": "抖音"}]} 请查收'
        assert ap.extract_json_object(text) == '{"channels": [{"channel_name": "抖音"}]}'

    @pytest.mark.parametrize("text", ["", "   ", "没有 JSON", "{不是 json}"])
    def test_no_json(self, text):
        result = ap.extract_json_object(text)
        # 空串表示"没有可用 JSON"；"{不是 json}" 属于找到了括号但内容非法的情况
        assert result == "" or result.startswith("{")


class TestParseAnalysisJson:
    def test_valid(self):
        assert ap.parse_analysis_json('{"channels": [{"channel_name": "A"}]}') == {
            "channels": [{"channel_name": "A"}]
        }

    @pytest.mark.parametrize("text", ["", "not json", '{"channels": ', "[1, 2, 3]"])
    def test_invalid_returns_empty_channels(self, text):
        assert ap.parse_analysis_json(text) == {"channels": []}


class TestFluctuationValue:
    @pytest.mark.parametrize(
        "value,expected",
        [
            ("+25%", 25.0),
            ("-30%", -30.0),
            ("25%", 25.0),
            ("27.5 %", 27.5),
            (25, 25.0),
            (0.25, 25.0),
            (-0.3, -30.0),
            ("费用率上升约 27.5 个百分点", 27.5),
        ],
    )
    def test_parseable(self, value, expected):
        assert ap.fluctuation_value(value) == expected

    @pytest.mark.parametrize("value", [None, "", "n/a", True, False, {}, "无"])
    def test_unparseable(self, value):
        assert ap.fluctuation_value(value) is None


class TestFormatFluctuation:
    @pytest.mark.parametrize(
        "value,expected",
        [
            ("25%", "+25%"),
            ("-30%", "-30%"),
            (0, "0%"),
            ("12.50%", "+12.5%"),
        ],
    )
    def test_normalized(self, value, expected):
        assert ap.format_fluctuation(value) == expected

    def test_keeps_raw_text_when_unparseable(self):
        assert ap.format_fluctuation("无法判断") == "无法判断"


class TestNormalizeChannels:
    def test_filters_below_threshold_and_fills_type(self):
        payload = {
            "channels": [
                {"channel_name": "天猫", "fluctuation": "+27.5%", "anomaly_type": ""},
                {"channel_name": "京东", "fluctuation": "+3.5%"},
                {"channel_name": "抖音", "fluctuation": "-25%", "anomaly_type": "费用率下降"},
                {"channel_name": "拼多多", "fluctuation": "20%"},  # 恰好 20% 不算"超过"
            ]
        }
        channels = ap.normalize_channels(payload)

        assert [c["channel_name"] for c in channels] == ["天猫", "抖音"]
        assert channels[0]["anomaly_type"] == "费用率上升"
        assert channels[0]["fluctuation"] == "+27.5%"
        assert channels[1]["anomaly_type"] == "费用率下降"

    def test_drops_invalid_items(self):
        payload = {"channels": ["bad", None, {"fluctuation": "+30%"}, {"channel_name": ""}]}
        assert ap.normalize_channels(payload) == []

    def test_keeps_unparseable_fluctuation(self):
        payload = {"channels": [{"channel_name": "唯品会", "fluctuation": "数据缺失"}]}
        channels = ap.normalize_channels(payload)
        assert channels == [
            {
                "channel_name": "唯品会",
                "anomaly_type": "",
                "fluctuation": "数据缺失",
                "attribution_hypothesis": "",
            }
        ]

    def test_sanitizes_newlines_and_dicts(self):
        payload = {
            "channels": [
                {
                    "channel_name": "天猫\n旗舰店",
                    "fluctuation": "+30%",
                    "attribution_hypothesis": {"a": "b"},
                }
            ]
        }
        channel = ap.normalize_channels(payload)[0]
        assert channel["channel_name"] == "天猫 旗舰店"
        assert channel["attribution_hypothesis"] == '{"a": "b"}'

    def test_limit(self):
        payload = {"channels": [{"channel_name": f"渠道{i}", "fluctuation": "+30%"} for i in range(5)]}
        assert len(ap.normalize_channels(payload, limit=3)) == 3

    @pytest.mark.parametrize("payload", [None, [], "x", {}, {"channels": "x"}])
    def test_non_list_input(self, payload):
        assert ap.normalize_channels(payload) == []

    def test_threshold_can_be_disabled(self):
        payload = {"channels": [{"channel_name": "京东", "fluctuation": "+3.5%"}]}
        assert ap.normalize_channels(payload, min_abs_fluctuation=0) != []


class TestSortChannels:
    def test_sorted_by_abs_desc(self):
        channels = [
            {"channel_name": "A", "fluctuation": "+22%"},
            {"channel_name": "B", "fluctuation": "-60%"},
            {"channel_name": "C", "fluctuation": "+35.5%"},
        ]
        assert [c["channel_name"] for c in ap.sort_channels(channels)] == ["B", "C", "A"]

    def test_unparseable_last(self):
        channels = [
            {"channel_name": "A", "fluctuation": "数据缺失"},
            {"channel_name": "B", "fluctuation": "+25%"},
        ]
        assert [c["channel_name"] for c in ap.sort_channels(channels)] == ["B", "A"]

    def test_empty(self):
        assert ap.sort_channels([]) == []
