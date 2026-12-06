#!/usr/bin/env python3
"""

Qué cambió respecto al original (todo marcado con ORDENADO):
  1. CORREGIDO el bug de la carpeta de salida: antes leer_config()
     recibía una ruta ("C:/Users/PC/Desktop/Betelgeuse") como si fuera
     el nombre de una variable de entorno, así que siempre caía en
     "informes". Ahora se lee CARPETA_SALIDA desde el .env.
  2. Cada partida trae fecha, resultado y marcador, para poder sacar
     el win rate semanal. Antes solo traía mapa/agente/K/D/A/score,
     por eso el informe del 27-11 no pudo calcular win rate.
  3. Si la llamada de partidas falla, queda registrado en
     error_matches (antes quedaba en silencio con una lista vacía).
  4. Se guardan los datos crudos en JSON antes de llamar a Gemini,
     así aunque Gemini falle no se pierde lo que trajo la API.
  5. Fallback final a gemini-2.5-flash si ninguno de los modelos
     de la lista responde.

Qué NO cambió:
  - Las claves siguen solo en .env, nunca en el código ni en un chat.
  - HenrikDev con Authorization: <key> (sin "Bearer").
  - VLR.gg por APIs no oficiales (vlr.orlandomm.net y
    vlrggapi.vercel.app): funcionan, pero pueden cambiar; si fallan
    quedan registradas, no se inventan datos.
  - El informe NO se escribe directo en Betelgeuse: se guarda en
    CARPETA_SALIDA y el usuario se lo pasa a ñiaw, que lo rectifica
    y lo guarda en 10_Valorant/.

Dependencias:
  pip install requests python-dotenv google-genai

.env (en la misma carpeta que este script, NO se sube ni se comparte):
  GEMINI_API_KEY=...
  HENRIK_API_KEY=...
  RIOT_NAME=Pekkastian
  RIOT_TAG=LDM
  RIOT_REGION=latam
  CARPETA_SALIDA=informes
  # Si quieres que la salida quede en Drive, pon ahí la ruta
  # completa, por ejemplo:
  # CARPETA_SALIDA=C:/Users/PC
"""

import os
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import quote
import requests
from dotenv import dotenv_values
from google import genai
from google.genai import errors, types

# 1. Buscar y leer el archivo .env directamente
carpeta_script = Path(__file__).resolve().parent
posibles_env = [
    carpeta_script / ".env",
    carpeta_script.parent / ".env",
]

env_encontrado = next((p for p in posibles_env if p.exists()), None)
datos_env = dotenv_values(env_encontrado, encoding="utf-8-sig") if env_encontrado else {}

print("Archivo .env detectado:", env_encontrado)
print("Variables detectadas:", list(datos_env.keys()))


def leer_config(clave: str, defecto: str = "") -> str:
    valor = datos_env.get(clave) or os.getenv(clave) or defecto
    return valor.strip().strip('"').strip("'")
GEMINI_API_KEY = leer_config("GEMINI_API_KEY")
HENRIK_API_KEY = leer_config("HENRIK_API_KEY")
RIOT_NAME = leer_config("RIOT_NAME")
RIOT_TAG = leer_config("RIOT_TAG")
RIOT_REGION = leer_config("RIOT_REGION", "latam")

# ORDENADO: antes aquí se llamaba leer_config() con una ruta como
# clave, así que siempre devolvía "informes" y nunca llegaba a
# Betelgeuse. Ahora la carpeta se configura con CARPETA_SALIDA.
carpeta_cfg = leer_config("CARPETA_SALIDA", "informes") or "informes"
ruta_salida = Path(carpeta_cfg)
CARPETA_SALIDA = ruta_salida if ruta_salida.is_absolute() else carpeta_script / ruta_salida

# Modelos con capa gratuita (se prueban en orden si uno devuelve 429 o 404)
MODELOS_GRATIS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
    # ORDENADO: último recurso, modelo conocido de la guía inicial.
    "gemini-2.5-flash",
]


def _resultado_partida(match: dict, mi_perfil: dict) -> dict:
    """ORDENADO: saca fecha, resultado y marcador de una partida.

    HenrikDev v3 devuelve en metadata game_start_patched y en teams
    las rondas ganadas por Red/Blue. Si falta algo, devuelve
    'desconocido' en vez de inventar el resultado.
    """
    meta = match.get("metadata") or {}
    equipos = match.get("teams") or {}
    mi_equipo = (mi_perfil.get("team") or "").lower()  # "red" o "blue"
    rondas_mias = (equipos.get(mi_equipo) or {}).get("rounds_won")
    otro = "blue" if mi_equipo == "red" else "red"
    rondas_rival = (equipos.get(otro) or {}).get("rounds_won")

    if isinstance(rondas_mias, int) and isinstance(rondas_rival, int):
        if rondas_mias > rondas_rival:
            resultado = "victoria"
        elif rondas_mias < rondas_rival:
            resultado = "derrota"
        else:
            resultado = "empate"
        marcador = f"{rondas_mias}-{rondas_rival}"
    else:
        resultado = "desconocido"
        marcador = "desconocido"

    return {
        "fecha": meta.get("game_start_patched"),
        "modo": meta.get("mode"),
        "resultado": resultado,
        "marcador_rondas": marcador,
    }


def obtener_stats_jugador() -> str:
    """Obtiene el rango actual y las últimas 5 partidas competitivas desde HenrikDev."""
    if not HENRIK_API_KEY or not RIOT_NAME or not RIOT_TAG:
        return "No se configuró HENRIK_API_KEY o Riot ID. Generar análisis solo con datos generales."

    headers = {"Authorization": HENRIK_API_KEY}
    nombre_url = quote(RIOT_NAME, safe="")
    tag_url = quote(RIOT_TAG, safe="")
    resumen = {}

    try:
        url_mmr = f"https://api.henrikdev.xyz/valorant/v2/mmr/{RIOT_REGION}/{nombre_url}/{tag_url}"
        resp_mmr = requests.get(url_mmr, headers=headers, timeout=15)
        if resp_mmr.status_code == 200:
            data = (resp_mmr.json().get("data") or {}).get("current_data") or {}
            resumen["rango_actual"] = data.get("currenttierpatched", "Sin rango")
            resumen["rr"] = data.get("ranking_in_tier", 0)
            resumen["cambio_ultima_partida"] = data.get("mmr_change_to_last_game", 0)
        else:
            resumen["error_mmr"] = f"HTTP {resp_mmr.status_code}"

        url_matches = (
            f"https://api.henrikdev.xyz/valorant/v3/matches/"
            f"{RIOT_REGION}/{nombre_url}/{tag_url}?mode=competitive&size=5"
        )
        resp_matches = requests.get(url_matches, headers=headers, timeout=15)
        partidas = []
        if resp_matches.status_code == 200:
            for match in (resp_matches.json().get("data") or []):
                meta = match.get("metadata") or {}
                jugadores = (match.get("players") or {}).get("all_players") or []
                mi_perfil = next(
                    (
                        p for p in jugadores
                        if p.get("name", "").lower() == RIOT_NAME.lower()
                        and p.get("tag", "").lower() == RIOT_TAG.lower()
                    ),
                    None,
                )
                if mi_perfil:
                    stats = mi_perfil.get("stats") or {}
                    partida = {
                        "mapa": meta.get("map"),
                        "agente": mi_perfil.get("character"),
                        "kills": stats.get("kills"),
                        "deaths": stats.get("deaths"),
                        "assists": stats.get("assists"),
                        # "score" es el score total de la partida, no el ACS.
                        "score": stats.get("score"),
                    }
                    # ORDENADO: fecha, resultado y marcador.
                    partida.update(_resultado_partida(match, mi_perfil))
                    partidas.append(partida)
        else:
            # ORDENADO: antes un fallo aquí quedaba en silencio.
            resumen["error_matches"] = f"HTTP {resp_matches.status_code}"
        resumen["ultimas_partidas"] = partidas

        # ORDENADO: totales calculados en Python, no por Gemini.
        kills = sum(p.get("kills") or 0 for p in partidas)
        deaths = sum(p.get("deaths") or 0 for p in partidas)
        victorias = sum(1 for p in partidas if p.get("resultado") == "victoria")
        resumen["totales_ultimas_5"] = {
            "kills": kills,
            "deaths": deaths,
            "kd": round(kills / deaths, 2) if deaths else None,
            "victorias": victorias,
            "partidas_con_resultado": sum(
                1 for p in partidas if p.get("resultado") in ("victoria", "derrota")
            ),
        }

    except requests.RequestException as err:
        return f"Error consultando estadísticas del jugador: {err}"

    return json.dumps(resumen, ensure_ascii=False, indent=2)


def obtener_datos_vlr() -> str:
    """Consulta resultados, eventos y noticias recientes de VLR.gg sin usar Google Search de Gemini."""
    vlr_resumen = {}
    headers = {"User-Agent": "Mozilla/5.0"}

    # 1. Resultados recientes de partidos
    try:
        resp = requests.get("https://vlr.orlandomm.net/api/v1/results", headers=headers, timeout=15)
        if resp.status_code == 200:
            data = resp.json().get("data")
            vlr_resumen["resultados_recientes"] = data[:8] if isinstance(data, list) else data
        else:
            vlr_resumen["resultados_recientes"] = f"No disponible (HTTP {resp.status_code})"
    except requests.RequestException as err:
        vlr_resumen["resultados_recientes"] = f"Error al consultar resultados: {err}"

    # 2. Eventos / torneos activos
    try:
        resp = requests.get("https://vlr.orlandomm.net/api/v1/events", headers=headers, timeout=15)
        if resp.status_code == 200:
            data = resp.json().get("data")
            vlr_resumen["eventos_activos"] = data[:6] if isinstance(data, list) else data
        else:
            vlr_resumen["eventos_activos"] = f"No disponible (HTTP {resp.status_code})"
    except requests.RequestException as err:
        vlr_resumen["eventos_activos"] = f"Error al consultar eventos: {err}"

    # 3. Noticias recientes de VLR.gg
    try:
        resp = requests.get("https://vlrggapi.vercel.app/news", headers=headers, timeout=15)
        if resp.status_code == 200:
            segmentos = (resp.json().get("data") or {}).get("segments") or []
            vlr_resumen["noticias"] = segmentos[:6]
        else:
            vlr_resumen["noticias"] = f"No disponible (HTTP {resp.status_code})"
    except requests.RequestException as err:
        vlr_resumen["noticias"] = f"Error al consultar noticias: {err}"

    return json.dumps(vlr_resumen, ensure_ascii=False, indent=2)


def generar_informe(stats_jugador: str, datos_vlr: str) -> str:
    """Genera el informe en Markdown usando Gemini sin google_search (100% Free Tier)."""
    client = genai.Client(api_key=GEMINI_API_KEY)
    fecha_hoy = datetime.now().strftime("%Y-%m-%d")

    prompt = f"""
Eres un analista profesional de Valorant. Hoy es {fecha_hoy}.
Usa exclusivamente la información real proporcionada abajo para redactar el informe (no inventes resultados que no aparezcan en los datos).

DATOS RECIENTES DE VLR.GG:
---
{datos_vlr}
---

MIS ESTADÍSTICAS DE JUGADOR:
---
{stats_jugador}
---

Redacta un informe semanal limpio en español y en formato Markdown con estas secciones:
1. **Resumen competitivo (VLR.gg):** Noticias clave, torneos activos y resultados destacados de esta semana.
2. **Mi rendimiento semanal:** Análisis de mi rango actual, K/D/A, mapas y agentes jugados en mis últimas partidas. Incluye fecha, resultado y marcador de rondas por partida, y el win rate solo si hay resultados conocidos para todas las partidas; si alguna es "desconocido", dilo.
3. **Recomendaciones prácticas:** 3 consejos concretos para mejorar mi juego según los agentes y mapas que estoy jugando.
"""

    ultimo_error = None
    for modelo in MODELOS_GRATIS:
        try:
            print(f"Generando informe con el modelo: {modelo}...")
            response = client.models.generate_content(
                model=modelo,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.4),
            )
            return response.text or "No se pudo generar contenido para el informe."
        except errors.ClientError as err:
            ultimo_error = err
            if getattr(err, "code", None) in (404, 429):
                print(f"Modelo {modelo} omitido (HTTP {err.code}), probando el siguiente...")
                continue
            raise

    raise RuntimeError(
        f"Ningún modelo gratuito respondió con cuota disponible. Último error: {ultimo_error}"
    )


def main():
    if not GEMINI_API_KEY:
        raise ValueError("Falta GEMINI_API_KEY en el archivo .env")

    print("Consultando estadísticas del jugador...")
    stats = obtener_stats_jugador()

    print("Consultando resultados y noticias de VLR.gg...")
    vlr = obtener_datos_vlr()

    CARPETA_SALIDA.mkdir(parents=True, exist_ok=True)
    fecha = datetime.now().strftime("%Y-%m-%d")

    # ORDENADO: guardar los datos crudos antes de Gemini, por si
    # Gemini falla no se pierde lo que trajo la API.
    archivo_datos = CARPETA_SALIDA / f"datos-valorant-{fecha}.json"
    archivo_datos.write_text(
        json.dumps(
            {"fecha": fecha, "stats_jugador": stats, "datos_vlr": vlr},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Datos crudos guardados en: {archivo_datos.resolve()}")

    informe = generar_informe(stats, vlr)

    archivo_final = CARPETA_SALIDA / f"informe_valorant_{fecha}.md"
    archivo_final.write_text(informe, encoding="utf-8")

    print(f"Informe guardado correctamente en: {archivo_final.resolve()}")


if __name__ == "__main__":
    main()
