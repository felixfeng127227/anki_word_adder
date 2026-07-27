#!/usr/bin/env python3
"""
Cambridge Dictionary → Anki 单词卡片导入工具

用法:
    python add_word.py hello                  # 添加单个单词
    python add_word.py hello apple run        # 批量添加
    python add_word.py --file words.txt       # 从文件导入
    python add_word.py hello --deck "MyDeck"  # 指定牌组
    python add_word.py hello --pron uk        # 仅英式发音
    python add_word.py hello --pron us        # 仅美式发音
    python add_word.py hello --pron both      # 两者（默认）

前置条件:
    1. Anki 必须正在运行
    2. Anki 必须安装 AnkiConnect 插件
       安装地址: https://ankiweb.net/shared/info/2055492159
"""

import argparse
import sys
import os

# 确保可以导入同目录下的模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (
    DECK_NAME,
    PRONUNCIATION as DEFAULT_PRON,
    VERBOSE,
)
from scraper import scrape_word, WordNotFoundError
from card_builder import build_card_fields, get_audio_urls
from anki_client import (
    check_connection,
    ensure_deck,
    ensure_note_type,
    store_audio_file,
    add_note,
    AnkiConnectError,
)


def main():
    parser = argparse.ArgumentParser(
        description="从剑桥词典抓取单词数据并导入 Anki 卡片",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python add_word.py hello
  python add_word.py hello apple world --deck "English::IELTS"
  python add_word.py --file words.txt --pron uk
  python add_word.py cook --pron both
        """,
    )
    parser.add_argument(
        "words", nargs="*",
        help="要添加的单词（可多个）",
    )
    parser.add_argument(
        "--deck", "-d",
        default=DECK_NAME,
        help=f"目标牌组名（默认: {DECK_NAME}）",
    )
    parser.add_argument(
        "--pron", "-p",
        default=DEFAULT_PRON,
        choices=["uk", "us", "both"],
        help=f"发音偏好: uk/us/both（默认: {DEFAULT_PRON}）",
    )
    parser.add_argument(
        "--file", "-f",
        help="从文件读取单词（每行一个）",
    )
    parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="静默模式",
    )

    args = parser.parse_args()

    # 收集单词
    words = list(args.words)
    if args.file:
        try:
            with open(args.file, "r", encoding="utf-8") as f:
                file_words = [
                    line.strip()
                    for line in f
                    if line.strip() and not line.strip().startswith("#")
                ]
                words.extend(file_words)
        except FileNotFoundError:
            print(f"✗ File not found: {args.file}")
            sys.exit(1)

    if not words:
        parser.print_help()
        print("\n✗ No words specified. Provide words as arguments or use --file.")
        sys.exit(1)

    # 去重保持顺序
    seen = set()
    words = [w for w in words if not (w.lower() in seen or seen.add(w.lower()))]

    if not args.quiet:
        print(f"\n{'─' * 55}")
        print(f"  Cambridge Dictionary → Anki 单词导入")
        print(f"  单词: {', '.join(words)}")
        print(f"  牌组: {args.deck}")
        print(f"  发音: {args.pron}")
        print(f"{'─' * 55}\n")

    # 1. 检查 Anki 连接
    if not args.quiet:
        print("🔌 检查 Anki 连接...")
    if not check_connection():
        print("\n✗ 无法连接到 AnkiConnect！")
        print("  请确保:")
        print("  1. Anki 正在运行")
        print("  2. 已安装 AnkiConnect 插件")
        print("     安装地址: https://ankiweb.net/shared/info/2055492159")
        sys.exit(1)

    # 2. 确保牌组和笔记类型存在
    if not args.quiet:
        print("📦 初始化牌组和模板...")
    ensure_deck(args.deck)
    ensure_note_type()

    # 3. 逐个处理单词
    success = 0
    fail = 0
    skip = 0

    for word in words:
        try:
            if not args.quiet:
                print(f"\n🔍 正在查询: {word}")

            # 抓取数据
            data = scrape_word(word)
            if not args.quiet:
                pos_str = ", ".join(data.get("pos", []))
                def_count = len(data.get("definition", []))
                print(f"   ✓ 找到: {data['word']}  [{pos_str}]  ({def_count} 条释义)")

            # 提取需要下载的音频 URL
            audio_urls = get_audio_urls(data.get("pronunciation", []), args.pron)

            # 下载并存储音频
            audio_refs: dict[str, str] = {}
            for lang, url in audio_urls.items():
                if url:
                    ref = store_audio_file(url, word, lang)
                    if ref:
                        audio_refs[lang] = ref

            # 构建卡片字段
            fields = build_card_fields(data, args.pron, audio_refs)

            # 添加笔记
            note_id = add_note(args.deck, fields)
            if not args.quiet:
                phon = data.get("pronunciation", [])
                phon_info = ""
                if phon:
                    uk = next((p for p in phon if p.get("lang") == "uk"), None)
                    us = next((p for p in phon if p.get("lang") == "us"), None)
                    parts = []
                    if uk:
                        parts.append(f"UK {uk['pron']}")
                    if us:
                        parts.append(f"US {us['pron']}")
                    if parts:
                        phon_info = "  |  " + " / ".join(parts)

                audio_info = " 🔊" if audio_refs else ""
                print(f"   ✅ 已添加到 Anki!  (note #{note_id}){phon_info}{audio_info}")

            success += 1

        except WordNotFoundError as e:
            if not args.quiet:
                print(f"   ⚠️  未找到: {word}")
            else:
                print(f"⚠️  {word}: not found")
            fail += 1

        except AnkiConnectError as e:
            msg = str(e)
            if "duplicate" in msg.lower():
                if not args.quiet:
                    print(f"   ⏭️  已存在，跳过")
                skip += 1
                continue
            print(f"   ✗ Anki 错误: {e}")
            fail += 1
            break  # 非重复错误说明 Anki 出问题了，停止继续

        except Exception as e:
            if not args.quiet:
                print(f"   ✗ 错误: {e}")
            else:
                print(f"✗  {word}: {e}")
            fail += 1

    # 4. 总结
    print(f"\n{'─' * 55}")
    print(f"  完成! 成功: {success}, 跳过: {skip}, 失败: {fail}")
    print(f"{'─' * 55}\n")


if __name__ == "__main__":
    main()
