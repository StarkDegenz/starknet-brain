# Starknet Brain — D-S v4

Expérience hors chaîne. Le prompt ASCII de 39 caractères est `Scalable, transparent, and post-quantum`. Le décodeur glouton renvoie exactement ` secure ZK solut`, espace initial compris. Il s’agit du texte généré par le modèle, sans garantie de citation fidèle du papier.

## Mesures sur une seule instance Vast.ai

CPU AMD Ryzen 7 3700X 8-Core Processor, Python 3.11.2, NumPy 1.24.2, Rust nightly-2026-01-15, Stwo e0035ffc, 8 threads Rayon. Pas de calcul GPU. Temps écoulés, modèle chargé, sans installation, compilation, préparation de la table fixe, transfert ni démarrage du serveur.

| Travail | Durée | Essais |
|---|---:|---:|
| Génération NumPy avec prétraitement groupé du prompt | 39.312 ms | 33 |
| Génération NumPy séquentielle avec cache | 100.234 ms | 15 |
| Génération et production des 54 preuves | 21.431 s | 3 |
| Vérification des 54 preuves et reconstruction des tables | 13.456 s | 1 |

Rapport des médianes de génération avec et sans preuve **545.2×** avec prétraitement groupé et **213.8×** avec prétraitement séquentiel. Production puis vérification cumulées, environ 887.5× la référence groupée. Les trois durées de production en secondes sont 21.4313, 21.1382, 21.4747. Le chronomètre inclut la construction Python du témoin, les écritures temporaires et persistantes, les lancements de processus Rust et les engagements. Il mesure cette implémentation sur ce prompt, sans équivalence avec un coût monétaire ou des secondes GPU. Les mesures de la référence groupée sont intercalées par séries de 11 avant chaque production après échauffement. La référence séquentielle a été mesurée séparément sur le même hôte.

## Ce qui est vérifié

Les 38 premières positions construisent le contexte. Les positions 38 à 53 prédisent chacune un caractère réinjecté au pas suivant, sauf le dernier. Le vérificateur Python impose l'ordre, les embeddings, les connexions des couches, les entrées, la mise à jour des clés et valeurs d’attention et l'enchaînement SHA-256. Il reconstruit les tables publiques depuis les entiers fournis. Le vérificateur Rust recalcule les engagements, contrôle les bornes, le modèle et les preuves Stwo des contraintes arithmétiques. Les 128 scores à chaque position sont comparés à la référence NumPy sans cache et au décodeur JavaScript. Le choix du maximum privilégie le plus petit indice en cas d’égalité.

Le dossier results contient le dernier passage, soit 54 fichiers .stwo (15388488 octets) et 54 transcriptions .i32 publiques (10233216 octets). Les transcriptions font partie de la vérification. Le binaire Rust seul ne garantit pas les connexions entre étapes. Aucune agrégation récursive, confidentialité, preuve d’entraînement, vérification Lean complète ou validation sur chaîne de cette v4. Prototype non audité.

Six tests de rejet ont été exécutés avec un contrôle positif. Ils couvrent taille FRI altérée, coefficient FRI altéré, troncature, substitution de position, mauvais premier caractère et cache modifié. Une première version acceptait un bit modifié dans la taille logique sérialisée du polynôme FRI final. Le vérificateur livré contrôle les huit coefficients et la taille logique attendue. Les mesures publiées ont été refaites après ce correctif.

## Reproduire sur Linux x86-64

Utiliser une copie extraite du ZIP, rustup, Python 3 avec NumPy, Node 22 et les outils de compilation usuels. Vérifier les fichiers avant compilation. Exécuter uniquement sur des entrées de confiance, sans optimisation Python -O.

```sh
sha256sum -c SHA256SUMS
export RAYON_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export RUSTFLAGS="-C target-cpu=native"
rustup toolchain install nightly-2026-01-15 --profile minimal
cargo +nightly-2026-01-15 build --locked --release
python3 -B audit.py
node check.mjs
python3 -B -c 'import bench; print(bench.negative())'
```

Pour refaire les mesures dans une deuxième copie, lancer `python3 -B serial.py >serial.json` puis `python3 -B bench.py bench`. Ces commandes remplacent les résultats. report.json contient les temps bruts en nanosecondes, les scores et les engagements. check.mjs compare ce rapport avec le décodeur du site. La vérification cryptographique est celle de audit.py.
