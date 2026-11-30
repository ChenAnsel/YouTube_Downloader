:::writing{variant="document" id="63821"}
# 🎬 YouTube Downloader Pro

**YouTube Downloader Pro** 是一款使用 Python 開發的桌面影片下載管理工具，採用 CustomTkinter 打造現代化深色介面，整合 yt-dlp 與 FFmpeg，提供影片搜尋、預覽、格式選擇及下載管理功能。

本專案以簡單、直覺及易於操作為設計目標。

---

## ✨ 功能特色

- 🔎 **影片搜尋**：搜尋 YouTube 影片並查看搜尋結果。
- 🖼️ **影片預覽**：顯示影片縮圖及相關資訊。
- 🌐 **官方網站連結**：可直接前往 YouTube 官方網站觀看影片。
- 🎞️ **格式選擇**：支援影片及音訊格式選擇。
- 📺 **畫質選擇**：依照可用格式選擇影片畫質。
- 📋 **下載佇列**：管理多個下載任務。
- 📊 **下載進度**：顯示下載進度。
- ⏸️ **下載控制**：支援暫停、繼續及取消等下載操作。
- 📚 **下載歷史**：查看過去的下載紀錄。
- 📝 **執行日誌**：記錄程式執行及下載相關資訊。
- 🎨 **深色介面**：採用 CustomTkinter 建立現代化 GUI。
- 🖥️ **Windows EXE**：可透過 PyInstaller 打包成獨立執行檔。

## 🛠️ 使用技術

| 技術 | 用途 |
|---|---|
| Python 3.12 | 主要程式語言 |
| CustomTkinter | 圖形化使用者介面 |
| yt-dlp | 影片資訊擷取及下載 |
| FFmpeg | 影片及音訊後處理 |
| Pillow | 圖片及縮圖處理 |
| SQLite | 資料庫及下載紀錄 |
| PyInstaller | Windows EXE 打包 |

## 📋 系統需求

- Windows 11（目前主要開發及測試環境）
- Python 3.12
- pip
- FFmpeg（建議安裝）
- 網際網路連線

## 📥 安裝方式

### 1. Clone 專案

```bash
git clone https://github.com/YOUR_USERNAME/YouTube-Downloader-Pro.git
```

進入專案資料夾：

```bash
cd YouTube-Downloader-Pro
```

### 2. 建立虛擬環境

```bash
py -3.12 -m venv .venv
```

### 3. 啟用虛擬環境

Windows CMD：

```cmd
.venv\Scripts\activate
```

### 4. 安裝依賴套件

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 5. 執行程式

```bash
python main.py
```

## ⚙️ FFmpeg 設定

本程式使用 FFmpeg 進行影片及音訊後處理。

Windows 建議將 FFmpeg 放置於：

```text
C:\ffmpeg\bin\
```

確認資料夾內包含：

```text
ffmpeg.exe
ffprobe.exe
```

也可以將 FFmpeg 加入 Windows 系統 PATH。

確認安裝：

```cmd
ffmpeg -version
ffprobe -version
```

## 📦 打包成 Windows EXE

安裝 PyInstaller：

```bash
pip install pyinstaller pefile
```

打包指令：

```cmd
py -3.12 -m PyInstaller --noconfirm --clean --onefile --windowed --name "YouTube_Downloader_Pro" --icon="app_icon.ico" --add-data "app_icon.ico;." --add-binary "C:\ffmpeg\bin\ffmpeg.exe;ffmpeg" --add-binary "C:\ffmpeg\bin\ffprobe.exe;ffmpeg" --collect-all customtkinter main.py
```

完成後，執行檔會位於：

```text
dist/YouTube_Downloader_Pro.exe
```

## 📁 專案結構

```text
YouTube-Downloader-Pro/
│
├── main.py
├── requirements.txt
├── app_icon.ico
├── README.md
│
├── assets/
│
├── dist/
│
└── build/
```

實際資料夾內容可能依開發版本有所不同。

## ⚠️ 使用注意事項

1. 請遵守 YouTube 的服務條款及適用法律。
2. 請僅下載自己擁有、已取得授權或明確允許下載的內容。
3. 請勿使用本程式規避 DRM、付費牆、私人影片限制或其他存取控制。
4. 影片是否能下載，取決於影片來源、可用格式及相關存取權限。
5. FFmpeg 建議使用較新的正式版本，以避免影片後處理問題。

## 🚀 開發計畫

- [x] 基本 GUI 介面
- [x] YouTube 影片搜尋
- [x] 影片縮圖預覽
- [x] YouTube 官方觀看連結
- [x] 影片及音訊格式選擇
- [x] 下載佇列
- [x] 下載進度管理
- [x] 下載歷史紀錄
- [x] FFmpeg 整合
- [x] Windows EXE 打包測試
- [ ] CustomTkinter 高 DPI 縮圖警告改善
- [ ] 更多下載管理功能
- [ ] Linux / Kali Linux 相容性測試

## 👨‍💻 Developer

**Ansel**

Project: YouTube Downloader Pro

## 📄 License

目前尚未指定正式開源授權。

如需允許其他使用者自由使用、修改或重新散布本專案，建議後續選擇合適的開源授權，例如 MIT License。

---

⭐ 如果你喜歡這個專案，歡迎 Star 本專案！
:::
