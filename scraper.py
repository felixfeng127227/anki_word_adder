"""
剑桥词典抓取模块
从 dictionary.cambridge.org 抓取单词数据（发音、释义、例句等），
同时从 simple.wiktionary.org 抓取动词变形表。

Python 移植版 —— 原 Node.js data.js 的逻辑
"""

import time
import requests
from bs4 import BeautifulSoup

from config import DICT_LANGUAGE, REQUEST_TIMEOUT, CACHE_TTL, VERBOSE

# ── HTTP 客户端 ──────────────────────────────────────────────
_session = requests.Session()
_session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
})

# ── 内存缓存 ─────────────────────────────────────────────────
_cache: dict[str, tuple[float, dict]] = {}


def _get_cached(key: str) -> dict | None:
    if CACHE_TTL <= 0:
        return None
    entry = _cache.get(key)
    if entry and time.time() - entry[0] < CACHE_TTL:
        return entry[1]
    _cache.pop(key, None)
    return None


def _set_cache(key: str, data: dict) -> None:
    if CACHE_TTL <= 0:
        return
    _cache[key] = (time.time(), data)
    # 防止缓存无限增长
    if len(_cache) > 500:
        now = time.time()
        expired = [k for k, v in _cache.items() if now - v[0] > CACHE_TTL]
        for k in expired:
            _cache.pop(k, None)


# ── 语言映射 ────────────────────────────────────────────────
def _resolve_language(slug: str) -> tuple[str, str]:
    """
    返回 (language, nation)
    language: english / english-chinese-simplified / english-chinese-traditional
    nation: us / uk
    """
    mapping = {
        "en": ("english", "us"),
        "uk": ("english", "uk"),
        "en-cn": ("english-chinese-simplified", "us"),
        "en-tw": ("english-chinese-traditional", "us"),
    }
    return mapping.get(slug, mapping["en-cn"])


# ── 主抓取函数 ──────────────────────────────────────────────
def scrape_word(word: str, dict_language: str = DICT_LANGUAGE) -> dict:
    """
    抓取单词的完整数据。

    返回格式:
    {
        "word": str,
        "pos": [str, ...],
        "pronunciation": [
            {"pos": str, "lang": "uk"|"us", "url": str, "pron": str},
            ...
        ],
        "definition": [
            {
                "id": int,
                "pos": str,
                "source": str,
                "text": str,        # 英文释义
                "translation": str,  # 中文翻译
                "example": [
                    {"id": int, "text": str, "translation": str},
                    ...
                ],
            },
            ...
        ],
        "verbs": [
            {"id": int, "type": str, "text": str},
            ...
        ],
    }
    """
    language, nation = _resolve_language(dict_language)
    url = f"https://dictionary.cambridge.org/{nation}/dictionary/{language}/{word}"
    cache_key = f"cambridge_{url}"

    cached = _get_cached(cache_key)
    if cached:
        if VERBOSE:
            print(f"    [cache] {word}")
        return cached

    # 并行抓取剑桥词典 + Wiktionary（Python 层面）
    wiki_future = _fetch_wiktionary_verbs(word)
    resp = _session.get(url, timeout=REQUEST_TIMEOUT)

    if resp.status_code != 200:
        raise WordNotFoundError(f"Word '{word}' not found (HTTP {resp.status_code})")

    soup = BeautifulSoup(resp.text, "html.parser")

    # ── 单词 ──
    word_el = soup.select_one(".hw.dhw")
    if not word_el:
        raise WordNotFoundError(f"Word '{word}' not found on page")
    word_text = word_el.get_text(separator=" ", strip=True)

    # ── 词性 ──
    pos_els = soup.select(".pos.dpos")
    pos_list = list(dict.fromkeys(el.get_text(separator=" ", strip=True) for el in pos_els))

    # ── 发音 ──
    pronunciation = []
    site_url = "https://dictionary.cambridge.org"

    for pos_header in soup.select(".pos-header.dpos-h"):
        pos_node = pos_header.select_one(".dpos-g")
        if not pos_node:
            continue
        p = pos_node.get_text(separator=" ", strip=True)

        for pron_node in pos_header.select(".dpron-i"):
            region_el = pron_node.select_one(".region.dreg")
            lang = region_el.get_text(separator=" ", strip=True) if region_el else ""
            source_el = pron_node.select_one("audio source")
            audio_src = source_el.get("src", "") if source_el else ""
            pron_text_el = pron_node.select_one(".pron.dpron")
            pron_text = pron_text_el.get_text(separator=" ", strip=True) if pron_text_el else ""

            if audio_src and pron_text:
                pronunciation.append({
                    "pos": p,
                    "lang": lang,
                    "url": site_url + audio_src if audio_src.startswith("/") else audio_src,
                    "pron": pron_text,
                })

    # ── 释义 ──
    definition = []
    for idx, def_block in enumerate(soup.select(".def-block.ddef_block")):
        # 词性
        entry_body = def_block.find_parent(class_="pr entry-body__el")
        def_pos = ""
        if entry_body:
            pos_el = entry_body.select_one(".pos.dpos")
            if pos_el:
                def_pos = pos_el.get_text(separator=" ", strip=True)

        # 词典来源
        dict_parent = def_block.find_parent(class_="pr dictionary")
        source = dict_parent.get("data-id", "") if dict_parent else ""

        # 英文释义
        text_el = def_block.select_one(".def.ddef_d.db")
        text = text_el.get_text(separator=" ", strip=True) if text_el else ""

        # 中文翻译
        trans_el = def_block.select_one(".def-body.ddef_b > span.trans.dtrans")
        translation = trans_el.get_text(separator=" ", strip=True) if trans_el else ""

        # 例句
        examples = []
        for ei, ex_el in enumerate(def_block.select(".def-body.ddef_b > .examp.dexamp")):
            eg_el = ex_el.select_one(".eg.deg")
            ex_text = eg_el.get_text(separator=" ", strip=True) if eg_el else ""
            ex_trans_el = ex_el.select_one(".trans.dtrans")
            ex_trans = ex_trans_el.get_text(separator=" ", strip=True) if ex_trans_el else ""
            if ex_text:
                examples.append({"id": ei, "text": ex_text, "translation": ex_trans})

        definition.append({
            "id": idx,
            "pos": def_pos,
            "source": source,
            "text": text,
            "translation": translation,
            "example": examples,
        })

    # ── 动词变形（同步获取结果） ──
    verbs = wiki_future

    result = {
        "word": word_text,
        "pos": pos_list,
        "pronunciation": pronunciation,
        "definition": definition,
        "verbs": verbs,
    }

    _set_cache(cache_key, result)
    return result


# ── Wiktionary 动词变形 ─────────────────────────────────────
def _fetch_wiktionary_verbs(entry: str) -> list[dict]:
    """从 Simple Wiktionary 抓取动词变形表"""
    wiki_url = f"https://simple.wiktionary.org/wiki/{entry}"
    try:
        resp = _session.get(wiki_url, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        verbs: list[dict] = []

        for cell in soup.select(".inflection-table tr td"):
            cell_text = cell.get_text(separator=" ", strip=True)
            if not cell_text:
                continue

            p_el = cell.find("p")
            if not p_el:
                continue

            p_text = p_el.get_text(separator=" ", strip=True)
            parts = [p.strip() for p in p_text.split("\n") if p.strip()]

            if len(parts) >= 2:
                vtype, vtext = parts[0], parts[1]
                if vtype and vtext:
                    verbs.append({"id": len(verbs), "type": vtype, "text": vtext})
            else:
                # 处理 <br> 分隔的情况
                html_content = str(p_el)
                if "<br>" in html_content or "<br/>" in html_content:
                    import re
                    html_parts = re.split(r"<br\s*/?>", html_content, maxsplit=1)
                    if len(html_parts) >= 2:
                        vtype = BeautifulSoup(html_parts[0], "html.parser").get_text(separator=" ", strip=True)
                        vtext = BeautifulSoup(html_parts[1], "html.parser").get_text(separator=" ", strip=True)
                        if vtype and vtext:
                            verbs.append({"id": len(verbs), "type": vtype, "text": vtext})

        return verbs
    except Exception:
        if VERBOSE:
            print(f"    [warn] Failed to fetch Wiktionary verbs for '{entry}'")
        return []


# ── 异常 ─────────────────────────────────────────────────────
class WordNotFoundError(Exception):
    """单词未找到"""
    pass
