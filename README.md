# AI 學習嚮導（AI Learning Tutor Agent）

一個 **Web 應用形式嘅 AI 學習導師**，用 **DeepSeek** 做 LLM 後端，按 [AgentGuide](https://github.com/adongwanai/AgentGuide) 課程幫你系統學習 **AI Agent 開發**，全程繁體中文教學。

## 功能

| 功能 | 說明 |
|---|---|
| 🎓 導師問答 | 解釋概念、回答問題，內容以本地快取嘅 AgentGuide 課程為準（唔會作教材內容） |
| 📝 測驗 + 評分 | 出題（難度按你水平自動調整）→ 答題 → LLM-as-judge 評分 → 成績長期入庫 |
| 📈 學習計劃 + 進度 | 自動建立 roadmap（Stage 0-8）學習計劃，記錄完成狀態 |
| 🧭 實戰項目引導 | 頭 7 日最小 Agent 骨架 + 6 個項目藍圖（paper/travel/web-agent 等）逐步指引 |
| 🎯 長期水平追蹤 | 每個主題 0-5 級水平，由測驗成績綜合估算，記錄歷史趨勢，教學難度自適應 |
| 🔍 弱點分析 | 自動偵測低分 / 退步主題，建議溫習 |
| 🔎 項目評審 | 唯讀讀取你本地嘅 project，按 AgentGuide 7 大模組（Goal/State/Context/Tools/Loop/Guardrails/Eval）做結構化評估 + 思考問題 |
| 📄 進度報告匯出 | 一鍵生成 Markdown 進度報告（對應 AgentGuide Day 7 嘅簡歷表達練習） |

## 安裝

需要 Python 3.10+ 同一個 [DeepSeek API key](https://platform.deepseek.com)。

```bash
# 1. 建立虛擬環境 + 安裝依賴
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. 設定環境變數
cp .env.example .env
# 編輯 .env，填入 DEEPSEEK_API_KEY；可選設定 PROJECTS_DIR（項目評審用）

# 3. 同步 AgentGuide 課程到本地（約 118 份 .md 文件，只需要做一次）
python scripts/sync_curriculum.py

# 4. 啟動伺服器
uvicorn app.main:app --port 8000
```

開瀏覽器去 <http://127.0.0.1:8000> 就可以開始用。

## 測試同評測

```bash
# 單元測試（mock LLM，唔需要 API key，唔使上網）
pytest tests/ -q

# 對 eval_cases.jsonl（15 條教學+評審案例）跑真實通過率（需要 DEEPSEEK_API_KEY）
python scripts/run_eval.py --verbose
# 可以指定類別或數量：--category review / --limit 5 / --json
```

## 架構（對應 AgentGuide 7 大模組）

```
app/
├── config.py        # 環境設定（.env）
├── db.py            # SQLite：水平、測驗、進度、對話歷史、評審記錄（State）
├── curriculum.py    # 課程索引 + 檢索（繁體→簡體、同義詞擴展）
├── llm.py           # DeepSeek 客戶端：串流 function calling + JSON 模式
├── context.py       # 分層 Context builder：system → 水平摘要 → 課程證據 → 歷史（Context）
├── tools.py         # 工具註冊表：課程查閱、計劃、測驗、評審等 13 個工具（Tools）
├── agent.py         # ReAct agent loop：observe → think → act，最多 6 步（Loop）
├── levels.py        # 水平估算 + 弱點分析
├── quiz.py          # 出題（難度自適應）+ LLM-as-judge 評分
├── reviewer.py      # 項目評審（唯讀 + 路徑防護）
├── report.py        # 進度報告匯出
└── main.py          # FastAPI 路由 + SSE 串流（Guardrails：錯誤處理、唔執行用戶代碼）
static/              # 前端：對話 / 計劃進度 / 實戰項目 / 項目評審 四頁籤
tests/               # 35 個單元測試 + eval_cases.jsonl（Eval）
scripts/             # sync_curriculum.py / run_eval.py
```

## 項目評審點樣用

1. 喺 `.env` 設定 `PROJECTS_DIR` 指向你放 project 嘅目錄（例如 `/Users/你/Documents/GitHub`）
2. 重啟伺服器，去「項目評審」頁籤
3. 揀一個項目，agent 會讀取最多 15 個文字檔（README、主程式碼、測試、設定檔），輸出結構化報告：總評、做得好嘅地方、缺口、思考問題、下一步建議
4. 亦可以直接喺對話入面叫佢評審，或者貼一段 code 俾佢睇

**安全設計**：評審只係唯讀，有路徑穿越防護（只能讀 PROJECTS_DIR 內嘅檔案），絕對唔會執行你嘅代碼；二進制同過大檔案會自動跳過。

## MCP 整合（俾 DSH / Claude Code 等 MCP client 用）

學習嚮導已經包裝成 MCP server（`mcp_server.py`），任何 MCP client 都可以用佢嘅 12 個工具，例如：

- `tutor_chat` — 同學習嚮導對話（教學、出測驗、評審項目）
- `get_curriculum` / `get_learning_plan` / `update_plan_status` / `get_progress` / `get_skill_levels`
- `generate_quiz` / `grade_answer`
- `list_projects` / `review_project` / `export_progress_report` / `recommend_next`

```bash
# 直接跑（stdio transport）
.venv/bin/python mcp_server.py
```

**接 DSH（DeepSeek Harness）**：DSH 內置 MCP client（`@deepseek-ai/dsh-mcp-client`），喺
`~/.dsh/profiles/web/cordis.patch.yml` 加呢段，然後**重啟 DSH**：

```yaml
- id: mcp-learning-tutor
  name: '@deepseek-ai/dsh-mcp-client'
  config:
    serverName: learning-tutor
    transport: stdio
    command: <項目路徑>/.venv/bin/python
    args: ['<項目路徑>/mcp_server.py']
    cwd: <項目路徑>
    toolCallTimeoutMs: 180000
```

重啟後 DSH 就會見到 `mcp__learning-tutor__tutor_chat`、`mcp__learning-tutor__generate_quiz` 等工具。
注意：學習嚮導嘅教學對話同 DSH 對話係兩套獨立歷史（前者記錄喺 `data/agent.db`）。

## 限制

- 單用戶本機應用（localhost），冇登入認證
- 對話只保留最近 20 條訊息；課程內容以本地快取為準，AgentGuide 更新後要重跑 `sync_curriculum.py`
- 水平估算係啟發式（測驗成績 + 自評），唔係精確量度；隨測驗次數增加會越來越準
- 需要網絡連 DeepSeek API；斷網時對話會出錯，但已記錄嘅進度/測驗仍可查看

## 延伸方向

- 面試準備模式（用 `docs/04-interview` 出模擬面試題）
- 真串流對話（目前 SSE 有 status/tool 事件 + 打字動畫）
- 多用戶 / 雲端部署
