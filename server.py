# [셀 23] 도서관 운영 정보 MCP 서버 (실제 공공데이터: 전국도서관표준데이터)
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from fastmcp import FastMCP

mcp = FastMCP("도서관 운영 정보 서버")

API_URL = os.environ.get("LIBRARY_API_URL", "https://api.data.go.kr/openapi/tn_pubr_public_lbrry_api")
SOURCE = "공공데이터포털 전국도서관표준데이터 (도서관 운영 정보 서버)"
_cache = None


def _now():
    return datetime.now(ZoneInfo("Asia/Seoul")).isoformat(timespec="seconds")


def _field(raw, key):
    want = key.replace("_", "").lower()
    for k, v in raw.items():
        if k.replace("_", "").lower() == want:
            return v
    return None


def _clean(value):
    text = str(value).strip() if value is not None else ""
    return text or None


def _load():
    global _cache
    if _cache is not None:
        return _cache
    key = os.environ.get("PUBLIC_DATA_KEY")
    if not key:
        raise RuntimeError("서버에 PUBLIC_DATA_KEY 환경 변수가 설정되지 않았습니다.")
    records = []
    for page in range(1, 21):
        res = requests.get(API_URL, params={"serviceKey": key, "pageNo": page, "numOfRows": 1000, "type": "json"}, timeout=20)
        res.raise_for_status()
        data = res.json()
        root = data.get("response", data)
        if root.get("header", {}).get("resultCode") not in (None, "00", "0"):
            raise RuntimeError(f"API 오류: {root['header'].get('resultMsg')}")
        body = root.get("body", {})
        items = body.get("items", [])
        if isinstance(items, dict):
            items = items.get("item", [])
        if isinstance(items, dict):
            items = [items]
        records.extend(items)
        total = int(body.get("totalCount") or 0)
        if not items or (total and len(records) >= total):
            break
    _cache = records
    return records


def _hours(open_key, close_key, raw):
    o, c = _clean(_field(raw, open_key)), _clean(_field(raw, close_key))
    if not o or not c or (o == "00:00" and c == "00:00"):
        return None
    return f"{o}~{c}"


def _minutes(hhmm):
    try:
        h, m = str(hhmm).split(":")
        return int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return None


def _operation(raw):
    return {
        "name": _clean(_field(raw, "lbrryNm")),
        "type": _clean(_field(raw, "lbrrySe")),
        "address": _clean(_field(raw, "rdnmadr")),
        "weekday_hours": _hours("weekdayOperOpenHhmm", "weekdayOperColseHhmm", raw),
        "saturday_hours": _hours("satOperOperOpenHhmm", "satOperCloseHhmm", raw),
        "holiday_hours": _hours("holidayOperOpenHhmm", "holidayCloseOpenHhmm", raw),
        "closed_days": _clean(_field(raw, "closeDay")),
        "seats": _clean(_field(raw, "seatCo")),
        "books": _clean(_field(raw, "bookCo")),
        "phone": _clean(_field(raw, "phoneNumber")),
        "homepage": _clean(_field(raw, "homepageUrl")),
        "data_date": _clean(_field(raw, "referenceDate")),
    }


def _in_region(raw, region):
    place = " ".join(str(_field(raw, k) or "") for k in ("ctprvnNm", "signguNm", "rdnmadr"))
    return all(w in place for w in region.split())


def _result(status, **kw):
    return {"status": status, "source": SOURCE, "retrieved_at": _now(), **kw}


@mcp.tool()
def get_library_operation(library_name: str, region: str = "") -> dict:
    '''도서관 이름으로 운영 정보를 조회한다: 평일·토요일·공휴일 운영시간, 휴관일, 열람좌석 수, 장서 수, 전화번호, 홈페이지.
    이름 일부만 입력해도 되며, 같은 이름이 여러 곳이면 region(예: '서울 마포구')으로 좁힌다.
    도서관 목록 검색이나 유형별 개수 집계는 제공하지 않는다.'''
    if not library_name.strip():
        return _result("invalid_input", message="도서관 이름이 필요합니다.")
    try:
        records = _load()
    except Exception as e:
        return _result("upstream_error", message=str(e)[:200])
    q = library_name.replace(" ", "")
    hits = [r for r in records if q in str(_field(r, "lbrryNm") or "").replace(" ", "") and (not region or _in_region(r, region))]
    if not hits:
        return _result("empty", message="해당 이름의 도서관이 없습니다.", query={"library_name": library_name, "region": region})
    items = [_operation(r) for r in hits[:5]]
    return _result("success", query={"library_name": library_name, "region": region}, total_found=len(hits),
                   items=items, data_updated_at=max((i["data_date"] or "") for i in items) or None)


@mcp.tool()
def find_libraries_open_late(region: str, close_after: str = "20:00") -> dict:
    '''지역에서 평일 마감 시각이 close_after(예: '20:00') 이후인 도서관과 평일 운영시간·휴관일·좌석 수를 찾는다.
    저녁·야간 이용 가능 여부를 판단할 때 쓴다. 전체 도서관 목록이나 유형별 개수 집계는 제공하지 않는다.'''
    limit = _minutes(close_after)
    if not region.strip() or limit is None:
        return _result("invalid_input", message="region과 HH:MM 형식의 close_after가 필요합니다.")
    try:
        records = _load()
    except Exception as e:
        return _result("upstream_error", message=str(e)[:200])
    regional = [r for r in records if _in_region(r, region)]
    late = []
    for r in regional:
        close = _minutes(_field(r, "weekdayOperColseHhmm"))
        if close is not None and close >= limit:
            op = _operation(r)
            late.append({k: op[k] for k in ("name", "type", "address", "weekday_hours", "closed_days", "seats", "data_date")})
    late.sort(key=lambda x: x["weekday_hours"] or "", reverse=True)
    query = {"region": region, "close_after": close_after}
    if not late:
        return _result("empty", message="조건에 맞는 도서관이 없습니다.", query=query, libraries_in_region=len(regional))
    return _result("success", query=query, libraries_in_region=len(regional), total_found=len(late), items=late[:20],
                   data_updated_at=max((i["data_date"] or "") for i in late) or None)


if __name__ == "__main__":
    # 코랩 테스트용: MCP_HTTP_PORT가 있으면 HTTP 서버로 실행 (호라이즌은 이 부분을 쓰지 않음)
    port = os.environ.get("MCP_HTTP_PORT")
    if port:
        mcp.run(transport="http", host="127.0.0.1", port=int(port), show_banner=False)
    else:
        mcp.run(show_banner=False)
