import yaml
from pathlib import Path
cfg = yaml.safe_load(Path("config/config.yaml").read_text())
for key in ("platforms", "notification", "ai_analysis", "ai_translation", "web_search"):
    cfg[key]["enabled"] = False
cfg["app"]["show_version_update"] = False
cfg["storage"]["local"]["retention_days"] = 7
cfg["storage"]["formats"]["html"] = False
cfg["rss"]["feeds"] = [
    {"id": key, "name": name, "url": url}
    for key, name, url in [
        ("arxiv", "arXiv cs.AI", "https://rss.arxiv.org/rss/cs.AI"),
        ("arxiv-lg", "arXiv cs.LG", "https://rss.arxiv.org/rss/cs.LG"),
        ("arxiv-cl", "arXiv cs.CL", "https://rss.arxiv.org/rss/cs.CL"),
        ("arxiv-dc", "arXiv cs.DC", "https://rss.arxiv.org/rss/cs.DC"),
        ("hf", "Hugging Face", "https://huggingface.co/blog/feed.xml"),
        ("github", "GitHub Engineering", "https://github.blog/engineering/feed/"),
        ("vllm", "vLLM Releases", "https://github.com/vllm-project/vllm/releases.atom"),
        ("sglang", "SGLang Releases", "https://github.com/sgl-project/sglang/releases.atom"),
        ("pytorch", "PyTorch Blog", "https://pytorch.org/blog/feed.xml"),
        ("nvidia", "NVIDIA Technical Blog", "https://developer.nvidia.com/blog/feed/"),
        ("openai", "OpenAI News", "https://openai.com/news/rss.xml"),
        ("google-ai", "Google AI Blog", "https://blog.google/technology/ai/rss/"),
        ("meta-ai", "Meta AI Updates", "https://github.com/meta-llama/llama-models/commits/main.atom"),
        ("meta-eng", "Meta Engineering", "https://engineering.fb.com/feed/"),
        ("microsoft-research", "Microsoft Research", "https://www.microsoft.com/en-us/research/feed/"),
        ("seed", "字节 Seed Updates", "https://github.com/ByteDance-Seed/Seed-Thinking-v1.5/commits/main.atom"),
        ("doubao", "字节模型工程 Updates", "https://github.com/volcengine/verl/commits/main.atom"),
        ("claude-code", "Claude Code Releases", "https://github.com/anthropics/claude-code/releases.atom"),
        ("deepmind", "Google DeepMind Blog", "https://deepmind.google/blog/rss.xml"),
        ("deepseek", "DeepSeek Updates", "https://github.com/deepseek-ai/DeepSeek-V3.2/commits/main.atom"),
        ("qwen", "Qwen Updates", "https://github.com/QwenLM/Qwen3/commits/main.atom"),
        ("minimax", "MiniMax Updates", "https://github.com/MiniMax-AI/MiniMax-01/commits/main.atom"),
        ("hn", "Hacker News", "https://hnrss.org/frontpage"),
        ("simon", "Simon Willison", "https://simonwillison.net/atom/everything/"),
        ("lilian", "Lilian Weng", "https://lilianweng.github.io/index.xml"),
    ]
]
Path("config/zhiliu.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))
