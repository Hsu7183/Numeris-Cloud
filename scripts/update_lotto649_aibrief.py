"""Fetch Lotto brief mentions separately from the Daily 539 brief."""

from __future__ import annotations

import hashlib
import json
import re
import ssl
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import truststore
from bs4 import BeautifulSoup

from scripts.lotto649_modes import ROOT
from scripts.update_539_aibrief_web import save_atomic

SOURCE = "https://www.pilio.idv.tw/ltobig/sqlaibrief.asp"
DATA = ROOT / "docs/data/649-aibrief.json"
STATUS = ROOT / "docs/data/649-aibrief-status.json"


def parse(content):
    soup = BeautifulSoup(content, "html.parser")
    article = soup.select_one(".ai-brief")
    date_match = re.search(r"開獎更新日期\s*[:：]\s*(\d{4}/\d{2}/\d{2})", soup.get_text())
    if article is None or date_match is None:
        raise ValueError("大樂透AI快報格式改變")
    text = re.sub(r"[\s*#]+", " ", article.get_text(" ", strip=True))
    if len(text) < 100:
        raise ValueError("大樂透AI快報內容不足")
    ball = r"(?:0?[1-9]|[1-4]\d)"
    sequence = rf"{ball}(?:\s*[,，、與及和或]\s*{ball})*"
    quantifier = r"(?![\d./-])(?!\s*(?:期|年|月|日|週|次|個|位|種|天|%|％))"
    patterns = [
        rf"(?<![\d./-])({sequence})\s*(?:等)?號",
        rf"號碼\s*({sequence})(?![\d./-])",
        rf"(?<![\d./-])({sequence})\s*(?:二合|三合|四合|五合|組合)",
        rf"(?:包括|比如|例如|如|留意|納入|參考|考慮|建議)[^。，；！？\d.]{{0,6}}({sequence}){quantifier}",
    ]
    numbers = sorted(
        {
            int(n)
            for pattern in patterns
            for match in re.finditer(pattern, text)
            for n in re.findall(r"\d+", match.group(1))
        }
    )
    if not numbers or not all(1 <= n <= 49 for n in numbers):
        raise ValueError("未辨識到大樂透球號")
    date = datetime.strptime(date_match.group(1), "%Y/%m/%d").date()
    if date > datetime.now(ZoneInfo("Asia/Taipei")).date():
        raise ValueError("來源日期超出今天")
    # Only explicitly named balls are included; prose probabilities are never scores.
    return dict(
        source_url=SOURCE,
        source_draw_date=date.isoformat(),
        mentioned_numbers=numbers,
        article_sha256=hashlib.sha256(text.encode()).hexdigest(),
    )


def main():
    now = datetime.now(ZoneInfo("Asia/Taipei")).isoformat(timespec="seconds")
    try:
        with httpx.Client(
            verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT), timeout=45, follow_redirects=True
        ) as client:
            response = client.get(SOURCE)
            response.raise_for_status()
        payload = parse(response.content.decode("utf-8-sig"))
        old = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else None
        if old and old["source_draw_date"] > payload["source_draw_date"]:
            raise ValueError("來源日期較舊，保留上次資料")
        payload["checked_at"] = now
        save_atomic(DATA, payload)
        save_atomic(STATUS, dict(ok=True, checked_at=now))
        print(json.dumps(payload, ensure_ascii=False))
    except Exception:
        save_atomic(
            STATUS, dict(ok=False, checked_at=now, message="大樂透快報更新失敗，保留上次有效資料")
        )
        raise


if __name__ == "__main__":
    main()
