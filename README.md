# Les Petits Dodos

Boutique de petits livres pour enfants (FR / EN / IT).

- `index.html` : la page (légère, sans les histoires).
- `data/books.json` : la liste des livres (titres, personnages, couleurs).
- `data/characters.json` : les dessins des personnages.
- `data/stories/<id>.json` : le texte des 8 pages de chaque livre, chargé à l'ouverture du livre.
- `data/search.json` : l'index de recherche, chargé quand on utilise la barre de recherche.

## Mettre à jour depuis la page complète

La page complète (un seul fichier HTML, avec tous les livres dedans) se découpe avec :

```
python3 tools/split_site.py page-complete.html dossier-de-sortie
```

Il faut Python 3 et Node. Copier ensuite `index.html` et `data/` dans ce dépôt.
