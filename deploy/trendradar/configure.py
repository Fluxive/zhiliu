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
        ("hf", "Hugging Face", "https://huggingface.co/blog/feed.xml"),
        ("github", "GitHub Engineering", "https://github.blog/engineering/feed/"),
        ("hn", "Hacker News", "https://hnrss.org/frontpage"),
        ("simon", "Simon Willison", "https://simonwillison.net/atom/everything/"),
        ("lilian", "Lilian Weng", "https://lilianweng.github.io/index.xml"),
    ]
]
Path("config/zhiliu.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))
