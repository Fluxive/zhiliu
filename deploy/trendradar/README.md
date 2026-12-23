知流使用独立的[TrendRadar](https://github.com/sansan0/TrendRadar)进程采集RSS，数据库保留7天。由知流完成订阅筛选和微信投递。仅在首次安装时执行以下命令，需要Docker、Python 3和PyYAML。

```bash
git clone https://github.com/sansan0/TrendRadar.git /opt/zhiliu-trendradar
cd /opt/zhiliu-trendradar
git checkout --detach 93c400e791d70cade2d1be46f4f9aace9e6efac2
docker run --rm -v "$PWD:/app" -w /app ghcr.io/astral-sh/uv:python3.13-bookworm-slim uv sync --frozen --no-dev
python3 /opt/zhiliu/deploy/trendradar/configure.py
install -m644 /opt/zhiliu/deploy/trendradar/zhiliu-radar.* /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now zhiliu-radar.timer
systemctl start zhiliu-radar.service
```

每小时35分刷新。修改configure.py后在上游目录重新运行配置脚本。查看投递给知流的候选数量可用journalctl -u zhiliu-radar.service。停用时执行systemctl disable --now zhiliu-radar.timer，最后一份缓存6小时后自动失效。
