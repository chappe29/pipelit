# 3. Données

Décrire d'où viennent les données et comment elles sont nettoyées.

## Ce qu'on range ici

- `sources.md` : origine, date d'extraction, conditions d'accès de chaque source
- `brut/` : données d'origine, jamais modifiées, hors de git
- `propre/` : données nettoyées, régénérées par le code, hors de git
- `code/` : scripts de nettoyage

## Contrôle avant de passer à la suite

- [ ] Chaque fichier de `propre/` se régénère depuis `brut/` par un script
- [ ] Les statistiques descriptives ressemblent à ce que j'attendais, ou je sais pourquoi non

Une fois tout coché, mettre l'étape à « validée » dans `../PROJET.md`.

## Notes

