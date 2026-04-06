#!/usr/bin/env python3
"""
Selenium WebDriver Interaction Recorder
Similar to Playwright's codegen, this tool opens a real browser with WebDriver
and records user interactions to generate Python Selenium code.
"""

import time
import json
import threading
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox, filedialog
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import TimeoutException, WebDriverException
import subprocess
import sys
import os
import re
from datetime import datetime
import requests

AI_CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_config.json")
AI_BASE_URL = "https://api.z.ai/api/coding/paas/v4"


class AIClient:
    """Client for communicating with GLM-5 API via z.ai"""

    def __init__(self, api_key: str = 'ba02b352de554e0dba19ea978890246f.qYa6NF3O0wUcaINX', model: str = "glm-4"):
        self.api_key = api_key
        self.model = model

    def send_message(self, messages: list) -> str:
        url = f"{AI_BASE_URL}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.3,
            "max_tokens": 4096,
        }
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=60)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
        except requests.exceptions.HTTPError as e:
            return f"خطأ HTTP {response.status_code}: {response.text}"
        except requests.exceptions.ConnectionError:
            return "خطأ: تعذّر الاتصال بالـ API. تحقق من الاتصال بالإنترنت."
        except requests.exceptions.Timeout:
            return "خطأ: انتهت مهلة الطلب. حاول مجددًا."
        except Exception as e:
            return f"خطأ غير متوقع: {str(e)}"

    @staticmethod
    def build_system_prompt(current_code: str) -> str:
        return (
            "أنت مساعد متخصص في كتابة وتعديل كود Python/Selenium.\n"
            "لديك الكود المُولَّد حاليًا من أداة Selenium Recorder:\n\n"
            f"```python\n{current_code}\n```\n\n"
            "مهمتك:\n"
            "- تعديل الكود أو شرحه حسب طلب المستخدم\n"
            "- إذا أُعطيت بيانات من ملف، استخدمها في التكرارات بشكل صحيح\n"
            "- أجب بكود Python نظيف ومباشر عند الطلب\n"
            "- ضع الكود دائمًا داخل ```python ... ```"
        )


def load_ai_config() -> dict:
    if os.path.exists(AI_CONFIG_FILE):
        try:
            with open(AI_CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_ai_config(config: dict):
    with open(AI_CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


class AIConfigDialog:
    """Dialog for entering the API key"""

    def __init__(self, parent):
        self.result = None
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("إعداد AI - GLM API Key")
        self.dialog.geometry("480x200")
        self.dialog.resizable(False, False)
        self.dialog.grab_set()

        config = load_ai_config()

        ttk.Label(self.dialog, text="أدخل API Key الخاص بـ z.ai:", font=("Arial", 11)).pack(pady=(20, 5))

        self.key_var = tk.StringVar(value=config.get("api_key", ""))
        key_entry = ttk.Entry(self.dialog, textvariable=self.key_var, width=55, show="*")
        key_entry.pack(padx=20, pady=5)

        model_frame = ttk.Frame(self.dialog)
        model_frame.pack(pady=5)
        ttk.Label(model_frame, text="النموذج:").pack(side=tk.LEFT, padx=5)
        self.model_var = tk.StringVar(value=config.get("model", "glm-4"))
        model_entry = ttk.Entry(model_frame, textvariable=self.model_var, width=20)
        model_entry.pack(side=tk.LEFT)

        btn_frame = ttk.Frame(self.dialog)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="حفظ", command=self._save).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="إلغاء", command=self.dialog.destroy).pack(side=tk.LEFT, padx=5)

        self.dialog.wait_window()

    def _save(self):
        key = self.key_var.get().strip()
        if not key:
            messagebox.showwarning("تنبيه", "الرجاء إدخال API Key.", parent=self.dialog)
            return
        config = {"api_key": key, "model": self.model_var.get().strip() or "glm-4"}
        save_ai_config(config)
        self.result = config
        self.dialog.destroy()


class AIChatWindow:
    """Floating AI chat window that has context of the current generated code"""

    def __init__(self, parent, get_code_fn):
        self.parent = parent
        self.get_code_fn = get_code_fn
        self.ai_client = None
        self.messages = []

        config = load_ai_config()
        if not config.get("api_key"):
            dlg = AIConfigDialog(parent)
            config = load_ai_config()
        if not config.get("api_key"):
            return

        self.ai_client = AIClient(config["api_key"], config.get("model", "glm-4"))
        self._build_window()
        self._init_conversation()

    def _build_window(self):
        self.win = tk.Toplevel(self.parent)
        self.win.title("🤖 AI Chat - Selenium Assistant")
        self.win.geometry("720x640")
        self.win.resizable(True, True)
        self.win.configure(bg="#eae6df")
        self.thinking_widget = None

        # ── Header ──
        header = tk.Frame(self.win, bg="#075e54", pady=10)
        header.pack(fill=tk.X)
        tk.Label(header, text="🤖  AI Assistant", bg="#075e54", fg="white",
                 font=("Tahoma", 14, "bold")).pack(side=tk.LEFT, padx=15)
        tk.Button(header, text="🔄 تحديث", command=self._refresh_code,
                  bg="#064e46", fg="white", relief=tk.FLAT, padx=10, pady=3,
                  font=("Tahoma", 11), cursor="hand2",
                  activebackground="#053d37").pack(side=tk.RIGHT, padx=6)
        tk.Button(header, text="🗑 مسح", command=self._clear_chat,
                  bg="#064e46", fg="white", relief=tk.FLAT, padx=10, pady=3,
                  font=("Tahoma", 11), cursor="hand2",
                  activebackground="#053d37").pack(side=tk.RIGHT, padx=2)

        # ── Chat bubbles area ──
        chat_outer = tk.Frame(self.win, bg="#eae6df")
        chat_outer.pack(fill=tk.BOTH, expand=True)

        self.chat_canvas = tk.Canvas(chat_outer, bg="#eae6df", highlightthickness=0)
        vscroll = ttk.Scrollbar(chat_outer, orient="vertical",
                                command=self.chat_canvas.yview)

        self.bubble_frame = tk.Frame(self.chat_canvas, bg="#eae6df")
        self.bubble_frame.bind(
            "<Configure>",
            lambda e: self.chat_canvas.configure(
                scrollregion=self.chat_canvas.bbox("all")))

        self._canvas_win_id = self.chat_canvas.create_window(
            (0, 0), window=self.bubble_frame, anchor="nw")
        self.chat_canvas.configure(yscrollcommand=vscroll.set)
        self.chat_canvas.bind(
            "<Configure>",
            lambda e: self.chat_canvas.itemconfig(self._canvas_win_id, width=e.width))
        self.chat_canvas.bind(
            "<MouseWheel>",
            lambda e: self.chat_canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        vscroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.chat_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # ── Input bar ──
        input_bar = tk.Frame(self.win, bg="#f0f0f0", padx=10, pady=8)
        input_bar.pack(fill=tk.X, side=tk.BOTTOM)
        input_bar.columnconfigure(0, weight=1)

        entry_wrap = tk.Frame(input_bar, bg="white", padx=10, pady=7,
                              highlightbackground="#cccccc", highlightthickness=1)
        entry_wrap.grid(row=0, column=0, sticky=(tk.W, tk.E), padx=(0, 8))

        self.input_var = tk.StringVar()
        self.input_entry = tk.Entry(
            entry_wrap, textvariable=self.input_var,
            font=("Tahoma", 12), bg="white", fg="#1a1a1a",
            relief=tk.FLAT, bd=0, insertbackground="#075e54")
        self.input_entry.pack(fill=tk.X)
        self.input_entry.bind("<Return>", lambda e: self._send())

        self.send_btn = tk.Button(
            input_bar, text="➤", command=self._send,
            bg="#25d366", fg="white", relief=tk.FLAT,
            font=("Tahoma", 15, "bold"), padx=14, pady=5,
            cursor="hand2", activebackground="#1fb855")
        self.send_btn.grid(row=0, column=1)

    def _init_conversation(self):
        code = self.get_code_fn()
        system_prompt = AIClient.build_system_prompt(code)
        self.messages = [{"role": "system", "content": system_prompt}]
        self._append_chat("AI", "مرحبا! أنا أعرف الكود المُولَّد حاليًا. كيف يمكنني مساعدتك؟")

    def _refresh_code(self):
        code = self.get_code_fn()
        system_prompt = AIClient.build_system_prompt(code)
        if self.messages and self.messages[0]["role"] == "system":
            self.messages[0]["content"] = system_prompt
        else:
            self.messages.insert(0, {"role": "system", "content": system_prompt})
        self._append_chat("System", "✅ تم تحديث الكود في سياق الشات.")

    def _clear_chat(self):
        for w in self.bubble_frame.winfo_children():
            w.destroy()
        self.thinking_widget = None
        self._init_conversation()

    def _send(self):
        text = self.input_var.get().strip()
        if not text or not self.ai_client:
            return
        self.input_var.set("")
        self._append_chat("أنت", text)
        self.messages.append({"role": "user", "content": text})
        self.send_btn.config(state=tk.DISABLED)
        self.thinking_widget = self._append_chat("AI", "جارٍ التفكير...", tag="thinking_tag")
        threading.Thread(target=self._fetch_response, daemon=True).start()

    def _fetch_response(self):
        reply = self.ai_client.send_message(self.messages)
        self.messages.append({"role": "assistant", "content": reply})
        self.win.after(0, lambda: self._replace_last_thinking(reply))

    def _append_chat(self, sender: str, text: str, tag: str = None):
        is_user = (sender == "أنت")

        row = tk.Frame(self.bubble_frame, bg="#eae6df", pady=3)
        row.pack(fill=tk.X, padx=8)

        bubble_bg = "#dcf8c6" if is_user else "#ffffff"
        bubble_fg = "#1a1a1a"

        bubble = tk.Frame(row, bg=bubble_bg, padx=11, pady=8,
                          highlightbackground="#d0d0d0", highlightthickness=1)

        if tag == "thinking_tag":
            tk.Label(bubble, text=text, bg=bubble_bg, fg="#888888",
                     font=("Tahoma", 11, "italic"), wraplength=430,
                     justify=tk.LEFT, anchor=tk.W).pack(anchor=tk.W)
            bubble.pack(side=tk.LEFT, anchor=tk.W, padx=(4, 80))
        else:
            if not is_user:
                tk.Label(bubble, text="🤖 AI", bg=bubble_bg, fg="#075e54",
                         font=("Tahoma", 10, "bold")).pack(anchor=tk.W, pady=(0, 4))
            self._fill_bubble(bubble, text, bubble_bg, bubble_fg)
            if is_user:
                bubble.pack(side=tk.RIGHT, anchor=tk.E, padx=(80, 4))
            else:
                bubble.pack(side=tk.LEFT, anchor=tk.W, padx=(4, 80))

        self.win.after(50, lambda: self.chat_canvas.yview_moveto(1.0))
        return row

    def _fill_bubble(self, parent, text: str, bg: str, fg: str):
        parts = re.split(r"(```(?:python)?\n.*?```)", text, flags=re.DOTALL)
        for part in parts:
            if not part:
                continue
            if part.startswith("```"):
                code = re.sub(r"^```(?:python)?\n?", "", part)
                code = re.sub(r"\n?```$", "", code).strip()
                code_frame = tk.Frame(parent, bg="#1e1e1e", padx=10, pady=8)
                code_frame.pack(fill=tk.X, pady=(4, 2))
                tk.Label(code_frame, text=code, bg="#1e1e1e", fg="#d4d4d4",
                         font=("Menlo", 10), justify=tk.LEFT, anchor=tk.W,
                         wraplength=400).pack(anchor=tk.W)
            else:
                stripped = part.strip()
                if stripped:
                    tk.Label(parent, text=stripped, bg=bg, fg=fg,
                             font=("Tahoma", 12), wraplength=430,
                             justify=tk.LEFT, anchor=tk.W).pack(anchor=tk.W)

    def _replace_last_thinking(self, reply: str):
        if self.thinking_widget:
            self.thinking_widget.destroy()
            self.thinking_widget = None
        self.send_btn.config(state=tk.NORMAL)
        self._append_chat("AI", reply)


class AICodeEditorWindow:
    """Window for requesting AI-generated code with optional file input"""

    def __init__(self, parent, get_code_fn, apply_code_fn):
        self.parent = parent
        self.get_code_fn = get_code_fn
        self.apply_code_fn = apply_code_fn
        self.ai_client = None
        self.file_content = ""

        config = load_ai_config()
        if not config.get("api_key"):
            dlg = AIConfigDialog(parent)
            config = load_ai_config()
        if not config.get("api_key"):
            return

        self.ai_client = AIClient(config["api_key"], config.get("model", "glm-4"))
        self._build_window()

    def _build_window(self):
        self.win = tk.Toplevel(self.parent)
        self.win.title("⚡ AI Code Editor")
        self.win.geometry("780x700")
        self.win.resizable(True, True)
        self.win.configure(bg="#1e1e2e")

        # ── Header ──
        header = tk.Frame(self.win, bg="#181825", pady=12)
        header.pack(fill=tk.X)
        tk.Label(header, text="⚡  AI Code Editor", bg="#181825", fg="#cdd6f4",
                 font=("Tahoma", 14, "bold")).pack(side=tk.LEFT, padx=15)
        tk.Label(header, text="طلب تعديل أو توليد كود بالذكاء الاصطناعي",
                 bg="#181825", fg="#6c7086",
                 font=("Tahoma", 10)).pack(side=tk.LEFT, padx=4)

        body = tk.Frame(self.win, bg="#1e1e2e")
        body.pack(fill=tk.BOTH, expand=True, padx=14, pady=10)

        # ── File section ──
        file_header = tk.Frame(body, bg="#1e1e2e")
        file_header.pack(fill=tk.X, pady=(0, 4))
        tk.Label(file_header, text="📂  ملف البيانات", bg="#1e1e2e", fg="#89b4fa",
                 font=("Tahoma", 11, "bold")).pack(side=tk.LEFT)
        tk.Label(file_header, text="(اختياري)", bg="#1e1e2e", fg="#6c7086",
                 font=("Tahoma", 9)).pack(side=tk.LEFT, padx=4)

        file_row = tk.Frame(body, bg="#313244", padx=10, pady=8,
                            highlightbackground="#45475a", highlightthickness=1)
        file_row.pack(fill=tk.X, pady=(0, 6))
        file_row.columnconfigure(1, weight=1)

        self.file_btn = tk.Button(
            file_row, text="اختر ملف", command=self._load_file,
            bg="#89b4fa", fg="#1e1e2e", relief=tk.FLAT,
            font=("Tahoma", 10, "bold"), padx=12, pady=4,
            cursor="hand2", activebackground="#74c7ec")
        self.file_btn.grid(row=0, column=0, padx=(0, 10))

        self.file_label = tk.Label(file_row, text="لم يُختر ملف بعد",
                                   bg="#313244", fg="#6c7086",
                                   font=("Tahoma", 10))
        self.file_label.grid(row=0, column=1, sticky=tk.W)

        self.file_preview = scrolledtext.ScrolledText(
            body, height=4,
            font=("Menlo", 9),
            bg="#181825", fg="#a6e3a1",
            insertbackground="white",
            relief=tk.FLAT, bd=0,
            padx=10, pady=8,
            state=tk.DISABLED)
        self.file_preview.pack(fill=tk.X, pady=(0, 10))

        # ── Request section ──
        tk.Label(body, text="✏️  الطلب", bg="#1e1e2e", fg="#89b4fa",
                 font=("Tahoma", 11, "bold")).pack(anchor=tk.W, pady=(0, 4))

        req_wrap = tk.Frame(body, bg="#313244",
                            highlightbackground="#45475a", highlightthickness=1)
        req_wrap.pack(fill=tk.X, pady=(0, 8))

        self.request_text = scrolledtext.ScrolledText(
            req_wrap, height=4,
            font=("Tahoma", 11),
            bg="#313244", fg="#cdd6f4",
            insertbackground="#89b4fa",
            relief=tk.FLAT, bd=0,
            padx=12, pady=10,
            wrap=tk.WORD)
        self.request_text.pack(fill=tk.X)
        self.request_text.insert(tk.END, "مثال: خذ البيانات من الملف وكرر العملية لكل سطر")

        # ── Action buttons ──
        btn_row = tk.Frame(body, bg="#1e1e2e")
        btn_row.pack(fill=tk.X, pady=(0, 8))

        self.gen_btn = tk.Button(
            btn_row, text="✨ توليد الكود", command=self._generate,
            bg="#a6e3a1", fg="#1e1e2e", relief=tk.FLAT,
            font=("Tahoma", 11, "bold"), padx=16, pady=6,
            cursor="hand2", activebackground="#94e2d5")
        self.gen_btn.pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(
            btn_row, text="🔄 إعادة", command=self._generate,
            bg="#45475a", fg="#cdd6f4", relief=tk.FLAT,
            font=("Tahoma", 10), padx=12, pady=6,
            cursor="hand2", activebackground="#585b70").pack(side=tk.LEFT, padx=(0, 10))

        self.status_lbl = tk.Label(btn_row, text="", bg="#1e1e2e",
                                   fg="#f38ba8", font=("Tahoma", 10))
        self.status_lbl.pack(side=tk.LEFT)

        # ── Output code section ──
        out_header = tk.Frame(body, bg="#1e1e2e")
        out_header.pack(fill=tk.X, pady=(0, 4))
        tk.Label(out_header, text="💻  الكود المُنشأ", bg="#1e1e2e", fg="#89b4fa",
                 font=("Tahoma", 11, "bold")).pack(side=tk.LEFT)

        out_wrap = tk.Frame(body, bg="#181825",
                            highlightbackground="#45475a", highlightthickness=1)
        out_wrap.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        out_wrap.columnconfigure(0, weight=1)
        out_wrap.rowconfigure(0, weight=1)

        self.output_text = scrolledtext.ScrolledText(
            out_wrap,
            font=("Menlo", 10),
            bg="#181825", fg="#cdd6f4",
            insertbackground="#89b4fa",
            relief=tk.FLAT, bd=0,
            padx=14, pady=10,
            wrap=tk.WORD)
        self.output_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # ── Bottom action bar ──
        bottom = tk.Frame(self.win, bg="#181825", pady=10)
        bottom.pack(fill=tk.X, side=tk.BOTTOM)

        tk.Button(
            bottom, text="📋 نسخ الكود", command=self._copy_code,
            bg="#45475a", fg="#cdd6f4", relief=tk.FLAT,
            font=("Tahoma", 10, "bold"), padx=14, pady=6,
            cursor="hand2", activebackground="#585b70").pack(side=tk.LEFT, padx=(14, 6))

        tk.Button(
            bottom, text="✅ تطبيق على الكود الرئيسي", command=self._apply_code,
            bg="#a6e3a1", fg="#1e1e2e", relief=tk.FLAT,
            font=("Tahoma", 10, "bold"), padx=16, pady=6,
            cursor="hand2", activebackground="#94e2d5").pack(side=tk.LEFT, padx=4)

    def _load_file(self):
        path = filedialog.askopenfilename(
            title="اختر ملف نصي",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                self.file_content = f.read()
            self.file_label.config(text=f"✅  {os.path.basename(path)}", fg="#a6e3a1")
            self.file_preview.config(state=tk.NORMAL)
            self.file_preview.delete(1.0, tk.END)
            self.file_preview.insert(tk.END, self.file_content[:500] + ("..." if len(self.file_content) > 500 else ""))
            self.file_preview.config(state=tk.DISABLED)
        except Exception as e:
            messagebox.showerror("خطأ", f"تعذّر قراءة الملف:\n{e}", parent=self.win)

    def _generate(self):
        request = self.request_text.get(1.0, tk.END).strip()
        if not request:
            messagebox.showwarning("تنبيه", "الرجاء كتابة الطلب أولًا.", parent=self.win)
            return

        current_code = self.get_code_fn()
        system_msg = AIClient.build_system_prompt(current_code)

        user_content = request
        if self.file_content:
            user_content += f"\n\nمحتوى الملف:\n```\n{self.file_content}\n```"

        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_content},
        ]

        self.gen_btn.config(state=tk.DISABLED)
        self.status_lbl.config(text="⏳ جارٍ التوليد...", fg="#f9e2af")
        self.output_text.delete(1.0, tk.END)
        self.output_text.insert(tk.END, "جارٍ توليد الكود، يرجى الانتظار...")

        threading.Thread(target=self._fetch_code, args=(messages,), daemon=True).start()

    def _fetch_code(self, messages):
        reply = self.ai_client.send_message(messages)
        self.win.after(0, lambda: self._show_result(reply))

    def _show_result(self, reply: str):
        self.output_text.delete(1.0, tk.END)
        # Extract code block if present
        code_match = re.search(r"```(?:python)?\n(.*?)```", reply, re.DOTALL)
        if code_match:
            self.output_text.insert(tk.END, code_match.group(1).strip())
        else:
            self.output_text.insert(tk.END, reply)
        self.status_lbl.config(text="✅ تم التوليد", fg="#a6e3a1")
        self.gen_btn.config(state=tk.NORMAL)

    def _copy_code(self):
        code = self.output_text.get(1.0, tk.END).strip()
        self.win.clipboard_clear()
        self.win.clipboard_append(code)
        self.status_lbl.config(text="📋 تم النسخ!", fg="#89b4fa")

    def _apply_code(self):
        code = self.output_text.get(1.0, tk.END).strip()
        if not code:
            messagebox.showwarning("تنبيه", "لا يوجد كود لتطبيقه.", parent=self.win)
            return
        self.apply_code_fn(code)
        self.status_lbl.config(text="✅ تم التطبيق!", fg="#a6e3a1")


class SeleniumRecorder:
    def __init__(self):
        self.driver = None
        self.is_recording = False
        self.actions = []
        self.monitoring_thread = None
        self.last_url = ""
        self.last_page_source_hash = ""
        
        # Create GUI
        self.setup_gui()
        
    def setup_gui(self):
        """Setup the GUI interface"""
        self.root = tk.Tk()
        self.root.title("Selenium WebDriver Recorder")
        self.root.geometry("1000x700")
        
        # Main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(3, weight=1)
        
        # URL Frame
        url_frame = ttk.LabelFrame(main_frame, text="Browser Control", padding="5")
        url_frame.grid(row=0, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        url_frame.columnconfigure(1, weight=1)
        
        ttk.Label(url_frame, text="URL:").grid(row=0, column=0, padx=5, sticky=tk.W)
        self.url_var = tk.StringVar(value="https://httpbin.org/forms/post")
        self.url_entry = ttk.Entry(url_frame, textvariable=self.url_var, font=("Consolas", 10))
        self.url_entry.grid(row=0, column=1, padx=5, sticky=(tk.W, tk.E))
        
        # Browser buttons
        browser_buttons_frame = ttk.Frame(url_frame)
        browser_buttons_frame.grid(row=0, column=2, padx=5)
        
        self.launch_btn = ttk.Button(browser_buttons_frame, text="🚀 Launch Browser", 
                                   command=self.launch_browser)
        self.launch_btn.pack(side=tk.LEFT, padx=2)
        
        self.navigate_btn = ttk.Button(browser_buttons_frame, text="🔗 Navigate", 
                                     command=self.navigate_to_url, state=tk.DISABLED)
        self.navigate_btn.pack(side=tk.LEFT, padx=2)
        
        self.close_btn = ttk.Button(browser_buttons_frame, text="❌ Close Browser", 
                                  command=self.close_browser, state=tk.DISABLED)
        self.close_btn.pack(side=tk.LEFT, padx=2)
        
        # Recording Frame
        recording_frame = ttk.LabelFrame(main_frame, text="Recording Control", padding="5")
        recording_frame.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        
        self.record_btn = ttk.Button(recording_frame, text="🔴 Start Recording", 
                                   command=self.toggle_recording, state=tk.DISABLED)
        self.record_btn.pack(side=tk.LEFT, padx=5)
        
        self.clear_btn = ttk.Button(recording_frame, text="🗑️ Clear Actions", 
                                  command=self.clear_actions)
        self.clear_btn.pack(side=tk.LEFT, padx=5)
        
        self.save_btn = ttk.Button(recording_frame, text="💾 Save Code",
                                 command=self.save_code)
        self.save_btn.pack(side=tk.LEFT, padx=5)

        ttk.Separator(recording_frame, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8, pady=2)

        self.ai_chat_btn = ttk.Button(recording_frame, text="🤖 AI Chat",
                                      command=self.open_ai_chat)
        self.ai_chat_btn.pack(side=tk.LEFT, padx=2)

        self.ai_editor_btn = ttk.Button(recording_frame, text="⚡ AI Code Editor",
                                        command=self.open_ai_editor)
        self.ai_editor_btn.pack(side=tk.LEFT, padx=2)

        ttk.Button(recording_frame, text="⚙️ AI Settings",
                   command=lambda: AIConfigDialog(self.root)).pack(side=tk.LEFT, padx=2)

        # Status
        self.status_var = tk.StringVar(value="Ready - Click 'Launch Browser' to start")
        self.status_label = ttk.Label(recording_frame, textvariable=self.status_var, 
                                    foreground="blue")
        self.status_label.pack(side=tk.RIGHT, padx=5)
        
        # Actions Frame
        actions_frame = ttk.LabelFrame(main_frame, text="Recorded Actions", padding="5")
        actions_frame.grid(row=2, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=(0, 5))
        actions_frame.columnconfigure(0, weight=1)
        actions_frame.rowconfigure(0, weight=1)
        
        # Actions listbox with scrollbar
        self.actions_listbox = tk.Listbox(actions_frame, font=("Consolas", 9))
        actions_scrollbar = ttk.Scrollbar(actions_frame, orient=tk.VERTICAL, 
                                        command=self.actions_listbox.yview)
        self.actions_listbox.configure(yscrollcommand=actions_scrollbar.set)
        
        self.actions_listbox.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        actions_scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))
        
        # Generated Code Frame
        code_frame = ttk.LabelFrame(main_frame, text="Generated Python Selenium Code", padding="5")
        code_frame.grid(row=2, column=1, rowspan=2, sticky=(tk.W, tk.E, tk.N, tk.S))
        code_frame.columnconfigure(0, weight=1)
        code_frame.rowconfigure(0, weight=1)
        
        self.code_text = scrolledtext.ScrolledText(code_frame, font=("Consolas", 10), 
                                                 wrap=tk.WORD)
        self.code_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Instructions Frame
        instructions_frame = ttk.LabelFrame(main_frame, text="Instructions", padding="5")
        instructions_frame.grid(row=3, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(5, 0))
        
        instructions_text = """
1. Click 'Launch Browser' to start a new browser session
2. Navigate to any website using the URL field
3. Click 'Start Recording' to begin capturing interactions
4. Interact with the webpage (click, type, select, etc.)
5. View recorded actions in the list on the left
6. See generated Python Selenium code on the right
7. Save the generated code to a file when done

Note: Make sure you have ChromeDriver installed and in your PATH
"""
        instructions_label = ttk.Label(instructions_frame, text=instructions_text, 
                                     justify=tk.LEFT, font=("Arial", 9))
        instructions_label.pack(anchor=tk.W)
        
        # Initialize code display
        self.update_code_display()
        
    def launch_browser(self):
        """Launch a new browser session with WebDriver"""
        try:
            # Setup Chrome options
            chrome_options = Options()
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            
            # Try to launch Chrome WebDriver
            self.driver = webdriver.Chrome(options=chrome_options)
            
            # Execute script to hide automation indicators
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            self.driver.maximize_window()
            
            # Navigate to initial URL
            self.navigate_to_url()
            
            # Update UI state
            self.launch_btn.config(state=tk.DISABLED)
            self.navigate_btn.config(state=tk.NORMAL)
            self.close_btn.config(state=tk.NORMAL)
            self.record_btn.config(state=tk.NORMAL)
            
            self.update_status("Browser launched successfully! Ready to navigate and record.")
            
        except WebDriverException as e:
            error_msg = f"Failed to launch browser: {str(e)}\n\nMake sure ChromeDriver is installed and in your PATH."
            messagebox.showerror("Browser Launch Error", error_msg)
            self.update_status("Error: Failed to launch browser")
            
        except Exception as e:
            messagebox.showerror("Unexpected Error", f"An unexpected error occurred: {str(e)}")
            self.update_status("Error: Unexpected error occurred")
    
    def navigate_to_url(self):
        """Navigate to the specified URL"""
        if not self.driver:
            return
            
        try:
            url = self.url_var.get().strip()
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url
                self.url_var.set(url)
            
            self.driver.get(url)
            self.last_url = url
            
            # Wait for page to load
            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            self.update_status(f"Navigated to: {url}")
            
            # Always add navigation action (whether recording or not)
            # This ensures the initial URL is included in the generated code
            action = {
                'type': 'navigate',
                'url': url,
                'timestamp': datetime.now().strftime("%H:%M:%S")
            }
            self.add_action(action)
                
        except TimeoutException:
            self.update_status("Warning: Page took too long to load")
        except Exception as e:
            messagebox.showerror("Navigation Error", f"Failed to navigate: {str(e)}")
            self.update_status("Error: Navigation failed")
    
    def close_browser(self):
        """Close the browser and cleanup"""
        if self.is_recording:
            self.toggle_recording()
        
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None
        
        # Reset UI state
        self.launch_btn.config(state=tk.NORMAL)
        self.navigate_btn.config(state=tk.DISABLED)
        self.close_btn.config(state=tk.DISABLED)
        self.record_btn.config(state=tk.DISABLED)
        
        self.update_status("Browser closed. Ready to launch new session.")
    
    def toggle_recording(self):
        """Start or stop recording user interactions"""
        if not self.driver:
            return
        
        if self.is_recording:
            self.stop_recording()
        else:
            self.start_recording()
    
    def start_recording(self):
        """Start recording user interactions"""
        self.is_recording = True
        self.record_btn.config(text="⏹️ Stop Recording", style="Accent.TButton")
        self.update_status("🔴 RECORDING - Interact with the webpage to capture actions")
        
        # Re-inject JavaScript monitoring when recording starts
        if self.driver:
            self.inject_interaction_monitor()
        
        # Start monitoring thread
        self.monitoring_thread = threading.Thread(target=self.monitor_interactions, daemon=True)
        self.monitoring_thread.start()
    
    def stop_recording(self):
        """Stop recording user interactions"""
        self.is_recording = False
        self.record_btn.config(text="🔴 Start Recording", style="")
        self.update_status(f"Recording stopped. Captured {len(self.actions)} actions.")
    
    def inject_interaction_monitor(self):
        """Inject JavaScript to monitor all user interactions"""
        try:
            js_code = """
            if (window.seleniumRecorderInitialized) return;
            window.seleniumRecorderInitialized = true;

            window.seleniumRecorderEvents = [];
            window.seleniumInputTracking = new Map();

            function getElementSelector(el) {
                if (el.id) return '#' + el.id;
                if (el.name) return '[name="' + el.name + '"]';
                if (el.className && typeof el.className === 'string') {
                    var cls = el.className.trim().split(/\\s+/);
                    if (cls.length > 0 && cls[0]) return '.' + cls[0];
                }
                for (var attr of ['data-test', 'data-testid', 'data-cy']) {
                    var v = el.getAttribute(attr);
                    if (v) return '[' + attr + '="' + v + '"]';
                }
                return el.tagName.toLowerCase();
            }

            function push(evt) { window.seleniumRecorderEvents.push(evt); }

            // --- Text input (debounced) ---
            function trackInput(el) {
                var sel = getElementSelector(el);
                var t = window.seleniumInputTracking.get(sel);
                if (t) clearTimeout(t);
                window.seleniumInputTracking.set(sel, setTimeout(function() {
                    if (el.value && el.value.trim().length > 0) {
                        push({type:'text_input', value:el.value, selector:sel,
                              elementType:el.type||'text', tagName:el.tagName.toLowerCase(),
                              timestamp:Date.now()});
                    }
                }, 1000));
            }
            document.addEventListener('input', function(e) {
                var tag = e.target.tagName.toLowerCase();
                if (tag === 'input' || tag === 'textarea') trackInput(e.target);
            }, true);

            // --- Click ---
            document.addEventListener('click', function(e) {
                var el = e.target;
                var tag = el.tagName.toLowerCase();
                // Skip text inputs (handled by input tracking)
                if (tag === 'textarea') return;
                if (tag === 'input' && ['text','email','password','search','url','tel','number'].indexOf(el.type) !== -1) return;
                push({type:'click', selector:getElementSelector(el), tagName:tag,
                      elementType:el.type||'', text:(el.textContent||'').trim().substring(0,50),
                      href:el.href||'', checked:el.checked, timestamp:Date.now()});
            }, true);

            // --- Double-click ---
            document.addEventListener('dblclick', function(e) {
                var el = e.target;
                push({type:'double_click', selector:getElementSelector(el),
                      tagName:el.tagName.toLowerCase(),
                      text:(el.textContent||'').trim().substring(0,50), timestamp:Date.now()});
            }, true);

            // --- Right-click ---
            document.addEventListener('contextmenu', function(e) {
                var el = e.target;
                push({type:'right_click', selector:getElementSelector(el),
                      tagName:el.tagName.toLowerCase(), timestamp:Date.now()});
            }, true);

            // --- Scroll (debounced) ---
            (function() {
                var st = null;
                window.addEventListener('scroll', function() {
                    if (st) clearTimeout(st);
                    st = setTimeout(function() {
                        push({type:'scroll', scrollX:Math.round(window.scrollX),
                              scrollY:Math.round(window.scrollY), timestamp:Date.now()});
                    }, 500);
                }, true);
            })();

            // --- Select / dropdown change ---
            document.addEventListener('change', function(e) {
                var el = e.target;
                if (el.tagName.toLowerCase() === 'select') {
                    var opt = el.options[el.selectedIndex];
                    push({type:'select_change', selector:getElementSelector(el),
                          value:opt.value, text:opt.text, timestamp:Date.now()});
                }
            }, true);

            // --- Drag & Drop ---
            (function() {
                var src = null;
                document.addEventListener('dragstart', function(e) {
                    src = {selector:getElementSelector(e.target), tagName:e.target.tagName.toLowerCase()};
                }, true);
                document.addEventListener('drop', function(e) {
                    if (src) {
                        push({type:'drag_drop', sourceSelector:src.selector,
                              targetSelector:getElementSelector(e.target), timestamp:Date.now()});
                        src = null;
                    }
                }, true);
            })();

            // --- Special keys ---
            document.addEventListener('keydown', function(e) {
                var key = e.key;
                var specials = ['Enter','Tab','Escape','Backspace','Delete',
                    'ArrowUp','ArrowDown','ArrowLeft','ArrowRight',
                    'Home','End','PageUp','PageDown',
                    'F1','F2','F3','F4','F5','F6','F7','F8','F9','F10','F11','F12'];
                if (specials.indexOf(key) !== -1 || e.ctrlKey || e.altKey || e.metaKey) {
                    push({type:'special_key', key:key, ctrlKey:e.ctrlKey, shiftKey:e.shiftKey,
                          altKey:e.altKey, metaKey:e.metaKey,
                          selector:getElementSelector(e.target),
                          tagName:e.target.tagName.toLowerCase(), timestamp:Date.now()});
                }
            }, true);

            // --- Form submit ---
            document.addEventListener('submit', function(e) {
                push({type:'form_submit', selector:getElementSelector(e.target), timestamp:Date.now()});
            }, true);

            console.log('Selenium Recorder: Full interaction monitoring initialized');
            """

            self.driver.execute_script(js_code)
        except Exception as e:
            print(f"Failed to inject interaction monitor: {e}")
    
    def monitor_interactions(self):
        """Monitor browser for user interactions"""
        last_url = ""
        known_iframes = set()

        while self.is_recording and self.driver:
            try:
                current_url = self.driver.current_url

                # Detect URL changes (navigation)
                if current_url != last_url and last_url:
                    action = {
                        'type': 'navigate',
                        'url': current_url,
                        'timestamp': datetime.now().strftime("%H:%M:%S")
                    }
                    self.add_action(action)
                    # Re-inject JS on new pages
                    self.inject_interaction_monitor()
                    known_iframes.clear()
                last_url = current_url

                # Collect events from the main frame
                self.check_js_events()

                # Detect iframes and inject JS / collect events from them
                try:
                    iframes = self.driver.find_elements(By.TAG_NAME, "iframe")
                    for i, iframe in enumerate(iframes):
                        try:
                            self.driver.switch_to.frame(iframe)
                            if i not in known_iframes:
                                self.inject_interaction_monitor()
                                known_iframes.add(i)
                            self.check_js_events(frame_index=i)
                            self.driver.switch_to.default_content()
                        except Exception:
                            self.driver.switch_to.default_content()
                except Exception:
                    pass

                time.sleep(0.5)

            except Exception as e:
                if self.is_recording:
                    print(f"Monitoring error: {e}")
                break
    
    def check_js_events(self, frame_index=None):
        """Collect and process events captured by JavaScript"""
        try:
            events = self.driver.execute_script("return window.seleniumRecorderEvents || [];")
            self.driver.execute_script("window.seleniumRecorderEvents = [];")

            for event_data in events:
                if frame_index is not None:
                    event_data['_frame_index'] = frame_index
                self.process_js_event(event_data)

        except Exception as e:
            print(f"Error checking JS events: {e}")

    def process_js_event(self, event_data):
        """Process events captured by JavaScript"""
        try:
            event_type = event_data.get('type')
            ts = datetime.now().strftime("%H:%M:%S")
            frame_index = event_data.get('_frame_index')
            action = None

            if event_type == 'text_input':
                selector = event_data.get('selector', '')
                value = event_data.get('value', '')
                if not self.is_duplicate_input(selector, value):
                    action = {
                        'type': 'type_text', 'selector': selector,
                        'value': value, 'input_type': event_data.get('elementType', 'text'),
                        'timestamp': ts
                    }

            elif event_type == 'click':
                selector = event_data.get('selector', '')
                tag = event_data.get('tagName', '')
                etype = event_data.get('elementType', '')

                if tag == 'input' and etype in ('checkbox', 'radio'):
                    action = {
                        'type': f'click_{etype}', 'selector': selector,
                        'checked': event_data.get('checked', False), 'timestamp': ts
                    }
                elif tag == 'input' and etype == 'submit':
                    action = {'type': 'click_submit', 'selector': selector, 'timestamp': ts}
                elif tag == 'button':
                    action = {
                        'type': 'click_button', 'selector': selector,
                        'text': event_data.get('text', ''), 'timestamp': ts
                    }
                elif tag == 'a':
                    action = {
                        'type': 'click_link', 'selector': selector,
                        'href': event_data.get('href', ''),
                        'text': event_data.get('text', ''), 'timestamp': ts
                    }
                elif tag == 'select':
                    pass  # Handled by select_change
                else:
                    action = {
                        'type': 'click_element', 'selector': selector,
                        'tag': tag, 'text': event_data.get('text', ''), 'timestamp': ts
                    }

            elif event_type == 'double_click':
                action = {
                    'type': 'double_click', 'selector': event_data.get('selector', ''),
                    'text': event_data.get('text', ''), 'timestamp': ts
                }

            elif event_type == 'right_click':
                action = {
                    'type': 'right_click', 'selector': event_data.get('selector', ''),
                    'timestamp': ts
                }

            elif event_type == 'scroll':
                action = {
                    'type': 'scroll',
                    'scrollX': event_data.get('scrollX', 0),
                    'scrollY': event_data.get('scrollY', 0),
                    'timestamp': ts
                }

            elif event_type == 'select_change':
                action = {
                    'type': 'select_option', 'selector': event_data.get('selector', ''),
                    'value': event_data.get('value', ''),
                    'text': event_data.get('text', ''), 'timestamp': ts
                }

            elif event_type == 'drag_drop':
                action = {
                    'type': 'drag_drop',
                    'sourceSelector': event_data.get('sourceSelector', ''),
                    'targetSelector': event_data.get('targetSelector', ''),
                    'timestamp': ts
                }

            elif event_type == 'special_key':
                action = {
                    'type': 'keypress', 'key': event_data.get('key', ''),
                    'selector': event_data.get('selector', ''),
                    'modifiers': {
                        'ctrl': event_data.get('ctrlKey', False),
                        'shift': event_data.get('shiftKey', False),
                        'alt': event_data.get('altKey', False),
                        'meta': event_data.get('metaKey', False)
                    },
                    'timestamp': ts
                }

            elif event_type == 'form_submit':
                action = {
                    'type': 'submit_form', 'selector': event_data.get('selector', ''),
                    'timestamp': ts
                }

            if action:
                if frame_index is not None:
                    action['frame_index'] = frame_index
                self.add_action(action)

        except Exception as e:
            print(f"Error processing JS event: {e}")
    
    def add_action(self, action):
        """Add an action to the list and update displays"""
        # Avoid duplicate consecutive actions
        if self.actions and self.actions[-1].get('type') == action.get('type'):
            if self.actions[-1].get('selector') == action.get('selector'):
                # Update the last action instead of adding duplicate
                self.actions[-1] = action
                self.update_actions_display()
                self.update_code_display()
                return
        
        self.actions.append(action)
        
        # Update UI in main thread
        self.root.after(0, self.update_actions_display)
        self.root.after(0, self.update_code_display)
    
    def update_actions_display(self):
        """Update the actions listbox"""
        self.actions_listbox.delete(0, tk.END)
        
        for i, action in enumerate(self.actions):
            display_text = self.format_action_display(action)
            self.actions_listbox.insert(tk.END, f"{i+1}. {display_text}")
        
        # Auto-scroll to bottom
        if self.actions:
            self.actions_listbox.see(tk.END)
    
    def format_action_display(self, action):
        """Format action for display in the listbox"""
        action_type = action['type']
        timestamp = action['timestamp']
        frame = f" [iframe {action['frame_index']}]" if 'frame_index' in action else ""

        if action_type == 'navigate':
            return f"[{timestamp}] Navigate to: {action['url']}"
        elif action_type == 'type_text':
            return f"[{timestamp}]{frame} Type '{action['value']}' in {action['selector']}"
        elif action_type == 'click_button':
            return f"[{timestamp}]{frame} Click button: {action['selector']}"
        elif action_type == 'click_link':
            return f"[{timestamp}]{frame} Click link: {action['selector']}"
        elif action_type in ['click_checkbox', 'click_radio']:
            state = "checked" if action.get('checked') else "unchecked"
            return f"[{timestamp}]{frame} {action_type.replace('_', ' ').title()}: {action['selector']} ({state})"
        elif action_type == 'select_option':
            return f"[{timestamp}]{frame} Select '{action['text']}' from {action['selector']}"
        elif action_type == 'click_submit':
            return f"[{timestamp}]{frame} Click submit: {action['selector']}"
        elif action_type == 'keypress':
            modifiers = action.get('modifiers', {})
            modifier_text = ""
            if modifiers.get('ctrl'): modifier_text += "Ctrl+"
            if modifiers.get('shift'): modifier_text += "Shift+"
            if modifiers.get('alt'): modifier_text += "Alt+"
            if modifiers.get('meta'): modifier_text += "Meta+"
            return f"[{timestamp}]{frame} Press {modifier_text}{action['key']} in {action['selector']}"
        elif action_type == 'double_click':
            return f"[{timestamp}]{frame} Double-click: {action['selector']}"
        elif action_type == 'right_click':
            return f"[{timestamp}]{frame} Right-click: {action['selector']}"
        elif action_type == 'scroll':
            return f"[{timestamp}] Scroll to ({action['scrollX']}, {action['scrollY']})"
        elif action_type == 'drag_drop':
            return f"[{timestamp}]{frame} Drag {action['sourceSelector']} -> {action['targetSelector']}"
        else:
            return f"[{timestamp}]{frame} {action_type}: {action.get('selector', 'N/A')}"
    
    def update_code_display(self):
        """Update the generated code display"""
        code = self.generate_python_code()
        
        self.code_text.delete(1.0, tk.END)
        self.code_text.insert(1.0, code)
    
    def _needs_action_chains(self):
        """Check if any action requires ActionChains"""
        return any(a['type'] in ('double_click', 'right_click', 'drag_drop')
                   for a in self.actions)

    def generate_python_code(self):
        """Generate Python Selenium code from recorded actions"""
        if not self.actions:
            return """# No actions recorded yet.
# 1. Launch browser
# 2. Navigate to a website
# 3. Start recording
# 4. Interact with the webpage
# 5. Generated code will appear here"""

        imports = [
            "#!/usr/bin/env python3",
            '"""',
            "Generated Selenium WebDriver script",
            f"Created on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total actions: {len(self.actions)}",
            '"""',
            "",
            "from selenium import webdriver",
            "from selenium.webdriver.common.by import By",
            "from selenium.webdriver.support.ui import WebDriverWait, Select",
            "from selenium.webdriver.support import expected_conditions as EC",
            "from selenium.webdriver.common.keys import Keys",
            "from selenium.webdriver.chrome.options import Options",
        ]

        if self._needs_action_chains():
            imports.append("from selenium.webdriver.common.action_chains import ActionChains")

        imports.append("import time")

        code_lines = imports + [
            "",
            "def main():",
            "    # Setup Chrome options",
            "    chrome_options = Options()",
            "    chrome_options.add_argument('--disable-blink-features=AutomationControlled')",
            "    chrome_options.add_experimental_option('excludeSwitches', ['enable-automation'])",
            "    chrome_options.add_experimental_option('useAutomationExtension', False)",
            "",
            "    # Initialize WebDriver",
            "    driver = webdriver.Chrome(options=chrome_options)",
            "    wait = WebDriverWait(driver, 10)",
            "",
            "    try:",
            "        driver.maximize_window()",
            ""
        ]

        current_frame = None
        for i, action in enumerate(self.actions):
            # Handle iframe switching
            action_frame = action.get('frame_index')
            if action_frame != current_frame:
                if current_frame is not None:
                    code_lines.append("        driver.switch_to.default_content()")
                if action_frame is not None:
                    code_lines.append(f"        driver.switch_to.frame(driver.find_elements(By.TAG_NAME, 'iframe')[{action_frame}])")
                current_frame = action_frame

            code_lines.append(f"        # Action {i+1}: {action['type']} at {action['timestamp']}")
            code_lines.extend(self.generate_action_code(action))
            code_lines.append("")

        # Switch back if we ended inside a frame
        if current_frame is not None:
            code_lines.append("        driver.switch_to.default_content()")
            code_lines.append("")

        code_lines.extend([
            "        # Wait to see results",
            "        time.sleep(3)",
            "",
            "    except Exception as e:",
            "        print(f'Error: {e}')",
            "    finally:",
            "        # Close browser",
            "        driver.quit()",
            "",
            "if __name__ == '__main__':",
            "    main()"
        ])

        return "\n".join(code_lines)
    
    def generate_action_code(self, action):
        """Generate code lines for a specific action"""
        lines = []
        action_type = action['type']
        selector = action.get('selector', '')

        # Convert selector to By locator
        by_locator = self.selector_to_by(selector) if selector else None

        if action_type == 'navigate':
            lines.append(f"        driver.get('{action['url']}')")
            lines.append("        wait.until(EC.presence_of_element_located((By.TAG_NAME, 'body')))")

        elif action_type == 'type_text':
            lines.append(f"        element = wait.until(EC.element_to_be_clickable({by_locator}))")
            lines.append("        element.clear()")
            lines.append(f"        element.send_keys('{self.escape_string(action['value'])}')")

        elif action_type == 'keypress':
            lines.append(f"        element = wait.until(EC.element_to_be_clickable({by_locator}))")
            key = action['key']
            modifiers = action.get('modifiers', {})

            if key == 'Enter':
                lines.append("        element.send_keys(Keys.RETURN)")
            elif key == 'Tab':
                lines.append("        element.send_keys(Keys.TAB)")
            elif key == 'Escape':
                lines.append("        element.send_keys(Keys.ESCAPE)")
            elif key == 'Backspace':
                lines.append("        element.send_keys(Keys.BACKSPACE)")
            elif key == 'Delete':
                lines.append("        element.send_keys(Keys.DELETE)")
            elif key.startswith('Arrow'):
                arrow_key = key.replace('Arrow', '').upper()
                lines.append(f"        element.send_keys(Keys.ARROW_{arrow_key})")
            else:
                key_combination = []
                if modifiers.get('ctrl'): key_combination.append("Keys.CONTROL")
                if modifiers.get('shift'): key_combination.append("Keys.SHIFT")
                if modifiers.get('alt'): key_combination.append("Keys.ALT")
                if modifiers.get('meta'): key_combination.append("Keys.META")

                if key_combination:
                    key_combination.append(f"'{key}'")
                    lines.append(f"        element.send_keys({', '.join(key_combination)})")
                else:
                    lines.append(f"        element.send_keys('{self.escape_string(key)}')")

        elif action_type in ['click_button', 'click_link', 'click_element', 'click_submit']:
            lines.append(f"        element = wait.until(EC.element_to_be_clickable({by_locator}))")
            lines.append("        element.click()")

        elif action_type in ['click_checkbox', 'click_radio']:
            lines.append(f"        element = wait.until(EC.element_to_be_clickable({by_locator}))")
            if action.get('checked') is not None:
                lines.append(f"        if element.is_selected() != {action['checked']}:")
                lines.append("            element.click()")
            else:
                lines.append("        element.click()")

        elif action_type == 'select_option':
            lines.append(f"        select_element = wait.until(EC.presence_of_element_located({by_locator}))")
            lines.append("        select = Select(select_element)")
            if action.get('value'):
                lines.append(f"        select.select_by_value('{self.escape_string(action['value'])}')")
            else:
                lines.append(f"        select.select_by_visible_text('{self.escape_string(action['text'])}')")

        elif action_type in ['submit_form', 'form_submit']:
            lines.append(f"        form = wait.until(EC.presence_of_element_located({by_locator}))")
            lines.append("        form.submit()")

        elif action_type == 'double_click':
            lines.append(f"        element = wait.until(EC.element_to_be_clickable({by_locator}))")
            lines.append("        ActionChains(driver).double_click(element).perform()")

        elif action_type == 'right_click':
            lines.append(f"        element = wait.until(EC.element_to_be_clickable({by_locator}))")
            lines.append("        ActionChains(driver).context_click(element).perform()")

        elif action_type == 'scroll':
            sx = action.get('scrollX', 0)
            sy = action.get('scrollY', 0)
            lines.append(f"        driver.execute_script('window.scrollTo({sx}, {sy})')")

        elif action_type == 'drag_drop':
            src_locator = self.selector_to_by(action.get('sourceSelector', ''))
            tgt_locator = self.selector_to_by(action.get('targetSelector', ''))
            lines.append(f"        source = wait.until(EC.presence_of_element_located({src_locator}))")
            lines.append(f"        target = wait.until(EC.presence_of_element_located({tgt_locator}))")
            lines.append("        ActionChains(driver).drag_and_drop(source, target).perform()")

        # Add a small wait after each action
        lines.append("        time.sleep(0.5)")

        return lines
    
    def selector_to_by(self, selector):
        """Convert CSS selector to Selenium By locator"""
        if selector.startswith('#'):
            return f"(By.ID, '{selector[1:]}')"
        elif selector.startswith('.'):
            return f"(By.CLASS_NAME, '{selector[1:]}')"
        elif selector.startswith('[') and '=' in selector:
            # Parse attribute selector like [name='username']
            match = re.match(r'\[(\w+)=\'([^\']+)\'\]', selector) or re.match(r'\[(\w+)="([^"]+)"\]', selector)
            if match:
                attr, value = match.groups()
                if attr == 'name':
                    return f"(By.NAME, '{value}')"
                else:
                    return f"(By.CSS_SELECTOR, '{selector}')"
        elif ':nth-of-type' in selector:
            return f"(By.CSS_SELECTOR, '{selector}')"
        else:
            return f"(By.TAG_NAME, '{selector}')"
    
    def escape_string(self, text):
        """Escape special characters in strings"""
        return text.replace("'", "\\'").replace('"', '\\"')
    
    def is_duplicate_input(self, selector, value):
        """Check if this input is a duplicate of the last action"""
        if not self.actions:
            return False
            
        last_action = self.actions[-1]
        return (last_action.get('type') == 'type_text' and 
                last_action.get('selector') == selector and 
                last_action.get('value') == value)
    
    def clear_actions(self):
        """Clear all recorded actions"""
        self.actions = []
        self.update_actions_display()
        self.update_code_display()
        self.update_status("All actions cleared")
    
    def save_code(self):
        """Save generated code to a file"""
        code = self.generate_python_code()
        
        filename = filedialog.asksaveasfilename(
            defaultextension=".py",
            filetypes=[("Python files", "*.py"), ("All files", "*.*")],
            title="Save Selenium Code"
        )
        
        if filename:
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    f.write(code)
                self.update_status(f"Code saved to: {filename}")
                messagebox.showinfo("Success", f"Code saved successfully to:\n{filename}")
            except Exception as e:
                messagebox.showerror("Save Error", f"Failed to save file:\n{str(e)}")
    
    def update_status(self, message):
        """Update the status label"""
        self.status_var.set(message)
        print(f"Status: {message}")  # Also print to console
    
    def open_ai_chat(self):
        """Open the AI chat window"""
        AIChatWindow(self.root, self.generate_python_code)

    def open_ai_editor(self):
        """Open the AI code editor window"""
        AICodeEditorWindow(self.root, self.generate_python_code, self.apply_ai_code)

    def apply_ai_code(self, code: str):
        """Replace the code display with AI-generated code"""
        self.code_text.delete(1.0, tk.END)
        self.code_text.insert(1.0, code)
        self.update_status("✅ تم تطبيق الكود المُنشأ من الذكاء الاصطناعي")

    def run(self):
        """Start the GUI application"""
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.root.mainloop()
    
    def on_closing(self):
        """Handle application closing"""
        if self.driver:
            self.close_browser()
        self.root.destroy()

def check_dependencies():
    """Check if required dependencies are installed"""
    try:
        import selenium
        print(f"Selenium version: {selenium.__version__}")
    except ImportError:
        print("Selenium not found. Installing...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "selenium"])

    # Verify browser driver modules are available (without launching a browser)
    for browser, module in [("Chrome", "selenium.webdriver.chrome.service"),
                            ("Firefox", "selenium.webdriver.firefox.service"),
                            ("Edge", "selenium.webdriver.edge.service")]:
        try:
            __import__(module)
            print(f"{browser} WebDriver module available")
        except ImportError:
            print(f"Warning: {browser} WebDriver module not available")

if __name__ == "__main__":
    print("🎭 Selenium WebDriver Interaction Recorder")
    print("=" * 50)
    
    # Check dependencies
    print("Checking dependencies...")
    check_dependencies()
    
    print("\nStarting application...")
    print("This tool will:")
    print("1. Launch a real Chrome browser controlled by Selenium")
    print("2. Record your interactions with web pages")
    print("3. Generate Python Selenium code for automation")
    
    try:
        app = SeleniumRecorder()
        app.run()
    except KeyboardInterrupt:
        print("\nApplication interrupted by user")
    except Exception as e:
        print(f"Application error: {e}")
        import traceback
        traceback.print_exc()