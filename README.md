# Zippto Night Owl

Are late-night orders making or losing money?

Data analysis project for the India AI Open competition.

## Initial findings (before cleaning)
- 340,249 raw order rows; 336,547 unique order IDs.
- legacy_pos timestamps are UTC; app timestamps are IST.
- 1,133 exact duplicates and 2,569 format-variant duplicates.
- City names have 13 spellings for 4 cities.
- Test orders belong to customer C_TEST_QA.

## Reproduce
Place the competition files in data/raw, then run `python src/data_audit.py`.
