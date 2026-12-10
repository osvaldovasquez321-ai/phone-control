# phone-control

Panel web y CLI para **controlar tu propio celular Android** desde Termux. Tiene
dos backends intercambiables:

- **App de accesibilidad (recomendado, sin ADB ni root):** una APK propia que
  corre dentro del teléfono y expone la pantalla, toques, gestos, texto y teclas
  en `127.0.0.1`.
- **ADB por depuración inalámbrica:** el modo clásico, útil si ya lo tenés
  emparejado o si preferís no instalar la APK.

Sin dependencias de Python: solo la biblioteca estándar (y `android-tools` si
usás el backend ADB).

Incluye tres formas de acceso: panel local, **enlace HTTPS temporal** con
Cloudflare Tunnel o ngrok, y **bot de Telegram** (comandos, botones y fotos).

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
- **Entrar por SSH** al teléfono (red local o Tailscale) para usar la terminal,
  `scp` y `sftp`, solo con clave pública.
- **Terminal web opcional** en el panel: un shell dentro de Termux desde el
  navegador, protegido por el token y apagado por defecto.

## Cómo funciona

Con la app de accesibilidad (sin ADB):

```
Navegador / CLI  →  servidor Python (Termux)  →  app Phone Control (127.0.0.1)  →  Android
```

Con ADB (alternativa):

```
Navegador / CLI  →  servidor Python (Termux)  →  adb  →  depuración inalámbrica  →  Android
```

En el modo sin ADB, la app usa el **servicio de accesibilidad** de Android para
leer la pantalla y hacer gestos. La API de la app escucha solo en `127.0.0.1` y
exige un token propio. En el modo ADB, el teléfono se conecta a sí mismo por
loopback usando depuración inalámbrica. Ninguno de los dos requiere root.

## Requisitos

- Android 11 o superior (probado con Android 16 / Motorola Edge 60 Fusion).
- Termux.
- Python 3.10+ (el de Termux sirve).
- Modo accesibilidad: `aapt`, `d8`, `apksigner`, `openjdk-17` para compilar la
  APK, y `termux-api` para vincular el token.
- Modo ADB: `android-tools` (incluye `adb`).
- Estar en la misma red que el navegador que uses, si vas a controlar desde otro equipo.

## Instalación rápida

```bash
pkg install -y git python
bash scripts/setup-termux.sh      # instala android-tools (solo si usás ADB)
```

## 0. Control sin ADB (recomendado)

Esta es la vía que no necesita depuración inalámbrica ni emparejamiento.

### Compilar e instalar la app

```bash
pkg install -y aapt d8 apksigner openjdk-17 termux-api
bash scripts/build-apk.sh         # descarga android.jar y firma la APK
bash scripts/install-apk.sh       # abre el instalador de Android
```

La primera compilación descarga `android.jar` (unos 63 MB) y lo deja en
`~/.cache/phone-control/android-sdk`. La APK queda en `build/phone-control.apk`.
Si Android pide permitir la instalación desde Termux, aceptalo.

### Activar el servicio

1. Abrí la app **Phone Control** en el teléfono.
2. Tocá **1. Activar el servicio de accesibilidad**.
3. En la lista buscá **Phone Control** y activalo. Android muestra un aviso:
   el servicio puede ver la pantalla y hacer gestos. Es esperado.
4. Volvé a la app: debe decir **Servicio: ACTIVO**.

Al abrir la app también aparece una **notificación** con dos atajos: **Activar
accesibilidad** (abre el interruptor) y **Vincular con Termux** (deja el token
listo para el script). La notificación desaparece cuando el servicio se activa.

### Vincular el token

En la app tocá **Enviar token a Termux**, volvé a Termux y ejecutá:

```bash
bash scripts/link-app.sh
```

El script toma el token del archivo que dejó la app en `Download`, lo borra,
lo guarda en `~/.config/phone-control/config.env` con permisos `600`, activa
`backend=accessibility` y prueba la conexión. Atajos:

- Desde la **notificación** de la app podés tocar **Vincular con Termux** (deja
  el token en `Download`) y **Activar accesibilidad** (abre el interruptor).
- Si el archivo no aparece, probá `bash scripts/link-app.sh --paste` y pegá el
  token con el dedo.
- Si preferís hacerlo a mano, copiá el token y agregá estas líneas:

```bash
backend=accessibility
access_port=8766
access_token=el-token-de-32-caracteres
```

### Usar el panel y el bot

```bash
python pc.py serve               # panel local
python pc.py up                  # panel + túnel + bot
```

Con `backend=accessibility` no hace falta `adb connect`, ni `pair`, ni mantener
la depuración inalámbrica encendida.

## 1. Alternativa: habilitar depuración inalámbrica (ADB)

En el teléfono:

1. Ajustes → Información del teléfono → tocar **Número de compilación** 7 veces.
2. Ajustes → Sistema → Opciones de desarrollador → activar **Depuración inalámbrica**.
3. Entrar en **Emparejar dispositivo con código**. Aparecen `IP:PUERTO` y un código de 6 dígitos.

## 2. Emparejar y conectar (solo ADB)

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

## 7. SSH (opcional)

Servidor OpenSSH en el teléfono, **solo con clave pública** (sin contraseñas).

### Autorizar tu PC

En la PC, si todavía no tenés clave:

```bash
ssh-keygen -t ed25519        # Enter a todo
cat ~/.ssh/id_ed25519.pub    # copiá esa línea
```

En Termux:

```bash
bash scripts/ssh-setup.sh --key 'ssh-ed25519 AAAA... tuusuario@pc'
```

### Red local

```bash
ssh -p 8022 u0_a413@192.168.0.101
scp -P 8022 archivo u0_a413@192.168.0.101:~/
```

La IP cambia según la red; el script la imprime al terminar.

### Acceso público

- **ngrok:** el plan gratis exige tarjeta para túneles TCP (`ERR_NGROK_8013`).
  Si agregás una, ejecutá `bash scripts/ssh-tunnel.sh`.
- **Tailscale (recomendado, gratis y sin tarjeta):** instalá Tailscale en el
  teléfono y en el otro dispositivo, iniciá sesión con la misma cuenta y usá la
  IP `100.x` que muestra la app:

```bash
ssh -p 8022 u0_a413@100.x.y.z
```

No abre puertos a internet: solo entran tus dispositivos de la red Tailscale.

### Seguridad

- `PasswordAuthentication no`: sin clave no se entra.
- El servicio escucha en `0.0.0.0:8022`; en redes públicas usá Tailscale.
- Para apagarlo: `kill "$(cat ~/.ssh/phonecontrol_sshd.pid)"`.
- Android puede matar Termux: usá `termux-wake-lock`.

## 8. Terminal web (opcional)

El panel incluye una terminal (xterm.js) que abre un shell real dentro de
Termux, útil si no tenés otra PC: entrás desde el navegador de cualquier
dispositivo.

Viene **apagada**. Para activarla:

```bash
python pc.py serve --terminal          # sesión suelta
python pc.py up --terminal             # panel + túnel + bot
```

o agregá `web_terminal=1` a `~/.config/phone-control/config.env`.

En el panel tocá **Terminal**. Botones: *Nueva sesión*, *Cerrar sesión* y
*Volver*. Quedan como máximo 2 sesiones y se cierran solas tras 30 minutos
inactivas.

Advertencias:

- Quien tenga el token del panel puede ejecutar **cualquier comando** como el
  usuario de Termux. No es lo mismo que el panel de toques: es un shell.
- Si expusiste la terminal por el enlace público (ngrok/Cloudflare), cualquiera
  que consiga ese enlace y el token entra. Para uso remoto preferí Tailscale:
  `http://100.x.y.z:8765/?token=...` sin abrir nada a internet.
- El shell arranca con un entorno limpio: no hereda `panel_token`,
  `telegram_token` ni el authtoken de ngrok.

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
- En modo accesibilidad hay **dos tokens**: el del panel (navegador/Telegram) y
  el de la app (`access_token`), que solo viaja por loopback.
- El token del panel se guarda en `localStorage` del navegador.
- El bot de Telegram debe correr con `--allow` para que solo tu chat lo use.
- No hay endpoint de shell arbitrario: solo las acciones enumeradas.
- Los nombres de paquete se validan antes de abrir una app.
- El enlace público es público: quien tenga URL + token controla el teléfono.
  Tratalo como una contraseña y cerralo con `Ctrl+C`.
- El token de BotFather y el token del panel son credenciales: no van al repo.
- La APK se firma con una clave local (`~/.config/phone-control/*.keystore`),
  fuera del repo. No la publiques.
- Usalo solo en dispositivos propios o con consentimiento explícito.

## Limitaciones

- **Modo accesibilidad:** la app usa el servicio de accesibilidad de Android, así
  que algunas pantallas protegidas (banca, DRM, ajustes de seguridad) no se
  pueden capturar ni controlar.
- **Modo ADB:** el texto es solo ASCII porque `input text` no maneja acentos,
  `ñ` ni emojis. En modo accesibilidad sí se puede escribir Unicode.
- La captura se refresca ~1 vez por segundo; no es streaming de video.
- Con la pantalla apagada el panel muestra negro: usá **Despertar** o **Encender**.
- En modo ADB el puerto de conexión cambia al reiniciar la depuración inalámbrica.
- Algunos fabricantes bloquean ADB por loopback; en ese caso usá la IP de la
  red local en lugar de `127.0.0.1` al hacer `adb connect`.
- La URL de `trycloudflare.com` es temporal y cambia en cada arranque.
- Telegram recomprime las fotos que manda; para calidad exacta usá `/foto`,
  que envía la captura como imagen (o como documento si supera el límite).
- El bot necesita que la sesión de Termux siga viva; Android puede matarla si
  no usás `termux-wake-lock`.
- Android puede desactivar el servicio de accesibilidad tras actualizaciones;
  volvé a activarlo desde la app si el panel deja de responder.

## Solución de problemas

| Síntoma | Qué revisar |
| --- | --- |
| `no hay ningún dispositivo conectado` | Modo ADB: repetir pareo; `adb devices`; reactivar depuración inalámbrica. Modo accesibilidad: revisar que el servicio esté ACTIVO. |
| `unauthorized` | Aceptar el diálogo de depuración en el teléfono. |
| `adb: command not found` | `pkg install android-tools`. |
| `la app de accesibilidad no responde` | Abrir Phone Control, activar el servicio y ejecutar `bash scripts/link-app.sh`. |
| `token inválido` en modo accesibilidad | En la app tocá «Copiar token» y repetí `link-app.sh` (el token cambia si se borran los datos de la app). |
| Panel en negro | Pulsar **Despertar**; verificar que la pantalla esté encendida. En modo accesibilidad, revisar que el servicio siga activo. |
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
├── android/                  # app de accesibilidad (Java + recursos)
│   ├── AndroidManifest.xml
│   ├── java/com/valdoplox/phonecontrol/
│   └── res/
├── phonecontrol/
│   ├── adb.py                # cliente ADB y parseo de estado
│   ├── localapi.py           # cliente de la app de accesibilidad
│   ├── backend.py            # elige adb o accessibility
│   ├── settings.py           # lectura de la config
│   ├── cli.py                # comandos de terminal (serve, tunnel, bot, ...)
│   ├── server.py             # API HTTP y archivos estáticos
│   ├── telegram.py           # bot de Telegram (long polling)
│   └── web/                  # panel (HTML/CSS/JS, sin build)
├── scripts/
│   ├── setup-termux.sh
│   ├── build-apk.sh
│   ├── install-apk.sh
│   ├── link-app.sh
│   ├── pair.sh
│   ├── connect.sh
│   ├── install-cloudflared.sh
│   ├── install-ngrok.sh
│   ├── tunnel.sh
│   ├── ssh-setup.sh
│   ├── ssh-tunnel.sh
│   └── config.example.env
├── tests/
│   ├── test_api.py           # API con un adb falso
│   ├── test_local.py         # backend de accesibilidad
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
