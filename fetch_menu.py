import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://bokji.or.kr"
LIST_URL = f"{BASE_URL}/board/board_list?code=menu"

def clean_text(text):
    return re.sub(r"\s+", " ", text or "").strip()

def get_previous_no():
    menu_path = Path("menu.json")
    if not menu_path.exists():
        return None
    try:
        data = json.loads(menu_path.read_text(encoding="utf-8"))
        m = re.search(r"[?&]no=(\d+)", data.get("source_url", ""))
        return int(m.group(1)) if m else None
    except Exception:
        return None

def fetch_latest_menu():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Referer": LIST_URL,
    }
    res = requests.get(LIST_URL, headers=headers, timeout=15)
    res.raise_for_status()
    res.encoding = res.apparent_encoding or "utf-8"

    prev_no = get_previous_no()
    soup = BeautifulSoup(res.text, "html.parser")

    found_nos = set()

    # 1) a 태그 href에서 no=숫자 추출
    for a in soup.find_all("a", href=True):
        m = re.search(r"[?&]no=(\d+)", a["href"])
        if m:
            found_nos.add(int(m.group(1)))

    # 2) onclick이나 일반 HTML 소스 내 board_view / no= 패턴 추출
    for m in re.finditer(r"board_view\?code=menu&no=(\d+)", res.text):
        found_nos.add(int(m.group(1)))

    # 목록에 no가 적힌 태그/속성이 있는 경우 보조 수집
    for el in soup.find_all(attrs={"data-no": True}):
        if str(el["data-no"]).isdigit():
            found_nos.add(int(el["data-no"]))

    target_no = None
    if found_nos:
        if prev_no is not None:
            newer = sorted(n for n in found_nos if n > prev_no)
            # 이전 번호보다 큰 새 글 번호가 있으면 그중 가장 이른 새 글(또는 최신 글) 선택
            target_no = newer[0] if newer else max(found_nos)
        else:
            target_no = max(found_nos)
    elif prev_no is not None:
        # 목록 HTML에서 번호를 전혀 못 읽었을 때 이전 번호 + 1 시도
        target_no = prev_no + 1

    if target_no is None:
        raise ValueError("최신 주간식단표 번호를 찾을 수 없습니다.")

    post_url = f"{BASE_URL}/board/board_view?code=menu&no={target_no}"

    post_res = requests.get(post_url, headers=headers, timeout=15)
    post_res.raise_for_status()
    post_res.encoding = post_res.apparent_encoding or "utf-8"
    post_soup = BeautifulSoup(post_res.text, "html.parser")

    title = "서울시각장애인복지관 주간식단표"
    for el in post_soup.find_all(["h3", "h4", "h5", "dt", "strong", "div", "p"]):
        t = clean_text(el.get_text())
        if "주간식단표" in t and len(t) < 80:
            title = t
            break

    for tag in post_soup(["script", "style", "header", "footer", "nav"]):
        tag.decompose()

    raw_lines = [clean_text(line) for line in post_soup.get_text("\n").split("\n")]
    raw_lines = [line for line in raw_lines if line]

    days_order = ["월요일", "화요일", "수요일", "목요일", "금요일"]
    parsed_days = {day: [] for day in days_order}
    current_day = None

    for line in raw_lines:
        if line.startswith("※"):
            current_day = None
            continue

        matched_day = next((d for d in days_order if re.search(rf"(^|[\s\-·•*]){d}", line)), None)
        if matched_day:
            current_day = matched_day
            after = re.sub(rf"^.*?{matched_day}\s*(\([^)]*\))?\s*[:\-]?\s*", "", line).strip()
            if after:
                parsed_days[current_day].append(after)
        elif current_day:
            if len(line) <= 60 and not line.startswith(("이전글", "다음글", "목록")):
                parsed_days[current_day].append(line)

    data = {
        "title": title,
        "source_url": post_url,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "days": parsed_days,
    }

    with open("menu.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    fetch_latest_menu()
