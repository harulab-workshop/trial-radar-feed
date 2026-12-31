#!/usr/bin/env python3
"""0원 체험레이더 — 공개 목록 메타데이터 수집기

수집 원칙
- 공개 목록에서 메타데이터(제목·한 줄 제공내역·유형·지역·마감일·출처·원문 URL)만 수집한다.
- 이미지·본문은 내려받거나 저장하지 않는다. 상세 페이지는 요청하지 않는다.
  (체험뷰 상세 /campaign/{id} 는 robots.txt Disallow 대상이라 절대 요청하지 않는다.)
- 수집 전 각 사이트 robots.txt 를 먼저 확인하고, 허용되지 않은 경로는 요청하지 않는다.
- 사이트별 요청은 동시에 하지 않으며 요청 사이 1.5초 이상 기다린다.
- 403/429/타임아웃은 우회하지 않고 해당 소스만 건너뛴다(재시도 없음).
- 마감이 지난 항목은 저장하지 않는다.
- GitHub Actions 스케줄: 매일 19:00 UTC = 한국시간 04:00 (cron '0 19 * * *').

표준 라이브러리만 사용한다.
"""

from __future__ import annotations

import html as html_lib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
USER_AGENT = "TrialRadarBot/1.0 (+https://harulab-workshop.github.io/; buulkyung.kids@gmail.com)"

ROOT = Path(__file__).resolve().parent
OUT_PATH = ROOT / "data" / "trials.json"

# 요청 예절: 요청 사이 대기(초), 타임아웃(초), 체험뷰 최대 페이지 수
REQUEST_DELAY = float(os.environ.get("TRIAL_RADAR_DELAY", "1.5"))
REQUEST_TIMEOUT = float(os.environ.get("TRIAL_RADAR_TIMEOUT", "25"))
CHVU_MAX_PAGES = int(os.environ.get("TRIAL_RADAR_CHVU_PAGES", "3"))

SOURCE_NAMES = {
    "chvu": "체험뷰",
    "dinnerqueen": "디너의여왕",
    "ringble": "링블",
    "odiya": "어디야 체험단",
    "bom": "봄",
}

# ── 지역 정규화 ─────────────────────────────────────────────

SIDO = [
    "서울", "경기", "인천", "부산", "대구", "광주", "대전", "울산", "세종",
    "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주",
]

SIDO_ALIASES = {
    "서울특별시": "서울", "서울시": "서울",
    "부산광역시": "부산", "부산시": "부산",
    "대구광역시": "대구", "대구시": "대구",
    "인천광역시": "인천", "인천시": "인천",
    "광주광역시": "광주", "광주시": "광주",
    "대전광역시": "대전", "대전시": "대전",
    "울산광역시": "울산", "울산시": "울산",
    "세종특별자치시": "세종", "세종시": "세종",
    "경기도": "경기", "강원도": "강원", "강원특별자치도": "강원",
    "충청북도": "충북", "충청남도": "충남",
    "전라북도": "전북", "전북특별자치도": "전북",
    "전라남도": "전남", "경상북도": "경북", "경상남도": "경남",
    "제주특별자치도": "제주", "제주도": "제주",
}

# 광주광역시 5개 자치구 (전남광주 통합 표기에서 광주/전남을 가르는 데 쓴다)
GWANGJU_DISTRICTS = {"동구", "서구", "남구", "북구", "광산구"}

# 시·군 이름만 적힌 경우를 시·도로 옮기는 보조 표
CITY_TO_SIDO = {
    "수원": "경기", "성남": "경기", "고양": "경기", "용인": "경기", "부천": "경기",
    "안산": "경기", "안양": "경기", "남양주": "경기", "화성": "경기", "평택": "경기",
    "의정부": "경기", "파주": "경기", "시흥": "경기", "김포": "경기", "광명": "경기",
    "군포": "경기", "하남": "경기", "오산": "경기", "이천": "경기", "안성": "경기",
    "구리": "경기", "포천": "경기", "양주": "경기", "여주": "경기", "동두천": "경기",
    "과천": "경기", "가평": "경기", "연천": "경기", "양평": "경기",
    "춘천": "강원", "원주": "강원", "강릉": "강원", "속초": "강원",
    "청주": "충북", "충주": "충북", "제천": "충북",
    "천안": "충남", "아산": "충남", "서산": "충남", "논산": "충남",
    "전주": "전북", "익산": "전북", "군산": "전북", "정읍": "전북",
    "목포": "전남", "여수": "전남", "순천": "전남", "나주": "전남",
    "포항": "경북", "경주": "경북", "구미": "경북", "안동": "경북", "김천": "경북",
    "창원": "경남", "김해": "경남", "진주": "경남", "양산": "경남", "통영": "경남",
    "거제": "경남", "사천": "경남", "밀양": "경남",
    "제주시": "제주", "서귀포": "제주", "서귀포시": "제주",
}


def normalize_region(raw_sido: str | None = None, district: str | None = None) -> str:
    """시·도 이름 하나(17곳 중) 또는 '전국'으로 맞춘다."""
    s = re.sub(r"\s+", " ", (raw_sido or "")).strip()
    if not s or s in ("전국", "전국전체", "전체"):
        return "전국"

    # 전남·광주 통합 표기는 시·군·구로 갈라 광주/전남을 고른다.
    if s.startswith("전남광주") or s.startswith("광주전남"):
        d = (district or "").strip()
        return "광주" if d in GWANGJU_DISTRICTS else "전남"

    if s in SIDO:
        return s
    if s in SIDO_ALIASES:
        return SIDO_ALIASES[s]
    for sido in SIDO:
        if s.startswith(sido):
            return sido
    if s in CITY_TO_SIDO:
        return CITY_TO_SIDO[s]

    # "경북 경주" 처럼 시·도와 시·군이 한 문자열에 있는 경우
    tokens = [t for t in re.split(r"[\s/]+", s) if t]
    for token in tokens:
        if token in SIDO:
            return token
        if token in SIDO_ALIASES:
            return SIDO_ALIASES[token]
        if token in CITY_TO_SIDO:
            return CITY_TO_SIDO[token]
    return "전국"


# ── HTTP (한 번에 요청 하나, 요청 사이 대기) ────────────────

class FetchError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class SourceSkipped(Exception):
    """robots.txt 등으로 이번 실행에서 요청하지 않은 경우."""


_last_request_at = 0.0


def _wait_turn() -> None:
    global _last_request_at
    elapsed = time.monotonic() - _last_request_at
    if _last_request_at and elapsed < REQUEST_DELAY:
        time.sleep(REQUEST_DELAY - elapsed)


def http_get(url: str, accept: str = "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8") -> str:
    """GET 한 번. 403/429/타임아웃 등은 재시도하지 않고 FetchError로 올린다."""
    global _last_request_at
    _wait_turn()
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": accept,
            "Accept-Language": "ko-KR,ko;q=0.9",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            raw = response.read()
            charset = response.headers.get_content_charset() or "utf-8"
            return raw.decode(charset, errors="replace")
    except urllib.error.HTTPError as error:
        raise FetchError(f"HTTP {error.code}", status=error.code) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise FetchError(f"연결 실패/타임아웃: {error}") from error
    finally:
        _last_request_at = time.monotonic()


def robots_allows(robots_url: str, target_url: str) -> str:
    """robots.txt를 먼저 받아 확인한다. 허용이면 빈 문자열, 아니면 사유를 돌려준다."""
    try:
        text = http_get(robots_url, accept="text/plain,*/*;q=0.8")
    except FetchError as error:
        # robots.txt 자체를 못 받으면 규칙을 알 수 없으므로 요청하지 않는다.
        raise SourceSkipped(f"robots.txt 확인 불가({error})") from error

    parser = urllib.robotparser.RobotFileParser()
    parser.parse(text.splitlines())
    if not parser.can_fetch(USER_AGENT, target_url):
        raise SourceSkipped(f"robots.txt에서 이 경로를 막고 있음: {urllib.parse.urlparse(target_url).path}")
    return ""


# ── 텍스트 도우미 ───────────────────────────────────────────

def clean_text(value: str | None) -> str:
    if not value:
        return ""
    text = html_lib.unescape(value)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text).strip()


def first_line(value: str | None) -> str:
    if not value:
        return ""
    text = clean_text(value)
    return text


def truncate(text: str, limit: int = 90) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def parse_dday_text(text: str | None, now: datetime) -> str | None:
    """'3일 남음' 같은 상대 표기를 KST 기준 마감 ISO 시각으로 바꾼다."""
    if not text:
        return None
    compact = re.sub(r"\s+", "", clean_text(text))
    today = now.astimezone(KST).date()

    m = re.search(r"(\d+)일남음", compact)
    if m:
        d = today + timedelta(days=int(m.group(1)))
        return f"{d.isoformat()}T23:59:59+09:00"
    if ("오늘" in compact and ("마감" in compact or "까지" in compact)) or compact.upper() == "D-DAY":
        return f"{today.isoformat()}T23:59:59+09:00"
    m = re.search(r"(\d+)시간남음", compact)
    if m:
        d = now.astimezone(KST) + timedelta(hours=int(m.group(1)))
        return d.replace(microsecond=0).isoformat()
    m = re.search(r"D-(\d+)", compact.upper())
    if m:
        d = today + timedelta(days=int(m.group(1)))
        return f"{d.isoformat()}T23:59:59+09:00"
    return None


def is_expired(close_at: str, now: datetime) -> bool:
    try:
        close_dt = datetime.fromisoformat(close_at)
    except ValueError:
        return True
    if close_dt.tzinfo is None:
        close_dt = close_dt.replace(tzinfo=KST)
    return close_dt <= now.astimezone(KST)


def infer_type_from_text(text: str) -> str:
    """제목·태그에 드러난 유형 단서로 유형을 정한다."""
    if "기자단" in text:
        return "reporter"
    if "구매형" in text or "구매평" in text or "페이백" in text:
        return "purchase"
    if "배송형" in text or "[배송]" in text or "배달" in text:
        return "delivery"
    return "visit"


# ── 소스 1: 체험뷰 (공개 JSON 목록 API) ─────────────────────
# robots.txt: Disallow /campaign/  → 상세 페이지는 요청 금지. 목록 API(/v2/campaigns)만 쓴다.

CHVU_ROBOTS = "https://chvu.co.kr/robots.txt"
CHVU_LIST_URL = (
    "https://chvu.co.kr/v2/campaigns"
    "?category=search&searchQuery=&recruitingOnly=true&sort=-created&page={page}&count=100"
)
CHVU_DETAIL_URL = "https://chvu.co.kr/campaign/{campaign_id}"
CHVU_ACTIVITY_TO_TYPE = {
    "visit": "visit",
    "delivery": "delivery",
    "report": "reporter",
    "purchase": "purchase",
    "buy": "purchase",
    "misc": "etc",
    "etc": "etc",
}


def collect_chvu(now: datetime, stats: dict) -> list[dict]:
    robots_allows(CHVU_ROBOTS, CHVU_LIST_URL.format(page=1))
    items: list[dict] = []
    for page in range(1, CHVU_MAX_PAGES + 1):
        url = CHVU_LIST_URL.format(page=page)
        try:
            body = http_get(url, accept="application/json")
        except FetchError as error:
            stats["requests"] += 1
            if page == 1:
                raise
            stats["note"] = f"{page}페이지 건너뜀({error})"
            break
        stats["requests"] += 1
        try:
            payload = json.loads(body)
        except json.JSONDecodeError as error:
            if page == 1:
                raise FetchError("목록 JSON을 읽지 못함") from error
            stats["note"] = f"{page}페이지 JSON 오류"
            break

        rows = payload.get("data") or []
        for row in rows:
            stats["parsed"] += 1
            campaign_id = row.get("campaignId")
            title = clean_text(row.get("title"))
            if not campaign_id or not title:
                stats["invalid"] += 1
                continue
            close_ms = row.get("closeAt")
            try:
                close_dt = datetime.fromtimestamp(int(close_ms) / 1000, tz=KST)
            except (TypeError, ValueError, OverflowError, OSError):
                stats["invalid"] += 1
                continue
            close_at = close_dt.replace(microsecond=0).isoformat()
            if is_expired(close_at, now):
                stats["expired"] += 1
                continue

            activity = str(row.get("activity") or "").strip().lower()
            type_key = CHVU_ACTIVITY_TO_TYPE.get(activity)
            if type_key is None:
                type_key = infer_type_from_text(title)
            region_raw = row.get("region") or {}
            district = clean_text(region_raw.get("sigungu"))
            region = normalize_region(region_raw.get("sido"), district)

            # "[경기/부천]인히어센트 부천대점" → 지역 배지는 따로 보여주므로 제목에서 지역 괄호만 뗀다.
            display_title = title
            prefix = re.match(r"^\s*\[([^\]]+)\]\s*(.*)$", title)
            if prefix:
                bracket, rest = prefix.group(1).strip(), prefix.group(2).strip()
                head = re.split(r"[/\s]+", bracket)[0]
                looks_like_region = (
                    head in SIDO or head in SIDO_ALIASES or head in CITY_TO_SIDO or head.startswith("전남광주")
                )
                looks_like_tag = head in ("기자단", "구매형체험단", "구매형", "배송형", "방문형", "체험단")
                if (looks_like_region or looks_like_tag) and rest:
                    display_title = rest
                    if looks_like_region and not district and "/" in bracket:
                        district = bracket.split("/", 1)[1].strip()

            items.append(
                {
                    "id": f"chvu-{campaign_id}",
                    "source": "chvu",
                    "sourceName": SOURCE_NAMES["chvu"],
                    "type": type_key,
                    "region": region,
                    "district": district,
                    "title": truncate(display_title, 80),
                    "offer": truncate(first_line(row.get("subtitle")), 90),
                    "closeAt": close_at,
                    "closePrecision": "exact",
                    "url": CHVU_DETAIL_URL.format(campaign_id=campaign_id),
                }
            )
        if len(rows) < 100:
            break
    return items


# ── 소스 2: 디너의여왕 (/taste SSR) ─────────────────────────

DQ_ROBOTS = "https://dinnerqueen.net/robots.txt"
DQ_LIST_URL = "https://dinnerqueen.net/taste"
DQ_ORIGIN = "https://dinnerqueen.net"


def _dq_type_from_tags(tags: list[str], title: str) -> str:
    joined = " ".join(tags)
    if "기자단" in joined:
        return "reporter"
    if any(t in ("배송", "배달", "배송형") for t in tags):
        return "delivery"
    if any(t in ("페이백", "구매", "구매평", "구매형") for t in tags):
        return "purchase"
    if "기자단" in title:
        return "reporter"
    return "visit"


def collect_dinnerqueen(now: datetime, stats: dict) -> list[dict]:
    robots_allows(DQ_ROBOTS, DQ_LIST_URL)
    body = http_get(DQ_LIST_URL)
    stats["requests"] += 1

    cards = re.split(r'<div class="qz-dq-card campaign', body)[1:]
    items: list[dict] = []
    for card in cards:
        link = re.search(r'href="(/taste/(\d+))"', card)
        if not link:
            continue
        stats["parsed"] += 1
        href, taste_id = link.group(1), link.group(2)

        title_attr = re.search(r'title="([^"]*)"', card)
        raw_title = clean_text(title_attr.group(1)) if title_attr else ""
        if not raw_title:
            stats["invalid"] += 1
            continue

        # "[경북 경주][프리미엄][릴스] 황남십원빵 본점 신청하기" → 태그 / 지역 / 이름
        tags = re.findall(r"\[([^\]]+)\]", raw_title)
        region = "전국"
        district = ""
        region_found = False
        for tag in tags:
            tag_parts = re.split(r"[/\s]+", tag.strip())
            first_token = tag_parts[0]
            looks_like_region = (
                tag.strip() == "전국"
                or first_token in SIDO
                or first_token in SIDO_ALIASES
                or first_token in CITY_TO_SIDO
                or first_token.startswith("전남광주")
            )
            if looks_like_region and not region_found:
                district = tag_parts[1] if len(tag_parts) > 1 else ""
                region = normalize_region(first_token, district)
                region_found = True

        stripped = re.sub(r"^\s*(?:\[[^\]]*\]\s*)+", "", raw_title)
        stripped = re.sub(r"\s*신청하기\s*$", "", stripped).strip() or raw_title
        type_key = _dq_type_from_tags(tags, raw_title)

        dday_match = re.search(r'<p class="dday[^>]*>(.*?)</p>', card, re.S)
        close_at = parse_dday_text(dday_match.group(1) if dday_match else "", now)
        if not close_at:
            stats["invalid"] += 1
            continue
        if is_expired(close_at, now):
            stats["expired"] += 1
            continue

        offer_match = re.search(
            r'<p class="qz-caption-kr color-placeholder[^"]*">(.*?)</p>', card, re.S
        )
        offer_raw = offer_match.group(1) if offer_match else ""
        offer = truncate(clean_text(offer_raw.split("\n")[0]), 90)

        items.append(
            {
                "id": f"dinnerqueen-{taste_id}",
                "source": "dinnerqueen",
                "sourceName": SOURCE_NAMES["dinnerqueen"],
                "type": type_key,
                "region": region,
                "district": district,
                "title": truncate(stripped, 80),
                "offer": offer,
                "closeAt": close_at,
                "closePrecision": "day",
                "url": DQ_ORIGIN + href,
            }
        )
    return items


# ── 소스 3: 링블 (/list/closing SSR) ────────────────────────

RINGBLE_ROBOTS = "https://www.ringble.co.kr/robots.txt"
RINGBLE_LIST_URL = "https://www.ringble.co.kr/list/closing"
RINGBLE_ORIGIN = "https://www.ringble.co.kr"
RINGBLE_KIND_TO_TYPE = {
    "방문": "visit",
    "제품": "delivery",
    "배송": "delivery",
    "기자단": "reporter",
    "구매평": "purchase",
    "구매": "purchase",
    "기타": "etc",
}


def _decode_next_f_chunks(page: str) -> str:
    chunks = re.findall(r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', page, re.S)
    parts: list[str] = []
    for chunk in chunks:
        try:
            parts.append(json.loads(chunk))
        except json.JSONDecodeError:
            continue
    return "".join(parts)


def _json_string(value: str) -> str:
    try:
        return json.loads('"' + value + '"')
    except json.JSONDecodeError:
        return value


def collect_ringble(now: datetime, stats: dict) -> list[dict]:
    robots_allows(RINGBLE_ROBOTS, RINGBLE_LIST_URL)
    page = http_get(RINGBLE_LIST_URL)
    stats["requests"] += 1

    flight = _decode_next_f_chunks(page)
    starts = list(re.finditer(r'\{"href":"/campaign/(\d+)","className":"rn-k"', flight))
    seen: set[str] = set()
    items: list[dict] = []
    for index, match in enumerate(starts):
        campaign_id = match.group(1)
        if campaign_id in seen:
            continue
        seen.add(campaign_id)
        end = starts[index + 1].start() if index + 1 < len(starts) else min(len(flight), match.start() + 8000)
        segment = flight[match.start():end]
        stats["parsed"] += 1

        title_match = re.search(r'"h3",null,\{"title":"((?:[^"\\]|\\.)*)"', segment)
        kind_match = re.search(r'"className":"rn-kind","children":"([^"]*)"', segment)
        due_match = re.search(r'"className":"rn-due","children":"([^"]*)"', segment)
        offer_match = re.search(r'"className":"rn-o","children":"((?:[^"\\]|\\.)*)"', segment)
        if not title_match or not due_match:
            stats["invalid"] += 1
            continue

        raw_title = clean_text(_json_string(title_match.group(1)))
        kind = kind_match.group(1) if kind_match else ""
        close_at = parse_dday_text(due_match.group(1), now)
        if not close_at:
            stats["invalid"] += 1
            continue
        if is_expired(close_at, now):
            stats["expired"] += 1
            continue

        region = "전국"
        district = ""
        title = raw_title
        prefix = re.match(r"^\s*\[([^\]]+)\]\s*(.*)$", raw_title)
        if prefix:
            bracket, rest = prefix.group(1).strip(), prefix.group(2).strip()
            parts = re.split(r"[/·|]", bracket)
            first_token = re.split(r"[\s]+", parts[0].strip())[0] if parts else ""
            looks_like_region = (
                bracket == "전국"
                or first_token in SIDO
                or first_token in SIDO_ALIASES
                or first_token in CITY_TO_SIDO
                or first_token.startswith("전남광주")
            )
            if looks_like_region:
                district = parts[1].strip() if len(parts) > 1 else ""
                region = normalize_region(parts[0], district)
                title = rest or raw_title

        type_key = RINGBLE_KIND_TO_TYPE.get(kind.strip())
        if type_key is None:
            type_key = infer_type_from_text(f"{kind} {title}")

        offer = truncate(clean_text(_json_string(offer_match.group(1))) if offer_match else "", 90)

        items.append(
            {
                "id": f"ringble-{campaign_id}",
                "source": "ringble",
                "sourceName": SOURCE_NAMES["ringble"],
                "type": type_key,
                "region": region,
                "district": district,
                "title": truncate(title, 80),
                "offer": offer,
                "closeAt": close_at,
                "closePrecision": "day",
                "url": f"{RINGBLE_ORIGIN}/campaign/{campaign_id}",
            }
        )
    return items


# ── 소스 4: 어디야 체험단 RSS ───────────────────────────────

ODIYA_ROBOTS = "https://odiya.kr/robots.txt"
ODIYA_RSS_URL = "https://odiya.kr/happyproduct_rss.php?category="


def _odiya_offer(description: str) -> str:
    body = re.sub(r"<style.*?</style>", "", description, flags=re.S)
    bar = re.search(r"<td[^>]*class=\"bar\"[^>]*>\s*제공내역\s*[:：]\s*(.*?)</td>", body, re.S)
    if bar:
        return truncate(clean_text(bar.group(1)), 90)
    point_row = re.search(
        r"<th[^>]*>\s*포인트\s*</th>\s*<td[^>]*>(.*?)</td>", body, re.S
    )
    if point_row:
        point = clean_text(point_row.group(1))
        if point:
            return truncate("포인트 " + point, 90)
    return ""


def _parse_rfc822_date(text: str) -> datetime | None:
    value = re.sub(r"\s+", " ", (text or "")).strip()
    if not value:
        return None
    for fmt in ("%a, %d %b %Y %H:%M:%S", "%a, %d %b %Y %H:%M:%S %z", "%Y-%m-%d %H:%M:%S"):
        try:
            parsed = datetime.strptime(value, fmt)
            return parsed.replace(tzinfo=KST) if parsed.tzinfo is None else parsed.astimezone(KST)
        except ValueError:
            continue
    return None


def collect_odiya(now: datetime, stats: dict) -> list[dict]:
    robots_allows(ODIYA_ROBOTS, ODIYA_RSS_URL)
    body = http_get(ODIYA_RSS_URL, accept="application/rss+xml,application/xml;q=0.9,*/*;q=0.8")
    stats["requests"] += 1
    stats["note"] = "RSS pubDate를 마감일로 해석"

    items: list[dict] = []
    for raw_item in re.findall(r"<item>(.*?)</item>", body, re.S):
        stats["parsed"] += 1
        title_m = re.search(r"<title><!\[CDATA\[(.*?)\]\]></title>", raw_item, re.S)
        link_m = re.search(r"<link><!\[CDATA\[(.*?)\]\]></link>", raw_item, re.S)
        desc_m = re.search(r"<description><!\[CDATA\[(.*?)\]\]></description>", raw_item, re.S)
        pub_m = re.search(r"<pubDate>(.*?)</pubDate>", raw_item, re.S)
        if not title_m or not link_m:
            stats["invalid"] += 1
            continue
        raw_title = clean_text(title_m.group(1))
        link = clean_text(link_m.group(1))
        if not raw_title or not link.startswith("http"):
            stats["invalid"] += 1
            continue

        deadline = _parse_rfc822_date(pub_m.group(1) if pub_m else "")
        if deadline is None:
            stats["invalid"] += 1
            continue
        close_at = f"{deadline.date().isoformat()}T23:59:59+09:00"
        if is_expired(close_at, now):
            stats["expired"] += 1
            continue

        # 제목 "[제주 서귀포] 낭불갈비 2차" / "[기자단] 월화수육"
        region = "전국"
        district = ""
        title = raw_title
        type_key = "visit"
        prefix = re.match(r"^\s*\[([^\]]+)\]\s*(.*)$", raw_title)
        if prefix:
            bracket, rest = prefix.group(1).strip(), prefix.group(2).strip()
            if "기자단" in bracket:
                type_key = "reporter"
            else:
                parts = re.split(r"[\s/]+", bracket)
                first_token = parts[0]
                if (
                    bracket == "전국"
                    or first_token in SIDO
                    or first_token in SIDO_ALIASES
                    or first_token in CITY_TO_SIDO
                ):
                    district = parts[1] if len(parts) > 1 else ""
                    region = normalize_region(first_token, district)
            title = rest or raw_title

        offer = _odiya_offer(desc_m.group(1) if desc_m else "")
        number_m = re.search(r"number=(\d+)", link)
        source_id = number_m.group(1) if number_m else link

        items.append(
            {
                "id": f"odiya-{source_id}",
                "source": "odiya",
                "sourceName": SOURCE_NAMES["odiya"],
                "type": type_key,
                "region": region,
                "district": district,
                "title": truncate(title, 80),
                "offer": offer,
                "closeAt": close_at,
                "closePrecision": "day",
                "url": link,
            }
        )
    return items


# ── 실행 ────────────────────────────────────────────────────

SOURCES = [
    {"key": "chvu", "name": SOURCE_NAMES["chvu"], "collect": collect_chvu,
     "robots": CHVU_ROBOTS, "url": CHVU_LIST_URL.format(page=1)},
    {"key": "dinnerqueen", "name": SOURCE_NAMES["dinnerqueen"], "collect": collect_dinnerqueen,
     "robots": DQ_ROBOTS, "url": DQ_LIST_URL},
    {"key": "ringble", "name": SOURCE_NAMES["ringble"], "collect": collect_ringble,
     "robots": RINGBLE_ROBOTS, "url": RINGBLE_LIST_URL},
    {"key": "odiya", "name": SOURCE_NAMES["odiya"], "collect": collect_odiya,
     "robots": ODIYA_ROBOTS, "url": ODIYA_RSS_URL},
]


def load_previous_first_seen() -> dict[str, str]:
    try:
        previous = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    result: dict[str, str] = {}
    for item in previous.get("items") or []:
        item_id = item.get("id")
        seen = item.get("firstSeen")
        if isinstance(item_id, str) and isinstance(seen, str):
            result[item_id] = seen
    return result


def dedupe(items: list[dict]) -> list[dict]:
    """id가 같거나 (출처·제목·제공내역·지역·마감일)이 완전히 같은 항목은 하나만 남긴다."""
    seen_ids: set[str] = set()
    seen_signatures: set[tuple[str, str, str, str, str]] = set()
    result: list[dict] = []
    for item in items:
        signature = (
            item["source"],
            item["title"],
            item["offer"],
            item["region"],
            item["closeAt"],
        )
        if item["id"] in seen_ids or signature in seen_signatures:
            continue
        seen_ids.add(item["id"])
        seen_signatures.add(signature)
        result.append(item)
    return result


def run(now: datetime | None = None) -> dict:
    now = now or datetime.now(KST)
    today = now.astimezone(KST).date().isoformat()
    previous = load_previous_first_seen()

    all_items: list[dict] = []
    source_stats: list[dict] = []
    for source in SOURCES:
        stats = {
            "key": source["key"],
            "name": source["name"],
            "status": "ok",
            "requests": 0,
            "parsed": 0,
            "kept": 0,
            "expired": 0,
            "invalid": 0,
            "note": "",
        }
        try:
            items = source["collect"](now, stats)
        except SourceSkipped as skipped:
            stats["status"] = "skipped"
            stats["note"] = str(skipped)
            items = []
        except FetchError as error:
            stats["status"] = "failed"
            stats["note"] = str(error)
            items = []
        except Exception as error:  # 예상하지 못한 오류도 그 소스만 건너뛴다.
            stats["status"] = "failed"
            stats["note"] = f"처리 오류: {type(error).__name__}: {error}"
            items = []
        stats["kept"] = len(items)
        all_items.extend(items)
        source_stats.append(stats)
        print(
            f"[{stats['status']}] {stats['name']}: parsed={stats['parsed']} kept={stats['kept']} "
            f"expired={stats['expired']} invalid={stats['invalid']} requests={stats['requests']} "
            f"{stats['note']}",
            file=sys.stderr,
        )

    items = dedupe(all_items)
    deduped = len(all_items) - len(items)
    for item in items:
        item["firstSeen"] = previous.get(item["id"], today)
    items.sort(key=lambda it: (it["closeAt"], it["source"], it["id"]))

    feed = {
        "schema": 1,
        "title": "0원 체험레이더 체험단 피드",
        "generatedAt": now.astimezone(KST).replace(microsecond=0).isoformat(),
        "count": len(items),
        "deduped": deduped,
        "sources": source_stats,
        "items": items,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(feed, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {OUT_PATH} ({len(items)} items, {OUT_PATH.stat().st_size} bytes)", file=sys.stderr)
    return feed


if __name__ == "__main__":
    run()
