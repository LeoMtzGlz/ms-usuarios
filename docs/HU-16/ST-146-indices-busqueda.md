# ST-146 - Índices en PostgreSQL para la búsqueda de usuarios

## Objetivo

Documentar los índices que respaldan la búsqueda de usuarios de HU-16 y explicar
su función en la base de datos PostgreSQL.

La implementación ya se encuentra definida en `usuarios/models.py` y en la
migración inicial `usuarios/migrations/0001_inicial.py`. Esta subtarea no
requiere agregar índices duplicados ni modificar el modelo.

## Índices existentes

| Campo o expresión | Definición en Django | Función |
| --- | --- | --- |
| `LOWER(email)` | `models.UniqueConstraint(Lower("email"), name="email_unico_ci")` | Crea un índice único funcional que evita registrar dos correos que solo se diferencien por mayúsculas y minúsculas. |
| `telefono` | `unique=True` en el campo `telefono` | Crea un índice único B-tree que permite localizar teléfonos y evita registrar el mismo número más de una vez. |
| `estado` | `models.Index(fields=["estado"], name="usuario_estado_idx")` | Crea un índice B-tree que optimiza las consultas de filtrado por estado del usuario mediante el parámetro `?estado=`. |
| `rol` | `models.Index(fields=["rol"], name="usuario_rol_idx")` | Crea un índice B-tree que optimiza las consultas de filtrado por rol del usuario mediante el parámetro `?rol=`. |

Los índices `usuario_estado_idx` y `usuario_rol_idx` respaldan los filtros por estado y rol implementados en `UsuarioFilter`. A diferencia de los índices únicos de correo y teléfono, estos índices no imponen restricciones de unicidad; su propósito es mejorar el rendimiento de las consultas que filtran usuarios por dichos campos.

PostgreSQL crea y mantiene los índices asociados a estas restricciones al
aplicar las migraciones. No es necesario declarar otro `models.Index` para
obtener esos índices.

El campo `telefono` admite valores `NULL`; PostgreSQL permite varios valores
nulos en un índice único convencional. Los teléfonos que sí tienen valor deben
ser únicos.

## Relación con la búsqueda de HU-16

El endpoint `GET /api/v1/usuarios/` permite buscar por nombre, apellidos,
correo y teléfono mediante el parámetro `search`.

Los índices descritos mantienen la integridad y permiten búsquedas compatibles
con igualdad o comparación por la expresión indexada. Sin embargo, la búsqueda
actual utiliza `icontains` (coincidencia parcial con `LIKE`/`ILIKE`), por lo que
los índices B-tree existentes no aceleran necesariamente ese tipo de consulta.

Para optimizar búsquedas parciales a mayor escala se podría evaluar la
extensión `pg_trgm` de PostgreSQL y sus índices GIN o GiST. Esa optimización no
forma parte de esta subtarea: debe justificarse con mediciones y una decisión
de diseño independiente.

## Verificación en PostgreSQL

Después de aplicar las migraciones, se pueden inspeccionar los índices de la
tabla de usuarios desde `psql`:

```sql
\d usuarios_usuario
```

También se puede consultar el catálogo de índices:

```sql
SELECT indexname, indexdef
FROM pg_indexes
WHERE tablename = 'usuarios_usuario'
ORDER BY indexname;
```

En el resultado deben aparecer, entre otros, los índices correspondientes a
la restricción `email_unico_ci` y a la unicidad de `telefono`. Los nombres
físicos de los índices creados automáticamente para campos únicos pueden
depender de la migración y de la versión de Django/PostgreSQL; por eso la
verificación debe considerar también la definición (`indexdef`), no solo el
nombre.

## Archivos relacionados

| Archivo | Responsabilidad |
| --- | --- |
| `usuarios/models.py` | Declara la restricción funcional `Lower(email)` y el campo `telefono` único. |
| `usuarios/migrations/0001_inicial.py` | Registra las restricciones correspondientes en el esquema inicial. |
| `docs/HU-16/ST-145-listar-usuarios.md` | Documenta el endpoint y aclara la limitación de los índices B-tree con búsquedas `icontains`. |

## Resultado de la subtarea

- Se documentan los índices ya generados por las restricciones del modelo.
- Se explica qué garantiza cada índice y cómo comprobarlo en PostgreSQL.
- No se agregan índices redundantes ni una migración innecesaria.
- Se deja `pg_trgm` como posible mejora futura, fuera del alcance de ST-146.
