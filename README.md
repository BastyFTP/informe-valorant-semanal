# Informe semanal Valorant

Genera cada domingo un informe de mi rendimiento en Valorant y del
meta / pro scene de LATAM Sur, a partir de datos reales de la API.

Jugador: **Pekkastian#LDM** — región LAS (`latam` en HenrikDev).
Rango al último informe guardado (29 nov 2026): **Ascendant 1, 79 RR**.

## Qué hace

1. Consulta HenrikDev (cuenta, MMR, historial de MMR y últimas
   partidas competitivas) y guarda los datos crudos en JSON.
2. Pide a Gemini un borrador de informe (rendimiento propio + pro/meta).
3. Si una API falla, el fallo queda registrado en el JSON / en `dudas`,
   no se inventa el dato.

## Uso

```bash
pip install requests python-dotenv google-genai
python informe_valorant_ordenado.py
```

Deja en `informes/`:

- `datos-valorant-YYYY-MM-DD.json` (datos crudos)
- `informe_valorant_YYYY-MM-DD.md` (borrador de Gemini)

## Configuración (`.env`, nunca se sube)

```env
GEMINI_API_KEY=tu_clave
HENRIK_API_KEY=tu_clave
RIOT_NAME=Pekkastian
RIOT_TAG=LDM
RIOT_REGION=latam
CARPETA_SALIDA=informes
```

Las claves van solo en `.env`. El `.gitignore` de este repo excluye
`.env`, `informes/` y `__pycache__/`.

## Estado

En uso cada domingo desde el 29 de noviembre de 2026. Los informes
rectificados se guardan en mi bóveda personal (Betelgeuse), no en
este repo.

## Tecnologías

Python · HenrikDev API · Gemini API · requests · python-dotenv
