# AiTod4S3 independiente

## Qué incluye

El proyecto ahora tiene un módulo Android independiente, `:ai-app`, con `applicationId` `com.tod4s3.ai`. La app ofrece inicio de sesión propio, conversación local por usuario, dictado en español por micrófono y respuestas habladas mediante el TTS del dispositivo. No incluye ToDus, descargas ni pantallas de Tod4S3 Sync, no usa el emparejamiento de ToDus y no requiere Premium.

La conversación usa `/api/ai/chat`, separado de `/api/app/ai/chat`. Por tanto, el requisito Premium de Tod4S3 Sync permanece intacto y no se aplica a la APK nueva. La página principal del sitio ofrece ahora un chat web oscuro e independiente, con inicio de sesión y solicitudes de cuenta aprobadas por el administrador.

## Crear y administrar cuentas

Un administrador del bot, desde el chat privado, utiliza:

```text
/crear_ia usuario contraseña
```

El nombre de usuario debe tener 3–32 caracteres (letras ASCII, números, punto, guion o guion bajo); la contraseña admite desde 6 caracteres y no tiene un máximo propio de la aplicación. El bot intenta borrar el mensaje de comando antes de crear la cuenta y no la crea si no puede borrarlo. No envía ni repite la contraseña en su respuesta. Ejecutar `/crear_ia` otra vez con el mismo usuario reemplaza la contraseña y revoca sus sesiones.

La página web permite **Crear cuenta** y la activa inmediatamente, sin aprobación del administrador. Al terminar el registro, el usuario inicia sesión automáticamente y puede usar el chat. La APK conserva su flujo actual: las nuevas solicitudes guardan solo un verificador PBKDF2 y quedan pendientes hasta que un administrador las apruebe en `Panel de administración → AiTod4S3 → Solicitudes pendientes`. El dispositivo Android que envía la solicitud queda vinculado al aprobarla; también se puede rechazar desde ese panel.

Para desactivar una cuenta y revocar sus sesiones:

```text
/desactivar_ia usuario
```

Ambos comandos son privados y requieren permisos de administrador del bot. Entrega las credenciales al usuario final por un canal privado; no las publiques en grupos.

Cada cuenta puede vincular un Android y un navegador por separado. El backend guarda hashes distintos (`device_hash` para Android y `web_device_hash` para web); cada chat valida el canal, el token y el identificador correspondiente. Un segundo Android o un segundo navegador devuelve `device_in_use`. El historial del chat web se almacena en el navegador del usuario. Si se pierde un dispositivo, un administrador libera los vínculos en privado:

```text
/liberar_ia usuario [android|web]
```

Si se omite el canal, se libera Android; con `web`, solo se libera el navegador. En ambos casos se revocan las sesiones del canal indicado y el siguiente dispositivo de ese canal que inicie sesión queda vinculado. La sesión y el vínculo del otro canal se conservan. El usuario puede cerrar y volver a abrir sesión desde el mismo dispositivo sin perder su vínculo.

## Almacenamiento y seguridad

Las cuentas se guardan en `AI_ACCOUNTS_FILE`, cuyo valor predeterminado en el bot es `ai_app_accounts.json` dentro de `DATA_DIR` (en Railway debe ser un volumen persistente). Las contraseñas se verifican con PBKDF2-HMAC-SHA256 y sal aleatoria; la contraseña no se almacena en claro. El archivo se escribe atómicamente con permisos restrictivos y se incluye en el respaldo cifrado de Telegram junto con las solicitudes pendientes. Los tokens aleatorios de sesión duran 30 días y se guarda solo su hash; reemplazar o desactivar una cuenta revoca sus sesiones. Android y web usan vínculos de dispositivo independientes; el historial web se conserva localmente en el navegador.

El chat limita cada cuenta a 8 solicitudes/minuto y 80/día por defecto (`AI_APP_DAILY_LIMIT` puede ajustarse). La interfaz web usa el chat web de NoTrack directamente, sin exponer una clave API al navegador. La APK permanece separada: usa la API configurada y, si falta o falla, el backend intenta NoTrack como respaldo.

## Compilación

Desde `sync-app/`:

```bash
./gradlew :ai-app:assembleDebug
```

La APK de depuración se genera en `ai-app/build/outputs/apk/debug/ai-app-debug.apk`. Para distribuirla se debe compilar el tipo release y firmar con el almacén de firma autorizado. La compilación/publicación no se considera verificada hasta tener Android SDK instalado, ejecutar pruebas en dispositivo y confirmar firma/certificado.

## Rutas

- `POST /api/ai/login`
- `POST /api/ai/register`
- `POST /api/ai/logout`
- `POST /api/ai/chat`
- Archivo de actividad: `sync-app/ai-app/src/main/java/com/tod4s3/ai/AiActivity.java`
