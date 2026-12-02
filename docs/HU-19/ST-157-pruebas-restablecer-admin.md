# HU-19 — Dar una contraseña temporal nueva a un usuario operativo

## ST-157 : Pruebas

**Estado:** Terminada. En revisión (PR ```t-19/st-157: Pruebas de HU-19```).

**Responsable:** ORTIZ SIERRA LUDWIG IVÁN (Ludwig-Ivan)

### Descripción:
Pruebas de HU-19: la contraseña anterior deja de funcionar. Las pruebas de st-156 (```usuarios/tests/test_restablecer_password_usuario.py```) revisan el contrato del endpoint (respuesta, hash, ```token_version```, bitácora y permisos). Como indica su documento, las pruebas de punta a punta quedaron para esta subtarea: que la contraseña anterior falle en el **inicio de sesión real**, que la temporal entre y obligue a cambiarla, y que el refresh anterior no renueve.

### Resultado:
```usuarios/tests/test_restablecer_password_punta_a_punta.py``` (6 passed). Usa los endpoints reales de inicio de sesión (```/api/v1/auth/login/```, HU-05), renovación (```/api/v1/auth/token/renovar/```, HU-07) y cambio de contraseña (```/api/v1/auth/cambiar-password/```, HU-11).
- ```test_la_contrasena_anterior_falla_en_el_login_real``` → antes del restablecimiento la contraseña entra; después, el login responde 401 ```credenciales_invalidas```.
- ```test_el_refresh_anterior_ya_no_renueva``` → el refresh emitido antes del restablecimiento responde 401 ```token_invalido``` al renovar.
- ```test_el_refresh_emitido_con_la_temporal_si_renueva``` → la sesión nueva sí renueva, y el access renovado sigue exigiendo el cambio (```debe_cambiar_password = True```).
- ```test_un_segundo_restablecimiento_invalida_la_primera_temporal``` → si el admin restablece dos veces, solo sirve la última contraseña.
- ```test_la_contrasena_temporal_entra_y_el_token_exige_cambiarla``` → con la temporal el login responde 200 y el token lleva ```rol = operativo``` y ```debe_cambiar_password = True```.
- ```test_con_la_temporal_no_puede_usar_la_api_hasta_cambiarla``` → con esa sesión, ```GET /api/v1/auth/accesos/``` (permisos por defecto) responde 403 ```debe_cambiar_password```. Tras ```cambiar-password``` el nuevo token lleva ```debe_cambiar_password = False```, el mismo endpoint responde 200 y la temporal ya no entra.

Se comprobó que las pruebas detectan fallos: al quitar del endpoint ```token_version += 1```, ```debe_cambiar_password = True``` o ```set_password()```, fallan 1, 3 y 5 pruebas respectivamente.

### Matriz de criterios:
| Criterio de HU-19 | Pruebas |
|---|---|
| CA1. Se devuelve una sola vez en la respuesta | ```test_responde_200_con_el_id_y_la_contrasena_temporal```, ```test_la_contrasena_no_vuelve_a_aparecer_en_otras_respuestas```, ```test_no_permite_guardar_la_respuesta_en_cache```, ```test_cada_llamada_genera_una_contrasena_distinta``` (st-156) |
| CA2. La anterior deja de funcionar y se cierran sus sesiones | ```test_la_contrasena_anterior_deja_de_funcionar```, ```test_cierra_sus_sesiones``` (st-156); ```test_la_contrasena_anterior_falla_en_el_login_real```, ```test_el_refresh_anterior_ya_no_renueva```, ```test_el_refresh_emitido_con_la_temporal_si_renueva```, ```test_un_segundo_restablecimiento_invalida_la_primera_temporal``` (st-157) |
| CA3. Debe cambiarla al entrar | ```test_debe_cambiarla_al_entrar``` (st-156); ```test_la_contrasena_temporal_entra_y_el_token_exige_cambiarla```, ```test_con_la_temporal_no_puede_usar_la_api_hasta_cambiarla``` (st-157) |
| CA4. Queda en la bitácora | ```test_registra_quien_la_restablecio_y_a_quien```, ```test_la_contrasena_no_queda_en_la_bitacora_ni_en_el_log```, ```test_si_no_se_pudo_restablecer_no_hay_evento``` (st-156) |

### Limitación conocida (no se prueba aquí):
Como documenta st-156, ```token_version``` solo se compara al **renovar**. Un access token emitido antes del restablecimiento sigue funcionando hasta que vence (15 minutos). Estas pruebas cubren lo que sí garantiza el proyecto: el refresh anterior no renueva y la contraseña anterior ya no entra.

### Hallazgos:
Ninguno: los cuatro criterios se cumplen. No se modificó código de la aplicación ni el archivo de pruebas de st-156.
