# nml-book

[English](README.md) | 简体中文

NML 教学版全书（A15）的独立仓库，以 Quarto Book 形式组织：一份源稿同时产出网页书与印刷版 PDF。仓库只收录成品书内容；编程指南、迁移指南、规范文档与基准测试集分别维护，不在本仓。

## 目录约定

- `source/`：Quarto Book 章节源稿。四篇各占 `part-N/`，含 `index.qmd` 篇章导读与 21 个 `chapter-NN.qmd`；`appendix/` 收录附录 A—F、练习与参考文献页。
- `_quarto.yml`：书目配置，定义章节顺序、HTML/PDF 格式、文献与下载项。
- `scripts/build_book.py`：从只读的 A15 源稿一次性重建整本书（清洗 → 裁剪 → 语义引用 → 拆章 → 生成 `_quarto.yml`）。
- `scripts/rules/`：清洗、裁剪与引用转换规则，供重建脚本调用。
- `scripts/qa_math.py`：静态验收，检查数学定界符、引用目标、标签唯一性、围栏配对与章节结构。
- `refs-map.csv`、`link-debt.md`：旧编号到语义标签的映射与未能解析的引用清单。
- `references.bib`：书末参考阅读对应的 BibTeX 条目。
- `.github/workflows/book.yml`：CI 与发布门禁。

## 重建源稿

重建脚本默认从同级仓库的只读源稿读取；源稿本身不在本仓，也不被脚本修改：

```bash
python scripts/build_book.py
python scripts/build_book.py --source /path/to/A15.md --root /path/to/nml-book
```

重建是确定性的：相同源稿与规则会产出完全相同的文件。若只想验收现有源稿，不重建：

```bash
python scripts/qa_math.py source
```

## 渲染

本地渲染需要 Quarto、Pandoc 与 XeLaTeX（含 `fonts-noto-cjk` 中文字体）：

```bash
quarto render --to html
quarto render --to pdf
```

HTML 产物写入 `_book/`，已在 `.gitignore` 中忽略。CI 负责渲染验证，本地不要求安装工具链；PDF 中的 `keep-tex: true` 会保留 LaTeX 源，供排版方二次修改。

## CI 与发布

`book.yml` 在 PR 与 `main` 推送上执行静态验收与 HTML 渲染，不发布。评审期不做在线预览：Pages 部署步骤与 `deploy` 作业由仓库变量 `PAGES_ENABLED` 门控，未设为 `true` 时只校验不部署。

印刷版只在 `book-v*` 标签上产出：PDF 与 LaTeX 源上传到 GitHub Release，并进入 `print/vX.Y/` 冻结快照。`book-v*` 标签一旦发布，快照不再接受正文修改，勘误走 `errata.md` 与下一版。

## 许可证

版权所有 (c) 2026 NewtonRank (理秩科技)。

- 本仓库的文档、规范正文与示例采用[知识共享署名 4.0 国际许可协议（CC BY 4.0）](https://creativecommons.org/licenses/by/4.0/)，见 [LICENSE](LICENSE)；在署名前提下允许共享与改编（含商用）。
- `scripts/` 下的工具与脚本采用 [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0)，见 [LICENSE-CODE](LICENSE-CODE) 与 [scripts/NOTICE](scripts/NOTICE)。
- 第三方资源保留各自原许可。
