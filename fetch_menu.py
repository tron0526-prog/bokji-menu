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

    # HTML 내 모든 no=숫자 링크 수집
    candidates = []
    for a in soup.find_all("a", href=True):
        m = re.search(r"(board_view\?code=menu&no=(\d+))", a["href"])
        if m:
            candidates.append((int(m.group(2)), urljoin(BASE_URL, a["href"])))

    # HTML 태그에 직접 안 잡힐 경우 원문 텍스트/속성에서도 no=숫자 탐색
    if not candidates:
        for num_str in re.findall(r"board_view\?code=menu&no=(\d+)", res.text):
            num = int(num_str)
            candidates.append((num, f"{BASE_URL}/board/board_view?code=menu&no={num}"))

    post_url = None
    if candidates:
        # 가장 큰 게시물 번호 선택
        candidates.sort(key=lambda x: x[0], reverse=True)
        post_url = candidates[0][1]
    elif prev_no is not None:
        # 목록에서 못 찾았을 때만 이전 번호 + 1로 시도
        post_url = f"{BASE_URL}/board/board_view?code=menu&no={prev_no + 1}"

    if not post_url:
        raise ValueError("최신 주간식단표 번호를 찾을 수 없습니다.")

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
