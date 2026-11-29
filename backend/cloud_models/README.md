# AgroScan - Modelos de inteligencia artificial

## Deteccion y segmentacion

- Modelo: YOLOE-26n-seg.
- Formato de despliegue: ONNX.
- Runtime: ONNX Runtime 1.32.0.
- Resolucion de inferencia: 512 x 512.
- Clases: mango fruit y tomato fruit.
- Origen: Ultralytics.
- Licencia de origen: AGPL-3.0.
- Conversion realizada desde los pesos originales.

## Clasificacion de calidad

- Modelo: ag055-v2-masked-svc-v1.
- Productos: mango y tomate.
- Categorias: E0, E1 y E2.
- Integridad: verificacion SHA-256.
- Naturaleza: experimental, sin validacion externa acreditada.

## Despliegue

- Frontend: Vercel.
- Backend: FastAPI en Vercel.
- Persistencia: PostgreSQL y Storage en Supabase.
- Inferencia: ONNX Runtime en el backend cloud.

## Validacion tecnica

Se compararon ocho fotografias historicas.
El adaptador ONNX obtuvo una coincidencia IoU de 1.0
en las mascaras evaluadas frente a la referencia ONNX
ejecutada mediante Ultralytics.

Este resultado no constituye una medicion de exactitud
general del modelo sobre datos independientes.
