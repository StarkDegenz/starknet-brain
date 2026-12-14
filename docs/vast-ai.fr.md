# Starknet Brain · Choisir une machine sur Vast.ai

**Décision à prendre maintenant — repérer une offre, attendre avant de louer.** Le [programme actuel](../model/train.py#L147) exige une version CPU de PyTorch. Louer un GPU avant l’adaptation à CUDA ferait démarrer la facturation sans permettre l’entraînement.

## Filtres proposés

Dans [Create](https://cloud.vast.ai/create), choisir **On-Demand**, **Verified**, une seule carte. Régler le disque avant de comparer les prix. Ouvrir le détail du tarif pour lire le coût du trafic. [Vast.ai décrit ici les champs de la fiche](https://docs.vast.ai/guides/instances/choosing/find-and-rent).

| Choix | Carte | Plafond proposé, disque actif inclus |
|---|---|---:|
| Premier essai de vitesse | 1 × RTX 4090, 24 Go | 0,50 $/h |
| Priorité au budget | 1 × RTX 3090, 24 Go | 0,26 $/h |

**UNVERIFIED · Préférences à tester.** À prix proche, privilégier une fiabilité d’au moins 99 %, 8 vCPU alloués, 32 Go de RAM, 40 Go de SSD et une durée maximale qui couvre la campagne. Vérifier la compatibilité du pilote avec la version de PyTorch retenue. Ces seuils sont des critères de recherche proposés. Aucune offre individuelle ni durée GPU n’a été validée.

Reporter le GPU, la RAM, le processeur alloué, le pilote, la fiabilité, la durée maximale, les tarifs du trafic et du disque. Masquer les identifiants du compte. Préférer une instance [à la demande](https://docs.vast.ai/guides/instances/pricing) tant que la reprise d’une interruption n’est pas validée.

## Comment décider après le portage CUDA

1. **Avant location**, préparer la version CUDA et les dépendances, puis définir une limite de temps et de coût. Préserver le [run CPU interrompu](../evidence/b/interrupted/summary.json) séparément.
2. **Après autorisation**, chronométrer D-S et PKM-T sur des données synthétiques, en entraînement classique puis avec quantification simulée. Mesurer aussi la mémoire, les sauvegardes et la parité avec le [décodeur entier](../model/INTEGER.md). Un GPU plus cher ne se justifie que si les mesures le confirment.
3. **Calculer le coût complet** avec la préparation, les six essais sur le même matériel, les évaluations, la copie des résultats, le trafic et une éventuelle reprise. Le [budget CPU](../model/COST-B.md) ne prédit pas la vitesse CUDA. Obtenir l’accord du propriétaire avant tout entraînement sur le papier.
4. **Garder les tests fermés** jusqu’au classement et au verrouillage des six exports. Laisser les données privées et les accès personnels hors de l’instance. Les [hôtes peuvent accéder aux fichiers](https://docs.vast.ai/guides/instances/manage-instances). Le [stockage reste facturé après arrêt](https://docs.vast.ai/guides/reference/billing). Vérifier les copies et convenir de la fin de location avec le propriétaire.
