# Ordinal severity models: Sringeri

Exploratory (not a pre-declared primary result). Target: proxy classes Healthy < Stressed < Suspected YLD (NDRE change).

Class counts: Healthy 64, Stressed 29, Suspected YLD 2.

Only 2 points carry the top class, so in practice the models separate Healthy from Stressed; the top threshold falls back to the training share whenever a fold has fewer than 2 such points. The models are ready for field severity (0-4, Phase B schema), which is what they are for.

Same spatial folds, repeats and preprocessing (impute, correlation filter, 8 RF-selected features) as the published binary classifiers.

| Model | QWK | MAE (classes) | Spearman (expected severity) | Binary kappa | Binary recall at risk |
|---|---:|---:|---:|---:|---:|
| Frank-Hall RF | 0.198 ± 0.097 | 0.368 | +0.130 | 0.253 | 0.581 |
| Ordinal logistic | 0.040 ± 0.037 | 0.364 | +0.137 | 0.059 | 0.142 |
| Nominal RF (reference) | 0.100 ± 0.082 | 0.486 | -0.024 | 0.163 | 0.619 |
| Published binary RF (reference) | | | | 0.224 | 0.594 |

Mean ± SD over repeats. Binary metrics: at risk = class >= 1 (Stressed or worse), from the ordinal predictions.

## Files

- confusion figure: `figures/ordinal_confusion.png`
- severity map: `maps/map_22_predicted_severity.png`
- tables: `tables/ordinal_summary.csv`, `ordinal_per_repeat.csv`, `ordinal_oof.csv`
