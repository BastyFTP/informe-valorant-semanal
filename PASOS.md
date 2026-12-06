# Publicar este repo en GitHub

## 1. Crear el repo vacío en GitHub
- Entra a https://github.com/new
- Repository name: `informe-valorant-semanal`
- Public, sin README, sin .gitignore, sin licencia (ya vienen en esta carpeta)
- Create repository

## 2. Subir desde tu PC
Descomprime esta carpeta y en una terminal dentro de ella:

```bash
git init
git add .
git commit -m "Primer commit: informe semanal Valorant (Pekkastian#LDM)"
git branch -M main
git remote add origin https://github.com/BastyFTP/informe-valorant-semanal.git
git push -u origin main
```

## 3. Verificar
- En GitHub debe aparecer: `informe_valorant_ordenado.py`, `README.md`, `.gitignore`, `.env.example`, `PASOS.md`
- NO debe aparecer: `.env` ni la carpeta `informes/` (el .gitignore los excluye)

## Uso (después de subirlo)
```bash
pip install requests python-dotenv google-genai
cp .env.example .env   # y pon tus claves en .env
python informe_valorant_ordenado.py
```
