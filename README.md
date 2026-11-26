# propuesta_servicios

## Participantes

- Anyelser Perez
- Jhonatan Rojas
- Johandry Rojas

## Descripción del proyecto

Plataforma agéntica de auditoría técnica, financiera y de seguridad para la evaluación autónoma de propuestas de servicios y presupuestos en múltiples formatos (`PDF`, `JPG`, `PNG`, `XLSX`). El sistema contrasta los requerimientos de un documento base del proyecto frente a las ofertas recibidas, detecta costos ocultos ("letra pequeña"), verifica exactitud aritmética, compatibilidad técnica y obsolescencia de componentes, investiga precios referenciales de mercado en internet, protege el flujo contra ataques de *Prompt Injection* y cifra documentos y registros en reposo (`AES-256-GCM`) y en tránsito (`TLS 1.3`).

## Alcance

- **Ingesta documental multimodal:** Procesamiento de `PDF` nativos/escaneados, fotografías `JPG`, capturas de chat `PNG` y hojas de cálculo `XLSX` (valores y fórmulas).
- **Seguridad y resiliencia:** Bóveda `AES-256-GCM` en reposo, escudo anti-*Prompt-Injection* y proxy inverso con `TLS 1.3`.
- **Motor híbrido de auditoría y modo lote:** Reglas deterministas de verificación aritmética, alcance, compatibilidad y capacidad eléctrica, contraste de mercado web, normalización USD/Bs. (tasa BCV) con Costo Total Real (TCO), generación de `salida.json` y ranking de propuestas.
- **Plataforma colaborativa (en construcción por fases):** Gestión multi-proyecto, control de acceso por roles (RBAC) con revisión humana auditada, directorio de proveedores, exportación a PDF/XLSX/CSV y consulta RAG documental.

## Requerimientos del sistema

- **Backend:** Python `>= 3.11`, FastAPI, Uvicorn, Pydantic, HTTPX / OpenAI SDK (conectado a OpenRouter), PyMuPDF, OpenPyXL, Pillow, Cryptography, SQLAlchemy + aiosqlite, ReportLab.
- **Frontend:** Node.js `>= 20`, npm, React + Vite + TailwindCSS.
- **Proxy / Contenedores:** Caddy (`TLS 1.3`), Docker y Docker Compose (opcional para despliegue contenerizado).
- **Variables de entorno:** Configuradas a partir de `.env.example` (`OPENROUTER_API_KEY`, `VAULT_MASTER_KEY`, `JWT_SECRET_KEY`, entre otras).

## Paso a paso de instalación / despliegue

1. **Clonar el repositorio:**
   ```bash
   git clone https://gitlab.nube.gob.ve/grupo/usb/usb_grupo5/propuesta_servicios.git
   cd propuesta_servicios
   git checkout desarrollo
   ```
2. **Configurar variables de entorno:**
   ```bash
   cp .env.example .env
   # Editar .env con OPENROUTER_API_KEY, VAULT_MASTER_KEY y JWT_SECRET_KEY
   ```
3. **Instalar dependencias del backend:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r backend/requirements.txt
   ```
4. **Ejecutar pruebas de verificación iniciales:**
   ```bash
   PYTHONPATH=backend python3 -m unittest discover -s tests
   ```
5. **Ejecutar la aplicación (en desarrollo):**
   ```bash
   PYTHONPATH=backend uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```
