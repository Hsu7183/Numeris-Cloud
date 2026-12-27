"""Shared light face for the daily, trend and five-zone printouts."""
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


def register_report_font():
    path = Path(__file__).with_name('fonts') / 'NotoSansTC-Light.ttf'
    pdfmetrics.registerFont(TTFont('CJK', str(path)))
    return 'CJK'
