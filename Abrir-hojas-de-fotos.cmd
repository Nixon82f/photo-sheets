@echo off
rem ---------------------------------------------------------------------------
rem  Abre la ventana de "Hojas de fotos".
rem  Tambien podes arrastrar un PDF sobre este archivo y se abre ya cargado.
rem
rem  Busca un Python que tenga Pillow y tkinter. Si en tu PC el Python "normal"
rem  no lo tiene, podes indicar cual usar de dos maneras:
rem     - Creando un archivo python-path.txt junto a este .cmd con la ruta
rem       completa a python.exe (o pythonw.exe), o
rem     - Definiendo la variable de entorno PHOTOSHEETS_PYTHON.
rem ---------------------------------------------------------------------------
setlocal enabledelayedexpansion
set "ROOT=%~dp0"
set "PYTHONPATH=%ROOT%;%PYTHONPATH%"

rem 1) interprete indicado en esta misma carpeta
if exist "%ROOT%python-path.txt" (
    set "LP="
    set /p LP=<"%ROOT%python-path.txt"
    if defined LP (
        "!LP!" -c "import PIL, tkinter" >nul 2>&1 && (
            set "LPW=!LP:python.exe=pythonw.exe!"
            if exist "!LPW!" (
                start "" "!LPW!" -m photo_sheets.gui %*
            ) else (
                start "" "!LP!" -m photo_sheets.gui %*
            )
            exit /b 0
        )
    )
)

rem 2) variable de entorno
if defined PHOTOSHEETS_PYTHON (
    "%PHOTOSHEETS_PYTHON%" -c "import PIL, tkinter" >nul 2>&1 && (
        start "" "%PHOTOSHEETS_PYTHON%" -m photo_sheets.gui %*
        exit /b 0
    )
)

rem 3) el Python del sistema
where py >nul 2>&1 && py -3 -c "import PIL, tkinter" >nul 2>&1 && (
    start "" pyw -3 -m photo_sheets.gui %*
    exit /b 0
)

where python >nul 2>&1 && python -c "import PIL, tkinter" >nul 2>&1 && (
    start "" pythonw -m photo_sheets.gui %*
    exit /b 0
)

echo.
echo   No encontre un Python con Pillow y tkinter.
echo.
echo   Opcion 1: instalar lo que falta
echo       py -m pip install Pillow
echo.
echo   Opcion 2: si ya tenes un Python que sirve, escribi su ruta completa
echo   en un archivo llamado python-path.txt junto a este .cmd, por ejemplo:
echo       C:\Python312\python.exe
echo.
echo   (Tambien podes definir la variable PHOTOSHEETS_PYTHON con esa ruta.)
echo.
pause
exit /b 1
