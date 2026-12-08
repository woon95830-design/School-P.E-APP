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
