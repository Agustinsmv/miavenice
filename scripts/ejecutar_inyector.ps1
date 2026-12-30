# Ejecuta el inyector en vivo de mareas y alertas de MiaVenice con rutas absolutas
$ErrorActionPreference = "Stop"
$PythonExe = "C:\Python314\python.exe"
$InyectorScript = "C:\MiaVenice\scripts\inyector_supabase.py"

& $PythonExe $InyectorScript @args
exit $LASTEXITCODE
