"""
卡片字段构建器
将抓取的单词数据组装为 Anki 卡片所需的 HTML 字段内容。

输出字段:
    Word      — 纯文本单词
    AudioFile — [sound:xxx.mp3] 音频引用
    Phonetic  — 音标 HTML
    POS       — 词性标签 HTML
    Meanings  — 释义 + 例句 HTML（每个释义配一个例句）
    Examples  — 保留字段（当前为空，所有内容在 Meanings 中）
"""

from emoji_map import get_emoji
from config import PRONUNCIATION as DEFAULT_PRONUNCIATION


def build_card_fields(
    data: dict,
    pronunciation_pref: str = DEFAULT_PRONUNCIATION,
    audio_refs: dict[str, str] | None = None,
) -> dict[str, str]:
    """
    从抓取数据构建 Anki 字段内容。

    参数:
        data: scrape_word() 返回的数据
        pronunciation_pref: "uk" | "us" | "both"
        audio_refs: {"uk": "[sound:xxx.mp3]", "us": "[sound:yyy.mp3]"} 或空

    返回:
        {"Word": str, "AudioFile": str, "Phonetic": str, "POS": str,
         "Verbs": str, "Meanings": str, "Examples": str}
    """
    if audio_refs is None:
        audio_refs = {}

    word = data.get("word", "")
    pos_list = data.get("pos", [])
    pronunciation = data.get("pronunciation", [])
    definitions = data.get("definition", [])
    verbs = data.get("verbs", [])

    return {
        "Word": word,
        "AudioFile": _build_audio_field(audio_refs, pronunciation_pref),
        "Phonetic": _build_phonetic_field(pronunciation, pronunciation_pref),
        "POS": _build_pos_field(pos_list),
        "Verbs": _build_verbs_field(verbs),
        "Meanings": _build_meanings_field(word, definitions),
        "Examples": "",  # 所有内容已整合到 Meanings 中
    }


# ── 各字段构建 ──────────────────────────────────────────────


def _build_audio_field(audio_refs: dict[str, str], pref: str) -> str:
    """构建音频引用字段。返回 Anki [sound:] 引用。"""
    refs = []
    if pref in ("uk", "both") and "uk" in audio_refs:
        refs.append(audio_refs["uk"])
    if pref in ("us", "both") and "us" in audio_refs:
        refs.append(audio_refs["us"])
    return "".join(refs)


def _build_phonetic_field(pronunciation: list[dict], pref: str) -> str:
    """构建音标 HTML 字段。"""
    # 按 lang 分组
    uk_list = [p for p in pronunciation if p.get("lang") == "uk"]
    us_list = [p for p in pronunciation if p.get("lang") == "us"]

    parts = []

    if pref in ("uk", "both") and uk_list:
        # 取第一个 UK 发音
        pron_text = uk_list[0].get("pron", "")
        parts.append(f'<span style="color:#1a73e8;font-weight:600;">UK</span> '
                     f'<span>{_escape_html(pron_text)}</span>')

    if pref in ("us", "both") and us_list:
        pron_text = us_list[0].get("pron", "")
        parts.append(f'<span style="color:#ea4335;font-weight:600;">US</span> '
                     f'<span>{_escape_html(pron_text)}</span>')

    if not parts:
        # Fallback: 取所有不重复音标
        seen = set()
        all_pron = []
        for p in pronunciation:
            pt = p.get("pron", "")
            if pt and pt not in seen:
                seen.add(pt)
                all_pron.append(f'<span>{_escape_html(pt)}</span>')
        return " ".join(all_pron)

    return " &nbsp;•&nbsp; ".join(parts)


def _build_pos_field(pos_list: list[str]) -> str:
    """构建词性标签 HTML。"""
    if not pos_list:
        return ""
    badges = []
    for pos in pos_list:
        badges.append(
            f'<span class="pos-badge">{_escape_html(pos)}</span>'
        )
    return "".join(badges)


# ── 动词时态 → 中文标签映射 ─────────────────────────────────
_VERB_TENSE_LABELS: dict[str, str] = {
    "present": "现在时",
    "plain form": "原形",
    "plain": "原形",
    "past": "过去式",
    "past tense": "过去式",
    "past participle": "过去分词",
    "present participle": "现在分词／进行时",
    "gerund": "动名词／进行时",
    "third-person singular": "第三人称单数",
    "third person singular": "第三人称单数",
    "he/she/it form": "第三人称单数",
}


def _build_verbs_field(verbs: list[dict]) -> str:
    """构建动词变位 HTML。每个变位一行，附中文时态说明。"""
    if not verbs:
        return ""

    lines: list[str] = []
    for v in verbs:
        eng_type = v.get("type", "").strip()
        text = v.get("text", "").strip()
        if not text:
            continue

        # 尝试匹配中文标签（大小写不敏感）
        cn_label = ""
        key_lower = eng_type.lower()
        for eng_key, cn in _VERB_TENSE_LABELS.items():
            if eng_key in key_lower:
                cn_label = cn
                break

        if cn_label:
            label = f"{eng_type}（{cn_label}）"
        else:
            label = eng_type

        lines.append(
            f'<div class="verb-item">'
            f'<span class="verb-label">{_escape_html(label)}</span>'
            f'<span class="verb-text">{_escape_html(text)}</span>'
            f"</div>"
        )

    if not lines:
        return ""

    return (
        '<div class="verbs-section">'
        + "\n".join(lines)
        + "</div>"
    )


def _build_meanings_field(word: str, definitions: list[dict]) -> str:
    """构建释义 + 例句 HTML。每个释义配一个英文例句（不含中文翻译）。"""
    if not definitions:
        return '<div style="color:#9aa0a6;">(no definitions found)</div>'

    word_emoji = get_emoji(word)
    html_parts = []

    for defn in definitions:
        translation = defn.get("translation", "")
        example_list = defn.get("example", [])

        if not translation:
            continue

        # 释义行（emoji + 中文）
        if word_emoji:
            meaning_display = (
                f'<span class="meaning-icon">{word_emoji}</span>'
                f'<span class="meaning-text">{_escape_html(translation)}</span>'
            )
        else:
            meaning_display = (
                f'<span class="meaning-icon" style="font-size:14px;">🔹</span>'
                f'<span class="meaning-text">{_escape_html(translation)}</span>'
            )

        html_parts.append('<div class="meaning-item">')
        html_parts.append(f'<div class="meaning-row">{meaning_display}</div>')

        # 第一个英文例句
        if example_list:
            first_example = example_list[0]
            example_text = first_example.get("text", "")
            if example_text:
                html_parts.append(
                    f'<div class="example-item">{_escape_html(example_text)}</div>'
                )

        html_parts.append("</div>")

    return "\n".join(html_parts)


# ── 辅助 ────────────────────────────────────────────────────


def _escape_html(text: str) -> str:
    """转义 HTML 特殊字符"""
    return (
        text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
    )


# ── 提取音频 URL ────────────────────────────────────────────

def get_audio_urls(pronunciation: list[dict], pref: str) -> dict[str, str]:
    """
    从发音数据中提取需要下载的音频 URL。

    参数:
        pronunciation: 抓取数据中的 pronunciation 列表
        pref: "uk" | "us" | "both"

    返回:
        {"uk": "https://...", "us": "https://..."}
    """
    urls: dict[str, str] = {}

    uk_list = [p for p in pronunciation if p.get("lang") == "uk"]
    us_list = [p for p in pronunciation if p.get("lang") == "us"]

    if pref in ("uk", "both") and uk_list:
        urls["uk"] = uk_list[0].get("url", "")

    if pref in ("us", "both") and us_list:
        urls["us"] = us_list[0].get("url", "")

    return urls
