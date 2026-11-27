# VLSP2018 Restaurant ABSA — verified data source

Public mirror: https://huggingface.co/datasets/visolex/VLSP2018-ABSA-Restaurant/resolve/63f952ad797c48ca27058ca0da009b9e453727b2/VLSP2018-ABSA-Restaurant.csv

Not claimed as official distribution. Every split was verified against the original ds4v repository at commit 4f75c638f1885ccf899b5515adef89da54a119a4 using a multiset of NFC/whitespace-normalized review text and all twelve aspect labels. Only the mirror raw CSV is stored; original verification downloads were held in memory.

SHA256: `774ad3abe6332469829947dff668bbf7f051d88a2514cc678e995307fe4ceb29`

Rows: 4751. Original split membership: train 2961; dev 1290; test 500. No random resplit. Original notebook reports 38 duplicate texts between train/dev, preserved and disclosed.

States: 0=not_mentioned, 1=positive, 2=negative, 3=neutral.

Aspects:

- AMBIENCE#GENERAL
- DRINKS#PRICES
- DRINKS#QUALITY
- DRINKS#STYLE&OPTIONS
- FOOD#PRICES
- FOOD#QUALITY
- FOOD#STYLE&OPTIONS
- LOCATION#GENERAL
- RESTAURANT#GENERAL
- RESTAURANT#MISCELLANEOUS
- RESTAURANT#PRICES
- SERVICE#GENERAL

Exact source columns, download timestamp, pinned mirror revision, original CSV hashes and verification method are in data/experiments/vlsp2018_restaurant/raw/dataset_manifest.json. Frozen ordered membership hashes are in experiments/vlsp2018_absa/frozen/split_manifest.json. The current continuation reused these files without modifying them.
