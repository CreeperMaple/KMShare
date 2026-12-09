**中文** | [English](README.en.md)

# 鍵鼠共享（KMShare）

用接在 Windows 電腦上的鍵盤滑鼠，同時操作平板或手機，像多一個螢幕一樣用 `Alt+Tab` 切換。不需要額外硬體：程式讓 Windows 透過藍牙扮演一組標準的「藍牙鍵盤+滑鼠」。

**支援的裝置：** iPad（已實測）。iPhone、Android 平板和手機也支援藍牙鍵盤滑鼠，理論上可用，但尚未實測；iPhone 需要先開啟「輔助觸控」才會出現游標。

<h2 align="center">
  <a href="https://github.com/CreeperMaple/KMShare/releases/latest/download/KMShare.exe">⬇ 下載 KMShare.exe</a>
</h2>
<p align="center">Windows 10 / 11 · 雙擊即可使用，不需要安裝 Python · <a href="https://github.com/CreeperMaple/KMShare/releases">所有版本</a></p>

> exe 沒有數位簽章，第一次打開若出現「Windows 已保護您的電腦」，按「其他資訊 → 仍要執行」。

## 使用

1. 打開 Windows 藍牙。
2. 雙擊下載的 `KMShare.exe`。也可以從原始碼執行 `KMShare.pyw`（需要 Python 3.10 和 `requirements.txt` 的套件）。
3. 第一次使用：在平板或手機的藍牙設定裡（iPad 是「設定 > 藍牙」）點選這台電腦的名稱配對。之後開程式就會自動連上。
4. 切到裝置：`Alt+Tab` 選以裝置名稱命名的視窗，例如「iPad」（就像切到其他視窗；工作列上也點得到），
   或滑鼠往設定的邊緣（預設右邊）推出螢幕。
5. 回到電腦：在裝置上按 `Alt+Tab`（接著就是 Windows 平常的 Alt+Tab，放開 Alt 回到上一個視窗），
   或按熱鍵（預設 `Ctrl+Alt+←`）。
6. 總開關熱鍵（預設 `Ctrl+Alt+K`）→ 隨時開/關整個功能（在裝置上關閉會直接回到電腦）。
7. 關閉視窗即結束。

視窗內可以設定：總開關、推邊緣切換（可整個關掉，或選上下左右哪一邊）、切回熱鍵、總開關熱鍵（點按鈕後按下新組合）、裝置游標速度（0.05–3.0）。設定存在 `settings.json`：從 exe 執行時在 `%APPDATA%\KMShare\`（紀錄檔 `kmshare.log` 也在這裡），從原始碼執行時在專案資料夾。

### 裝置游標速度
切到裝置後讀的是滑鼠「原始移動量」，不受 Windows 的「指標速度」和「增強指標的準確性」影響，
只會經過裝置自己的加速一次（跟滑鼠直接連裝置一樣）。速度 1.0 = 滑鼠直連裝置的速度；
也可以用 iPad「設定 > 輔助使用 > 指標控制 > 追蹤速度」調整。

## 對應與限制

- 介面有中文和英文，點右下角「使用說明」下方的 English / 中文 切換，立即生效；第一次打開時跟隨 Windows 的顯示語言。
- 視窗右下角的「使用說明」有配對步驟、日常操作和常見問題（內容會帶入實際的電腦名稱和熱鍵）；從沒連過裝置時，啟動會自動打開。
- 介面和 Alt+Tab 裡顯示的是連線裝置在藍牙裡的名稱（例如「小明的 iPad」），會記在 settings.json。
- Win 鍵 = iPad 的 Cmd，Alt = Option。iPad 的切換 App 是 `Win+Tab`（= Cmd+Tab）。
- Alt+Tab 裡的裝置視窗是透明、點不到的，只出現在 Alt+Tab 和工作列；裝置已連線且總開關開啟時才會出現。
- 裝置斷線、關掉總開關或關閉程式時，一定會自動回到電腦。
- `Ctrl+Alt+Del` 等系統保留組合鍵無法轉給裝置。
- 前景是「以系統管理員執行」的視窗時，可能攔不到輸入（Windows 權限限制）。
- 不支援剪貼簿互通、拖放檔案。
- 繪圖板、遠端桌面這類「絕對座標」的指標裝置無法控制裝置的游標（只支援一般滑鼠/觸控板的相對移動）。
- 錯誤紀錄：`kmshare.log`。

## 開發

### 打包成 exe

```
py -3.10 -m pip install pyinstaller
py -3.10 build_exe.py
```

產生 `dist\KMShare.exe`（單一檔案、不開主控台視窗）。程式圖示由 `assets\make_icon.py` 畫出 `assets\kmshare.ico`。

```
python -m pip install -r requirements.txt   # 用 Python 3.10（KMShare.pyw 指定 3.10）
python -m pytest tests
```

- `kmshare/switcher.py`：切換狀態機（純邏輯，有測試）
- `kmshare/winhook.py`：Windows 低階 hook、螢幕幾何
- `kmshare/ble_hid.py`：BLE HID 周邊與 report 發送
- `kmshare/ipad_window.py`：Alt+Tab 裡的裝置視窗、焦點交接
- `kmshare/app.py`：tkinter 視窗
- `kmshare/i18n.py`：介面的中英文文字
- `spikes/`：一開始的可行性測試（可刪）
- 設計文件：`docs/specs/2026-12-09-pc-ipad-input-sharing-design.md`

## 作者的其他作品

### [Cube Arcade](https://cubearcade.net)

Minecraft 基岩版、Java 版的開房連線與玩家社群平台，提供 Windows 和 Android 版；iPhone、iPad 可以把網站加入主畫面使用。
→ [官網](https://cubearcade.net) · [下載](https://github.com/CreeperMaple/cubearcade-releases)

## 授權

[MIT](LICENSE)：可以自由使用、修改和再發布，請保留版權聲明。程式照現狀提供，不附任何保證。
