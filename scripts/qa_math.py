#!/usr/bin/env python3
"""Quarto Book 源稿静态验收（源自 .workbuddy/qa_math.py，适配属性标签）。

用法：python scripts/qa_math.py [source_dir]

检查：定界符/配对/空行/环境/花括号、手写公式编号残留、行内数学、围栏、
标签唯一性、语义引用目标、审计文件、已删篇目残留、章节结构与 _quarto.yml
清单一致性。只做静态判定，不做渲染（渲染由 CI 负责）。
"""
from __future__ import annotations

import collections
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "source"

MATH_DELIM = re.compile(r"^\s*\$\$(?:\s+\{[^}]*\})?\s*$")
FENCE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})")
LABEL = re.compile(r"\{#([^\s}]+)")
REF = re.compile(r"@((?:eq|tbl)-\d+-\d+[A-Za-z]*|sec-ch\d+)")
NUMBER_LINE = re.compile(r"\\qquad\\qquad\\text\{（")
HEADING_LINE = re.compile(r"^(#{1,6})[ \t]+(.*)$")
MANUAL_HEADING_NUMBER = re.compile(
    r"^(?:第[零〇一二三四五六七八九十百]+章|附录[A-F]\b|\d+(?:\.\d+)+|[A-F]\.\d+(?:\.\d+)?)[ \t]+"
)
CN_NUM = re.compile(r"^# 第([零〇一二三四五六七八九十百]+)章")
FORBIDDEN = (
    "第四篇 编译", "第六篇 精通", "fem-weak", "离散化专用规范",
    "profile_extension", "E-ELEMENT-", "E-QUADRATURE-", "变体裁决",
    "第25章", "第26章", "专用规范扩展点", "扩展资源", "FVM profile",
)

errors: list[str] = []


def fail(file: str, message: str) -> None:
    errors.append(f"{file}: {message}")


def scan_flags(lines: list[str]) -> tuple[list[bool], list[bool], int]:
    """返回 (围栏内标志, 数学区标志, 未闭合围栏数)。"""
    fences = [False] * len(lines)
    fence: str | None = None
    unclosed = 0
    for i, line in enumerate(lines):
        marker = FENCE.match(line)
        if fence:
            fences[i] = True
            if (
                marker
                and marker[1][0] == fence[0]
                and len(marker[1]) >= len(fence)
                and not line[marker.end():].strip()
            ):
                fence = None
            continue
        if marker:
            fence = marker[1]
            fences[i] = True
    if fence:
        unclosed = 1

    math = [False] * len(lines)
    start: int | None = None
    for i, line in enumerate(lines):
        if fences[i] or not MATH_DELIM.match(line):
            continue
        math[i] = True
        if start is None:
            start = i
        else:
            for j in range(start, i + 1):
                math[j] = True
            start = None
    if start is not None:
        unclosed += 1  # 未闭合的 $$ 行本身已计入 math
    return fences, math, unclosed


def check_file(path: Path, labels: dict[str, str], refs: dict[str, list[str]]) -> None:
    rel = str(path.relative_to(ROOT))
    raw = path.read_bytes()
    if b"\r\n" in raw:
        fail(rel, f"含 CRLF {raw.count(bytes([13, 10]))} 处")
    lines = raw.decode("utf-8").split("\n")
    fences, math, unclosed = scan_flags(lines)
    if unclosed:
        fail(rel, f"未闭合围栏/数学块 {unclosed} 处")

    delimiters = [i for i, line in enumerate(lines) if not fences[i] and MATH_DELIM.match(line)]
    if len(delimiters) % 2:
        fail(rel, f"$$ 定界符数为奇数：{len(delimiters)}")
    for k, i in enumerate(delimiters):
        if k % 2 == 0:
            if i > 0 and lines[i - 1].strip():
                fail(rel, f"L{i + 1} 显示公式开定界符前缺空行")
        elif i + 1 < len(lines) and lines[i + 1].strip():
            fail(rel, f"L{i + 1} 显示公式闭定界符后缺空行")

    for idx in range(0, len(delimiters) - 1, 2):
        a, b = delimiters[idx], delimiters[idx + 1]
        body = "\n".join(lines[a + 1:b])
        for j in range(a + 1, b):
            if "$" in lines[j] or "`" in lines[j]:
                fail(rel, f"L{j + 1} 显示公式内含 $ 或反引号")
        if sorted(re.findall(r"\\begin\{([^}]*)\}", body)) != sorted(
            re.findall(r"\\end\{([^}]*)\}", body)
        ):
            fail(rel, f"L{a + 1} 公式环境 begin/end 不配平")
        stripped = body.replace("\\{", "").replace("\\}", "")
        if stripped.count("{") != stripped.count("}"):
            fail(rel, f"L{a + 1} 公式花括号不配平")
        if NUMBER_LINE.search(body):
            fail(rel, f"L{a + 1} 残留手写公式编号")

    for i, line in enumerate(lines):
        if not fences[i]:
            for label in LABEL.findall(line):
                if label in labels:
                    fail(rel, f"L{i + 1} 重复标签 {{{label}}}（另见 {labels[label]}）")
                else:
                    labels[label] = f"{rel}:L{i + 1}"
        if fences[i] or math[i]:
            continue
        heading = HEADING_LINE.match(line)
        if heading:
            title = heading.group(2).strip()
            if MANUAL_HEADING_NUMBER.match(title):
                fail(rel, f"L{i + 1} 标题残留手工编号：{title[:40]}")
            if title.startswith("本章学习目标（Learning Objectives）") and ".unnumbered" not in title:
                fail(rel, f"L{i + 1} 本章学习目标缺少 .unnumbered")
        if NUMBER_LINE.search(line) or "\\tag" in line:
            fail(rel, f"L{i + 1} 残留手写公式编号或 \\tag")
        if line.strip() in (r"\(", r"\)", r"\[", r"\]") or r"\(" in line or r"\)" in line:
            fail(rel, f"L{i + 1} 残留旧定界符 \\( \\)")
        body = re.sub(r"`[^`]*`", "", line)
        if body.count("$") % 2:
            fail(rel, f"L{i + 1} 正文 $ 数为奇数")
        for match in re.finditer(r"\$([^$]*)\$", body):
            content = match.group(1)
            if not content or content != content.strip():
                fail(rel, f"L{i + 1} 行内公式含空内容或内侧空格")
            if "\\begin" in content or "\\end" in content or "\\tag" in content:
                fail(rel, f"L{i + 1} 行内公式含环境/\\tag")
        if re.search(r"\$\)?\$", body.replace("$$", "")):
            fail(rel, f"L{i + 1} 行内公式零间隔相邻")
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            for match in re.finditer(r"\$([^$]*)\$", body):
                if "|" in match.group(1):
                    fail(rel, f"L{i + 1} 表格行内公式含未转义 |")

        for ref in REF.findall(line):
            refs.setdefault(ref, []).append(f"{rel}:L{i + 1}")

    for forbidden in FORBIDDEN:
        if forbidden in raw.decode("utf-8"):
            fail(rel, f"残留已删篇目/专用规范痕迹：{forbidden}")


def check_structure(files: list[Path], labels: dict[str, str], refs: dict[str, list[str]]) -> None:
    chapters = [p for p in files if re.search(r"chapter-\d+\.qmd$", p.name)]
    if len(chapters) != 21:
        fail("结构", f"章文件应为 21 个，实际 {len(chapters)}")
    for path in files:
        lines = path.read_text(encoding="utf-8").splitlines()
        h1_count = sum(1 for line in lines if line.startswith("# "))
        if h1_count != 1:
            fail("结构", f"{path.relative_to(ROOT)} H1 数量应为 1，实际 {h1_count}")
        chapter_match = re.search(r"chapter-(\d+)", path.name)
        if chapter_match:
            current = int(chapter_match.group(1))
            for i, line in enumerate(lines, 1):
                named = re.match(r"^#{2,4}[ \t]+(?:练习|综合实践|定理|案例)[ \t]*(\d+)", line)
                if named and int(named.group(1)) != current:
                    fail("结构", f"{path.relative_to(ROOT)}:L{i} 命名编号 {named.group(1)} != 章号 {current}")
    for number in range(1, 22):
        label = f"sec-ch{number}"
        if label not in labels:
            fail("结构", f"缺少章节锚点 {{{label}}}")
    spans = ((1, 4), (5, 11), (12, 16), (17, 21))
    for part, (low, high) in enumerate(spans, 1):
        path = ROOT / "source" / f"part-{part}" / "index.qmd"
        if not path.exists():
            fail("结构", f"缺少 {path.relative_to(ROOT)}")
            continue
        # 回归防线：章号重写曾被旧规则二次映射，把第23/24章压回第17/18章。
        guide = re.search(r"学习路径为：\s*```text\n(.*?)```", path.read_text(encoding="utf-8"), re.S)
        if not guide:
            fail("结构", f"part-{part} 缺少学习路径代码块")
            continue
        numbers = [int(value) for value in re.findall(r"第(\d+)章", guide.group(1))]
        if numbers != list(range(low, high + 1)):
            fail("结构", f"part-{part} 学习路径章号 {numbers} != {list(range(low, high + 1))}")
    if len(files) != 34:
        fail("结构", f"qmd 文件应为 34 个，实际 {len(files)}")

    for ref, places in sorted(refs.items()):
        if ref not in labels:
            fail("引用", f"@{ref} 无对应标签（{', '.join(places[:3])}）")

    debt = (ROOT / "link-debt.md").read_text(encoding="utf-8")
    if "无未解析项" not in debt:
        fail("审计", "link-debt.md 存在未解析项")
    with (ROOT / "refs-map.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    bad = [row for row in rows if row["status"] != "ok"]
    if not rows or bad:
        fail("审计", f"refs-map.csv 行数 {len(rows)}，非 ok {len(bad)}")
    for row in rows:
        if row["kind"] in ("eq", "tbl", "sec") and row["new"] not in labels:
            fail("审计", f"refs-map 映射目标缺失：{row['new']}（{row['kind']}）")

    yml = (ROOT / "_quarto.yml").read_text(encoding="utf-8")
    for part_title in re.findall(r'^\s*- part: "(.*?)"\s*$', yml, re.M):
        if re.match(r"^第[一二三四五六七八九十百]+篇[ \t]", part_title):
            fail("_quarto.yml", f"篇名残留手工编号：{part_title}")
    listed = set(re.findall(r"^\s*-\s+((?:source/[\w\-/]+|index)\.qmd)\s*$", yml, re.M))
    actual = {p.relative_to(ROOT).as_posix() for p in files}
    for missing in sorted(actual - listed):
        fail("_quarto.yml", f"未登记章节文件：{missing}")
    for ghost in sorted(listed - actual):
        fail("_quarto.yml", f"登记了不存在的文件：{ghost}")


def main() -> int:
    if not SOURCE.is_dir():
        print(f"源目录不存在：{SOURCE}", file=sys.stderr)
        return 2
    files = sorted(SOURCE.rglob("*.qmd"))
    # 首页 index.qmd 位于项目根（Quarto 要求），不在 source/ 下，单独纳入检查
    home = ROOT / "index.qmd"
    if home.is_file() and home not in files:
        files.append(home)
        files.sort()
    labels: dict[str, str] = {}
    refs: dict[str, list[str]] = {}
    for path in files:
        check_file(path, labels, refs)
    check_structure(files, labels, refs)

    print(f"检查文件：{len(files)} 个 qmd；标签 {len(labels)} 个；语义引用 {len(refs)} 类")
    if errors:
        print(f"失败 {len(errors)} 项：")
        for item in errors[:40]:
            print("  - " + item)
        if len(errors) > 40:
            print(f"  ... 另有 {len(errors) - 40} 项")
        return 1
    print("静态验收通过：数学/引用/围栏/结构/审计全部 OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
