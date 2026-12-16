# Botón externo para las pruebas de usabilidad

El arnés no forma parte de las pantallas Vue del prototipo. Vite lo carga solo
cuando se inicia en modo `demo`: después de autenticar una cuenta estudiantil,
aparece un botón circular con icono en la esquina inferior derecha de la misma
aplicación.

El panel representa un sistema institucional externo y muestra únicamente:

- el horario sintético actual de la cuenta autenticada;
- la sección vinculada con la solicitud seleccionada;
- el intento real de inscripción contra el simulador;
- la confirmación de que el caso sigue abierto hasta la declaración manual;
- el rechazo explícito y la acción para notificar que el problema continúa.

No permite buscar, agregar ni retirar materias libremente. Tampoco replica las
validaciones: utiliza los endpoints y las reglas existentes del simulador.
Cuando el intento es exitoso, actualiza el mini horario y pide volver a la
solicitud para pulsar **Logré inscribirme**. El arnés no cierra el caso ni
registra por sí mismo el resultado auditado.

## Uso

1. Se inician `db`, `banner-simulator` y `backend` con Docker Compose.
2. Desde `frontend/` se ejecuta `npm run demo`.
3. La aplicación queda disponible en <http://localhost:5173>.
4. Después de iniciar sesión como estudiante, el botón aparece automáticamente
   en la esquina inferior derecha y abre el panel al pulsarlo.

Desde otro equipo se usa la misma dirección normal del frontend:
`http://IP_DEL_EQUIPO:5173`.

Para trabajar sin la herramienta se conserva `npm run dev`. El build normal
`npm run build` tampoco incluye el cargador. Si se necesita compilar la variante
de demostración se utiliza `npm run build:demo`.

## Separación del prototipo

- No se importa desde `frontend/src` ni entra en el build normal.
- No modifica el router, el estado o los componentes Vue.
- No requiere extensiones, permisos ni configuración del navegador.
- Su cabecera indica permanentemente que no forma parte del prototipo.
- Se retira iniciando Vite con `npm run dev` o desactivando `DEMO_MODE`.
- Los endpoints de horario e intento responden `404` fuera de `DEMO_MODE` o
  para cuentas que no sean estudiantes interactivos propietarios de la
  solicitud.

El panel nunca recibe `INTERNAL_DEMO_API_KEY` ni las credenciales privadas entre
el backend y el simulador. Su script y la API auxiliar dejan de registrarse
cuando la aplicación no está configurada en modo demo con el proveedor
`simulator`.
