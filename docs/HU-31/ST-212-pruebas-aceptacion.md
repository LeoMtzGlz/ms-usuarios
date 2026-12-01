# HU-31 / ST-212 · Pruebas del inicio de sesión con segundo factor

## Objetivo

Comprobar como flujo de aceptación que el segundo paso del inicio de sesión acepta
un código válido y rechaza códigos incorrectos o ya utilizados.

## Casos cubiertos

| Caso | Resultado esperado |
| --- | --- |
| Código correcto de la aplicación | Entrega `access` y `refresh` y guarda el intervalo utilizado |
| Código incorrecto | Responde `400 codigo_invalido` y no entrega tokens |
| Código de la aplicación repetido | La primera petición funciona y la segunda responde `400` |
| Código de respaldo repetido | Se consume al primer uso y la segunda petición responde `400` |

Las pruebas llaman primero al login para obtener el token temporal y después usan
`POST /api/v1/auth/2fa/verificar/`. De esta forma se valida el flujo completo de la
HU-31 y no solamente funciones internas.

## Ejecución

```bash
docker compose run --rm api pytest usuarios/tests/test_hu31_aceptacion.py
```

No se agregaron modelos ni migraciones.
