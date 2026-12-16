@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "CP_STORE_ONLY=1"
"%~dp0BuildMovies.cmd" "%~1"
