# 電腦 ↔ iPad 鍵鼠共享 — 設計文件

日期：2026-12-09
狀態：草稿，待使用者確認

## 1. 目的與動機

使用者的 USB 鍵盤、滑鼠接在 Windows 電腦上，希望同一組鍵鼠也能直接操作 iPad（iPadOS 本身的 App），
感覺像雙螢幕：滑鼠推出螢幕邊緣就到 iPad，按熱鍵回到電腦。

使用方式：**要用時才手動打開程式，用完關掉**（不常駐、不開機自啟）。

## 2. 已驗證的技術基礎（spike 結果）

- iPadOS 不允許 App 注入輸入，唯一管道是讓 iPad 以為連上了一個藍牙鍵盤/滑鼠（BLE HID over GATT, HOGP）。
- 這台電腦（Intel Wireless Bluetooth）在 Windows 11 下 **可以** 用 WinRT `GattServiceProvider` 發佈 HID 服務 `0x1812` 並廣播。
- `ble_hid_prototype.py` 已實測：iPad 配對成功，游標移動、鍵盤打字皆正常。不需要任何額外硬體。
- 前提：Windows 藍牙必須開啟（關閉時 API 回 `RADIO_NOT_AVAILABLE`）。

## 3. 目標

1. 程式開啟後，Windows 對 iPad 扮演 BLE 鍵盤+滑鼠，iPad 可配對並在之後自動重連。
2. 兩種模式：
   - **電腦模式**：鍵鼠正常操作 Windows，什麼都不攔截。
   - **iPad 模式**：攔截所有鍵鼠輸入（不讓 Windows 收到），轉送給 iPad。
3. 切換：
   - 電腦 → iPad：滑鼠推出設定的螢幕邊緣（預設右邊）。
   - iPad → 電腦：按設定的熱鍵（預設 `Ctrl+Alt+←`）。
4. 小視窗 GUI（tkinter）：連線狀態、目前操作對象、總開關、邊緣選擇、熱鍵設定、iPad 游標速度倍率。設定自動存檔，下次開啟沿用。
5. 關閉視窗 = 結束程式（停止廣播、解除所有攔截）。

## 4. 非目標（這版不做）

- 電腦與 iPad 之間的剪貼簿、拖放檔案。
- 從 iPad 推邊緣回電腦（iPad 游標位置無法得知，只用熱鍵）。
- 系統匣、開機自啟、背景常駐。
- 多台 iPad / 多台裝置。
- 媒體鍵、音量鍵、亮度鍵等消費性按鍵（可列為之後擴充）。

## 5. 反目標（即使「能動」也算失敗的情況）

- **使用者被鎖在 iPad 模式、電腦無法操作**。這是最嚴重的失敗。必須保證：
  - 熱鍵在 iPad 模式下永遠有效；
  - iPad 斷線時自動回到電腦模式；
  - 程式結束或例外崩潰時，攔截一定解除（hook 隨程序消失，但要確保不會卡在「Windows 已收不到輸入但程式沒反應」的狀態，例如 hook 執行緒卡住）。
- 切換後按鍵「卡住」（某個鍵在 iPad 或 Windows 那邊一直被當成按著）。
- 在電腦模式下拖慢正常鍵鼠操作（hook 回呼必須極快）。

## 6. 限制

- 語言：Python（已安裝 3.10 / 3.11）；GUI 用內建 tkinter；BLE 用 `winrt-*` 套件（已驗證可用）。
- 攔截輸入用 Windows 低階 hook（`WH_KEYBOARD_LL`、`WH_MOUSE_LL`，ctypes）。`Ctrl+Alt+Del` 等安全序列無法攔截，屬已知限制。
- 以系統管理員權限執行的視窗在前景時，一般權限程式的 hook 收不到其輸入（UIPI）。屬已知限制，文件說明即可。
- Windows 藍牙要開著；程式啟動時若關閉，GUI 顯示提示。

## 7. 方案比較

| 方案 | 取捨 | 結果 |
|---|---|---|
| **A. tkinter 小視窗** | 開啟即見狀態，設定在同一處，內建無依賴 | **使用者選擇** |
| B. 終端機 + 設定檔 | 最簡單，但改設定要編輯文字檔並重開 | 不採用 |
| C. 系統匣 + 設定視窗 | 精緻，但適合常駐；使用者是「用時才開」 | 不採用 |

底層連線方案（之前討論過）：ESP32 硬體橋接 / Android 手機橋接 / Windows 直接當 BLE HID。
使用者不想買硬體；實測證明 Windows 直接當 BLE HID 可行 → **採用 Windows 直接 BLE HID**。

## 8. 使用者已決定的部分

- 純軟體，Windows 直接扮演 BLE HID。
- Python。
- 推邊緣去 iPad、熱鍵回電腦；邊緣與熱鍵可設定；要有總開關。
- 手動開啟的 tkinter 小視窗。

## 9. 設計（我的提議，使用者可修正）

### 9.1 架構（三個執行緒）

- **主執行緒：tkinter GUI**。
- **Hook 執行緒**：安裝 LL hook + Windows 訊息迴圈。回呼只做最少工作：判斷模式、決定是否攔截、把事件丟進佇列。
- **BLE 執行緒**：asyncio 事件迴圈，負責 GATT 服務、廣播、連線狀態、送出 HID report。

執行緒間以 thread-safe 佇列 / `call_soon_threadsafe` 溝通。GUI 透過輪詢（`after`）更新狀態。

### 9.2 模組劃分

- `hid_reports.py`：Report Map、鍵盤/滑鼠 report 打包（純函式，可單元測試）。
- `keymap.py`：Windows VK code → HID usage 對照（含左右修飾鍵；Win → GUI/Cmd，Alt → Option）。
- `ble_hid.py`：由 prototype 整理而成的 BLE HID 周邊（服務建立、廣播、訂閱狀態、送 report、斷線偵測）。
- `input_hook.py`：LL hook、攔截與事件轉換。
- `switcher.py`：模式狀態機（電腦/iPad）、邊緣偵測、熱鍵判斷（純邏輯，可單元測試）。
- `settings.py`：JSON 設定讀寫（存在程式資料夾的 `settings.json`）。
- `app.py`：GUI 與組裝，程式進入點。

### 9.3 模式與切換規則

- **總開關關閉**：不攔截、不切換（BLE 仍保持連線，方便隨時開啟）。
- **電腦 → iPad**：條件同時成立：總開關開、iPad 已連線且已訂閱、游標已在虛擬桌面（所有螢幕合起來）的設定邊緣、且仍往外推。
  切換時把 Windows 游標停在邊緣內側一點，避免回來時立刻又觸發。
- **iPad 模式中**：
  - 滑鼠：hook 回傳攔截；位移 = 事件座標 − 目前游標座標（游標不動，所以每次都是相對位移），乘上速度倍率後送 iPad。
  - 按鍵、按鈕、滾輪（含水平滾輪）全部轉送 iPad。
  - 熱鍵本身不轉送給 iPad。
- **iPad → 電腦**：按下熱鍵，或 iPad 斷線，或總開關被關掉（從熱鍵以外的途徑，例如斷線時）。
- **防卡鍵**：每次切換時，對 iPad 送出「全部放開」的鍵盤與滑鼠 report；切回電腦時，熱鍵的修飾鍵（Ctrl/Alt）放開事件要讓 Windows 收到，避免 Windows 以為 Ctrl 還按著。

### 9.4 HID 細節

- 鍵盤 report：沿用 prototype（Report ID 1，修飾鍵 + 6 鍵）。
- 滑鼠 report：X/Y 維持 8-bit（prototype 已在 iPad 驗證），大位移拆成多筆送出；
  新增 5 顆按鍵（含側鍵）與水平滾輪（AC Pan）。（實作時的決定：避開 16-bit 在 iPadOS 上未驗證的風險。）
- 送出頻率：滑鼠位移在 BLE 執行緒累加，約每 8–10 ms 送一筆，避免塞爆 BLE。

### 9.5 GUI

```
┌─ 鍵鼠共享 ────────────────┐
│ 狀態：● iPad 已連線        │   (未連線 / 等待配對 / 藍牙未開啟)
│ 目前操作：電腦             │   (電腦 / iPad)
│ [■ 啟用]  ← 總開關         │
│ 切到 iPad 的邊緣：[右 ▾]   │   (上/下/左/右)
│ 切回電腦熱鍵：[Ctrl+Alt+←] │   (點一下後按下新組合鍵)
│ iPad 游標速度：[──●──] 1.0 │   (0.2 – 3.0)
└────────────────────────────┘
```

### 9.6 預設設定

- 邊緣：右；熱鍵：`Ctrl+Alt+←`；速度：1.0；總開關：開。

## 10. 留給實作者決定

- Report Map 細節、滾輪縮放係數。
- 送出頻率與累加策略的確切數值。
- 熱鍵錄製 UI 的實作方式。
- 錯誤訊息文字、視窗外觀細節。
- 測試方式：純邏輯模組（report 打包、keymap、switcher 狀態機、settings）寫單元測試；hook 與 BLE 以實機手動測試（需使用者的 iPad）。

## 11. 風險與實測結果

- ✅ 重新開啟程式後 iPad 會自動重連（實測約 1 秒）。
- ✅ LL mouse hook 的座標不會被螢幕邊界截斷（游標在 3839 時 hook 收到 3845），所以能區分「碰到邊緣」和「往外推」；
  碰到捲軸不會誤切。
- ✅ 實測發現：熱鍵切回後游標若只放在邊緣內 40px，下一次（含加速的）移動就會又推出邊緣而彈回 iPad。
  修正：切回位置改為邊緣內 max(100px, 螢幕 5%)，且切回後 0.5 秒內不觸發邊緣切換。
- ✅ 延遲問題（使用者回報：滑鼠停了 iPad 游標還在動）：`notify_value_async` 在 Windows 把封包「排入佇列」
  就返回（約 0.85 ms），而連線間隔是 15 ms，程式每秒送 600 筆 → 在 Windows 藍牙堆疊裡積壓。
  修正：滑鼠位移/滾輪先累加，由獨立計時執行緒（perf_counter + timeBeginPeriod(1)）每個連線間隔送一筆；
  連線間隔在 iPad 連上時從 `BluetoothLEDevice.get_connection_parameters()` 讀取（實測 15 ms）。
  注意：不能用 asyncio 計時，Python 3.10/Windows 的 loop 時鐘是 GetTickCount64，解析度 15.6 ms。
  修正後實測：送出 67 筆/秒，停止後 6 ms 內不再送出。
- ✅ 手感問題（使用者回報：靈敏度太高、上下和左右速度不同）：原本 iPad 位移 = LL hook 座標差，
  已經過 Windows 指標加速（增強指標的準確性），iPad 再加速一次 → 雙重加速，速度隨手速劇烈變化。
  實測 Windows 端 X/Y 對稱；使用者關閉 Windows 加速後確認手感改善。
  修正：iPad 模式改用 Raw Input（WM_INPUT, RIDEV_INPUTSINK）的原始計數 × 速度倍率；LL hook 仍負責擋住游標。
  實測：LL hook 擋下的移動仍會產生 WM_INPUT，數值正確（注入 (70,-30) → 收到 (70,-30)），Windows 游標不動。
  速度下限改為 0.05（每格 0.05）；新增可設定的總開關熱鍵（預設 Ctrl+Alt+K）。
- ✅ Alt+Tab 切換（使用者要求：把 iPad 當成電腦的其中一個視窗）：建立一個 layered alpha=0 + WS_EX_TRANSPARENT
  的頂層視窗「iPad」（螢幕上看不到、點不到，但在 Alt+Tab 與工作列中，縮圖會畫出「iPad」）。
  - 被啟用（Alt+Tab / 工作列）→ 進入 iPad 模式；回來時游標回到原位置。
  - 推邊緣進入時也把它設為前景（AttachThreadInput + SetForegroundWindow），讓 Alt+Tab 回到原本的視窗。
  - iPad 模式按 Alt(+Shift)+Tab → 回到電腦，並注入（帶 dwExtraInfo 標記、hook 放行）Alt↓ Tab↓↑ 讓 Windows
    接手 Alt+Tab；Alt 已放開則注入完整一次快速 Alt+Tab；計時器檢查避免 Alt 卡住。
  - 熱鍵/斷線/關總開關回到電腦 → 焦點還給最近的可見前景視窗（EVENT_SYSTEM_FOREGROUND 追蹤）。
  - 只有已連線且總開關開時才顯示。實測：Alt+Tab 進出、按住/快速 Alt+Tab、推邊緣+熱鍵、Alt 未卡住。
- 遊戲或特定程式使用 Raw Input 時，LL hook 攔截是否足夠（一般桌面使用足夠）。
- 待使用者實機確認：iPad 模式下打字、Cmd（Win 鍵）快捷鍵、滾輪方向、速度手感。
