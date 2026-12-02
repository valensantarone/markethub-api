# ADR 0002: Autenticación con JWT stateless (sin almacenamiento de refresh tokens)

- **Estado:** Aceptada
- **Fecha:** 2026-12-01
- **Contexto:** Issue #6 (`feat(auth): login con JWT de acceso y refresh token`)

## Contexto
Para autenticar usuarios en la API sin enviar credenciales en cada petición, se implementa un esquema basado en JWT con `access_token` de corta duración (15 minutos) y `refresh_token` de larga duración (7 días).

## Decisión
En esta primera versión (v0.1), tanto los access tokens como los refresh tokens son **stateless**: se validan únicamente mediante su firma criptográfica (`HS256`), fecha de expiración (`exp`), tipo (`type`) y verificación del estado actual del usuario en PostgreSQL al momento del refresh, sin almacenar ni rotar refresh tokens en base de datos o caché.

## Alternativas consideradas
- **Refresh tokens stateful en PostgreSQL o Redis:** permitiría revocación inmediata (logout global, detección de robo mediante rotación), pero añade complejidad de modelo/migraciones y mantenimiento en esta etapa inicial.

## Consecuencias
- **Positivas:** Implementación simple, rápida y sin estado adicional en la base de datos para v0.1.
- **Negativas / Trade-offs:** Un `refresh_token` emitido sigue siendo válido hasta su expiración (7 días) a menos que el usuario sea marcado como `is_active = False` en la base de datos.
- **Mejora futura:** Incorporar una tabla o almacenamiento en Redis para rotación y revocación explícita (blacklist / token families) cuando se agregue el flujo de logout y sesiones múltiples.