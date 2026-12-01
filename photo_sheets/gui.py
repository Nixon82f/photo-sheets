# -*- coding: utf-8 -*-
"""gui.py - ventana (tkinter) de Hojas de fotos.

Interfaz grafica para armar hojas con varias fotos por pagina a partir de un PDF
(una foto por pagina) o de una carpeta de imagenes.

    - Elegis el o los archivos de entrada con el boton "Agregar".
    - Ajustas el diseno: fotos por pagina, tamano de hoja, margenes, etc.
    - En la pestana "Fotos y giros" podes girar cada foto viendola.
    - Elegis donde guardar y apretas "Generar PDF".

Todo el trabajo pesado lo hace engine.py. Funciona igual en Windows, macOS y
Linux (tkinter viene con Python; en Debian/Ubuntu hace falta python3-tk).
"""

from __future__ import annotations

import os
import queue
import sys
import traceback
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

try:
    from PIL import Image, ImageTk
except ImportError:
    raise SystemExit("Falta Pillow.  Instalalo con:  pip install Pillow")

from . import engine, paths
from .system import open_path, ui_font

APP_TITLE = "Hojas de fotos — varias fotos por página"

# Etiqueta que ve el usuario  ->  clave que entiende engine.py
PAGE_CHOICES = [
    ("Carta (8.5 × 11 pulg)", "letter"),
    ("A4 (8.27 × 11.69 pulg)", "a4"),
    ("Legal (8.5 × 14 pulg)", "legal"),
    ("Tabloide (11 × 17 pulg)", "tabloid"),
    ("A3 (11.69 × 16.54 pulg)", "a3"),
    ("A5 (5.83 × 8.27 pulg)", "a5"),
    ("Foto 4 × 6 pulg", "4x6"),
    ("Foto 5 × 7 pulg", "5x7"),
    ("Personalizado…", "__custom__"),
]
PAGE_KEYS = [label for label, _key in PAGE_CHOICES]
PAGE_BY_KEY = {key: label for label, key in PAGE_CHOICES}

THUMB_BOX = (120, 120)
CELL_W, CELL_H = 152, 176

# Patrones para el diálogo de archivos, armados desde las extensiones reales.
IMAGE_PATTERNS = " ".join("*" + ext for ext in sorted(engine.IMAGE_EXTS))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1060x790")
        self.minsize(940, 680)

        # --- estado ---
        self.inputs = []            # lista de rutas de entrada
        self.photos = []            # [(nombre, PIL.Image)] tal como salen del archivo
        self.rotations = {}         # indice 1-based -> grados (positivo = horario)
        self.thumbs = {}            # indice -> thumbnail sin girar
        self.tk_images = {}         # indice -> ImageTk (evita que se recolecte)
        self.cell_items = {}        # indice -> id del item del canvas
        self.selected = None
        self.busy = False
        self.auto_output = True
        self.preview_image = None
        self.last_output = None
        self._grid_cols = 0
        # Los hilos de trabajo no pueden tocar tkinter: dejan el resultado acá
        # y el hilo principal lo recoge cada pocos milisegundos.
        self._events = queue.Queue()

        # Fuentes: Segoe UI en Windows, DejaVu/Ubuntu en Linux, Helvetica en macOS.
        self.font_small = ui_font(self, 9)
        self.font_label = ui_font(self, 10, bold=True)
        self.font_hint = ui_font(self, 11)
        try:
            from tkinter import font as tkfont
            tkfont.nametofont("TkDefaultFont").configure(family=ui_font(self, 10)[0])
            tkfont.nametofont("TkTextFont").configure(family=ui_font(self, 10)[0])
        except Exception:
            pass

        self._make_vars()
        self._build_ui()
        self._load_saved_rotations()
        self._poll_events()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------- hilos -> ventana
    def _post(self, callback, *args):
        """Encola una llamada para que la ejecute el hilo principal."""
        self._events.put((callback, args))

    def _poll_events(self):
        try:
            while True:
                callback, args = self._events.get_nowait()
                try:
                    callback(*args)
                except Exception:
                    traceback.print_exc()
        except queue.Empty:
            pass
        try:
            self.after(80, self._poll_events)
        except tk.TclError:
            pass  # la ventana ya se cerró

    # ------------------------------------------------------------------ vars
    def _make_vars(self):
        self.var_cols = tk.IntVar(value=2)
        self.var_rows = tk.IntVar(value=3)
        self.var_page = tk.StringVar(value=PAGE_BY_KEY["letter"])
        self.var_custom_w = tk.StringVar(value="8.5")
        self.var_custom_h = tk.StringVar(value="11")
        self.var_orient = tk.StringVar(value="portrait")
        self.var_margin = tk.StringVar(value="0.4")
        self.var_gap = tk.StringVar(value="0.15")
        self.var_fit = tk.StringVar(value="contain")
        self.var_frame = tk.BooleanVar(value=False)
        self.var_captions = tk.BooleanVar(value=False)
        self.var_dpi = tk.StringVar(value="300")
        self.var_quality = tk.StringVar(value="92")
        self.var_noupscale = tk.BooleanVar(value=False)
        self.var_make_jpg = tk.BooleanVar(value=False)
        self.var_dump_photos = tk.BooleanVar(value=False)
        self.var_output = tk.StringVar(value="")
        self.var_status = tk.StringVar(value="Elegí un archivo para empezar.")
        self.var_count = tk.StringVar(value="Sin fotos cargadas.")
        self.var_grid_info = tk.StringVar(value="")
        self.var_rot_info = tk.StringVar(value="")
        self.var_summary = tk.StringVar(value="")

    # -------------------------------------------------------------------- ui
    def _build_ui(self):
        try:
            style = ttk.Style(self)
            if "vista" in style.theme_names():
                style.theme_use("vista")
        except Exception:
            pass

        self._build_inputs_area()
        self._build_bottom_area()

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=(0, 6))

        self.tab_design = ttk.Frame(self.notebook)
        self.tab_photos = ttk.Frame(self.notebook)
        self.tab_preview = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_design, text="  Diseño  ")
        self.notebook.add(self.tab_photos, text="  Fotos y giros  ")
        self.notebook.add(self.tab_preview, text="  Vista previa  ")

        self._build_design_tab()
        self._build_photos_tab()
        self._build_preview_tab()
        self._update_grid_info()

    def _build_inputs_area(self):
        box = ttk.LabelFrame(self, text=" 1 · Fotos de entrada ")
        box.pack(fill="x", padx=10, pady=(10, 6))

        inner = ttk.Frame(box)
        inner.pack(fill="x", padx=8, pady=6)

        left = ttk.Frame(inner)
        left.pack(side="left", fill="both", expand=True)

        self.listbox = tk.Listbox(left, height=3, activestyle="none",
                                  selectmode="extended", exportselection=False)
        scroll = ttk.Scrollbar(left, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.listbox.bind("<Delete>", lambda _e: self.remove_inputs())

        right = ttk.Frame(inner)
        right.pack(side="left", fill="y", padx=(8, 0))
        ttk.Button(right, text="Agregar PDF…", command=self.add_pdf).pack(fill="x")
        ttk.Button(right, text="Agregar fotos…", command=self.add_images).pack(fill="x", pady=3)
        ttk.Button(right, text="Agregar carpeta…", command=self.add_folder).pack(fill="x")
        ttk.Button(right, text="Quitar", command=self.remove_inputs).pack(fill="x", pady=(3, 0))

        self.lbl_count = ttk.Label(box, textvariable=self.var_count, foreground="#444")
        self.lbl_count.pack(anchor="w", padx=12, pady=(0, 6))

    def _build_bottom_area(self):
        box = ttk.Frame(self)
        box.pack(side="bottom", fill="x", padx=10, pady=(0, 10))

        row = ttk.Frame(box)
        row.pack(fill="x")
        ttk.Label(row, text="Guardar como:").pack(side="left")
        self.entry_output = ttk.Entry(row, textvariable=self.var_output)
        self.entry_output.pack(side="left", fill="x", expand=True, padx=6)
        self.entry_output.bind("<Key>", lambda _e: self._mark_manual_output())
        ttk.Button(row, text="Elegir…", command=self.choose_output).pack(side="left", padx=(0, 6))
        ttk.Button(row, text="Abrir carpeta", command=self.open_output_folder).pack(side="left")

        row2 = ttk.Frame(box)
        row2.pack(fill="x", pady=(8, 0))
        self.btn_run = ttk.Button(row2, text="Generar PDF", command=self.generate)
        self.btn_run.pack(side="left")
        self.progress = ttk.Progressbar(row2, mode="determinate", maximum=100, length=150)
        self.progress.pack(side="left", padx=10)
        ttk.Label(row2, textvariable=self.var_status, foreground="#333").pack(side="left", padx=4)

    def _build_design_tab(self):
        outer = ttk.Frame(self.tab_design)
        outer.pack(fill="both", expand=True, padx=14, pady=12)

        # --- cuadricula
        g = ttk.LabelFrame(outer, text=" Fotos por página ")
        g.pack(fill="x")
        inner = ttk.Frame(g)
        inner.pack(fill="x", padx=10, pady=8)

        ttk.Label(inner, text="Columnas:").grid(row=0, column=0, sticky="w")
        ttk.Spinbox(inner, from_=1, to=8, width=5, textvariable=self.var_cols,
                    command=self._update_grid_info).grid(row=0, column=1, sticky="w", padx=(4, 18))
        ttk.Label(inner, text="Filas:").grid(row=0, column=2, sticky="w")
        ttk.Spinbox(inner, from_=1, to=8, width=5, textvariable=self.var_rows,
                    command=self._update_grid_info).grid(row=0, column=3, sticky="w", padx=(4, 18))
        ttk.Label(inner, textvariable=self.var_grid_info,
                  foreground="#0a5").grid(row=0, column=4, sticky="w")
        self.var_cols.trace_add("write", lambda *_a: self._update_grid_info())
        self.var_rows.trace_add("write", lambda *_a: self._update_grid_info())

        # --- hoja
        g = ttk.LabelFrame(outer, text=" Hoja ")
        g.pack(fill="x", pady=(10, 0))
        inner = ttk.Frame(g)
        inner.pack(fill="x", padx=10, pady=8)

        ttk.Label(inner, text="Tamaño:").grid(row=0, column=0, sticky="w")
        self.combo_page = ttk.Combobox(inner, values=PAGE_KEYS, textvariable=self.var_page,
                                       state="readonly", width=24)
        self.combo_page.grid(row=0, column=1, sticky="w", padx=(4, 18))
        self.combo_page.bind("<<ComboboxSelected>>", lambda _e: self._on_page_choice())

        self.frm_custom = ttk.Frame(inner)
        self.frm_custom.grid(row=0, column=2, columnspan=3, sticky="w")
        ttk.Label(self.frm_custom, text="Ancho:").pack(side="left")
        self.spin_cw = ttk.Spinbox(self.frm_custom, from_=1, to=60, increment=0.5, width=6,
                                   textvariable=self.var_custom_w)
        self.spin_cw.pack(side="left", padx=(4, 10))
        ttk.Label(self.frm_custom, text="Alto:").pack(side="left")
        self.spin_ch = ttk.Spinbox(self.frm_custom, from_=1, to=60, increment=0.5, width=6,
                                   textvariable=self.var_custom_h)
        self.spin_ch.pack(side="left", padx=(4, 10))
        ttk.Label(self.frm_custom, text="pulgadas").pack(side="left")

        ttk.Label(inner, text="Orientación:").grid(row=1, column=0, sticky="w", pady=(8, 0))
        frm = ttk.Frame(inner)
        frm.grid(row=1, column=1, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Radiobutton(frm, text="Vertical", value="portrait",
                        variable=self.var_orient).pack(side="left")
        ttk.Radiobutton(frm, text="Horizontal", value="landscape",
                        variable=self.var_orient).pack(side="left", padx=(12, 0))

        ttk.Label(inner, text="Margen (pulg):").grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Spinbox(inner, from_=0, to=3, increment=0.05, width=6,
                    textvariable=self.var_margin).grid(row=2, column=1, sticky="w",
                                                       padx=(4, 18), pady=(8, 0))
        ttk.Label(inner, text="Espacio entre fotos (pulg):").grid(row=2, column=2, sticky="w",
                                                                  pady=(8, 0))
        ttk.Spinbox(inner, from_=0, to=2, increment=0.05, width=6,
                    textvariable=self.var_gap).grid(row=2, column=3, sticky="w",
                                                    padx=(4, 18), pady=(8, 0))

        # --- aspecto
        g = ttk.LabelFrame(outer, text=" Aspecto ")
        g.pack(fill="x", pady=(10, 0))
        inner = ttk.Frame(g)
        inner.pack(fill="x", padx=10, pady=8)

        ttk.Label(inner, text="Ajuste:").grid(row=0, column=0, sticky="w")
        frm = ttk.Frame(inner)
        frm.grid(row=0, column=1, columnspan=3, sticky="w")
        ttk.Radiobutton(frm, text="Foto completa (sin recortar)", value="contain",
                        variable=self.var_fit).pack(side="left")
        ttk.Radiobutton(frm, text="Rellenar y recortar", value="cover",
                        variable=self.var_fit).pack(side="left", padx=(12, 0))

        ttk.Checkbutton(inner, text="Marco gris alrededor de cada foto",
                        variable=self.var_frame).grid(row=1, column=0, columnspan=2,
                                                      sticky="w", pady=(8, 0))
        ttk.Checkbutton(inner, text="Numerar cada foto",
                        variable=self.var_captions).grid(row=1, column=2, columnspan=2,
                                                         sticky="w", pady=(8, 0))
        ttk.Checkbutton(inner, text="No ampliar más allá del tamaño original",
                        variable=self.var_noupscale).grid(row=2, column=0, columnspan=2,
                                                          sticky="w", pady=(6, 0))

        # --- salida
        g = ttk.LabelFrame(outer, text=" Calidad y archivos extra ")
        g.pack(fill="x", pady=(10, 0))
        inner = ttk.Frame(g)
        inner.pack(fill="x", padx=10, pady=8)

        ttk.Label(inner, text="Resolución (dpi):").grid(row=0, column=0, sticky="w")
        ttk.Combobox(inner, values=["150", "200", "300", "450", "600"], width=6,
                     textvariable=self.var_dpi, state="readonly").grid(
            row=0, column=1, sticky="w", padx=(4, 18))
        ttk.Label(inner, text="Calidad JPG:").grid(row=0, column=2, sticky="w")
        ttk.Spinbox(inner, from_=40, to=100, width=6,
                    textvariable=self.var_quality).grid(row=0, column=3, sticky="w", padx=(4, 18))

        ttk.Checkbutton(inner, text="Guardar también cada hoja como JPG (para mandar por WhatsApp)",
                        variable=self.var_make_jpg).grid(row=1, column=0, columnspan=4,
                                                         sticky="w", pady=(8, 0))
        ttk.Checkbutton(inner, text="Guardar también las fotos individuales ya enderezadas",
                        variable=self.var_dump_photos).grid(row=2, column=0, columnspan=4,
                                                            sticky="w", pady=(4, 0))

        self.var_page.trace_add("write", lambda *_a: self._update_summary())
        self.var_orient.trace_add("write", lambda *_a: self._update_summary())
        ttk.Label(outer, textvariable=self.var_summary,
                  foreground="#555", font=self.font_label).pack(anchor="w", pady=(14, 0))

        self._on_page_choice()

    def _build_photos_tab(self):
        top = ttk.Frame(self.tab_photos)
        top.pack(fill="x", padx=10, pady=(10, 4))

        ttk.Button(top, text="⟲  Girar izquierda",
                   command=lambda: self.rotate_selected(-90)).pack(side="left")
        ttk.Button(top, text="Girar derecha  ⟳",
                   command=lambda: self.rotate_selected(90)).pack(side="left", padx=4)
        ttk.Button(top, text="180°",
                   command=lambda: self.rotate_selected(180)).pack(side="left", padx=(0, 4))
        ttk.Button(top, text="Restablecer",
                   command=self.reset_rotation).pack(side="left", padx=(8, 4))
        ttk.Button(top, text="Restablecer todas",
                   command=self.reset_all_rotations).pack(side="left")

        ttk.Button(top, text="Guardar giros",
                   command=self.save_rotations).pack(side="right")
        ttk.Button(top, text="Cargar giros",
                   command=self._load_saved_rotations).pack(side="right", padx=4)

        ttk.Label(self.tab_photos,
                  text="Hacé clic en una foto para seleccionarla y usá los botones. "
                       "Doble clic = girar a la derecha.",
                  foreground="#666").pack(anchor="w", padx=12)
        self.lbl_rot_info = ttk.Label(self.tab_photos, textvariable=self.var_rot_info,
                                      foreground="#0a5")
        self.lbl_rot_info.pack(anchor="w", padx=12, pady=(2, 6))

        wrap = ttk.Frame(self.tab_photos)
        wrap.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.canvas = tk.Canvas(wrap, background="white", highlightthickness=1,
                               highlightbackground="#ccc")
        vbar = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        vbar.pack(side="left", fill="y")

        self.canvas.bind("<Button-1>", self._on_canvas_click)
        self.canvas.bind("<Double-Button-1>", self._on_canvas_double)
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.canvas.bind("<MouseWheel>", self._on_wheel)

        self._draw_empty_grid()

    def _build_preview_tab(self):
        top = ttk.Frame(self.tab_preview)
        top.pack(fill="x", padx=10, pady=10)
        ttk.Button(top, text="Actualizar vista de la página 1",
                   command=self.render_preview).pack(side="left")
        ttk.Label(top, text="   Arma la primera hoja con la configuración actual.",
                  foreground="#666").pack(side="left")

        self.preview_source = None
        self.preview_size = (0, 0)
        self.preview_label = ttk.Label(self.tab_preview, anchor="center")
        self.preview_label.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.preview_label.bind("<Configure>", self._show_preview)

    # --------------------------------------------------------------- helpers
    def _mark_manual_output(self):
        self.auto_output = False

    def _update_grid_info(self):
        try:
            cols = int(self.var_cols.get())
            rows = int(self.var_rows.get())
        except Exception:
            return
        self.var_grid_info.set(f"{cols} × {rows} = {cols * rows} fotos por página")
        if self.auto_output:
            self._set_default_output()
        self._update_summary()

    def _update_summary(self):
        try:
            cols = int(self.var_cols.get())
            rows = int(self.var_rows.get())
        except Exception:
            return
        per = cols * rows
        page = self.var_page.get().replace("…", "").strip()
        orient = "vertical" if self.var_orient.get() == "portrait" else "horizontal"
        if self.photos:
            pages = -(-len(self.photos) // per)
            text = (f"{len(self.photos)} fotos → {pages} hoja(s) de {per} · "
                    f"{page} {orient}")
        else:
            text = f"{per} fotos por página · {page} {orient}"
        self.var_summary.set(text)

    def _on_page_choice(self):
        label = self.var_page.get()
        custom = label.endswith("…")
        state = "normal" if custom else "disabled"
        for child in self.frm_custom.winfo_children():
            try:
                child.configure(state=state)
            except Exception:
                pass
        self.frm_custom.grid() if custom else self.frm_custom.grid_remove()

    def _page_size(self):
        """Devuelve (ancho, alto) en pulgadas segun la eleccion actual."""
        label = self.var_page.get()
        for text, key in PAGE_CHOICES:
            if text == label:
                if key == "__custom__":
                    w = float(self.var_custom_w.get())
                    h = float(self.var_custom_h.get())
                    if w <= 0 or h <= 0:
                        raise ValueError("El tamaño personalizado debe ser mayor que cero.")
                    return w, h
                return engine.PAGE_SIZES[key]
        return engine.PAGE_SIZES["letter"]

    def _set_default_output(self):
        if not self.inputs:
            self.var_output.set("")
            return
        first = self.inputs[0]
        base = os.path.dirname(os.path.abspath(first))
        stem = os.path.splitext(os.path.basename(first.rstrip("\\/")))[0]
        try:
            cols = int(self.var_cols.get())
            rows = int(self.var_rows.get())
        except Exception:
            cols, rows = 2, 3
        self.var_output.set(os.path.join(base, f"{stem}_{cols}x{rows}.pdf"))
        self.auto_output = True

    # ---------------------------------------------------------------- inputs
    def add_pdf(self):
        paths = filedialog.askopenfilenames(
            title="Elegí el PDF con las fotos",
            filetypes=[("PDF", "*.pdf"), ("Todos los archivos", "*.*")],
        )
        if paths:
            self._append_inputs(list(paths))

    def add_images(self):
        paths = filedialog.askopenfilenames(
            title="Elegí las fotos (podés seleccionar varias con Ctrl o Shift)",
            filetypes=[("Imágenes", IMAGE_PATTERNS), ("Todos los archivos", "*.*")],
        )
        if paths:
            self._append_inputs(list(paths))

    def add_folder(self):
        path = filedialog.askdirectory(title="Elegí la carpeta con las fotos")
        if path:
            self._append_inputs([path])

    def _append_inputs(self, paths):
        for p in paths:
            if p not in self.inputs:
                self.inputs.append(p)
                self.listbox.insert("end", p)
        if self.auto_output or not self.var_output.get():
            self._set_default_output()
        self._reload_photos()

    def remove_inputs(self):
        sel = list(self.listbox.curselection())
        if not sel:
            return
        for index in sorted(sel, reverse=True):
            self.listbox.delete(index)
            del self.inputs[index]
        self.photos = []
        self.thumbs.clear()
        self._set_default_output()
        if self.inputs:
            self._reload_photos()
        else:
            self.var_count.set("Sin fotos cargadas.")
            self._draw_empty_grid()

    def _reload_photos(self):
        if not self.inputs:
            return
        self._set_busy(True, "Leyendo las fotos…")
        paths = list(self.inputs)

        def work():
            try:
                photos = engine.load_photos(paths, verbose=False)
                self._post(self._photos_loaded, photos, None)
            except Exception:
                self._post(self._photos_loaded, None, traceback.format_exc())

        threading.Thread(target=work, daemon=True).start()

    def _photos_loaded(self, photos, error):
        self._set_busy(False, "")
        if error:
            messagebox.showerror("No se pudieron leer las fotos", error)
            return
        self.photos = photos or []
        self.thumbs.clear()
        self.tk_images.clear()
        self.cell_items.clear()
        if not self.photos:
            self.var_count.set("No se encontraron fotos en ese archivo.")
            self._draw_empty_grid()
            return
        big = max(im.width for _n, im in self.photos)
        self.var_count.set(f"{len(self.photos)} fotos cargadas  "
                           f"(la más grande mide {big} px de ancho).")
        self._update_summary()
        self.rebuild_grid()
        self._update_rotation_info()
        self.var_status.set("Listo para generar.")

    # ----------------------------------------------------------------- giros
    def _rotated_thumb(self, index):
        base = self.thumbs.get(index)
        if base is None:
            src = self.photos[index - 1][1]
            base = src.copy()
            base.thumbnail(THUMB_BOX, Image.LANCZOS)
            self.thumbs[index] = base
        deg = self.rotations.get(index, 0)
        return base.rotate(-deg, expand=True) if deg else base

    def _draw_empty_grid(self):
        self.canvas.delete("all")
        self.var_rot_info.set("")
        self.canvas.create_text(
            320, 80, anchor="n",
            text="Todavía no hay fotos.\nUsá «Agregar PDF…» o «Agregar carpeta…» arriba.",
            fill="#888", justify="center", font=self.font_hint,
        )
        self.canvas.configure(scrollregion=(0, 0, 640, 200))

    def rebuild_grid(self):
        self.canvas.delete("all")
        self.tk_images.clear()
        self.cell_items.clear()
        if not self.photos:
            self._draw_empty_grid()
            return

        width = max(self.canvas.winfo_width(), 640)
        cols = max(1, width // CELL_W)
        self._grid_cols = cols

        for index in range(1, len(self.photos) + 1):
            row, col = divmod(index - 1, cols)
            x = col * CELL_W + 8
            y = row * CELL_H + 8
            image = ImageTk.PhotoImage(self._rotated_thumb(index))
            self.tk_images[index] = image
            item = self.canvas.create_image(x + CELL_W // 2, y + 66,
                                            image=image, anchor="center")
            self.cell_items[index] = item
            self.canvas.create_text(x + CELL_W // 2, y + 136, text=str(index),
                                    fill="#555", font=self.font_small)

        rows = (len(self.photos) + cols - 1) // cols
        self.canvas.configure(scrollregion=(0, 0, cols * CELL_W + 10, rows * CELL_H + 12))
        self._redraw_selection()

    def _redraw_selection(self):
        self.canvas.delete("selection")
        if self.selected in self.cell_items:
            bbox = self.canvas.bbox(self.cell_items[self.selected])
            if bbox:
                self.canvas.create_rectangle(bbox[0] - 6, bbox[1] - 6,
                                             bbox[2] + 6, bbox[3] + 6,
                                             outline="#0a84ff", width=2, tags="selection")

    def _index_at(self, event):
        y = self.canvas.canvasy(event.y)
        x = self.canvas.canvasx(event.x)
        cols = self._grid_cols or 1
        row = int(y // CELL_H)
        col = int(x // CELL_W)
        index = row * cols + col + 1
        return index if 1 <= index <= len(self.photos) else None

    def _on_canvas_click(self, event):
        index = self._index_at(event)
        self.selected = index
        self._redraw_selection()
        if index:
            self.var_status.set(f"Foto {index} seleccionada.")

    def _on_canvas_double(self, event):
        index = self._index_at(event)
        if index:
            self.selected = index
            self.rotate_selected(90)

    def _on_canvas_resize(self, _event):
        if not self.photos:
            return
        width = max(self.canvas.winfo_width(), 640)
        if max(1, width // CELL_W) != self._grid_cols:
            self.rebuild_grid()

    def _on_wheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def rotate_selected(self, delta):
        if not self.selected or self.selected > len(self.photos):
            messagebox.showinfo("Elegí una foto",
                                "Primero hacé clic sobre la foto que querés girar.")
            return
        index = self.selected
        current = self.rotations.get(index, 0)
        value = (current + delta) % 360
        if value > 180:
            value -= 360
        if value:
            self.rotations[index] = value
        else:
            self.rotations.pop(index, None)
        self._refresh_cell(index)
        self._update_rotation_info()

    def reset_rotation(self):
        if not self.selected:
            return
        self.rotations.pop(self.selected, None)
        self._refresh_cell(self.selected)
        self._update_rotation_info()

    def reset_all_rotations(self):
        if not self.rotations:
            return
        if not messagebox.askyesno("Restablecer todos los giros",
                                   "¿Volver todas las fotos a como estaban en el archivo?"):
            return
        self.rotations.clear()
        self.rebuild_grid()
        self._update_rotation_info()

    def _refresh_cell(self, index):
        """Redibuja la grilla (los thumbnails ya estan en cache, es rápido)."""
        self.rebuild_grid()

    def _update_rotation_info(self):
        turned = sum(1 for v in self.rotations.values() if v)
        total = len(self.photos)
        if not total:
            self.var_rot_info.set("")
            return
        self.var_rot_info.set(f"{turned} de {total} fotos giradas.")

    # ------------------------------------------------------- giros en disco
    def _rotations_target(self):
        """El rotations.txt que corresponde a estos archivos (o al usuario)."""
        return paths.find_rotations_file(self.inputs) or paths.default_rotations_file(
            self.inputs)

    def _load_saved_rotations(self):
        target = self._rotations_target()
        if not target or not os.path.isfile(target):
            self._update_rotation_info()
            return
        try:
            mapping = engine.parse_rotations(["@" + target])
        except Exception as exc:
            messagebox.showwarning("No se pudo leer rotations.txt", str(exc))
            return
        self.rotations = {k: v for k, v in mapping.items() if v}
        if self.photos:
            self.rebuild_grid()
        self._update_rotation_info()
        if self.rotations:
            self.var_status.set(f"{len(self.rotations)} giros cargados desde "
                                f"{os.path.basename(target)}.")

    def save_rotations(self):
        target = self._rotations_target()
        try:
            paths.ensure_parent(target)
            lines = [
                "# Giros guardados desde la interfaz de Hojas de fotos.",
                "# Formato:  <numero de foto> <grados en sentido horario>",
                "# (negativo = hacia la izquierda). Se ignora todo lo que sigue a '#'.",
                "",
            ]
            for index in sorted(self.rotations):
                value = self.rotations[index]
                if value:
                    lines.append(f"{index}   {value}")
            with open(target, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
        except Exception as exc:
            messagebox.showerror("No se pudo guardar", str(exc))
            return
        folder = os.path.dirname(target)
        self.var_status.set(f"Giros guardados en {os.path.basename(target)} "
                            f"({folder})")

    # ---------------------------------------------------------------- salida
    def choose_output(self):
        initial = self.var_output.get() or (self.inputs[0] if self.inputs else "")
        start_dir = os.path.dirname(initial) if initial else os.path.expanduser("~")
        path = filedialog.asksaveasfilename(
            title="¿Dónde guardar el PDF?",
            defaultextension=".pdf",
            initialfile=os.path.basename(initial) if initial.lower().endswith(".pdf") else "",
            initialdir=start_dir or os.path.expanduser("~"),
            filetypes=[("PDF", "*.pdf"), ("Todos los archivos", "*.*")],
        )
        if path:
            self.var_output.set(path)
            self.auto_output = False

    def open_output_folder(self):
        target = self.last_output or self.var_output.get()
        if not target:
            return
        folder = target if os.path.isdir(target) else os.path.dirname(target)
        if folder and os.path.isdir(folder):
            open_path(folder)

    # ------------------------------------------------------------ generacion
    def _collect_options(self):
        if not self.photos:
            raise ValueError("Primero agregá un archivo con fotos.")
        if not self.var_output.get().strip():
            raise ValueError("Elegí dónde guardar el PDF.")

        try:
            cols = int(self.var_cols.get())
            rows = int(self.var_rows.get())
        except Exception:
            raise ValueError("Columnas y filas tienen que ser números enteros.")
        if cols < 1 or rows < 1:
            raise ValueError("Columnas y filas tienen que ser 1 o más.")

        width, height = self._page_size()
        if self.var_orient.get() == "landscape":
            width, height = max(width, height), min(width, height)
        else:
            width, height = min(width, height), max(width, height)

        try:
            margin = float(self.var_margin.get())
            gap = float(self.var_gap.get())
            dpi = int(float(self.var_dpi.get()))
            quality = int(float(self.var_quality.get()))
        except Exception:
            raise ValueError("Margen, espacio, resolución y calidad tienen que ser números.")

        if margin < 0 or gap < 0:
            raise ValueError("El margen y el espacio entre fotos no pueden ser negativos.")
        if margin * 2 >= min(width, height) - 0.2:
            raise ValueError("El margen es demasiado grande para ese tamaño de hoja.")
        if not (72 <= dpi <= 1200):
            raise ValueError("La resolución tiene que estar entre 72 y 1200 dpi.")
        if not (40 <= quality <= 100):
            raise ValueError("La calidad JPG tiene que estar entre 40 y 100.")

        return {
            "cols": cols, "rows": rows, "page": (width, height),
            "margin": margin, "gap": gap, "dpi": dpi, "quality": quality,
            "fit": self.var_fit.get(),
            "frame": bool(self.var_frame.get()),
            "captions": bool(self.var_captions.get()),
            "upscale": not bool(self.var_noupscale.get()),
            "output": self.var_output.get().strip(),
            "make_jpg": bool(self.var_make_jpg.get()),
            "dump_photos": bool(self.var_dump_photos.get()),
        }

    def generate(self):
        if self.busy:
            return
        try:
            options = self._collect_options()
        except ValueError as exc:
            messagebox.showwarning("Falta algo", str(exc))
            return

        output = options["output"]
        if not output.lower().endswith(".pdf"):
            output += ".pdf"
            options["output"] = output
            self.var_output.set(output)

        if os.path.exists(output):
            if not messagebox.askyesno(
                    "Ya existe ese archivo",
                    f"{os.path.basename(output)} ya existe.\n¿Reemplazarlo?"):
                return

        self._set_busy(True, "Armando las hojas…")
        threading.Thread(target=self._worker, args=(options,), daemon=True).start()

    def _worker(self, options):
        try:
            photos = engine.apply_rotations(self.photos, dict(self.rotations))
            sheets = engine.build_sheets(
                photos,
                cols=options["cols"],
                rows=options["rows"],
                page_size=options["page"],
                dpi=options["dpi"],
                margin_in=options["margin"],
                gap_in=options["gap"],
                fit=options["fit"],
                frame=options["frame"],
                captions=options["captions"],
                upscale=options["upscale"],
            )
            output = options["output"]
            folder = os.path.dirname(os.path.abspath(output))
            os.makedirs(folder, exist_ok=True)
            sheets[0].save(output, "PDF", resolution=options["dpi"], save_all=True,
                           append_images=sheets[1:], quality=options["quality"])

            base = os.path.splitext(os.path.basename(output))[0]
            if options["make_jpg"]:
                jpg_dir = os.path.join(folder, f"{base}_hojas")
                os.makedirs(jpg_dir, exist_ok=True)
                for i, sheet in enumerate(sheets, 1):
                    sheet.save(os.path.join(jpg_dir, f"hoja_{i:02d}.jpg"),
                               quality=options["quality"])
            if options["dump_photos"]:
                photo_dir = os.path.join(folder, f"{base}_fotos")
                os.makedirs(photo_dir, exist_ok=True)
                for i, (name, im) in enumerate(photos, 1):
                    stem = os.path.splitext(os.path.basename(name))[0]
                    im.save(os.path.join(photo_dir, f"{i:03d}_{stem}.jpg"), quality=95)

            self._post(self._finished, output, len(sheets), options, None)
        except Exception:
            self._post(self._finished, None, 0, options, traceback.format_exc())

    def _finished(self, output, pages, options, error):
        self._set_busy(False, "")
        if error:
            self.var_status.set("Hubo un error. Mirá el detalle abajo.")
            self._show_error(error)
            return
        self.last_output = output
        self.var_status.set(f"Listo: {pages} página(s) en {os.path.basename(output)}")
        self.notebook.select(self.tab_preview)
        self.render_preview()

    def _show_error(self, detail):
        log = os.path.join(paths.app_dir(), "error.log")
        try:
            with open(log, "w", encoding="utf-8") as fh:
                fh.write(detail)
        except Exception:
            log = "(no se pudo escribir el registro)"
        messagebox.showerror(
            "No se pudo generar el PDF",
            "Algo falló mientras se armaban las hojas.\n\n"
            f"El detalle quedó guardado en:\n{log}\n\n"
            + detail.strip().splitlines()[-1][:300],
        )

    # --------------------------------------------------------------- preview
    def render_preview(self):
        if self.busy or not self.photos:
            if not self.photos:
                messagebox.showinfo("Sin fotos", "Primero agregá un archivo con fotos.")
            return
        try:
            options = self._collect_options()
        except ValueError as exc:
            messagebox.showwarning("Falta algo", str(exc))
            return

        self._set_busy(True, "Preparando la vista…")

        def work():
            try:
                photos = engine.apply_rotations(self.photos, dict(self.rotations))
                sheets = engine.build_sheets(
                    photos[:options["cols"] * options["rows"]],
                    cols=options["cols"], rows=options["rows"],
                    page_size=options["page"], dpi=72,
                    margin_in=options["margin"], gap_in=options["gap"],
                    fit=options["fit"], frame=options["frame"],
                    captions=options["captions"], upscale=options["upscale"],
                )
                self._post(self._preview_ready, sheets[0], None)
            except Exception:
                self._post(self._preview_ready, None, traceback.format_exc())

        threading.Thread(target=work, daemon=True).start()

    def _preview_ready(self, image, error):
        self._set_busy(False, "")
        if error:
            self._show_error(error)
            return
        self.preview_source = image
        self.preview_size = (0, 0)
        self._show_preview()
        self.var_status.set("Vista previa de la página 1.")

    def _show_preview(self, _event=None):
        """Ajusta la vista previa al espacio disponible (y al redimensionar)."""
        if self.preview_source is None:
            return
        width = self.preview_label.winfo_width() - 24
        height = self.preview_label.winfo_height() - 24
        if width < 160 or height < 160:
            width, height = 620, 660
        if (width, height) == self.preview_size:
            return
        self.preview_size = (width, height)
        copy = self.preview_source.copy()
        copy.thumbnail((width, height), Image.LANCZOS)
        self.preview_image = ImageTk.PhotoImage(copy)
        self.preview_label.configure(image=self.preview_image)

    # ------------------------------------------------------------------ misc
    def _set_busy(self, busy, message):
        self.busy = busy
        self.btn_run.configure(state="disabled" if busy else "normal")
        if busy:
            self.progress.configure(mode="indeterminate")
            self.progress.start(12)
            if message:
                self.var_status.set(message)
        else:
            self.progress.stop()
            self.progress.configure(mode="determinate", value=0)

    def _on_close(self):
        if self.busy:
            if not messagebox.askyesno("Todavía trabajando",
                                       "Se está generando el PDF. ¿Cerrar igual?"):
                return
        self.destroy()


def main():
    try:
        app = App()
        # Si se abrió arrastrando un archivo sobre el acceso directo, precargarlo.
        preload = [a for a in sys.argv[1:] if os.path.exists(a)]
        if preload:
            app._append_inputs([os.path.abspath(p) for p in preload])
        app.mainloop()
    except Exception:
        detail = traceback.format_exc()
        try:
            with open(os.path.join(paths.app_dir(), "error.log"), "w", encoding="utf-8") as fh:
                fh.write(detail)
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("Hojas de fotos",
                                 "La ventana no pudo abrirse.\n\n"
                                 + detail.strip().splitlines()[-1][:300])
            root.destroy()
        except Exception:
            print(detail)
        raise


if __name__ == "__main__":
    main()
