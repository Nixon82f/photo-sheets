# Hojas de fotos · Photo Sheets

Toma un PDF en el que **cada página es una foto** (típico de un "escaneo" de fotos
sueltas con el celular) y las reacomoda en hojas imprimibles con **varias fotos
por página** — 6 por defecto. También acepta una carpeta con JPG/PNG.

Funciona igual en **Windows, Linux y macOS**. Lo único que necesita es Python 3
y Pillow: no hace falta poppler, Ghostscript, PyMuPDF ni nada parecido.

![Pestaña Diseño](docs/screenshot-design.png)

## Qué hace bien

- **No re-escanea nada.** Saca el JPEG original de adentro del PDF y lo vuelve a
  acomodar, así que no hay pérdida más allá de la recompresión del armado.
- **Deja enderezar cada foto viéndola.** Los PDF de escaneo no traen ninguna
  marca de rotación: las fotos que estaban de costado quedan de costado. La
  pestaña *Fotos y giros* muestra las fotos numeradas y las giras con un clic;
  el resultado se guarda en `rotations.txt`.
- **Vista previa antes de generar**, para no descubrir el resultado recién al
  imprimir.
- **Nunca toca el archivo original.**

![Pestaña Fotos y giros](docs/screenshot-photos.png)

## Instalación

### Sin instalar nada (lo más fácil)

En **[Releases](../../releases)** hay un ejecutable por sistema, armado
automáticamente desde este repo:

| Sistema | Archivo | Qué hacer |
| --- | --- | --- |
| Windows | `photo-sheets-gui-windows.exe` | doble clic. No necesita Python |
| Windows (sin ventana) | `photo-sheets-windows.exe` | arrastrarle un PDF o una carpeta de fotos |
| Linux | `photo-sheets-gui-linux` | `chmod +x` y ejecutar |
| macOS | `photo-sheets-gui-macos` | `chmod +x` y ejecutar |

Los binarios no necesitan Python instalado: llevan todo adentro. Si Windows
SmartScreen avisa que "no se reconoce la aplicación", es porque el ejecutable no
está firmado; se puede seguir con *Más información → Ejecutar de todas formas*.

También podés arrastrarle fotos o un PDF al ejecutable y se abre ya cargado.

### Con Python

Solo necesitás **Python 3.9 o más** con **Pillow** y **tkinter** (tkinter viene
incluido con Python en Windows y macOS).

#### Windows

1. Instalá Python desde <https://python.org> marcando **"Add Python to PATH"**.
2. Doble clic en `Abrir-hojas-de-fotos.cmd`. Si falta Pillow, el propio archivo
   te dice qué comando correr:
   ```
   py -m pip install Pillow
   ```

> Si en tu PC hay varios Python y el de `PATH` no tiene Pillow, escribí la ruta
> del que sí sirve en un archivo `python-path.txt` junto al `.cmd`. Los
> lanzadores también aceptan la variable `PHOTOSHEETS_PYTHON`.

#### Linux

```bash
sudo apt install python3 python3-tk python3-pil      # Debian / Ubuntu
# sudo dnf install python3 python3-tkinter python3-pillow   # Fedora
./abrir-hojas-de-fotos.sh
```

Para tenerlo en el menú de aplicaciones:

```bash
./instalar-menu-linux.sh              # solo el menú
./instalar-menu-linux.sh --escritorio # menú + icono en el escritorio
```

#### macOS

```bash
python3 -m pip install Pillow
./abrir-hojas-de-fotos.sh
```

#### Con pip, en cualquier sistema

```bash
pip install .                 # o: pip install ".[heic]" para fotos de iPhone
photo-sheets                  # version sin ventana
photo-sheets-gui              # la ventana
```

## Qué se le puede dar

Las tres cosas se pueden mezclar en la misma corrida, y el orden en que las
agregás es el orden de las fotos:

| Entrada | Cómo |
| --- | --- |
| **Un PDF** con una foto por página | botón *Agregar PDF…*, o arrastrarlo |
| **Varias fotos sueltas** (JPG/PNG/TIFF/WebP…) | botón *Agregar fotos…*, seleccionando varias con Ctrl o Shift |
| **Una carpeta entera** | botón *Agregar carpeta…*, o arrastrarla |

Dentro de una carpeta el orden es **natural**: `foto2.jpg` va antes que
`foto10.jpg` (no como el orden alfabético, que pondría `foto10` primero). Los
archivos que agregás a mano quedan en el orden en que los elegiste.

Si tenés fotos de iPhone en **HEIC**, instalá el extra y se abren solas:

```bash
pip install pillow-heif      # o al instalar: pip install ".[heic]"
```

## Uso: la ventana

1. **Agregar PDF…**, **Agregar fotos…** o **Agregar carpeta…** (o arrastrá algo
   sobre `Abrir-hojas-de-fotos.cmd` / el `.exe`).
2. En **Diseño**, ajustá lo que quieras: columnas y filas, tamaño de hoja
   (Carta, A4, Legal, Tabloide, A3, A5, 4×6, 5×7 o medidas propias), orientación,
   margen, espacio entre fotos, marco, numeración, dpi y calidad.
3. En **Fotos y giros**, hacé clic en una foto y usá **⟲ / ⟳ / 180°**
   (doble clic = girar a la derecha). **Guardar giros** lo deja en `rotations.txt`.
4. En **Vista previa**, mirá cómo queda la página 1.
5. Elegí **Guardar como** y apretá **Generar PDF**.

## Uso: sin ventana

```bash
python -m photo_sheets Pictures.pdf
python -m photo_sheets Pictures.pdf --cols 3 --rows 2 --landscape
python -m photo_sheets ./fotos --page a4 --margin 0.3 --frame
python -m photo_sheets Pictures.pdf --rotate "@rotations.txt"
```

En Windows también podés arrastrar el PDF sobre **`Hacer-hojas.cmd`**.

| Opción | Significado | Por defecto |
| --- | --- | --- |
| `-o, --output` | PDF de salida | `<entrada>_<cols>x<rows>.pdf` |
| `--cols` / `--rows` | forma de la cuadrícula | `2` / `3` = 6 por página |
| `--per-page` | elige cols/rows para llegar a ese número (4, 9…) | — |
| `--page` | `letter`, `legal`, `a4`, `a3`, `tabloid`, `a5`, `4x6`, `5x7` o `Ancho×Alto` en pulgadas | `letter` |
| `--landscape` | hoja horizontal | vertical |
| `--margin` | margen en pulgadas | `0.4` |
| `--gap` | espacio entre fotos en pulgadas | `0.15` |
| `--fit` | `contain` = foto entera; `cover` = llena y recorta | `contain` |
| `--frame` | marco gris alrededor de cada foto | no |
| `--captions` | numerar cada foto | no |
| `--dpi` | resolución de salida | `300` |
| `--quality` | calidad JPEG dentro del PDF | `92` |
| `--rotate` | enderezar `NÚMERO:GRADOS`, separado por comas o `@archivo` | — |
| `--no-auto-rotate` | no levantar automáticamente el `rotations.txt` de al lado | — |
| `--jpg-dir DIR` | además, cada hoja como JPG | — |
| `--dump-photos DIR` | además, las fotos individuales | — |
| `--no-upscale` | nunca agrandar más allá de los píxeles originales | no |

## Los giros

Un PDF de escaneo no dice para qué lado estaba cada foto, y los JPEG no traen
EXIF. Por eso los giros son una lista explícita, `rotations.txt`, que vive
**al lado del PDF** (así cada álbum tiene la suya):

```
# número de foto   grados en sentido horario (negativo = a la izquierda)
4    -90
37    90
23   180
```

La numeración es el orden en que aparecen las fotos en el PDF. La ventana te
muestra ese número debajo de cada foto, y hay un ejemplo en
[`examples/rotations.example.txt`](examples/rotations.example.txt).

## Cómo funciona

`photo_sheets/engine.py` implementa un lector de PDF mínimo y suficiente:
resuelve `/Pages → /Kids` para respetar el orden de páginas, sigue las
referencias `/Resources → /XObject`, y decodifica las cadenas de filtros
`FlateDecode`, `DCTDecode`, `JPXDecode`, `ASCII85`, `ASCIIHex` y `RunLength`,
incluidos los predictores PNG/TIFF. Con eso obtiene el JPEG original de cada
página sin depender de ninguna librería de PDF.

Después compone las hojas con Pillow y las guarda como PDF multipágina.

## Estructura

```
photo_sheets/
├── engine.py     lógica pura: extracción de PDF, giros, armado de hojas
├── cli.py        línea de comandos
├── gui.py        ventana tkinter
├── paths.py      dónde vive rotations.txt
└── system.py     diferencias entre Windows / macOS / Linux
Abrir-hojas-de-fotos.cmd   ventana (Windows)
abrir-hojas-de-fotos.sh    ventana (Linux/macOS)
Hacer-hojas.cmd            sin ventana (Windows, arrastrar y soltar)
hacer-hojas.sh             sin ventana (Linux/macOS)
packaging/                 armado de los .exe con PyInstaller
tests/                     tests automáticos
examples/                  generador de PDF de demo y ejemplo de rotations.txt
```

### Los ejecutables de Releases

Los binarios no se guardan en el repo: los arma GitHub Actions con PyInstaller
en cada sistema, así cada uno lleva su propio Python adentro.

```bash
python packaging/build_binaries.py     # local; requiere pip install pyinstaller
```

El workflow `.github/workflows/release.yml` corre en cada tag `v*` (y a mano
desde la pestaña *Actions*). Si publicás una versión:

```bash
git tag v1.0.0
git push --tags
```

## Tests

```bash
python -m unittest discover -s tests -v
```

No necesitan tkinter, ni red, ni fotos: generan sus propias imágenes y su propio
PDF, y verifican el ida y vuelta (armar un PDF y volver a leerlo). Corren en
Linux, Windows y macOS en cada push (ver `.github/workflows/ci.yml`).

Para probar la herramienta sin fotos personales:

```bash
python examples/make_demo_pdf.py 8 examples/demo-fotos.pdf
python -m photo_sheets examples/demo-fotos.pdf
```

## Licencia

MIT — ver [LICENSE](LICENSE).

---

## English

**Photo Sheets** turns photos into printable sheets with several photos per
page — 6 by default. Input can be a PDF whose pages hold one photo each (a phone
"scan" of loose pictures), **a folder of images, or a bunch of individual image
files**; they can be mixed, and the order you add them is the order on the
sheets. It also lets you straighten photos interactively, because scanned PDFs
carry no rotation information.

- **No Python needed:** download a prebuilt executable from *Releases*
  (`photo-sheets-gui-windows.exe`, `photo-sheets-gui-linux`,
  `photo-sheets-gui-macos`). Drag files onto it to start with them loaded.
- With Python: `pip install .` and use `photo-sheets` / `photo-sheets-gui`, or
  the `.cmd` / `.sh` launchers in the repo.
- Loose images: folders are sorted naturally (`foto2` before `foto10`); HEIC from
  iPhones works with `pip install ".[heic]"`.
- No PDF library required: the extractor is implemented in `photo_sheets/engine.py`.
- The GUI is in Spanish; the CLI and code are in English.
- Tests: `python -m unittest discover -s tests -v`.
- Binaries are built by GitHub Actions on every `v*` tag (see
  `.github/workflows/release.yml`).

```bash
photo-sheets Pictures.pdf --cols 2 --rows 3 --page letter
photo-sheets ./fotos --fit cover --frame --jpg-dir sheets
photo-sheets a.jpg b.jpg c.jpg --cols 2 --rows 2
```

MIT licensed.
