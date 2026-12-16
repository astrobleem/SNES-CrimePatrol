@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "output=movies"
set "options="
set "launcher=BuildMovies.cmd"
if defined CP_STORE_ONLY (
    set "output=store-test"
    set "options=--store-only"
    set "launcher=TryStore.cmd"
)
rem Resolve a dropped or relative path before changing directories.
set "movies=%~dp0data\crimepack\Crime Patrol"
if not exist "%movies%\." if exist "E:\gh\SNES-CrimePatrol\data\crimepack\Crime Patrol\." set "movies=E:\gh\SNES-CrimePatrol\data\crimepack\Crime Patrol"
if not "%~1"=="" set "movies=%~f1"
pushd "%~dp0" || exit /b 1
if not exist "%movies%\." goto no_movies

set "rom=prebuilt\CrimePatrol.sfc"
if not exist "%rom%" set "rom=distribution\CrimePatrol.sfc"
if not exist "%rom%" goto no_rom

set "pythoncmd=py -3"
if defined VIRTUAL_ENV set "pythoncmd=python"
if defined CONDA_PREFIX set "pythoncmd=python"
%pythoncmd% -V >nul 2>&1
if errorlevel 1 set "pythoncmd=python"
if exist ".venv-campaign\Scripts\python.exe" set "pythoncmd=.venv-campaign\Scripts\python.exe"
%pythoncmd% -V >nul 2>&1
if errorlevel 1 goto no_python
%pythoncmd% -c "import numpy; from PIL import Image, ImageDraw" >nul 2>&1
if not errorlevel 1 goto convert

echo Installing the converter dependencies in the local .venv-campaign folder...
if exist ".venv-campaign\Scripts\python.exe" goto install
%pythoncmd% -m venv .venv-campaign
if errorlevel 1 goto failed
:install
set "pythoncmd=.venv-campaign\Scripts\python.exe"
%pythoncmd% -m pip install -r requirements-campaign.txt
if errorlevel 1 goto failed

:convert
echo Reading videos from "%movies%"
echo Using "%rom%"
%pythoncmd% -u tools\build_campaign.py --media "%movies%\." --output "%output%" --rom "%rom%" --workers 4 --cache ".campaign-cache" %options%
if errorlevel 1 goto failed
echo Build complete. Output folder "%CD%\%output%"
popd
if not defined CP_NO_PAUSE pause
exit /b 0

:no_movies
echo Cannot find "%movies%". Drag the media folder containing Rookie onto %launcher%.
goto failed
:no_rom
echo Missing CrimePatrol.sfc. Put the campaign ROM in prebuilt or distribution.
goto failed
:no_python
echo Install Python 3 with pip and venv, then reopen this launcher.
:failed
echo Build failed. Check the message above.
echo Keep .campaign-cache and run %launcher% again to reuse completed clips.
popd
if not defined CP_NO_PAUSE pause
exit /b 1
