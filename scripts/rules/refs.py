"""书稿交叉引用语义化规则。

把结构清洗 + fem-weak 裁剪后的整本书 Markdown 文本中的手写公式编号、
纯文本公式/表格/章节引用改写成 Quarto 语义引用，并在 ``out_dir`` 下产出：

- ``refs-map.csv``：旧编号 → 新标签映射；
- ``link-debt.md``：无法自动解析的编号/引用；
- ``references.bib``：书末 12 条参考阅读对应的 BibTeX 条目。

本模块只处理传入的字符串，不读写源文档；代码围栏、显示公式配对和中文数字
章节标题保持不动。
"""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Set, Tuple

FENCE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})")
HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*$")
MATH_DELIM = re.compile(r"^\s*\$\$(?:\s+\{[^}]*\})?\s*$")
ATTR_TAIL = re.compile(r"\{([^}]*)\}\s*$")

EQ_NUMBER_LINE = re.compile(
    r"^\s*\\qquad\\qquad\\text\{（(\d+-\d+[A-Za-z]*)）\}\s*$"
)
EQ_REF = re.compile(r"式\s*[（(]\s*(\d+-\d+[A-Za-z]*)\s*[）)]")
TBL_REF = re.compile(r"表\s*(\d+-\d+[A-Za-z]*)")
CHAPTER_RANGE = re.compile(r"第\s*(\d+)\s*[—–-]\s*(\d+)\s*章")
CHAPTER_SINGLE = re.compile(r"第\s*(\d+)\s*章")
TABLE_DELIMITER = re.compile(
    r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$"
)

# 结构清洗阶段已完成的连续重编号：原第 20—24 章 → 第 17—21 章。
# 只在输入文本中检测到该重编号事实时用于还原 refs-map.csv 的 old 列；
# 新标签本身始终使用输入文本中的编号。
CHAPTER_SHIFT: Dict[int, int] = {17: 20, 18: 21, 19: 22, 20: 23, 21: 24}
SHIFT_HINTS: Dict[int, Tuple[str, ...]] = {
    20: ("标量椭圆方程", "scalar elliptic"),
    21: ("线弹性", "linear elasticity"),
    22: ("不可压缩流动", "incompressible flow"),
    23: ("电磁场", "electromagnetic field"),
    24: ("热—力耦合", "热-力耦合", "thermomechanical"),
}

BIB_KEYS: Tuple[str, ...] = (
    "nml-terminology-v1",
    "nml-ebnf-v0.5",
    "evans2010pde",
    "brenner2008fem",
    "ciarlet1978fem",
    "ern2004fem",
    "boffi2013mixed",
    "hughes1987fem",
    "nedelec1980mixed",
    "saad2003iterative",
    "hairer1996ode",
    "ieee754-2019",
)

# 书末参考阅读段落缺失或被裁剪时的固定回退条目，保证 bibliography 恒为 12 条。
BIB_FALLBACK: Tuple[str, ...] = (
    "@misc{nml-terminology-v1,\n"
    "  title = {NML教学版中英术语与语言词汇规范},\n"
    "  note = {v1.0}\n"
    "}",
    "@misc{nml-ebnf-v0.5,\n"
    "  title = {NML EBNF v0.5.0 Teaching Draft},\n"
    "  note = {Teaching Draft}\n"
    "}",
    "@book{evans2010pde,\n"
    "  author = {Evans, L. C.},\n"
    "  title = {Partial Differential Equations},\n"
    "  edition = {2nd},\n"
    "  publisher = {American Mathematical Society},\n"
    "  year = {2010}\n"
    "}",
    "@book{brenner2008fem,\n"
    "  author = {Brenner, S. C. and Scott, L. R.},\n"
    "  title = {The Mathematical Theory of Finite Element Methods},\n"
    "  edition = {3rd},\n"
    "  publisher = {Springer},\n"
    "  year = {2008}\n"
    "}",
    "@book{ciarlet1978fem,\n"
    "  author = {Ciarlet, P. G.},\n"
    "  title = {The Finite Element Method for Elliptic Problems},\n"
    "  publisher = {North-Holland},\n"
    "  year = {1978}\n"
    "}",
    "@book{ern2004fem,\n"
    "  author = {Ern, A. and Guermond, J.-L.},\n"
    "  title = {Theory and Practice of Finite Elements},\n"
    "  publisher = {Springer},\n"
    "  year = {2004}\n"
    "}",
    "@book{boffi2013mixed,\n"
    "  author = {Boffi, D. and Brezzi, F. and Fortin, M.},\n"
    "  title = {Mixed Finite Element Methods and Applications},\n"
    "  publisher = {Springer},\n"
    "  year = {2013}\n"
    "}",
    "@book{hughes1987fem,\n"
    "  author = {Hughes, T. J. R.},\n"
    "  title = {The Finite Element Method: Linear Static and Dynamic Finite Element Analysis},\n"
    "  publisher = {Prentice-Hall},\n"
    "  year = {1987}\n"
    "}",
    "@article{nedelec1980mixed,\n"
    "  author = {Nédélec, J.-C.},\n"
    "  title = {Mixed Finite Elements in $\\mathbb{R}^3$},\n"
    "  journal = {Numerische Mathematik},\n"
    "  volume = {35},\n"
    "  pages = {315--341},\n"
    "  year = {1980}\n"
    "}",
    "@book{saad2003iterative,\n"
    "  author = {Saad, Y.},\n"
    "  title = {Iterative Methods for Sparse Linear Systems},\n"
    "  edition = {2nd},\n"
    "  publisher = {SIAM},\n"
    "  year = {2003}\n"
    "}",
    "@book{hairer1996ode,\n"
    "  author = {Hairer, E. and Wanner, G.},\n"
    "  title = {Solving Ordinary Differential Equations II},\n"
    "  edition = {2nd},\n"
    "  publisher = {Springer},\n"
    "  year = {1996}\n"
    "}",
    "@techreport{ieee754-2019,\n"
    "  author = {{IEEE}},\n"
    "  title = {IEEE Standard for Floating-Point Arithmetic},\n"
    "  number = {IEEE 754-2019},\n"
    "  institution = {{IEEE}},\n"
    "  year = {2019}\n"
    "}",
)

_CN_DIGITS = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}


# ---------------------------------------------------------------------------
# 行级扫描
# ---------------------------------------------------------------------------
def _scan_fences(lines: Sequence[str]) -> List[bool]:
    flags = [False] * len(lines)
    fence = None
    for i, line in enumerate(lines):
        marker = FENCE.match(line)
        if fence:
            flags[i] = True
            if (
                marker
                and marker.group(1)[0] == fence[0]
                and len(marker.group(1)) >= len(fence)
                and not line[marker.end():].strip()
            ):
                fence = None
            continue
        if marker:
            fence = marker.group(1)
            flags[i] = True
    return flags


def _scan_math(
    lines: Sequence[str], fence_flags: Sequence[bool]
) -> Tuple[List[Tuple[int, int]], List[int], List[bool]]:
    delimiters = [
        i
        for i, line in enumerate(lines)
        if not fence_flags[i] and MATH_DELIM.match(line)
    ]
    pairs: List[Tuple[int, int]] = []
    for k in range(0, len(delimiters) - 1, 2):
        pairs.append((delimiters[k], delimiters[k + 1]))
    unmatched = [delimiters[-1]] if len(delimiters) % 2 else []

    flags = [False] * len(lines)
    for start, end in pairs:
        for i in range(start, end + 1):
            flags[i] = True
    for i in unmatched:
        flags[i] = True
    return pairs, unmatched, flags


def _chinese_number(text: str) -> int | None:
    if text in ("十", "拾"):
        return 10
    if "十" in text:
        left, right = text.split("十", 1)
        tens = _CN_DIGITS.get(left, 1) if left else 1
        ones = _CN_DIGITS.get(right, 0) if right else 0
        return tens * 10 + ones
    if len(text) == 1 and text in _CN_DIGITS:
        return _CN_DIGITS[text]
    return None


def _chapter_number(heading_text: str, level: int) -> int | None:
    if level > 2:
        return None
    match = re.search(r"第\s*(\d+)\s*章", heading_text)
    if match:
        return int(match.group(1))
    match = re.search(r"第([零〇一二三四五六七八九十百]+)章", heading_text)
    if match:
        return _chinese_number(match.group(1))
    match = re.match(r"\s*(\d+)[.、\s]", heading_text)
    if match:
        return int(match.group(1))
    return None


def _scan_headings(
    lines: Sequence[str], fence_flags: Sequence[bool]
) -> List[Tuple[int, int, str]]:
    result: List[Tuple[int, int, str]] = []
    for i, line in enumerate(lines):
        if fence_flags[i]:
            continue
        match = HEADING.match(line)
        if match:
            result.append((i, len(match.group(1)), match.group(2)))
    return result


def _detect_shift(headings: Sequence[Tuple[int, int, str]]) -> Dict[int, int]:
    """从章标题推断输入是否已经过 20—24 → 17—21 的重编号。"""
    found = False
    for _line, level, title in headings:
        number = _chapter_number(title, level)
        if number is None:
            continue
        for old, hints in SHIFT_HINTS.items():
            if number != old and any(hint.lower() in title.lower() for hint in hints):
                found = True
    return dict(CHAPTER_SHIFT) if found else {}


def _split_number(number: str) -> Tuple[int, str, str]:
    match = re.fullmatch(r"(\d+)-(\d+)([A-Za-z]*)", number)
    if not match:
        raise ValueError(f"非法编号：{number!r}")
    return int(match.group(1)), match.group(2), match.group(3)


def _old_number(number: str, shift: Dict[int, int]) -> str:
    chapter, seq, suffix = _split_number(number)
    old_chapter = chapter + 3 if chapter in shift else chapter
    return f"{old_chapter}-{seq}{suffix}"


def _old_chapter(chapter: int, shift: Dict[int, int]) -> int:
    return chapter + 3 if chapter in shift else chapter


def _merge_label(line: str, labels: Iterable[str]) -> str:
    tail = ATTR_TAIL.search(line)
    prefix = line[: tail.start()].rstrip() if tail else line.rstrip()
    tokens: List[str] = tail.group(1).split() if tail else []
    for label in labels:
        token = "#" + label
        if token not in tokens:
            tokens.append(token)
    return f"{prefix} {{{' '.join(tokens)}}}"


# ---------------------------------------------------------------------------
# 映射与债务收集
# ---------------------------------------------------------------------------
class Tracker:
    def __init__(self, lines: Sequence[str]) -> None:
        self.lines = lines
        self.rows: List[Dict[str, str]] = []
        self._row_index: Dict[Tuple[str, str, str], int] = {}
        self.debts: List[Tuple[int, str, str]] = []

    def add(self, old: str, new: str, kind: str, status: str = "ok") -> None:
        key = (old, new, kind)
        if key in self._row_index:
            row = self.rows[self._row_index[key]]
            if status == "ok":
                row["status"] = "ok"
            return
        self._row_index[key] = len(self.rows)
        self.rows.append(
            {"old": old, "new": new, "kind": kind, "status": status}
        )

    def debt(self, line_no: int, token: str, reason: str) -> None:
        self.debts.append((line_no, token, reason))

    def write_map(self, path: Path) -> None:
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle, fieldnames=("old", "new", "kind", "status")
            )
            writer.writeheader()
            writer.writerows(self.rows)

    def write_debts(self, path: Path) -> None:
        if not self.debts:
            content = "# link-debt：未解析项\n\n无未解析项。\n"
        else:
            lines = [
                "# link-debt：未解析项",
                "",
                f"共 {len(self.debts)} 项；行号按传入文本计，供人工抽检。",
                "",
            ]
            for line_no, token, reason in sorted(self.debts):
                snippet = self.lines[line_no].strip() if line_no < len(self.lines) else ""
                if len(snippet) > 140:
                    snippet = snippet[:137] + "..."
                lines.append(
                    f"- L{line_no + 1} `{token}` — {reason}；原文：{snippet}"
                )
            content = "\n".join(lines) + "\n"
        path.write_text(content, encoding="utf-8")


# ---------------------------------------------------------------------------
# 公式编号与公式引用
# ---------------------------------------------------------------------------
def _convert_equation_numbers(
    lines: Sequence[str],
    fence_flags: Sequence[bool],
    math_flags: Sequence[bool],
    pairs: Sequence[Tuple[int, int]],
    shift: Dict[int, int],
    tracker: Tracker,
) -> Tuple[Set[int], Dict[int, str]]:
    deletions: Set[int] = set()
    labels_by_end: Dict[int, List[str]] = {}
    paired_interiors: Set[int] = set()

    for start, end in pairs:
        for i in range(start + 1, end):
            paired_interiors.add(i)
            match = EQ_NUMBER_LINE.match(lines[i])
            if not match:
                continue
            number = match.group(1)
            label = f"eq-{number}"
            tracker.add(_old_number(number, shift), label, "eq")
            labels_by_end.setdefault(end, []).append(label)
            deletions.add(i)

    for i, line in enumerate(lines):
        match = EQ_NUMBER_LINE.match(line)
        if not match or fence_flags[i] or i in paired_interiors:
            continue
        number = match.group(1)
        tracker.debt(
            i,
            number,
            "找不到配对的收尾 $$，保留原手写编号",
        )
        tracker.add(_old_number(number, shift), f"eq-{number}", "eq", "debt")

    modifications = {
        end: _merge_label(lines[end], labels) for end, labels in labels_by_end.items()
    }
    return deletions, modifications


def _convert_equation_refs(
    lines: Sequence[str],
    current: Dict[int, str],
    skip_flags: Sequence[bool],
    eq_labels: Set[str],
    shift: Dict[int, int],
    tracker: Tracker,
) -> None:
    for i, line in enumerate(lines):
        if skip_flags[i] or not EQ_REF.search(line):
            continue
        source = current.get(i, line)

        def replace(match: re.Match[str]) -> str:
            number = match.group(1)
            label = f"eq-{number}"
            if label in eq_labels:
                tracker.add(_old_number(number, shift), label, "eq")
                # [@label] 方括号语法以定界括号隔离后随中文；裸 @label 会
                # 把紧随的中文并入引用键，导致 crossref 无法解析。
                return "[@" + label + "]"
            tracker.debt(
                i,
                number,
                f"正文引用 `{match.group(0)}` 没有对应的公式标签",
            )
            tracker.add(_old_number(number, shift), label, "eq", "debt")
            return match.group(0)

        current[i] = EQ_REF.sub(replace, source)


# ---------------------------------------------------------------------------
# 表格引用
# ---------------------------------------------------------------------------
def _scan_tables(
    lines: Sequence[str], fence_flags: Sequence[bool], math_flags: Sequence[bool]
) -> List[Tuple[int, int]]:
    groups: List[Tuple[int, int]] = []
    i = 0
    while i < len(lines):
        if (
            fence_flags[i]
            or math_flags[i]
            or not lines[i].lstrip().startswith("|")
        ):
            i += 1
            continue
        j = i
        while (
            j < len(lines)
            and not fence_flags[j]
            and not math_flags[j]
            and lines[j].lstrip().startswith("|")
        ):
            j += 1
        if j - i >= 2 and TABLE_DELIMITER.match(lines[i + 1]):
            groups.append((i, j))
        i = j
    return groups


def _caption_title(
    start: int,
    headings: Sequence[Tuple[int, int, str]],
    chapter_line: int | None,
) -> str:
    for line_no, level, title in reversed(headings):
        if line_no >= start or line_no < (chapter_line or 0) or level < 3:
            continue
        cleaned = re.sub(r"^\d+(?:\.\d+)*\s*", "", title).strip()
        if cleaned:
            return cleaned
    return ""


def _convert_table_refs(
    lines: Sequence[str],
    current: Dict[int, str],
    skip_flags: Sequence[bool],
    headings: Sequence[Tuple[int, int, str]],
    chapter_headings: Sequence[Tuple[int, int, str]],
    shift: Dict[int, int],
    tracker: Tracker,
) -> Dict[int, str]:
    fence_flags = _scan_fences(lines)
    _pairs, _unmatched, math_flags = _scan_math(lines, fence_flags)
    groups = _scan_tables(lines, fence_flags, math_flags)

    by_chapter: Dict[int, List[Tuple[int, int]]] = {}
    chapter_for_group: Dict[Tuple[int, int], Tuple[int, int | None]] = {}
    section_for_group: Dict[Tuple[int, int], int | None] = {}
    for start, end in groups:
        previous = [h for h in chapter_headings if h[0] < start]
        if not previous:
            continue
        chapter_line, _level, text = previous[-1]
        number = _chapter_number(text, _level)
        if number is None:
            continue
        by_chapter.setdefault(number, []).append((start, end))
        chapter_for_group[(start, end)] = (number, chapter_line)

        section = None
        for line_no, level, heading_text in reversed(headings):
            if line_no >= start or line_no < chapter_line or level < 3:
                continue
            match = re.match(r"^\s*(\d+)\.(\d+)\b", heading_text)
            if match and int(match.group(1)) == number:
                section = int(match.group(2))
                break
        section_for_group[(start, end)] = section

    captions: Dict[int, str] = {}
    labelled: Dict[str, Tuple[int, int]] = {}
    used_groups: Dict[Tuple[int, int], str] = {}

    def find_or_label(number: int, seq: str) -> str | None:
        label = f"tbl-{number}-{seq}"
        if label in labelled:
            return label
        candidates = by_chapter.get(number, [])
        try:
            ordinal = int(seq)
        except ValueError:
            return None
        if ordinal <= 0 or not candidates:
            return None
        # 优先按小节号对应（表5-4 → §5.4），找不到再退回章内第 N 张表。
        section_hits = [
            item for item in candidates if section_for_group.get(item) == ordinal
        ]
        usable = [
            item for item in (section_hits or candidates) if item not in used_groups
        ]
        if not usable:
            return None
        if section_hits:
            group = usable[0]
        else:
            if ordinal > len(usable):
                return None
            group = usable[ordinal - 1]
        if group in used_groups:
            return None
        start, end = group

        # 已存在的标题行若带标签，直接复用，不重复插入。
        around = [lines[start]] + (
            [lines[end]] if end < len(lines) else []
        )
        if any(ATTR_TAIL.search(line) and label in line for line in around):
            labelled[label] = group
            used_groups[group] = label
            return label

        chapter_line = chapter_for_group[group][1]
        title = _caption_title(start, headings, chapter_line)
        caption = title or f"表{number}-{seq}"
        captions[end - 1] = f": {caption} {{#{label}}}"
        labelled[label] = group
        used_groups[group] = label
        tracker.add(_old_number(f"{number}-{seq}", shift), label, "tbl")
        return label

    for i, line in enumerate(lines):
        if skip_flags[i] or not TBL_REF.search(line):
            continue
        source = current.get(i, line)

        def replace(match: re.Match[str]) -> str:
            number, seq, suffix = _split_number(full_number := match.group(1))
            if suffix:
                label = find_or_label(number, seq + suffix)
            else:
                label = find_or_label(number, seq)
            if label:
                # [@label] 方括号语法以定界括号隔离后随中文；裸 @label 会
                # 把紧随的中文并入引用键，导致 crossref 无法解析。
                return "[@" + label + "]"
            old = _old_number(full_number, shift)
            tracker.debt(
                i,
                full_number,
                f"正文引用 `{match.group(0)}` 找不到可标记的 GFM 表格",
            )
            tracker.add(old, f"tbl-{full_number}", "tbl", "debt")
            return match.group(0)

        current[i] = TBL_REF.sub(replace, source)
    return captions


# ---------------------------------------------------------------------------
# 章节引用
# ---------------------------------------------------------------------------
def _convert_chapter_refs(
    lines: Sequence[str],
    current: Dict[int, str],
    skip_flags: Sequence[bool],
    chapter_numbers: Set[int],
    shift: Dict[int, int],
    tracker: Tracker,
) -> None:
    def check(line_no: int, number: int, token: str) -> bool:
        if number in chapter_numbers:
            tracker.add(str(_old_chapter(number, shift)), f"sec-ch{number}", "sec")
            return True
        tracker.debt(
            line_no,
            token,
            "找不到对应章标题，不能安全生成章节锚点",
        )
        tracker.add(
            str(_old_chapter(number, shift)), f"sec-ch{number}", "sec", "debt"
        )
        return False

    for i, line in enumerate(lines):
        if skip_flags[i] or not (
            CHAPTER_RANGE.search(line) or CHAPTER_SINGLE.search(line)
        ):
            continue
        source = current.get(i, line)

        def replace_range(match: re.Match[str]) -> str:
            left, right = int(match.group(1)), int(match.group(2))
            if check(i, left, match.group(0)) and check(i, right, match.group(0)):
                return f"[@sec-ch{left}]–[@sec-ch{right}]"
            return match.group(0)

        def replace_single(match: re.Match[str]) -> str:
            number = int(match.group(1))
            if check(i, number, match.group(0)):
                return f"[@sec-ch{number}]"
            return match.group(0)

        intermediate = CHAPTER_RANGE.sub(replace_range, source)
        current[i] = CHAPTER_SINGLE.sub(replace_single, intermediate)


# ---------------------------------------------------------------------------
# 参考文献
# ---------------------------------------------------------------------------
def _reference_entries(text: str) -> List[Tuple[int, str]]:
    lines = text.split("\n")
    start = None
    for i, line in enumerate(lines):
        match = HEADING.match(line)
        if match and "参考文献" in match.group(2) and "References" in match.group(2):
            start = i + 1
            break
    if start is None:
        return []

    entries: List[Tuple[int, str]] = []
    for line in lines[start:]:
        match = HEADING.match(line)
        if match and entries:
            break
        match = re.match(r"^\s*(\d+)\.\s+(.*\S)\s*$", line)
        if match:
            entries.append((int(match.group(1)), match.group(2)))
    return entries[:12]


def _format_bib_fields(fields: Sequence[Tuple[str, str]]) -> str:
    return ",\n".join(f"  {name} = {{{value}}}" for name, value in fields)


def _format_bib_entry(number: int, raw: str) -> str:
    key = BIB_KEYS[number - 1] if 1 <= number <= len(BIB_KEYS) else f"ref-{number}"
    compact = " ".join(raw.split())
    italics = re.findall(r"\*([^*]+)\*", compact)
    quoted = re.findall(r"[“\"]([^”\"]+)[”\"]", compact)

    if quoted:
        title = quoted[0].strip().rstrip(".")
        journal = italics[0].strip().rstrip(".") if italics else ""
        author = compact.split("“", 1)[0].split('"', 1)[0].strip()
        rest = compact
    elif italics:
        title = italics[0].strip().rstrip(".")
        journal = ""
        author = compact.split("*", 1)[0].strip()
        rest = compact.replace(f"*{italics[0]}*", " ")
    else:
        title = compact.rstrip(".")
        journal = ""
        author = ""
        rest = compact

    if number in (1, 2):
        fields: List[Tuple[str, str]] = [("title", title)]
        version = re.search(r"\bv\d+(?:\.\d+)*\b", rest)
        if number == 1 and version:
            fields.append(("note", version.group(0)))
        if number == 2:
            fields.append(("note", "Teaching Draft"))
    elif number == 9:
        volume = re.search(r"\b(\d{1,3}),\s*(?:19|20)\d{2}\b", compact)
        pages = re.search(r"(\d{3,4})[–-](\d{3,4})", compact)
        year = re.search(r"\b((?:19|20)\d{2})\b", rest)
        fields = [
            ("author", author or "Nédélec, J.-C."),
            ("title", title or "Mixed Finite Elements in $\\mathbb{R}^3$"),
            ("journal", journal or "Numerische Mathematik"),
            ("volume", volume.group(1) if volume else "35"),
            ("pages", f"{pages.group(1)}--{pages.group(2)}" if pages else "315--341"),
            ("year", year.group(1) if year else "1980"),
        ]
    elif number == 12:
        year = re.search(r"\b((?:19|20)\d{2})\b", rest)
        fields = [
            ("author", "{IEEE}" if author.strip(".") == "IEEE" else (author or "{IEEE}")),
            ("title", title or "IEEE Standard for Floating-Point Arithmetic"),
            ("number", "IEEE 754-2019"),
            ("institution", "{IEEE}"),
            ("year", year.group(1) if year else "2019"),
        ]
    else:
        edition_match = re.search(r"\b(\d+(?:st|nd|rd|th))\s+ed\.", rest)
        edition = edition_match.group(1) if edition_match else ""
        rest = rest.replace(edition_match.group(0), " ") if edition_match else rest
        years = re.findall(r"\b((?:19|20)\d{2})\b", rest)
        year = years[-1] if years else ""
        if year:
            position = rest.rfind(year)
            rest = rest[:position] + rest[position + len(year):]
        publisher = re.sub(r"\s+", " ", rest).strip(" .,")
        if publisher.startswith("."):
            publisher = publisher[1:].strip()
        fields = [
            ("author", author),
            ("title", title),
        ]
        if edition:
            fields.append(("edition", edition))
        if publisher:
            fields.append(("publisher", publisher))
        if year:
            fields.append(("year", year))

    entry_type = "article" if number == 9 else "techreport" if number == 12 else "misc" if number in (1, 2) else "book"
    return f"@{entry_type}{{{key},\n{_format_bib_fields(fields)}\n}}"


def _build_bib(text: str) -> str:
    entries = _reference_entries(text)
    rendered = [_format_bib_entry(number, raw) for number, raw in entries]
    if len(rendered) < len(BIB_FALLBACK):
        rendered.extend(BIB_FALLBACK[len(rendered):])
    header = (
        "% 由 refs.convert_refs 从书末“参考文献与延伸阅读”列表抽取；\n"
        "% 原列表继续保留在书稿中作为参考阅读，正文未插入硬编码引文键。\n"
    )
    return header + "\n\n".join(rendered[:12]) + "\n"


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------
def convert_refs(text: str, out_dir) -> str:
    """返回语义引用改写后的全书文本，并写出三份审计/文献文件。"""
    lines = text.split("\n")
    tracker = Tracker(lines)

    fence_flags = _scan_fences(lines)
    pairs, _unmatched, math_flags = _scan_math(lines, fence_flags)
    headings = _scan_headings(lines, fence_flags)
    heading_lines = {line_no for line_no, _level, _title in headings}
    chapter_headings = [
        (line_no, level, title)
        for line_no, level, title in headings
        if _chapter_number(title, level) is not None
    ]
    chapter_numbers = {
        _chapter_number(title, level)
        for _line_no, level, title in chapter_headings
    }
    shift = _detect_shift(chapter_headings)

    skip_flags = [
        fence_flags[i] or math_flags[i] or i in heading_lines
        for i in range(len(lines))
    ]

    deletions, modifications = _convert_equation_numbers(
        lines, fence_flags, math_flags, pairs, shift, tracker
    )
    current: Dict[int, str] = dict(modifications)

    eq_labels: Set[str] = set(re.findall(r"#(eq-[^\s}]+)", text))
    for labels in modifications.values():
        eq_labels.update(re.findall(r"#(eq-[^\s}]+)", labels))

    _convert_equation_refs(
        lines, current, skip_flags, eq_labels, shift, tracker
    )
    captions = _convert_table_refs(
        lines,
        current,
        skip_flags,
        headings,
        chapter_headings,
        shift,
        tracker,
    )
    _convert_chapter_refs(
        lines, current, skip_flags, chapter_numbers, shift, tracker
    )

    output_lines: List[str] = []
    for i, line in enumerate(lines):
        if i in deletions:
            continue
        output_lines.append(current.get(i, line))
        if i in captions:
            output_lines.append(captions[i])
    result = "\n".join(output_lines)

    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    tracker.write_map(target / "refs-map.csv")
    tracker.write_debts(target / "link-debt.md")
    (target / "references.bib").write_text(_build_bib(text), encoding="utf-8")
    return result
