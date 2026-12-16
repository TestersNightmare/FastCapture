"""Search clipboard metadata without opening the user's files."""
import re
import unicodedata


def text_preview(text, needle):
    """Put the first search hit near the start of the single-line preview."""
    if len(text) <= 36:
        return text
    folded = text.casefold()
    pos = folded.find(needle)
    if pos <= 24:
        return text[:512]
    if len(folded) != len(text):
        # Some letters expand when folded, such as German ß.
        offset = 0
        for index, char in enumerate(text):
            offset += len(char.casefold())
            if offset > pos:
                pos = index
                break
    return "…" + text[pos - 12:pos + 499]


def history_matcher(query, category, mode):
    """Compile once per page. SQLite filters before sorting and pagination."""
    query = query.strip().casefold()
    if category == 1 and mode in ("all", "size"):
        query = re.sub(r"(?<=\d)\s*[x×*]\s*(?=\d)", "x", query)
    terms = query.split()
    if category == 0:
        if mode == "phrase":
            return lambda text, *_: query in text.casefold()

        def matches_text(text, *_):
            content = text.casefold()
            return all(word in content for word in terms)
        return matches_text

    def matches(text, path, kind, width, height):
        # Raw clipboard images are stored as PNG, including older unnamed blobs.
        name = (text or "").casefold()
        extension = name.rpartition(".")[2] if "." in name else ""
        if kind == "image":
            extension = "png"
        if mode == "extension":
            return bool(extension) and extension == query.removeprefix("*").removeprefix(".")
        if mode == "name":
            return all(word in name for word in terms)
        if category == 2:
            location = (path or "").casefold().replace("\\", "/")
            if mode == "path":
                return all(word.replace("\\", "/") in location for word in terms)
            return all(extension == word[2:] if word.startswith("*.") else
                       word in name or word.replace("\\", "/") in location for word in terms)
        dimensions = f"{width}x{height}"
        if mode == "size":
            return query in (dimensions, str(width), str(height))
        return all(word in name or word in dimensions or
                   word.removeprefix("*").removeprefix(".") == extension for word in terms)

    return matches


# Keep the original symbol order and add searchable names for each group.
_GROUPS = (
    ("标点", "，。；：？！、（）【】《》「」『』“”‘’…—·",
     "逗号 句号 分号 冒号 问号 感叹号 顿号 左圆括号 右圆括号 左方括号 右方括号 左书名号 右书名号 "
     "左直角引号 右直角引号 左双直角引号 右双直角引号 左双引号 右双引号 左单引号 右单引号 省略号 破折号 间隔号"),
    ("数学", "±×÷≈≠≤≥∞√∑∏∫∂∆∈∉∩∪⊂⊆∅",
     "正负号 乘号 除号 约等于 不等于 小于等于 大于等于 无穷大无限 根号平方根 求和 连乘 积分 偏导数 增量三角 属于 不属于 交集 并集 真子集 子集 空集"),
    ("箭头", "←↑→↓↔↕⇒⇐⇔↗↘↙↖",
     "向左 向上 向右 向下 左右双向 上下双向 向右双线 向左双线 左右双向双线 右上 右下 左下 左上"),
    ("单位", "℃℉°％‰", "摄氏度温度 华氏度温度 度数角度 百分号 千分号"),
    ("货币", "￥$€£¢¥", "人民币元日元 美元美金 欧元 英镑 美分 日元人民币"),
    ("商标", "©®™", "版权 注册 商标"),
    ("图形", "★☆◆◇●○■□▲△▼▽", "实心五角星 空心五角星 实心菱形 空心菱形 实心圆 空心圆 实心方块 空心方块 "
     "实心上三角 空心上三角 实心下三角 空心下三角"),
    ("标记", "✓✔✗✘", "对勾 粗对勾 叉号 粗叉号"),
    ("扑克", "♥♡♠♣♦", "实心爱心红心 空心爱心红心 黑桃 梅花 方片"),
    ("带圈数字", "①②③④⑤⑥⑦⑧⑨⑩", "1 2 3 4 5 6 7 8 9 10"),
    ("括号数字", "⑴⑵⑶⑷⑸", "1 2 3 4 5"),
)
SYMBOL_NAMES = {symbol: f"{name}箭头" if group == "箭头" else f"{group} {name}"
                for group, symbols, names in _GROUPS
                for symbol, name in zip(symbols, names.split(), strict=True)}


def matching_symbols(query, mode="all"):
    query = query.strip().casefold()
    terms = query.split()
    code = query.removeprefix("u+").removeprefix("0x")
    for symbol, label in SYMBOL_NAMES.items():
        if not query:
            yield symbol
        elif mode == "unicode" or query.startswith(("u+", "0x")):
            if f"{ord(symbol):04x}".startswith(code):
                yield symbol
        else:
            names = f"{label} {unicodedata.name(symbol, '').casefold()}"
            if symbol in "✓✔":
                names += " 打勾 勾选 对号 正确"
            elif symbol in "✗✘":
                names += " 打叉 错误"
            if mode == "all":
                names += f" {symbol}"
                if len(query) == 4:
                    names += f" {ord(symbol):04x}"
            if all(word in names for word in terms):
                yield symbol
