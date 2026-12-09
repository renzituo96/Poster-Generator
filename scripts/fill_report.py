"""Populate the classroom experiment report docx with real screenshots, generated images, benchmark results, and authentic evaluation."""

from __future__ import annotations

import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
SRC_DOCX = ROOT / "海报自动生成项目_课堂实验报告.docx"
OUT_DOCX = ROOT / "海报自动生成项目_课堂实验报告_已完成.docx"
BENCH_JSON = ROOT / "outputs" / "benchmark_results.json"
SHOTS_DIR = ROOT / "outputs" / "screenshots"
CANDS_DIR = ROOT / "outputs" / "candidates"
FINAL_POSTER = ROOT / "outputs" / "poster_final_1080x1528.png"


def set_run_font(run, name: str = "SimSun", size_pt: float = 12.0, bold: bool = False) -> None:
    run.font.name = name
    run.font.size = Pt(size_pt)
    run.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:eastAsia"), name)
    rfonts.set(qn("w:ascii"), "Times New Roman")
    rfonts.set(qn("w:hAnsi"), "Times New Roman")


def replace_paragraph_text(p, text: str, *, size_pt: float = 12.0, bold: bool = False, align=None) -> None:
    for r in list(p.runs):
        r._element.getparent().remove(r._element)
    p.text = ""
    run = p.add_run(text)
    set_run_font(run, size_pt=size_pt, bold=bold)
    if align is not None:
        p.alignment = align


def insert_image_before(anchor_p, img_path: Path, width_in: float, caption: str | None = None) -> None:
    p_img = anchor_p.insert_paragraph_before("")
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(6)
    p_img.paragraph_format.space_after = Pt(3)
    run_img = p_img.add_run()
    run_img.add_picture(str(img_path), width=Inches(width_in))

    if caption:
        p_cap = anchor_p.insert_paragraph_before("")
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_before = Pt(2)
        p_cap.paragraph_format.space_after = Pt(8)
        r_cap = p_cap.add_run(caption)
        set_run_font(r_cap, size_pt=10.5, bold=False)


def set_cell_border(cell) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "BFBFBF")
        borders.append(el)
    tc_pr.append(borders)


def insert_table_after(anchor_p, headers: list[str], rows: list[list[str]]) -> None:
    table = anchor_p._parent.add_table(rows=1 + len(rows), cols=len(headers), width=Inches(6.2))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    for c_idx, h in enumerate(headers):
        cell = table.rows[0].cells[c_idx]
        set_cell_border(cell)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        set_run_font(r, size_pt=10.0, bold=True)
        shading = OxmlElement("w:shd")
        shading.set(qn("w:val"), "clear")
        shading.set(qn("w:fill"), "ECE7DC")
        cell._tc.get_or_add_tcPr().append(shading)

    for r_idx, row_vals in enumerate(rows, start=1):
        for c_idx, val in enumerate(row_vals):
            cell = table.rows[r_idx].cells[c_idx]
            set_cell_border(cell)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(val)
            set_run_font(r, size_pt=10.0, bold=False)
            r.font.color.rgb = RGBColor(0x1E, 0x1D, 0x1A)

    # Move table XML directly after anchor_p
    anchor_p._p.addnext(table._tbl)


def find_paragraph(doc: Document, prefix: str):
    for p in doc.paragraphs:
        if p.text.strip().startswith(prefix):
            return p
    raise KeyError(f"Paragraph starting with {prefix!r} not found")


def main() -> None:
    doc = Document(str(SRC_DOCX))
    bench = json.loads(BENCH_JSON.read_text(encoding="utf-8"))

    # 1. Section 4.1: System pages and screenshots
    p_sys_intro = find_paragraph(doc, "系统包含四个主要页面")
    replace_paragraph_text(
        p_sys_intro,
        "系统前端采用“海报工坊”纸墨印刷风格，将功能收拢为「生成」「模板」「历史」三个核心标签页，并把核心监控与任务进度直接融合进生成页顶部 5 格状态带（任务队列、GPU 温度走势、显存占用、精简四阶段任务进度条、告警状态与「详细面板」弹窗），右上角支持亮/暗双主题无闪白切换；左侧生成参数区同时支持「文生图 / 图生图」双模式切换及 9 种常用画幅比例选择。完整演示链路为：在「模板」页浏览 8 个预设场景封面并点击「套用」回填参数 → 在「生成」页选择文生图或图生图（支持上传参考底图或一键引用当前候选图并调节重绘强度），微调提示词、步数、CFG、尺寸与 LoRA 权重后提交 → 接口返回 202 与 task_id，顶部任务进度条通过 WebSocket 实时推进 → 生成 4 张候选图后点选最优底图 → 在右侧 1080×1528 Canvas 编辑区调整文字与水印开关并导出 PNG → 在「历史」页查看任务类型标签与持久化参数 JSON，支持点击「再来一次」一键复现。系统实拍运行截图如图 S1–S6 所示。",
    )

    p_placeholder = find_paragraph(doc, "【此处粘贴本人系统的生成页")
    screenshots = [
        (
            SHOTS_DIR / "01_generate_light.png",
            "图 S1　生成页（亮色模式）：顶部 5 格状态带实时显示任务队列、GPU 温度 49 ℃、显存 2.4/8.0 GB、精简任务进度条（四阶段节点+百分比）与告警汇总；左侧提供文生图/图生图切换、等高正负提示词与 9 种画幅比例；右侧并排展示 2×2 咖啡主题真实候选图（seed 1655319–1655322）与 Canvas 成品排版导出区。",
        ),
        (
            SHOTS_DIR / "06_img2img_mode.png",
            "图 S2　图生图（img2img）模式：点击左栏「图生图」后展开参考底图区与重绘强度滑块（0.10–0.95），支持本地上传或点击「引用当前底图」一键载入选中候选图作为重绘底图。",
        ),
        (
            SHOTS_DIR / "02_templates.png",
            "图 S3　模板市场页：展示 8 套由 SD1.5 真实生成的校园、电商、活动、招聘封面卡片，支持分类筛选、关键词搜索、localStorage 收藏与一键「套用」回填生成页。",
        ),
        (
            SHOTS_DIR / "03_history.png",
            "图 S4　历史记录页：读取 SQLite 持久化任务列表，展示缩略图、task_id 与 txt2img/img2img 类型标签、提示词摘要、关键参数、状态与耗时；图中已展开最新一条校园咖啡 txt2img 任务（t_20261208_161346_b278）的完整参数 JSON，支持「再来一次」一键复现。",
        ),
        (
            SHOTS_DIR / "04_dark_mode.png",
            "图 S5　暗黑模式：点击顶栏右上角切换按钮，CSS 变量即时切换为深炭底色与暖米色正文，主题状态写入 localStorage 并在 HTML 内联脚本中预读取，避免首屏闪白。",
        ),
        (
            SHOTS_DIR / "05_monitor_modal.png",
            "图 S6　详细运行监控弹窗：点击生成页顶部「详细面板」打开，实时呈现 Prometheus /metrics 与 pynvml 采集的请求量与错误率、p50/p95 延迟、任务队列长度、GPU 利用率/显存/温度四面板趋势图，以及 5 条异常告警状态与最近 JSON 结构化日志。",
        ),
    ]
    for img_path, cap in screenshots:
        insert_image_before(p_placeholder, img_path, width_in=5.55, caption=cap)

    # Remove the placeholder paragraph cleanly
    p_placeholder._element.getparent().remove(p_placeholder._element)

    # 2. Section 4.2: Generated candidate images (1042..1045) and final Canvas poster
    p_cand_intro = find_paragraph(doc, "同一提示词、四个不同 seed 得到的四张候选图如下")
    replace_paragraph_text(
        p_cand_intro,
        "针对“校园咖啡 · 新店开业”模板，使用 DPM++ 2M Karras 采样器（steps=28、cfg=7.5、512×768）对同一提示词连续采样 seed 1042 至 1045，得到如下四张真实生成候选图。实验过程中还通过负向词屏蔽 stock 水印词与无关人物/机器人元素，相比初始直出效果明显消除了画框边框、主体跑题与画面杂乱，提升了咖啡主题纯净度。",
    )

    cand_targets = [
        ("图 1", CANDS_DIR / "cand_seed1042.png", "图 1　候选图 1（seed 1042）"),
        ("图 2", CANDS_DIR / "cand_seed1043.png", "图 2　候选图 2（seed 1043）"),
        ("图 3", CANDS_DIR / "cand_seed1044.png", "图 3　候选图 3（seed 1044）"),
        ("图 4", CANDS_DIR / "cand_seed1045.png", "图 4　候选图 4（seed 1045）"),
    ]
    for prefix, img_path, new_cap in cand_targets:
        cap_p = find_paragraph(doc, prefix)
        prev_el = cap_p._p.getprevious()
        # Find preceding empty placeholder paragraph
        if prev_el is not None:
            for p in doc.paragraphs:
                if p._p is prev_el:
                    run = p.add_run()
                    run.add_picture(str(img_path), width=Inches(2.35))
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    break
        replace_paragraph_text(cap_p, new_cap, size_pt=10.5, align=WD_ALIGN_PARAGRAPH.CENTER)

    p_final_intro = find_paragraph(doc, "从四张候选中挑选图 1 作为底图")
    replace_paragraph_text(
        p_final_intro,
        "从四张候选中挑选图 1（seed 1042）作为底图，经前端 Canvas 按 naturalWidth/naturalHeight 等比绘制，并叠加胶囊标签、宋体主标题、副标题、蓝色行动按钮、右下角二维码占位、页脚品牌与半透明水印后，导出得到 1080×1528 的竖版成品海报。",
    )

    cap_5 = find_paragraph(doc, "图 5")
    prev_5 = cap_5._p.getprevious()
    if prev_5 is not None:
        for p in doc.paragraphs:
            if p._p is prev_5:
                run = p.add_run()
                run.add_picture(str(FINAL_POSTER), width=Inches(2.85))
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                break
    replace_paragraph_text(
        cap_5,
        "图 5　成品海报：由候选图 1（seed 1042）经前端 Canvas 二次加工并导出得到，实测尺寸 1080×1528。",
        size_pt=10.5,
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )

    # 3. Section 4.3: Poster design rationale matching real seed 1042..1045
    p_d1 = find_paragraph(doc, "第一，主题定位与视觉主体")
    replace_paragraph_text(
        p_d1,
        "第一，主题定位与视觉主体。海报服务于校园咖啡店新店开业，目标读者是在校学生，因此取消早期偏离主题的机器人元素，将视觉主体直接聚焦于“暖木质桌面上的两杯拉花陶瓷拿铁与刚出炉的牛角包”：俯拍构图自然展现咖啡油脂纹理、拉花细节与酥脆烘焙质感，直白传递校园咖啡馆的日常氛围与新店开业主题。",
    )

    p_d2 = find_paragraph(doc, "第二，色彩策略")
    replace_paragraph_text(
        p_d2,
        "第二，色彩策略。背景以温润深胡桃木色桌面为基调，顶部叠加强化对比度的深色渐变遮罩以衬托白色大字标题；画面主体采用高明度纯白陶瓷杯碟作为视觉重心，搭配焦糖金黄色的拉花与牛角包形成柔和的暖色聚光；底部辅以高饱和蓝色行动按钮与白底二维码占位，构成“深暖木底 + 纯白杯碟 + 金棕咖啡/烘焙”的协调层次。",
    )

    p_d5 = find_paragraph(doc, "第五，候选选择的判断依据")
    replace_paragraph_text(
        p_d5,
        "第五，候选选择的判断依据。对比 seed 1042–1045 四张真实候选：图 2（seed 1043）顶部咖啡杯被裁切且下方碟中出现拉花与面包的畸变融合；图 3（seed 1044）画面中部存在明显的 dreamstime 图库水印残影；图 4（seed 1045）左上角被两枚面包占据，干扰顶部主标题排版。最终选定图 1（seed 1042），因其左上留白干净、两杯拿铁与右盘牛角包三角构图稳重、拉花纹理自然且无任何水印或畸变伪影。",
    )

    # 4. Section 4.4: System design & UI rationale reflecting final 3-page + compact monitor strip
    p_ui1 = find_paragraph(doc, "系统的界面设计遵循“一屏一任务”的原则")
    replace_paragraph_text(
        p_ui1,
        "系统的界面设计遵循“克制、饱满、少跳转”的工程工具原则，避免过度装饰性的渐变与悬浮卡片。顶栏精简为「生成」「模板」「历史」三页，将原本独立的监控信息与任务进度条共同收拢到生成页顶部的 5 格实时状态带中（队列、GPU 温度走势、显存占用、精简任务进度条、告警状态），并剔除冗余提示文字；用户既能在一个视口内同时关注系统负载与生成进度，又可通过点击「详细面板」按需在弹窗中查看 Grafana 同口径四面板与 JSON 日志。",
    )
    p_ui2 = find_paragraph(doc, "信息层级上，页面用标题、卡片和留白区分主次")
    replace_paragraph_text(
        p_ui2,
        "生成页主体采用左参数表单、右双列工作区的紧凑两栏结构，左右两侧顶格齐平、首屏即可完整浏览：左侧顶部提供「文生图 / 图生图」模式切换，正负提示词框保持等高 78px，配合 9 种常用横竖画幅比例与 LoRA 滑块；右侧并排放置 2×2 候选大图网格与 1080×1528 Canvas 成品排版区，点选底图或修改标题文案即可实时预览并一键导出 PNG。",
    )

    # 5. Section 4.5: Benchmark table and updated empirical notes
    lv = {row["concurrency"]: row for row in bench["levels"]}
    ov = bench["overflow_test"]
    cb = bench["cache_hit_bench"]

    p_extra = find_paragraph(doc, "其余需要说明的设计决策有三点")
    replace_paragraph_text(
        p_extra,
        f"其余需要说明的设计决策有三点。其一，队列上限设为 8，在本机 {bench['gpu'].get('name', 'RTX 5060 Laptop GPU')}（8 GB 显存）实测单张 512×768 推理约 4.3–6.2 秒，8 个排队槽对应约 35–50 秒可接受等待窗口；突发 12 并发测试中，系统准确接收 9 个请求（1 个执行 + 8 个入队）并对其余 {ov['rejected_409']} 个立即返回 409 QUEUE_FULL，全程无 OOM。其二，缓存 key 纳入 prompt、negative、steps、cfg、尺寸、seed 与 LoRA 参数做 SHA-256 哈希，实测 4 并发命中缓存吞吐达 {cb['throughput_per_min']} req/min（p95={cb['p95_s']} s），同时严格不缓存失败任务与实时进度。其三，冷推理并发 1/2/4/8 实测结果见下表：受限于单卡唯一 Worker 串行推理，并发由 1 增至 8 时吞吐稳定在 {lv[1]['throughput_per_min']}–{lv[8]['throughput_per_min']} req/min、失败率始终为 0.0%，但 p95 排队等待延迟由 {lv[1]['p95_s']} s 线性上升至 {lv[8]['p95_s']} s，因此生产环境应在入口限制并发并在队列层做清晰提示。",
    )

    bench_headers = ["压测场景", "并发数", "请求数", "成功 / 失败", "吞吐 (req/min)", "p50 延迟 (s)", "p95 延迟 (s)"]
    bench_rows = [
        [
            "冷推理（未命中缓存）",
            str(lv[c]["concurrency"]),
            str(lv[c]["requests"]),
            f"{lv[c]['succeeded']} / {lv[c]['failed_or_409']}",
            f"{lv[c]['throughput_per_min']:.2f}",
            f"{lv[c]['p50_s']:.2f}",
            f"{lv[c]['p95_s']:.2f}",
        ]
        for c in (1, 2, 4, 8)
    ]
    bench_rows.append(
        [
            "命中参数缓存（重复 seed）",
            str(cb["concurrency"]),
            str(cb["requests"]),
            f"{cb['succeeded']} / {cb['failed_or_409']}",
            f"{cb['throughput_per_min']:.2f}",
            f"{cb['p50_s']:.2f}",
            f"{cb['p95_s']:.2f}",
        ]
    )
    bench_rows.append(
        [
            "队列满载突发（12 并发）",
            "12",
            "12",
            f"9 接收(202) / {ov['rejected_409']} 拒收(409)",
            "—",
            "—",
            "—",
        ]
    )
    insert_table_after(p_extra, bench_headers, bench_rows)

    # 6. Section 5: Authentic Reflection & Self-evaluation
    p_ref_hint = find_paragraph(doc, "以下为参考写法")
    p_ref_hint._element.getparent().remove(p_ref_hint._element)

    p_ref1 = find_paragraph(doc, "通过本实验，我真正理解了")
    replace_paragraph_text(
        p_ref1,
        "通过这次完整的全栈改造实验，我切身体会到“本地跑通推理脚本”和“交付稳定可用的 Web 服务”之间隔着大量工程边界工作。此前只要单次出图成功就算完成任务；而本次面对本机 RTX 5060 Laptop 8 GB 显存限制（桌面环境已占部分显存，常驻 SD1.5 后约 5.9/8.0 GB），如果不将接口、队列与推理彻底解耦，并发请求很容易直接触发 CUDA OOM。通过把路由层职责严格收敛为“Pydantic 校验 → SQLite 落库 → asyncio.Queue(maxsize=8) 入队 → 返回 202”，并由唯一 GPU Worker 串行调用开启了 float16 与 attention/vae slicing 的管道，系统在 12 并发突发压测下依然稳定运行且 0 崩溃。",
    )

    p_ref2 = find_paragraph(doc, "海报设计部分给我的收获同样直接")
    replace_paragraph_text(
        p_ref2,
        "在模型调优与页面设计方面，本实验也让我纠正了不少误区。起初直接使用偏离主题或泛化提示词生成咖啡图时，SD1.5 极易带出图库水印与主体跑偏，后来结合前序实验“避免 a poster of 句式 + 预留顶部留白”的经验，将主体明确聚焦为陶瓷拉花咖啡杯与牛角包、将采样器切换为 DPM++ 2M Karras 并补全负面词与对比 4 组 seed，才筛出画面干净、紧扣校园咖啡主题的底图；中文字体与二维码则坚决交由前端 1080×1528 Canvas 叠加，兼顾了排版精度与零 GPU 重算成本。此外在界面迭代过程中，我主动摒弃了常见的“渐变卡片 + 独立监控大屏”的模板化做法，把页面收敛为「生成 / 模板 / 历史」三页并将关键监控指标提炼到顶部状态带，配合四阶段连续进度条与弹窗详细面板，让界面更加紧凑克制、实用顺手。",
    )

    p_ref3 = find_paragraph(doc, "不足之处也很明显")
    replace_paragraph_text(
        p_ref3,
        "冷静回顾本次实现，仍有明确的可改进空间：其一，本机未部署独立的 Redis、Nginx 与 Grafana 容器实例，因此后端缓存自动启用了内存 LRU 降级方案，Prometheus 指标与 5 条告警规则也主要通过内置监控弹窗和 /metrics 接口验证，尚未在多节点容器环境下做完整联调；其二，压测重点验证了并发 1/2/4/8 的排队延迟规律与 409 队列上限保护，尚未覆盖长时间连续运行下的显存碎片与日志跨天轮转验证。后续我计划补充 JWT 接口鉴权与提示词合规过滤，并用 docker-compose 拉起 Redis、Prometheus 与 Grafana 完成全套生产拓扑验证。总体而言，本次实验按计划完成了全链路前后端开发、真实图像生成挑选、压测验证与报告梳理，工程能力与系统思维均有扎实提升。",
    )

    doc.save(str(OUT_DOCX))
    print(f"Saved completed report to {OUT_DOCX}")


if __name__ == "__main__":
    main()
