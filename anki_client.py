"""
AnkiConnect API 封装
通过 AnkiConnect 插件 (端口 8765) 与 Anki 通信，完成：
- 牌组创建
- 笔记类型（含卡片模板）创建
- 音频文件存储
- 笔记添加
"""

import json
import os
import hashlib
import urllib.request
from typing import Any

from config import ANKICONNECT_URL, NOTE_TYPE_NAME, VERBOSE


class AnkiConnectError(Exception):
    """AnkiConnect 调用异常"""
    pass


def _request(action: str, params: dict | None = None) -> Any:
    """发送请求到 AnkiConnect"""
    body = json.dumps({
        "action": action,
        "version": 6,
        "params": params or {},
    }).encode("utf-8")

    req = urllib.request.Request(
        ANKICONNECT_URL,
        data=body,
        headers={"Content-Type": "application/json"},
    )

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise AnkiConnectError(
            f"Cannot connect to AnkiConnect at {ANKICONNECT_URL}. "
            f"Is Anki running with the AnkiConnect add-on installed?\n"
            f"  Install from: https://ankiweb.net/shared/info/2055492159\n"
            f"  Error: {e}"
        )
    except Exception as e:
        raise AnkiConnectError(f"AnkiConnect request failed: {e}")

    if data.get("error"):
        raise AnkiConnectError(f"AnkiConnect error: {data['error']}")

    return data.get("result")


# ── 公共 API ────────────────────────────────────────────────


def check_connection() -> bool:
    """检查 AnkiConnect 是否可用"""
    try:
        result = _request("version")
        if VERBOSE:
            print(f"    [anki] Connected. AnkiConnect version: {result}")
        return True
    except AnkiConnectError:
        return False


def ensure_deck(deck_name: str) -> None:
    """确保牌组存在，不存在则创建"""
    existing = _request("deckNames")
    if deck_name not in existing:
        _request("createDeck", {"deck": deck_name})
        if VERBOSE:
            print(f"    [anki] Created deck: {deck_name}")


def ensure_note_type(model_config: dict | None = None) -> bool:
    """
    确保笔记类型存在且是最新的。
    - 不存在 → 创建
    - 已存在 → 更新模板和 CSS（模板变更后自动同步）
    - 已存在但缺少字段 → 打印迁移提示

    返回 True 表示是新创建的。
    """
    existing = _request("modelNames")
    if NOTE_TYPE_NAME not in existing:
        if model_config is None:
            model_config = _default_model()
        _request("createModel", model_config)
        if VERBOSE:
            print(f"    [anki] Created note type: {NOTE_TYPE_NAME}")
        return True

    # ── 已存在：检查字段是否匹配 ──
    existing_fields = _request("modelFieldNames", {"modelName": NOTE_TYPE_NAME})
    expected_fields = (
        model_config["inOrderFields"]
        if model_config
        else _default_model()["inOrderFields"]
    )

    missing = [f for f in expected_fields if f not in existing_fields]
    if missing:
        print(f"\n    ⚠️  笔记类型 '{NOTE_TYPE_NAME}' 缺少字段: {missing}")
        print(f"    ⚠️  请手动操作修复：")
        print(f"        1. Anki → 工具 → 管理笔记类型")
        print(f"        2. 删除 '{NOTE_TYPE_NAME}'")
        print(f"        3. 重新运行脚本（会自动重建）")
        print(f"    ⚠️  ⚠️  注意：删除笔记类型会同时删除所有相关卡片！")
        print(f"    ⚠️       如果已有重要卡片请先导出备份。")
    else:
        # 字段匹配 → 自动更新模板和样式
        if model_config is None:
            model_config = _default_model()
        # updateModelTemplates 需要 {模板名: {Front, Back}} 格式，与 createModel 的列表格式不同
        templates_dict = {
            t["Name"]: {"Front": t["Front"], "Back": t["Back"]}
            for t in model_config["cardTemplates"]
        }
        _request("updateModelTemplates", {
            "model": {
                "name": NOTE_TYPE_NAME,
                "templates": templates_dict,
            },
        })
        _request("updateModelStyling", {
            "model": {
                "name": NOTE_TYPE_NAME,
                "css": model_config["css"],
            },
        })
        if VERBOSE:
            print(f"    [anki] Updated note type templates: {NOTE_TYPE_NAME}")

    return False


def store_audio_file(audio_url: str, word: str, lang: str = "uk") -> str:
    """
    下载音频并存入 Anki 媒体库。
    返回 Anki 音频引用字符串，如 "[sound:cook_uk_abc123.mp3]"。

    参数:
        audio_url: 剑桥词典的音频 URL
        word: 单词（用于生成文件名）
        lang: 发音区域 (uk/us)
    """
    if not audio_url:
        return ""

    # 下载音频
    try:
        req = urllib.request.Request(
            audio_url,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            audio_data = resp.read()
    except Exception as e:
        if VERBOSE:
            print(f"    [warn] Failed to download audio: {e}")
        return ""

    if not audio_data:
        return ""

    # 生成唯一文件名
    url_hash = hashlib.md5(audio_url.encode()).hexdigest()[:8]
    safe_word = "".join(c for c in word if c.isalnum() or c == "_")
    filename = f"{safe_word}_{lang}_{url_hash}.mp3"

    # 存入 Anki 媒体库
    _request("storeMediaFile", {
        "filename": filename,
        "data": _bytes_to_b64(audio_data),
    })

    if VERBOSE:
        print(f"    [anki] Stored audio: {filename}")

    return f"[sound:{filename}]"


def add_note(deck_name: str, fields: dict[str, str], tags: list[str] | None = None) -> int:
    """
    添加一条笔记到指定牌组。
    返回新笔记的 ID。

    参数:
        deck_name: 目标牌组名
        fields: 字段名 → 内容（HTML）的映射
        tags: 可选的标签列表
    """
    note = {
        "deckName": deck_name,
        "modelName": NOTE_TYPE_NAME,
        "fields": fields,
        "options": {
            "allowDuplicate": False,
            "duplicateScope": "deck",
            "duplicateScopeOptions": {
                "deckName": deck_name,
                "checkChildren": False,
                "checkAllModels": False,
            },
        },
    }
    if tags:
        note["tags"] = tags

    result = _request("addNote", {"note": note})
    return result


# ── 私有辅助 ────────────────────────────────────────────────


def _bytes_to_b64(data: bytes) -> str:
    """将 bytes 编码为 base64 字符串"""
    import base64
    return base64.b64encode(data).decode("ascii")


def _default_model() -> dict:
    """生成默认的 "Cambridge Word" 笔记类型配置"""
    return {
        "modelName": NOTE_TYPE_NAME,
        "inOrderFields": [
            "Word",       # 单词文本
            "AudioFile",  # [sound:xxx.mp3] 音频引用
            "Phonetic",   # 音标文本
            "POS",        # 词性标签
            "Verbs",      # 动词变位表 (HTML)
            "Meanings",   # 释义列表 (HTML)
            "Examples",   # 例句列表 (HTML)
        ],
        "css": _CARD_CSS,
        "cardTemplates": [
            {
                "Name": "Card 1: Audio → Details",
                "Front": _CARD1_FRONT,
                "Back": _CARD1_BACK,
            },
            {
                "Name": "Card 2: Word → Details",
                "Front": _CARD2_FRONT,
                "Back": _CARD2_BACK,
            },
        ],
    }


# ── 卡片 CSS ────────────────────────────────────────────────

_CARD_CSS = """
/* ── 全局 ─────────────────────────────────── */
.card {
    font-family: "Segoe UI", -apple-system, "Helvetica Neue", sans-serif;
    font-size: 16px;
    color: #2c3e50;
    line-height: 1.6;
    padding: 5px;
}
.word-lg {
    font-size: 40px;
    font-weight: 700;
    color: #1a1a2e;
    margin-bottom: 8px;
}
.word-md {
    font-size: 28px;
    font-weight: 700;
    color: #1a1a2e;
    margin-bottom: 10px;
}
.meta-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-bottom: 16px;
}
.pos-badge {
    display: inline-block;
    background: #e8f0fe;
    color: #1967d2;
    padding: 2px 10px;
    border-radius: 10px;
    font-size: 13px;
    font-weight: 600;
}
.phonetic {
    color: #5f6368;
    font-size: 15px;
}
.divider {
    border: none;
    border-top: 1px solid #e8eaed;
    margin: 8px 0 14px 0;
}
.section-title {
    font-size: 11px;
    font-weight: 700;
    color: #9aa0a6;
    text-transform: uppercase;
    letter-spacing: 1.5px;
    margin-bottom: 10px;
}
.meaning-item {
    margin-bottom: 12px;
}
.meaning-row {
    display: flex;
    align-items: flex-start;
    margin-bottom: 4px;
}
.meaning-icon {
    font-size: 18px;
    margin-right: 8px;
    flex-shrink: 0;
    line-height: 1.4;
}
.meaning-text {
    font-size: 15px;
    color: #2c3e50;
    line-height: 1.5;
}
.example-item {
    margin-left: 26px;
    padding: 5px 0 5px 12px;
    border-left: 3px solid #e8eaed;
    font-size: 14px;
    color: #5f6368;
    font-style: italic;
    line-height: 1.5;
    margin-bottom: 4px;
}

/* ── 动词变位 ─────────────────────────────── */
.verbs-section {
    margin: 10px 0 4px 0;
    padding: 10px 14px;
    background: #f8f9fa;
    border-radius: 8px;
    border: 1px solid #e8eaed;
}
.verb-item {
    display: flex;
    align-items: baseline;
    padding: 3px 0;
    font-size: 14px;
    line-height: 1.6;
}
.verb-label {
    color: #5f6368;
    font-size: 12px;
    min-width: 120px;
    flex-shrink: 0;
}
.verb-text {
    color: #1a1a2e;
    font-weight: 600;
    font-size: 15px;
}

/* ── 夜间模式适配 ─────────────────────────── */
.card.night_mode {
    color: #e8eaed;
}
.night_mode .word-lg,
.night_mode .word-md {
    color: #ffffff;
}
.night_mode .pos-badge {
    background: #1a3a5c;
    color: #8ab4f8;
}
.night_mode .phonetic {
    color: #9aa0a6;
}
.night_mode .divider {
    border-top-color: #3c4043;
}
.night_mode .section-title {
    color: #9aa0a6;
}
.night_mode .meaning-text {
    color: #e8eaed;
}
.night_mode .example-item {
    border-left-color: #3c4043;
    color: #9aa0a6;
}
.night_mode .meaning-item {
    /* inherit */
}
.night_mode .verbs-section {
    background: #1e1e2e;
    border-color: #3c4043;
}
.night_mode .verb-label {
    color: #9aa0a6;
}
.night_mode .verb-text {
    color: #e8eaed;
}
"""

# ── 卡片模板 ─────────────────────────────────────────────────

# 卡片 1 正面：只有音频
_CARD1_FRONT = """\
<div class="card" style="display:flex;align-items:center;justify-content:center;\
min-height:280px;text-align:center;">
    <div>{{AudioFile}}</div>
</div>
"""

# 卡片 1 背面：完整信息
_CARD1_BACK = """\
<div class="card">
    <div class="word-md">{{Word}}</div>
    <div class="meta-row">
        {{POS}}
        <span class="phonetic">{{Phonetic}}</span>
    </div>
    {{Verbs}}
    <hr class="divider">
    <div class="section-title">💡 释义 & 例句</div>
    {{Meanings}}
</div>
"""

# 卡片 2 正面：只有单词
_CARD2_FRONT = """\
<div style="display:flex;align-items:center;justify-content:center;\
min-height:280px;text-align:center;">
    <div style="font-size:52px;font-weight:700;color:#1a1a2e;\
font-family:'Segoe UI',-apple-system,sans-serif;">
        {{Word}}
    </div>
</div>
<script>
/* 适配夜间模式文字颜色 */
if (document.body.classList.contains('nightMode') ||
    document.documentElement.classList.contains('night_mode')) {
    var el = document.currentScript.parentElement.querySelector('div > div');
    if (el) el.style.color = '#ffffff';
}
</script>
"""

# 卡片 2 背面：完整信息 + 音频
_CARD2_BACK = """\
<div class="card">
    <div class="word-md">{{Word}}</div>
    <div class="meta-row">
        {{POS}}
        <span class="phonetic">{{Phonetic}}</span>
        <span style="margin-left:4px;">{{AudioFile}}</span>
    </div>
    {{Verbs}}
    <hr class="divider">
    <div class="section-title">💡 释义 & 例句</div>
    {{Meanings}}
</div>
"""
