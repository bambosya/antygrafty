import json
import os
import subprocess
import threading
import tkinter as tk
import tkinter.messagebox as messagebox
from tkinter import filedialog, ttk
from urllib import request
from urllib.error import URLError


DEFAULT_ENDPOINT = os.environ.get("ANTYGRAFTY_ENDPOINT", "http://localhost:11434")
DEFAULT_MODEL = os.environ.get("ANTYGRAFTY_MODEL", "qwen2.5-coder:7b")
MAX_CONTEXT_BYTES = 120_000
IGNORED_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "dist", "build"}
TEXT_SUFFIXES = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".scss", ".json",
    ".md", ".txt", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".sh", ".bash",
    ".zsh", ".go", ".rs", ".c", ".h", ".cpp", ".hpp", ".java", ".kt", ".rb",
    ".php", ".sql", ".xml", ".csv",
}


class OllamaClient:
    def __init__(self, endpoint=DEFAULT_ENDPOINT, model=DEFAULT_MODEL):
        self.endpoint = endpoint.rstrip("/")
        self.model = model

    def chat(self, messages, on_token=None):
        payload = json.dumps({
            "model": self.model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": 0.2},
        }).encode("utf-8")
        req = request.Request(
            f"{self.endpoint}/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=300) as response:
                full = []
                for raw_line in response:
                    if not raw_line.strip():
                        continue
                    event = json.loads(raw_line)
                    token = event.get("message", {}).get("content", "")
                    if token:
                        full.append(token)
                        if on_token:
                            on_token(token)
                return "".join(full)
        except URLError as exc:
            raise RuntimeError(
                f"Cannot connect to Ollama at {self.endpoint}. "
                "Start Ollama and confirm the model is installed."
            ) from exc


class IdeApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Antygrafty")
        self.geometry("1320x820")
        self.configure(bg="#101217")

        self.project_dir = None
        self.open_files = {}
        self.chat_history = []
        self.client = OllamaClient()
        self.setup_styles()
        self.build_ui()
        self.bind_all("<Control-s>", lambda _event: self.save_current())
        self.bind_all("<Control-o>", lambda _event: self.open_folder())

    def setup_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", background="#101217", foreground="#e5e7eb")
        style.configure("TFrame", background="#101217")
        style.configure("TLabel", background="#101217", foreground="#e5e7eb")
        style.configure("TButton", background="#20242c", foreground="#f5f5f5", borderwidth=0)
        style.map("TButton", background=[("active", "#303642")])
        style.configure("Treeview", background="#15181f", foreground="#d8dde7",
                        fieldbackground="#15181f", borderwidth=0)
        style.map("Treeview", background=[("selected", "#303a49")])
        style.configure("TNotebook", background="#101217", borderwidth=0)
        style.configure("TNotebook.Tab", background="#1a1d24", foreground="#cbd0da",
                        padding=(10, 6), borderwidth=0)
        style.map("TNotebook.Tab", background=[("selected", "#252a34")])

    def build_ui(self):
        toolbar = ttk.Frame(self)
        toolbar.pack(side=tk.TOP, fill=tk.X, padx=8, pady=6)
        ttk.Button(toolbar, text="Open Folder", command=self.open_folder).pack(side=tk.LEFT)
        ttk.Button(toolbar, text="Save", command=self.save_current).pack(side=tk.LEFT, padx=6)
        ttk.Button(toolbar, text="Terminal", command=self.focus_terminal).pack(side=tk.LEFT)

        self.status = ttk.Label(toolbar, text="No folder opened")
        self.status.pack(side=tk.RIGHT)

        work = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        work.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        left = ttk.Frame(work)
        left.configure(width=220)
        work.add(left, weight=1)
        ttk.Label(left, text="EXPLORER", foreground="#969dab").pack(anchor=tk.W, pady=(4, 6), padx=8)
        self.tree = ttk.Treeview(left, show="tree", selectmode="browse")
        self.tree.pack(fill=tk.BOTH, expand=True)
        self.tree.bind("<Double-1>", self.on_tree_double_click)

        center_right = ttk.PanedWindow(work, orient=tk.HORIZONTAL)
        work.add(center_right, weight=5)

        center = ttk.PanedWindow(center_right, orient=tk.VERTICAL)
        center_right.add(center, weight=3)

        editor_area = ttk.Frame(center)
        center.add(editor_area, weight=4)
        self.notebook = ttk.Notebook(editor_area)
        self.notebook.pack(fill=tk.BOTH, expand=True)
        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab_changed)

        terminal_area = ttk.Frame(center)
        center.add(terminal_area, weight=1)
        terminal_header = ttk.Frame(terminal_area)
        terminal_header.pack(fill=tk.X)
        ttk.Label(terminal_header, text="TERMINAL", foreground="#969dab").pack(side=tk.LEFT, padx=8)
        ttk.Button(terminal_header, text="Run", command=self.run_terminal_command).pack(side=tk.RIGHT, padx=8)
        self.terminal_output = tk.Text(
            terminal_area, bg="#0b0d11", fg="#d4d8e1",
            font=("DejaVu Sans Mono", 10), relief=tk.FLAT, padx=8, pady=8,
        )
        self.terminal_output.pack(fill=tk.BOTH, expand=True)
        command_frame = ttk.Frame(terminal_area)
        command_frame.pack(fill=tk.X)
        ttk.Label(command_frame, text="$").pack(side=tk.LEFT, padx=(8, 4))
        self.terminal_command = tk.Entry(
            command_frame, bg="#0b0d11", fg="#d4d8e1", insertbackground="#d4d8e1",
            relief=tk.FLAT, font=("DejaVu Sans Mono", 10),
        )
        self.terminal_command.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8), pady=4)
        self.terminal_command.bind("<Return>", lambda _event: self.run_terminal_command())

        right = ttk.Frame(center_right)
        center_right.add(right, weight=1)
        ttk.Label(right, text="AI CHAT", foreground="#969dab").pack(anchor=tk.W, pady=(4, 6), padx=8)

        model_frame = ttk.Frame(right)
        model_frame.pack(fill=tk.X, padx=8)
        ttk.Label(model_frame, text="Model").pack(side=tk.LEFT)
        self.model_entry = tk.Entry(
            model_frame, bg="#1a1d24", fg="#e5e7eb", insertbackground="#e5e7eb",
            relief=tk.FLAT, highlightthickness=1, highlightbackground="#303642",
        )
        self.model_entry.insert(0, DEFAULT_MODEL)
        self.model_entry.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(8, 0), ipady=3)

        self.chat = tk.Text(
            right, bg="#15181f", fg="#dfe3ea", insertbackground="#dfe3ea",
            relief=tk.FLAT, padx=10, pady=10, font=("DejaVu Sans", 10),
            wrap=tk.WORD,
        )
        self.chat.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        self.chat.configure(state=tk.DISABLED)

        prompt_frame = ttk.Frame(right)
        prompt_frame.pack(fill=tk.X, padx=8, pady=(0, 8))
        self.prompt = tk.Text(
            prompt_frame, height=4, bg="#1a1d24", fg="#f1f3f7",
            insertbackground="#f1f3f7", relief=tk.FLAT, padx=8, pady=8,
        )
        self.prompt.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.prompt.bind("<Control-Return>", lambda _event: self.send_chat())
        ttk.Button(prompt_frame, text="Send", command=self.send_chat).pack(side=tk.LEFT, padx=(6, 0))

    def open_folder(self):
        folder = filedialog.askdirectory(title="Open project folder")
        if not folder:
            return
        self.project_dir = folder
        self.status.configure(text=folder)
        self.refresh_tree()
        self.append_terminal(f"Project: {folder}")

    def refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        if not self.project_dir:
            return
        root = self.tree.insert("", tk.END, text=os.path.basename(self.project_dir), open=True,
                                values=(self.project_dir,))
        self.populate_tree(root, self.project_dir)

    def populate_tree(self, parent, path):
        try:
            entries = sorted(os.listdir(path),
                             key=lambda name: (not os.path.isdir(os.path.join(path, name)), name.lower()))
        except OSError:
            return
        for name in entries:
            if name.startswith(".") or name in IGNORED_DIRS:
                continue
            full_path = os.path.join(path, name)
            node = self.tree.insert(parent, tk.END, text=name, values=(full_path,))
            if os.path.isdir(full_path):
                self.tree.item(node, open=True)
                self.populate_tree(node, full_path)

    def on_tree_double_click(self, _event):
        selection = self.tree.selection()
        if not selection:
            return
        path = self.tree.item(selection[0], "values")[0]
        if os.path.isfile(path):
            self.open_file(path)

    def open_file(self, path):
        if path in self.open_files:
            self.notebook.select(self.open_files[path]["tab"])
            return
        try:
            with open(path, "r", encoding="utf-8") as handle:
                content = handle.read()
        except (OSError, UnicodeDecodeError):
            messagebox.showerror("Cannot open file", f"Antygrafty cannot read:\n{path}")
            return

        tab = ttk.Frame(self.notebook)
        title = os.path.basename(path)
        self.notebook.add(tab, text=title)
        editor = tk.Text(
            tab, bg="#171a21", fg="#e1e5ed", insertbackground="#e1e5ed",
            relief=tk.FLAT, padx=12, pady=10, undo=True, maxundo=-1,
            font=("DejaVu Sans Mono", 11), wrap=tk.NONE,
        )
        editor.pack(fill=tk.BOTH, expand=True)
        editor.insert("1.0", content)
        editor.edit_reset()
        self.open_files[path] = {"tab": tab, "editor": editor}
        self.notebook.select(tab)

    def on_tab_changed(self, _event):
        tab = self.notebook.select()
        if tab:
            title = self.notebook.tab(tab, "text")
            self.status.configure(text=f"Editing {title}")

    def save_current(self):
        tab = self.notebook.select()
        if not tab:
            return
        path = next((path for path, item in self.open_files.items() if str(item["tab"]) == str(tab)), None)
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(self.open_files[path]["editor"].get("1.0", tk.END))
            self.append_terminal(f"Saved {path}")
        except OSError as exc:
            messagebox.showerror("Save failed", str(exc))

    def append_chat(self, role, text):
        self.chat.configure(state=tk.NORMAL)
        self.chat.insert(tk.END, f"{role}\n", ("bold",))
        self.chat.insert(tk.END, f"{text}\n\n")
        self.chat.tag_configure("bold", font=("DejaVu Sans", 10, "bold"),
                                foreground="#8cb4ff" if role == "You" else "#a9dfc7")
        self.chat.configure(state=tk.DISABLED)
        self.chat.see(tk.END)

    def project_context(self):
        if not self.project_dir:
            return ""
        parts = []
        remaining = MAX_CONTEXT_BYTES
        for root, dirs, files in os.walk(self.project_dir):
            dirs[:] = [name for name in dirs if name not in IGNORED_DIRS and not name.startswith(".")]
            for name in sorted(files):
                path = os.path.join(root, name)
                if os.path.splitext(name)[1].lower() not in TEXT_SUFFIXES:
                    continue
                try:
                    size = os.path.getsize(path)
                    if size > 30_000:
                        continue
                    with open(path, "r", encoding="utf-8") as handle:
                        content = handle.read()
                    block = f"\n--- {os.path.relpath(path, self.project_dir)} ---\n{content}"
                    if len(block.encode("utf-8")) > remaining:
                        return "".join(parts)
                    parts.append(block)
                    remaining -= len(block.encode("utf-8"))
                except (OSError, UnicodeDecodeError):
                    continue
        return "".join(parts)

    def send_chat(self):
        prompt = self.prompt.get("1.0", tk.END).strip()
        if not prompt:
            return
        self.prompt.delete("1.0", tk.END)
        self.append_chat("You", prompt)

        model = self.model_entry.get().strip() or DEFAULT_MODEL
        self.client.model = model
        context = self.project_context()
        system = (
            "You are a software engineering coding assistant. Help modify the current project. "
            "Be concise and provide complete code when asked. Respect the user's existing project."
        )
        if context:
            system += "\n\nCurrent project context:\n" + context
        messages = [{"role": "system", "content": system}]
        messages.extend(self.chat_history[-12:])
        messages.append({"role": "user", "content": prompt})

        self.append_chat("Assistant", "")
        self.chat.configure(state=tk.NORMAL)

        def on_token(token):
            self.chat.insert(tk.END, token)
            self.chat.see(tk.END)

        def worker():
            try:
                answer = self.client.chat(messages, on_token=lambda token: self.after(0, on_token, token))
                self.chat_history.extend([
                    {"role": "user", "content": prompt},
                    {"role": "assistant", "content": answer},
                ])
            except RuntimeError as exc:
                self.after(0, on_token, f"\nError: {exc}")
            finally:
                self.after(0, lambda: self.chat.configure(state=tk.DISABLED))

        threading.Thread(target=worker, daemon=True).start()

    def append_terminal(self, text):
        self.terminal_output.configure(state=tk.NORMAL)
        self.terminal_output.insert(tk.END, "\n" + text)
        self.terminal_output.configure(state=tk.DISABLED)
        self.terminal_output.see(tk.END)

    def focus_terminal(self):
        self.terminal_command.focus_set()

    def run_terminal_command(self):
        command = self.terminal_command.get().strip()
        if not command:
            return
        self.terminal_command.delete(0, tk.END)
        cwd = self.project_dir or os.getcwd()
        self.terminal_output.configure(state=tk.NORMAL)
        self.terminal_output.insert(tk.END, f"$ {command}\n")
        self.terminal_output.configure(state=tk.DISABLED)
        self.terminal_command.configure(state=tk.DISABLED)

        def worker():
            try:
                process = subprocess.run(
                    command, cwd=cwd, shell=True, capture_output=True, text=True, timeout=120,
                )
                output = process.stdout + process.stderr
                if not output:
                    output = "(command completed)"
            except subprocess.TimeoutExpired:
                output = "(command timed out after 120 seconds)"
            except OSError as exc:
                output = str(exc)
            self.after(0, lambda: self.finish_terminal_command(output))

        threading.Thread(target=worker, daemon=True).start()

    def finish_terminal_command(self, output):
        self.append_terminal(output.rstrip("\n"))
        self.terminal_command.configure(state=tk.NORMAL)
        self.terminal_command.focus_set()


if __name__ == "__main__":
    app = IdeApp()
    app.mainloop()
