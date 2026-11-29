# Frozen historical predictions

`batch_predictions.csv.gz` is a lossless compressed copy of the verified Random Forest batch with 4,404 customer scores and SHAP explanations across July, August, and September 2011. It is derived from Daqing Chen's *Online Retail II* dataset, available under CC BY 4.0. [UCI dataset and attribution](https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii)

The manifest records the SHA-256 of the original CSV bytes and frozen model artifact. Bootstrap checks the decompressed CSV against that manifest before using the model checksum as the scoring-run version. The Docker build uses only this bundle. The model binary, original workbook and offline evaluation remain separate. [Frozen model evaluation](../docs/ml/retail-behavior-churn.md)
