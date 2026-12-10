"""Temps réel : la file des livraisons du jour et l'interface du logisticien (ADR-0014).

```
ERP -> MongoDB --(publisher)--> RabbitMQ « livraisons_du_jour » --(logisticien)--> navigateur
                     |               file quorum durable                   (Server-Sent Events)
                     +--> API POST /predict : la commande est-elle express ?
```

- `messages.py`    : le message échangé (une livraison à préparer), versionné ;
- `broker.py`      : connexion à RabbitMQ, déclaration de la file, publication confirmée ;
- `publisher.py`   : lit les nouvelles commandes, demande la prédiction, publie ;
- `board.py`       : tableau des livraisons (sans doublon) et diffusion vers les navigateurs ;
- `logistician.py` : application web du logisticien et consommateur de la file.
"""
