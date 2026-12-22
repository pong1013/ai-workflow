# AI Workflow 架構複習指南

想知道「這個專案要跑哪些測試」，看 **AGENTS.md**。想知道「測試通過後要停在哪裡」，看 **Workflow Controller**。兩個流程都需要的驗證、審查與 Git 操作，由 **Shared Harness** 提供。

> 這份文件記錄 Q1～Q26 的決策與目前交付的實作。安裝、設定與執行方式請看[README](../README.md)。本地驗證與尚待取得的真實執行證據請看[整合矩陣](../evals/integration-matrix.md)。

## 用一個修復案例理解分工

假設你從 Home Repo 請 Agent 修正 `local-k3s` 的安裝腳本。以下是實作對應的操作流程。

1. **找到專案。** 從 Home Repo 的 `AGENTS.md` 找到路徑，核對目標 Git remote，再讀取該專案自己的指令。從專案直接啟動時，使用目前的 Repo。
2. **確認怎麼驗收。** 讀取目標的 `AGENTS.md`（舊格式則一併讀取 Project Contract），確認哪些檢查涵蓋這次修改。若文件列出的測試已被移除，先釐清替代驗證方式。
3. **決定流程。** `$fast-workflow` 的執行計畫列出修復範圍、驗收條件與本地提交。完整流程則會在目標專案的 GitHub 建立經核准的規格與票單。
4. **並行實作與測試。** Implementation Agent 修改腳本，Quality Agent 獨立設計驗收測試。兩者分開寫入，完成後再一起驗證實際變更。
5. **依核准範圍交付。** 驗證與審查通過後，由 Controller 處理提交。`$fast-workflow` 停在本地 commit。完整流程在第一張票整合後經核准開 Draft PR，最終通過 Delivery Gate 才轉為可審查。

兩條流程都要遵守同一份專案限制。若專案禁止直接在預設分支提交，選擇 `$fast-workflow` 也不能跳過這條規則。

## 哪些資訊該放在哪裡？

| 位置 | 記錄內容 | 例子 |
|---|---|---|
| AI Workflow Repo | 可重用的流程、Skills、驗證規則與設計決策 | 哪些操作需要核准、如何檢查測試結果 |
| Home Repo | 專案位置、共用 Skills、跨專案規範與知識 | 每個專案的用途、本地路徑與 clone URL |
| Target Repo | 該專案的程式碼、測試、知識與交付限制 | 安裝腳本的位置、完整驗證指令、自己的 Issue Tracker |

### 專案文件速查

| 要回答的問題 | 先看哪裡 |
|---|---|
| Agent 在這個專案要遵守什麼規則？ | [AGENTS.md](../AGENTS.md) |
| 怎麼確認工作已完成？有哪些安全限制？ | [AGENTS.md](../AGENTS.md) |
| 規格和票單應該放在哪個 GitHub Repo？ | [Issue Tracker 設定](agents/issue-tracker.md) |
| 領域文件放在哪裡？ | [Domain Docs 設定](agents/domain.md) |
| 某個術語在這個專案代表什麼？ | `CONTEXT.md`，多領域專案從 `CONTEXT-MAP.md` 尋找 |
| 重要決策當初有什麼取捨？ | 架構決策紀錄（ADR），例如[為何在交付前核對設定變更](adr/0001-reconcile-workflow-configuration.md) |

領域知識（Domain Knowledge）涵蓋術語和業務規則。例如「Ready」是否要求連續穩定一段時間，應查專案自己的定義。ADR 則可解釋為什麼選定這條規則。等有確定的內容再建立文件。

讓入口文件保持簡短，按任務讀取相關文件。修一個安裝腳本時，通常只需該專案的規則、驗證指令和相關程式碼。這能減少重複探索，實際 token 節省幅度仍需量測。

## Setup 和日常執行的差別

安裝讓 Codex 找得到 Skills。Setup 將專案資訊保存下來，讓多個 Workflow 重用。同一個專案只需在 `AGENTS.md` 維護自己的專案規範，各專案仍可使用不同的測試指令。

| 階段 | 既有版本 | 本次實作 |
|---|---|---|
| Setup | 設定目前 Repo 的 Tracker、領域文件位置與 Agent 指令 | 同一個 Setup Skill 支援 Home 與 Target Repo，並預覽完整的 `AGENTS.md` 規範，取得明確核准後才寫入 |
| 首次執行 | 缺少 Contract 時，由完整流程探索並另行取得寫入核准 | 所有 Workflow 都先檢查共用 Setup，確認設定與現況一致 |
| 驗證與交付 | 完整流程使用 Contract 的驗證與交付設定 | `AGENTS.md` 保留專案能力與限制，各 Controller 決定流程和交付終點 |

例如本 Repo 的完整驗證指令是 `make verify`。它能回答「要跑什麼」，不能授權 Agent 推送分支。測試是否真的通過，要看本次執行結果。

## Shared Harness 如何共用？

| 元件 | 職責 | 具體例子 |
|---|---|---|
| Controller | 管理狀態、核准範圍與下一步 | 決定是否可提交，或應退回修復 |
| Shared Harness | 提供可重用的執行機制與證據 | 核對工作區、協調 Agent、執行驗證、記錄重試與操作 Git |
| Skill | 提供特定工作的工程方法 | [需求訪談](../skills/grill-with-docs/SKILL.md)、[TDD](../skills/tdd/SKILL.md)、[程式碼審查](../skills/code-review/SKILL.md) |

**Gate** 是需要使用者作決定的節點。**Checkpoint** 保存進度，方便恢復工作。讀取舊的 Checkpoint 本身不會授予新的操作權限。

## 已確認的設計決策

| 題次 | 決策 |
|---|---|
| Q1 | 採用 [Matt Pocock 的 Home Repo Pattern](https://www.aihero.dev/the-home-repo-pattern)，共用知識集中，專案知識留在原 Repo。 |
| Q2 | 所有 Workflow 都要求 Setup，新增流程時重用既有設定。 |
| Q3 | Home Repo 與每個 Target Repo 各自執行同一個 `$setup-matt-pocock-skills`。這是本專案的選擇。 |
| Q4 | 保留 Standalone 模式，單一 Repo 完成 Setup 後即可獨立使用。 |
| Q5 | 原決策為每個 Repo 保留獨立的 Project Contract；v0.3.0 將其專案規範整合至 `AGENTS.md`。 |
| Q6 | 原決策為 Setup 時建立 Contract；新版 Setup 預覽 `AGENTS.md` 的變更並取得明確核准。 |
| Q7 | 一般規範依 Target Repo、Home Repo、Workflow 預設值的順序套用。安全限制須全部滿足，衝突時停止並詢問。 |
| Q8 | 抽出內部 Shared Harness，各 Controller 保有流程和授權決定權。 |
| Q9 | `$fast-workflow` 和完整流程共用 `$grill-with-docs`，依未決事項決定提問次數。 |
| Q10 | `$fast-workflow` 在 Grill 後以一次 Execution Gate 核准執行計畫，驗證與審查通過後停在一個本地 commit。 |
| Q11 | 完整流程沿用 `$ai-workflow`，快速流程命名為 `$fast-workflow`。 |
| Q12 | 兩個流程都由 Implementation Agent 和 Quality Agent 並行工作，Controller 負責分配寫入範圍與提交。 |
| Q13 | 兩個流程都只在有新證據或實質進展時自動重試，首次執行後最多重試 3 次。 |
| Q14 | 兩個流程都保存 Checkpoint，恢復工作時重新核對現況和授權。 |
| Q15 | 兩個流程都可跨 Repo 閱讀與釐清需求。只有 `$ai-workflow` 可在一次執行中修改多個 Repo。 |
| Q16 | 依每張 Issue 的影響範圍決定歸屬。單一專案放在該 Repo，跨專案放在 Home Repo。 |
| Q17 | 完整流程依相依關係排程，允許同一或不同 Repo 的 Ticket 並行。派工前檢查寫入衝突及平行數量上限。 |
| Q18 | 完整流程在每個需要修改的 Repo 各用一條 Integration Branch，集中該 Repo 的 Ticket 成果。 |
| Q19 | Controller 負責已核准的本地快轉整合。遇到衝突時才請 Merger Agent 分析與提出修復方案。 |
| Q20 | 依雙方修改意圖與已核准的需求處理衝突。證據不足、需要新決策或超出授權時進入 Exception Gate。 |
| Q21 | 完整流程採用 Early Draft PR，首次推送與開草稿需明確核准。快速流程仍停在本地提交。 |
| Q22 | 快速流程沿用 `$implement`。完整流程引入 `$implement-spec`，各 Ticket 的實作者直接使用 `$tdd`。 |
| Q23 | 每個 Feature 用一個 Session，由同一個 Controller 協調各 Repo。各 Repo 分別追蹤進度、審查與核准。 |
| Q24 | 各 Repo 可提前審查 Draft PR。跨專案整合驗證與最終審查通過後，才分別核准交付並轉為 Ready for Review。 |
| Q25 | Harness 依當下可用的 Agent 名額動態派工，每張 Ticket 同時啟動兩位 Worker，不設固定票數上限。 |
| Q26 | 既有專案先做唯讀相容性檢查。符合要求就沿用，只有缺失或不相容時才要求 Setup。 |

## Grill 和執行核准有什麼差別？

Grill 釐清預期行為。Agent 先查程式碼和文件，遇到影響結果的選擇才問，每輪只問一題。例如安裝腳本遇到已安裝的舊版本時，若規格沒有說明，應先確認要保留還是升級。若既有規格已明確要求保留，且沒有其他未決事項，Grill 可以零提問結束。

回答需求問題只會確定預期行為。即使 Grill 沒有提問，`$fast-workflow` 仍須取得執行核准，才能開始實作。

### `$fast-workflow` 的一次核准涵蓋哪些操作？

執行計畫列出目標 Repo、分支與工作區、修改範圍和驗收條件。核准後可依計畫建立指定分支與 worktree，並行實作與測試，在核准範圍內修復與重試。完整驗證與程式碼審查通過後，Controller 自動建立一個本地 commit。這次核准不涵蓋建立 GitHub Issues、push 或開 PR。

例如，已核准「保留舊版本」後，測試發現腳本仍然覆寫安裝目錄，可以直接修復。若修復需要刪除使用者的既有資料，就超出原定範圍，必須停下來進入 Exception Gate。遇到新的重大決策，或相同阻礙反覆發生且沒有新證據時，也要停止重試並詢問。

## 雙 Agent 如何並行？

`$ai-workflow` 依核准的規格與當前票單分工，`$fast-workflow` 依核准的執行計畫分工。Controller 先劃分可修改的檔案或區段，再同時啟動兩位 Agent。

- **Implementation Agent** 修改產品程式碼，必要時撰寫自己的單元測試。
- **Quality Agent** 根據驗收條件獨立設計整合或驗收測試。若測試必須寫在實作者負責的同一區段，就先提供測試設計或補丁，交由該區段的負責人套用。

例如，實作者修改安裝腳本時，Quality Agent 可同時準備舊版本的測試環境。兩方完成後，Quality Agent 在合併的變更上驗證舊版本是否保留，並以唯讀方式審查產品程式碼。自己撰寫的測試不能宣稱經過獨立審查。驗證與審查通過後，只有 Controller 可以提交。

## 失敗或中斷後怎麼繼續？

**重試（Retry）** 用來處理驗證或審查失敗。完整流程按每張 Ticket 計算，快速流程按整份 Execution Plan 計算。第一次執行加上最多 3 次自動重試，共最多 4 輪。相同問題再次出現且沒有新證據時提前停止。用完額度仍未通過時，Controller 透過 Exception Gate 列出各輪結果，請使用者決定下一步。

**恢復（Resume）** 用來接續中斷的工作。單一 Repo 在目標 Repo 的 `.agents/runs/<feature-id>.json` 保存進度。跨 Repo 的 Feature Run 將共用 checkpoint 放在 Home Repo，並保留各 repo 證據。這些進度記錄由 Git 忽略。共用資料包含階段、工作區基準、核准紀錄的來源、修改歷程和各輪驗證結果。完整流程另存 GitHub 規格與 Ticket 識別資訊，快速流程另存 Execution Plan。

例如，已重試兩次才中斷，恢復後仍只剩一次自動重試。Controller 先核對 Repo、分支、實際變更、驗證證據與核准來源。若無法確認授權，必須透過 Resume Gate 重新取得核准。

## 跨專案需求該選哪個流程？

先列出需要修改的 Repo。假設要調整 `statefulset-updater`，同時參考 `local-k3s` 的部署方式。

- 只需閱讀 `local-k3s` 的設定時，可以使用 `$fast-workflow`。修改與本地提交都限於 `statefulset-updater`。
- 若還要修改 `local-k3s` 的測試環境或執行跨專案整合測試，使用 `$ai-workflow`。完整流程可管理多個工作區，分別驗證、提交並交付各 Repo 的 PR。
- 快速流程若發現需要擴大範圍，先停下來說明原因，等使用者確認切換流程。原本的核准不涵蓋第二個 Repo。

## 跨專案的 Spec 和 Ticket 放在哪裡？

Matt Pocock 在[公開回覆](https://x.com/mattpocockuk/status/2120274646348030270)中說明，跨專案 Issue 放在 Home Repo。他的 [Home Repo 指南](https://www.aihero.dev/the-home-repo-pattern)也保留各專案自己的 Issue Tracker。本專案將這項原則分別套用到 Spec 和每一張 Ticket。多層 Home 採用經驗證的最小共同 Home 歸屬，例如從 Root Home 修改同一 Project Home 的 API 與前端時，跨 Repo 的 Issue 放在該 Project Home。

| 工作項目 | Issue 歸屬 | 判斷依據 |
|---|---|---|
| Spec：讓自動更新功能能在本地叢集完成驗收 | Home Repo | 定義兩個專案共同達成的結果 |
| Ticket：實作更新邏輯 | `statefulset-updater` | 只涉及更新程式 |
| Ticket：準備本地叢集測試環境 | `local-k3s` | 只涉及測試環境 |
| Ticket：驗證更新程式與叢集能協同運作 | Home Repo | 驗收需要兩個專案共同參與 |

即使 Spec 放在 Home Repo，子 Ticket 仍按各自的範圍判斷。Issue 的位置不會擴大工作區寫入權限。發布前要在相應的核准步驟列出每張 Issue 的目標 Repo 與內容。

## 哪些 Ticket 可以同時執行？

既有版本一次處理一張 Ticket。本次 `$ai-workflow` 參考 Matt Pocock 的 [implement-spec](https://www.aihero.dev/skills-implement-spec)，根據 Ticket 的相依關係決定哪些工作已經可以開始。每張 Ticket 使用獨立的 worktree，完成一張後就重新檢查有哪些工作解除阻塞。

[Matt 的排程方式](https://github.com/mattpocock/skills/blob/main/skills/engineering/implement-spec/SKILL.md) 讓解除阻塞的工作盡早開始。本專案還會先比對寫入範圍，兩張票若會改到同一段程式碼，就先排隊。對於可以安全並行的票，Harness 每有兩個空位就能再派一組 Implementation Agent 和 Quality Agent。名額釋出後重新檢查，不必等整批工作結束。

例如，執行環境共有 4 個名額，Controller 已占 1 個，剩下 3 個只能啟動 1 張票。若共有 5 個名額且只有 Controller 在執行，就能同時啟動 2 張票。其他執行中的 Agent 也會占用名額。

以上面的更新功能為例，實作更新邏輯和準備測試環境可以同時進行。整合驗證要等兩者都完成才能開始。

## Integration Branch 如何跨 Repo 運作？

Matt Pocock 的 [implement-spec](https://github.com/mattpocock/skills/blob/main/skills/engineering/implement-spec/SKILL.md) 讓每張 Ticket 從整合分支建立獨立分支與 worktree。各票完成後，整合分支提供一份可以一起驗證和審查的成果。

我們將這個模式套用到每個有檔案變更的 Repo。例如，同時修改更新程式和叢集環境時，`statefulset-updater` 和 `local-k3s` 各有一條整合分支。整合測試使用這兩條分支的成果。若 Home Repo 只用 GitHub Issue 追蹤規格，就不需要為它建立分支。

整合分支只供本次開發使用。建立或切換工作區仍需核准，交付仍需通過 Delivery Gate，流程不會自動合併 PR。`$fast-workflow` 直接在核准的工作分支完成一個本地提交，不額外建立整合分支。

### 誰負責整合？

Matt 的 [implement-spec 教學](https://www.aihero.dev/skills-implement-spec) 建議先在 Ticket 分支同步整合分支的最新進度。如果整合分支目前的提交已包含在通過驗證的 Ticket 歷史中，就能直接把整合分支推進到該提交。這稱為快轉（fast-forward），不需要額外的合併提交。

本專案由 Controller 在核准範圍內執行快轉。不能快轉可能只是其他 Ticket 已先完成，應先確認兩邊的差異。若有內容衝突，再請 Merger Agent 分析並提出修復方案。修復後須重新驗證與審查，Worker 不直接提交或更新整合分支。

Matt 在 [Skills v1.3 更新紀錄](https://www.aihero.dev/skills/skills-changelog-v13-implement-spec-pr-retro-and-glossary-md) 說明，衝突處理由 Harness 負責。這裡的 Merger Agent 是執行時分工，無需使用者另外呼叫解衝突的 Skill。

### 哪些衝突可以自動修復？

參考 Matt 已封存的[衝突處理指南](https://github.com/mattpocock/skills/blob/main/docs/engineering/resolving-merge-conflicts.md)，Merger Agent 先追溯兩邊的 commit、PR、Issue 與驗收條件，確認各自想保留的行為，再提出修復方案。

- 在核准的寫入範圍內，雙方意圖相容時保留兩者。若意圖互斥，只有已核准的規格能明確決定結果時才自動修復。
- 例如兩張票分別將逾時設為 30 秒和 60 秒，若驗收條件已明訂 60 秒，就依此修復。若尚未決定逾時長度，進入 Exception Gate，列出選項及其影響。
- 無法確認原始意圖、需要新的架構或產品決策，或會碰到未授權的使用者修改時，停止並詢問。每次修復都要記錄取捨、重新驗證與審查，再由 Controller 處理提交及整合。

## 兩個流程如何實作與交付？

Matt 的 [implement](https://www.aihero.dev/skills-implement) 處理單一已決定的工作，[implement-spec](https://www.aihero.dev/skills-implement-spec) 則協調整份規格的票單、相依關係、worktree 和整合分支。本專案同時打包[改編版 implement](../skills/implement/SKILL.md)與[改編版 implement-spec](../skills/implement-spec/SKILL.md)，由 Implementation Agent 實作、Quality Agent 獨立審查，Controller 負責提交。
兩條路徑遵循 Matt 的 [implement-spec 原始分工](https://github.com/mattpocock/skills/blob/main/skills/engineering/implement-spec/SKILL.md)。兩者共用測試方法，完整流程不再為每張 Ticket 額外呼叫 `$implement`。

| 入口 | 工作依據 | 實作方式 |
|---|---|---|
| `$fast-workflow` | 已核准的 Execution Plan | 由 `$implement` 處理單一任務，搭配 `$tdd`。 |
| `$ai-workflow` | 已核准的 Spec 與 Tickets | 以 `$implement-spec` 規劃排程，Controller 派工，各 Ticket 的 Implementation Agent 直接呼叫 `$tdd`。 |

兩條路徑都保留 Quality Agent 的獨立審查，以及 Controller 對狀態、提交和交付的控制權。


- `$fast-workflow` 以核准的執行計畫為單位，在本地完成一個 commit，不推送、不開 PR。
- `$ai-workflow` 在第一張 Ticket 整合後，透過 Draft PR Gate 核准首次推送及草稿內容。全功能驗證與審查通過後，再透過 Delivery Gate 核准最後推送、更新 PR 與轉為 Ready for Review。開草稿不代表授權後續所有推送或合併。

## 同一個 Session 可以先看後端嗎？

設計與本地驗證支援這個操作。`$ai-workflow` 沿用 Matt 的[單一 Session 協調模式](https://www.aihero.dev/skills-implement-spec)，再加入各 Repo 獨立的進度與核准紀錄。前後端共用一次 Grill 和一份規格，不另外建立兩個對話。

以 OAuth 登入為例，當後端 API 已通過測試、前端還在做登入頁時，可以先看後端的差異並回饋。若只需調整後端記錄格式，前端可以繼續。若要變更共用的 API 回應欄位，Controller 必須先找出受影響的 Ticket，暫停相關工作並確認變更。後端的核准不涵蓋前端。

在 [Codex Review 面板](https://developers.openai.com/codex/app/review)中，專案需包含對應的 Git 工作目錄，才能切換 Repo 並選 Branch 查看該分支的差異。Last turn 顯示最近一輪跨 Repo 的更動。

單一 Session 仍有並行容量限制。兩張 Ticket 同時實作需要一個 Controller 和四個 Worker。容量不足時排隊。等待人工核准期間其他工作能否持續執行，仍需實機驗證。

### 提前看完後端，何時可以交付？

Matt 的 [implement-spec](https://www.aihero.dev/skills-implement-spec) 會提早開草稿，最後審查整合成果再將 PR 轉為 Ready for Review。我們把這個順序延伸到跨 Repo 的功能。

1. 後端先完成時，可以先看 Draft PR、提供回饋並驗證修正。前端能繼續處理不受影響的工作。
2. 前後端都完成後，以各自的整合分支版本共同驗證登入流程，再做最終審查。若修復改動已審查的版本，重新審查受影響的 Repo 並重跑相關驗證。
3. 驗證與審查通過後，逐一取得各 Repo 的 Delivery Gate 核准，才執行已核准的最終推送及 PR 更新。提前看過草稿不代表同意交付，任何一方也不能代替另一方核准。

## 更新 Skills 之後要重新 Setup 嗎？

兩個流程都要求專案完成 Setup。更新 Skills 後，先檢查目前 Repo 的指令、Tracker 與 Git remote 是否一致、領域文件指引是否存在，以及 `AGENTS.md` 是否仍能提供必要的驗證方式與安全限制。相容的舊 Project Contract 仍可讀取。從 Home Repo 啟動時，也要核對選定的目標專案。

- **既有設定相容**。直接沿用，不改寫檔案、不重問已確認的選項。僅新增流程且既有設定足夠時，也不必重新執行 Setup。
- **缺少必要資訊**。例如舊專案已有 Tracker 和領域文件指引，但 `AGENTS.md` 與舊格式都缺少完整驗證指令。先指出缺口，再由使用者明確執行 `$setup-matt-pocock-skills`，只預覽必要差異。取得相應核准後才寫入，保留自訂內容。
- **設定彼此矛盾**。例如 Git remote 已指向另一個 Repo，先釐清目標，避免誤發 Issue。既有執行紀錄仍需獨立驗證，不因設定相容而自動取得授權。

[Matt 的 Setup 教學](https://www.aihero.dev/skills-setup-matt-pocock-skills) 說明一次設定與按需重跑的使用方式。專案規範的相容性檢查與舊 Project Contract 的遷移是本專案的延伸設計。

## 本次驗證的證據與界線

`make verify` 驗證流程模型、權限、Git/設定及負向測試。本地 staged-install 與 disposable Git fixture 證明對應操作邊界。這些測試與外部 Codex Session、GitHub 實際發布、PR 操作驗證分開記錄。完整狀態見[整合矩陣](../evals/integration-matrix.md)。

當多個已接受的 Ticket 改變了前一個提交的行號，Controller 保存每個提交相對父提交的精確 hunk hashes。乾淨的起始與目前工作區可以使用[提交歷史證據](configuration-reconciliation.md#commit-relative-evidence-for-integrated-tickets)證明連續 Git 歷史、核准、驗收與變更紀錄相符。
