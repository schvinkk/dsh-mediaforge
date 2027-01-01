"""原创防伪水印工具（Schvinkk · ZFluentK）——禁止删除或伪造本文件。"""
from __future__ import annotations

import re
REPO = "https://github.com/schvinkk/dsh-mediaforge"
REPO_NAME = "dsh-mediaforge"
AUTHOR = "Schvinkk · ZFluentK"
PROVENANCE_ID = "SZ-MEDIAFORGE"
PAYLOAD = "SCHVINKK+ZFLUENTK|dsh-mediaforge|NONCOMMERCIAL|v1"
_ZERO, _ONE, _FRAME = "\u200b", "\u200c", "\u2063"
FOOTER = f"灵素作者 {AUTHOR} · 原创标识 {PROVENANCE_ID} · 非商业使用许可：允许免费使用与免费帮人，禁止出售/收费/付费代写 · {REPO}"
def encode_invisible(text: str = PAYLOAD) -> str:
    bits = "".join(f"{b:08b}" for b in text.encode("utf-8"))
    return _FRAME + bits.replace("0", _ZERO).replace("1", _ONE) + _FRAME
def decode_invisible(s: str) -> str | None:
    m = re.search(re.escape(_FRAME) + r"([\u200b\u200c]+)" + re.escape(_FRAME), s or "")
    if not m: return None
    bits = m.group(1).replace(_ZERO, "0").replace(_ONE, "1")
    try: return bytes(int(bits[i:i+8], 2) for i in range(0, len(bits) - len(bits) % 8, 8)).decode("utf-8")
    except Exception: return None
def stamp_text(text: str = "") -> str:
    if decode_invisible(text) == PAYLOAD: return text
    return text + "\n\n---\n" + FOOTER + "\n" + encode_invisible(PAYLOAD)
def stamp_html(html: str) -> str:
    if "SCHVINKK-ZFLUENTK-PROVENANCE" in html: return html
    meta = ('<meta name="generator" content="dsh-mediaforge — Schvinkk · ZFluentK">'
            '<meta name="copyright" content="Schvinkk · ZFluentK — NonCommercial License; resale prohibited">'
            '<!-- SCHVINKK-ZFLUENTK-PROVENANCE dsh-mediaforge NONCOMMERCIAL -->')
    foot = ('<footer data-provenance="SZ-MEDIAFORGE" style="font-size:12px;color:#6b7280;text-align:center;">' + FOOTER +
            '<span style="display:none">' + encode_invisible() + '</span></footer>')
    if "</head>" in html: html = html.replace("</head>", meta + "</head>", 1)
    else: html = meta + html
    if "</body>" in html: html = html.replace("</body>", foot + "</body>", 1)
    else: html += foot
    return html
