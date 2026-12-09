# phone-control

Panel web y CLI para **controlar tu propio celular Android** desde Termux, usando
ADB por depuración inalámbrica. Sin dependencias de Python: solo la biblioteca
estándar y `android-tools`.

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

- El servidor escucha en `127.0.0.1` por defecto.
- Fuera de loopback **exige token**; igual no lo publiques en internet ni abras
  el puerto en el router.
- El token se guarda en `localStorage` del navegador.
- No hay endpoint de shell arbitrario: solo las acciones enumeradas.
- Los nombres de paquete se validan antes de pasarlos a ADB.
- Usalo solo en dispositivos propios o con consentimiento explícito.

## Limitaciones

- **Texto solo ASCII**: `input text` de Android no maneja acentos, `ñ` ni emojis.
  Para eso usá el teclado del propio celular.
- La captura se refresca ~1 vez por segundo; no es streaming de video.
- Con la pantalla apagada el panel muestra negro: usá **Despertar** o **Encender**.
- El puerto de conexión cambia al reiniciar la depuración inalámbrica.
- Algunos fabricantes bloquean ADB por loopback; en ese caso usá la IP de la
  red local en lugar de `127.0.0.1` al hacer `adb connect`.

## Solución de problemas

| Síntoma | Qué revisar |
| --- | --- |
| `no hay ningún dispositivo conectado` | Repetir pareo; `adb devices`; reactivar depuración inalámbrica. |
| `unauthorized` | Aceptar el diálogo de depuración en el teléfono. |
| `adb: command not found` | `pkg install android-tools`. |
| Panel en negro | Pulsar **Despertar**; verificar que la pantalla esté encendida. |
| Funciona en el teléfono pero no desde la PC | Usar `--host 0.0.0.0`, misma red Wi-Fi, firewall, y el token. |
| `Connection refused` en `adb connect` | Puerto viejo: volver a mirar la IP:PUERTO actual o usar `scripts/connect.sh`. |

## Estructura

```
phone-control/
├── pc.py                     # atajo: python pc.py ...
├── phonecontrol/
│   ├── adb.py                # cliente ADB y parseo de estado
│   ├── cli.py                # comandos de terminal
│   ├── server.py             # API HTTP y archivos estáticos
│   └── web/                  # panel (HTML/CSS/JS, sin build)
├── scripts/
│   ├── setup-termux.sh
│   ├── pair.sh
│   └── connect.sh
├── tests/test_api.py         # tests con un adb falso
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
