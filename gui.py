import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import threading
import os
import csv
import time

import generator
import external_sort as py_sort

# Попытка загрузить C++ модуль
try:
    import ctypes
    _lib = ctypes.CDLL(
        os.path.join(os.path.dirname(__file__),
                     "external_sort.dll"))
    _lib.set_sort_key.argtypes  = [ctypes.c_int]
    _lib.run_sort.argtypes      = [ctypes.c_char_p,
                                   ctypes.c_char_p,
                                   ctypes.c_char_p,
                                   ctypes.c_double]
    _lib.run_sort.restype       = ctypes.c_int
    _lib.get_split_time.restype = ctypes.c_double
    _lib.get_merge_time.restype = ctypes.c_double
    _lib.get_total_time.restype = ctypes.c_double
    _lib.get_chunks.restype     = ctypes.c_int
    CPP_OK = True
except Exception as e:
    CPP_OK = False
    CPP_ERR = str(e)

SORT_KEYS = [
    "dog_id", "breed", "variety", "achievement",
    "exhibition", "country", "score", "year"
]

# ============================================================
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Внешняя сортировка — Породы собак")
        self.geometry("950x750")
        self.configure(bg="#1e1e2e")
        self.resizable(True, True)

        self.input_path  = tk.StringVar()
        self.output_path = tk.StringVar()
        self.sort_key    = tk.StringVar(value="breed")
        self.module      = tk.StringVar(value="python")
        self.gen_size    = tk.DoubleVar(value=1.0)

        self._build_ui()

    # ─────────────────── UI ───────────────────
    def _build_ui(self):
        # Заголовок
        tk.Label(self,
                 text="🐕 Внешняя сортировка — Породы собак",
                 font=("Consolas", 16, "bold"),
                 bg="#1e1e2e", fg="#cdd6f4"
                 ).pack(pady=10)

        # Notebook (вкладки)
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook",
                        background="#1e1e2e",
                        borderwidth=0)
        style.configure("TNotebook.Tab",
                        background="#313244",
                        foreground="#cdd6f4",
                        font=("Consolas", 11),
                        padding=[10, 5])
        style.map("TNotebook.Tab",
                  background=[("selected", "#89b4fa")],
                  foreground=[("selected", "#1e1e2e")])

        nb = ttk.Notebook(self)
        nb.pack(fill=tk.BOTH, expand=True,
                padx=10, pady=5)

        # Вкладка 1: Генерация
        tab1 = tk.Frame(nb, bg="#1e1e2e")
        nb.add(tab1, text="  Генерация  ")
        self._build_gen_tab(tab1)

        # Вкладка 2: Сортировка
        tab2 = tk.Frame(nb, bg="#1e1e2e")
        nb.add(tab2, text="  Сортировка  ")
        self._build_sort_tab(tab2)

        # Вкладка 3: Просмотр
        tab3 = tk.Frame(nb, bg="#1e1e2e")
        nb.add(tab3, text="  Просмотр  ")
        self._build_view_tab(tab3)

        # Лог внизу
        tk.Label(self,
                 text="Лог:",
                 bg="#1e1e2e", fg="#a6adc8",
                 font=("Consolas", 10)
                 ).pack(anchor="w", padx=12)

        self.log = scrolledtext.ScrolledText(
            self, height=8,
            bg="#181825", fg="#a6e3a1",
            font=("Consolas", 10),
            relief=tk.FLAT)
        self.log.pack(fill=tk.X, padx=10, pady=5)

    # ── Вкладка: Генерация ────────────────────
    def _build_gen_tab(self, parent):
        fr = tk.Frame(parent, bg="#1e1e2e")
        fr.pack(padx=20, pady=20, fill=tk.X)

        tk.Label(fr, text="Размер файла (ГБ):",
                 bg="#1e1e2e", fg="#a6adc8",
                 font=("Consolas", 12)
                 ).grid(row=0, column=0,
                        sticky="w", pady=8)

        tk.Spinbox(fr,
                   from_=0.1, to=10.0,
                   increment=0.1,
                   textvariable=self.gen_size,
                   width=8,
                   font=("Consolas", 12),
                   bg="#313244", fg="#cdd6f4"
                   ).grid(row=0, column=1,
                          padx=10, sticky="w")

        tk.Label(fr, text="Путь к файлу:",
                 bg="#1e1e2e", fg="#a6adc8",
                 font=("Consolas", 12)
                 ).grid(row=1, column=0,
                        sticky="w", pady=8)

        tk.Entry(fr,
                 textvariable=self.input_path,
                 width=40,
                 font=("Consolas", 11),
                 bg="#313244", fg="#cdd6f4",
                 relief=tk.FLAT
                 ).grid(row=1, column=1, padx=10)

        tk.Button(fr, text="Обзор...",
                  font=("Consolas", 10),
                  bg="#a6e3a1", fg="#1e1e2e",
                  relief=tk.FLAT,
                  command=self._browse_input
                  ).grid(row=1, column=2, padx=5)

        # Прогресс
        self.gen_progress = ttk.Progressbar(
            parent, mode="determinate", length=700)
        self.gen_progress.pack(pady=10)

        self.gen_label = tk.Label(
            parent, text="",
            bg="#1e1e2e", fg="#f9e2af",
            font=("Consolas", 11))
        self.gen_label.pack()

        tk.Button(parent,
                  text="▶  Сгенерировать файл",
                  font=("Consolas", 13, "bold"),
                  bg="#a6e3a1", fg="#1e1e2e",
                  relief=tk.FLAT,
                  width=25,
                  command=self._start_generate
                  ).pack(pady=15)

    # ── Вкладка: Сортировка ───────────────────
    def _build_sort_tab(self, parent):
        fr = tk.Frame(parent, bg="#1e1e2e")
        fr.pack(padx=20, pady=10, fill=tk.X)

        # Входной файл
        tk.Label(fr, text="Входной файл:",
                 bg="#1e1e2e", fg="#a6adc8",
                 font=("Consolas", 12)
                 ).grid(row=0, column=0,
                        sticky="w", pady=6)

        tk.Entry(fr, textvariable=self.input_path,
                 width=40, font=("Consolas", 11),
                 bg="#313244", fg="#cdd6f4",
                 relief=tk.FLAT
                 ).grid(row=0, column=1, padx=10)

        tk.Button(fr, text="Обзор...",
                  font=("Consolas", 10),
                  bg="#89b4fa", fg="#1e1e2e",
                  relief=tk.FLAT,
                  command=self._browse_input
                  ).grid(row=0, column=2)

        # Выходной файл
        tk.Label(fr, text="Выходной файл:",
                 bg="#1e1e2e", fg="#a6adc8",
                 font=("Consolas", 12)
                 ).grid(row=1, column=0,
                        sticky="w", pady=6)

        tk.Entry(fr, textvariable=self.output_path,
                 width=40, font=("Consolas", 11),
                 bg="#313244", fg="#cdd6f4",
                 relief=tk.FLAT
                 ).grid(row=1, column=1, padx=10)

        tk.Button(fr, text="Обзор...",
                  font=("Consolas", 10),
                  bg="#89b4fa", fg="#1e1e2e",
                  relief=tk.FLAT,
                  command=self._browse_output
                  ).grid(row=1, column=2)

        # Ключ сортировки
        tk.Label(fr, text="Ключ сортировки:",
                 bg="#1e1e2e", fg="#a6adc8",
                 font=("Consolas", 12)
                 ).grid(row=2, column=0,
                        sticky="w", pady=6)

        ttk.Combobox(fr,
                     textvariable=self.sort_key,
                     values=SORT_KEYS,
                     font=("Consolas", 11),
                     width=20,
                     state="readonly"
                     ).grid(row=2, column=1,
                            padx=10, sticky="w")

        # Модуль
        tk.Label(fr, text="Модуль:",
                 bg="#1e1e2e", fg="#a6adc8",
                 font=("Consolas", 12)
                 ).grid(row=3, column=0,
                        sticky="w", pady=6)

        mfr = tk.Frame(fr, bg="#1e1e2e")
        mfr.grid(row=3, column=1,
                 padx=10, sticky="w")

        tk.Radiobutton(mfr, text="Python",
                       variable=self.module,
                       value="python",
                       bg="#1e1e2e", fg="#a6e3a1",
                       selectcolor="#313244",
                       font=("Consolas", 11)
                       ).pack(side=tk.LEFT, padx=5)

        if CPP_OK:
            tk.Radiobutton(mfr, text="C++",
                           variable=self.module,
                           value="cpp",
                           bg="#1e1e2e", fg="#89b4fa",
                           selectcolor="#313244",
                           font=("Consolas", 11)
                           ).pack(side=tk.LEFT, padx=5)
        else:
            tk.Label(mfr,
                     text="C++ (DLL не найдена)",
                     bg="#1e1e2e", fg="#585b70",
                     font=("Consolas", 11)
                     ).pack(side=tk.LEFT, padx=5)

        # Прогресс
        self.sort_progress = ttk.Progressbar(
            parent, mode="indeterminate", length=700)
        self.sort_progress.pack(pady=10)

        # Статистика
        self.stats_label = tk.Label(
            parent, text="",
            bg="#1e1e2e", fg="#f9e2af",
            font=("Consolas", 11),
            justify=tk.LEFT)
        self.stats_label.pack(pady=5)

        tk.Button(parent,
                  text="▶  Запустить сортировку",
                  font=("Consolas", 13, "bold"),
                  bg="#89b4fa", fg="#1e1e2e",
                  relief=tk.FLAT,
                  width=25,
                  command=self._start_sort
                  ).pack(pady=10)

    # ── Вкладка: Просмотр ─────────────────────
    def _build_view_tab(self, parent):
        fr = tk.Frame(parent, bg="#1e1e2e")
        fr.pack(padx=20, pady=10, fill=tk.X)

        tk.Label(fr, text="Файл:",
                 bg="#1e1e2e", fg="#a6adc8",
                 font=("Consolas", 12)
                 ).grid(row=0, column=0, sticky="w")

        self.view_path = tk.StringVar()
        tk.Entry(fr, textvariable=self.view_path,
                 width=45, font=("Consolas", 11),
                 bg="#313244", fg="#cdd6f4",
                 relief=tk.FLAT
                 ).grid(row=0, column=1, padx=10)

        tk.Button(fr, text="Обзор...",
                  bg="#fab387", fg="#1e1e2e",
                  font=("Consolas", 10),
                  relief=tk.FLAT,
                  command=lambda: self.view_path.set(
                      filedialog.askopenfilename(
                          filetypes=[("CSV", "*.csv"),
                                     ("TXT", "*.txt"),
                                     ("Все", "*.*")]))
                  ).grid(row=0, column=2)

        # Кнопки просмотра
        btn_fr = tk.Frame(parent, bg="#1e1e2e")
        btn_fr.pack(pady=8)

        for text, cmd in [
            ("▲ Начало файла",  self._view_head),
            ("▼ Конец файла",   self._view_tail),
            ("✅ Проверить сортировку", self._verify),
        ]:
            tk.Button(btn_fr, text=text,
                      font=("Consolas", 11),
                      bg="#cba6f7", fg="#1e1e2e",
                      relief=tk.FLAT,
                      width=22,
                      command=cmd
                      ).pack(side=tk.LEFT, padx=5)

        # Текстовое поле
        self.view_text = scrolledtext.ScrolledText(
            parent, height=18,
            bg="#181825", fg="#cdd6f4",
            font=("Consolas", 10),
            relief=tk.FLAT)
        self.view_text.pack(fill=tk.BOTH,
                            expand=True,
                            padx=10, pady=5)

    # ─────────────────── ЛОГИКА ───────────────────
    def _browse_input(self):
        p = filedialog.askopenfilename(
            filetypes=[("CSV", "*.csv"),
                       ("Все", "*.*")])
        if p:
            self.input_path.set(p)
            if not self.output_path.get():
                d = os.path.dirname(p)
                self.output_path.set(
                    os.path.join(d, "sorted.csv"))

    def _browse_output(self):
        p = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")])
        if p:
            self.output_path.set(p)

    # ── Генерация ─────────────────────────────
    def _start_generate(self):
        path = self.input_path.get()
        if not path:
            path = filedialog.asksaveasfilename(
                defaultextension=".csv",
                initialfile="data.csv",
                filetypes=[("CSV", "*.csv")])
            if not path:
                return
            self.input_path.set(path)

        size = self.gen_size.get()
        self.gen_progress["value"] = 0
        self._log(f"Генерация файла: {path} ({size} ГБ)...")

        def do_gen():
            def cb(done, total):
                pct = done / total * 100
                self.gen_progress["value"] = pct
                self.gen_label.config(
                    text=f"{pct:.1f}%  "
                         f"({done/1024**3:.3f} / "
                         f"{total/1024**3:.1f} ГБ)")
                self.update_idletasks()

            generator.generate(path,
                                target_size_gb=size,
                                callback=cb)
            self.gen_progress["value"] = 100
            self.gen_label.config(
                text="✅ Генерация завершена!")
            self._log(f"✅ Файл создан: {path}")

        threading.Thread(target=do_gen,
                         daemon=True).start()

    # ── Сортировка ────────────────────────────
    def _start_sort(self):
        inp = self.input_path.get()
        out = self.output_path.get()
        key = self.sort_key.get()
        mod = self.module.get()

        if not inp or not out:
            messagebox.showerror(
                "Ошибка",
                "Укажите входной и выходной файлы!")
            return

        if not os.path.exists(inp):
            messagebox.showerror(
                "Ошибка",
                f"Файл не найден:\n{inp}")
            return

        self.sort_progress.start(10)
        self.stats_label.config(text="Сортировка...")
        self._log(f"▶ Сортировка [{mod}] "
                  f"по полю '{key}'...")

        def do_sort():
            try:
                if mod == "python":
                    result = py_sort.sort_file(
                        inp, out, key)
                    self._show_stats(result, "Python")
                else:
                    self._sort_cpp(inp, out, key)
            except Exception as e:
                self._log(f"❌ Ошибка: {e}")
                messagebox.showerror("Ошибка", str(e))
            finally:
                self.sort_progress.stop()

        threading.Thread(target=do_sort,
                         daemon=True).start()

    def _sort_cpp(self, inp, out, key):
        key_idx = SORT_KEYS.index(key)
        tmp_dir = os.path.join(
            os.path.dirname(inp), "tmp_chunks")
        os.makedirs(tmp_dir, exist_ok=True)

        _lib.set_sort_key(key_idx)
        _lib.run_sort(
            inp.encode(),
            out.encode(),
            tmp_dir.encode(),
            ctypes.c_double(0.10))

        result = {
            "split_time": _lib.get_split_time(),
            "merge_time": _lib.get_merge_time(),
            "total_time": _lib.get_total_time(),
            "chunks":     _lib.get_chunks(),
        }
        self._show_stats(result, "C++")

        try:
            os.rmdir(tmp_dir)
        except OSError:
            pass

    def _show_stats(self, result, module_name):
        txt = (
            f"✅ Сортировка завершена [{module_name}]\n"
            f"   Разбиение:  {result['split_time']:.2f} сек\n"
            f"   Слияние:    {result['merge_time']:.2f} сек\n"
            f"   Итого:      {result['total_time']:.2f} сек "
            f"({result['total_time']/60:.2f} мин)\n"
            f"   Чанков:     {result['chunks']}"
        )
        self.stats_label.config(text=txt)
        self._log(txt)

    # ── Просмотр ──────────────────────────────
    def _view_head(self):
        path = self.view_path.get()
        if not path:
            path = self.output_path.get()
        if not path or not os.path.exists(path):
            messagebox.showerror(
                "Ошибка", "Файл не найден!")
            return
        self._show_lines(path, "head", 50)

    def _view_tail(self):
        path = self.view_path.get()
        if not path:
            path = self.output_path.get()
        if not path or not os.path.exists(path):
            messagebox.showerror(
                "Ошибка", "Файл не найден!")
            return
        self._show_lines(path, "tail", 50)

    def _show_lines(self, path, mode, n):
        self.view_text.delete("1.0", tk.END)
        lines = []

        with open(path, "r",
                  encoding="utf-8") as f:
            if mode == "head":
                for i, line in enumerate(f):
                    if i >= n:
                        break
                    lines.append(line.rstrip())
            else:
                from collections import deque
                dq = deque(maxlen=n)
                for line in f:
                    dq.append(line.rstrip())
                lines = list(dq)

        header = f"{'='*20} {mode.upper()} " \
                 f"({n} строк) {'='*20}\n"
        self.view_text.insert(
            tk.END, header + "\n".join(lines))

    def _verify(self):
        path = self.view_path.get()
        if not path:
            path = self.output_path.get()
        key = self.sort_key.get()

        if not path or not os.path.exists(path):
            messagebox.showerror(
                "Ошибка", "Файл не найден!")
            return

        self._log(f"Проверка сортировки по '{key}'...")
        ok = py_sort.verify_sorted(path, key, 10000)

        if ok:
            msg = f"✅ Файл отсортирован по '{key}' верно!"
            self._log(msg)
            messagebox.showinfo("Результат", msg)
        else:
            msg = f"❌ Сортировка нарушена по '{key}'!"
            self._log(msg)
            messagebox.showerror("Результат", msg)

    # ── Лог ───────────────────────────────────
    def _log(self, msg):
        ts = time.strftime("%H:%M:%S")
        self.log.insert(tk.END, f"[{ts}] {msg}\n")
        self.log.see(tk.END)


# ─────────────────── ЗАПУСК ───────────────────
if __name__ == "__main__":
    app = App()
    app.mainloop()