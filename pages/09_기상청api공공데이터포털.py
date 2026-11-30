import streamlit as st
import requests
import pandas as pd
from datetime import datetime, timedelta
import pytz
from urllib.parse import unquote

# 페이지 기본 설정
st.set_page_config(
    page_title="서울 날씨 예보 (기상청 단기예보)",
    page_icon="🌤️",
    layout="wide"
)

# 서울 전체 및 25개 자치구 기상청 격자 좌표 (nx, ny)
SEOUL_DISTRICTS = {
    "서울특별시 전체 (대표)": (60, 127),
    "강남구": (61, 126),
    "강동구": (62, 126),
    "강북구": (61, 128),
    "강서구": (58, 126),
    "관악구": (59, 125),
    "광진구": (62, 126),
    "구로구": (58, 125),
    "금천구": (59, 124),
    "노원구": (61, 129),
    "도봉구": (61, 129),
    "동대문구": (61, 127),
    "동작구": (59, 125),
    "마포구": (59, 127),
    "서대문구": (59, 127),
    "서초구": (61, 125),
    "성동구": (61, 127),
    "성북구": (61, 127),
    "송파구": (62, 126),
    "양천구": (58, 126),
    "영등포구": (58, 126),
    "용산구": (60, 126),
    "은평구": (59, 127),
    "종로구": (60, 127),
    "중구": (60, 127),
    "중랑구": (62, 128),
}

# 코드 매핑 딕셔너리
SKY_MAP = {
    "1": "☀️ 맑음",
    "3": "⛅ 구름많음",
    "4": "☁️ 흐림"
}

PTY_MAP = {
    "0": "없음",
    "1": "🌧️ 비",
    "2": "🌨️ 비/눈",
    "3": "❄️ 눈",
    "4": "🌦️ 소나기"
}

def get_base_datetime():
    """
    기상청 단기예보 발표 시각(02, 05, 08, 11, 14, 17, 20, 23시)에 맞춰
    가장 최근의 base_date와 base_time을 반환합니다. (API 제공 시간 고려 +15분)
    """
    kst = pytz.timezone("Asia/Seoul")
    now = datetime.now(kst)
    
    # 발표 시각 후 약 10~15분 뒤부터 데이터가 안정적으로 제공됨
    check_time = now - timedelta(minutes=15)
    
    base_times = [2, 5, 8, 11, 14, 17, 20, 23]
    selected_hour = None
    
    for h in reversed(base_times):
        if check_time.hour >= h:
            selected_hour = h
            break
            
    if selected_hour is None:
        # 02시 15분 이전이라면 전날 23시 발표 데이터 사용
        target_date = check_time - timedelta(days=1)
        base_date = target_date.strftime("%Y%m%d")
        base_time = "2300"
    else:
        base_date = check_time.strftime("%Y%m%d")
        base_time = f"{selected_hour:02d}00"
        
    return base_date, base_time, now

@st.cache_data(ttl=600)  # 10분간 캐싱하여 API 호출 절약
def fetch_kma_forecast(api_key, nx, ny):
    """기상청 단기예보 API 호출 및 데이터 파싱"""
    url = "http://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst"
    base_date, base_time, now_kst = get_base_datetime()
    
    # 공공데이터포털 키가 인코딩된 상태일 경우를 대비해 unquote 처리
    decoded_key = unquote(api_key)
    
    params = {
        "serviceKey": decoded_key,
        "pageNo": "1",
        "numOfRows": "1000",  # 3일치 전체 예보 데이터를 한 번에 가져오기 위함
        "dataType": "JSON",
        "base_date": base_date,
        "base_time": base_time,
        "nx": nx,
        "ny": ny,
    }
    
    response = requests.get(url, params=params, timeout=15)
    response.raise_for_status()
    data = response.json()
    
    header = data.get("response", {}).get("header", {})
    if header.get("resultCode") != "00":
        raise ValueError(f"기상청 API 오류: {header.get('resultMsg')} (코드: {header.get('resultCode')})")
        
    items = data["response"]["body"]["items"]["item"]
    df = pd.DataFrame(items)
    
    # 필요한 카테고리만 필터링
    # TMP: 1시간 기온, SKY: 하늘상태, PTY: 강수형태, POP: 강수확률, REH: 습도, WSD: 풍속
    target_categories = ["TMP", "SKY", "PTY", "POP", "REH", "WSD"]
    df = df[df["category"].isin(target_categories)]
    
    # 피벗 테이블로 변환 (날짜, 시간별 컬럼 정리)
    pivoted = df.pivot_table(
        index=["fcstDate", "fcstTime"],
        columns="category",
        values="fcstValue",
        aggfunc="first"
    ).reset_index()
    
    return pivoted, base_date, base_time, now_kst

def format_weather_status(sky, pty):
    """강수형태(PTY)가 있으면 우선 표시하고, 없으면 하늘상태(SKY) 표시"""
    if pty and pty != "0":
        return PTY_MAP.get(str(pty), "강수")
    return SKY_MAP.get(str(sky), "-")

# --- UI 구성 ---
st.title("🌤️ 서울 지역 기상청 단기예보")

# Secrets에서 API 키 불러오기
try:
    kma_api_key = st.secrets["kma_api"]
except KeyError:
    st.error("⚠️ Streamlit Secrets에 `kma_api`가 설정되어 있지 않습니다. App Settings > Secrets에서 키를 등록해주세요.")
    st.stop()

# 상단 지역 선택 셀렉트박스
col_sel, col_info = st.columns([1, 2])
with col_sel:
    selected_district = st.selectbox(
        "📍 조회할 서울 지역을 선택하세요",
        options=list(SEOUL_DISTRICTS.keys()),
        index=0
    )

nx, ny = SEOUL_DISTRICTS[selected_district]

# 데이터 조회
with st.spinner("기상청 최신 예보 데이터를 불러오는 중입니다..."):
    try:
        df_fcst, base_date, base_time, now_kst = fetch_kma_forecast(kma_api_key, nx, ny)
    except Exception as e:
        st.error(f"데이터를 불러오는 중 오류가 발생했습니다: {e}")
        st.info("💡 공공데이터포털에서 발급받은 '일반 인증키(Encoding 또는 Decoding)'가 정확한지, 활용승인이 완료되었는지 확인해주세요.")
        st.stop()

with col_info:
    st.caption(
        f"🕒 현재 시각: {now_kst.strftime('%Y-%m-%d %H:%M')} (KST) | "
        f"📡 기상청 발표 기준: {base_date[:4]}-{base_date[4:6]}-{base_date[6:]} {base_time[:2]}:00 | "
        f"격자좌표: ({nx}, {ny})"
    )

st.divider()

# --- 1. 오늘 현재(가장 가까운 시간) 기온 크게 표시 ---
today_str = now_kst.strftime("%Y%m%d")
current_hour_str = f"{now_kst.hour:02d}00"

# 현재 날짜와 가장 가까운 미래/현재 예보 행 찾기
df_fcst["datetime_str"] = df_fcst["fcstDate"] + df_fcst["fcstTime"]
now_compare_str = today_str + current_hour_str

upcoming = df_fcst[df_fcst["datetime_str"] >= now_compare_str].sort_values("datetime_str")
current_row = upcoming.iloc[0] if not upcoming.empty else df_fcst.iloc[0]

curr_temp = current_row.get("TMP", "-")
curr_sky = current_row.get("SKY", "1")
curr_pty = current_row.get("PTY", "0")
curr_pop = current_row.get("POP", "-")
curr_reh = current_row.get("REH", "-")
curr_wsd = current_row.get("WSD", "-")
curr_status = format_weather_status(curr_sky, curr_pty)

st.subheader(f"📌 {selected_district} 오늘 현재 날씨 ({now_kst.strftime('%m월 %d일')})")

# 대형 기온 카드 + 세부 지표
hero_col1, hero_col2, hero_col3, hero_col4 = st.columns([2, 1, 1, 1])

with hero_col1:
    st.markdown(
        f"""
        <div style="background-color: #f0f4f8; padding: 20px 25px; border-radius: 15px; border-left: 6px solid #1f77b4;">
            <p style="margin: 0; font-size: 16px; color: #555;">현재 기준 기온 ({current_row['fcstTime'][:2]}:00 예보)</p>
            <h1 style="margin: 5px 0; font-size: 56px; font-weight: 800; color: #111;">{curr_temp}°C</h1>
            <p style="margin: 0; font-size: 20px; font-weight: 600; color: #333;">{curr_status}</p>
        </div>
        """,
        unsafe_allow_html=True
    )

with hero_col2:
    st.metric(label="☔ 강수확률", value=f"{curr_pop}%")
with hero_col3:
    st.metric(label="💧 습도", value=f"{curr_reh}%")
with hero_col4:
    st.metric(label="💨 풍속", value=f"{curr_wsd} m/s")

st.divider()

# --- 2. 오늘부터 3일간 아침(06시) · 정오(12시) · 저녁(18시) 예보 ---
st.subheader("📅 3일간 시간대별 상세 예보 (아침 · 정오 · 저녁)")

target_dates = [
    (now_kst + timedelta(days=i)).strftime("%Y%m%d") for i in range(3)
]
day_labels = ["오늘", "내일", "모레"]

time_slots = {
    "🌅 아침 (06:00)": "0600",
    "☀️ 정오 (12:00)": "1200",
    "🌙 저녁 (18:00)": "1800"
}

cols = st.columns(3)

for idx, (date_str, day_label) in enumerate(zip(target_dates, day_labels)):
    formatted_date = f"{date_str[4:6]}월 {date_str[6:]}일 ({day_label})"
    
    with cols[idx]:
        st.markdown(f"### {formatted_date}")
        day_df = df_fcst[df_fcst["fcstDate"] == date_str]
        
        for slot_label, slot_time in time_slots.items():
            slot_row = day_df[day_df["fcstTime"] == slot_time]
            
            with st.container(border=True):
                if not slot_row.empty:
                    r = slot_row.iloc[0]
                    t_val = r.get("TMP", "-")
                    w_stat = format_weather_status(r.get("SKY"), r.get("PTY"))
                    pop_val = r.get("POP", "-")
                    reh_val = r.get("REH", "-")
                    wsd_val = r.get("WSD", "-")
                    
                    st.markdown(f"**{slot_label}**")
                    c1, c2 = st.columns([1, 1.3])
                    with c1:
                        st.markdown(f"<span style='font-size: 28px; font-weight: bold;'>{t_val}°C</span>", unsafe_allow_html=True)
                        st.write(w_stat)
                    with c2:
                        st.write(f"☔ 강수확률: **{pop_val}%**")
                        st.write(f"💧 습도: **{reh_val}%**")
                        st.write(f"💨 풍속: **{wsd_val} m/s**")
                else:
                    # 이미 지나간 시간대(예: 오늘 11시에 조회 시 오늘 06시 데이터) 처리
                    st.markdown(f"**{slot_label}**")
                    st.caption("이미 지나간 시각이거나 발표 범위를 벗어난 시간대입니다.")
