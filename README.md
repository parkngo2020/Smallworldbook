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

## Paiement et téléchargement (version PDF)

- Le site n'affiche que 3 pages de chaque livre (`tools/split_site.py --excerpt 3`).
- Le livre complet est un PDF vendu 1,99 € (pack des 5 livres : 8 €) via Stripe Payment Links.
- `data/payments.json` contient les liens de paiement et l'adresse du Worker. Vide (`{}`) = achat désactivé.
- `worker/` : Cloudflare Worker qui vérifie le paiement et sert les PDF (voir `worker/README.md`).
- `tools/make_pdfs.js` génère les PDF ; les histoires complètes ne doivent jamais être publiées ici.
