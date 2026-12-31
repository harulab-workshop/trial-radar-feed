# 0원 체험레이더 체험단 피드 (`trial-radar-feed`)

토스 미니앱 **「0원 체험레이더」**(`trial-radar`)가 읽는 전국 체험단 공개 목록 피드예요.
매일 **한국시간 04:00**(UTC 19:00)에 GitHub Actions가 공개 목록을 한 번만 읽고, 메타데이터만 골라 `data/trials.json`에 저장해요.

- 앱이 읽는 주소: <https://raw.githubusercontent.com/harulab-workshop/trial-radar-feed/main/data/trials.json>
- 저장소: <https://github.com/harulab-workshop/trial-radar-feed>

## 수집 원칙

- **메타데이터만**: 제목, 한 줄 제공내역, 유형, 지역(시·도 + 시·군·구), 마감일, 출처, 원문 URL만 저장해요.
- **이미지·본문 없음**: 썸네일 이미지를 내려받거나 저장·재배포하지 않고, 상세 본문도 복제하지 않아요. 앱 카드는 색 배지로만 꾸미고, 자세한 내용은 카드의 `원문 보기` 링크로 넘겨요.
- **robots.txt 먼저**: 매 실행마다 각 사이트의 `robots.txt`를 먼저 받아 확인하고, 막힌 경로는 요청하지 않아요. robots.txt를 못 받으면 그 소스는 건너뛰어요.
  - 체험뷰는 `Disallow: /campaign/`이라 상세 페이지(`/campaign/{id}`)는 요청하지 않고, 목록 JSON API(`/v2/campaigns`)만 써요. 앱의 원문 링크는 사용자가 직접 여는 주소예요.
- **요청 예절**: 동시 요청 없이 순서대로, 요청 사이 1.5초 대기(`TRIAL_RADAR_DELAY`로 조정 가능). 하루 1회 실행.
- **우회 없음**: 403/429/타임아웃이면 재시도·UA 위장·프록시 없이 그 소스만 건너뛰고 `sources[].status`에 `failed`로 남겨요.
- **마감 지난 항목 제외**: 수집 시점에 마감이 지난 항목은 저장하지 않아요.
- **User-Agent**: `TrialRadarBot/1.0 (+https://harulab-workshop.github.io/; buulkyung.kids@gmail.com)`
- **로그인·계정 데이터 없음**: 쿠키·회원 정보는 쓰지 않아요. 신청 인원은 카드에 공개된 집계 숫자(예: `신청 4 / 모집 10`)만 읽어요.
- **수익화 전 재검토**: 체험뷰(약관 제10조g), 레뷰(제9조e), 리뷰노트(운영정책 제6조), 포블로그 등은 광고·수익화를 붙이기 전에 각 약관/제휴를 다시 확인해야 해요.

## 수집 소스 (7곳)

| 키 | 이름 | 읽는 페이지 | 비고 |
|---|---|---|---|
| `chvu` | 체험뷰 | `chvu.co.kr/v2/campaigns?...&recruitingOnly=true&sort=-created&page=1..3&count=100` | 공개 JSON API, 최대 3페이지(300건). `activity`로 유형, `channel`·`contentType`으로 채널, `currentApplicants`/`reviewerLimit`로 경쟁률, `rewardPoint`를 함께 수집. |
| `dinnerqueen` | 디너의여왕 | `dinnerqueen.net/taste` (SSR 30건) | 제목 꼬리표 `[지역][프리미엄][릴스]`로 지역·채널, `N일 남음`으로 마감일, 카드의 `신청 N / M`·`+N P` 배지를 함께 뽑아요. |
| `ringble` | 링블 | `www.ringble.co.kr/list/closing` (SSR, Next.js flight 데이터 60건) | `rn-kind`(유형), 제목 `[지역/시군구]`, `rn-media`(채널), `rn-got`(신청/모집), `rn-pt`(링블포인트)를 함께 뽑아요. |
| `odiya` | 어디야 체험단 | `odiya.kr/happyproduct_rss.php?category=` (공식 RSS 30건) | 제목 `[지역]`·`[기자단]`으로 지역·유형, `제공내역 :` 줄을 뽑아요. 경쟁률·채널·주소는 없어 `null`/`[]`로 둬요. **RSS `pubDate`를 마감일로 해석**해요. |
| `keyplat` | 키플랫 | `www.keyplat.net/review_campaign_list.php` (+`?page=2`, SSR 70건/페이지, 최대 2페이지) | 카드의 채널(`sns`), `[시도/시군구]` 제목, 제공내역, `D-Day N`, `신청/모집`, 유형(`option2`), 포인트를 뽑아요. |
| `assaview` | 아싸뷰 | `assaview.co.kr/campaign_list.php` (+`?page=2`, SSR 20건/페이지, 최대 2페이지) | `data-countdown1`의 **정확한 마감일시**(분 단위), `[시도 시군구]` 제목, 제공내역, `신청/모집`, 유형, 채널 아이콘(`review_type_icon`)을 뽑아요. |
| `ohmyblog` | 오마이블로그 | `www.ohmyblog.co.kr/api/web/campaign/new?page=1..3` (공개 JSON API, 20건/페이지, 최대 3페이지) | 제목·유형(방문/제품)·모집인원(`app_recruitCount`)·모집기간(`app_recruitEndDate`)·제공내역(`supplyItem`)·채널(`content_type`/`sns_platforms`). 신청 인원 필드는 없어요. |

보류한 곳: **가보자체험단**은 robots.txt가 상세(`/cmp`)·AJAX(`/ajax`)를 막아 목록만으로는 부족해 넣지 않았어요. **츄블**·**강남맛집**은 robots/해외 IP 제약으로 보류, **파인앳플**은 서비스 종료.

수집하지 않고 앱의 **바로가기 탭**에서 안내만 하는 곳: 11번가 체험단, 무신사 체험단, 올리브영 탑리뷰어(앱 전용), 쿠팡 체험단(초대 전용), 레뷰, 리뷰노트, 서울오빠, 미블, 포블로그, 클라우드리뷰, 강남맛집.

## `data/trials.json` 구조 (schema 2)

```jsonc
{
  "schema": 2,
  "title": "0원 체험레이더 체험단 피드",
  "generatedAt": "2026-12-31T19:30:34+09:00",
  "count": 581,
  "deduped": 33,
  "sources": [
    {
      "key": "chvu", "name": "체험뷰",
      "status": "ok",            // ok | skipped(robots 등) | failed(HTTP 오류·타임아웃)
      "requests": 3, "parsed": 300, "kept": 300, "expired": 0, "invalid": 0,
      "note": ""
    }
  ],
  "items": [
    {
      "id": "chvu-208127",          // 출처 + 원본 id (중복 제거 키)
      "source": "chvu",
      "sourceName": "체험뷰",
      "type": "visit",              // visit | delivery | reporter | purchase | etc
      "region": "경기",             // 17개 시·도 중 하나 또는 "전국"
      "district": "부천시",         // 시·군·구(없으면 "")
      "title": "인히어센트 부천대점(맨즈헤어샵)",
      "offer": "남자 펌 / 남자 다운펌 중 택1(가이드라인 참고)",  // 한 줄 제공내역, 최대 90자
      "closeAt": "2027-01-03T09:00:00+09:00",   // 마감 시각 (KST ISO 8601)
      "closePrecision": "exact",    // exact(시각까지) | day(그날 23:59:59 기준)
      "url": "https://chvu.co.kr/campaign/208127",  // 원문 주소 (앱이 직접 요청하지 않음)
      "firstSeen": "2026-12-31",     // 이 피드에 처음 들어온 날 (앱 '최신순' 정렬에 사용)

      // ── v2.0 메타데이터 (모르는 값은 추측하지 않고 null / [] 로 둠) ──
      "applicants": 2,              // 신청 인원 (없으면 null)
      "recruitCount": 15,           // 모집 인원 (없으면 null)
      "competitionRate": 0.13,      // 신청/모집 비율 (소수 둘째 자리, 계산 불가하면 null)
      "rewardText": "남자 펌 / 남자 다운펌 중 택1 · +3,000P",  // 제공내역/상당가 한 줄 (최대 120자)
      "rewardPoint": 3000,          // 포인트 제공 (없으면 null)
      "channel": ["blog"],          // blog | instagram | reels | clip | youtube | shorts | tiktok | shop
      "activityType": "visit"       // visit | delivery | report | other
    }
  ]
}
```

- 예전 앱(v1.x)은 새 필드를 몰라도 기존 필드만 읽어 그대로 동작해요(하위 호환).
- `channel`: `blog`(블로그) · `instagram` · `reels`(릴스) · `clip`(클립) · `youtube` · `shorts` · `tiktok` · `shop`(쇼핑몰). `인스타+릴스`는 `["instagram","reels"]`.
- `activityType`: 체험/제공 방식 — `visit`(방문) · `delivery`(배송·제품) · `report`(기자단) · `other`(구매·기타).
- `competitionRate`는 비율 자체(`신청/모집`)라 앱에서 `%`나 `:1`로 표시해요. 모집 인원이 없거나 0이면 `null`.
- 추측 금지: 어디야(경쟁률·채널), 오마이블로그(신청 인원)처럼 목록에 없는 값은 지어내지 않아요.

- `firstSeen`은 이전 `data/trials.json`에 같은 `id`가 있으면 그 값을 이어받고, 새로 등장한 항목만 실행일로 적어요.
- 중복은 `id`가 같거나 `(source, title, offer, region, closeAt)`이 모두 같은 경우 하나만 남겨요(`deduped`에 제거 수 기록).
- 지역 정규화: `전남광주통합특별시`처럼 합쳐진 표기는 시·군·구(광주 5개 자치구 여부)로 갈라 `광주`/`전남`을 고르고, 시·군 이름만 있는 경우는 시·도로 옮겨요.
- 유형: `visit`(방문형) · `delivery`(배송형) · `reporter`(기자단) · `purchase`(구매형) · `etc`(기타).

## 로컬 실행

```bash
python3 collector.py        # 표준 라이브러리만 사용, data/trials.json 갱신
TRIAL_RADAR_DELAY=0 python3 collector.py   # 대기 시간 조정(테스트용)
python3 -m unittest test_collector -v       # 파서·메타데이터 테스트
```

페이지 수 환경변수: `TRIAL_RADAR_CHVU_PAGES`(기본 3) · `TRIAL_RADAR_KEYPLAT_PAGES`(2) · `TRIAL_RADAR_ASSAVIEW_PAGES`(2) · `TRIAL_RADAR_OHMYBLOG_PAGES`(3).

## 자동 수집 (`cron: '0 19 * * *'`)

`.github/workflows/collect.yml`이 매일 19:00 UTC(= 한국시간 04:00)에 `collector.py`를 돌리고 `data/trials.json`이 바뀌면 자동 커밋·푸시해요. Actions 탭의 **Run workflow**(`workflow_dispatch`)로 수동 실행도 할 수 있어요.

## 알려진 한계

- 디너의여왕·링블·어디야는 페이지에 절대 마감 시각이 없어 `N일 남음`·`pubDate`로 날짜만 계산해요(`closePrecision: "day"`). 실제 마감 시각은 원문에서 확인해야 해요.
- 체험뷰는 최신 등록순 3페이지(300건)만 읽어요. 전체 700건을 다 읽지는 않아요.
- 어디야 RSS `pubDate`는 페이지에 마감일 설명이 따로 없어 마감일로 해석한 값이에요. 실제와 다르면 원문 확인이 필요해요.
- 키플랫·아싸뷰·오마이블로그는 v2.0에서 새로 자동 수집을 시작했어요. 키플랫·아싸뷰 약관에는 체험뷰와 같은 "영리 목적 이용 금지" 조항이 있어 **광고 수익화 전에 약관/제휴 확인**이 필요해요. 오마이블로그는 약관 링크를 홈에서 확인하지 못했어요.
- 키플랫·아싸뷰는 기본 2페이지까지만 읽어요(`TRIAL_RADAR_*_PAGES`로 조정). 오마이블로그는 기본 3페이지(60건)까지.
- 아싸뷰 카드 1건은 쿠팡 연동형(`coupang_wow_card`)이라 마감일시 구조가 달라 건너뛰어요(`invalid` 1건).
- 키플랫·아싸뷰·오마이블로그 제목의 시·군·구 표기(예: `여주`, `평창군`)는 사이트가 적은 그대로 저장해요. 앱의 시·군·구 정규화(`여주`↔`여주시`)가 묶어 보여 줘요.
- 키플랫·링블·디너의여왕은 `N일 남음`·`D-Day N` 표기라 마감일만 정확하고 시각은 그날 23:59:59로 계산해요.
- 각 사이트 개편으로 목록 구조가 바뀌면 해당 소스가 `invalid`로 늘고 `kept`가 줄 수 있어요. `sources` 통계와 Actions 로그의 `[상태]` 줄로 확인해요.
