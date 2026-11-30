
import os
import sys
import time
import uuid
import queue
import sqlite3
import logging
import threading
import subprocess
import urllib.request
import webbrowser
import ctypes

from pathlib import Path
from datetime import datetime
from logging.handlers import RotatingFileHandler
from urllib.parse import urlparse

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import customtkinter as ctk
import yt_dlp

from PIL import Image, ImageTk
def resource_path(relative_path):
    """取得開發環境或 PyInstaller one-file 暫存目錄中的資源路徑。"""
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / relative_path
    return Path(__file__).resolve().parent / relative_path


def get_ffmpeg_location():
    """優先使用 EXE 內附的 FFmpeg，其次使用 C:\ffmpeg\bin，最後交給 PATH。"""
    candidates = [
        resource_path("ffmpeg"),
        Path(r"C:\ffmpeg\bin"),
    ]

    for folder in candidates:
        ffmpeg_exe = folder / "ffmpeg.exe"
        ffprobe_exe = folder / "ffprobe.exe"
        if ffmpeg_exe.is_file() and ffprobe_exe.is_file():
            return str(folder)

    # 若沒有找到指定資料夾，讓 yt-dlp 嘗試從系統 PATH 尋找。
    return None

# 設定 Windows 工作列應用程式識別
if sys.platform == "win32":
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
        "Ansel.YouTubeDownloaderPro.3.0"
    )

# ============================================================
# YouTube Downloader Pro 2.2
# Cross-platform Edition
# ============================================================

APP_NAME = "YouTube Downloader Pro"
APP_VERSION = "2.2"

APP_DIR = Path.home() / ".youtube_downloader_pro"
LOG_DIR = APP_DIR / "logs"

DB_PATH = APP_DIR / "history.sqlite3"
LOG_PATH = LOG_DIR / "app.log"

APP_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


# ============================================================
# Logging
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        RotatingFileHandler(
            LOG_PATH,
            maxBytes=2_000_000,
            backupCount=3,
            encoding="utf-8"
        )
    ]
)

logger = logging.getLogger(APP_NAME)


# ============================================================
# Exceptions
# ============================================================

class DownloadCancelled(Exception):
    pass


# ============================================================
# Database
# ============================================================

def init_database():

    with sqlite3.connect(DB_PATH) as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS downloads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                url TEXT,
                mode TEXT,
                status TEXT DEFAULT 'Completed',
                saved_at TEXT
            )
        """)

        columns = {
            row[1]
            for row in conn.execute(
                "PRAGMA table_info(downloads)"
            ).fetchall()
        }

        if "status" not in columns:
            conn.execute("""
                ALTER TABLE downloads
                ADD COLUMN status TEXT DEFAULT 'Completed'
            """)

        if "saved_at" not in columns:
            conn.execute("""
                ALTER TABLE downloads
                ADD COLUMN saved_at TEXT
            """)

        conn.commit()

    logger.info("Database initialized")


def add_history(title, url, mode, status):

    try:

        with sqlite3.connect(DB_PATH) as conn:

            conn.execute("""
                INSERT INTO downloads
                (title, url, mode, status, saved_at)
                VALUES (?, ?, ?, ?, ?)
            """, (
                title,
                url,
                mode,
                status,
                datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
            ))

            conn.commit()

    except Exception:

        logger.exception("History save failed")


def get_history():

    with sqlite3.connect(DB_PATH) as conn:

        return conn.execute("""
            SELECT title, url, mode, status, saved_at
            FROM downloads
            ORDER BY id DESC
            LIMIT 200
        """).fetchall()


# ============================================================
# Main Application
# ============================================================

class YouTubeDownloaderApp(ctk.CTk):

    def __init__(self):

        super().__init__()
        icon_path = resource_path("app_icon.ico")

        if icon_path.exists():
            self.iconbitmap(str(icon_path))
    
        init_database()

        self.title(
            f"{APP_NAME} {APP_VERSION}"
        )

        self.geometry("1250x820")
        self.minsize(1000, 680)

        self.output_dir = str(
            Path.home() / "Downloads" /
            "YouTube Downloader Pro"
        )

        Path(self.output_dir).mkdir(
            parents=True,
            exist_ok=True
        )

        # Event queue

        self.events = queue.Queue()

        # Download tasks

        self.tasks = []
        self.tasks_lock = threading.Lock()

        self.worker_running = False
        self.current_task_id = None

        # Pause / Cancel

        self.resume_event = threading.Event()
        self.resume_event.set()

        self.cancel_event = threading.Event()

        # Search data

        self.search_results = []
        self.playlist_results = []

        # Thumbnail

        self.thumbnail_request_id = 0
        self.preview_image = None

        # Variables

        self.mode_var = tk.StringVar(
            value="MP4 Video"
        )

        self.quality_var = tk.StringVar(
            value="1080p"
        )

        self.build_interface()

        self.after(
            200,
            self.process_events
        )

        self.refresh_history()

        logger.info(
            "Application started: %s",
            APP_VERSION
        )

    # ========================================================
    # Interface
    # ========================================================

    def build_interface(self):

        header = ctk.CTkFrame(
            self,
            corner_radius=12
        )

        header.pack(
            fill="x",
            padx=15,
            pady=(15, 8)
        )

        ctk.CTkLabel(
            header,
            text="▶ YouTube Downloader Pro",
            font=ctk.CTkFont(
                size=25,
                weight="bold"
            )
        ).pack(
            side="left",
            padx=18,
            pady=14
        )

        ctk.CTkLabel(
            header,
            text=f"VERSION {APP_VERSION}",
            text_color="#42A5F5"
        ).pack(
            side="right",
            padx=18
        )

        # Download options

        options = ctk.CTkFrame(self)

        options.pack(
            fill="x",
            padx=15,
            pady=5
        )

        ctk.CTkLabel(
            options,
            text="下載格式："
        ).pack(
            side="left",
            padx=(15, 5),
            pady=12
        )

        self.mode_menu = ctk.CTkOptionMenu(
            options,
            values=[
                "MP4 Video",
                "MP3 Audio"
            ],
            variable=self.mode_var,
            width=130
        )

        self.mode_menu.pack(
            side="left",
            padx=5
        )

        ctk.CTkLabel(
            options,
            text="最高畫質："
        ).pack(
            side="left",
            padx=(20, 5)
        )

        self.quality_menu = ctk.CTkOptionMenu(
            options,
            values=[
                "360p",
                "480p",
                "720p",
                "1080p",
                "1440p",
                "2160p"
            ],
            variable=self.quality_var,
            width=110
        )

        self.quality_menu.pack(
            side="left",
            padx=5
        )

        self.folder_label = ctk.CTkLabel(
            options,
            text=self.output_dir,
            text_color="gray",
            anchor="w"
        )

        self.folder_label.pack(
            side="left",
            fill="x",
            expand=True,
            padx=15
        )

        ctk.CTkButton(
            options,
            text="選擇資料夾",
            width=110,
            command=self.choose_folder
        ).pack(
            side="right",
            padx=12,
            pady=8
        )

        # Tabs

        self.tabs = ctk.CTkTabview(
            self,
            corner_radius=12
        )

        self.tabs.pack(
            fill="both",
            expand=True,
            padx=15,
            pady=10
        )

        self.search_tab = self.tabs.add(
            "影片搜尋"
        )

        self.playlist_tab = self.tabs.add(
            "播放清單"
        )

        self.queue_tab = self.tabs.add(
            "下載佇列"
        )

        self.history_tab = self.tabs.add(
            "下載紀錄"
        )

        self.settings_tab = self.tabs.add(
            "設定"
        )

        self.build_search_tab()
        self.build_playlist_tab()
        self.build_queue_tab()
        self.build_history_tab()
        self.build_settings_tab()

        ctk.CTkLabel(
            self,
            text=(
                "YouTube Downloader Pro | "
                "Cross-platform Edition"
            ),
            text_color="gray"
        ).pack(pady=(0, 8))

    # ========================================================
    # Search Tab
    # ========================================================

    def build_search_tab(self):

        top = ctk.CTkFrame(
            self.search_tab
        )

        top.pack(
            fill="x",
            padx=10,
            pady=10
        )

        self.search_entry = ctk.CTkEntry(
            top,
            placeholder_text="輸入影片名稱或搜尋關鍵字...",
            height=38
        )

        self.search_entry.pack(
            side="left",
            fill="x",
            expand=True,
            padx=8,
            pady=8
        )

        self.search_entry.bind(
            "<Return>",
            lambda event: self.search_youtube()
        )

        ctk.CTkButton(
            top,
            text="搜尋 YouTube",
            command=self.search_youtube,
            width=130
        ).pack(
            side="right",
            padx=8
        )

        # Main content

        content = ctk.CTkFrame(
            self.search_tab
        )

        content.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=5
        )

        content.grid_columnconfigure(
            0,
            weight=3
        )

        content.grid_columnconfigure(
            1,
            weight=1
        )

        content.grid_rowconfigure(
            0,
            weight=1
        )

        # Search results

        left = ctk.CTkFrame(content)

        left.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=(5, 8),
            pady=5
        )

        self.search_tree = self.create_tree(
            left,
            [
                ("title", "影片名稱", 430),
                ("duration", "長度", 90),
                ("channel", "頻道", 180)
            ]
        )

        self.search_tree.bind(
            "<<TreeviewSelect>>",
            self.on_search_select
        )

        # Preview panel

        right = ctk.CTkFrame(
            content,
            width=270
        )

        right.grid(
            row=0,
            column=1,
            sticky="nsew",
            padx=(0, 5),
            pady=5
        )

        right.grid_propagate(False)

        ctk.CTkLabel(
            right,
            text="影片預覽",
            font=ctk.CTkFont(
                size=19,
                weight="bold"
            )
        ).pack(
            pady=(15, 10)
        )

        self.thumbnail_label = ctk.CTkLabel(
            right,
            text="尚未選取影片",
            width=230,
            height=130,
            fg_color="#252A32",
            corner_radius=8
        )

        self.thumbnail_label.pack(
            padx=12,
            pady=8
        )

        self.preview_title = ctk.CTkLabel(
            right,
            text="",
            wraplength=230,
            justify="left"
        )

        self.preview_title.pack(
            padx=10,
            pady=8
        )

        self.preview_channel = ctk.CTkLabel(
            right,
            text="",
            text_color="gray",
            wraplength=230
        )

        self.preview_channel.pack(
            padx=10,
            pady=5
        )

        # Official YouTube button

        self.youtube_button = ctk.CTkButton(
            right,
            text="▶ 前往 YouTube 觀看",
            command=self.open_selected_youtube,
            state="disabled",
            fg_color="#CC0000",
            hover_color="#990000"
        )

        self.youtube_button.pack(
            padx=12,
            pady=12,
            fill="x"
        )

        # Bottom toolbar

        bottom = ctk.CTkFrame(
            self.search_tab
        )

        bottom.pack(
            fill="x",
            padx=10,
            pady=10
        )

        ctk.CTkButton(
            bottom,
            text="加入選取項目到佇列",
            command=self.add_selected_search
        ).pack(
            side="left",
            padx=8,
            pady=8
        )

        self.search_status = ctk.CTkLabel(
            bottom,
            text="等待搜尋..."
        )

        self.search_status.pack(
            side="right",
            padx=12
        )

    # ========================================================
    # YouTube Open Button
    # ========================================================

    def open_selected_youtube(self):

        selected = self.search_tree.selection()

        if not selected:
            return

        index = int(selected[0])

        if index >= len(self.search_results):
            return

        url = self.search_results[index].get(
            "url",
            ""
        )

        if not url:
            messagebox.showerror(
                "錯誤",
                "找不到影片網址"
            )
            return

        parsed = urlparse(url)

        allowed_hosts = {
            "youtube.com",
            "www.youtube.com",
            "m.youtube.com",
            "youtu.be",
            "www.youtube-nocookie.com"
        }

        if parsed.scheme != "https" or parsed.hostname not in allowed_hosts:
            messagebox.showerror(
                "錯誤",
                "這不是有效的 YouTube 網址"
            )
            return

        webbrowser.open(url)

    # ========================================================
    # Search Preview
    # ========================================================

    def on_search_select(self, event=None):

        selected = self.search_tree.selection()

        if not selected:
            return

        index = int(selected[0])

        if index >= len(self.search_results):
            return

        item = self.search_results[index]

        self.preview_title.configure(
            text=item["title"]
        )

        self.preview_channel.configure(
            text=item["channel"]
        )

        self.youtube_button.configure(
            state="normal"
        )

        self.thumbnail_request_id += 1

        request_id = self.thumbnail_request_id

        self.thumbnail_label.configure(
            image=None,
            text="載入縮圖中..."
        )
        self.preview_image = None
        self.thumbnail_label.image_ref = None

        threading.Thread(
            target=self.thumbnail_worker,
            args=(
                item.get("thumbnail"),
                request_id
            ),
            daemon=True
        ).start()

    def thumbnail_worker(
        self,
        url,
        request_id
    ):

        if not url:
            self.events.put((
                "thumbnail_error",
                request_id
            ))
            return

        try:

            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0"
                }
            )

            with urllib.request.urlopen(
                request,
                timeout=10
            ) as response:

                image_data = response.read()

            from io import BytesIO

            image = Image.open(
                BytesIO(image_data)
            ).convert("RGB")

            image.thumbnail((230, 130))

            self.events.put((
                "thumbnail",
                request_id,
                image
            ))

        except Exception:

            logger.exception(
                "Thumbnail loading failed"
            )

            self.events.put((
                "thumbnail_error",
                request_id
            ))

    # ========================================================
    # Playlist Tab
    # ========================================================

    def build_playlist_tab(self):

        top = ctk.CTkFrame(
            self.playlist_tab
        )

        top.pack(
            fill="x",
            padx=10,
            pady=10
        )

        self.playlist_entry = ctk.CTkEntry(
            top,
            placeholder_text="貼上 YouTube 播放清單網址...",
            height=38
        )

        self.playlist_entry.pack(
            side="left",
            fill="x",
            expand=True,
            padx=8,
            pady=8
        )

        ctk.CTkButton(
            top,
            text="讀取播放清單",
            command=self.load_playlist,
            width=130
        ).pack(
            side="right",
            padx=8
        )

        self.playlist_tree = self.create_tree(
            self.playlist_tab,
            [
                ("title", "影片名稱", 570),
                ("duration", "長度", 100),
                ("channel", "頻道", 220)
            ]
        )

        bottom = ctk.CTkFrame(
            self.playlist_tab
        )

        bottom.pack(
            fill="x",
            padx=10,
            pady=10
        )

        ctk.CTkButton(
            bottom,
            text="加入選取項目",
            command=self.add_selected_playlist
        ).pack(
            side="left",
            padx=8,
            pady=8
        )

        ctk.CTkButton(
            bottom,
            text="全選",
            command=lambda: self.select_all(
                self.playlist_tree
            )
        ).pack(
            side="left",
            padx=5
        )

        ctk.CTkButton(
            bottom,
            text="取消全選",
            command=lambda: self.playlist_tree.selection_remove(
                self.playlist_tree.selection()
            )
        ).pack(
            side="left",
            padx=5
        )

        self.playlist_status = ctk.CTkLabel(
            bottom,
            text="尚未載入播放清單"
        )

        self.playlist_status.pack(
            side="right",
            padx=12
        )

    # ========================================================
    # Queue Tab
    # ========================================================

    def build_queue_tab(self):

        manual_frame = ctk.CTkFrame(
            self.queue_tab
        )

        manual_frame.pack(
            fill="x",
            padx=10,
            pady=(10, 5)
        )

        self.manual_url_entry = ctk.CTkEntry(
            manual_frame,
            placeholder_text="貼上單部 YouTube 影片網址..."
        )

        self.manual_url_entry.pack(
            side="left",
            fill="x",
            expand=True,
            padx=8,
            pady=8
        )

        ctk.CTkButton(
            manual_frame,
            text="加入網址",
            width=110,
            command=self.add_manual_url
        ).pack(
            side="right",
            padx=8
        )

        toolbar = ctk.CTkFrame(
            self.queue_tab
        )

        toolbar.pack(
            fill="x",
            padx=10,
            pady=8
        )

        ctk.CTkButton(
            toolbar,
            text="開始佇列",
            command=self.start_queue,
            width=110
        ).pack(
            side="left",
            padx=5,
            pady=8
        )

        self.pause_button = ctk.CTkButton(
            toolbar,
            text="暫停",
            command=self.toggle_pause,
            width=90
        )

        self.pause_button.pack(
            side="left",
            padx=5
        )

        ctk.CTkButton(
            toolbar,
            text="取消選取／目前任務",
            command=self.cancel_selected,
            width=160,
            fg_color="#A83232",
            hover_color="#7D2424"
        ).pack(
            side="left",
            padx=5
        )

        ctk.CTkButton(
            toolbar,
            text="清除已完成",
            command=self.clear_completed,
            width=110
        ).pack(
            side="left",
            padx=5
        )

        self.queue_tree = self.create_tree(
            self.queue_tab,
            [
                ("title", "影片名稱", 400),
                ("status", "狀態", 100),
                ("progress", "進度", 90),
                ("format", "格式", 90),
                ("speed", "速度", 120)
            ]
        )

        self.queue_summary = ctk.CTkLabel(
            self.queue_tab,
            text="佇列尚無任務",
            font=ctk.CTkFont(size=14)
        )

        self.queue_summary.pack(
            pady=10
        )

        self.total_progress = ctk.CTkProgressBar(
            self.queue_tab,
            height=14
        )

        self.total_progress.pack(
            fill="x",
            padx=15,
            pady=(0, 15)
        )

        self.total_progress.set(0)

    # ========================================================
    # History Tab
    # ========================================================

    def build_history_tab(self):

        self.history_tree = self.create_tree(
            self.history_tab,
            [
                ("title", "影片名稱", 350),
                ("mode", "格式", 90),
                ("status", "結果", 100),
                ("date", "時間", 180)
            ]
        )

        ctk.CTkButton(
            self.history_tab,
            text="重新整理紀錄",
            command=self.refresh_history
        ).pack(
            pady=10
        )

    # ========================================================
    # Settings Tab
    # ========================================================

    def build_settings_tab(self):

        frame = ctk.CTkFrame(
            self.settings_tab
        )

        frame.pack(
            fill="both",
            expand=True,
            padx=15,
            pady=15
        )

        ctk.CTkLabel(
            frame,
            text="應用程式設定",
            font=ctk.CTkFont(
                size=22,
                weight="bold"
            )
        ).pack(
            anchor="w",
            padx=15,
            pady=(15, 10)
        )

        ctk.CTkLabel(
            frame,
            text="目前下載位置："
        ).pack(
            anchor="w",
            padx=15,
            pady=5
        )

        self.settings_folder = ctk.CTkLabel(
            frame,
            text=self.output_dir,
            text_color="#42A5F5"
        )

        self.settings_folder.pack(
            anchor="w",
            padx=15,
            pady=5
        )

        ctk.CTkButton(
            frame,
            text="選擇下載位置",
            command=self.choose_folder
        ).pack(
            anchor="w",
            padx=15,
            pady=8
        )

        ctk.CTkLabel(
            frame,
            text="yt-dlp 管理",
            font=ctk.CTkFont(
                size=18,
                weight="bold"
            )
        ).pack(
            anchor="w",
            padx=15,
            pady=(25, 5)
        )

        ctk.CTkButton(
            frame,
            text="更新 yt-dlp",
            command=self.update_ytdlp
        ).pack(
            anchor="w",
            padx=15,
            pady=8
        )

        self.update_status = ctk.CTkLabel(
            frame,
            text="尚未執行更新"
        )

        self.update_status.pack(
            anchor="w",
            padx=15
        )

        ctk.CTkLabel(
            frame,
            text="錯誤日誌位置："
        ).pack(
            anchor="w",
            padx=15,
            pady=(25, 5)
        )

        ctk.CTkLabel(
            frame,
            text=str(LOG_PATH),
            text_color="gray"
        ).pack(
            anchor="w",
            padx=15
        )

        ctk.CTkButton(
            frame,
            text="開啟錯誤日誌",
            command=self.show_logs
        ).pack(
            anchor="w",
            padx=15,
            pady=8
        )

        ctk.CTkLabel(
            frame,
            text=(
                "注意：MP3 轉換及部分 MP4 合併功能需要 FFmpeg。\n"
                "暫停功能會在 yt-dlp 的下載進度回報點生效。"
            ),
            justify="left",
            text_color="gray"
        ).pack(
            anchor="w",
            padx=15,
            pady=25
        )

    # ========================================================
    # TreeView Helper
    # ========================================================

    def create_tree(self, parent, columns):

        frame = ctk.CTkFrame(parent)

        frame.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=5
        )

        names = [
            column[0]
            for column in columns
        ]

        tree = ttk.Treeview(
            frame,
            columns=names,
            show="headings",
            selectmode="extended"
        )

        style = ttk.Style()

        style.theme_use("default")

        style.configure(
            "Treeview",
            background="#20242B",
            foreground="#EAEAEA",
            fieldbackground="#20242B",
            rowheight=30,
            borderwidth=0
        )

        style.configure(
            "Treeview.Heading",
            background="#303640",
            foreground="white",
            font=("Arial", 10, "bold")
        )

        style.map(
            "Treeview",
            background=[
                ("selected", "#1769AA")
            ]
        )

        for name, heading, width in columns:

            tree.heading(
                name,
                text=heading
            )

            tree.column(
                name,
                width=width,
                minwidth=60
            )

        scrollbar = ttk.Scrollbar(
            frame,
            orient="vertical",
            command=tree.yview
        )

        tree.configure(
            yscrollcommand=scrollbar.set
        )

        tree.pack(
            side="left",
            fill="both",
            expand=True
        )

        scrollbar.pack(
            side="right",
            fill="y"
        )

        return tree

    # ========================================================
    # Folder
    # ========================================================

    def choose_folder(self):

        folder = filedialog.askdirectory(
            initialdir=self.output_dir
        )

        if folder:

            self.output_dir = folder

            self.folder_label.configure(
                text=folder
            )

            self.settings_folder.configure(
                text=folder
            )

    # ========================================================
    # Search
    # ========================================================

    def search_youtube(self):

        query = self.search_entry.get().strip()

        if not query:

            messagebox.showwarning(
                "提示",
                "請先輸入搜尋關鍵字"
            )

            return

        self.search_status.configure(
            text="搜尋中..."
        )

        self.youtube_button.configure(
            state="disabled"
        )

        self.search_results = []

        self.preview_title.configure(text="")
        self.preview_channel.configure(text="")

        self.thumbnail_label.configure(
            image=None,
            text="尚未選取影片"
        )
        self.preview_image = None
        self.thumbnail_label.image_ref = None

        self.search_tree.delete(
            *self.search_tree.get_children()
        )

        threading.Thread(
            target=self.search_worker,
            args=(query,),
            daemon=True
        ).start()

    def search_worker(self, query):

        try:

            options = {
                "quiet": True,
                "no_warnings": True,
                "extract_flat": True,
                "skip_download": True
            }

            with yt_dlp.YoutubeDL(options) as ydl:

                data = ydl.extract_info(
                    f"ytsearch20:{query}",
                    download=False
                )

            results = []

            for entry in data.get("entries", []) or []:

                if not entry:
                    continue

                video_id = entry.get("id")

                url = (
                    entry.get("webpage_url")
                    or entry.get("url")
                )

                if (
                    url
                    and not str(url).startswith("http")
                    and video_id
                ):

                    url = (
                        "https://www.youtube.com/watch?v="
                        + str(video_id)
                    )

                if not url:
                    continue

                thumbnail = (
                    entry.get("thumbnail")
                )

                if not thumbnail:

                    thumbnails = entry.get(
                        "thumbnails",
                        []
                    )

                    if thumbnails:
                        thumbnail = thumbnails[-1].get(
                            "url"
                        )

                results.append({

                    "title": (
                        entry.get("title")
                        or "未知標題"
                    ),

                    "url": url,

                    "duration": self.format_duration(
                        entry.get("duration")
                    ),

                    "channel": (
                        entry.get("channel")
                        or entry.get("uploader")
                        or ""
                    ),

                    "thumbnail": thumbnail
                })

            self.events.put((
                "search_results",
                results
            ))

        except Exception as exc:

            logger.exception(
                "Search failed"
            )

            self.events.put((
                "error",
                f"搜尋失敗：{exc}"
            ))

    # ========================================================
    # Playlist
    # ========================================================

    def load_playlist(self):

        url = self.playlist_entry.get().strip()

        if not url:

            messagebox.showwarning(
                "提示",
                "請輸入播放清單網址"
            )

            return

        self.playlist_status.configure(
            text="讀取中..."
        )

        self.playlist_tree.delete(
            *self.playlist_tree.get_children()
        )

        threading.Thread(
            target=self.playlist_worker,
            args=(url,),
            daemon=True
        ).start()

    def playlist_worker(self, url):

        try:

            options = {
                "quiet": True,
                "no_warnings": True,
                "extract_flat": True,
                "skip_download": True
            }

            with yt_dlp.YoutubeDL(options) as ydl:

                data = ydl.extract_info(
                    url,
                    download=False
                )

            results = []

            for entry in data.get("entries", []) or []:

                if not entry:
                    continue

                video_id = entry.get("id")

                video_url = (
                    entry.get("webpage_url")
                    or entry.get("url")
                )

                if (
                    video_url
                    and not str(video_url).startswith("http")
                    and video_id
                ):

                    video_url = (
                        "https://www.youtube.com/watch?v="
                        + str(video_id)
                    )

                if not video_url:
                    continue

                results.append({

                    "title": (
                        entry.get("title")
                        or "未知標題"
                    ),

                    "url": video_url,

                    "duration": self.format_duration(
                        entry.get("duration")
                    ),

                    "channel": (
                        entry.get("channel")
                        or entry.get("uploader")
                        or ""
                    ),

                    "thumbnail": entry.get("thumbnail")
                })

            self.events.put((
                "playlist_results",
                results
            ))

        except Exception as exc:

            logger.exception(
                "Playlist loading failed"
            )

            self.events.put((
                "error",
                f"播放清單讀取失敗：{exc}"
            ))

    # ========================================================
    # Add Tasks
    # ========================================================

    def add_selected_search(self):

        selected = self.search_tree.selection()

        if not selected:

            messagebox.showinfo(
                "提示",
                "請先選取影片"
            )

            return

        items = [
            self.search_results[int(iid)]
            for iid in selected
            if int(iid) < len(self.search_results)
        ]

        self.add_tasks(items)

    def add_selected_playlist(self):

        selected = self.playlist_tree.selection()

        if not selected:

            messagebox.showinfo(
                "提示",
                "請先選取影片"
            )

            return

        items = [
            self.playlist_results[int(iid)]
            for iid in selected
            if int(iid) < len(self.playlist_results)
        ]

        self.add_tasks(items)

    def add_tasks(self, items):

        added = 0

        with self.tasks_lock:

            for item in items:

                task = {

                    "id": str(uuid.uuid4()),

                    "title": item.get(
                        "title",
                        "未知標題"
                    ),

                    "url": item["url"],

                    "status": "Queued",

                    "progress": 0.0,

                    "speed": "",

                    "mode": self.mode_var.get(),

                    "quality": self.quality_var.get(),

                    "error": ""
                }

                self.tasks.append(task)

                added += 1

        self.refresh_queue()

        self.tabs.set("下載佇列")

        self.queue_summary.configure(
            text=f"已加入 {added} 個任務"
        )

    def add_manual_url(self):

        url = self.manual_url_entry.get().strip()

        if not url:

            messagebox.showwarning(
                "提示",
                "請輸入影片網址"
            )

            return

        parsed = urlparse(url)

        allowed_hosts = {
            "youtube.com",
            "www.youtube.com",
            "m.youtube.com",
            "youtu.be"
        }

        if (
            parsed.scheme != "https"
            or parsed.hostname not in allowed_hosts
        ):

            messagebox.showerror(
                "網址錯誤",
                "請輸入有效的 YouTube 網址"
            )

            return

        self.add_tasks([{
            "title": url,
            "url": url
        }])

        self.manual_url_entry.delete(
            0,
            "end"
        )

    # ========================================================
    # Queue Worker
    # ========================================================

    def start_queue(self):

        with self.tasks_lock:

            if self.worker_running:
                return

            pending = [
                task for task in self.tasks
                if task["status"] == "Queued"
            ]

            if not pending:

                self.queue_summary.configure(
                    text="沒有等待中的任務"
                )

                return

            self.worker_running = True

        self.cancel_event.clear()
        self.resume_event.set()

        self.pause_button.configure(
            text="暫停"
        )

        threading.Thread(
            target=self.download_worker,
            daemon=True
        ).start()

    def download_worker(self):

        while True:

            with self.tasks_lock:

                task = next(
                    (
                        item
                        for item in self.tasks
                        if item["status"] == "Queued"
                    ),
                    None
                )

                if task is None:

                    self.worker_running = False
                    self.current_task_id = None

                    self.events.put((
                        "queue_finished",
                    ))

                    return

                task["status"] = "Downloading"

                self.current_task_id = task["id"]

            self.cancel_event.clear()

            self.events.put((
                "task_status",
                task["id"],
                "Downloading"
            ))

            try:

                self.download_one(task)

                if self.cancel_event.is_set():
                    raise DownloadCancelled()

                with self.tasks_lock:

                    task["status"] = "Completed"
                    task["progress"] = 100.0

                add_history(
                    task["title"],
                    task["url"],
                    task["mode"],
                    "Completed"
                )

                self.events.put((
                    "task_status",
                    task["id"],
                    "Completed"
                ))

            except DownloadCancelled:

                with self.tasks_lock:
                    task["status"] = "Cancelled"

                add_history(
                    task["title"],
                    task["url"],
                    task["mode"],
                    "Cancelled"
                )

                self.events.put((
                    "task_status",
                    task["id"],
                    "Cancelled"
                ))

            except Exception as exc:

                logger.exception(
                    "Download failed: %s",
                    task["url"]
                )

                with self.tasks_lock:

                    task["status"] = "Failed"
                    task["error"] = str(exc)

                add_history(
                    task["title"],
                    task["url"],
                    task["mode"],
                    "Failed"
                )

                self.events.put((
                    "task_status",
                    task["id"],
                    "Failed"
                ))

            finally:

                self.cancel_event.clear()
                self.resume_event.set()

    # ========================================================
    # Download One
    # ========================================================

    def download_one(self, task):

        max_height = int(
            task["quality"].replace("p", "")
        )

        if task["mode"] == "MP3 Audio":

            format_selector = "bestaudio/best"

            postprocessors = [{

                "key": "FFmpegExtractAudio",

                "preferredcodec": "mp3",

                "preferredquality": "192"

            }]

        else:

            format_selector = (
                f"bestvideo[height<={max_height}]"
                f"+bestaudio/"
                f"best[height<={max_height}]"
            )

            postprocessors = []

        output_template = os.path.join(
            self.output_dir,
            "%(title).180B [%(id)s].%(ext)s"
        )

        def progress_hook(data):

            if self.cancel_event.is_set():
                raise DownloadCancelled()

            while not self.resume_event.wait(0.2):

                if self.cancel_event.is_set():
                    raise DownloadCancelled()

            if self.cancel_event.is_set():
                raise DownloadCancelled()

            if data.get("status") == "downloading":

                total = (
                    data.get("total_bytes")
                    or data.get("total_bytes_estimate")
                    or 0
                )

                downloaded = data.get(
                    "downloaded_bytes",
                    0
                )

                percent = (
                    downloaded / total * 100
                    if total else 0
                )

                speed = data.get(
                    "_speed_str",
                    ""
                )

                self.events.put((
                    "progress",
                    task["id"],
                    percent,
                    speed
                ))

            elif data.get("status") == "finished":

                self.events.put((
                    "progress",
                    task["id"],
                    100.0,
                    "處理檔案中..."
                ))

        options = {

            "format": format_selector,

            "outtmpl": output_template,

            "noplaylist": True,

            "quiet": True,

            "no_warnings": True,

            "progress_hooks": [
                progress_hook
            ],

            "postprocessors": postprocessors,

            "merge_output_format": "mp4",

            "retries": 3,

            "fragment_retries": 3,

            "continuedl": True
        }

        # 使用新版 FFmpeg；打包時可放在 EXE 內的 ffmpeg 資料夾。
        ffmpeg_location = get_ffmpeg_location()
        if ffmpeg_location:
            options["ffmpeg_location"] = ffmpeg_location
            logger.info("Using FFmpeg from: %s", ffmpeg_location)
        else:
            logger.warning(
                "FFmpeg not found in bundled folder or C:\\ffmpeg\\bin; "
                "yt-dlp will try to locate it through PATH."
            )

        with yt_dlp.YoutubeDL(options) as ydl:

            ydl.download([
                task["url"]
            ])

        if self.cancel_event.is_set():
            raise DownloadCancelled()

    # ========================================================
    # Pause / Resume
    # ========================================================

    def toggle_pause(self):

        if not self.worker_running:
            return

        if self.resume_event.is_set():

            self.resume_event.clear()

            self.pause_button.configure(
                text="繼續"
            )

            with self.tasks_lock:

                if self.current_task_id:

                    for task in self.tasks:

                        if task["id"] == self.current_task_id:

                            task["status"] = "Paused"
                            break

        else:

            self.resume_event.set()

            self.pause_button.configure(
                text="暫停"
            )

            with self.tasks_lock:

                if self.current_task_id:

                    for task in self.tasks:

                        if task["id"] == self.current_task_id:

                            task["status"] = "Downloading"
                            break

        self.refresh_queue()

    # ========================================================
    # Cancel
    # ========================================================

    def cancel_selected(self):

        selected = self.queue_tree.selection()

        selected_ids = set(selected)

        with self.tasks_lock:

            for task in self.tasks:

                if task["id"] in selected_ids:

                    if task["status"] == "Queued":

                        task["status"] = "Cancelled"

                    elif task["id"] == self.current_task_id:

                        self.cancel_event.set()
                        self.resume_event.set()

            if (
                not selected
                and self.current_task_id
            ):

                self.cancel_event.set()
                self.resume_event.set()

        self.refresh_queue()

    # ========================================================
    # Clear Completed
    # ========================================================

    def clear_completed(self):

        with self.tasks_lock:

            self.tasks = [
                task
                for task in self.tasks
                if task["status"] not in (
                    "Completed",
                    "Cancelled",
                    "Failed"
                )
            ]

        self.refresh_queue()

    # ========================================================
    # Queue Display
    # ========================================================

    def refresh_queue(self):

        if not hasattr(self, "queue_tree"):
            return

        self.queue_tree.delete(
            *self.queue_tree.get_children()
        )

        with self.tasks_lock:

            snapshot = [
                dict(task)
                for task in self.tasks
            ]

        for task in snapshot:

            self.queue_tree.insert(
                "",
                "end",
                iid=task["id"],
                values=(
                    task["title"],
                    task["status"],
                    f"{task['progress']:.1f}%",
                    task["mode"],
                    task["speed"]
                )
            )

        total = len(snapshot)

        completed = sum(
            1
            for task in snapshot
            if task["status"] == "Completed"
        )

        failed = sum(
            1
            for task in snapshot
            if task["status"] in (
                "Failed",
                "Cancelled"
            )
        )

        if total:

            overall = sum(
                task["progress"]
                for task in snapshot
            ) / total

            self.total_progress.set(
                max(
                    0,
                    min(1, overall / 100)
                )
            )

            self.queue_summary.configure(
                text=(
                    f"總任務：{total}  |  "
                    f"完成：{completed}  |  "
                    f"失敗／取消：{failed}"
                )
            )

        else:

            self.total_progress.set(0)

            self.queue_summary.configure(
                text="佇列尚無任務"
            )

    # ========================================================
    # History
    # ========================================================

    def refresh_history(self):

        if not hasattr(self, "history_tree"):
            return

        self.history_tree.delete(
            *self.history_tree.get_children()
        )

        for index, row in enumerate(
            get_history()
        ):

            title, url, mode, status, saved_at = row

            self.history_tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    title,
                    mode,
                    status,
                    saved_at
                )
            )

    # ========================================================
    # Update yt-dlp
    # ========================================================

    def update_ytdlp(self):

        self.update_status.configure(
            text="正在更新 yt-dlp..."
        )

        threading.Thread(
            target=self.update_worker,
            daemon=True
        ).start()

    def update_worker(self):

        try:

            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pip",
                    "install",
                    "--upgrade",
                    "yt-dlp"
                ],
                capture_output=True,
                text=True,
                timeout=300
            )

            if result.returncode == 0:

                self.events.put((
                    "update_result",
                    True,
                    "yt-dlp 更新完成！"
                ))

            else:

                message = (
                    result.stderr[-1500:]
                    or result.stdout[-1500:]
                    or "未知錯誤"
                )

                self.events.put((
                    "update_result",
                    False,
                    message
                ))

        except Exception as exc:

            logger.exception(
                "yt-dlp update failed"
            )

            self.events.put((
                "update_result",
                False,
                str(exc)
            ))

    # ========================================================
    # Error Log Viewer
    # ========================================================

    def show_logs(self):

        window = ctk.CTkToplevel(self)

        window.title("錯誤日誌")
        window.geometry("900x600")

        text_box = ctk.CTkTextbox(
            window,
            wrap="word"
        )

        text_box.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=10
        )

        try:

            if LOG_PATH.exists():

                with open(
                    LOG_PATH,
                    "r",
                    encoding="utf-8"
                ) as file:

                    content = file.read()

            else:

                content = "目前沒有日誌。"

        except Exception as exc:

            content = str(exc)

        text_box.insert(
            "1.0",
            content
        )

        text_box.configure(
            state="disabled"
        )

    # ========================================================
    # Event Processing
    # ========================================================

    def process_events(self):

        try:

            while True:

                event = self.events.get_nowait()

                event_type = event[0]

                if event_type == "search_results":

                    self.search_results = event[1]

                    self.search_tree.delete(
                        *self.search_tree.get_children()
                    )

                    for index, item in enumerate(
                        self.search_results
                    ):

                        self.search_tree.insert(
                            "",
                            "end",
                            iid=str(index),
                            values=(
                                item["title"],
                                item["duration"],
                                item["channel"]
                            )
                        )

                    self.search_status.configure(
                        text=(
                            f"找到 {len(self.search_results)} 個結果"
                        )
                    )

                elif event_type == "playlist_results":

                    self.playlist_results = event[1]

                    self.playlist_tree.delete(
                        *self.playlist_tree.get_children()
                    )

                    for index, item in enumerate(
                        self.playlist_results
                    ):

                        self.playlist_tree.insert(
                            "",
                            "end",
                            iid=str(index),
                            values=(
                                item["title"],
                                item["duration"],
                                item["channel"]
                            )
                        )

                    self.playlist_status.configure(
                        text=(
                            f"載入 {len(self.playlist_results)} 部影片"
                        )
                    )

                elif event_type == "thumbnail":

                    _, request_id, image = event

                    if request_id == self.thumbnail_request_id:

                        # 在 Tk 主執行緒建立 PhotoImage，並保留強參照，
                        # 避免 Tkinter 出現 image "pyimageX" doesn't exist。
                        self.preview_image = ImageTk.PhotoImage(
                            image,
                            master=self
                        )
                        self.thumbnail_label.configure(
                            image=self.preview_image,
                            text=""
                        )
                        # 額外由 Label 持有圖片，避免被 Python 垃圾回收。
                        self.thumbnail_label.image_ref = self.preview_image

                elif event_type == "thumbnail_error":

                    _, request_id = event

                    if request_id == self.thumbnail_request_id:

                        self.thumbnail_label.configure(
                            image=None,
                            text="無法載入縮圖"
                        )
                        self.preview_image = None
                        self.thumbnail_label.image_ref = None

                elif event_type == "progress":

                    _, task_id, percent, speed = event

                    with self.tasks_lock:

                        for task in self.tasks:

                            if task["id"] == task_id:

                                task["progress"] = percent
                                task["speed"] = speed

                                break

                    self.refresh_queue()

                elif event_type == "task_status":

                    self.refresh_queue()
                    self.refresh_history()

                elif event_type == "queue_finished":

                    self.pause_button.configure(
                        text="暫停"
                    )

                    self.refresh_queue()
                    self.refresh_history()

                elif event_type == "update_result":

                    _, success, message = event

                    self.update_status.configure(
                        text=message
                    )

                    if success:

                        messagebox.showinfo(
                            "更新完成",
                            message
                        )

                    else:

                        messagebox.showerror(
                            "更新失敗",
                            message
                        )

                elif event_type == "error":

                    messagebox.showerror(
                        "發生錯誤",
                        event[1]
                    )

        except queue.Empty:
            pass

        self.after(
            200,
            self.process_events
        )

    # ========================================================
    # Utilities
    # ========================================================

    @staticmethod
    def format_duration(seconds):

        if seconds is None:
            return ""

        try:

            seconds = int(seconds)

            hours = seconds // 3600
            minutes = (seconds % 3600) // 60
            secs = seconds % 60

            if hours:

                return (
                    f"{hours}:"
                    f"{minutes:02d}:"
                    f"{secs:02d}"
                )

            return (
                f"{minutes}:"
                f"{secs:02d}"
            )

        except (
            TypeError,
            ValueError
        ):

            return ""

    @staticmethod
    def select_all(tree):

        tree.selection_set(
            tree.get_children()
        )


# ============================================================
# Start
# ============================================================

if __name__ == "__main__":

    app = YouTubeDownloaderApp()

    app.mainloop()
