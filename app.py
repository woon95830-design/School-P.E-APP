import json
import math
import random
import re
import time
from html import escape

import streamlit as st


st.set_page_config(page_title="체육수업 도구", page_icon="🏐", layout="wide")
state = st.session_state
for key, value in {
    "page": "학급 관리",
    "classes": {},
    "teams": None,
    "team_names": ["A팀", "B팀"],
    "scores": [0, 0],
    "projection": False,
    "roster_version": 0,
}.items():
    state.setdefault(key, value)

COLORS = ["#17346a", "#9d2347", "#09675e", "#64369a", "#805019", "#435369"]
KINBALL = ["#15171b", "#535861", "#a62b60"]


def parse_roster(raw):
    students = []
    for line_no, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        cells = [cell.strip() for cell in re.split(r"[,\t]", line.strip())]
        if len(cells) == 3 and cells[0].isdigit():
            cells = cells[1:]
        if len(cells) > 2 or not cells[0] or len(cells[0]) > 40:
            raise ValueError(f"{line_no}번째 줄을 ‘이름’ 또는 ‘이름,남’ 형식으로 입력하세요.")
        gender = cells[1] if len(cells) == 2 else ""
        if gender not in ("", "남", "여"):
            raise ValueError(f"{line_no}번째 줄의 성별은 남, 여 또는 빈칸으로 입력하세요.")
        students.append({"name": cells[0], "gender": gender})
    if not students or len(students) > 100:
        raise ValueError("학급당 1~100명을 입력하세요.")
    return students


def roster_text(students):
    return "\n".join(s["name"] + ("," + s["gender"] if s["gender"] else "") for s in students)


def save_class(name, raw, old_name=None):
    name = name.strip()
    if not name or len(name) > 30:
        raise ValueError("학급 이름을 1~30자로 입력하세요.")
    if name in state.classes and name != old_name:
        raise ValueError("같은 이름의 학급이 이미 있어요.")
    students = parse_roster(raw)
    if old_name is not None:
        del state.classes[old_name]
    state.classes[name] = students
    refresh_rosters(f"{name} 명단을 저장했어요.")


def refresh_rosters(message):
    state.roster_version += 1
    state.teams = None
    state.notice = message
    st.rerun()


def read_backup(raw):
    data = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(data, dict) or not data or len(data) > 100:
        raise ValueError("학급 도구에서 내려받은 백업 파일인지 확인하세요.")
    restored = {}
    for name, students in data.items():
        if (not name.strip() or len(name) > 30 or not isinstance(students, list)
                or not 1 <= len(students) <= 100):
            raise ValueError("백업의 학급 이름 또는 학생 수를 확인하세요.")
        for student in students:
            if (not isinstance(student, dict) or set(student) != {"name", "gender"}
                    or not isinstance(student["name"], str)
                    or not student["name"].strip() or len(student["name"]) > 40
                    or any(char in student["name"] for char in ",\t\r\n")
                    or student["gender"] not in ("", "남", "여")):
                raise ValueError("백업의 학생 명단 형식을 확인하세요.")
        restored[name] = students
    return restored


def class_manager():
    st.title("학급 관리")
    st.caption("한 줄에 한 명씩 붙여넣으세요. 성별은 선택 항목이에요. 예시  홍길동,남")
    if "notice" in state:
        st.success(state.pop("notice"))
    choices = list(state.classes)
    selected = st.selectbox("편집할 학급", choices, index=None, placeholder="새 학급을 등록하거나 기존 학급을 선택하세요.")
    version = state.roster_version
    with st.form(f"roster_form:{version}:{selected}"):
        name = st.text_input("학급 이름", value=selected or "", placeholder="5학년 2반")
        raw = st.text_area("학생 명단", value=roster_text(state.classes.get(selected, [])),
                           height=210, placeholder="가나다,남\n라마바,여\n사아자")
        if st.form_submit_button("학급 저장", type="primary"):
            try:
                save_class(name, raw, selected)
            except ValueError as error:
                st.error(str(error))
    if selected is not None:
        with st.expander("학급 삭제"):
            confirm = st.checkbox(f"{selected} 명단 삭제 확인", key=f"delete:{version}:{selected}")
            if st.button("삭제", disabled=not confirm):
                del state.classes[selected]
                refresh_rosters(f"{selected} 명단을 삭제했어요.")
    with st.expander("명단 백업 및 불러오기"):
        st.caption("명단은 현재 접속에서 유지돼요. 새로고침하거나 창을 닫기 전에 JSON 파일로 백업하세요.")
        st.download_button("명단 백업 다운로드", json.dumps(state.classes, ensure_ascii=False, indent=2),
                           "class_rosters.json", "application/json", disabled=not state.classes)
        upload = st.file_uploader("명단 백업 파일", type="json", key=f"backup:{version}")
        st.caption("불러오면 파일에 있는 학급을 추가하고, 이름이 같은 학급의 명단을 교체해요.")
        if st.button("명단 불러오기", disabled=upload is None):
            try:
                if upload.size > 2_000_000:
                    raise ValueError("백업 파일은 2MB 이하로 올려주세요.")
                state.classes.update(read_backup(upload.getvalue()))
                refresh_rosters("명단을 불러왔어요.")
            except (UnicodeError, json.JSONDecodeError):
                st.error("UTF-8 JSON 백업 파일을 올려주세요.")
            except ValueError as error:
                st.error(str(error))


def allocate(roster, present, count, balance):
    pools = [list(present)]
    if balance:
        pools = [[idx for idx in present if roster[idx]["gender"] == gender] for gender in ("남", "여", "")]
    order = []
    for pool in pools:
        random.shuffle(pool)
        order.extend(pool)
    teams = [[] for _ in range(count)]
    for pos, student in enumerate(order):
        teams[pos % count].append(student)
    return teams


def load_board(names):
    state.team_names = names
    state.scores = [0] * len(names)
    if state.page != "점수판":
        state.page = "점수판"


def team_builder():
    st.title("팀 편성")
    if not state.classes:
        st.info("학급 관리에서 명단을 등록하면 팀을 편성할 수 있어요.")
        return
    name = st.selectbox("학급 선택", list(state.classes))
    roster = state.classes[name]

    def label(idx):
        return f"{idx + 1}. {roster[idx]['name']}"

    absent = st.multiselect("오늘 결석한 학생", range(len(roster)), format_func=label,
                            key=f"absence:{state.roster_version}:{name}")
    present = [idx for idx in range(len(roster)) if idx not in absent]
    st.caption(f"출석 {len(present)}명 · 결석 {len(absent)}명")
    if len(present) < 2:
        st.info("출석 학생이 2명 이상일 때 팀을 편성할 수 있어요.")
        return
    mode = st.radio("편성 기준", ["팀 수", "팀당 최대 인원"], horizontal=True)
    if mode == "팀 수":
        count = st.number_input("몇 팀으로 나눌까요?", 2, len(present), 2)
    else:
        size = st.number_input("한 팀에 최대 몇 명인가요?", 1, len(present) - 1, min(2, len(present) - 1))
        count = math.ceil(len(present) / size)
    balance = st.checkbox("남녀 인원 고르게 배치", value=True)
    signature = (name, tuple(present), count, balance)
    if st.button("무작위 팀 편성", type="primary"):
        state.teams = (signature, allocate(roster, present, count, balance))
    if state.teams is None or state.teams[0] != signature:
        return
    teams = state.teams[1]
    names = [f"{idx + 1}팀" for idx in range(len(teams))]
    for start in range(0, len(teams), 3):
        for idx, col in enumerate(st.columns(min(3, len(teams) - start)), start):
            with col.container(border=True):
                st.markdown(f"**{names[idx]} · {len(teams[idx])}명**")
                st.text("\n".join(roster[student]["name"] for student in teams[idx]))
    picked = st.multiselect("점수판에 표시할 팀 (2~6팀)", names, default=names[:6],
                            max_selections=6, key=f"board_pick:{name}:{len(names)}")
    st.button("선택한 팀으로 새 점수판 열기", disabled=len(picked) < 2,
              on_click=load_board, args=(picked,))


def change_score(idx, delta):
    state.scores[idx] = max(0, state.scores[idx] + delta)


def set_projection(enabled):
    state.projection = enabled


def scoreboard():
    heading, controls = st.columns([3, 1])
    heading.title("점수판")
    controls.button("전체화면 해제" if state.projection else "전체화면 모드",
                    on_click=set_projection, args=(not state.projection,))
    if state.projection:
        st.markdown("""
        <style>
        [data-testid="stSidebar"], [data-testid="stHeader"] {display:none}
        .block-container {max-width:98vw;padding:1.5rem 1.5rem 1rem}
        </style>
        """, unsafe_allow_html=True)
        st.caption("브라우저 상단까지 숨기려면 Windows Chrome에서 F11을 누르세요.")
    else:
        with st.expander("팀 수 · 이름 설정"):
            if st.button("킨볼 3팀 적용 · 점수 초기화"):
                load_board(["블랙", "그레이", "핑크"])
                st.rerun()
            count = st.selectbox("표시할 팀 수", range(2, 7), index=len(state.team_names) - 2,
                                 key=f"board_count:{len(state.team_names)}")
            with st.form(f"board_setup:{count}:{tuple(state.team_names)}"):
                names = []
                for idx in range(count):
                    previous = state.team_names[idx] if idx < len(state.team_names) else f"{idx + 1}팀"
                    names.append(st.text_input(f"팀 {idx + 1} 이름", previous, max_chars=24).strip() or previous)
                if st.form_submit_button("이름 저장 / 팀 수 변경 시 점수 초기화"):
                    if count == len(state.scores):
                        state.team_names = names
                    else:
                        load_board(names)
                    st.rerun()
    colors = KINBALL if state.team_names == ["블랙", "그레이", "핑크"] else COLORS
    for start in range(0, len(state.scores), 3):
        for idx, col in enumerate(st.columns(min(3, len(state.scores) - start)), start):
            with col:
                st.markdown(
                    f'<div class="score-card" style="background:{colors[idx]}">'
                    f'<div class="team-name">{escape(state.team_names[idx])}</div>'
                    f'<div class="score-value">{state.scores[idx]}</div></div>',
                    unsafe_allow_html=True,
                )
                minus, plus = st.columns(2)
                minus.button("−1", key=f"minus:{idx}", use_container_width=True,
                             disabled=state.scores[idx] == 0, on_click=change_score, args=(idx, -1))
                plus.button("+1", key=f"plus:{idx}", use_container_width=True,
                            on_click=change_score, args=(idx, 1))
    with st.expander("전체 점수 초기화"):
        if st.button("모든 팀 0점으로"):
            state.scores = [0] * len(state.scores)
            st.rerun()


def clock_elapsed(clock):
    elapsed = clock["elapsed"]
    if clock["started"] is not None:
        elapsed += time.monotonic() - clock["started"]
    return elapsed


def clock_panel(key, count_down, default):
    clock = state.setdefault(key, {"started": None, "elapsed": 0.0, "duration": default})
    running = clock["started"] is not None
    elapsed = clock_elapsed(clock)
    if count_down and running and elapsed >= clock["duration"]:
        clock["elapsed"] = float(clock["duration"])
        clock["started"] = None
        st.rerun()
    finished = count_down and elapsed >= clock["duration"]
    remaining = max(0, math.ceil(clock["duration"] - elapsed))
    display = remaining if count_down else int(elapsed)

    if count_down and key == "quick":
        duration = st.number_input("준비 시간(초)", 1, 60, clock["duration"], disabled=running, key=f"seconds:{key}")
        digits = str(display if elapsed or running else duration)
    elif count_down:
        left, right = st.columns(2)
        minutes = left.number_input("분", 0, 180, clock["duration"] // 60, disabled=running, key=f"minutes:{key}")
        seconds = right.number_input("초", 0, 59, clock["duration"] % 60, disabled=running, key=f"seconds:{key}")
        duration = 60 * minutes + seconds
        visible = display if elapsed or running else duration
        digits = f"{visible // 60:02d}:{visible % 60:02d}"
    else:
        duration = 0
        digits = f"{display // 60:02d}:{display % 60:02d}"
    if finished and key == "quick":
        digits = "시작!"
    st.markdown(f'<div class="clock-face">{digits}</div>', unsafe_allow_html=True)
    if finished and key == "match":
        st.success("시간 종료")
    settings_changed = count_down and duration != clock["duration"]
    left, middle, right = st.columns(3)
    action = "다시 시작" if finished or (elapsed and settings_changed) else "계속" if elapsed else "시작"
    if left.button(action, key=f"start:{key}", type="primary", use_container_width=True,
                   disabled=running or (count_down and duration == 0)):
        if finished or settings_changed:
            clock["elapsed"] = 0.0
        clock["duration"] = duration
        clock["started"] = time.monotonic()
        st.rerun()
    if middle.button("일시정지", key=f"pause:{key}", use_container_width=True, disabled=not running):
        clock["elapsed"] = clock_elapsed(clock)
        clock["started"] = None
        st.rerun()
    if right.button("초기화", key=f"reset:{key}", use_container_width=True, disabled=not (elapsed or running)):
        clock.update(started=None, elapsed=0.0, duration=duration)
        st.rerun()


def clocks(quick=False):
    st.title("카운트다운" if quick else "타이머")
    if quick:
        key, count_down, default = "quick", True, 3
    else:
        mode = st.radio("타이머 종류", ["경기 시간", "스톱워치"], horizontal=True)
        key, count_down, default = ("match", True, 300) if mode == "경기 시간" else ("stopwatch", False, 0)
    clock = state.get(key, {})
    interval = 0.25 if clock.get("started") is not None else None

    @st.fragment(run_every=interval)
    def render_clock():
        clock_panel(key, count_down, default)

    render_clock()


st.markdown("""
<style>
.score-card {color:white;border-radius:1rem;text-align:center;margin-bottom:.5rem;padding:1rem .6rem}
.team-name {font-size:clamp(1rem,3vw,3rem);font-weight:750;overflow-wrap:anywhere}
.score-value {font-size:clamp(3.5rem,12vw,13rem);font-weight:850;line-height:1.15;font-variant-numeric:tabular-nums}
.clock-face {background:#122443;color:#fff;text-align:center;border-radius:1rem;
font-size:clamp(3rem,14vw,10rem);font-weight:850;font-variant-numeric:tabular-nums;padding:1rem}
</style>
""", unsafe_allow_html=True)

st.sidebar.title("체육수업 도구")
st.sidebar.radio("도구 선택", ["학급 관리", "팀 편성", "점수판", "카운트다운", "타이머"], key="page")

if state.page == "학급 관리":
    class_manager()
elif state.page == "팀 편성":
    team_builder()
elif state.page == "점수판":
    scoreboard()
else:
    clocks(quick=state.page == "카운트다운")
