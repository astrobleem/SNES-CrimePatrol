@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "movies=%~dp0data\crimepack\Crime Patrol"
if not exist "%movies%\." if exist "E:\gh\SNES-CrimePatrol\data\crimepack\Crime Patrol\." set "movies=E:\gh\SNES-CrimePatrol\data\crimepack\Crime Patrol"
if not "%~1"=="" set "movies=%~f1"
pushd "%~dp0" || exit /b 1
set "pythoncmd=py -3"
if defined VIRTUAL_ENV set "pythoncmd=python"
if defined CONDA_PREFIX set "pythoncmd=python"
%pythoncmd% -V >nul 2>&1
if errorlevel 1 set "pythoncmd=python"
if exist ".venv-campaign\Scripts\python.exe" set "pythoncmd=.venv-campaign\Scripts\python.exe"
echo Reading clip names and durations from "%movies%"
%pythoncmd% tools\cp_media.py inventory "%movies%\." --output "CrimePatrol-files.json"
if errorlevel 1 goto failed
echo Clip list saved in "%CD%\CrimePatrol-files.json"
popd
if not defined CP_NO_PAUSE pause
exit /b 0

:failed
echo The listing failed. Check the movie folder and Python 3 installation.
popd
if not defined CP_NO_PAUSE pause
exit /b 1
