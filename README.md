# Arxiv

每天抓取 arXiv，并生成面向 world model / video generation 的中文阅读优先级。

## 查看样例

直接用浏览器打开 `reading.html`，无需安装依赖或启动服务。初始样例包含 **2026-11-30、2026-12-01、2026-12-07** 三个归档日，合计 917 篇输入，每天最多 10 篇入榜、5 篇精读。

这不是连续三天。归档中间有空文件和缺档，不能据此认为 arXiv 那些天没有论文。11 月 30 日和 12 月 1 日保留对话筛选的摘要初评样例；12 月 7 日已通过 GitHub Actions 调用 Responses API 完整实跑。每篇卡片分别标明判断依据和机构来源；本项目未复现作者实验。

页面支持日期、topic、仅大厂、仅精读筛选。大厂是加分项，特别相关的其他论文也会保留。公司名单和 topic 在 `reading_profile.json`；高校与大厂合作算参与，仅采用或引用大厂模型不算。

## GitHub Actions：配置一次，以后自动

抓取与 **Rank Daily Papers** 均已启用自动运行：抓取成功后生成阅读榜，另有每天 14:30 UTC 的兜底检查。已生成日期默认跳过，避免重复消耗额度。

1. 符合条件的 Pro 订阅可先在 ChatGPT **Settings → Billing** 领取 API credits，关联自己拥有的 API 组织。官方说明目前 $100 Pro 对应每月 $100 API credits；订阅需付费满 7 天，首次按剩余周期折算，未用额度到期失效，以账户实际资格为准：[API credits for ChatGPT subscribers](https://developers.openai.com/api/docs/guides/chatgpt-api-credits)。
2. 为收到赠送额度的组织创建 project API key。在 GitHub 仓库 **Settings → Secrets and variables → Actions → Secrets** 添加 `OPENAI_API_KEY`；已有的 `GPT_KEY` 也支持。不要把 key 写入仓库或聊天。
3. 可在 **Actions → Rank Daily Papers → Run workflow** 手动补跑。默认保留已有排名；勾选 `rerank` 会重新调用 API 并替换已有结果。
4. 后续不用每天点击。如需暂停，在同一设置页的 **Variables** 添加 `ENABLE_AI_RANKING=false`；设为 `true` 或删除该 variable 可恢复。默认模型是 `gpt-6.2-sol`，可用 `OPENAI_MODEL` variable 修改为账户支持的模型。

启用后不用每天点击。输出会保存为 `reading_rankings/YYYY-MM-DD.json` 和独立的 `reading.html`；工作流同时上传 HTML/JSON artifact，页面入口在首页。

这里直接调用 Responses API，使用关联 API 组织的余额，符合条件的赠送额度可覆盖。它不会把 ChatGPT 网页登录态上传到公开仓库，也不使用 Codex 的 API-key 路径；官方注明 Pro 赠送的 API credits 不覆盖该 Codex 路径。用量取决于论文数量、模型和检索，不能先保证每月用量；每份 JSON 会保留 API token usage。账户余额不足会报错，不会生成伪排名。

## 本地运行

Python 3.10+，依赖 `requests`。运行时从环境读取 `OPENAI_API_KEY`，以收到 API credits 的组织的 project key 为准。

```bash
python -m pip install 'requests==2.*'
python rank_papers.py --latest-days 1 --dry-run
python rank_papers.py --latest-days 1
python rank_papers.py --dates 2026-12-07 --force
python rank_papers.py --render-only
python -m unittest discover -s tests -v
```

`--dry-run` 和 `--render-only` 不调用模型。生成时会分批筛查所有输入摘要，再让模型检索候选的作者单位和正文，输出带来源的中文榜单。原始标题、链接、日期从输入归档合并，模型不能另编论文 ID；同日多个版本去重，先前日期已经推荐过的 arXiv ID 不重复入榜。机构未知就保留未知，精读数上限由代码验证。网络结果和机构摘录仍可能有模型误判，可点击每张卡片的来源复核。

抓取默认覆盖 `cs.CV / cs.MM / cs.AI / cs.LG / cs.RO`，无 physics 或 TTT 关键词门槛。新增分类只影响后续抓取，不代表历史归档已完整补齐。
