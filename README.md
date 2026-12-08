# Better than 73-9

Juego web de baloncesto NBA en el que drafteas un quinteto titular histórico por franquicia y década (desde 1980 hasta hoy) para superar el récord de **73-9** de los Golden State Warriors 2015-16 en temporada regular y derrotarlos después en unas Finales al mejor de 7 con crónicas en periódico retro (*The Courtside Chronicle*).

> **Estado actual:** Fase 7 (Completa) — Experiencia integral en el puerto `8003`: Draft por ruleta (1980–hoy), Temporada regular de 82 partidos + Montecarlo, Finales BO7, *The Courtside Chronicle* descargable en PNG y **Modo Pesadilla** desbloqueable vs. Golden State Warriors 2016-17.

---

## Requisitos

- **Con Docker:** Docker y Docker Compose.
- **En local:** Python 3.12+ (probado también con 3.13).

## Arranque rápido con Docker (1 comando)

```bash
docker compose up --build
```

Abre `http://localhost:8003` en tu navegador. No hace falta crear `.env` para arrancar (aunque puedes copiar `.env.example` a `.env` si quieres configurar `OPENROUTER_API_KEY`).

## Desarrollo en local

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
# Regenerar el dataset procesado (requiere los CSV en data/raw/):
python -m ml.build_dataset
# Entrenar modelos ML de estilos y encaje de quintetos:
python -m ml.train_models

python -m backend.main
# o bien con recarga automática:
uvicorn backend.main:app --host 0.0.0.0 --port 8003 --reload
```

### Endpoints disponibles (Fases 1–3)

- `GET /api/health` y `GET /api/meta`
- `GET /api/franchises` (30 franquicias con décadas disponibles)
- `GET /api/bosses` (equipos jefe modulares con sus estadísticas reales)
- `GET /api/players` (filtros `franchise`, `decade`, `position`, `archetype`, `q`, `limit`)
- `GET /api/players/{stint_id}`
- `GET /api/dataset/summary`
- `GET /api/ml/archetypes` (catálogo de 8 arquetipos y conteo por perfil)
- `GET /api/ml/report` (métricas CV/temporal y diagnóstico de los modelos ML)
- `POST /api/draft/spin` (ruleta franquicia + década sin comodines)
- `POST /api/draft/autocomplete` (autocompletado aleatorio de prueba)
- `POST /api/chemistry` (química explicable con 7 pilares ML y matchup opcional)
- `POST /api/season/simulate` (temporada de 82 partidos + distribución Montecarlo)
- `POST /api/finals/simulate` (Finales al mejor de 7 con formato `2-2-1-1-1` y MVP)
- `POST /api/chronicle/generate` (portada retro *The Courtside Chronicle*, OpenRouter estricto + fallback local)

### Ejecutar tests

```bash
pytest -q
```

---

## Estructura de carpetas

```text
better-than-73-9/
├── backend/
│   ├── main.py              # App FastAPI + servidor de archivos estáticos
│   ├── config.py            # Configuración tipada (.env)
│   ├── api/routes.py        # Endpoints /api/*
│   ├── services/            # Motores de juego, ML y cronista (fases 1-6)
│   └── data/                # Configuración estática (franchises.json, bosses.json)
├── data/
│   ├── raw/                 # CSV crudos de Kaggle (no versionados)
│   └── processed/           # Dataset agregado por jugador × franquicia × década
├── ml/
│   ├── models/              # Modelos entrenados (.joblib)
│   └── reports/             # Métricas e informes de entrenamiento
├── frontend/
│   ├── index.html           # Landing / SPA (Tailwind CDN + Google Fonts)
│   ├── css/app.css          # Estética oscura NBA + teaser de prensa retro
│   ├── js/                  # Módulos ES (i18n.js, main.js, ...)
│   └── i18n/                # Diccionarios es.json y en.json
├── tests/                   # Tests automatizados con pytest
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── requirements.txt
```

---

## Diseño técnico y decisiones cerradas

- **Fuente de datos:** *NBA Stats (1947-present)* de Sumitro Datta en Kaggle (basado en Basketball-Reference). Se filtra exclusivamente NBA desde la temporada **1979-80** (`season >= 1980`) hasta la actualidad; la década se calcula como `floor(season_end_year / 10) * 10` (los 80 cubren 1979-80 a 1988-89). En traspasos se usan las filas por equipo (descartando totales `TOT` / `2TM` / `3TM`).
- **Unidad drafteable:** `jugador × franquicia × década` con las medias reales de su etapa en ese equipo (sin promediar su carrera entera en otros clubes). Entran todos los jugadores que superen el mínimo de partidos fijado en Fase 1.
- **Ruleta de 2 fases sin comodines:** primero franquicia y después década válida para esa franquicia. **Sin comodín de re-giro** para mantener la dificultad del reto; solo se vuelve a girar automáticamente si no queda ningún candidato válido para las posiciones libres.
- **Quinteto sin banquillo:** se elige 1 titular por posición (`PG`, `SG`, `SF`, `PF`, `C`).
- **Machine Learning experto:**
  - *Perfiles de estilo:* `GaussianMixture` sobre métricas normalizadas por temporada sobre todo el histórico 1980-hoy.
  - *Modelo de encaje supervisado:* `Gradient Boosting` entrenado sobre temporadas reales de equipos usando **toda la rotación ponderada por minutos** para predecir el Net Rating real (excluyendo `BPM`, `WS` y `VORP` como entradas para evitar fuga de información) y calcular explicaciones por ablación.
- **Simulación Montecarlo:** proyección de 82 partidos (5.000 temporadas para distribución; ≥74-8 otorga factor cancha) y Finales al mejor de 7 con formato `2-2-1-1-1` (10.000 series para probabilidades previas).
- **Jefes modulares:** definidos en `bosses.json` (Warriors 2015-16 `73-9` y Warriors 2016-17 modo pesadilla desbloqueable).
- **Bilingüe ES/EN:** detección automática por `navigator.language`, selector en cabecera y persistencia en `localStorage`. La cabecera *The Courtside Chronicle* permanece siempre en inglés.
- **Cronista retro:** OpenRouter con salida JSON validada y modo fallback mediante plantillas dinámicas locales.

---

## Roadmap por fases

- **Fase 0:** Esqueleto FastAPI, Docker en puerto `8003`, landing i18n ES/EN y tests de salud.
- **Fase 1:** Pipeline de limpieza y agregación `jugador × franquicia × década`, configuración de franquicias/jefes y API de catálogo.
- **Fase 2:** Modelos ML de perfiles de estilo (`GaussianMixture`) y encaje de equipo (`Ridge + Gradient Boosting`) entrenados sobre las 1.314 rotaciones reales.
- **Fase 3:** Motor de ruleta sin comodines, química explicable por ablación ML, matchup contra jefes y simulación Montecarlo calibrada.
- **Fase 4:** Acto 1 en frontend (ruleta animada, placas 3D de equipos, cartas de jugador, 5 slots y medidor de química en vivo).
- **Fase 5:** Actos 2 y 3 (temporada regular, histograma, Finales partido a partido).
- **Fase 6:** *The Courtside Chronicle* (plantillas fallback, OpenRouter estricto, maquetación retro y descarga PNG).
- **Fase 7:** Modo Pesadilla (GSW 2016-17), favicon, pulido visual y pruebas completas. *(Actual · Completada)*

---

## Créditos y aviso

- Estadísticas históricas procedentes de **Basketball-Reference** recopiladas en Kaggle por **Sumitro Datta** (*NBA Stats 1947-present*).
- Proyecto educativo y de portfolio sin ánimo de lucro. **No utiliza logos oficiales ni marcas registradas de la NBA ni de sus franquicias.**
