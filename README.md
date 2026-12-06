# Mewtwo Termux Bridge

Agente de sondeo para conectar un dispositivo Termux con la cola privada de trabajos de Supabase. No abre puertos entrantes: el teléfono inicia conexiones HTTPS salientes y reclama únicamente trabajos con `approved = true`.

## Componentes

- `agent.py`: agente Python sin dependencias externas.
- `install.sh`: instalador de una sola ejecución para Termux.
- Proyecto Supabase: `ziirzktpjsecgellbevn`.
- Dispositivo registrado: `motorola-g24-termux`.

## Seguridad

- El teléfono usa la clave **publishable** de Supabase y un token individual del dispositivo.
- La base guarda únicamente el hash SHA-256 del token del dispositivo.
- Nunca se instala una clave `sb_secret` ni `service_role` en Termux.
- El token local se guarda en `~/.config/mewtwo/agent.json` con permisos 600; su directorio usa permisos 700.
- El agente corre como el usuario normal de Termux, sin root.
- Solo reclama trabajos aprobados en la cola privada.
- Las rutas de lectura/escritura se limitan a HOME y bloquean credenciales, llaves, archivos `.env` y la configuración privada del propio agente.
- Las escrituras crean respaldo antes de reemplazar un archivo.
- Los resultados se limitan a 96 KiB y los comandos tienen un tiempo máximo de 300 segundos.

## Acciones admitidas

| Acción | Uso |
|---|---|
| `health` | Estado del dispositivo y del agente |
| `list_dir` | Listar directorio dentro de HOME |
| `read_file` | Leer archivo no sensible dentro de HOME |
| `write_file` | Escribir archivo con respaldo previo |
| `git_status` | Consultar estado de un repositorio |
| `exec` | Ejecutar comando aprobado en el usuario Termux |

La acción `exec` permite ejecutar comandos del usuario Termux. Por eso el agente solo consume trabajos que el backend haya marcado como aprobados; no existe un endpoint público para crear trabajos.

## Instalación en Motorola g24

La instalación inicial se ejecuta desde Termux con el comando de instalación que proporciona ChatGPT. El instalador solicita el token individual de activación de forma oculta, valida el heartbeat real contra Supabase, descarga una versión fijada del agente, valida sintaxis y conserva respaldos.

Para inicio automático tras reiniciar Android se necesita la aplicación **Termux:Boot** instalada desde la misma fuente que Termux. Android también debe permitir actividad de Termux sin restricciones de batería.

## Ubicaciones locales

- Configuración privada: `~/.config/mewtwo/agent.json`
- Agente: `~/.local/lib/mewtwo/agent.py`
- Registros: `~/.local/state/mewtwo/`
- Inicio con Termux: bloque administrado en `~/.bashrc`
- Inicio tras reinicio: `~/.termux/boot/00-mewtwo-bridge`

## Desarrollo

El agente está escrito para Python estándar. Validación local:

```bash
python -m py_compile agent.py
```

No publicar tokens, claves privadas, archivos `.env` ni claves secretas de Supabase en este repositorio.
