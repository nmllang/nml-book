#!/usr/bin/env python3
"""从全书文本中静默移除 fem-weak 专用规范痕迹。

流水线位置：结构清洗 → 本模块 → 语义引用转换 → 拆章。

本模块只处理文本，不读写文件，也不改动源文档。所有编辑都对"找不到目标"
保持宽容（结构清洗已删掉第四/第六篇时，相应的命中本就不存在），但在完整
源稿上每一条编辑都有唯一对应，确保改写后不残留专用规范指针、诊断码、
schema 示例与资源层变体机制描述，同时保留有限元空间、几何映射、数值积分、
参考单元、形函数、积分规则与全局装配等数学与算法主体。
"""
from __future__ import annotations

import re

_HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*$")
_FENCE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})")
_RESOURCE_HEAD = re.compile(r"^(element|quadrature)\s+\S")


def _rewrite_lines(text, needle, new_line):
    """把包含 needle 的整行改写为 new_line；找不到则原样返回。"""
    lines = text.split("\n")
    hits = [i for i, line in enumerate(lines) if needle in line]
    for i in hits:
        lines[i] = new_line
    return "\n".join(lines)


def _drop_lines(text, needle):
    """删除包含 needle 的整行。"""
    lines = text.split("\n")
    return "\n".join(line for line in lines if needle not in line)


def _replace(text, old, new):
    """精确替换一处多行文本；找不到则原样返回。"""
    return text.replace(old, new, 1)


def _heading_index(lines):
    """围栏感知的标题扫描，返回 [(行号, 级别, 标题文本)]。"""
    heads, fence = [], None
    for i, line in enumerate(lines):
        marker = _FENCE.match(line)
        if fence:
            if (marker and marker.group(1)[0] == fence[0]
                    and len(marker.group(1)) >= len(fence)
                    and not line[marker.end():].strip()):
                fence = None
            continue
        if marker:
            fence = marker.group(1)
            continue
        found = _HEADING.match(line)
        if found:
            heads.append((i, len(found.group(1)), found.group(2)))
    return heads


def _drop_section(text, keyword):
    """删除标题含 keyword 的整节（到下一个同级或更高级标题前）。"""
    lines = text.split("\n")
    heads = _heading_index(lines)
    targets = [(i, level) for i, level, title in heads if keyword in title]
    for start, level in reversed(targets):
        nxt = next((i for i, lvl, _ in heads if i > start and lvl <= level), len(lines))
        end = nxt
        while end > start and not lines[end - 1].strip():
            end -= 1
        del lines[start:end]
    return "\n".join(lines)


def _drop_resource_fences(text):
    """删除以 element/quadrature 资源声明开头的代码围栏（专用 schema 示例）。"""
    lines = text.split("\n")
    out, i = [], 0
    while i < len(lines):
        marker = _FENCE.match(lines[i])
        if not marker:
            out.append(lines[i])
            i += 1
            continue
        char = marker.group(1)[0]
        size = len(marker.group(1))
        j = i + 1
        while j < len(lines):
            closing = lines[j].strip()
            if (closing and closing[0] == char and set(closing) == {char}
                    and len(closing) >= size):
                break
            j += 1
        if j >= len(lines):
            out.extend(lines[i:])
            break
        body = [line.strip() for line in lines[i + 1:j] if line.strip()]
        if body and _RESOURCE_HEAD.match(body[0]):
            i = j + 1
            continue
        out.extend(lines[i:j + 1])
        i = j + 1
    return "\n".join(out)


def _squeeze(text):
    """收拢因整段删除而留下的多余空行。"""
    return re.sub(r"\n{3,}", "\n\n", text)


def trim_femweak(text: str) -> str:
    """删去 fem-weak 专用规范痕迹，保留数学与算法主体。"""
    # ---- 只讲专用规范的整节：删除 ----
    text = _drop_section(text, "节点自由度声明")
    text = _drop_section(text, "资源层变体")
    text = _drop_section(text, "`element`资源示例")

    # ---- element/quadrature 资源定义 schema 示例：删除围栏 ----
    text = _drop_resource_fences(text)

    # ---- 通用词与资源加载期机制的清除 ----
    text = _rewrite_lines(
        text, "它与资源层的`variant ... when ...`是",
        "`match`是运行期按值分派，对应后端`select case`。",
    )
    text = _rewrite_lines(
        text, "这一步称为**资源加载期**：变体分支",
        "名称解析（name resolution）把`q4`、`g2`和`ell`等名称连接到对应资源。"
        "这一步称为**资源加载期**：积分点个数、材料历史份数都在此阶段唯一化。",
    )
    text = _rewrite_lines(text, "并选定变体", "2. 按查找键解析`q4`与`g2`资源。")
    text = _rewrite_lines(
        text, "变体分支、积分点个数",
        "第2步值得多说一句：单元与求积规则的解析发生在**资源加载期**，"
        "而且一次定死——积分点个数、材料历史份数都在这个阶段唯一化，"
        "远早于下译与编译。校验者是资源层，不是某个后端的编译器："
        "编译失败拿不到NML源位置，而秩亏损之类的错误生成的Fortran完全合法、"
        "只是静默算错。",
    )
    text = _rewrite_lines(
        text, "不写路径与变体",
        "| 单元或积分规则找不到 | 资源名写法或查找键不匹配 | 只写逻辑名`q4` / `g2`，不写路径 |",
    )
    text = _rewrite_lines(
        text, "8. 资源相容性检查（变体选择",
        "8. 资源相容性检查（单元与积分规则匹配）；",
    )
    text = _rewrite_lines(
        text, "单元与积分规则的变体在资源加载期裁决完毕",
        "每个胞元生成 $4\\times4$ 局部刚度矩阵和长度 4 的局部载荷向量。"
        "单元与积分规则在资源加载期解析完毕，IR 构造时直接引用结果。",
    )
    text = _rewrite_lines(
        text, "资源解析（含 `element` / `quadrature` 的变体裁决）",
        "需要强调的是：资源解析发生在 IR 构造之前；IR 的具体内部布局是后端实现层的职责，"
        "不属于规范层——规范层只规定阶段划分与语义不变量。"
        "第 18 章将在这一目标无关表示上选择原生 C 或 Fortran 后端。",
    )

    # ---- 语言层 / 前三篇：删指针，留数学与核心语法 ----
    text = _rewrite_lines(
        text, "而单元是由离散化专用规范提供的资源",
        "在NML里，网格与单元是两件不同的事：网格是运行时从`mesh`逻辑域读入的数据，"
        "而单元是离散资源，模型只写它的逻辑名。",
    )
    text = _rewrite_lines(
        text, "由**离散化专用规范**提供，模型只按逻辑名引用",
        "除四类领域资源与通用程序单位`function`外，单元（`element`）与求积规则"
        "（`quadrature`）作为离散资源按逻辑名引用，不在模型里定义。",
    )
    text = _rewrite_lines(
        text, "用离散化专用规范提供的单元与求积规则完成离散选择",
        "数值PDE求解器把连续模型、函数空间、弱形式、有限元离散、代数系统、数值算法和执行流程"
        "连接为一个完整计算过程。NML用`formula`、`model`、`algorithm`、`workflow`四类领域资源"
        "与通用程序单位`function`组织这些对象，用单元与求积规则完成离散选择，"
        "用带`#`的计算场引用和端口绑定表达多场依赖。NML编译器把源程序转换为AST、N-IR、"
        "单元核和原生程序，并产出构建证据链。第2章将以Poisson方程完成第一个可学习、可运行、"
        "可检查的NML项目。",
    )
    text = _rewrite_lines(
        text, "单元和求积规则是离散化专用规范提供的资源",
        "`elem`与`quad`必须分开写，只写逻辑名，不写资源定义——单元和求积规则是离散资源，"
        "建模者只做选择。把积分规则并进单元名（形如`elem = q4g2`）是迁移期遗留写法，"
        "v0.5 要求拆开。",
    )
    text = _rewrite_lines(
        text, "并通过`element`资源与离散化专用规范连接函数空间",
        "完整PDE问题包含区域、方程、初始条件、边界条件、界面条件、函数空间和目标量。"
        "椭圆型、抛物型和双曲型分类反映不同的数学结构与传播性质，也决定了算法与贡献槽的选择。"
        "Dirichlet、Neumann和Robin条件分别进入约束、边界载荷，或同时进入两者。"
        "$H^1$、$H(\\mathrm{div})$、$H(\\mathrm{curl})$和$L^2$空间决定导数、迹、"
        "跨单元连续性和自由度拓扑。NML把未知场写入`unknown`，把材料性质写入`material`，"
        "把固定数值写入`parameter`，把来自别的计算场的量写入带`#`的端口，"
        "并通过`element`资源连接函数空间。",
    )
    text = _rewrite_lines(
        text, "核心语言负责名称、类型、资源和控制结构。离散化专用规范负责",
        "核心语言负责名称、类型、资源和控制结构。有限元空间、参考单元、积分和迹构成离散层。"
        "后端负责数据布局、循环生成、运行时接口和原生代码映射。",
    )
    text = _rewrite_lines(
        text, "`element`与`quadrature`两类资源由**离散化专用规范**提供",
        "`element`与`quadrature`两类按逻辑名引用，不属于核心语言的四类领域资源，"
        "也不属于通用程序单位`function`。这是\"核心 / 离散\"的边界，不是\"主要 / 次要\"的区分"
        "——换一套离散方法时，被替换掉的正是这两类资源。",
    )
    text = _rewrite_lines(
        text, "| `element` | element resource |",
        "| `element` | element resource | 定义参考单元、节点、形函数和自由度 | 离散层 |",
    )
    text = _rewrite_lines(
        text, "| `quadrature` | quadrature resource |",
        "| `quadrature` | quadrature resource | 定义积分点和积分权重 | 离散层 |",
    )
    text = _rewrite_lines(
        text, "| 定义新形函数族 | `element` |",
        "| 定义新形函数族 | `element` | 属于离散资源 |",
    )
    text = _rewrite_lines(
        text, "说明函数资源、单元资源和积分规则资源为何属于横向资源",
        "6. 说明函数资源、有限元单元和积分规则资源为何属于横向资源，"
        "并指出其中哪两类不在核心语言内。",
    )
    text = _rewrite_lines(
        text, "单元、积分规则由离散化专用规范提供；标准库",
        "NML把数值PDE项目组织为公式定义、计算模型、数值算法和执行流程四个层次。"
        "`formula`承载局部数学贡献，`model`组织计算场与离散资源，`algorithm`形成并更新"
        "代数系统，`workflow`安排完整执行顺序。函数属于核心语言；单元、积分规则作为离散资源"
        "按逻辑名引用；标准库、后端和运行时提供横向支持。显式数学语义、关注点分离、依赖关系、"
        "类型与形状、可组合性、确定性下译、可扩展性和规范拼写共同构成NML的设计基础。",
    )
    text = _replace(
        text,
        "top_level =\n"
        "    model_decl\n"
        "  | formula_decl\n"
        "  | algorithm_decl\n"
        "  | workflow_decl\n"
        "  | function_decl\n"
        "  | profile_resource_decl ;",
        "top_level =\n"
        "    model_decl\n"
        "  | formula_decl\n"
        "  | algorithm_decl\n"
        "  | workflow_decl\n"
        "  | function_decl ;",
    )
    text = _rewrite_lines(
        text, "`profile_resource_decl`是**专用规范扩展资源**的占位",
        "其中四类属于领域资源，`function`是通用程序单位，五者都属于核心语言。"
        "`element` 与 `quadrature` 作为离散资源按逻辑名引用，核心语言不规定它们的内部结构。",
    )
    text = _rewrite_lines(
        text, "换一套离散方法时，被替换掉的正是扩展资源",
        "换一套离散方法时，被替换掉的正是离散资源；四类领域资源与通用程序单位保持不变。",
    )
    text = _rewrite_lines(text, "- 单元资源的值形状", "- 有限元单元的值形状（value shape）；")
    text = _rewrite_lines(
        text, "NML源程序由具名顶层资源组成",
        "NML源程序由具名顶层资源组成，其中四类属于领域资源，`function`属于通用程序单位，"
        "五者都属于核心语言；单元与积分规则作为离散资源按逻辑名引用。普通名称、限定名称、"
        "场引用、端口名和局部符号承担不同语义角色；大小写敏感性按\"标识符 / 资源查找键 / "
        "语言保留名\"三层分别规定。词法作用域、资源作用域和块作用域决定名称可见性，"
        "名称解析沿资源搜索链把引用连接到唯一声明。整数、实数、布尔值、字符串、复数和张量"
        "构成基本类型系统，`ten(...)`与`|a; b|`是唯一的张量与复数构造器。张量秩、范围和形状"
        "约束保证数值运算具有一致维数。静态语义分析在代码生成前完成名称、类型、形状、资源和"
        "端口检查，为后续四层资源的可靠组合建立基础。",
    )
    text = _rewrite_lines(
        text, "离散化专用规范在每个积分实体和积分点上解释",
        "`formula`是NML中的公式定义（formula definition）。它把连续问题的数学量组织为"
        "局部可计算表达式。离散化层在每个积分实体和积分点上解释这些表达式，并生成局部矩阵与"
        "局部向量。",
    )
    text = _rewrite_lines(
        text, "参考单元坐标、物理坐标和局部边界坐标之间的映射由离散化专用规范提供",
        "参考单元坐标、物理坐标和局部边界坐标之间的映射由几何变换给出。"
        "`coor`表示当前数学表达式采用的符号坐标环境。",
    )
    text = _rewrite_lines(
        text, "具体种类的语义由**离散化专用规范**决定",
        "具体种类的语义由相应规范决定。本书只在`domain`与`boundary`上给出示例，"
        "`interface`与`source`留待相应规范确立后再用。",
    )
    text = _rewrite_lines(
        text, "其语义由相应专用规范定义，`fem-weak`当前未定义",
        "连续Galerkin空间通过空间连续性表达场值连续，不需要显式界面项。需要显式通量、接触、"
        "间断Galerkin或跨物理场传递时，才需要`interface`公式；本书只在连续Galerkin路径下"
        "给出示例。",
    )
    text = _rewrite_lines(
        text, "`model`是NML中的计算模型（computational model）。它把局部数学公式",
        "`model`是NML中的计算模型（computational model）。它把局部数学公式、计算场、"
        "有限元单元、积分规则和可选执行入口组织为一个完整计算问题。",
    )
    text = _rewrite_lines(
        text, "`elem`与`quad`的取值来自离散化专用规范的资源注册表",
        "`elem`与`quad`的取值来自资源注册表；建模者只写逻辑名，不写资源定义。",
    )
    text = _rewrite_lines(text, "#### 8.9.1 单元资源", "#### 8.9.1 有限元单元")
    text = _rewrite_lines(
        text, "单元资源的查找键是逻辑名",
        "有限元单元的查找键是逻辑名；同一逻辑名可有多个坐标特化项，按坐标签名选择。",
    )
    text = _rewrite_lines(
        text, "网格单元类型需要与单元资源的参考单元一致",
        "网格单元类型需要与有限元单元的参考单元一致。四边形网格配`q4`这类四边形单元，"
        "三角形网格配三角形单元族。",
    )

    # ---- 第四篇：删指针，保留语法表面与数学 ----
    text = _rewrite_lines(
        text, "### 11.8 离散资源 `element` / `quadrature`（由专用规范提供）",
        "### 11.8 离散资源 `element` / `quadrature`",
    )
    text = _rewrite_lines(
        text, "单元（element）与积分规则（quadrature）属于**离散化专用规范**",
        "单元（element）与积分规则（quadrature）是离散资源。普通建模者**只写逻辑名**，"
        "由 `model` 选择：",
    )
    text = _rewrite_lines(
        text, "只有标准库作者和高级用户才需要编写资源定义，且定义写在专用规范里",
        "`elem` 与 `quad` 必须分开写（`elem = q4g2` 非法）。标准库默认提供 `q4`/`g2` 等逻辑名；"
        "资源定义由标准库维护，不在建模者的公式文件中。",
    )
    text = _rewrite_lines(
        text, "`element`/`quadrature` 由离散化专用规范以 `profile_extension` 形式提供",
        "v0.5 核心语言的顶层资源共五种：四类**领域资源** `model`/`formula`/`algorithm`/"
        "`workflow`，加**通用程序单位** `function`。`element`/`quadrature` 作为离散资源"
        "按逻辑名引用。",
    )
    text = _rewrite_lines(
        text, "标准库中 `pdelib` 的 `function`",
        "`function` 为 NML 提供类型明确、形状明确的可复用计算单元，函数名字是逻辑名、"
        "文件路径只决定扫描范围。形参规范上必须 `::type` 标注，返回类型可显式可推断；"
        "`coor(...)` 声明坐标环境，`r[i]` 是节点坐标数组分量，与裸坐标（积分点标量）不同，"
        "`for i in 1:nnode` 遍历节点。effect 由体内容推断（八种），没有 `effect = ...` 语法，"
        "含 `read`/`write`/`log` 的函数不能在 `formula` 中调用，`$name(...)` 不参与推断。"
        "statement 位置的零返回调用被内联进单元子程序前导，受封闭的前导白名单约束。"
        "标准库中 `pdelib` 的 `function`（按坐标后缀组织、查找键不敏感）与语言内建的 15 个"
        "标准名（敏感且必须小写）是两层不同的东西。资源系统通过规范名称、别名、版本和"
        "搜索链连接函数、离散资源与项目；`element`/`quadrature` 按逻辑名引用。至此，"
        "NML 四类领域资源、通用程序单位`function`及其横向复用层已形成完整图景。",
    )
    text = _rewrite_lines(
        text, "8. 在 NML 模型里用逻辑名选择 `element` 与 `quadrature` 资源",
        "8. 在 NML 模型里用逻辑名选择 `element` 与 `quadrature` 资源。",
    )
    text = _drop_lines(text, "9. 说明节点自由度 `dord` 与资源层变体")

    # ---- 第三篇：数学主体保留，删除专用规范指针与变体机制 ----
    text = _rewrite_lines(
        text, "`element`表示有限元资源（finite element resource）",
        "`element`表示有限元资源（finite element resource）。它规定参考节点、形函数和局部实体结构。",
    )
    text = _rewrite_lines(
        text, "上述项由离散化专用规范 `fem-weak`",
        "上述项构成 `element` 资源的内容。普通建模者**只引用逻辑名**（`elem = q4`、"
        "`quad = g2`），不把 `element` / `quadrature` 的资源定义当作主业来写；"
        "标准库作者才维护这些资源。资源名称应表达有限元族与阶数，例如：",
    )
    text = _rewrite_lines(
        text, "一维胞元的边界实体为零维端点",
        "一维胞元的边界实体为零维端点，由单节点列表描述。",
    )
    text = _rewrite_lines(
        text, "节点型Lagrange、Nédélec和Raviart–Thomas单元具有不同自由度拓扑",
        "节点型Lagrange、Nédélec和Raviart–Thomas单元具有不同自由度拓扑，可分别按逻辑名选用。",
    )
    text = _rewrite_lines(
        text, "`model`通过`elem`与`quad`属性选择默认有限元资源与积分规则的逻辑名",
        "`model`通过`elem`与`quad`属性选择默认有限元资源与积分规则的逻辑名：",
    )
    text = _rewrite_lines(
        text, "具名单元资源使混合空间配对在模型中直接可见",
        "具名有限元单元使混合空间配对在模型中直接可见。其中 `momentum` / `continuity` 公式"
        "分别承载速度（如 `taylor_hood.p2_vector`）与压力（如 `taylor_hood.p1_scalar`）单元族，"
        "其形函数与积分规则由逻辑名解析。",
    )
    text = _rewrite_lines(
        text, "### 12.14 单元资源的数学检查", "### 12.14 有限元单元的数学检查"
    )
    text = _rewrite_lines(
        text, "按相同局部编号排列`node(a)`、`shape(a)`和`face(k)`中的节点",
        "**排查：** 统一节点编号与形函数、边界实体的局部编号。",
    )
    text = _rewrite_lines(
        text, "三角形网格连接到四边形单元资源",
        "**现象：** 三角形网格连接到四边形有限元单元。",
    )
    text = _drop_lines(text, "- [ ] 我能说明 `dord` 与 `variant ... when ...` 的加载期特化。")
    text = _rewrite_lines(
        text, "有限元空间由网格、局部函数空间",
        "有限元空间由网格、局部函数空间、自由度和跨胞元识别共同构成。有限元三元组为局部逼近"
        "提供数学定义，单值性保证自由度能够唯一确定局部函数，插值算子把连续函数映射到有限维"
        "空间。参考单元统一节点、形函数和局部实体，局部—全局映射形成全局离散场。Lagrange空间"
        "保持函数值连续，混合空间需要稳定的计算场配对，$H(\\mathrm{curl})$与$H(\\mathrm{div})$"
        "空间通过方向自由度和Piola映射保持切向或法向结构。NML的`element`资源按逻辑名引用，"
        "普通建模者只写逻辑名。",
    )
    text = _rewrite_lines(
        text, "材料历史的离散粒度等于生效积分规则的积分点个数（`fem-weak` 专用规范 §4.7）",
        "路径相关材料（path-dependent material）为每个材料点保存独立历史状态。积分点顺序由 "
        "`quadrature` 资源确定，材料状态数组采用同一顺序；材料历史的离散粒度等于生效积分规则"
        "的积分点个数。",
    )
    text = _rewrite_lines(
        text, "`interface` 公式的语义由相应专用规范定义，`fem-weak` 当前未定义",
        "每个块的行列分别对应两侧检验和试验自由度。本书只给出其离散数学框架。",
    )
    text = _rewrite_lines(
        text, "2. 局部自由度数量与单元资源相容", "2. 局部自由度数量与有限元单元相容；"
    )
    text = _rewrite_lines(
        text, "`element` 资源的 `dord`（节点自由度）",
        "有限元资源决定形函数与自由度布局；积分点枚举顺序数值可观测，不得重排。"
        "具体内部结构与诊断码由后端专用规范规定，本章不臆造。`runtime(...)` 在公式内只读，"
        "运行量由求解器提供。",
    )

    # ---- 积分规则：删除资源定义围栏，保留数学公式与规则族 ----
    text = _rewrite_lines(
        text, "二维四边形四点Gauss规则可以写为：",
        "二维四边形四点Gauss规则由 §13.7.3 的张量积构造给出，模型层通过短名引用。",
    )
    text = _rewrite_lines(
        text, "参考三角形重心规则为：",
        "参考三角形重心规则见式（13-23），模型层通过短名引用。",
    )
    text = _rewrite_lines(
        text, "下面给出三角形上的六点四阶规则",
        "三角形上的六点四阶规则以重心坐标给出，数值常量保留足够位数以支持局部检验。",
    )
    text = _rewrite_lines(
        text, "`measure` 是这些权重**应当积分出的参考域测度**",
        "权重之和等于参考三角形面积 $\\tfrac12$，即参考域测度，而不是物理单元的雅可比行列式；"
        "标准参考域的测度可由 `dimension` 与参考域类型推出，非标准参考域需显式给出。",
    )
    text = _rewrite_lines(
        text, "资源注册键是 `(逻辑名, 参考维数)`",
        "积分点的**枚举顺序**数值可观测——同一组点与权重换个顺序，单元核里的求和次序就变了，"
        "浮点结果随之改变，因此不得重排。",
    )
    text = _rewrite_lines(
        text, "4. 权重之和等于 `measure`（在专用规范规定的容差内）；",
        "4. 权重之和等于参考域测度（在规定容差内）；",
    )

    # ---- 编译链 / N-IR ----
    text = _rewrite_lines(
        text, "它们所指向的单元（element）和积分规则（quadrature）由离散化专用规范（profile）提供",
        "`formula`、`model`、`algorithm`、`workflow` 和 `end` 属于保留关键字（reserved keyword）。"
        "`elem`、`quad` 等词可以在特定语法位置作为上下文关键字（contextual keyword）；"
        "它们所指向的单元（element）和积分规则（quadrature）由建模者按逻辑名引用。",
    )
    text = _rewrite_lines(
        text, "> `element` / `quadrature` 是离散化专用规范提供的资源",
        "> `element` / `quadrature` 是离散资源；教材只引用其逻辑名（如 `q4`、`g2`），"
        "不在本书正文展开其内部定义。资源被收集进注册表后由前端解析名称，"
        "这一步发生在 IR 构造之前。",
    )
    text = _rewrite_lines(
        text, "> 重要顺序：资源解析发生在 IR 构造之前。换句话说，加载器先按离散化专用规范裁决",
        "> 重要顺序：资源解析发生在 IR 构造之前。换句话说，加载器先把各个资源收集进对应的"
        "注册表，再由前端从注册表里解析名称，最后才生成 IR。因此 N-IR 里出现的都是已解析的"
        "规范引用，而非原始拼写。",
    )
    text = _rewrite_lines(
        text, "| 离散图 | discretization graph | element/quadrature",
        "| 离散图 | discretization graph | element/quadrature | 单元、积分、自由度 |",
    )
    text = _rewrite_lines(
        text, "`element` 与 `quadrature` 由离散化专用规范提供，其变体在资源加载期裁决",
        "`element` 与 `quadrature` 由资源注册表按逻辑名提供；第 12—14 章建立的有限元对象"
        "在这里转成可供后端读取的结构化节点。",
    )
    text = _rewrite_lines(
        text, "| `q4` | 离散化专用规范提供的单元资源 |",
        "| `q4` | 四边形有限元单元 | `ElementRef` |",
    )
    text = _rewrite_lines(
        text, "| `g2` | 离散化专用规范提供的积分规则 |",
        "| `g2` | 高斯积分规则 | `QuadratureRef` |",
    )
    text = _rewrite_lines(
        text, "改用离散化专用规范给定的唯一逻辑名",
        "**排查：** 使用完整限定名称；若限定名当前解析器不支持，改用唯一的逻辑名"
        "（如 `q4` 与 `g2`）。",
    )
    text = _rewrite_lines(
        text, "（`element` / `quadrature` 是离散化专用规范提供的扩展）",
        "规范**不规定** manifest 的序列化格式、文件名与字段名表——这些由具体工具链决定。"
        "顶层资源只有五种：`formula` / `model` / `algorithm` / `workflow` 四类领域资源，"
        "加通用程序单位 `function`；规范**没有** `profile` 顶层资源、`backend` 顶层资源，"
        "也**没有** `use` 语句。运行时与后端配置是后端侧的配置输入，不属于 NML 语言，"
        "不应被写成 NML 语法。",
    )

    # ---- 应用篇 ----
    text = _rewrite_lines(
        text, "- 适合近不可压缩性的单元资源。", "- 适合近不可压缩性的有限元单元。"
    )
    text = _rewrite_lines(
        text, "`model`把计算场、单元资源、积分规则与内嵌`workflow`组织起来",
        "在NML里，速度$\\boldsymbol u=(u,v)$与压力$p$共同声明为同一计算场的混合未知量"
        "（mixed unknowns）。`model`把计算场、有限元单元、积分规则与内嵌`workflow`组织起来；"
        "局部数学由`formula`声明，弱形式贡献落到`mass` / `stif` / `load`四个贡献槽"
        "（contribution slot）。",
    )
    text = _rewrite_lines(
        text, "H(div)单元由离散化专用规范（profile）提供。",
        "Darcy的混合形式同样用单一计算场的混合未知量表达：动量项与连续性项合并到同一个"
        "`formula`的`stif`里。渗透率张量以材料参数给出，H(div)单元按逻辑名提供。",
    )
    text = _rewrite_lines(
        text, "相应的H(div)单元资源（由离散化专用规范提供）",
        "若要保持H(div)法向通量连续，需要在计算场局部用`elem`覆盖为相应的H(div)单元，"
        "其余公式与模型结构不变。",
    )
    text = _rewrite_lines(
        text, "网格与场的空间映射由后端离散化专用规范负责",
        "若流动与输运使用不同mesh，网格与场的空间映射由后端负责，不在核心语言内声明。",
    )
    text = _rewrite_lines(
        text, "其自由度与协变Piola映射由离散化专用规范（`profile`）按逻辑名提供",
        "法向分量可以在材料界面发生变化。Lagrange节点向量单元强调全部分量连续，"
        "与Maxwell电场的自然连续性结构存在差异。Nédélec棱单元直接表达切向连续性，"
        "其自由度与协变Piola映射由资源注册表按逻辑名提供，建模者只引用，不在公式层声明。",
    )
    text = _rewrite_lines(
        text, "这些由离散化专用规范与后端负责。",
        "三维时谐Maxwell直接以 $\\boldsymbol E\\in H(\\mathrm{curl})$ 与复张量材料表达时，"
        "需要棱单元、协变Piola映射和复数矩阵，这些由资源注册表与后端负责。v0.5 **语言层不引入"
        "复未知量，也不提供 `complex(...)` 工厂或 `hcurl_vector` 类型**；可运行、可解析的表达是"
        "a-φ 势函数法（电位 $u$ 与矢势 $\\mathbf a$），其复数全部以 `|re; im|` 字面量进入系数。"
        "以下三段逐字取自编程指南第 13 章的真实写法。",
    )

    # ---- 扩展工程篇：删 profile_extension 机制与专用诊断码 ----
    text = _rewrite_lines(
        text, "| 专用规范 | profile | 通过 `profile_extension` 定义新资源种类的规范文档 |",
        "| 专用规范 | profile | 定义新资源种类与语义义务的规范文档 |",
    )
    text = _rewrite_lines(
        text, "- $E$表示`element`资源（由离散化专用规范定义）；", "- $E$表示`element`资源；"
    )
    text = _rewrite_lines(
        text, "- $Q$表示`quadrature`资源（由离散化专用规范定义）；",
        "- $Q$表示`quadrature`资源；",
    )
    text = _rewrite_lines(
        text, "- 专用规范（`profile_extension`）：定义新的资源种类",
        "- 专用规范：定义新的资源种类，并给出其加载期与运行期义务。",
    )
    text = _rewrite_lines(
        text, "#### 26.4.1 单元资源的数学对象", "#### 26.4.1 有限元单元的数学对象"
    )
    text = _rewrite_lines(
        text, "v0.5 的顶层资源只有五种：四类领域资源 `formula`",
        "v0.5 的顶层资源只有五种：四类领域资源 `formula`、`model`、`algorithm`、`workflow`，"
        "加通用程序单位 `function`；`element` 与 `quadrature` 作为离散资源按逻辑名引用。"
        "**语言里没有 `operator` 资源**——派生量不需要新的资源种类，因为已经有三条路径可以"
        "表达它：",
    )
    text = _rewrite_lines(
        text, "**判据**：加入一条新的派生量",
        "**判据**：加入一条新的派生量**不需要**改动核心语言任何条款。这正是本节不新增资源"
        "种类的理由——派生量可以由表达式组合出来，无须独立语法与独立校验。",
    )
    text = _rewrite_lines(
        text, "v0.5 里**没有** `profile` 顶层资源",
        "v0.5 里**没有** `profile` 顶层资源。`profile` 在 v0.5 的词义是**专用规范**——"
        "一份规范文档，不是语言里的资源。新的资源种类由规范定义并接进语言；`element` 与 "
        "`quadrature` 就是这样的资源。",
    )
    text = _rewrite_lines(text, "`profile_extension` 有三条约束：", "新资源种类有三条约束：")
    text = _rewrite_lines(
        text, "| 专用规范（`profile_extension`）| 构造与资源种类集合",
        "| 专用规范 | 构造与资源种类集合 | 领域适配判定 | 静态规则、运行义务 | 正例、边界例、错误例 |",
    )
    text = _replace(
        text,
        "```text\n"
        "E-QUADRATURE-DIM-NOT-FOUND\n"
        "file: src/diffusion.nml\n"
        "span: 14:17-14:36\n"
        "message: quadrature `g4` has no entry at reference dimension 2\n"
        "expected: (logical_name, dimension) = (gauss.g4, 2)\n"
        "actual: registered only at dimension 3\n"
        "suggestion: declare a quadrature resource with dimension = 2\n"
        "```",
        "```text\n"
        "E-FORMULA-NOT-REGISTERED\n"
        "file: src/diffusion.nml\n"
        "span: 14:17-14:36\n"
        "message: formula `heat` is not registered\n"
        "expected: a declared formula resource\n"
        "actual: no matching declaration\n"
        "suggestion: declare the formula resource or fix its name\n"
        "```",
    )
    text = _rewrite_lines(
        text, "`elem = t6` 与 `quad = g4` 都是**逻辑名**",
        "`elem = t6` 与 `quad = g4` 都是**逻辑名**：前者解析到有限元单元，后者按短名解析到"
        "默认族的 `(gauss.g4, 2)` 注册项。模型层的显式 `quad` 会覆盖资源给出的默认积分规则。",
    )
    text = _rewrite_lines(
        text, "2. 加载 `element` / `quadrature` / `function` 三类资源，在**资源加载期**完成变体裁决",
        "2. 加载 `element` / `quadrature` / `function` 三类资源；",
    )
    text = _rewrite_lines(
        text, "**处理：** 让 `element` 与 `quadrature` 的 `domain`（参考域）一致",
        "**处理：** 让 `element` 与 `quadrature` 的 `domain`（参考域）一致；两者按同一参考域校验，"
        "诊断码的唯一真源是实现契约 §2.2。",
    )
    text = _rewrite_lines(
        text, "NML的扩展面由四种资源种类",
        "NML的扩展面由四种资源种类（`element`、`quadrature`、`function`、`algorithm`）"
        "与一条语言外通道（语言外过程 `$name(...)`）组成。规范身份使资源可寻址，语义合同使"
        "资源可理解，依赖闭包使组合可确定，能力切片使执行范围可查询。",
    )

    # ---- 附录：删指向被删规范的链接、变体清单与专用诊断码族 ----
    text = _rewrite_lines(
        text, "这两类资源由 [离散化专用规范]",
        "这两类资源由资源注册表提供，核心语言只要求它们**能被声明、能被按名字引用**。"
        "建模者通常只写逻辑名：",
    )
    text = _rewrite_lines(
        text, "- 参考单元、形函数、节点自由度 `dord`",
        "- 参考单元、形函数、局部自由度属于 `element`；",
    )
    text = _rewrite_lines(
        text, "`for` 的迭代对象必须是整数闭区间",
        "`for` 的迭代对象必须是整数闭区间 `lo:hi`，步长恒为 1，**没有** `lo:step:hi` "
        "三分量形式。`match` 是运行期按值分派。",
    )
    text = _rewrite_lines(
        text, "- 完整 EBNF：[《NML EBNF》]",
        "- 完整 EBNF：[《NML EBNF》](nml-ebnf-v0.5-draft.md)",
    )
    text = _drop_lines(text, "- 离散化资源：[《FEM 弱形式离散化专用规范》]")
    text = _rewrite_lines(
        text, "四个由离散化专用规范管辖的族",
        "材料历史通道族（唯一真源是实现契约 §2.2.4）：",
    )
    text = _drop_lines(text, "| `E-ELEMENT-*` |")
    text = _drop_lines(text, "| `E-FACE-*` |")
    text = _drop_lines(text, "| `E-QUADRATURE-*` |")
    text = _rewrite_lines(
        text, "3. **类型与形状层**（`E-ASSIGN-SHAPE`、`E-ELEMENT-SHAPE-*`）",
        "3. **类型与形状层**（`E-ASSIGN-SHAPE`）：核对 `::type` 标注与 `ten(...)` "
        "构造形态是否一致；",
    )
    text = _replace(
        text,
        "4. **资源层**（`E-ELEMENT-*`、`E-FACE-*`、`E-QUADRATURE-*`）："
        "按离散化专用规范核对参考单元、`dord`、变体与注册键；\n"
        "5. **接口层**（`E-FORMULA-PORT`、`E-DEP-MISMATCH`、`E-FUNCTION-EFFECT-UNSUPPORTED`）："
        "核对端口绑定、依赖边与函数 effect；\n"
        "6. **后端层**：语言检查通过后仍不一致，属后端专用规范范围（ABI、布局、库版本），"
        "不再回改语言写法。",
        "4. **接口层**（`E-FORMULA-PORT`、`E-DEP-MISMATCH`、`E-FUNCTION-EFFECT-UNSUPPORTED`）："
        "核对端口绑定、依赖边与函数 effect；\n"
        "5. **后端层**：语言检查通过后仍不一致，属后端专用规范范围（ABI、布局、库版本），"
        "不再回改语言写法。",
    )

    # ---- 扩展点口径：成品书不再暴露离散化扩展机制 ----
    text = _rewrite_lines(
        text,
        "`element` 与 `quadrature` 由**专用规范扩展点**引入（A.7），不属于核心语言。",
        "`element` 与 `quadrature` 是离散资源，由资源注册表按逻辑名解析，"
        "不属于核心语言的四类领域资源。",
    )
    text = _rewrite_lines(
        text,
        "### A.7 扩展资源 `element` / `quadrature`",
        "### A.7 离散资源 `element` / `quadrature`",
    )
    text = _rewrite_lines(
        text,
        "**目标**：掌握扩展资源的身份、接口、语义合同和发布结构。",
        "**目标**：掌握资源的身份、接口、语义合同和发布结构。",
    )
    text = _rewrite_lines(
        text,
        "NML可以在离散资源中区分continuous FEM、DG与FVM profile，并让数学守恒项保持清晰。",
        "NML可以在离散资源中表达连续Galerkin、DG与FVM等不同离散方法，"
        "并让数学守恒项保持清晰。",
    )
    text = _rewrite_lines(
        text,
        "NML通过专用规范（profile）、标准库（standard library）和后端接口（backend interface）扩展能力。",
        "NML通过标准库（standard library）和后端接口（backend interface）组织可复用能力与实现适配。",
    )
    text = _rewrite_lines(
        text,
        "新单元、新积分规则、新函数、新算法和新后端可以在明确接口下加入系统。",
        "新函数与新算法可以在明确接口下加入系统；单元与求积规则由资源注册表按逻辑名提供。",
    )
    text = _rewrite_lines(
        text,
        "| 专用规范 | profile | 规定空间、积分、迹和装配语义 | 文档集第二层 |",
        "| 专用规范 | profile | 定义实现契约与后端语义义务 | 文档集第二层 |",
    )

    # ---- 删篇后的陈旧表述：不再指向已删的编译/精通篇内容 ----
    text = _rewrite_lines(
        text,
        "第四篇把全书前四篇建立的数学语言、有限元离散、N-IR、原生后端和运行时知识用于五类典型偏微分方程问题。",
        "第四篇把全书前三篇建立的数学语言、有限元离散与资源建模知识用于五类典型偏微分方程问题。",
    )
    text = _replace(
        text,
        "10. N-IR、原生后端和运行时；\n"
        "11. 场量、通量、残量、能量与守恒；\n"
        "12. mesh、时间步、迭代与场传递的细化学习。",
        "10. 场量、通量、残量、能量与守恒；\n"
        "11. mesh、时间步、迭代与场传递的细化学习。",
    )
    text = _rewrite_lines(
        text,
        "学习重点包括语法、名称解析、类型与shape、N-IR、后端、运行时和扩展包。",
        "学习重点包括语法、名称解析、类型与shape、资源系统与函数复用。",
    )

    return _squeeze(text)
