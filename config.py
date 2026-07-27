"""
Cambridge Dictionary → Anki 配置
可通过命令行参数覆盖大部分配置项
"""

# ── 发音偏好 ─────────────────────────────
# "uk"   = 仅英式发音 + 英式音标
# "us"   = 仅美式发音 + 美式音标
# "both" = 英式 + 美式（默认）
PRONUNCIATION = "uk"

# ── Anki 相关 ────────────────────────────
# AnkiConnect 本地 API 地址
ANKICONNECT_URL = "http://localhost:8765"

# 默认目标牌组（可用 :: 表示子牌组层级）
DECK_NAME = "English::Vocabulary"

# 笔记类型名称（首次运行会自动创建）
NOTE_TYPE_NAME = "Cambridge Word"

# ── 词典抓取 ─────────────────────────────
# 词典语言：en / en-cn (英汉简体) / en-tw (英汉繁体)
DICT_LANGUAGE = "en-cn"

# 请求超时（秒）
REQUEST_TIMEOUT = 10

# 缓存 TTL（秒），0 表示不缓存
CACHE_TTL = 1800

# ── 卡片内容 ─────────────────────────────
# 是否使用 emoji 图标替代中文释义（查不到时 fallback 中文）
USE_EMOJI = True

# ── 日志 ─────────────────────────────────
VERBOSE = True
