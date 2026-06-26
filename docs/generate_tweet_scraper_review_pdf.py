from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "twitter_scraper_analysis_review.pdf"


def register_fonts():
    pdfmetrics.registerFont(TTFont("CN", r"C:\Windows\Fonts\simfang.ttf"))
    pdfmetrics.registerFont(TTFont("CN-Bold", r"C:\Windows\Fonts\simhei.ttf"))


def make_styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="TitleCN",
            parent=styles["Title"],
            fontName="CN-Bold",
            fontSize=22,
            leading=30,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#1f2937"),
            spaceAfter=18,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SectionCN",
            parent=styles["Heading2"],
            fontName="CN-Bold",
            fontSize=14,
            leading=20,
            textColor=colors.HexColor("#0f766e"),
            spaceBefore=12,
            spaceAfter=8,
        )
    )
    styles.add(
        ParagraphStyle(
            name="BodyCN",
            parent=styles["BodyText"],
            fontName="CN",
            fontSize=10.5,
            leading=16,
            textColor=colors.HexColor("#111827"),
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SmallCN",
            parent=styles["BodyText"],
            fontName="CN",
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#4b5563"),
        )
    )
    return styles


def p(text, style):
    return Paragraph(text, style)


def table(data, col_widths, styles):
    header_style = ParagraphStyle(
        name="TableHeader",
        parent=styles["SmallCN"],
        fontName="CN-Bold",
        textColor=colors.HexColor("#064e3b"),
        leading=12,
    )
    cell_style = ParagraphStyle(
        name="TableCell",
        parent=styles["SmallCN"],
        fontName="CN",
        leading=12,
    )
    wrapped = []
    for row_index, row in enumerate(data):
        style = header_style if row_index == 0 else cell_style
        wrapped.append([Paragraph(str(cell), style) for cell in row])
    t = Table(wrapped, colWidths=col_widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), "CN-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "CN"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.8),
                ("LEADING", (0, 0), (-1, -1), 12),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d1fae5")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#064e3b")),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d1d5db")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f9fafb")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return t


def build_pdf():
    register_fonts()
    styles = make_styles()
    doc = SimpleDocTemplate(
        str(OUTPUT),
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )

    story = [
        p("SURF 推文爬取与分析改进报告", styles["TitleCN"]),
        p("目标：提高 X/Twitter 推文采集稳定性、降低重复和噪声，并让 LLM 分析结果更贴合当前研究主题。", styles["BodyCN"]),
        p("一、核心结论", styles["SectionCN"]),
        p("目前最大的问题不是模型能力，而是数据入口和分析口径。抓取端需要更可靠的去重、滚动和时间筛选；分析端需要摆脱固定的 Trump/政治分类模板，改为可配置领域、可配置主题和质量过滤。", styles["BodyCN"]),
    ]

    issue_rows = [
        ["优先级", "问题", "影响", "建议"],
        ["P0", "用 Selenium 元素字符串去重", "同一推文可能因 DOM 变化重复保存；已发现 746 行中只有 725 个唯一 Tweet ID。", "解析真实 Tweet ID/链接后再去重，缺失时用作者+时间+正文指纹兜底。"],
        ["P0", "分析 prompt 写死为 Trump 语境", "分析 #agent 或 AI Agent 推文时会被政治分类误导。", "增加 --domain 和 --topics 参数，让分析口径随任务变化。"],
        ["P1", "滚动逻辑不完整", "容易停在首屏、重复扫旧卡片，或在没有新内容时空转。", "每轮解析后滚动一屏，检测页面位置变化，连续卡住后退出。"],
        ["P1", "--since/--until 参数未接入", "用户以为按日期抓取，实际没有过滤。", "把日期参数拼进 X search query，例如 since:2026-06-01 until:2026-06-25。"],
        ["P1", "正文可能被省略号截断", "长帖、引用帖、外链语义丢失，影响摘要和分类。", "可选进入详情页补全全文、引用推文和外链信息。"],
        ["P2", "互动量以 1.5K/825K 字符串保存", "排序、筛选和权重计算不准确。", "保留原始值，同时增加数值化字段。"],
        ["P2", "旧分析文件混有乱码代码", "维护成本高，容易误运行旧逻辑。", "归档旧版脚本，保留干净的 active 分析入口。"],
    ]
    story += [
        p("二、问题与改进建议", styles["SectionCN"]),
        table(issue_rows, [16 * mm, 38 * mm, 55 * mm, 56 * mm], styles),
        Spacer(1, 8),
        p("三、建议的数据质量流程", styles["SectionCN"]),
        p("1. 抓取后先按 Tweet ID 去重，并记录重复数量。", styles["BodyCN"]),
        p("2. 标准化 Comments、Retweets、Likes、Analytics 为数值字段。", styles["BodyCN"]),
        p("3. 对内容做基础质量判断：是否广告、是否低相关、是否纯转发或纯标签。", styles["BodyCN"]),
        p("4. 分析时输入正文、作者、时间、标签、互动量和链接，而不是只输入 Content。", styles["BodyCN"]),
        p("5. 报告中区分全量分布和非噪声分布，避免垃圾内容稀释结论。", styles["BodyCN"]),
        PageBreak(),
        p("四、当前整理后的目录", styles["SectionCN"]),
    ]

    structure_rows = [
        ["路径", "用途"],
        ["SURF/正式/twitter_scraper/", "活跃抓取代码：登录、导航、滚动、推文解析、CSV 保存。"],
        ["SURF/正式/analysis/", "活跃分析代码：Ollama 调用、字段清洗、去重、报告生成。"],
        ["SURF/正式/tweets/", "已抓取 CSV 数据。"],
        ["SURF/正式/analysis_results/", "分析输出 JSON 和历史报告归档。"],
        ["SURF/正式/docs/", "本报告和相关项目说明。"],
        ["SURF/正式/legacy/", "旧版或乱码脚本，保留参考但不再作为主流程。"],
        ["SURF/legacy/", "SURF 根层旧压缩包归档。"],
    ]
    story += [
        table(structure_rows, [55 * mm, 110 * mm], styles),
        Spacer(1, 8),
        p("五、本次已落地的代码调整", styles["SectionCN"]),
        p("已将抓取代码移动到 twitter_scraper 包，将分析代码移动到 analysis 包；新增根入口 __main__.py 和 tweets_analysis.py；归档旧分析脚本；更新分析模块为可配置领域和主题；抓取端改为真实 Tweet ID 去重，并接入搜索 URL 编码和 since/until 日期过滤。", styles["BodyCN"]),
        p("六、后续最值得继续做的两件事", styles["SectionCN"]),
        p("第一，增加详情页补全文选项，尤其适合长推和带省略号的内容。第二，把分析结果导出为 CSV/Excel，方便按相关性、主题、互动量排序和人工复核。", styles["BodyCN"]),
        Spacer(1, 10),
        p("生成位置：SURF/正式/docs/twitter_scraper_analysis_review.pdf", styles["SmallCN"]),
    ]

    doc.build(story)


if __name__ == "__main__":
    build_pdf()
