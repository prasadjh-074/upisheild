# Legacy baseline under the same experimental threshold rule

| Scorer | Validation AP | Validation precision | Validation recall | Historical test AP | Test precision | Test recall | Test F1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Frozen v1 | 0.109412 | 17.59% | 21.70% | 0.032730 | 6.08% | 15.08% | 8.67% |
| lgb_original | 0.465966 | 64.54% | 43.03% | 0.553963 | 66.89% | 50.47% | 57.53% |

Both use validation maximum F1 with minimum 50 candidates, fixed original split populations and no test-based threshold tuning. V1 was scored after the Phase4 selection lock and was not a new fitted selection candidate. This comparison separates threshold-objective changes from ranking differences; the pipelines still differ in feature generation, raw context and training. The original saved v1 threshold remains untouched.
