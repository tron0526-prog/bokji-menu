import json
import re
from datetime import datetime
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://bokji.or.kr"
LIST_URL = f"{BASE_URL}/board/board_list?code=menu"

def fetch_latest_menu():
    headers = {"User-Agent": "Mozilla/5.0"}
    res = requests.get(LIST_URL, headers=headers, timeout=15)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    first_post_link = None
    for a in soup.find_all("a", href=True):
        if "board_view" in a["href"] and "code=menu" in a["href"]:
            first_post_link = a["href"]
            break

    if not first_post_link:
        raise ValueError("최신 식단표 게시글 링크를 찾을 수 없습니다.")

    post_url = first_post_link if first_post_link.startswith("http") else f"{BASE_URL}{first_post_link}"
    post_res = requests.get(post_url, headers=headers, timeout=15)
    post_res.raise_for_status()
    post_soup = BeautifulSoup(post_res.text, "html.parser")

    title_el = post_soup.find(["h3", "h4", ".view_tit"]) or post_soup.find(string=re.compile(r"주간식단표"))
    title = title_el.get_text(strip=True) if hasattr(title_el, "get_text") else str(title_el).strip()

    content_area = post_soup.select_one(".board_view_con, .view_con, .con_box") or post_soup
    raw_lines = [line.strip() for line in content_area.get_text("\n").split("\n") if line.strip()]

    days_order = ["월요일", "화요일", "수요일", "목요일", "금요일"]
    parsed_days = {day: [] for day in days_order}
    current_day = None

    for line in raw_lines:
        if line.startswith("※"):
            break
        matched_day = next((d for d in days_order if d in line), None)
        if matched_day:
            current_day = matched_day
            cleaned = re.sub(r"^[-·•\s]*" + matched_day + r"\s*\([^)]+\)\s*", "", line)
            if cleaned and cleaned != line:
                parsed_days[current_day].append(cleaned)
        elif current_day:
            parsed_days[current_day].append(line)

    data = {
        "title": title,
        "source_url": post_url,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "days": parsed_days
    }

    with open("menu.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    fetch_latest_menu()
