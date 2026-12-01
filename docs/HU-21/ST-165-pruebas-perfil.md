# ST-165 - Pruebas de edición del contacto propio

La subtarea verifica los criterios de aceptación de HU-21 para el cambio de correo o teléfono.

## Casos cubiertos

- El correo y el teléfono se actualizan únicamente después de confirmar el código enviado al dato nuevo.
- Un correo o teléfono que pertenece a otra cuenta se rechaza y conserva los datos actuales.
- Solicitar el código no cambia el contacto; el valor anterior permanece hasta que la confirmación sea correcta.
- Las pruebas ejercitan los endpoints reales de solicitud y confirmación con un usuario autenticado.

## Ejecución

```bash
pytest usuarios/tests/test_perfil_aceptacion.py
```

La cobertura técnica más detallada del código, expiración, intentos, autenticación y entrega de notificaciones permanece en `usuarios/tests/test_cambio_contacto.py`.
