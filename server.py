# [셀 13] 지역 통계를 내놓는 MCP 서버 (수업용 가짜 데이터)
from fastmcp import FastMCP

mcp = FastMCP("도시 통계 서버")

REGION_STATS = {
    "예시구": {"population": 120000, "households": 52000, "data_period": "2026-10"},
    "샘플구": {"population": 85000, "households": 37000, "data_period": "2026-10"},
}
SOURCE = "도시 통계 MCP 서버 연습 데이터(가상)"

@mcp.tool()
def get_region_statistics(region: str) -> dict:
    '''지역의 인구 수와 가구 수 통계를 조회한다. 기준 시점과 출처를 함께 돌려준다. 시설 목록은 돌려주지 않는다.'''
    if not region.strip():
        return {"status": "invalid_input", "message": "지역을 알려 주셔야 해요."}
    item = REGION_STATS.get(region.strip())
    if item is None:
        return {"status": "empty", "message": "그 지역의 통계가 없어요.", "source": SOURCE}
    return {"status": "success", "region": region.strip(), **item, "source": SOURCE}

@mcp.tool()
def get_service_status() -> dict:
    '''이 통계 서버가 정상인지 확인한다.'''
    return {"status": "ok", "service": "city-statistics", "data_mode": "가상 데이터"}

@mcp.tool()
def compare_regions(region_a: str, region_b: str) -> dict:
    '''두 지역의 인구 수를 비교한다. 수업용 가상 데이터다.'''
    a = REGION_STATS.get(region_a.strip())
    b = REGION_STATS.get(region_b.strip())
    if a is None or b is None:
        return {"status": "empty", "message": "통계가 없는 지역이 있어요.", "source": SOURCE}
    return {
        "status": "success",
        "region_a": region_a, "population_a": a["population"],
        "region_b": region_b, "population_b": b["population"],
        "difference": a["population"] - b["population"],
        "data_period": a["data_period"],
        "source": SOURCE,
    }

if __name__ == "__main__":
    mcp.run(show_banner=False)
