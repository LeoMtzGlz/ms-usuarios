# ST-220: Pruebas del login con Google con verificación simulada (HU-33)

## Qué se prueba
`test_login_google.py` (ST-219) prueba el contrato del endpoint y la verificación real de la firma.
`usuarios/tests/test_login_google_escenarios.py` (26 pruebas) simula la respuesta de Google
(`mock.patch` de `verify_oauth2_token`, sin internet) y recorre cada escenario por la API.

## Cuenta nueva
| Escenario | Resultado esperado |
|---|---|
| Entrar por primera vez | `cuenta_nueva = true`, rol cliente, y el token sirve en endpoints protegidos |
| Marca de contraseña temporal | `debe_cambiar_password = false` |
| Correo con mayúsculas y espacios | Se guarda en minúsculas y sin espacios |
| Sin teléfono | Canal preferido: correo |
| Nombre de más de 150 caracteres | Se recorta sin romper el alta |
| Acceso y bitácora | Un `RegistroAcceso` exitoso y el evento `cuenta_creada_con_google` |
| Primer inicio de sesión | No manda alerta de dispositivo nuevo |
| Entrar dos veces | No duplica la cuenta (`cuenta_nueva` pasa a falso) |
| Iniciar sesión con contraseña | No funciona: la cuenta no tiene contraseña usable |
| Cuenta anonimizada | El mismo correo crea una cuenta nueva |

## Cuenta existente
| Escenario | Resultado esperado |
|---|---|
| Correo con otras mayúsculas | Se vincula, sin cuenta duplicada |
| Cliente, operativo y administrador | Conservan su rol |
| Nombre y teléfono | No se modifican |
| Contraseña propia | Sigue funcionando |
| Contraseña temporal (HU-12) | Google no la salta: el token lleva la marca y los demás endpoints dan 403 |
| Dispositivo nuevo / conocido (HU-28) | Avisa solo si es nuevo |
| Con 2FA activo | Pide el segundo paso, sin JWT ni acceso exitoso registrado |
| Cuenta inactiva | 403 `cuenta_inactiva`, sin tokens |
| Cerrar sesión en todos los dispositivos | Se puede volver a entrar y el refresh anterior ya no sirve |

## Respuestas del simulador de Google
| Escenario | Resultado esperado |
|---|---|
| Correo no verificado por Google | 401, sin crear ni tocar cuentas |
| Token rechazado | 401 `token_google_invalido`, sin crear cuenta |
| Con y sin cuenta existente | Misma respuesta de error: no revela si la cuenta existe |
| 11 intentos seguidos | El décimo primero responde 429 (mismo límite que el login) |

## Notas
- No se modificó código de la aplicación.
- Observación: una cuenta creada con Google no tiene contraseña usable, así que `eliminar-cuenta` y
  `cambiar-password` (que piden la contraseña actual) no se pueden usar con ella. Queda fuera de esta tarea.

## Cómo ejecutarlo
`docker compose exec api pytest usuarios/tests/test_login_google_escenarios.py -q`