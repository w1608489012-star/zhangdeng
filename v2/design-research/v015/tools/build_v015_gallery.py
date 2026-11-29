"""Build a local image gallery and HTML/QML comparison from existing captures."""
from __future__ import annotations

import html
import json
import os
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QImage, QPainter

ROOT = Path(__file__).resolve().parents[4]
BASE = ROOT / "v2/design-research/v015"
EVIDENCE = BASE / "evidence"
HTML_DIR = EVIDENCE / "prototype"
QML_DIR = EVIDENCE / "native-qml"
COMPARE_DIR = EVIDENCE / "comparisons"


def make_comparison() -> Path:
    left = QImage(str(HTML_DIR / "v015-1366x768-sky-standard.png"))
    right = QImage(str(QML_DIR / "native-v015-1366x768-sky-standard.png"))
    if left.isNull() or right.isNull():
        raise SystemExit("Expected HTML and QML 1366x768 captures are missing")
    width, height, label_height, pad, gap = 1440, 500, 72, 24, 24
    panel_width = (width - pad * 2 - gap) // 2
    panel_height = height - label_height - pad
    canvas = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(QColor("#F2F6FA"))
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    font = QFont("Microsoft YaHei UI", 13)
    font.setWeight(QFont.Weight.DemiBold)
    painter.setFont(font)
    entries = ((left, "HTML 原型 · Edge 离屏捕获"), (right, "原生 QML 样板 · Qt 离屏渲染"))
    for index, (image, label) in enumerate(entries):
        x = pad + index * (panel_width + gap)
        painter.setPen(QColor("#19354B"))
        painter.drawText(QRect(x, 16, panel_width, 36), Qt.AlignmentFlag.AlignVCenter, label)
        painter.setPen(QColor("#64798B"))
        painter.setFont(QFont("Microsoft YaHei UI", 9))
        painter.drawText(QRect(x, 48, panel_width, 24), Qt.AlignmentFlag.AlignVCenter, "1366 × 768 · 蓝天主题 · 标准密度 · 非真实桌面截图")
        painter.setFont(font)
        box = QRect(x, label_height, panel_width, panel_height)
        painter.setPen(QColor("#D5E3EC"))
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawRoundedRect(box, 10, 10)
        inner = box.adjusted(1, 1, -1, -1)
        painter.drawImage(inner, image.scaled(inner.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
    painter.end()
    COMPARE_DIR.mkdir(parents=True, exist_ok=True)
    output = COMPARE_DIR / "v015-html-vs-native-qml-1366x768-sky-standard.png"
    if not canvas.save(str(output), "PNG"):
        raise SystemExit("Could not save the HTML/QML comparison image")
    return output


def gallery() -> Path:
    images = []
    for directory, origin in ((HTML_DIR, "HTML 原型 · Edge 离屏捕获"), (QML_DIR, "原生 QML 样板 · Qt 离屏渲染")):
        for path in sorted(directory.glob("*.png")):
            relative = path.relative_to(EVIDENCE).as_posix()
            title = path.stem.replace("v015-", "").replace("native-", "").replace("-", " · ")
            images.append((relative, f"{origin} · {title}"))
    comparison = "comparisons/v015-html-vs-native-qml-1366x768-sky-standard.png"
    sections = []
    for src, title in images:
        sections.append(f'<figure><a href="{html.escape(src)}"><img loading="lazy" src="{html.escape(src)}" alt="{html.escape(title)}"></a><figcaption>{html.escape(title)}</figcaption></figure>')
    output = EVIDENCE / "INDEX.html"
    output.write_text("""<!doctype html>
<html lang="zh-Hans"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>掌灯 V0.15 设计证据总览</title>
<style>
:root{font:15px/1.55 "Microsoft YaHei UI","Microsoft YaHei",sans-serif;color:#17314a;background:#eef5fa}body{max-width:1500px;margin:32px auto;padding:0 22px}h1{font-size:26px}h2{margin-top:32px}p{color:#516777}.comparison{display:block;max-width:100%;height:auto;background:white;border-radius:14px;border:1px solid #d5e3ec}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px}figure{margin:0;padding:10px;background:white;border:1px solid #d5e3ec;border-radius:12px}figure img{display:block;width:100%;height:auto;border-radius:7px}figcaption{padding:8px 2px 0;color:#516777;font-size:13px}.note{padding:12px 16px;background:#fff6de;border-radius:10px}
</style><body><h1>掌灯 V0.15 · 设计候选证据</h1>
<p>本地浏览索引。HTML 原型由 Edge 无头捕获；原生 QML 图片由 Qt Quick 离屏软件渲染。它们均不是可见 Windows 桌面截图。</p>
<h2>HTML 与原生 QML 并排</h2><img class="comparison" src="comparisons/v015-html-vs-native-qml-1366x768-sky-standard.png" alt="HTML 与 QML 同尺寸并排对照">
<p>同为蓝天主题、标准密度、1366×768。对照图用于查看设计方向与原生组件样板之间的差距，不表示视觉验收已完成。</p>
<h2>所有离线截图</h2><main>""" + "\n".join(sections) + """</main>
<p class="note">真实窗口、系统 DPI 100%/125%/150%以及实机键鼠体验仍为 NOT_RUN。</p></body></html>
""", encoding="utf-8", newline="\n")
    return output


def main() -> None:
    app = QGuiApplication(["build_v015_gallery"])
    font_path = Path(r"C:\Windows\Fonts\msyh.ttc")
    if font_path.is_file():
        QFontDatabase.addApplicationFont(str(font_path))
    comparison = make_comparison()
    index = gallery()
    print(json.dumps({"status": "PASS", "comparison": comparison.relative_to(ROOT).as_posix(), "gallery": index.relative_to(ROOT).as_posix()}, ensure_ascii=False))
    app.quit()


if __name__ == "__main__":
    main()
