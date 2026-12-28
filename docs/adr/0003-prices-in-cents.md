# ADR 0003: Almacenamiento de precios como enteros en centavos (`price_cents`)

- **Estado:** Aceptada
- **Fecha:** 2026-12-23
- **Contexto:** Issue #9 (`feat(catalog): modelo y CRUD de productos (vendedor)`)

## Contexto
Los productos de un marketplace requieren operaciones aritméticas exactas (cálculo de subtotales, totales de órdenes, comisiones e impuestos).

## Decisión
Almacenar todos los precios en la unidad monetaria mínima (centavos) utilizando enteros (`Integer` / `price_cents`), tanto en PostgreSQL como en los contratos JSON de la API, acompañado de una restricción `price_cents > 0`.

## Alternativas consideradas
- **`float` (coma flotante):** Descartado por errores de precisión binaria (IEEE 754), inaceptables en sistemas financieros.
- **`Numeric` / `Decimal`:** Precisión exacta en SQL, pero añade fricción en serialización JSON y formatos decimales variables entre clientes.

## Consecuencias
- **Positivas:** Aritmética exacta, sin redondeos inesperados, índice numérico simple y serialización JSON nativa sin pérdidas.
- **Negativas / Trade-offs:** El frontend o cliente consumidor es responsable de dividir por 100 al formatear el precio para mostrarlo al usuario final, y se asume una única moneda por ahora.