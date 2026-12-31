#!/usr/bin/env python3
"""0원 체험레이더 수집기 파서·메타데이터 테스트 (표준 라이브러리 unittest).

실행: python3 -m unittest test_collector -v
실제 사이트에 요청하지 않고, 저장해 둔 응답와 같은 모양의 작은 표본만 쓴다.
"""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timedelta, timezone

import collector as c

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 31, 19, 0, tzinfo=KST)


def stats() -> dict:
    return {"requests": 0, "parsed": 0, "kept": 0, "expired": 0, "invalid": 0, "note": ""}


class CommonFieldTests(unittest.TestCase):
    def test_competition_rate_rounds_and_handles_missing(self):
        self.assertEqual(c.competition_rate(2, 15), 0.13)
        self.assertEqual(c.competition_rate(21, 10), 2.1)
        self.assertEqual(c.competition_rate(0, 5), 0.0)
        self.assertIsNone(c.competition_rate(3, 0))
        self.assertIsNone(c.competition_rate(None, 5))
        self.assertIsNone(c.competition_rate(3, None))

    def test_normalize_channels_handles_korean_combos_and_classes(self):
        self.assertEqual(c.normalize_channels(["blog"]), ["blog"])
        self.assertEqual(c.normalize_channels(["인스타+릴스"]), ["instagram", "reels"])
        self.assertEqual(c.normalize_channels(["블로그+클립"]), ["blog", "clip"])
        self.assertEqual(c.normalize_channels(["instagram_reels"]), ["instagram", "reels"])
        self.assertEqual(c.normalize_channels(["유튜브 쇼츠"]), ["youtube", "shorts"])
        self.assertEqual(c.normalize_channels(["추가블로그"]), ["blog"])
        self.assertEqual(c.normalize_channels([""]), [])
        # 중복은 한 번만
        self.assertEqual(c.normalize_channels(["blog", "블로그", "insta"]), ["blog", "instagram"])

    def test_reward_with_point_avoids_duplicate_number(self):
        self.assertEqual(c.reward_with_point("포인트3000", 3000), "포인트3000")
        self.assertEqual(c.reward_with_point("식사권", 5000), "식사권 · +5,000P")
        self.assertEqual(c.reward_with_point("", 1000), "+1,000P")
        self.assertEqual(c.reward_with_point("식사권", None), "식사권")

    def test_parse_dday_text_supports_keyplat_d_day_space(self):
        self.assertEqual(c.parse_dday_text("D-Day 8", NOW), "2027-01-08T23:59:59+09:00")
        self.assertEqual(c.parse_dday_text("D-Day 0", NOW), "2026-12-31T23:59:59+09:00")
        self.assertEqual(c.parse_dday_text("D-3", NOW), "2027-01-03T23:59:59+09:00")
        self.assertEqual(c.parse_dday_text("4일 남음", NOW), "2027-01-04T23:59:59+09:00")

    def test_normalize_region_gwangyeok_aliases(self):
        self.assertEqual(c.normalize_region("충청", "금산"), "충남")
        self.assertEqual(c.normalize_region("충청", "충주"), "충북")
        self.assertEqual(c.normalize_region("전라", "전주"), "전북")
        self.assertEqual(c.normalize_region("전라", "순천"), "전남")
        self.assertEqual(c.normalize_region("경상", "포항"), "경북")
        self.assertEqual(c.normalize_region("경상", "김해"), "경남")
        self.assertEqual(c.normalize_region("부천", "옥길"), "경기")


class KeyplatParserTests(unittest.TestCase):
    CARD = """
    <li>
      <div class="box">
        <div class="thumb"><a href="review_campaign.php?cp_id=1798693191"><img class="it_img"></a></div>
        <a href="review_campaign.php?cp_id=1798693191">
        <div class="it_info">
          <div class="top_info"><div class="sns_info"><span class="sns instagram_reels">인스타그램 릴스</span></div></div>
          <span class="it_name">[경기/여주]여강 칼국수</span>
          <span class="it_description">50,000원 식사권</span>
          <div class="option">
            <span class="txt_num dday">D-Day 8</span>
            <span>신청<b class="txt_num point_color4">12</b> / 모집<b class="txt_num point_color4">5</b></span>
          </div>
          <div class="option2"><span class="txt_num point_box point_color4">+ 10,000P</span><span>방문형</span></div>
        </div>
        </a>
      </div>
    </li>"""

    def test_parses_card_fields(self):
        s = stats()
        items = c.parse_keyplat(self.CARD, NOW, s)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["id"], "keyplat-1798693191")
        self.assertEqual(item["region"], "경기")
        self.assertEqual(item["district"], "여주")
        self.assertEqual(item["type"], "visit")
        self.assertEqual(item["applicants"], 12)
        self.assertEqual(item["recruitCount"], 5)
        self.assertEqual(item["competitionRate"], 2.4)
        self.assertEqual(item["rewardPoint"], 10000)
        self.assertEqual(item["rewardText"], "50,000원 식사권 · +10,000P")
        self.assertEqual(item["channel"], ["instagram", "reels"])
        self.assertEqual(item["activityType"], "visit")
        self.assertEqual(item["closeAt"], "2027-01-08T23:59:59+09:00")
        self.assertEqual(item["closePrecision"], "day")

    def test_skips_template_and_soldout_and_handles_tag_bracket(self):
        body = (
            self.CARD.replace("1798693191", "1")
            + '<li><div class="box"><a href="review_campaign.php?cp_id=<%=cp_id%>"><img></a></div></li>'
            + self.CARD.replace("1798693191", "2").replace('class="it_name"', 'class="soldout"><span>모집마감</span><span class="it_name"')
            + self.CARD.replace("1798693191", "3")
            .replace("[경기/여주]여강 칼국수", "[기자단]파모스짐")
            .replace("<span>방문형</span>", "<span>기자단</span>")
        )
        s = stats()
        items = c.parse_keyplat(body, NOW, s)
        self.assertEqual([i["id"] for i in items], ["keyplat-1", "keyplat-3"])
        self.assertEqual(items[1]["title"], "파모스짐")
        self.assertEqual(items[1]["type"], "reporter")
        self.assertEqual(items[1]["activityType"], "report")
        self.assertEqual(items[1]["region"], "전국")


class AssaviewParserTests(unittest.TestCase):
    CARD = """
    <li data-cp-id="1757293164" data-cp-num="1" class="campaign_card ">
      <a href="campaign.php?cp_id=1757293164">
        <div class="details">
          <div class="tag_area">
            <div class="cp_type">
              <img src="./img/icon/blog_icon.png" class="review_type_icon">
              <span class="rs_cp_type_chip">방문형</span>
            </div>
            <div><div class="timer" data-countdown1="2027/01/07 23:59:00">2027/01/07 23:59:00</div></div>
          </div>
          <div class="subject">[강원 평창군] 트리피</div>
          <div class="방문형 desc ">
            <span class="opt_name ">[130,000원 상당] 카약투어</span>
            <div><div><span>신청</span><b>4</b><span>/</span><span>6명</span></div></div>
          </div>
        </div>
      </a>
    </li>"""

    def test_parses_exact_datetime_and_competition(self):
        s = stats()
        items = c.parse_assaview(self.CARD, NOW, s)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["id"], "assaview-1757293164")
        self.assertEqual(item["region"], "강원")
        self.assertEqual(item["district"], "평창군")
        self.assertEqual(item["closeAt"], "2027-01-07T23:59:00+09:00")
        self.assertEqual(item["closePrecision"], "exact")
        self.assertEqual(item["applicants"], 4)
        self.assertEqual(item["recruitCount"], 6)
        self.assertEqual(item["competitionRate"], 0.67)
        self.assertEqual(item["channel"], ["blog"])
        self.assertEqual(item["type"], "visit")

    def test_skips_expired(self):
        body = self.CARD.replace("2027/01/07 23:59:00", "2026/12/31 10:00:00")
        s = stats()
        items = c.parse_assaview(body, NOW, s)
        self.assertEqual(items, [])
        self.assertEqual(s["expired"], 1)


class OhmyblogParserTests(unittest.TestCase):
    PAYLOAD = {
        "result": "Y",
        "data": {
            "campaigns": [
                {
                    "app_seq": "442215",
                    "app_title": "향남피부관리",
                    "app_companyName": "[화성] 이지에스테틱",
                    "com_companyName": "(경기)이지에스테틱",
                    "app_type_text": "방문체험",
                    "app_recruitCount": "3",
                    "app_recruitEndDate": "2027-01-05",
                    "supplyItem": "에스테틱 80,000원 케어권",
                    "content_type": "NAVERBLOGPOST",
                    "sns_platforms": "NAVER_BLOG_POST",
                },
                {
                    "app_seq": "442216",
                    "app_title": "바작",
                    "app_companyName": "바작(블로그)",
                    "com_companyName": "(제품)바작",
                    "app_type_text": "제품체험",
                    "app_recruitCount": "20",
                    "app_recruitEndDate": "2027-01-05",
                    "supplyItem": "잡곡 명절선물세트 39,000원",
                    "content_type": "GENERAL",
                    "sns_platforms": "",
                },
            ],
            "total": 2,
            "page": 1,
            "totalPages": 1,
        },
    }

    def test_parses_json_rows_without_inventing_fields(self):
        s = stats()
        items = c.parse_ohmyblog(self.PAYLOAD, NOW, s)
        self.assertEqual(len(items), 2)
        first, second = items
        self.assertEqual(first["id"], "ohmyblog-442215")
        self.assertEqual(first["region"], "경기")
        self.assertEqual(first["district"], "화성")
        self.assertEqual(first["recruitCount"], 3)
        self.assertIsNone(first["applicants"])
        self.assertIsNone(first["competitionRate"])
        self.assertEqual(first["rewardText"], "에스테틱 80,000원 케어권")
        self.assertEqual(first["channel"], ["blog"])
        self.assertEqual(first["closeAt"], "2027-01-05T23:59:59+09:00")
        self.assertEqual(first["url"], "https://www.ohmyblog.co.kr/user/productDetail?app_seq=442215")
        self.assertEqual(second["type"], "delivery")
        self.assertEqual(second["channel"], [])
        self.assertEqual(second["region"], "전국")


class ExistingSourceMetadataTests(unittest.TestCase):
    def test_dinnerqueen_card_reads_apply_point_and_reels(self):
        body = """
        <div class="qz-dq-card campaign">
          <a class="qz-dq-card__link" href="/taste/1723046" title="[전국][프리미엄][릴스] 사주나루 전화타로 신청하기"></a>
          <p class="dday color-title"><strong><span>6</span>일 남음</strong></p>
          <p class="apply_badge"><span><strong>신청 11</strong><span>/</span><span>10</span></span></p>
          <p class="qz-caption-kr color-placeholder ellipsis">(사주나루) 상담에 필요한 3만 코인 제공</p>
          <p class="point_badge"><strong><span>+50,000</span><span>P</span></strong></p>
        </div>"""
        s = stats()
        items = c.parse_dinnerqueen(body, NOW, s)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["applicants"], 11)
        self.assertEqual(item["recruitCount"], 10)
        self.assertEqual(item["competitionRate"], 1.1)
        self.assertEqual(item["rewardPoint"], 50000)
        self.assertEqual(item["rewardText"], "(사주나루) 상담에 필요한 3만 코인 제공 · +50,000P")
        self.assertEqual(item["channel"], ["instagram", "reels"])

    def test_ringble_segment_reads_got_media_and_point(self):
        flight = (
            '{"href":"/campaign/9000378","className":"rn-k","children":['
            '["$","span",null,{"className":"rn-kind","children":"방문"}],'
            '["$","span",null,{"className":"rn-media bl","children":"인스타+릴스"}],'
            '["$","h3",null,{"title":"[인천/강화군] 강화누룽지닭강정","children":"[인천/강화군] 강화누룽지닭강정"}],'
            '["$","p",null,{"className":"rn-o","children":"[1인-2인] 누룽지닭강정 1개 (25,000원상당)"}],'
            '["$","p",null,{"className":"rn-stat rn-num","children":[[ "$","b",null,{"className":"rn-due","children":"4일 남음"}],'
            '["$","span",null,{"className":"rn-got","children":["신청 ",["$","b",null,{"children":"4"}]," / ","10","명"]}]]}],'
            '["$","div",null,{"className":"rn-pt rn-num","children":[["$","span",null,{"title":"링블포인트","children":[[ "$","i",null,{"children":"P"}],"1,000","P"]}],false]}]]'
            '}'
        )
        chunk = json.dumps(flight, ensure_ascii=False)
        page = f'<script>self.__next_f.push([1,{chunk}])</script>'
        s = stats()
        items = c.parse_ringble(page, NOW, s)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["region"], "인천")
        self.assertEqual(item["district"], "강화군")
        self.assertEqual(item["applicants"], 4)
        self.assertEqual(item["recruitCount"], 10)
        self.assertEqual(item["rewardPoint"], 1000)
        self.assertEqual(item["channel"], ["instagram", "reels"])
        self.assertEqual(item["activityType"], "visit")


class ChvuFieldTests(unittest.TestCase):
    def test_common_fields_match_chvu_row(self):
        row = {
            "campaignId": 208110, "status": "pending", "contentType": "short-form",
            "channel": "insta", "activity": "visit", "title": "[강원/강릉]일품복국 강릉점",
            "subtitle": "일품복국2인상", "rewardPoint": 0, "reviewerLimit": 15,
            "currentApplicants": 2, "closeAt": 1799280000000,
        }
        item = {
            "id": f"chvu-{row['campaignId']}", "source": "chvu", "sourceName": "체험뷰",
            "type": "visit", "region": "강원", "district": "강릉시", "title": "일품복국 강릉점",
            "offer": row["subtitle"], "closeAt": "2027-01-08T09:00:00+09:00",
            "closePrecision": "exact", "url": "https://chvu.co.kr/campaign/208110",
        }
        channel_values = [row["channel"]] + (["reels"] if row["contentType"] == "short-form" else [])
        c.apply_common_fields(
            item,
            applicants=c.to_int(row["currentApplicants"]),
            recruit_count=c.to_int(row["reviewerLimit"]),
            reward_text=c.reward_with_point(row["subtitle"], c.to_int(row["rewardPoint"])),
            reward_point=c.to_int(row["rewardPoint"]),
            channel=channel_values,
            activity_type="visit",
        )
        self.assertEqual(item["applicants"], 2)
        self.assertEqual(item["recruitCount"], 15)
        self.assertEqual(item["competitionRate"], 0.13)
        self.assertEqual(item["channel"], ["instagram", "reels"])
        self.assertIsNone(item["rewardPoint"])
        self.assertEqual(item["rewardText"], "일품복국2인상")


if __name__ == "__main__":
    unittest.main()
