@echo off
setlocal enabledelayedexpansion

REM ============================================================================
REM  {{APP_DISPLAY_NAME}} Machine Setup Script (v{{APP_VERSION}})
REM
REM  Usage:
REM    setup.bat [install|uninstall|-1] [options]
REM
REM  Actions:
REM    install              Configure auto-start / OS service (default)
REM    uninstall, -1        Remove auto-start, scheduled task, and OS service
REM
REM  Options:
REM    --mode <mode>        Startup mode: both (default) | desktop | service
REM    --service            Shorthand for --mode service
REM    --start              Start the Windows service after install
REM    --quiet, --no-pause  Non-interactive mode (never pause on exit)
REM    -h, --help           Show this usage text
REM
REM  Notes:
REM    - Requires an elevated Administrator shell (HKLM, Task Scheduler, SCM).
REM    - Preserves machine identity & outbox under %PROGRAMDATA%\{{APP_NAME}}\agent.
REM ============================================================================

set "APP_NAME={{APP_NAME}}"
set "APP_DISPLAY_NAME={{APP_DISPLAY_NAME}}"
set "APP_VERSION={{APP_VERSION}}"
set "SERVICE_NAME={{SERVICE_NAME}}"
set "TASK_NAME=%APP_NAME%"
set "RUN_REG_HKLM=HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
set "RUN_REG_HKCU=HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Run"

REM Full paths: a bare name is looked for in the current folder first.
set "SYS=%SystemRoot%\System32"

set "ACTION=install"
set "MODE=both"
set "START_AFTER=0"
set "QUIET=0"
set "EXIT_CODE=0"

if defined CI set "QUIET=1"
if defined BATCH_NO_PAUSE set "QUIET=1"

REM Before the arguments are read: "shift" also moves %0, and %~dp0 would then mean the current folder.
for %%I in ("%~dp0..") do set "PARENT_DIR=%%~fI"
for %%I in ("%~dp0.") do set "SCRIPT_DIR=%%~fI"

REM ---- Parse CLI arguments ---------------------------------------------------
:parse_args
if "%~1"=="" goto :args_done
set "ARG=%~1"
if /I "%ARG%"=="-h" goto :show_help
if /I "%ARG%"=="--help" goto :show_help
if /I "%ARG%"=="install" (
    set "ACTION=install"
    shift
    goto :parse_args
)
if /I "%ARG%"=="uninstall" (
    set "ACTION=uninstall"
    shift
    goto :parse_args
)
if "%ARG%"=="-1" (
    set "ACTION=uninstall"
    shift
    goto :parse_args
)
if /I "%ARG%"=="--service" (
    set "MODE=service"
    shift
    goto :parse_args
)
if /I "%ARG%"=="--mode" (
    if "%~2"=="" (
        echo [ERROR] --mode requires a value: desktop, service, or both.
        set "EXIT_CODE=2"
        goto :finish
    )
    set "MODE=%~2"
    shift
    shift
    goto :parse_args
)
if /I "%ARG%"=="--start" (
    set "START_AFTER=1"
    shift
    goto :parse_args
)
if /I "%ARG%"=="--quiet" (
    set "QUIET=1"
    shift
    goto :parse_args
)
if /I "%ARG%"=="--no-pause" (
    set "QUIET=1"
    shift
    goto :parse_args
)
echo [ERROR] Unknown argument: %ARG%
set "EXIT_CODE=2"
goto :finish

:args_done

if /I not "%MODE%"=="desktop" if /I not "%MODE%"=="service" if /I not "%MODE%"=="both" (
    echo [ERROR] Invalid --mode "%MODE%". Expected: desktop, service, or both.
    set "EXIT_CODE=2"
    goto :finish
)

REM ---- Resolve executable path (supports _internal\setup.bat or root setup.bat)
set "APP_ROOT="
set "EXEC_FILE="

if exist "%PARENT_DIR%\%APP_NAME%.exe" (
    set "APP_ROOT=%PARENT_DIR%"
    set "EXEC_FILE=%PARENT_DIR%\%APP_NAME%.exe"
) else if exist "%SCRIPT_DIR%\%APP_NAME%.exe" (
    set "APP_ROOT=%SCRIPT_DIR%"
    set "EXEC_FILE=%SCRIPT_DIR%\%APP_NAME%.exe"
) else (
    set "APP_ROOT=%PARENT_DIR%"
    set "EXEC_FILE=%PARENT_DIR%\%APP_NAME%.exe"
)

REM ---- Require elevation -----------------------------------------------------
"%SYS%\net.exe" session >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Administrator privileges are required to run %APP_DISPLAY_NAME% setup.
    echo         Right-click and select "Run as administrator", or run from an elevated prompt.
    set "EXIT_CODE=5"
    goto :finish
)

if /I "%ACTION%"=="uninstall" goto :do_uninstall

REM ============================================================================
REM  INSTALL
REM ============================================================================
echo [INFO] Configuring %APP_DISPLAY_NAME% v%APP_VERSION% (action=install, mode=%MODE%)
echo [INFO] Executable: !EXEC_FILE!

REM Inside a block, paths without quotes need !...!: the bracket in "Program Files (x86)" would end the block.
if not exist "%EXEC_FILE%" (
    echo [ERROR] Executable not found: !EXEC_FILE!
    set "EXIT_CODE=1"
    goto :finish
)

REM Administrators, and the service as SYSTEM, run this program: refuse a folder in which users could replace it.
"%EXEC_FILE%" service check-folder
if not "!errorlevel!"=="0" (
    echo [ERROR] Nothing was set up.
    set "EXIT_CODE=4"
    goto :finish
)

REM Another copy would run beside this one, or an earlier version would come back.
"%SYS%\reg.exe" query "%RUN_REG_HKLM%" /v "%TASK_NAME%" >nul 2>&1
if not errorlevel 1 (
    "%SYS%\reg.exe" query "%RUN_REG_HKLM%" /v "%TASK_NAME%" | "%SYS%\find.exe" /I "%EXEC_FILE%" >nul
    if errorlevel 1 goto :other_copy
)
"%SYS%\sc.exe" query "%SERVICE_NAME%" >nul 2>&1
if not errorlevel 1 (
    "%SYS%\sc.exe" qc "%SERVICE_NAME%" 4096 | "%SYS%\find.exe" /I "%EXEC_FILE%" >nul
    if errorlevel 1 goto :other_copy
)

if /I not "%MODE%"=="desktop" (
    call :install_service
    if errorlevel 1 ( set "EXIT_CODE=1" & goto :finish )
)
if /I not "%MODE%"=="service" (
    call :install_desktop
    if errorlevel 1 ( set "EXIT_CODE=1" & goto :finish )
)

echo [OK] %APP_DISPLAY_NAME% setup completed successfully.
goto :finish

REM ============================================================================
REM  UNINSTALL (idempotent)
REM ============================================================================
:do_uninstall
echo [INFO] Removing %APP_DISPLAY_NAME% startup configuration (action=uninstall)

REM 1. Stop and uninstall Windows Service if present
"%SYS%\sc.exe" query "%SERVICE_NAME%" >nul 2>&1
if not errorlevel 1 (
    echo [INFO] Stopping and removing Windows Service "%SERVICE_NAME%"...
    if exist "%EXEC_FILE%" (
        "%EXEC_FILE%" service uninstall --service-name "%SERVICE_NAME%"
    ) else (
        "%SYS%\sc.exe" stop "%SERVICE_NAME%" >nul 2>&1
        "%SYS%\sc.exe" delete "%SERVICE_NAME%" >nul 2>&1
    )
) else (
    echo [INFO] Windows Service "%SERVICE_NAME%" not installed; skipping.
)

REM 2. Stop running desktop agent instances cleanly before cleanup
"%SYS%\tasklist.exe" /FI "IMAGENAME eq %APP_NAME%.exe" 2>nul | "%SYS%\find.exe" /I "%APP_NAME%.exe" >nul
if not errorlevel 1 (
    echo [INFO] Stopping running %APP_NAME%.exe process...
    "%SYS%\taskkill.exe" /IM "%APP_NAME%.exe" /T /F >nul 2>&1
)

REM 3. Remove scheduled task if present
"%SYS%\schtasks.exe" /query /tn "%TASK_NAME%" >nul 2>&1
if not errorlevel 1 (
    echo [INFO] Deleting Task Scheduler entry "%TASK_NAME%"...
    "%SYS%\schtasks.exe" /delete /tn "%TASK_NAME%" /f >nul 2>&1
    if errorlevel 1 (
        echo [WARN] Could not delete scheduled task "%TASK_NAME%".
    )
) else (
    echo [INFO] Task Scheduler entry "%TASK_NAME%" not found; skipping.
)

REM 4. Remove machine-wide and legacy per-user Run registry entries
"%SYS%\reg.exe" query "%RUN_REG_HKLM%" /v "%TASK_NAME%" >nul 2>&1
if not errorlevel 1 (
    echo [INFO] Removing HKLM startup entry "%TASK_NAME%"...
    "%SYS%\reg.exe" delete "%RUN_REG_HKLM%" /v "%TASK_NAME%" /f >nul 2>&1
)

"%SYS%\reg.exe" query "%RUN_REG_HKCU%" /v "%TASK_NAME%" >nul 2>&1
if not errorlevel 1 (
    echo [INFO] Removing legacy HKCU startup entry "%TASK_NAME%"...
    "%SYS%\reg.exe" delete "%RUN_REG_HKCU%" /v "%TASK_NAME%" /f >nul 2>&1
)

echo [OK] %APP_DISPLAY_NAME% startup configuration removed.
goto :finish

REM ============================================================================
REM  SUBROUTINES
REM ============================================================================
:other_copy
echo [ERROR] %APP_DISPLAY_NAME% is already set up from another folder. Uninstall it first:
echo         uninstall its package, or see "Remove a version without a record" in the ReadMe.md of the package.
set "EXIT_CODE=3"
goto :finish

:install_desktop
REM Not in TEMP or next to the program: users could change the task between writing and registering it.
set "XML_FILE=%SystemRoot%\%APP_NAME%_task_%RANDOM%_%RANDOM%.xml"
echo [INFO] Writing Task Scheduler definition to temporary XML...

REM No encoding in the first line: schtasks converts the file itself and then refuses one that names UTF-8.
(
echo ^<?xml version="1.0"?^>
echo ^<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task"^>
echo   ^<RegistrationInfo^>
echo     ^<Description^>%APP_DISPLAY_NAME% desktop agent auto-start and hourly watchdog^</Description^>
echo   ^</RegistrationInfo^>
echo   ^<Triggers^>
echo     ^<LogonTrigger^>
echo       ^<Enabled^>true^</Enabled^>
echo     ^</LogonTrigger^>
echo     ^<SessionStateChangeTrigger^>
echo       ^<Enabled^>true^</Enabled^>
echo       ^<StateChange^>ConsoleConnect^</StateChange^>
echo     ^</SessionStateChangeTrigger^>
echo     ^<SessionStateChangeTrigger^>
echo       ^<Enabled^>true^</Enabled^>
echo       ^<StateChange^>RemoteConnect^</StateChange^>
echo     ^</SessionStateChangeTrigger^>
echo     ^<CalendarTrigger^>
echo       ^<Repetition^>
echo         ^<Interval^>PT1H^</Interval^>
echo         ^<StopAtDurationEnd^>false^</StopAtDurationEnd^>
echo       ^</Repetition^>
echo       ^<StartBoundary^>2025-01-01T00:00:00^</StartBoundary^>
echo       ^<Enabled^>true^</Enabled^>
echo       ^<ScheduleByDay^>
echo         ^<DaysInterval^>1^</DaysInterval^>
echo       ^</ScheduleByDay^>
echo     ^</CalendarTrigger^>
echo   ^</Triggers^>
echo   ^<Principals^>
echo     ^<Principal id="Author"^>
echo       ^<GroupId^>BUILTIN\Users^</GroupId^>
echo       ^<RunLevel^>LeastPrivilege^</RunLevel^>
echo     ^</Principal^>
echo   ^</Principals^>
echo   ^<Settings^>
echo     ^<MultipleInstancesPolicy^>IgnoreNew^</MultipleInstancesPolicy^>
echo     ^<DisallowStartIfOnBatteries^>false^</DisallowStartIfOnBatteries^>
echo     ^<StopIfGoingOnBatteries^>false^</StopIfGoingOnBatteries^>
echo     ^<AllowHardTerminate^>true^</AllowHardTerminate^>
echo     ^<StartWhenAvailable^>true^</StartWhenAvailable^>
echo     ^<RunOnlyIfNetworkAvailable^>false^</RunOnlyIfNetworkAvailable^>
echo     ^<IdleSettings^>
echo       ^<StopOnIdleEnd^>false^</StopOnIdleEnd^>
echo       ^<RestartOnIdle^>false^</RestartOnIdle^>
echo     ^</IdleSettings^>
echo     ^<AllowStartOnDemand^>true^</AllowStartOnDemand^>
echo     ^<Enabled^>true^</Enabled^>
echo     ^<Hidden^>false^</Hidden^>
echo     ^<RunOnlyIfIdle^>false^</RunOnlyIfIdle^>
echo     ^<WakeToRun^>false^</WakeToRun^>
echo     ^<ExecutionTimeLimit^>PT0S^</ExecutionTimeLimit^>
echo     ^<Priority^>7^</Priority^>
echo     ^<RestartOnFailure^>
echo       ^<Interval^>PT1M^</Interval^>
echo       ^<Count^>3^</Count^>
echo     ^</RestartOnFailure^>
echo   ^</Settings^>
echo   ^<Actions Context="Author"^>
echo     ^<Exec^>
echo       ^<Command^>"%EXEC_FILE%"^</Command^>
echo       ^<WorkingDirectory^>!APP_ROOT!^</WorkingDirectory^>
echo     ^</Exec^>
echo   ^</Actions^>
echo ^</Task^>
) > "%XML_FILE%"

if not exist "%XML_FILE%" (
    echo [ERROR] Failed to write temporary Task Scheduler XML: !XML_FILE!
    exit /b 1
)

echo [INFO] Registering Task Scheduler entry "%TASK_NAME%"...
"%SYS%\schtasks.exe" /create /tn "%TASK_NAME%" /xml "%XML_FILE%" /f
set "TASK_RC=!errorlevel!"
del /f /q "%XML_FILE%" >nul 2>&1

if !TASK_RC! neq 0 (
    echo [ERROR] schtasks /create failed with exit code !TASK_RC!.
    exit /b 1
)

echo [INFO] Registering machine-wide HKLM Run startup entry...
"%SYS%\reg.exe" add "%RUN_REG_HKLM%" /v "%TASK_NAME%" /t REG_SZ /d "\"%EXEC_FILE%\"" /f >nul
if errorlevel 1 (
    echo [ERROR] Failed to write HKLM Run registry entry.
    exit /b 1
)

REM Clean up legacy per-user HKCU entry if present from older versions
"%SYS%\reg.exe" query "%RUN_REG_HKCU%" /v "%TASK_NAME%" >nul 2>&1
if not errorlevel 1 (
    "%SYS%\reg.exe" delete "%RUN_REG_HKCU%" /v "%TASK_NAME%" /f >nul 2>&1
)

exit /b 0

:install_service
echo [INFO] Installing Windows Service "%SERVICE_NAME%"...
if "%START_AFTER%"=="1" (
    "%EXEC_FILE%" service install --service-name "%SERVICE_NAME%" --start
) else (
    "%EXEC_FILE%" service install --service-name "%SERVICE_NAME%"
)
REM Not "if errorlevel 1": a crashed program ends with a negative code.
if not "!errorlevel!"=="0" (
    echo [ERROR] Windows Service installation failed.
    exit /b 1
)
exit /b 0

:show_help
echo.
echo %APP_DISPLAY_NAME% Setup (v%APP_VERSION%)
echo Usage: setup.bat [install^|uninstall^|-1] [--mode desktop^|service^|both] [--service] [--start] [--quiet]
echo.
set "EXIT_CODE=0"
goto :finish

:finish
if "%QUIET%"=="0" pause
exit /b %EXIT_CODE%