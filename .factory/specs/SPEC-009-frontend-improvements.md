# SPEC-009 — Frontend Improvements

## Problema
El token administrativo se guardaba en `localStorage` y la UI no mostraba la postura de seguridad ni el estado de sesión.

## Objetivo
Migrar a sesión con cookie HttpOnly + CSRF, mantener la identidad visual y añadir estados completos sin exponer credenciales.

## Estado actual
`IMPLEMENTED` + `VERIFIED` (typecheck, ESLint, Vitest, build, Playwright).

## Comportamiento esperado
- Login canjea token por cookie HttpOnly; el CSRF se lee de cookie legible y se envía en `X-CSRF-Token` solo en mutaciones.
- `credentials: "same-origin"` en todas las peticiones.
- Sin `localStorage` para credenciales.
- Panel “Postura de seguridad” con sesiones, rate limit, sandbox y bind.
- Estados loading/empty/error en todos los paneles nuevos.
- Responsive 375/768/1440 y accesibilidad por teclado (componentes existentes).

## Requisitos funcionales
1. `loginAdmin`, `logoutAdmin`, `getSession` en `api/client.ts`.
2. `authHeaders(method)` solo añade CSRF en POST/PATCH/DELETE.
3. Stream/upload/download con cookies.
4. `useSecurity()` y panel en SystemPage.
5. Tests del cliente (Vitest).

## Requisitos no funcionales
- Sin `any` implícito, estricto TypeScript.
- Sin cambios de paleta ni tokens visuales.
- Sin dependencias nuevas.

## Contratos
Consume `/session/*` y `/system/security`.

## Modelo de datos
`SecurityInfo` y `SessionStatus` en `api/types.ts` / `api/client.ts`.

## Riesgos
- Cookie en HTTP local no `Secure`: documentado.
- Sesión expirada requiere re-login; la UI muestra 401.

## Pruebas
`src/api/__tests__/client.test.ts`, `src/components/ui/__tests__/states.test.tsx`, Playwright `e2e/flow.spec.ts`.

## Criterios de aceptación
- [x] AC-UI-01 sin token en localStorage.
- [x] AC-UI-02 CSRF en mutaciones.
- [x] AC-UI-03 panel de seguridad con estados.
- [x] AC-UI-04 build/typecheck/lint/vitest/e2e verdes.

## Plan de implementación
Cliente → SystemPage → pruebas → build → e2e.

## Dependencias
SPEC-001, SPEC-008.

## Rollback
El backend sigue aceptando `X-API-Token` para CLI; revertir el cliente restaura el flujo anterior.
