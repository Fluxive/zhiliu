from dataclasses import dataclass

from app.schemas import IntelligenceKind


@dataclass(frozen=True)
class SubscriptionPreset:
    id: str
    name: str
    kind: IntelligenceKind
    keywords: tuple[str, ...]
    schedule: str
    description: str
    sources: tuple[str, ...]
    prompt: str


SUBSCRIPTION_PRESETS: tuple[SubscriptionPreset, ...] = (
    SubscriptionPreset(
        id="research-radar",
        name="研究前沿雷达",
        kind="paper",
        keywords=("LLM Agent", "科研智能", "RAG", "多模态", "DeepSeek", "MiniMax", "Qwen", "Kimi", "豆包", "GPT", "Gemini", "Claude", "Grok"),
        schedule="0 8 * * *",
        description="论文、预印本和实验代码",
        sources=("arXiv", "Hugging Face Papers", "OpenReview", "官方研究博客"),
        prompt=(
            "检索过去24小时内与大模型、Agent、科研智能、RAG和多模态相关的重要研究。"
            "必须显式关注国模 DeepSeek、MiniMax、Qwen/通义千问、Kimi、豆包，以及海外 GPT、Gemini、Claude、Grok 的新模型、技术报告、论文、能力评测和安全研究。"
            "优先查看arXiv、Hugging Face Papers、OpenReview以及DeepSeek、MiniMax、阿里通义、月之暗面、字节Seed、Google DeepMind、OpenAI、"
            "Anthropic、xAI、Meta AI、Microsoft Research、NVIDIA Research等官方研究博客。"
            "只保留有明确方法、实验结果或公开代码的内容；预印本必须明确标注尚未同行评审。"
            "每条输出标题、核心问题、方法、实验结论、局限、代码链接、原始论文链接、"
            "关键词、重要程度和推荐理由。必须使用原始来源链接，重复论文只保留一条。"
        ),
    ),
    SubscriptionPreset(
        id="engineering-radar",
        name="工程进展雷达",
        kind="news",
        keywords=("AI工程", "开源模型", "推理", "Agent框架", "DeepSeek", "MiniMax", "Qwen", "Kimi", "豆包", "GPT", "Gemini", "Claude", "Grok"),
        schedule="0 */6 * * *",
        description="开源项目、版本发布和工程实践",
        sources=("GitHub Releases", "Hacker News", "InfoQ", "IEEE Spectrum", "官方工程博客"),
        prompt=(
            "检索过去24小时内AI工程、开源模型、推理服务、Agent框架和开发者工具的重要进展。"
            "必须显式检查 DeepSeek、MiniMax、Qwen/通义千问、Kimi、豆包，以及 GPT、Gemini、Claude、Grok 相关的模型发布、API变化、推理优化、价格变化、上下文能力和开发者工具。"
            "优先查看GitHub官方Release或仓库公告、DeepSeek、MiniMax、阿里通义、月之暗面、字节Seed、Google、OpenAI、Anthropic、xAI官方工程博客，"
            "以及Hacker News、InfoQ、IEEE Spectrum。"
            "只保留能核验的版本发布、性能变化、公开代码、部署方式或工程实践；不要把营销口号当作技术结论。"
            "每条输出标题、变化内容、适用场景、性能或限制、代码/文档链接、原始来源、关键词、"
            "重要程度和推荐理由。相同项目的重复报道合并，必须保留最接近一手来源的链接。"
        ),
    ),
    SubscriptionPreset(
        id="people-insights",
        name="大佬分享雷达",
        kind="news",
        keywords=("AI研究者", "技术访谈", "技术演讲", "产业判断"),
        schedule="0 9 * * sat",
        description="访谈、演讲和一手观点",
        sources=("Lex Fridman", "Dwarkesh Podcast", "Latent Space", "Import AI", "官方演讲"),
        prompt=(
            "整理过去7天AI、计算机科学和技术产业中值得长期关注的访谈、演讲、播客或长文分享。"
            "优先查看Lex Fridman、Dwarkesh Podcast、Latent Space、Import AI以及研究机构或公司的官方演讲。"
            "每条输出分享者、主题、核心观点、支持该观点的事实或原话出处、可能影响、局限、"
            "原始视频/文章链接、发布时间、关键词、重要程度和推荐理由。区分事实、分享者观点和你的推断，"
            "不要把二手评论当作分享者原意。相同单集或文章只保留一条。"
        ),
    ),
    SubscriptionPreset(
        id="job-radar",
        name="AI岗位雷达",
        kind="job",
        keywords=("AI工程师", "机器学习", "推理部署", "Agent", "央国企", "军工研究所", "科研院所"),
        schedule="0 9 * * 1-5",
        description="多招聘平台和公司官网的AI岗位与薪资",
        sources=("牛客", "BOSS直聘", "猎聘", "拉勾", "LinkedIn", "Indeed", "公司招聘官网"),
        prompt=(
            "检索过去24小时内仍有效的AI、机器学习、Agent、推理部署、AI Infra，以及央国企、军工研究所、科学院和军事科研院所中的相关岗位。"
            "排除售后服务、人工客服、游戏策划、游戏开发、硬件工程和前端开发岗位。保留智能客服相关的算法与软件研发岗位。"
            "只收录应届、校招、实习或经验不限的岗位；明确要求1年以上、3-5年或5年以上经验的岗位排除。"
            "分别检索牛客、BOSS直聘、猎聘、拉勾、LinkedIn、Indeed以及公司官方招聘页；"
            "优先使用公开可访问的原始JD页面，禁止猜测或补齐页面没有给出的薪资。"
            "每条必须输出公司、岗位、地点、薪资原文、经验要求、学历要求、用工类型、技术栈、福利、"
            "岗位职责、任职要求、发布时间或更新时间、原始JD链接和来源平台；jobDetails.salary未公开时填null，正文写‘未披露’，远程或地点不明确要明确标注。"
            "同一岗位跨平台重复时合并，保留公司官方页面或信息最完整的一条，并说明去重依据。"
        ),
    ),
)

_PRESETS_BY_ID = {preset.id: preset for preset in SUBSCRIPTION_PRESETS}


def get_subscription_preset(preset_id: str) -> SubscriptionPreset | None:
    return _PRESETS_BY_ID.get(preset_id)
