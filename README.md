# we-mp-rss 图文导出到 Word

这个项目提供一个可直接部署到阿里云 ECS/轻量应用服务器的脚本：

- 定时从 **we-mp-rss** 的 RSS 订阅拉取公众号图文
- 将正文（包含图片）导出为 **Word (.docx)**
- 生成 Word 文件，存储在服务器本地，便于每天定时下载

> 说明：脚本默认使用 RSS 中的 `content:encoded` 字段（we-mp-rss 会提供完整图文 HTML）。

## 1. 准备环境

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 2. 配置

复制配置模板并修改：

```bash
cp config.example.yaml config.yaml
```

`config.yaml` 关键字段：

- `rss_url`: we-mp-rss 生成的 RSS 地址
- `output_dir`: 本地导出目录（建议 `/data/wechat_exports`）
- `keep_days`: 保留天数，超期自动清理

## 3. 执行导出

```bash
python export_wechat_to_docx.py --config config.yaml
```

每篇图文会生成一个 `.docx` 文件，并保留图片。

## 4. 定时执行（推荐）

使用 `cron`：

```bash
crontab -e
```

示例（每天凌晨 1:30 执行）：

```
30 1 * * * /usr/bin/bash -lc 'cd /workspace/AI && source .venv/bin/activate && python export_wechat_to_docx.py --config config.yaml >> /var/log/wechat_export.log 2>&1'
```

## 5. 结果下载

- 直接从 ECS 文件夹下载即可。

## 6. 注意事项

- 脚本会在 `state.json` 中记录已处理的文章，避免重复导出。
- 图片会被下载到本地临时目录并写入 Word。
- 如遇 RSS 无 `content:encoded`，脚本会尝试用 `summary` 字段。

## 7. 快速排查

- RSS 无内容：检查 `rss_url` 是否可访问
- 图片无法下载：检查服务器是否能访问公众号 CDN
- 下载失败：检查服务器磁盘空间与权限
