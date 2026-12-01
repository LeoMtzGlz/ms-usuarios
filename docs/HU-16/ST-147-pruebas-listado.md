# HU-16 — Listar, buscar y filtrar usuarios

## ST-147. Pruebas

**Estado:** En revisión  
**Responsable:** Cervantes Mujica Sergio Octavio (l22420416)  
**Revisa:** Ortiz Sierra Ludwig Iván

### 1. Descripción

Pruebas de HU-16: búsqueda, filtros, paginación y 403 para no administradores. Se revisaron las pruebas que ya existían
para `GET /api/v1/usuarios/` (ST-145 y ST-185, 45 pruebas en `usuarios/tests/test_listar_usuarios.py`) contra los cuatro
criterios de aceptación y se agregaron, en un archivo aparte, los casos que faltaban. No se modificó código de la aplicación
ni el archivo de pruebas existente.

Depende de ST-145 (endpoint). No depende de ST-146 (índices): las pruebas pasan igual con o sin ellos.

### 2. Cambios realizados

| Archivo | Cambio |
|---|---|
| `usuarios/tests/test_pruebas_hu16.py` | Nuevo: 33 pruebas (32 en verde y 1 `xfail` que documenta una limitación, ver sección 5) |

### 3. Pruebas agregadas

```bash
docker compose run --rm api pytest usuarios/tests/test_pruebas_hu16.py -v
```

**Datos del listado (CA1)**

| Prueba | Qué verifica |
|---|---|
| `test_cada_fila_trae_los_datos_de_su_propia_cuenta` (4 casos) | Cada fila coincide campo por campo con su cuenta (antes solo se comparaba una persona) |
| `test_ultimo_acceso_es_exactamente_la_fecha_del_ultimo_login` | `ultimo_acceso` es la fecha exacta de `last_login`, no solo el año |
| `test_un_inicio_de_sesion_real_llena_el_ultimo_acceso` | Un login por el endpoint real llena `ultimo_acceso`; quien no ha entrado sigue en `null` |
| `test_el_listado_es_solo_de_lectura` | `PUT`, `PATCH` y `DELETE` sobre la ruta responden `405` y no cambian nada |

**Búsqueda y filtros (CA2)**

| Prueba | Qué verifica |
|---|---|
| `test_filtra_por_rol_administrador` | Faltaba el filtro por el tercer rol |
| `test_un_usuario_que_coincide_en_varios_campos_aparece_una_sola_vez` | Nombre, apellido y correo con la misma palabra no duplican la fila ni el `count` |
| `test_los_comodines_de_like_se_buscan_como_texto` | `%`, `_` y `\` se buscan literalmente; `%` no devuelve a todos |
| `test_una_busqueda_de_solo_espacios_devuelve_todos` | Una búsqueda vacía en la práctica no filtra |
| `test_la_busqueda_con_el_acento_escrito_encuentra_al_usuario` | `Peña` encuentra a Peña |
| `test_la_busqueda_ignora_los_acentos` | `xfail`: `pena` no encuentra a Peña (sección 5) |
| `test_una_cuenta_editada_se_encuentra_por_su_nombre_nuevo` | Tras `PATCH` (HU-17) se encuentra por el nombre nuevo y ya no por el anterior |
| `test_una_cuenta_desactivada_o_reactivada_cambia_de_filtro` | Tras desactivar o reactivar (HU-18) cambia de resultado en `?estado=` |

**Paginación (CA3)**

| Prueba | Qué verifica |
|---|---|
| `test_con_exactamente_20_usuarios_hay_una_sola_pagina` | Borde: 20 usuarios, sin `next` ni `previous` |
| `test_con_21_usuarios_el_ultimo_queda_en_la_segunda_pagina` | Borde: el usuario 21 pasa a la página 2 |
| `test_la_pagina_siguiente_y_la_anterior_conservan_la_busqueda_y_los_filtros` | Los enlaces `next` y `previous` mantienen `search` y `rol`; no hay repetidos |
| `test_el_total_cuenta_solo_lo_filtrado` | `count` es el total filtrado, no el global |
| `test_una_pagina_que_no_es_un_numero_valido_responde_404` (4 casos) | `abc`, `0`, `-1` y `1.5` responden `404 no_encontrado` |
| `test_una_pagina_vacia_se_toma_como_la_primera` | `?page=` devuelve la primera página |

**Solo administradores (CA4)**

| Prueba | Qué verifica |
|---|---|
| `test_un_token_manipulado_responde_401_token_invalido` (2 casos) | Un token alterado no pasa |
| `test_un_token_de_renovacion_no_sirve_como_token_de_acceso` | El refresh no abre el listado |
| `test_un_administrador_desactivado_ya_no_puede_consultar` | Un administrador desactivado recibe `401` aunque conserve su token |
| `test_el_403_no_trae_datos_del_listado` (2 casos) | El cuerpo del `403` es solo `{codigo, mensaje, campos}`: no filtra datos |
| `test_la_autorizacion_va_antes_que_la_validacion_de_los_filtros` (2 casos) | Un no administrador con filtros inválidos recibe `403`, no `400` |
| `test_el_administrador_si_recibe_el_listado_con_los_mismos_parametros` | Control: los mismos parámetros funcionan con administrador |

### 4. Matriz de criterios

| Criterio de HU-16 | Pruebas |
|---|---|
| CA1. Devuelve nombre, correo, teléfono, rol, estado, bloqueada y último acceso | `test_lista_los_campos_del_criterio_de_aceptacion`, `test_no_expone_datos_sensibles`, `test_incluye_a_todos_los_usuarios`, `test_ordena_por_nombre_apellidos_y_correo`, las 7 de "Cuenta bloqueada" y `test_el_numero_de_consultas_no_crece_con_los_usuarios` (ST-145 y ST-185); las 7 de "Datos del listado" (ST-147) |
| CA2. Busca por nombre, correo o teléfono y filtra por rol y estado | `test_busca_por_nombre_correo_o_telefono` (8 casos), `test_la_busqueda_ignora_mayusculas`, `test_filtra_por_rol`, `test_filtra_por_estado`, `test_combina_rol_y_estado`, `test_combina_busqueda_y_filtros`, `test_un_filtro_vacio_se_ignora`, `test_un_valor_de_filtro_inexistente_responde_400` (ST-145); las 8 de "Búsqueda y filtros" (ST-147) |
| CA3. Pagina de 20 en 20 | `test_pagina_de_20_en_20`, `test_las_paginas_no_repiten_ni_saltan_usuarios`, `test_el_cliente_no_puede_cambiar_el_tamano_de_pagina`, `test_una_pagina_fuera_de_rango_responde_404`, `test_la_busqueda_tambien_se_pagina` (ST-145); las 9 de "Paginación" (ST-147) |
| CA4. Solo administradores | `test_sin_token_responde_401`, `test_un_no_administrador_recibe_403`, `test_un_administrador_con_contrasena_temporal_recibe_403` (ST-145); `test_usuario_no_administrador_no_accede_a_usuarios`, `test_administrador_puede_listar_usuarios` (`test_autorizacion_endpoints.py`, ST-129); las 9 de "Solo administradores" (ST-147) |

### 5. Limitación encontrada: la búsqueda distingue acentos

`?search=` usa `icontains`, que en PostgreSQL distingue acentos: buscar `lopez` no encuentra a **López** ni `gomez` a **Gómez**
(escribirlo con acento sí funciona). Para una lista de nombres en español es un tropiezo frecuente.

No se corrigió aquí porque no es parte de las pruebas: lo habitual es la extensión `unaccent` de PostgreSQL, que pide una
migración, y conviene que el equipo lo decida. `test_la_busqueda_ignora_los_acentos` queda con `xfail(strict=True)`, el mismo
recurso que usa `comun/tests/test_bitacora_flujos.py` (ST-190): cuando se corrija pasará, el XPASS estricto hará fallar la
corrida y bastará quitar el `xfail`.

### 6. Resultado

33 pruebas nuevas: 32 en verde y 1 `xfail` esperado. Con las de ST-145, ST-185 y ST-129, los cuatro criterios de HU-16 quedan
cubiertos.
