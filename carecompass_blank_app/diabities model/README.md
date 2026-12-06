# Trained diabetes clustering models

Portable model assets for all 11 specialists. This folder supplies model data for later app integration.

## Files

- models.json: specialist-to-file index, selected k values, versions and SHA-256 checksums.
- *_model.json: fitted training centroids, exact feature order, fixed scaling factors, frozen input mappings and required model metadata.
- master_codebook.json: the exact shared codebook referenced by the model hashes. Use models.json for package filenames; dataset paths in the codebook refer to the training repository.

| Specialist | File | k |
| --- | --- | ---: |
| Primary Care Doctor | primary_care_doctor_model.json | 4 |
| Endocrinologist | endocrinologist_model.json | 4 |
| Registered Dietitian | registered_dietitian_model.json | 7 |
| Optometrist | optometrist_model.json | 7 |
| Podiatrist | podiatrist_model.json | 6 |
| Audiologist | audiologist_model.json | 4 |
| Dentist | dentist_model.json | 4 |
| Neurologist | neurologist_model.json | 6 |
| Nephrologist | nephrologist_model.json | 6 |
| Dermatologist | dermatologist_model.json | 4 |
| Physical Trainer | physical_trainer_model.json | 8 |

## Prediction contract

1. Prepare each model's input_fields using its frozen encoding_fields. The codebook documents age/BMI bands, diabetes duration, food-frequency flags and the other question definitions. Keep the Endocrinologist ordinal_code_overrides.
2. Require every selected input. Unknown/Not sure and unrepresented sex answers remain missing; these models currently reject incomplete input. Endocrinologist supports ages 20-79; the other ten support age 20+.
3. Arrange the coded numbers in feature_order, then multiply each coordinate by its scaling_multipliers value.
4. Compare the resulting vector with every row of centroids_scaled using squared Euclidean distance. Return the nearest row's zero-based index plus cluster_id_offset (currently 1). Choose the first row on an exact tie. Square-root the minimum squared distance if a distance is needed.

The JSON files are sufficient for inference without joblib or scikit-learn. Centroids, scaling, encodings and cluster numbering are preserved from the fitted source models. Training data, charts, test users and training-only metadata are excluded.

Cluster IDs are specific to each specialist. They do not define a common risk ranking or a referral score.

## Later integration

The existing frontend, backend routes, demo model and Dockerfile are unchanged. The current Dockerfile explicitly copies selected app files; copy this folder into the image when wiring these models into the backend later.

Source: FrankZhao111/App-Model-Train at bb3c4d485141bf4e642ef48efa96c5aa891f741c.
