# HEC-StudyChat (Flask + Socket.IO)

Application de messagerie pour groupes d'étude — SQLite par défaut (prêt pour test local).

## Installation rapide

```bash
python -m venv venv
source venv/bin/activate  # ou venv\Scripts\activate sur Windows
pip install -r requirements.txt
export FLASK_APP=app.py
# (optionnel) flask db init && flask db migrate && flask db upgrade
python app.py
```

## Notes
- Base SQLite déjà configurée (fichier `hec_studych.db` sera créé automatiquement).
- Dossier d'uploads : `static/uploads`.
- Pour produire un déploiement (Render), configure `DATABASE_URL` et `SECRET_KEY` en variables d'environnement.
