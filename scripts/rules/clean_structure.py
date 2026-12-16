#!/usr/bin/env python3
"""全书结构清洗规则（Quarto Book 源稿前置处理）。

对外只暴露 ``clean_structure(text) -> str``：接收教学版全书原文，返回单个
清洗后的 Markdown 文本（YAML frontmatter 已剥离）。下游依次执行 fem-weak
裁剪、语义引用转换与按 H1/H2 拆章。

本模块刻意保持自包含：不依赖 ``scripts/trimlib.py``（它不在 ``scripts/book``
的导入路径上），只用精确字符串 / 结构锚点编辑，任何锚点数量不符立即抛错，
避免静默漏改。
"""
from __future__ import annotations

import re

# ---- 结构锚点（整行精确匹配） ------------------------------------------------
_H1_PART4 = "# 第四篇 编译：理解NML如何生成原生程序"
_H1_PART5 = "# 第五篇 应用：从典型方程到多物理场"
_H1_PART6 = "# 第六篇 精通：结果判断、扩展与AI原生工程"
_H1_APPENDIX = "# 附录 速查、练习、迁移与索引"
_H2_TOC = "## 目录"
_H2_PREFACE = "## 前言（Preface）"
_H3_C7 = "### C.7 第六篇练习：结果判断与语言扩展"
_H3_C5 = "### C.5 第四篇练习：编译、生成与运行"
_H3_C6 = "### C.6 第五篇练习：典型PDE应用"
_COVER_STYLES = ("Title", "Subtitle", "Date")

# 全文收尾自检：只允许新章号/新篇号存在，旧标题必须整体消失。
_OLD_CHAPTER_TITLES = (
    "第十七章 从源程序（Source Program）到抽象语法树（Abstract Syntax Tree, AST）与 "
    "NML 中间表示（NML Intermediate Representation, N-IR）",
    "第十八章 原生C（Native C）、Fortran与后端生成（Backend Generation）",
    "第十九章 运行时（Runtime）、输入输出（Input/Output, I/O）、构建（Build）与性能（Performance）",
    "第二十五章 数值结果的可靠性判断（Reliability Assessment of Numerical Results）",
    "第二十六章 扩展NML（Extending NML）与智能体工程（Agentic Engineering）",
)
_OLD_PART_TITLES = (
    "# 第四篇 编译：理解NML如何生成原生程序",
    "# 第五篇 应用：从典型方程到多物理场",
    "# 第六篇 精通：结果判断、扩展与AI原生工程",
)
_OLD_CHAPTER_REF_RE = re.compile(r"第\s*(?:25|26)\s*章|第\s*19\s*[—–-]\s*25\s*章")

# ---- 重编号映射 --------------------------------------------------------------
# 中文章号：长的先写，避免「第二十」先命中「第二十一」的前缀
_CN_CHAPTER = {
    "第二十一": "第十八",
    "第二十二": "第十九",
    "第二十三": "第二十",
    "第二十四": "第二十一",
    "第二十": "第十七",
}
_CN_RE = re.compile("|".join(re.escape(k) for k in _CN_CHAPTER))

# 阿拉伯数字章号 / 公式表编号前缀
_AR_CHAPTER = {"20": "17", "21": "18", "22": "19", "23": "20", "24": "21"}


def _ar(num: str) -> str:
    return _AR_CHAPTER.get(num, num)


# 章号范围：第20—24章 / 第20-24章 / 第20~24章 / 第20～24章
_RANGE_RE = re.compile(r"第(2[0-4])([—\-~～])(2[0-4])章")
# 章号枚举：第14、15、20、21章
_LIST_RE = re.compile(r"第(\d+(?:、\d+)+)章")
# 单个章号：第20章
_SINGLE_RE = re.compile(r"第(2[0-4])章")
# 节号：### 20.1、见 24.18、§20.23、定理20.1（排除 20.0 这类数值字面量）
_SECTION_RE = re.compile(r"(?<![\d.])(2[0-4])(?=\.[1-9]\d*)")
# 公式编号：\text{（20-1）}、式(20-4)
_PAREN_NUM_RE = re.compile(r"([（(])(2[0-4])(?=-\d+[）)])")
# 无括号的表/式/图编号：式23-30
_LABEL_NUM_RE = re.compile(r"([表式图])(2[0-4])(?=-\d)")
# 附录 C 练习编号：练习C20-3
_EXERCISE_ID_RE = re.compile(r"(C)(2[0-4])(?=-\d)")
# 综合实践编号：综合实践20.A（旧 20—24 章 → 17—21 章）
_PROJECT_ID_RE = re.compile(r"(综合实践[ \t]*)(2[0-4])(?=\.[A-Z])")


# ---- 行级编辑工具 ------------------------------------------------------------
def _hits(lines: list[str], needle: str, count: int = 1) -> list[int]:
    found = [i for i, line in enumerate(lines) if line == needle]
    assert len(found) == count, (
        f"锚点 {needle!r} 期望 {count} 处，实际 {len(found)} 处"
    )
    return found


def _drop_lines(lines: list[str], indexes) -> None:
    for i in sorted(set(indexes), reverse=True):
        del lines[i]


def _drop_range(lines: list[str], start: str, end: str, *, include_end: bool = False) -> None:
    """删除从整行 ``start`` 到整行 ``end`` 之间的区间（默认不含 end 行）。"""
    s = _hits(lines, start)[0]
    e = _hits(lines, end)[0]
    assert e > s, f"区间端点顺序错误：{start!r} / {end!r}"
    _drop_lines(lines, range(s, e + 1 if include_end else e))


def _drop_cover_divs(lines: list[str]) -> None:
    """删除三个封面 div（含内容与收尾 :::）。"""
    for style in _COVER_STYLES:
        opener = f'::: {{custom-style="{style}"}}'
        start = _hits(lines, opener)[0]
        end = next(
            (i for i in range(start + 1, len(lines)) if lines[i].strip() == ":::"),
            None,
        )
        assert end is not None, f"封面 div {style!r} 缺少收尾 :::"
        _drop_lines(lines, range(start, end + 1))


def _sub(text: str, old: str, new: str, count: int = 1) -> str:
    found = text.count(old)
    assert found == count, f"替换目标期望 {count} 处，实际 {found} 处：{old[:60]!r}"
    return text.replace(old, new)


def _drop_exact_lines(lines: list[str], needles) -> None:
    for needle in needles:
        _drop_lines(lines, _hits(lines, needle))


_C_HEADING_RE = re.compile(r"^(#{3,6})[ \t]+C\.(\d+)(?:\.(\d+))?[ \t]*(.*)$")
_C_REF_RE = re.compile(r"\bC\.(\d+)(?:\.(\d+))?\b")


def _renumber_appendix_c(lines: list[str]) -> None:
    """按实际存在的 C.x 小节顺序连续重编号（含 C.x.y 子标题与正文引用）。"""
    starts: list[tuple[int, int]] = []
    for i, line in enumerate(lines):
        match = _C_HEADING_RE.match(line)
        if match and len(match.group(1)) == 3:
            starts.append((i, int(match.group(2))))
    assert starts, "附录 C 小节标题未找到"
    mapping = {old: new for new, (_line, old) in enumerate(starts, 1)}
    assert len(mapping) == len(starts), "附录 C 小节编号存在重复"

    def replace_ref(match: re.Match[str]) -> str:
        old = int(match.group(1))
        assert old in mapping, f"附录 C 引用指向已删除小节：{match.group()}"
        sub = match.group(2)
        return f"C.{mapping[old]}" + (f".{sub}" if sub else "")

    for i, line in enumerate(lines):
        match = _C_HEADING_RE.match(line)
        if match:
            old = int(match.group(2))
            assert old in mapping, f"意外的小节编号：{match.group()}"
            sub = match.group(3)
            new = f"C.{mapping[old]}" + (f".{sub}" if sub else "")
            lines[i] = f"{match.group(1)} {new} {match.group(4)}".rstrip()
        else:
            lines[i] = _C_REF_RE.sub(replace_ref, line)


def _normalize_blanks(lines: list[str]) -> None:
    """原稿没有连续三行以上的空行；删除区块后把空行游程归一为一个空行。"""
    out: list[str] = []
    for line in lines:
        if line.strip():
            out.append(line)
        elif out and out[-1].strip():
            out.append("")
    while out and not out[-1].strip():
        out.pop()
    lines[:] = out


# 已删章号：原第17—19章（编译）、第25—26章（精通）。
_DELETED_CHAPTERS = frozenset((17, 18, 19, 25, 26))
# 列表/范围混写的章号表达：第3、15、20—24章 / 第 18 章 / 第2—4、20章
_CHAPTER_REF_TOKEN = re.compile(r"第\s*([0-9\s、,，—–\-~～]+?)\s*章")


def _shift_chapter(number: int) -> int:
    return number - 3 if 20 <= number <= 24 else number


def _rewrite_chapter_refs(text: str) -> str:
    """删除指向已删章的引用，并把原第20—24章连续改为第17—21章。"""
    def replace(match: re.Match[str]) -> str:
        atoms = re.split(r"\s*[、,，]\s*", match.group(1).strip())
        kept: list[str] = []
        for atom in atoms:
            parts = [part.strip() for part in re.split(r"\s*[—–\-~～]\s*", atom) if part.strip()]
            if not parts or not all(part.isdigit() for part in parts):
                return match.group(0)
            numbers = [int(part) for part in parts]
            if len(numbers) == 1:
                number = numbers[0]
                if number in _DELETED_CHAPTERS:
                    continue
                kept.append(str(_shift_chapter(number)))
            elif len(numbers) == 2:
                left, right = numbers
                if left in _DELETED_CHAPTERS or right in _DELETED_CHAPTERS:
                    continue
                kept.append(f"{_shift_chapter(left)}—{_shift_chapter(right)}")
            else:
                return match.group(0)
        return "第" + "、".join(kept) + "章" if kept else ""

    return _CHAPTER_REF_TOKEN.sub(replace, text)


def _renumber(text: str) -> str:
    """重编号并清理已删篇目遗留的引用。"""
    # 数字章号与已删章引用已在 clean_structure 入口统一改写；此处只做连续重编
    text = _CN_RE.sub(lambda m: _CN_CHAPTER[m.group()], text)
    # 数字章号已由入口重写器一次性完成；此处不再二次映射，否则
    # 第23/24章→第20/21章后会被旧规则再次改成第17/18章。
    # 节号 / 公式号 / 表式图号 / 练习编号
    text = _SECTION_RE.sub(lambda m: _ar(m[1]), text)
    text = _PAREN_NUM_RE.sub(lambda m: m[1] + _ar(m[2]), text)
    text = _LABEL_NUM_RE.sub(lambda m: m[1] + _ar(m[2]), text)
    text = _EXERCISE_ID_RE.sub(lambda m: m[1] + _ar(m[2]), text)
    text = _PROJECT_ID_RE.sub(lambda m: m[1] + _ar(m[2]), text)
    # 篇号
    text = text.replace("第五篇", "第四篇")

    # 已删章号不得残留：整句删除或改为不点名表述
    replacements = {
        "附录A—F紧接第26章，为全书学习、编程实践和扩展开发提供集中参考。":
            "附录A—F为全书学习、编程实践和扩展开发提供集中参考。",
        "第1—4章 → 第5—11章 → 第20章 → 第25章 → 项目一":
            "第1—4章 → 第5—11章 → 第17—21章 → 项目一",
        "第5—11章 → 第17—19章 → 第26章 → 项目七":
            "第5—11章 → 项目七",
        "| $e$ | 误差 | error | 第25章、附录E |": "",
        "| 观测收敛阶 | observed convergence order | 由相邻网格或时间步误差估计的阶 | 第25章、附录E |":
            "| 观测收敛阶 | observed convergence order | 由相邻网格或时间步误差估计的阶 | 附录E |",
        "| 目标量 | quantity of interest | 工程分析重点关注的标量或场派生量 | 第25章 |":
            "| 目标量 | quantity of interest | 工程分析重点关注的标量或场派生量 |",
        "| 收敛阶 | convergence order | 误差相对网格或时间步的渐近幂次 | 第25章、附录E |":
            "| 收敛阶 | convergence order | 误差相对网格或时间步的渐近幂次 | 附录E |",
        "| 制造解法 | method of manufactured solutions | 先选光滑解，再由方程生成源项与边界数据 | 第25章、附录E |":
            "| 制造解法 | method of manufactured solutions | 先选光滑解，再由方程生成源项与边界数据 | 附录E |",
        "| 最大范数 | maximum norm | 由最大绝对值定义的范数 | 第25章 |":
            "| 最大范数 | maximum norm | 由最大绝对值定义的范数 |",
        "| 观测收敛阶 | 第25章；附录E |": "| 观测收敛阶 | 附录E |",
        "| 后处理 | 第19—25章 |": "| 后处理 | 第17—21章 |",
        "| 目标量 | 第25章 |": "",
        "| 制造解法 | 第25章；附录C、E |": "| 制造解法 | 附录C、E |",
        "| error norm | 误差范数 | 第25章 |": "",
    }
    for old, new in replacements.items():
        text = _sub(text, _rewrite_chapter_refs(old), new)
    text = re.sub(r"(?m)^正文：\s*$", "正文：误差与收敛相关内容", text)
    assert not _OLD_CHAPTER_REF_RE.search(text), (
        "仍存在指向已删章的引用：" + _OLD_CHAPTER_REF_RE.search(text).group()
    )
    return text


# ---------------------------------------------------------------------------
# 收尾自检：检查旧标题而非合法的新章号
# ---------------------------------------------------------------------------
def _assert_old_titles_absent(text: str) -> None:
    for title in _OLD_CHAPTER_TITLES:
        assert title not in text, f"旧章标题残留：{title}"
    for title in _OLD_PART_TITLES:
        assert title not in text, f"旧篇标题残留：{title}"


def clean_structure(text: str) -> str:
    """清洗全书原文：剥离 YAML、删除封面/目录/指定篇目、重编号并同步引用。"""
    # 章号重写必须最先做：后续精确改写会写入新章号（如第17—21章），
    # 若重写器后置，会把这些新章号误判为已删章而再次删除。
    text = _rewrite_chapter_refs(text)
    text = text.replace("（构建证据链，见第十九章）", "（构建证据链）")
    for deleted in ("第二十六章", "第二十五章", "第十九章", "第十八章", "第十七章"):
        text = text.replace(deleted, "")
    lines = text.split("\n")

    # 1. 剥离 YAML frontmatter（首个 --- 到第二个 ---）
    if lines and lines[0].strip() == "---":
        close = next(
            (i for i in range(1, len(lines)) if lines[i].strip() == "---"), None
        )
        assert close is not None, "YAML frontmatter 缺少结束分隔符"
        lines = lines[close + 1 :]
    while lines and not lines[0].strip():
        lines.pop(0)

    # 2. 三个封面 div
    _drop_cover_divs(lines)

    # 3. 全部独立成行的 \clearpage
    lines = [line for line in lines if line.strip() != "\\clearpage"]

    # 4. 手工静态目录（## 目录 → ## 前言，不含前言）
    _drop_range(lines, _H2_TOC, _H2_PREFACE)

    # 9a. 附录 C.7 整节（到下一个 ### 标题）
    c7 = _hits(lines, _H3_C7)[0]
    c8 = next(
        (
            i
            for i in range(c7 + 1, len(lines))
            if re.match(r"^#{1,3}\s", lines[i])
        ),
        len(lines),
    )
    _drop_lines(lines, range(c7, c8))

    # 9a. 附录 C.5 整节（编译、生成与运行；到下一个 ### C.6 前）
    _drop_range(lines, _H3_C5, _H3_C6)

    # 9b. 全书收束小结里的总结段位于第六篇整块内，删块前先做精确改写
    body = _sub("\n".join(lines), "第四篇展示AST、N-IR、后端生成、原生C与Fortran、运行时、I/O和性能。", "")
    body = _sub(body, "第六篇建立结果判断、语言扩展和智能体工程能力。", "")
    lines = body.split("\n")

    # 5/6. 删除第四篇与第六篇整块（保留后一个 H1 标题）
    _drop_range(lines, _H1_PART4, _H1_PART5)
    _drop_range(lines, _H1_PART6, _H1_APPENDIX)

    # 前置内容的精确改写（必须在全局重编号之前做）
    body = "\n".join(lines)
    # 前言
    body = _sub(body, "第四篇说明编译、后端和运行时。", "")
    body = _sub(body, "第六篇形成结果判断、语言扩展和智能体工程能力。", "")
    # 内容提要
    body = _sub(body, "编译部分介绍AST、N-IR、原生后端、运行时、输入输出和性能设计。", "")
    body = _sub(body, "全书最后介绍误差与收敛、守恒与能量、资源扩展以及AI原生工程。", "")
    # Abstract
    body = _sub(
        body,
        "The compilation chapters explain abstract syntax trees, the NML intermediate "
        "representation, native C and Fortran backends, runtime services, input/output, "
        "and performance. ",
        "",
    )
    body = _sub(
        body,
        "The closing chapters develop result assessment, language extension, and "
        "AI-native engineering skills. ",
        "",
    )
    # 本书导读：三条学习成果与两条阅读路径
    body = _sub(
        body,
        "6. 理解抽象语法树（abstract syntax tree, AST）、NML中间表示"
        "（NML intermediate representation, N-IR）和原生后端（native backend）；\n",
        "",
    )
    body = _sub(body, "8. 使用误差、收敛、守恒与能量关系判断数值结果；\n", "")
    body = _sub(body, "9. 扩展NML资源，并组织智能体参与建模、生成、运行和结果解释。\n", "")
    body = _sub(
        body,
        "7. 建立热传导、固体力学、流动、输运、电磁场和热—力耦合模型；",
        "6. 建立热传导、固体力学、流动、输运、电磁场和热—力耦合模型；",
    )
    body = _sub(body, "按第一篇至第六篇顺序阅读。", "按第一篇至第四篇顺序阅读。")
    body = _sub(body, _rewrite_chapter_refs("，随后阅读第25章。"), "。")
    body = _sub(body, _rewrite_chapter_refs("，再阅读第17—19章和第26章。"), "。")
    # 全书结构表：删两行，第五篇行显式改写
    body = _sub(
        body,
        _rewrite_chapter_refs(
            "| 第四篇 | 编译：理解NML如何生成原生程序 | Compilation: From NML to Native "
            "Programs | 第17—19章 | AST、N-IR、后端、运行时与性能 |\n"
        ),
        "",
    )
    body = _sub(
        body,
        _rewrite_chapter_refs(
            "| 第六篇 | 精通：结果判断、扩展与AI原生工程 | Mastery: Result Assessment, "
            "Extension, and AI-Native Engineering | 第25—26章 | 结果判断、语言扩展与智能体工程 |\n"
        ),
        "",
    )
    body = _sub(
        body,
        _rewrite_chapter_refs(
            "| 第五篇 | 应用：从典型方程到多物理场 | Applications: From Canonical PDEs "
            "to Multiphysics | 第20—24章 | 热、固、流、电磁与热—力耦合 |"
        ),
        "| 第四篇 | 应用：从典型方程到多物理场 | Applications: From Canonical PDEs "
        "to Multiphysics | 第17—21章 | 热、固、流、电磁与热—力耦合 |",
    )
    # 全书学习循环
    body = _sub(body, "  → 原生程序与运行流程\n", "")
    body = _sub(body, "  → 数值结果与工程扩展\n", "")

    # 7. 连续重编号
    body = _renumber(body)

    # 8. 附录 C 现存小节连续重编（C.6→C.5、C.8→C.6 …）
    lines = body.split("\n")
    _renumber_appendix_c(lines)
    body = "\n".join(lines)

    # 9b. 附录练习行的全角空格 U+3000 → 普通半角空格
    body = body.replace("\u3000", " ")

    # 收尾：归一空行游程
    lines = body.split("\n")
    _normalize_blanks(lines)
    result = "\n".join(lines)
    _assert_old_titles_absent(result)
    return result
