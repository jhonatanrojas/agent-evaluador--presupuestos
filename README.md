# propuesta_servicios — Agente Evaluador de Propuestas de Servicios

## Participantes

- **Jhonatan Rojas** — Líder de Proyecto, Arquitectura, Ciberseguridad e Inteligencia Artificial, Desarrollo Backend y Servicios de Borde
- **Johandry Rojas** — Diseño UX/UI y Documentación Técnica

## Descripción del proyecto

**Agente Evaluador de Propuestas de Servicios** es una plataforma agéntica de auditoría técnica, financiera y de ciberseguridad diseñada para evaluar de forma autónoma y trazable presupuestos y ofertas de proveedores en múltiples formatos (`PDF`, `JPG`, `PNG`, `XLSX`).

El sistema combina **análisis determinista en Python (`Decimal`)** con **modelos multimodales y de razonamiento vía OpenRouter (`https://openrouter.ai/api/v1`)** para detectar inconsistencias aritméticas, incompatibilidades de hardware, capacidades eléctricas insuficientes, equipos obsoletos o reacondicionados, costos ocultos en letra pequeña (fletes, recargos, impuestos, software *trial*), sobreprecios respecto al mercado y ataques de *Prompt Injection* ocultos en documentos o imágenes. Toda la información sensible se protege en reposo con **AES-256-GCM**, en tránsito con **TLS 1.3** (Caddy) y con bitácora encadenada **SHA-256**.

## Alcance

- **Ingesta Documental Multimodal:** Procesamiento concurrente de `PDF` nativos y escaneados (`200 DPI` + Visión OpenRouter), fotografías `JPG/JPEG` de presupuestos manuscritos, capturas `PNG` de chats empresariales y hojas de cálculo `XLSX` (con evaluador determinista de fórmulas sin caché).
- **Escudo Anti-Prompt-Injection:** Inspección dual de spans PDF (texto blanco sobre fondo claro, fuente diminuta, opacidad cero, fuera de márgenes, metadatos y anotaciones), hojas/filas/columnas/comentarios ocultos en `XLSX`, metadatos de imágenes y sanitización heurística antes de invocar al LLM.
- **Motor Híbrido de Auditoría (7 Causas de Descarte):** Verificación aritmética exacta (`Decimal`), cumplimiento de alcance, compatibilidad CPU/Placa/RAM/DIMM/Gabinete, capacidad PSU/UPS/AVR, detección de obsolescencia/reacondicionados, cláusulas abusivas y contraste web de precios de mercado con caché cifrada.
- **Normalización USD / Bolívares (BCV) y Ranking TCO:** Cálculo paso a paso del Costo Total Real (TCO) y ordenamiento estricto (propuestas válidas primero de mejor a peor, descartadas al final).
- **Modo Lote Oficial (`salida.json`):** CLI ultrarrápido y concurrente (`python -m app.cli.run_batch`) con validador de esquema integrado.
- **Plataforma Web Colaborativa y Ciberseguridad:**
  - Consola React + Vite + TailwindCSS con **Dashboard Ejecutivo en tiempo real** (KPIs, gráficos SVG nativos y comparativa TCO vs. presupuesto) y trazabilidad en vivo vía **SSE**.
  - Gestión multi-proyecto con estados (`En recepción → En evaluación → En revisión del comité → Adjudicado → Cerrado`).
  - Autenticación JWT y RBAC de 4 roles (`cargador`, `evaluador`, `aprobador`, `auditor`), revisión humana y bitácora inmutable SHA-256 cifrada.
  - Directorio e historial de proveedores con alertas automáticas de reincidencia.
  - Exportación para comité en **PDF (con bloque de firmas)**, **Excel (`.xlsx` multi-hoja)**, **CSV** y **Markdown**.
  - Chat **RAG documental estricto** anclado a los documentos cargados vía OpenRouter.

### Limitaciones y módulos fuera de alcance

- **Dependencia de conectividad externa para inferencia LLM y mercado:** El análisis multimodal/razonamiento vía OpenRouter (`OPENROUTER_API_KEY`) y el contraste web de precios de mercado/tasa BCV requieren acceso a internet (con respaldo determinista local y caché cifrada cuando no hay respuesta externa).
- **Persistencia orientada a instancia única:** La base de datos por defecto usa SQLite (`data/app.db`) junto a bóveda local cifrada `AES-256-GCM`; el escalado horizontal multi-nodo con PostgreSQL o almacenamiento distribuido queda fuera del alcance de esta entrega.
- **Certificado TLS local en despliegue Docker:** Caddy habilita **TLS 1.3** con autoridad certificadora interna autofirmada para entorno local; para exposición pública en producción requiere dominio real y certificado de una CA pública.
- **Sin integración directa con ERPs o portales de compras externos:** La carga documental y la exportación de dictámenes (`PDF`, `XLSX`, `CSV`, `Markdown`, `salida.json`) operan de forma autónoma sin conectores nativos a sistemas administrativos de terceros.

## Requerimientos del sistema

- **Python:** `>= 3.11` (probado con `3.12` / `3.14`), `uv` o `pip`.
- **Node.js:** `>= 20` (imagen Docker `node:22-alpine`) y `npm >= 9`.
- **Infraestructura Opcional:** Docker y Docker Compose (`python:3.12-slim`, `node:22-alpine`, `nginx:alpine` y `caddy:2-alpine` con **TLS 1.3**).
- **Variables de entorno (`.env` basado en `.env.example`):**
  - `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL=https://openrouter.ai/api/v1`, `OPENROUTER_VISION_MODEL`, `OPENROUTER_REASONING_MODEL`
  - `VAULT_MASTER_KEY` (clave hex de 64 caracteres / 256 bits)
  - `JWT_SECRET_KEY`, `DATABASE_URL`, `VAULT_STORAGE_DIR`, `BCV_RATE_USD_VES`, `APP_TIMEZONE=America/Caracas`

## Librerías y dependencias declaradas

### Backend (`backend/requirements.txt`)
| Librería | Versión mínima | Uso en el proyecto |
|---|---|---|
| `fastapi` | `>=0.115.0` | Framework REST y streaming SSE |
| `uvicorn[standard]` | `>=0.32.0` | Servidor ASGI de ejecución |
| `pydantic` | `>=2.9.0` | Validación estricta de modelos y esquemas JSON |
| `pydantic-settings` | `>=2.6.0` | Gestión tipada de configuración |
| `httpx` | `>=0.27.0` | Cliente HTTP asíncrono (OpenRouter, BCV, búsqueda web) |
| `openai` | `>=1.55.0` | Cliente compatible para APIs LLM |
| `cryptography` | `>=43.0.0` | Cifrado en reposo `AES-256-GCM`, HKDF y firmas `Ed25519` |
| `pymupdf` | `>=1.24.0` | Extracción de texto, spans ocultos y renderizado PDF (200 DPI) |
| `openpyxl` | `>=3.1.5` | Lectura/auditoría de `XLSX` y exportación multi-hoja |
| `pillow` | `>=11.0.0` | Procesamiento, inspección de metadatos y validación de imágenes |
| `sqlalchemy` | `>=2.0.35` | ORM y persistencia relacional en SQLite (`data/app.db`) |
| `aiosqlite` | `>=0.20.0` | Driver SQLite asíncrono para la URL de base de datos |
| `python-jose[cryptography]` | `>=3.3.0` | Generación y verificación de tokens JWT |
| `passlib[bcrypt]` / `bcrypt` | `>=1.7.4` | Hashing seguro de contraseñas de usuarios RBAC |
| `python-multipart` | `>=0.0.12` | Carga multipart de archivos y formularios (`PDF`, `XLSX`, `JPG`, `PNG`) |
| `python-dotenv` | `>=1.0.1` | Carga de variables de entorno desde `.env` |
| `reportlab` | `>=4.2.5` | Generación de informes PDF y oficios de adjudicación con QR |
| `tzdata` | `>=2024.2` | Base de zonas horarias (`America/Caracas`) |
| `pytest` | `>=8.3.0` | Suite de pruebas unitarias y de integración |
| `pytest-asyncio` | `>=0.24.0` | Soporte de pruebas asíncronas |

### Frontend (`frontend/package.json`)
| Librería | Versión | Tipo | Uso en el proyecto |
|---|---|---|---|
| `react` | `^18.3.1` | Producción | Biblioteca principal de interfaz de usuario |
| `react-dom` | `^18.3.1` | Producción | Renderizado DOM de React |
| `lucide-react` | `^0.468.0` | Producción | Iconografía vectorial de la consola |
| `vite` | `^5.4.11` | Desarrollo / Build | Empaquetador y servidor de desarrollo |
| `@vitejs/plugin-react` | `^4.3.4` | Desarrollo / Build | Integración de React y Fast Refresh en Vite |
| `tailwindcss` | `^3.4.16` | Desarrollo / Build | Framework de estilos utility-first y modo oscuro |
| `postcss` | `^8.4.49` | Desarrollo / Build | Procesamiento CSS para Tailwind |
| `autoprefixer` | `^10.4.20` | Desarrollo / Build | Prefijos CSS para compatibilidad entre navegadores |

### Servicios e Infraestructura (`docker-compose.yml` / Dockerfiles)
- **Caddy (`caddy:2-alpine`):** Reverse proxy con TLS 1.3 y cabeceras de seguridad (`HSTS`, `CSP`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`).
- **Nginx (`nginx:alpine`):** Servidor estático del build de producción del frontend.
- **SQLite:** Motor embebido de base de datos relacional (`data/app.db`).

## Paso a paso de instalación / despliegue

1. **Clonar el repositorio y ubicarse en la rama de entrega:**
   ```bash
   git clone https://gitlab.nube.gob.ve/grupo/usb/usb_grupo5/propuesta_servicios.git
   cd propuesta_servicios
   git checkout terminado
   ```

2. **Configurar variables de entorno:**
   ```bash
   cp .env.example .env
   # Configurar OPENROUTER_API_KEY, VAULT_MASTER_KEY (64 hex) y JWT_SECRET_KEY
   ```

3. **Instalar dependencias (Backend y Frontend):**
   ```bash
   uv venv .venv
   uv pip install --python .venv/bin/python -r backend/requirements.txt
   cd frontend && npm install && cd ..
   ```

4. **Ejecutar la plataforma en modo desarrollo local:**
   ```bash
   chmod +x scripts/start_local.sh scripts/run_batch.sh
   ./scripts/start_local.sh
   ```
   - Backend API: `http://127.0.0.1:8000`
   - Frontend UI: `http://127.0.0.1:5173`

5. **Despliegue, reconstrucción y operación con HTTPS / TLS 1.3 (Docker + Caddy):**
   El stack levanta tres servicios: `backend` (FastAPI/Uvicorn), `frontend` (Nginx + build estático de Vite/React) y `caddy` (reverse proxy TLS 1.3 en el puerto `8443`), persistiendo SQLite en `./data` y la bóveda cifrada en `./storage`.

   - **Construir y levantar todo el stack en segundo plano:**
     ```bash
     docker compose up --build -d
     ```
   - **Reconstruir y recrear solo un servicio tras cambios de código** (por ejemplo, tras editar la interfaz o la API):
     ```bash
     docker compose up --build -d frontend
     docker compose up --build -d backend
     ```
   - **Reconstrucción limpia desde cero (sin caché de capas Docker):**
     ```bash
     docker compose build --no-cache && docker compose up -d --force-recreate
     ```
   - **Verificar estado de contenedores, healthcheck y logs en vivo:**
     ```bash
     docker compose ps
     curl -sk https://localhost:8443/api/v1/health
     docker compose logs -f --tail=100
     ```
   - **Reiniciar o detener los contenedores:**
     ```bash
     docker compose restart
     docker compose down          # Mantiene ./data, ./storage y certificados de Caddy
     docker compose down -v       # Detiene y borra volúmenes de Caddy (caddy_data, caddy_config)
     ```
   - Plataforma disponible en `https://localhost:8443` bajo **TLS 1.3** y cabeceras `HSTS`, `CSP`, `X-Frame-Options: DENY` y `X-Content-Type-Options: nosniff`.

6. **Ejecutar el Modo Lote oficial y generar/validar `salida.json`:**
   ```bash
   ./scripts/run_batch.sh . salida.json
   ```

7. **Ejecutar la suite completa de pruebas automatizadas:**
   ```bash
   PYTHONPATH=backend .venv/bin/pytest -v
   ```

8. **Usuarios de demostración RBAC (sembrados automáticamente):**
   - `cargador` / `Cargador2026!` (Carga de proyectos y documentos)
   - `evaluador` / `Evaluador2026!` (Ejecución de auditoría y revisión técnica)
   - `aprobador` / `Aprobador2026!` (Adjudicación y cierre en comité)
   - `auditor` / `Auditor2026!` (Solo lectura y verificación de bitácora SHA-256)
