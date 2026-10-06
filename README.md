# Projets_IA_INDUS

TP d'industrialisation de l'IA (MLOps). Ce dépôt contient un notebook de bout en bout qui entraîne et sert un modèle de classification binaire : prédire l'éligibilité d'une commande à la livraison express (`express_eligible`).

## Contenu

- `project_test_v1_final_final2.ipynb` — pipeline complet : génération de données synthétiques, validation, nettoyage, entraînement (scikit-learn + MLflow), évaluation, puis inférence (unitaire / batch / temps réel).
- `CLAUDE.md` — guide d'architecture du dépôt.
- `requirements.txt` — dépendances Python.

## Démarrage

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
jupyter notebook project_test_v1_final_final2.ipynb
```

Pour visualiser les expériences MLflow :

```bash
mlflow ui
```
