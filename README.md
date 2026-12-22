# CHAMBA · Backend

Backend de CHAMBA: un monolito modular en Django, con capa de servicios y dominio puro.
Sigue el documento "CHAMBA — Documentación técnica: UML, modelo de datos y arquitectura".

**Estado: etapas 0 a 3 de 7, y la primera mitad de la 4.** Hay esqueleto del proyecto,
motor de precios, ingreso por código con sesión y perfil, catálogo de oficios, parámetros
versionados, el alta completa de un técnico y el recorrido de un servicio B2C por la API:
pedir, ofertar, elegir, trabajar y confirmar. Son 18 de las 36 tablas.

## Arranque

Solo necesitas Docker Desktop. Desde esta carpeta:

```bash
docker compose up -d --build                             # base de datos, Redis, web, worker y beat
docker compose exec web python manage.py migrate         # crea o actualiza las tablas
docker compose exec web python manage.py createsuperuser # solo la primera vez: tu cuenta de Operaciones
```

Usa `--build` cada vez que cambie `pyproject.toml` (una dependencia nueva). Si no, basta
`docker compose up -d`.

| Dirección | Qué hay |
|---|---|
| http://localhost:8000/api/docs/ | La API documentada (Swagger), con botón para probar cada endpoint |
| http://localhost:8000/admin/ | Django Admin: la consola inicial de Operaciones |
| http://localhost:8000/api/v1/salud | Dice si el servicio y la base de datos responden |

Si el puerto 5432 u 8000 ya está en uso, copia `.env.example` como `.env` y cambia
`PUERTO_DB` o `PUERTO_WEB`.

Para ver el registro: `docker compose logs -f web` (o `worker`). Para apagar: `docker compose down`.

## Probar el ingreso por código

En desarrollo no se envía ningún WhatsApp: el código se escribe en el registro del worker.

1. En http://localhost:8000/api/docs/ abre `POST /api/v1/auth/otp/solicitar`, pulsa
   "Try it out" y envía tu celular: `{"celular": "987654321"}`.
2. Lee el código que "llegó":
   ```bash
   docker compose logs worker --tail 20
   ```
   Busca la línea `CÓDIGO DE INGRESO para +51987654321: 482913`.
3. En `POST /api/v1/auth/otp/verificar` envía el celular y ese código. La respuesta trae
   `acceso` (token corto), `refresco` (token largo) y tu `usuario`.
4. Pulsa "Authorize" arriba a la derecha, pega el valor de `acceso` en `jwtAuth` y ya
   puedes probar `GET /api/v1/yo` y el resto.

## Probar el alta de un técnico

Con la sesión de un celular nuevo (una cuenta de cliente), en Swagger:

1. `POST /tecnicos/registro` con tus datos y de uno a tres oficios:
   ```json
   {"nombre": "Jorge Quispe", "dni": "45871234", "distrito": "Lince",
    "oficios": ["gasfiteria", "electricidad"], "acepta_terminos": true}
   ```
   La cuenta pasa a ser de técnico y queda en estado `revision`. La respuesta trae
   `faltan`: la lista de lo que le falta para ser aprobado.
2. `POST /tecnicos/yo/documentos` tres veces, con `tipo` = `dni`, `selfie` y `antecedentes`,
   eligiendo un archivo cada vez (JPG o PNG; el DNI y los antecedentes también en PDF).
3. `GET /tecnicos/examen` muestra las tres preguntas. `POST /tecnicos/examen` las responde
   con la posición de cada opción elegida, contando desde 0: `{"respuestas": [1, 2, 0]}`.
4. `POST /tecnicos/yo/portafolio` tres veces, con una foto cada vez.
5. `POST /consentimientos` con `{"tipo": "mandato_sunat"}`.
6. `GET /tecnicos/yo` ya responde `"faltan": []`. Ahora le toca a Operaciones.

Operaciones revisa desde http://localhost:8000/admin/, con la cuenta de `createsuperuser`:

7. En "Documentos de técnicos" abre cada archivo con el enlace "ver", marca los tres y
   elige la acción "Aprobar documentos".
8. En "Técnicos" marca al técnico y elige "Aprobar (nivel Base)". Si falta algo, el Admin
   muestra el motivo y no lo aprueba.

De vuelta en Swagger, como técnico:

9. `POST /precios/cotizar` con `{"neto": 10000}` responde lo que pagaría el cliente por un
   trabajo de S/ 100: `total` 12360, es decir S/ 123.60 con la comisión del nivel Base.

Todo lo que Operaciones hace en el Admin también está en la API (`/tecnicos/{id}/aprobar`
y los demás). Para usarla, ingresa por código con el celular de tu cuenta de Operaciones
y pega su token en "Authorize". Esa cuenta debe tener rol `ops`: se ve en Admin, "Usuarios".

## Probar un servicio completo

Hacen falta dos cuentas: un cliente y un técnico **activo** (el del apartado anterior
sirve). El técnico solo ve solicitudes de sus oficios y de su mismo distrito, así que
usa el mismo distrito en los dos. En Swagger cambias de cuenta pegando el otro token en
"Authorize".

Como cliente:

1. `PATCH /yo` con tu nombre, DNI y distrito: `{"nombre": "Chris Rojas", "documento":
   "41223344", "distrito": "Lince"}`. Sin nombre y DNI no se puede pedir.
2. `POST /direcciones` con `{"direccion": "Av. Arequipa 1234", "latitud": -12.085,
   "longitud": -77.036}`. Copia el `id` de la respuesta.
3. `POST /solicitudes` con `categoria` = `gasfiteria`, un `detalle` y ese `direccion_id`.
   Las fotos son opcionales. Queda en estado `publicada`.

Como técnico:

4. `GET /radar` muestra la solicitud, sin dirección ni teléfono.
5. `POST /solicitudes/{id}/ofertas` con `{"neto": 10000, "llegada_min": 30}`. La respuesta
   trae `total_cliente`: lo que verá el cliente por ese neto.

Como cliente:

6. `GET /solicitudes/{id}/ofertas` y luego `POST /ofertas/{id}/elegir`.
7. `GET /solicitudes/{id}` ya trae al técnico, el total y tu `codigo` de llegada.

Como técnico, sobre la misma solicitud:

8. `POST /solicitudes/{id}/salir`.
9. `POST /solicitudes/{id}/llegar` con una posición a menos de 100 m del domicilio:
   `{"latitud": -12.0853, "longitud": -77.0361}`.
10. `POST /solicitudes/{id}/iniciar` con el `codigo` que vio el cliente.
11. `POST /solicitudes/{id}/fotos` con `momento` = `despues` y una imagen.
12. `POST /solicitudes/{id}/terminar`.

Como cliente:

13. `POST /solicitudes/{id}/pago-simulado` deja el servicio `confirmado`. Este endpoint
    existe solo en desarrollo; el pago real con Culqi llega en la etapa 5.

En el Admin, "Solicitudes" muestra cada pedido con sus versiones, sus fotos y su
historial de eventos. Para probar una ampliación, entre los pasos 10 y 12 el técnico
usa `POST /solicitudes/{id}/ampliaciones` y el cliente `POST /ampliaciones/{id}/respuesta`.

## Endpoints

Todos bajo `/api/v1`, sin barra final.

| Endpoint | Para qué | Sesión |
|---|---|---|
| `POST /auth/otp/solicitar` | Pide un código de 6 dígitos por WhatsApp | No |
| `POST /auth/otp/verificar` | Cambia el código por una sesión; crea la cuenta si el celular es nuevo | No |
| `POST /auth/sesion/renovar` | Cambia el token de refresco por un par nuevo | No |
| `GET` `PATCH /yo` | Ver y completar el perfil: nombre, documento, correo, distrito | Sí |
| `GET` `POST /direcciones` · `GET` `PATCH` `DELETE /direcciones/{id}` | Direcciones guardadas, con latitud y longitud | Sí |
| `POST /dispositivos` · `DELETE /dispositivos/{id}` | Token de push de la instalación | Sí |
| `GET` `POST /consentimientos` · `DELETE /consentimientos/{tipo}` | Otorgar y revocar consentimientos | Sí |
| `GET /categorias` | Los oficios que se pueden pedir, con su asistente | No |
| `GET /tecnicos/{id}/perfil` | Perfil público de un técnico activo: nivel, oficios y fotos visibles | Sí |
| `POST /solicitudes/{id}/cancelar` | Cancelar un servicio que no ha terminado: su cliente, su técnico u Operaciones | Sí |
| `GET /solicitudes/fotos/{id}/archivo` | Descargar una foto de una solicitud; cada quien ve las que le tocan | Sí |
| `GET /salud` | Estado del servicio | No |

Solo para clientes:

| Endpoint | Para qué |
|---|---|
| `GET` `POST /solicitudes` | Mis solicitudes y pedir un servicio, con fotos opcionales |
| `GET` `PATCH /solicitudes/{id}` | Ver una solicitud; actualizarla crea una versión nueva |
| `GET /solicitudes/{id}/ofertas` | Las ofertas que recibió, de la más barata a la más cara |
| `POST /ofertas/{id}/elegir` | Elegir una oferta: la solicitud queda asignada y nace el código de llegada |
| `POST /ampliaciones/{id}/respuesta` | Aprobar o rechazar una ampliación de presupuesto |
| `POST /solicitudes/{id}/pago-simulado` | Solo en desarrollo: confirmar el servicio sin cobrar |

Solo para técnicos:

| Endpoint | Para qué |
|---|---|
| `POST /tecnicos/registro` | Una cuenta de cliente se convierte en técnico y queda en revisión |
| `GET` `PATCH /tecnicos/yo` | Ver mi estado y lo que me falta; cambiar RUC 10, cuenta bancaria u oficios |
| `POST /tecnicos/yo/documentos` | Subir DNI, selfie o antecedentes |
| `GET` `POST /tecnicos/examen` | Ver las preguntas y rendir el examen |
| `GET` `POST /tecnicos/yo/portafolio` · `PATCH` `DELETE /tecnicos/yo/portafolio/{id}` | Fotos del portafolio: agregar, ocultar y quitar |
| `POST /tecnicos/yo/conexion` | Conectarse o desconectarse |
| `POST /precios/cotizar` | Cuánto pagará el cliente por un neto. También la usa Operaciones |
| `GET /tecnicos/documentos/{id}/archivo` | Descargar un documento privado: el técnico dueño u Operaciones |
| `GET /radar` · `GET /radar/{id}` | Solicitudes que puedo cotizar: de mis oficios y mi distrito, sin dirección ni teléfono |
| `POST /solicitudes/{id}/ofertas` | Enviar mi oferta; si ya tenía una, la reemplaza |
| `GET /ofertas` · `POST /ofertas/{id}/confirmar` | Mis ofertas en subasta; confirmar la mía tras un cambio del cliente |
| `GET /trabajos` · `GET /trabajos/{id}` | Los servicios que me asignaron, con dirección y teléfono |
| `POST /solicitudes/{id}/salir` · `/llegar` · `/iniciar` · `/terminar` | Los pasos del servicio: en camino, llegué (GPS), código de llegada y cierre |
| `POST /solicitudes/{id}/fotos` | Subir la foto del antes o la del después |
| `POST /solicitudes/{id}/ampliaciones` | Pedir una ampliación de presupuesto mientras trabajo |

Solo para Operaciones:

| Endpoint | Para qué |
|---|---|
| `GET /tecnicos` · `GET /tecnicos/{id}` | Lista de técnicos (`?estado=revision` para los que esperan) y detalle |
| `POST /tecnicos/documentos/{id}/revision` | Aprobar o rechazar un documento y anotar cuándo vence |
| `POST /tecnicos/{id}/aprobar` · `/rechazar` · `/suspender` · `/reactivar` | Cambiar el estado del técnico |
| `POST /tecnicos/{id}/nivel` | Pasarlo a Base, Pro o Elite |
| `POST /tecnicos/{id}/strikes` | Aplicar un strike por fuga; el tercero suspende la cuenta |
| `GET` `POST /precios/parametros` | Ver los parámetros vigentes y crear una versión nueva |

Reglas del código, tal como están en el documento: 6 dígitos, vence en 5 minutos, 5 intentos,
un solo uso, y como máximo un envío por minuto y 5 por hora a cada número.

La sesión: el token de acceso dura 15 minutos y el de refresco 30 días. Cada renovación
entrega un refresco nuevo, así que la sesión dura mientras la app se use.

## Pruebas y controles

```bash
docker compose run --rm web pytest          # todas las pruebas
docker compose run --rm web lint-imports    # capas dentro de cada app
docker compose run --rm web ruff check .    # estilo
```

La regla entre apps (una app solo usa de otra sus `services` y `selectors`) la vigila una
prueba más: `tests/test_arquitectura.py`.

Las pruebas del dominio no necesitan Docker ni base de datos. Con [uv](https://docs.astral.sh/uv/)
instalado en tu máquina:

```bash
uv sync
uv run pytest -p no:django tests/simulador tests/test_arquitectura.py apps/precios/tests/test_dominio.py apps/precios/tests/test_claves.py apps/solicitudes/tests/test_dominio.py apps/ofertas/tests/test_dominio.py apps/tecnicos/tests/test_dominio.py apps/cuentas/tests/test_dominio.py apps/comun/tests/test_dinero.py apps/comun/tests/test_archivos.py apps/comun/tests/test_contacto.py
```

`uv sync` también crea la carpeta `.venv`, que puedes elegir como intérprete en tu editor
para tener autocompletado.

## Cómo está organizado

```
config/                  ajustes y montaje; ninguna regla de negocio
  settings/              base, local, pruebas, staging, produccion
  urls.py                una línea por app, bajo /api/v1/
  asgi.py                HTTP y WebSocket (Channels)
  celery.py              worker y beat
apps/                    una app por módulo del negocio
  comun/                 lo compartido: dinero, errores, roles, niveles, permisos, archivos,
                         filtro de contacto, auditoría y modelo base
  cuentas/               usuarios, ingreso por código, sesión, direcciones, consentimientos
  notificaciones/        canales de envío: WhatsApp, consola (desarrollo) y memoria (pruebas)
  precios/               motor de precios, reglas fiscales y parámetros versionados
  solicitudes/           el pedido y su ciclo de vida: versiones, fotos, eventos y catálogo
  ofertas/               la subasta (ofertar, confirmar, elegir) y las ampliaciones
  tecnicos/              alta, documentos, examen, portafolio, niveles y strikes
tests/simulador/         valores de core.js como resultado esperado
tests/ayudas.py          datos y archivos de ejemplo que usan las pruebas
conftest.py              ayudas que comparten las pruebas de todas las apps
contratos/openapi.yaml   contrato de la API; de aquí sale el cliente Dart
media/                   archivos subidos en desarrollo; no se sube al repositorio
```

### Las capas de cada app

Todas las apps tienen la misma forma. `apps/cuentas` es el ejemplo completo.

```
apps/cuentas/
  dominio/           reglas de negocio en Python puro: sin Django y sin base de datos
  models.py          tablas, índices y restricciones; sin lógica
  services.py        casos de uso que escriben, cada uno en una transacción
  selectors.py       consultas de lectura, filtradas por el dueño de los datos
  api/               serializers, views y urls: delgados
  tasks.py           tareas de Celery
  admin.py
  tests/
```

Una petición baja siempre en el mismo sentido:

```
api  ->  services  ->  selectors  ->  models  ->  dominio
```

- La vista valida la entrada, llama a un servicio y responde. No sabe de reglas.
- El servicio abre la transacción y coordina. No sabe de HTTP.
- El selector solo lee. Un servicio puede usarlo; un selector nunca llama a un servicio.
- El dominio decide. No sabe de base de datos.

Para seguir un caso completo, lee en este orden el ingreso por código:
`api/views.py` (VerificarOtpView) → `services.py` (verificar_otp) → `dominio/otp.py`.
Otro, con archivos y con Operaciones: en `apps/tecnicos`, `api/views.py` (AprobarView) →
`services.py` (aprobar) → `dominio/estados.py` y `dominio/requisitos.py`.

`lint-imports` hace cumplir estas reglas: falla si `dominio/` importa Django o si una
capa importa a la de arriba. Están escritas al final de `pyproject.toml`.

Una app solo usa de otra sus `services` y `selectors`: `cuentas` no envía el WhatsApp,
se lo pide a `notificaciones.services`; `tecnicos` no cambia el rol del usuario, se lo
pide a `cuentas.services`.

### El ciclo de vida de una solicitud

Una solicitud pasa por estos estados, y ningún código cambia el estado a mano:

```
publicada -> con_ofertas -> asignada -> en_camino -> llego -> en_trabajo -> terminado -> confirmado
```

Cada acción (`salir`, `llegar`, `terminar`...) entra por `apps/solicitudes/services.py`,
que bloquea la fila, le pregunta a la máquina de estados (`dominio/estados.py`) si esa
acción existe en ese estado y para ese rol, valida las guardas (`dominio/reglas.py`) y
deja un evento en `solicitud_eventos`. Actualizar la solicitud no cambia el estado: crea
una versión en `solicitud_versiones` y deja las ofertas previas en `desactualizada`.

`solicitudes` y `ofertas` se necesitan una a la otra, así que se llaman por sus
servicios: al elegir una oferta, `ofertas` le pide a `solicitudes` que asigne el
servicio; al actualizar un pedido, `solicitudes` le pide a `ofertas` que marque las
ofertas. Ninguna escribe en las tablas de la otra.

### Quién ve qué

Antes del match nadie ve los datos de contacto del otro:

- El técnico ve en su radar el detalle, el distrito y las fotos del problema. No ve la
  dirección ni el teléfono.
- El cliente ve de cada oferta el nombre del técnico, su nivel y el total. No ve su teléfono.
- Todo texto libre que viaja entre ambos (detalle, aclaración, mensaje de la oferta)
  pasa por un filtro que rechaza teléfonos, WhatsApp, correos y enlaces
  (`apps/comun/contacto.py`).

Al elegir una oferta se liberan la dirección y los teléfonos, y nace el código de llegada
de 4 dígitos. Ese código solo lo ve el cliente: no está en ninguna respuesta al técnico ni
en el Admin. Las fotos de una solicitud son privadas y se descargan por un endpoint que
comprueba quién las pide.

### Dinero

Los montos son enteros en céntimos (`10593` es S/ 105.93) y las tasas son `Decimal`.
Nunca `float`. Todo redondeo pasa por `apps/comun/dinero.py`, mitad hacia arriba.

### Errores

El dominio lanza errores de negocio con un `codigo` estable (`codigo_invalido`,
`transicion_invalida`...). `apps/comun/api/errores.py` los traduce a HTTP. Toda respuesta
de error tiene la misma forma:

```json
{"codigo": "demasiados_envios", "mensaje": "Espera 58 segundos...", "detalles": {"reintentar_en": 58}}
```

Con un 401 en cualquier endpoint, la app renueva la sesión; si la renovación también da
401, vuelve a la pantalla de ingreso.

### Parámetros del motor de precios

El IGV, las comisiones por nivel y los topes fiscales viven en la tabla `parametros`, una
fila por parámetro y versión. Las filas no se editan: cada cambio crea una versión nueva
solo con lo que cambió, y las anteriores se pueden volver a leer tal como eran. Cada
cotización dice con qué versión se calculó (`parametros_version`); las ofertas de la
etapa 4 guardarán ese número, así que lo ya cotizado no se altera. Qué parámetros existen
y cómo se valida cada uno está en `apps/precios/dominio/claves.py`. La versión 1 la carga
la migración con los valores del simulador.

### Archivos subidos

Hay dos almacenes (`apps/comun/almacenes.py`):

- **Público**: las fotos del portafolio. Cada una tiene una dirección bajo `/media/`.
- **Privado**: DNI, selfie y antecedentes del técnico, y las fotos de las solicitudes.
  No tienen dirección. Solo se descargan por `GET /tecnicos/documentos/{id}/archivo` y
  `GET /solicitudes/fotos/{id}/archivo`, que comprueban quién pide el archivo.

En desarrollo son las carpetas `media/publico` y `media/privado`. De cada archivo se
revisan la extensión, el tamaño (8 MB como máximo) y los primeros bytes del contenido
(`apps/comun/archivos.py`). El nombre con que se guarda nunca viene del usuario.

### Rastro de Operaciones

Cada acción de Operaciones (aprobar, suspender, aplicar un strike, cambiar un parámetro)
escribe una línea en el registro del proceso. Se ven con `docker compose logs web`: son
las que dicen `chamba.auditoria`. La tabla de auditoría llega en la etapa 7.

## Enviar WhatsApp de verdad

Hace falta una cuenta de WhatsApp Business en Meta, un número dedicado y la plantilla de
autenticación `codigo_ingreso` aprobada. Con eso, en el entorno:

```
CANAL_DE_CODIGOS=whatsapp
WHATSAPP_TOKEN=...
WHATSAPP_ID_DEL_NUMERO=...
```

El cliente está en `apps/notificaciones/canales/whatsapp.py`. Sus pruebas usan un Meta
simulado; todavía no se ha probado contra Meta.

Queda pendiente el respaldo por SMS y el webhook de entrega de Meta (ver "Pendientes").

## El simulador como resultado esperado

`tests/simulador/valores_core_js.json` se genera ejecutando el `core.js` real del
simulador. Las pruebas comparan contra él más de 3 000 cotizaciones. Si cambias una
regla de precios en el simulador, baja su `core.js`, regenera el archivo y corre las pruebas:

```bash
node tests/simulador/generar_valores.mjs ruta/a/core.js > tests/simulador/valores_core_js.json
```

El backend se aparta del simulador en tres puntos, a propósito:

| Punto | Simulador | Backend |
|---|---|---|
| Empates de medio céntimo | Los resuelve el error de los decimales binarios | Siempre hacia arriba |
| Total | Redondea solo al mostrar; puede no cuadrar con sus partes por un céntimo | Es la suma de sus componentes ya redondeados |
| Boletas partidas | Con S/ 2 099.99 una boleta sale de S/ 700.01 | Ninguna boleta pasa de S/ 700 |

Ninguna diferencia supera un céntimo.

## Contrato de la API

Después de agregar o cambiar un endpoint, regenera el contrato:

```bash
docker compose run --rm web python manage.py spectacular --file contratos/openapi.yaml --validate
```

## Plan de etapas

| Etapa | Qué se construye | Tablas | Estado |
|---|---|---|---|
| 0 | Esqueleto: Django, Docker, pruebas, reglas de arquitectura | `usuarios` | Hecha |
| 1 | Dominio puro: precios, reglas fiscales y máquina de estados | | Hecha |
| 2 | Cuentas: ingreso por código, sesión, perfil y roles | `direcciones`, `consentimientos`, `dispositivos`, `codigos_otp` | Hecha |
| 3 | Catálogo y técnicos | `parametros`, `categorias`, `tecnicos`, `tecnico_oficios`, `tecnico_documentos`, `portafolio_fotos`, `strikes` | Hecha |
| 4a | Flujo B2C por la API: pedir, ofertar, elegir, trabajar y confirmar | `solicitudes`, `solicitud_versiones`, `solicitud_fotos`, `solicitud_eventos`, `ofertas`, `ampliaciones` | Hecha |
| 4b | Preguntas, chat, reseñas, avisos, sockets y relojes | `preguntas`, `mensajes`, `resenas`, `notificaciones` | |
| 5 | Pago y boletas con Culqi | `pagos`, `metodos_pago`, `billetera_movimientos`, `comprobantes`, `asientos` | |
| 6 | B2B y liquidación | `empresas`, `empresa_miembros`, `edificios`, `facturas_b2b`, `liquidaciones`, `liquidacion_items`, `cuotas_nrus` | |
| 7 | Endurecer: disputas, auditoría, Admin de Operaciones | `disputas`, `campanas` | |

`usuarios` se adelantó a la etapa 0 porque Django exige definir el modelo de usuario
propio antes de la primera migración.

## Pendientes

- **Respaldo por SMS y webhook de Meta.** El documento pide enviar el mismo código por SMS
  si WhatsApp no confirma la entrega en 45 segundos. Falta elegir el proveedor de SMS y
  resolver dos cosas del modelo: `codigos_otp` no tiene dónde anotar la entrega, y el
  código no se guarda, así que no se puede reenviar "el mismo".
- **Límite por IP al pedir códigos.** Hoy el límite es por número (1 por minuto, 5 por
  hora). Falta frenar a quien pida códigos para muchos números distintos desde un mismo
  origen: cada envío cuesta. Va antes de salir a producción.
- **Cerrar sesión desde el servidor.** Hoy la app cierra sesión borrando sus tokens y
  quitando su dispositivo. Revocar un token de refresco robado queda para la etapa 7.
- **`direcciones.edificio_id`.** Llega en la etapa 6, cuando exista la tabla `edificios`.
- **Usuario secundario SOL.** El simulador lo pide al registrarse. Aquí todavía no se
  recibe: primero hay que elegir la bóveda de secretos donde se guardará. La columna
  `tecnicos.sol_ref` existe y queda vacía. Sin esto no se pueden emitir boletas (etapa 5).
- **Almacenamiento de archivos en producción.** Hoy son carpetas locales. Para staging y
  producción falta configurar un almacenamiento tipo S3, con cifrado para el privado.
- **Constancia de los términos aceptados.** El registro exige `acepta_terminos`, pero el
  modelo no tiene dónde guardar qué versión de los términos aceptó cada técnico ni cuándo.
- **Vencimiento de documentos.** `tecnico_documentos.vence_en` se guarda, pero todavía
  ninguna tarea avisa ni suspende cuando un certificado vence.
- **Portafolio verificado.** `portafolio_fotos.solicitud_id` y el paso de las fotos del
  cierre al portafolio llegan en la etapa 4b.
- **Relojes del servicio.** Todavía nada expira una solicitud a las 24 h sin ofertas ni
  confirma sola a las 24 h de terminada. Llegan en la etapa 4b, igual que los avisos por
  push y los sockets: hoy la app se entera de un cambio volviendo a consultar.
- **Pago real.** El servicio se confirma con `pago-simulado`, que solo funciona en
  desarrollo. En producción responde `pago_requerido` hasta la etapa 5.
- **Disputas.** La máquina de estados ya tiene `disputar` y la resolución de Operaciones,
  pero no hay endpoint ni tabla `disputas` hasta la etapa 7.
- **Solicitudes a precio fijo.** La columna `solicitudes.precio_fijo` existe, pero estas
  solicitudes nacen de las campañas de los asistentes (tabla `campanas`, etapa 7).
- **Servicios de empresa.** `solicitudes.edificio_id`, el modo `psi` y el rol `admin_b2b`
  llegan en la etapa 6. Por ahora todo servicio es B2C y lo pide un cliente.
- **Código de llegada bloqueado.** Tras 5 intentos fallidos el servicio queda en `llego`
  y solo se puede cancelar. Falta que Operaciones pueda generar un código nuevo.
- **Reintentos sin red.** El documento pide una cabecera de idempotencia en las acciones
  del técnico. Hoy repetir una acción ya hecha responde 409 `transicion_invalida`.

## Diferencias con el documento en la etapa 3

| Punto | Documento | Backend | Por qué |
|---|---|---|---|
| `tecnicos.estado` | revision, activo, suspendido | Suma `rechazado` | El simulador permite rechazar a un postulante |
| `portafolio_fotos` | Sin columna para el archivo | Tiene `archivo_url` | Sin ella no hay foto que mostrar |
| `tecnico_oficios` | Clave compuesta (técnico, categoría) | Id propio y la pareja única | Es lo que Django maneja bien; la regla es la misma |
| Un solo rol por celular | Así está en el documento | Un cliente que se registra como técnico deja de ser cliente | Decisión confirmada |

## Diferencias con el documento en la etapa 4a

| Punto | Documento | Backend | Por qué |
|---|---|---|---|
| `solicitudes.direccion` y `distrito` | Solo tiene `ubicacion` | Guarda también la dirección escrita y el distrito | Sin la dirección el técnico no sabe a dónde ir, y el radar se filtra por distrito |
| `solicitudes.nivel_tecnico` y `ofertas.nivel` | No existen | Guardan el nivel con que se cotizó | Para que el total no cambie si Operaciones cambia el nivel del técnico a mitad del servicio |
| `solicitudes.edificio_id` | Columna de la tabla | Todavía no existe | La tabla `edificios` llega en la etapa 6 |
| Filtro de contacto | Solo en las preguntas previas al match | También en el detalle, la aclaración y el mensaje de la oferta | Son los otros textos que viajan antes del match |
| Zona del técnico | "En el distrito" | El distrito del técnico debe ser el mismo de la solicitud | Es la lectura literal; no hay todavía una ubicación del técnico para medir distancia |

Valores que el documento no fija y aquí son una propuesta: 100 m de radio para marcar la
llegada, neto de una oferta entre S/ 10 y S/ 50 000, llegada de hasta una semana, 5 fotos
por envío y una sola ampliación pendiente a la vez.
