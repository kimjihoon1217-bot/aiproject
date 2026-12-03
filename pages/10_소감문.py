import streamlit as st
from google import genai
from google.genai import types

# 페이지 기본 설정
st.set_page_config(
    page_title="AI 소감문 작성기",
    page_icon="✍️",
    layout="centered"
)

# 200개 단어 풀에서 주제별로 엄선한 30개 핵심 키워드
KEYWORDS_30 = [
    # 배움 및 성장 (6개)
    "배움", "깨달음", "성장", "도약", "통찰", "시야",
    # 태도 및 열정 (6개)
    "열정", "도전", "몰입", "다짐", "끈기", "주도적",
    # 협업 및 소통 (6개)
    "소통", "공감", "배려", "협업", "시너지", "신뢰",
    # 과정 및 실행 (6개)
    "과정", "경험", "실천", "적용", "시행착오", "성취",
    # 감정 및 가치 (6개)
    "감사", "보람", "뿌듯함", "울림", "가치", "비전"
]

st.title("✍️ AI 소감문 자동 작성 웹앱")
st.markdown("교육명과 목표 글자 수를 입력하고, 소감문에 녹여낼 **핵심 단어(5~20개)**를 선택해 주세요.")

# API 키 확인 및 클라이언트 초기화
if "gemini_api" not in st.secrets:
    st.error("⚠️ Streamlit Secrets에 `gemini_api` 키가 설정되어 있지 않습니다. 설정에서 API 키를 추가해 주세요.")
    st.stop()

client = genai.Client(api_key=st.secrets["gemini_api"])

# 1. 사용자 입력 영역 (교육명, 글자수)
col1, col2 = st.columns([2, 1])
with col1:
    course_name = st.text_input(
        "교육명",
        placeholder="예: 2026 청소년 리더십 캠프, 데이터 분석 부트캠프 등"
    )
with col2:
    char_limit = st.number_input(
        "목표 글자 수 (공백 포함)",
        min_value=100,
        max_value=3000,
        value=500,
        step=50
    )

# 2. 키워드 선택 영역 (30개 중 5~20개 선택)
st.subheader("🔑 핵심 단어 선택 (최소 5개 ~ 최대 20개)")
selected_words = st.pills(
    "소감문에 포함할 단어를 클릭해서 선택하세요:",
    options=KEYWORDS_30,
    selection_mode="multi"
)

# 실시간 선택 개수 안내
count = len(selected_words)
if count < 5:
    st.caption(f"현재 선택된 단어: **{count}개** (최소 {5 - count}개 더 선택해 주세요.)")
elif count > 20:
    st.warning(f"현재 선택된 단어: **{count}개** (최대 20개까지만 선택 가능합니다. {count - 20}개를 해제해 주세요.)")
else:
    st.success(f"현재 선택된 단어: **{count}개** (작성 가능!)")

# 선택된 단어 미리보기
if selected_words:
    st.write("**선택한 단어:**", ", ".join(selected_words))

st.divider()

# 3. 소감문 생성 버튼 및 실행
if st.button("✨ 소감문 생성하기", type="primary", use_container_width=True):
    if not course_name.strip():
        st.warning("교육명을 입력해 주세요.")
    elif count < 5 or count > 20:
        st.warning("단어는 최소 5개에서 최대 20개 사이로 선택해야 합니다.")
    else:
        with st.spinner("선택하신 단어를 자연스럽게 엮어 소감문을 작성하고 있습니다..."):
            prompt = f"""
            다음 조건에 맞춰 진정성 있고 완성도 높은 교육 소감문을 작성해 주세요.

            - 교육명: {course_name}
            - 목표 글자 수: 공백 포함 약 {char_limit}자 내외 (목표 글자 수의 ±10% 이내로 분량을 정확히 맞춰주세요)
            - 필수 포함 단어 ({count}개): {', '.join(selected_words)}

            [작성 지침]
            1. 제시된 '필수 포함 단어'를 모두 빠짐없이 본문에 자연스럽게 녹여내세요. (단어 형태를 어색하게 나열하지 말고 문맥에 맞게 사용)
            2. 도입부(교육 참여 계기 및 첫인상) - 전개(배운 점과 인상 깊었던 과정) - 결말(앞으로의 다짐과 감사 인사)의 흐름을 갖추세요.
            3. 제목이나 부연 설명 없이 소감문 본문만 출력하세요.
            """

            try:
                response = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.7,
                    )
                )
                
                result_text = response.text.strip()
                
                st.subheader("📝 완성된 소감문")
                st.text_area(
                    label="생성 결과 (우측 상단 아이콘 또는 드래그하여 복사할 수 있습니다)",
                    value=result_text,
                    height=300
                )
                
                # 실제 생성된 글자 수 및 누락 단어 체크
                actual_len = len(result_text)
                missing_words = [w for w in selected_words if w not in result_text]
                
                st.info(f"📊 실제 글자 수: **공백 포함 {actual_len}자** / 공백 제외 {len(result_text.replace(' ', ''))}자")
                if missing_words:
                    st.caption(f"※ 문맥상 변형되었거나 일부 누락된 단어: {', '.join(missing_words)}")

            except Exception as e:
                st.error(f"소감문 생성 중 오류가 발생했습니다: {e}")
