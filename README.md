# phone-control

Panel web y CLI para **controlar tu propio celular Android** desde Termux, usando
ADB por depuración inalámbrica. Sin dependencias de Python: solo la biblioteca
estándar y `android-tools`.

Incluye tres formas de acceso: panel local, **enlace HTTPS temporal** con
Cloudflare Tunnel y **bot de Telegram** (comandos, botones y fotos).

Pensado para un dispositivo que es tuyo (o que administrás con permiso explícito).
No es una herramienta de acceso encubierto.

## Qué podés hacer

- Ver la pantalla del teléfono en el navegador y **tocarla** (tap) o **deslizarla** (swipe).
- Botones de **atrás / inicio / recientes**, volumen, encendido, despertar y dormir.
- Escribir texto en el campo enfocado del celular.
- Listar y **abrir apps** instaladas.
- Ver estado del dispositivo y **batería**.
- Hacer todo lo anterior por CLI, sin abrir el navegador.
- Exponer el panel en tu red local (con token) para manejarlo desde una PC.
- **Compartir un enlace HTTPS temporal** (Cloudflare Tunnel) protegido con token.
- **Controlarlo por Telegram**: comandos, botones y capturas; si le mandás una
  foto, la guarda en `Download` del teléfono.

## Cómo funciona

```
Navegador / CLI  →  servidor Python (Termux)  →  adb  →  depuración inalámbrica  →  Android
```

El teléfono se conecta a **sí mismo** por loopback (`127.0.0.1`) usando el modo
de depuración inalámbrica de Android 11+. ADB no requiere root.

## Requisitos

- Android 11 o superior (probado con Android 16 / Motorola Edge 60 Fusion).
- Termux.
- Python 3.10+ (el de Termux sirve).
- `android-tools` (incluye `adb`).
- Estar en la misma red que el navegador que uses, si vas a controlar desde otro equipo.

## Instalación rápida

```bash
pkg install -y git python
bash scripts/setup-termux.sh      # instala android-tools
```

## 1. Habilitar depuración inalámbrica

En el teléfono:

1. Ajustes → Información del teléfono → tocar **Número de compilación** 7 veces.
2. Ajustes → Sistema → Opciones de desarrollador → activar **Depuración inalámbrica**.
3. Entrar en **Emparejar dispositivo con código**. Aparecen `IP:PUERTO` y un código de 6 dígitos.

## 2. Emparejar y conectar

```bash
bash scripts/pair.sh
# o manualmente:
adb pair 192.168.1.50:37123 123456
adb connect 192.168.1.50:41234
adb devices
```

`adb devices` debe listar el equipo como `device`. Si aparece `unauthorized`,
revisá el diálogo de "¿Permitir depuración inalámbrica?" en el teléfono.

Para reconectar más tarde (el puerto cambia):

```bash
bash scripts/connect.sh
```

## 3. Levantar el panel

```bash
python pc.py serve
# Panel listo: http://127.0.0.1:8765/
```

Abrí esa URL en el navegador del mismo teléfono (o de la PC, ver abajo).

Opciones útiles:

```bash
python pc.py serve --host 0.0.0.0 --port 8765   # accesible en la red local
python pc.py serve --token mi-token             # fija el token
PHONECTL_TOKEN=mi-token python pc.py serve      # token por variable de entorno
```

Si exponés el panel fuera de `127.0.0.1` **sin** token, el programa genera uno
y lo imprime. El panel web tiene un botón **Token** para guardarlo.

## 4. Enlace público con Cloudflare Tunnel

Para abrir el panel desde cualquier lugar sin tocar el router:

```bash
bash scripts/install-cloudflared.sh   # instala cloudflared
python pc.py tunnel
```

Salida típica:

```
Panel local: http://127.0.0.1:8765/
================================================================
Enlace público: https://algo-random.trycloudflare.com/?token=XXXX
Token: XXXX
================================================================
```

- El enlace es **temporal**: cambia cada vez que reiniciás el túnel.
- El token se genera solo y es obligatorio.
- Cualquiera con el enlace **y** el token puede controlar el teléfono: no lo
  publiques en grupos ni redes sociales.
- `Ctrl+C` cierra el túnel y el servidor.

El túnel rápido de Cloudflare no necesita cuenta. Para una URL estable hace
falta un túnel con nombre (cuenta de Cloudflare) o Tailscale.

### Alternativa: ngrok

`ngrok` también corre en Termux y da una URL `https://….ngrok-free.app`.
Necesita una cuenta gratuita y su **authtoken**:

```bash
bash scripts/install-ngrok.sh
ngrok config add-authtoken TU_TOKEN      # una sola vez
python pc.py tunnel --provider ngrok
# o para levantar todo junto:
python pc.py up --provider ngrok
```

El authtoken también se puede guardar como `ngrok_token=` en la config; es una
credencial, no lo subas al repo. El plan gratuito permite **un solo agente a la
vez** y la URL también es temporal.

En Termux no existe `/etc/resolv.conf`; `install-ngrok.sh` instala `proot` y
`pc.py` lo usa para darle a ngrok un DNS propio (1.1.1.1 / 8.8.8.8), sin root.

La primera vez que abras el enlace, el plan gratuito de ngrok puede mostrar una
página de aviso: tocá **Visit Site**. El panel ya manda el encabezado
`ngrok-skip-browser-warning` en sus peticiones para que la API no se vea
afectada.

## 5. Bot de Telegram

1. En Telegram, hablá con **@BotFather** → `/newbot` → copiá el token.
2. Arrancá el bot:

```bash
python pc.py bot --token 123456789:AAEjemplo
```

3. Escribile `/id` al bot para ver tu **chat id**.
4. Reinicialo restringido a ese chat:

```bash
python pc.py bot --token 123456789:AAEjemplo --allow 123456789
```

Comandos:

| Comando | Acción |
| --- | --- |
| `/foto` | captura de pantalla |
| `/estado` | modelo, Android, resolución y batería |
| `/tocar X Y` | tocar un punto |
| `/deslizar X1 Y1 X2 Y2 [ms]` | deslizar |
| `/texto TEXTO` | escribir (ASCII) |
| `/tecla back` | atrás, inicio, recientes, volumen, encendido… |
| `/apps [filtro]` | lista de apps con botones para abrir |
| `/abrir com.paquete` | lanzar una app |
| `/id` | mostrar el chat id |
| `/ayuda` | ayuda y teclado de botones |

También podés **mandarle una foto**: el bot la descarga y la copia a
`/sdcard/Download/`, e intenta indexarla en la galería.

Seguridad del bot:

- Sin `--allow`, **cualquier** chat que encuentre el bot puede controlar el
  teléfono. Usá siempre la lista blanca.
- El token de BotFather es una credencial: no lo subas al repo ni lo pegues en
  capturas. Si se filtra, revocalo con `/revoke` en BotFather.
- El token se puede pasar por variable: `PHONECTL_TELEGRAM_TOKEN`.

Para dejarlo corriendo en Termux:

```bash
termux-wake-lock
nohup python pc.py bot --token ... --allow ... > bot.log 2>&1 &
```

## 6. Todo junto: `pc.py up`

Guardá las credenciales una vez y arrancá túnel + bot con un comando:

```bash
mkdir -p ~/.config/phone-control
cp scripts/config.example.env ~/.config/phone-control/config.env
chmod 600 ~/.config/phone-control/config.env
# editá config.env y completá telegram_token (y panel_token si querés)
python pc.py up
```

`pc.py up` lee `port`, `panel_token`, `tunnel_provider`, `ngrok_token`,
`telegram_token` y `telegram_allow` de
`~/.config/phone-control/config.env`, levanta el túnel y el bot en paralelo,
prefija los logs con `[túnel]` / `[bot]` y cierra todo con `Ctrl+C`.

Variantes:

```bash
python pc.py up --no-tunnel          # solo bot + panel local
python pc.py up --no-bot             # solo túnel + panel
python pc.py up --provider ngrok     # túnel con ngrok en vez de Cloudflare
python pc.py up --allow 123456789    # fuerza el chat autorizado
```

Los valores también se pueden pasar por entorno:
`PHONECTL_TOKEN`, `PHONECTL_TELEGRAM_TOKEN`, `PHONECTL_NGROK_TOKEN`.

## Uso por CLI

```bash
python pc.py status
python pc.py devices
python pc.py shot --out pantalla.png
python pc.py tap 540 1200
python pc.py swipe 540 1800 540 600 --ms 300
python pc.py text "hola mundo"
python pc.py key back          # back|home|recents|power|volume_up|...
python pc.py apps
python pc.py launch com.android.settings
```

También podés instalar el comando global:

```bash
pip install -e .
phonecontrol status
```

## API HTTP

Todas las respuestas son JSON con `{"ok": true, ...}`. Con token configurado,
mandalo en `X-Auth-Token`, `Authorization: Bearer <token>` o `?token=`.

| Método | Ruta | Cuerpo / resultado |
| --- | --- | --- |
| GET | `/api/health` | `{ok, version, auth}` |
| GET | `/api/status` | `{ok, device:{model, android, width, height, battery}}` |
| GET | `/api/screenshot` | PNG de la pantalla |
| GET | `/api/apps` | `{ok, packages:[...]}` |
| POST | `/api/tap` | `{x, y}` |
| POST | `/api/swipe` | `{x1, y1, x2, y2, duration}` |
| POST | `/api/text` | `{text}` (ASCII) |
| POST | `/api/key` | `{key:"back"}` |
| POST | `/api/launch` | `{package:"com.example"}` |

Ejemplo:

```bash
curl -H "X-Auth-Token: mi-token" http://127.0.0.1:8765/api/status
curl -H "X-Auth-Token: mi-token" -H "Content-Type: application/json" \
     -d '{"x":540,"y":1200}' http://127.0.0.1:8765/api/tap
```

## Seguridad

- El servidor escucha en `127.0.0.1` por defecto; el túnel también.
- Fuera de loopback **exige token**; el túnel siempre usa token.
- El token del panel se guarda en `localStorage` del navegador.
- El bot de Telegram debe correr con `--allow` para que solo tu chat lo use.
- No hay endpoint de shell arbitrario: solo las acciones enumeradas.
- Los nombres de paquete se validan antes de pasarlos a ADB.
- El enlace de Cloudflare es público: quien tenga URL + token controla el
  teléfono. Tratalo como una contraseña y cerralo con `Ctrl+C`.
- El token de BotFather y el token del panel son credenciales: no van al repo.
- Usalo solo en dispositivos propios o con consentimiento explícito.

## Limitaciones

- **Texto solo ASCII**: `input text` de Android no maneja acentos, `ñ` ni emojis.
  Para eso usá el teclado del propio celular.
- La captura se refresca ~1 vez por segundo; no es streaming de video.
- Con la pantalla apagada el panel muestra negro: usá **Despertar** o **Encender**.
- El puerto de conexión cambia al reiniciar la depuración inalámbrica.
- Algunos fabricantes bloquean ADB por loopback; en ese caso usá la IP de la
  red local en lugar de `127.0.0.1` al hacer `adb connect`.
- La URL de `trycloudflare.com` es temporal y cambia en cada arranque.
- Telegram recomprime las fotos que manda; para calidad exacta usá `/foto`,
  que envía la captura como imagen (o como documento si supera el límite).
- El bot necesita que la sesión de Termux siga viva; Android puede matarla si
  no usás `termux-wake-lock`.

## Solución de problemas

| Síntoma | Qué revisar |
| --- | --- |
| `no hay ningún dispositivo conectado` | Repetir pareo; `adb devices`; reactivar depuración inalámbrica. |
| `unauthorized` | Aceptar el diálogo de depuración en el teléfono. |
| `adb: command not found` | `pkg install android-tools`. |
| Panel en negro | Pulsar **Despertar**; verificar que la pantalla esté encendida. |
| Funciona en el teléfono pero no desde la PC | Usar `--host 0.0.0.0`, misma red Wi-Fi, firewall, y el token. |
| `Connection refused` en `adb connect` | Puerto viejo: volver a mirar la IP:PUERTO actual o usar `scripts/connect.sh`. |
| `quick tunnel provisioning failed with status 429` | Cloudflare limita los túneles rápidos por IP. Esperá unos minutos, o usá `--provider ngrok`. |
| `ERR_NGROK_4018` o “authtoken” | Falta el authtoken de ngrok. Ejecutá `ngrok config add-authtoken TU_TOKEN` o guardá `ngrok_token=` en la config. |
| `ERR_NGROK_108` | El plan gratuito de ngrok permite un solo agente. Cerrá otras instancias de ngrok. |
| El enlace público no abre al instante | El túnel puede tardar hasta un minuto en que el hostname resuelva por DNS. Algunos routers además no permiten salir y volver por el mismo hostname (hairpin): probá desde otra red. |

## Estructura

```
phone-control/
├── pc.py                     # atajo: python pc.py ...
├── phonecontrol/
│   ├── adb.py                # cliente ADB y parseo de estado
│   ├── cli.py                # comandos de terminal (serve, tunnel, bot, ...)
│   ├── server.py             # API HTTP y archivos estáticos
│   ├── telegram.py           # bot de Telegram (long polling)
│   └── web/                  # panel (HTML/CSS/JS, sin build)
├── scripts/
│   ├── setup-termux.sh
│   ├── pair.sh
│   ├── connect.sh
│   ├── install-cloudflared.sh
│   ├── install-ngrok.sh
│   ├── tunnel.sh
│   └── config.example.env
├── tests/
│   ├── test_api.py           # API con un adb falso
│   └── test_extras.py        # túnel, Telegram y push
├── pyproject.toml
└── README.md
```

## Tests

```bash
python -m unittest discover -s tests -v
```

No necesitan un teléfono: usan un `adb` de mentira.

## Licencia

MIT. Ver [LICENSE](LICENSE).
