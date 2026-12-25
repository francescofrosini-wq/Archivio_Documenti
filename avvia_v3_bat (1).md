@echo off
setlocal
cd /d "%~dp0"
REM Modalita: INTEGRALE — Perimetro canonico: 17 file (incluso test_api_regression.py)

REM Verifica, backup, auto-rinomina (con aliases) e pulizia duplicati obsoleti
where python >nul 2>&1
if %errorlevel% equ 0 (
    python -c "import re, shutil, pathlib, datetime; root=pathlib.Path('.').resolve(); bak=root/'backups'/'rename_backup'/datetime.datetime.now().strftime('%%d%%m%%Y_%%H%%M%%S'); canon=['archivio_ddt_v3_database.py','archivio_ddt_v3_rules.py','archivio_ddt_v3_pdf_prep.py','archivio_ddt_v3_ai.py','archivio_ddt_v3_reconcile.py','archivio_ddt_v3_services.py','archivio_ddt_v3_server.py','archivio_ddt_v3_index.html','archivio_ddt_v3_requirements.txt','avvia_v3.bat','installa_ufficio_v3_1_6.bat','ruff.toml','test_locale_v3_1_6.py','test_api_regression.py','contratto_e_piano_v3_1_6.md','inventario_file_v3_1_6.md','istruzioni_installazione_ufficio_v3_1_6.md']; aliases={'archivio_ddt_v3_database.py':['database_sqlite_v3_1_6','archivio_ddt_v3_database'],'archivio_ddt_v3_rules.py':['rules_v3_1_6','archivio_ddt_v3_rules'],'archivio_ddt_v3_pdf_prep.py':['pdf_prep_v3_1_6','archivio_ddt_v3_pdf_prep'],'archivio_ddt_v3_ai.py':['ai_v3_1_6','archivio_ddt_v3_ai'],'archivio_ddt_v3_reconcile.py':['reconcile_v3_1_6','archivio_ddt_v3_reconcile'],'archivio_ddt_v3_services.py':['services_v3_1_6','archivio_ddt_v3_services'],'archivio_ddt_v3_server.py':['server_v3_1_6','archivio_ddt_v3_server']}; strip_ext=lambda s: re.sub(r'(\.[a-zA-Z0-9]+)+$','',s.lower()); strip_dup=lambda s: re.sub(r'\s*\(\d+\)\s*$','',s); norm=lambda s: re.sub(r'_(py|html|bat|md|txt|toml)$','', strip_dup(strip_ext(strip_dup(s)))).replace('_','').replace('-','').replace('.','').replace(' ',''); match_tgt=lambda name: next((t for t in canon if norm(name)==norm(t) or any(norm(name).startswith(norm(a)) for a in aliases.get(t,[]))),None); files=[p for p in root.iterdir() if p.is_file() and p.name.lower()!='avvia_v3.bat']; groups={}; [groups.setdefault(match_tgt(p.name),[]).append(p) for p in files if match_tgt(p.name)]; ren=0; rem=0; [((bak.mkdir(parents=True,exist_ok=True)), [shutil.copy2(p,bak/p.name) for p in grp], (win:=max(grp,key=lambda p:p.stat().st_mtime)), (dst:=root/tgt), ((shutil.copy2(win,dst), ren:=ren+1) if win.resolve()!=dst.resolve() else None), [(p.unlink(), rem:=rem+1) for p in grp if p.resolve()!=dst.resolve() and p.exists()]) for tgt,grp in groups.items() if len(grp)>1 or (len(grp)==1 and grp[0].resolve()!=(root/tgt).resolve())]; print(f'[INFO] File rinominati: {ren} | Duplicati eliminati: {rem}')"
)

REM Apertura automatica browser su http://127.0.0.1:8765 non appena il server e' in ascolto
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "$url='http://127.0.0.1:8765'; $ok=$false; for($i=0;$i -lt 50;$i++){ try{ $c=New-Object System.Net.Sockets.TcpClient; $c.Connect('127.0.0.1',8765); $c.Close(); $ok=$true; break } catch { Start-Sleep -Milliseconds 300 } } if($ok){ Start-Process $url }"

REM Avvio server FastAPI locale (127.0.0.1:8765) con fallback su python -m uvicorn
where uvicorn >nul 2>&1
if %errorlevel% equ 0 (
    uvicorn archivio_ddt_v3_server:app --host 127.0.0.1 --port 8765
) else (
    python -m uvicorn archivio_ddt_v3_server:app --host 127.0.0.1 --port 8765
)
if %errorlevel% neq 0 (
    echo [ERRORE] Impossibile avviare il server. Controlla Python e le dipendenze in archivio_ddt_v3_requirements.txt.
    pause
)
endlocal