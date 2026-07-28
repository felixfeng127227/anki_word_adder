# Anki Word Adder

从 [Cambridge Dictionary](https://dictionary.cambridge.org/) 抓取单词数据（音标、发音音频、释义、例句、动词变位），一键导入 [Anki](https://apps.ankiweb.net/) 卡片。

每条单词生成 **两张卡片**：
- 🎧 **听力卡** — 正面播放发音，背面显示完整信息
- 📖 **单词卡** — 正面显示单词，背面显示完整信息 + 音频

---

## 前置条件

### 1. 安装 Anki

从 [https://apps.ankiweb.net/](https://apps.ankiweb.net/) 下载安装。

### 2. 安装 AnkiConnect 插件

1. 打开 Anki → 工具 → 附加组件（Add-ons）
2. 点击「获取插件」（Get Add-ons）
3. 输入代码：**`2055492159`**
4. 安装后**重启 Anki**

> AnkiConnect 安装地址：[https://ankiweb.net/shared/info/2055492159](https://ankiweb.net/shared/info/2055492159)

---

## 安装

```bash
# 克隆仓库
git clone git@github.com:felixfeng127227/anki_word_adder.git
cd anki-word-adder

# 安装依赖
pip install -r requirements.txt
```

需要 Python 3.10+

---

## 使用方法

### 确保 Anki 正在运行！

脚本通过 AnkiConnect（端口 8765）与 Anki 通信，**Anki 必须先打开**。

---

### 命令行

```bash
# 单个单词
python add_word.py hello

# 批量添加
python add_word.py hello apple world banana

# 从文件导入（每行一个单词）
python add_word.py --file words.txt

# 指定牌组
python add_word.py hello --deck "English::IELTS"

# 仅英式发音
python add_word.py hello --pron uk

# 静默模式
python add_word.py hello --quiet
```

`words.txt` 示例：

```text
hello
apple
beautiful
# 以 # 开头的行为注释，会被忽略
run
jump
```

---

### PyCharm

1. 用 PyCharm 打开项目目录
2. 右键 `add_word.py` → **Run 'add_word'**
3. 首次运行会报错（缺少参数），点 **Edit Configurations** → 在 **Parameters** 栏填入单词，例如 `hello`
4. 之后直接点 ▶ 运行

---

### 终端（PyCharm 内置 Terminal）

在 PyCharm 底部打开 **Terminal** 标签页，和命令行一样：

```bash
python add_word.py hello apple world
```

---

## 配置

编辑 `config.py` 修改默认行为：

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `PRONUNCIATION` | 发音偏好：`uk` / `us` / `both` | `uk` |
| `DECK_NAME` | 默认目标牌组（`::` 表示子层级） | `English::Vocabulary` |
| `NOTE_TYPE_NAME` | Anki 笔记类型名称 | `Cambridge Word` |
| `DICT_LANGUAGE` | 词典语言：`en` / `en-cn` / `en-tw` | `en-cn` |
| `CACHE_TTL` | 缓存时间（秒），0 表示不缓存 | `1800` |
| `USE_EMOJI` | 是否用 emoji 图标替代中文释义 | `True` |

大部分配置可用命令行参数覆盖，执行 `python add_word.py --help` 查看。

---

## 卡片内容示例

以 `cook` 为例，卡片背面显示：

```
cook
[verb] [noun]    UK /kʊk/  •  US /kʊk/ 🔊

┌──────────────────────────────────────┐
│ Plain form（原形）             cook  │
│ Third-person singular（三单）  cooks  │
│ Past tense（过去式）          cooked  │
│ Past participle（过去分词）   cooked  │
│ Present participle（进行时）  cooking │
└──────────────────────────────────────┘

💡 释义 & 例句
  🍳 烹饪，做饭
     I learned to cook from my mother.
  🍳 厨师，烹饪
     He is a great cook.
```

---

## 注意事项

- **Anki 必须先启动**，否则脚本无法连接 AnkiConnect
- 重复添加同一个单词到同一牌组会自动跳过
- 首次运行时脚本会自动在 Anki 中创建牌组和笔记类型
- 动词变位数据来源于 [Simple Wiktionary](https://simple.wiktionary.org/)

---

## 致谢

- 词典抓取部分逻辑参考了 [chenelias/cambridge-dictionary-api](https://github.com/chenelias/cambridge-dictionary-api)
- 通过 [AnkiConnect](https://ankiweb.net/shared/info/2055492159) 与 Anki 通信

---

## 开源协议

MIT License
