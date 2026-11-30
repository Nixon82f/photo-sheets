@echo off
rem ---------------------------------------------------------------------------
rem  Arrastra un PDF (o una carpeta de fotos) sobre este archivo y arma las
rem  hojas al lado del original, aplicando el rotations.txt que encuentre.
rem
rem  Es la version sin ventana: sirve para convertir varios archivos de una vez.
rem  Si tu Python habitual no tiene Pillow, mira las opciones en
rem  Abrir-hojas-de-fotos.cmd (python-path.txt o PHOTOSHEETS_PYTHON).
rem ---------------------------------------------------------------------------
setlocal enabledelayedexpansion
set "ROOT=%~dp0"
set "PYTHONPATH=%ROOT%;%PYTHONPATH%"

if "%~1"=="" (
    echo.
    echo   Arrastra un PDF o una carpeta de fotos sobre este archivo.
    echo.
    pause
    exit /b 1
)

if exist "%ROOT%python-path.txt" (
    set "LP="
    set /p LP=<"%ROOT%python-path.txt"
    if defined LP (
        "!LP!" -c "import PIL" >nul 2>&1 && (
            "!LP!" -m photo_sheets %*
            goto done
        )
    )
)

if defined PHOTOSHEETS_PYTHON (
    "%PHOTOSHEETS_PYTHON%" -c "import PIL" >nul 2>&1 && (
        "%PHOTOSHEETS_PYTHON%" -m photo_sheets %*
        goto done
    )
)

where py >nul 2>&1 && py -3 -c "import PIL" >nul 2>&1 && (
    py -3 -m photo_sheets %*
    goto done
)

where python >nul 2>&1 && python -c "import PIL" >nul 2>&1 && (
    python -m photo_sheets %*
    goto done
)

echo.
echo   No encontre un Python con Pillow.
echo   Instalalo con:  py -m pip install Pillow
echo   o indicá la ruta en python-path.txt (ver Abrir-hojas-de-fotos.cmd).
echo.
pause
exit /b 1

:done
echo.
pause
