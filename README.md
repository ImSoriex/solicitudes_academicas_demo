# Prototipo para la gestión de solicitudes académicas

Este repositorio contiene el prototipo evaluado en la tesis y el entorno
sintético necesario para reproducir sus pruebas. Una persona externa puede
levantar la aplicación, ejecutar los tres casos de demostración y correr las
pruebas automatizadas sin conectarse a sistemas institucionales.

El entorno incluye:

- una aplicación web para estudiantes, coordinación y asistencia;
- una API y una base PostgreSQL para las solicitudes;
- un simulador académico aislado, con datos determinísticos;
- un arnés externo que representa el intento de inscripción durante las
  pruebas de usabilidad;
- ocho cuentas estudiantiles reutilizables y 36 solicitudes iniciales para
  comprobar las bandejas y métricas.

> **Alcance y datos.** La demostración no consulta ni modifica Banner u otro
> sistema institucional. Los estudiantes, horarios, NRC, cupos, solicitudes y
> credenciales son ficticios. Los códigos y títulos marcados como
> `PUBLIC_VERIFIED` en el manifiesto provienen de fuentes públicas; el resto de
> la operación es sintético.

## Requisitos

- Git.
- Docker Desktop, Docker Engine o una instalación equivalente con Docker
  Compose v2.
- Node.js 20 LTS o posterior y npm, únicamente para servir la interfaz con el
  arnés de pruebas.
- Puertos locales disponibles: `5173`, `8000` y `5432`. El puerto `5050` solo
  se usa si se inicia pgAdmin.

Los comandos se muestran para PowerShell. En Linux o macOS, `Copy-Item` debe
reemplazarse por `cp`.

## Ejecución rápida

### 1. Preparar la configuración local

Desde la raíz del repositorio:

```powershell
Copy-Item .env.example .env
```

El archivo de ejemplo contiene credenciales exclusivas de la demostración
local. No deben reutilizarse en un servidor público.

### 2. Iniciar la base, el simulador y la API

```powershell
docker compose up --build -d db banner-simulator backend
```

En el primer inicio, Docker construye las imágenes, crea ambas bases de datos,
aplica las migraciones y carga el conjunto sintético. Para comprobar el estado:

```powershell
docker compose ps
```

El inicio se considera completo cuando `db`, `banner-simulator` y `backend`
aparecen como `healthy`. La API queda disponible en
<http://localhost:8000>.

Si un servicio no inicia correctamente, sus mensajes se consultan con:

```powershell
docker compose logs --tail 100 backend banner-simulator db
```

### 3. Iniciar la interfaz en modo de demostración

En otra terminal:

```powershell
cd frontend
npm ci
npm run demo
```

La interfaz queda disponible en <http://localhost:5173>. El modo `demo` agrega
el botón externo de inscripción que se utilizó en las pruebas. El modo normal
(`npm run dev`) no lo incluye.

### 4. Iniciar sesión

Las cuentas disponibles son:

| Rol | Usuario |
|---|---|
| Estudiantes | `estudiante1@example.com` a `estudiante8@example.com` |
| Coordinación | `coordinador1@example.com` |
| Asistencia | `colaborador1@example.com` |

Las contraseñas están en `.env`, en las variables
`DEMO_STUDENT_PASSWORD`, `DEMO_COORDINATOR_PASSWORD` y
`DEMO_ASSISTANT_PASSWORD`. Para evitar compartir la cookie de sesión, cada rol
se abre en un navegador o perfil independiente.

## Reproducir las pruebas con participantes

El estudio usa tres casos determinísticos. Cada participante recorre los tres
con una sola cuenta estudiantil; los casos no se reparten entre cuentas.

Materiales incluidos:

- Guías entregadas a los participantes:
  [Estudiante 1](docs/01_estudiante_1.pdf),
  [Estudiante 2](docs/02_estudiante_2.pdf),
  [Estudiante 3](docs/03_estudiante_3.pdf),
  [Estudiante 4](docs/04_estudiante_4.pdf),
  [Estudiante 5](docs/05_estudiante_5.pdf),
  [Estudiante 6](docs/06_estudiante_6.pdf),
  [Estudiante 7](docs/07_estudiante_7.pdf),
  [Estudiante 8](docs/08_estudiante_8.pdf),
  [Coordinación](docs/09_coordinador.pdf) y
  [Asistencia](docs/10_asistente.pdf).
- [Guía del arnés externo](test-harness/README.md): explica el botón de
  inscripción que aparece en modo `demo` y su separación del prototipo.

Para reproducir una sesión:

1. Se inician los servicios y la interfaz con los pasos anteriores.
2. Se asigna una cuenta entre `estudiante1@example.com` y
   `estudiante8@example.com`.
3. Las cuentas interactivas se reinician para comenzar desde el estado base:

   ```powershell
   $headers = @{ "X-Internal-Demo-Key" = "cambie-esta-clave-interna" }
   Invoke-RestMethod -Method Post `
     -Uri "http://localhost:8000/internal/demo/interactive/reset" `
     -Headers $headers
   ```

   Si `INTERNAL_DEMO_API_KEY` se modificó en `.env`, ese valor se utiliza en el
   encabezado.
4. Se siguen, en orden, los casos `MAC-1001 T1`, `CMP-1002 T1-J1` y
   `CMP-2102 T1` descritos en la guía del perfil asignado.
5. Los resultados requeridos por el estudio se conservan o exportan antes de
   reiniciar la cuenta.
6. La cuenta se reinicia antes de asignarla a otra persona. Su `usuarioId` se
   obtiene mediante `GET /api/auth/me`. Con ese valor se ejecuta el siguiente
   comando:

   ```powershell
   Invoke-RestMethod -Method Post `
     -Uri "http://localhost:8000/internal/demo/accounts/USUARIO_ID/reset" `
     -Headers $headers
   ```

También se puede restaurar toda la demostración —simulador, 36 solicitudes
base y cuentas interactivas— con:

```powershell
Invoke-RestMethod -Method Post `
  -Uri "http://localhost:8000/internal/demo/full/reset" `
  -Headers $headers
```

El reinicio elimina la actividad sintética de la sesión seleccionada. No debe
ejecutarse antes de guardar los resultados que se quieran analizar.

## Ejecutar las pruebas automatizadas

### Simulador académico

```powershell
docker compose --profile test run --build --rm banner-simulator-tests
```

### API y reglas de negocio

```powershell
docker compose --profile test run --build --rm backend-tests
```

Estas dos suites usan PostgreSQL y SQLite temporales. No modifican los
volúmenes de la demostración local.

### Interfaz

```powershell
cd frontend
npm ci
npm test
npm run build:demo
```

El último comando verifica además que la variante utilizada en las pruebas se
puede compilar.

## Modificar el manifiesto de simulación

La fuente del dataset es
[`config/simulation-manifest.yaml`](config/simulation-manifest.yaml). El archivo
SQLite del simulador no debe editarse directamente: se considera un resultado
generado y puede reconstruirse desde este manifiesto.

### Secciones principales

| Sección | Función |
|---|---|
| `manifest_version` | Identifica el contrato y la revisión del dataset. |
| `simulation_id` y `seed` | Identifican la campaña y hacen determinística la generación. |
| `term` | Define el periodo académico ficticio. |
| `population` | Define población total, cuentas interactivas y casos base. |
| `interactive_base_schedules` | Horario inicial de cada cuenta interactiva. |
| `application_seed` | Cantidad y distribución de las 36 solicitudes iniciales. |
| `capacity_distribution` y `schedule` | Capacidades, patrones horarios y aulas sintéticas. |
| `courses` | Cursos, componentes, créditos y prerrequisitos. |
| `linkages` | Relaciones obligatorias entre teoría, ejercicios o laboratorios. |
| `scenarios` | Secciones y transiciones utilizadas por los tres casos del estudio. |

### Procedimiento recomendado

1. Se edita `config/simulation-manifest.yaml` conservando YAML válido.
2. `manifest_version` se incrementa en cada revisión del contrato o del
   dataset. El simulador solo regenera automáticamente su base persistente
   cuando detecta un cambio de versión o de semilla.
3. Si se cambia alguno de estos valores, también se actualiza `.env`:

   | Manifiesto | Variable de entorno relacionada |
   |---|---|
   | `simulation_id` | `SIMULATION_ID` |
   | `seed` | `SYNTHETIC_DATA_SEED` |
   | `population.student_count` | `SYNTHETIC_STUDENT_COUNT` |
   | `application_seed.baseline_request_count` | `SEEDED_REQUEST_COUNT` |

4. Se comprueban las referencias internas:

   - la suma de `application_seed.status_distribution` debe coincidir con
     `baseline_request_count`;
   - los cursos y componentes usados en horarios, ligaduras y escenarios deben
     existir en `courses`;
   - los índices de sección solicitados no pueden superar la cantidad declarada
     para su componente;
   - cada grupo o pareja de `linkages` debe apuntar a componentes compatibles;
   - los tres escenarios deben conservar un desenlace reproducible si se van a
     comparar con los resultados originales.

5. El simulador se reconstruye porque el manifiesto se copia dentro de su
   imagen:

   ```powershell
   docker compose up --build -d banner-simulator backend
   ```

6. Se verifica que ambos servicios estén saludables y se ejecutan las suites
   del simulador y del backend. El backend rechaza el dataset si la versión que
   reporta el simulador no coincide con la versión del manifiesto que tiene
   montado.

Si se modifica el contenido sin cambiar `manifest_version` ni `seed`, la base
SQLite persistente puede conservar datos anteriores. En ese caso se debe
corregir la versión y reconstruir el servicio. Para una regeneración
completamente limpia también se puede ejecutar:

```powershell
docker compose down -v
docker compose up --build -d db banner-simulator backend
```

> **Advertencia:** `docker compose down -v` elimina las bases locales de
> PostgreSQL y del simulador, incluidas todas las sesiones y solicitudes de la
> demostración. Esta operación no se puede deshacer desde Docker.

## Servicios opcionales

### pgAdmin

```powershell
docker compose up -d pgadmin
```

La interfaz de pgAdmin queda disponible en <http://localhost:5050>. El correo y
la contraseña se encuentran en `PGADMIN_DEFAULT_EMAIL` y
`PGADMIN_DEFAULT_PASSWORD`. La conexión `solicitudes-local` ya está registrada;
cuando pgAdmin solicita la contraseña se utiliza el valor de
`POSTGRES_PASSWORD`.

### Interfaz sin el arnés de pruebas

```powershell
cd frontend
npm run dev
```

Para comprobar la imagen de producción completa:

```powershell
docker compose --profile production up --build
```

## Detener o restaurar el entorno

Detener los contenedores sin borrar datos:

```powershell
docker compose down
```

Detenerlos y borrar todos los datos locales:

```powershell
docker compose down -v
```

La segunda opción debe utilizarse únicamente cuando sea necesario reconstruir
el estado inicial desde cero.

La interfaz conserva la identidad visual observada durante la evaluación, pero
sus estilos están definidos localmente mediante variables semánticas propias y
no cargan hojas de estilo, tipografías ni recursos privados de la institución.
