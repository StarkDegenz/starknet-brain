# D-S V9 · Contrôle du 16 décembre 2026

Les deux preuves V9 du prompt `Scalable` sont enregistrées sur Starknet Sepolia. Les 38 transactions sont SUCCEEDED et ACCEPTED_ON_L1 sur les deux nœuds. Ce dernier statut concerne le règlement de Sepolia. Aucune vérification d’inférence sur mainnet n’est revendiquée.

## Vérifications

- https://starknet-sepolia-rpc.publicnode.com au bloc 19730124 (0x66882ff772b378d40bdbd749383aea631d57fcf41a3eb4e005142719b1f8a34)
- https://api.zan.top/public/starknet-sepolia/rpc/v0_10 au bloc 19730120 (0x51a2f103a392461af9ff0d3b352e1232f9aaae42e8d07faf5b09530c3394312)
- Même classe de contrat et mêmes bibliothèques aux 38 fins de bloc et au bloc de contrôle PublicNode. Registre consulté aux deux blocs finaux et aux blocs récents des deux nœuds.
- Rejeu du planificateur Cairo avec Scarb 2.22.0 et le vérificateur e7da47cecf34df7916987b57572b29c330c48c72. Les 38 appels générés sont identiques aux plans archivés. Les deux RPC confirment les paramètres des appels et les événements finaux.
- Les deux empreintes Poseidon ont été recalculées séparément. Les entrées, scores, métadonnées et fichiers D-S correspondent au kit Lean Phase 8.
- Lecture mainnet au bloc 19593467 avec contrôle des classes, de la racine Poseidon, du décodeur et des fichiers. Les 836 736 octets de poids int8 correspondent exactement.
- [Kit public vérifié](https://github.com/StarkDegenz/starknet-brain/tree/0901749d880e6707e1c725644d1a33c17d1a2cbc/verification/d-s-v9/) · SHA-256 du ZIP `bc124ed44c49e4caa85afa721084c7697ed085b7f3995de7da1148a987755e54`
- SHA-256 du conteneur D-S `8167d0e231a73f58917211db19f7774bbe1378f5be48e081adecd0eb5c8521f1`
- Identifiant du circuit `f1f54977902b26cf644e7b2eeb31f8f1c81184a245eafa27de64d83784dc9a28`
- Contrat Sepolia `0x04413ada53a14c9b832eb7e0d6fe88f1a30b700c4b46baf38f31cc2ada397e55`

## 32 caractères générés

Texte complet, casse conservée

    Scalable Transparent ARgument of Knowled

- 19 appels et 28649 éléments de calldata, pour 47.640514093387664384 STRK de test.
- 4 992 scores recalculés, dont 4096 pour les décisions actives.
- Fact `0x31b3535b4ff20b447308196a588f1049772426707b48c5a821650b5bae9aab0`
- [Transaction finale](https://sepolia.voyager.online/tx/0x4c88bc25caf5461a51af0cd2e1163a92dad240f0d7df8cb3c91e8d0fddffef2)

## 16 caractères générés

Texte complet, casse conservée

    Scalable Transparent ARg

- 19 appels et 28547 éléments de calldata, pour 47.460182479702046432 STRK de test.
- 4 992 scores recalculés, dont 2048 pour les décisions actives.
- Fact `0x28a38443b327dfe99efe50738c63c4bb264f454883f4b0672e4ec13cd4fb89e`
- [Transaction finale](https://sepolia.voyager.online/tx/0xe39c520b48f1bdcdc5886623ce85de957ff9dd85e6307738a1c5a2460659ef)

## Limites

Un même prompt, deux longueurs. La correspondance avec D-S repose sur le circuit identifié et les relectures concrètes. Le registre confirme les faits du circuit. La preuve universelle d’équivalence, un audit externe et la reproduction des classes déployées à partir des sources restent hors de ce contrôle. Aucun nouvel entraînement, déploiement, paiement ou envoi de transaction.
