# Phase 4.1 | Warehouse classification

VotingEnsemble ranked first by validation weighted ROC-AUC (0.99963). The AutoML run took 13 min 26.32 s within the 15-minute limit. The separate test evaluation took 2 min 54.41 s.

| Split | Observations | Target = 1 | Weighted ROC-AUC | Weighted F1 | Errors |
|---|---:|---:|---:|---:|---:|
| Training | 1,750 | 559 | - | - | - |
| Validation | 375 | 115 | 0.99963 | 0.99467 | 2 |
| Test | 375 | 124 | 0.99965 | 0.98933 | 4 |

The test confusion matrix contained 249 true negatives, 2 false positives, 2 false negatives and 122 true positives. Positive-class F1 was 0.98387. Across the 2,500 observations, 798 (31.92%) were positive. Always predicting false would give 66.93% accuracy on the test split, compared with 98.93% for VotingEnsemble.

## Feature importance and leakage

Current_Stock_Level and Actual_Demand dominated aggregate feature importance, followed at a distance by Stock_Capacity and Order_Fulfillment_Time_sec. A post-hoc check found that Actual_Demand > Current_Stock_Level reproduced the supplied Target on all 2,500 exported rows, including 13 ties labelled false. The three splits matched consecutive time-ordered blocks of history.csv across the ten features and label. The chronological split preserves time order, but the same relationship holds in every period.

This finding establishes exact agreement in the observed sample. The original label-generation process remains unverified. If the decision must precede realised demand, Actual_Demand leaks future information. The results therefore support classification of observed shortages and cannot establish advance forecasting performance. If both quantities are available, the direct comparison made zero errors on this sample. It was checked after reviewing the model and test results. For a future forecasting evaluation, define the prediction time, exclude unavailable measurements including realised demand and any subsequent fulfilment or delay measurements, then evaluate on a fresh later period.

## Reproduce the check

Run `python phase4_mlops/automl/phase4_label_check.py data` from the repository root with history.csv, train.csv, validation.csv and test.csv in that folder. Only Python's standard library is required. Metrics above were transcribed from Azure ML Studio. The script checks the CSV splits and label relationship.

## Recreate the assets in Azure Cloud Shell (Bash)

Run from phase4_mlops/automl with Azure CLI v2 and the ml extension. Skip registration if version 1 already exists. The workspace, cpu-cluster and Gold CSV exports must already exist. Grant the compute and workspace identities Storage Blob Data Reader on gold and enable workspace identity access for Studio preview. Each template refers to the CSVs currently in its split folder. Preserve the original files to reproduce the split.

Set your workspace and storage account names below. For offline preparation, provide SUB_ID directly instead of querying Azure CLI. Generated files go to a temporary directory outside Git.

```bash
export RG=rg-warehouse-analytics
export AML_WS="<your-workspace-name>"
export WAREHOUSE_STORAGE_ACCOUNT="<your-storage-account-name>"
SUB_ID=$(az account show --query id -o tsv)
```

```bash
out=$(mktemp -d) || return 1
sed "s/STORAGE_ACCOUNT/${WAREHOUSE_STORAGE_ACCOUNT:?Set WAREHOUSE_STORAGE_ACCOUNT}/" datastore.yml > "$out/datastore.yml"
for split in train validation test; do
  mkdir -p "$out/$split" &&
  sed "s/SUBSCRIPTION_ID/${SUB_ID:?Set SUB_ID}/;s/WORKSPACE_NAME/${AML_WS:?Set AML_WS}/" "data/$split/MLTable.template" > "$out/$split/MLTable" || break
done
```

For a fresh workspace only, register the datastore and assets in the same shell.

```bash
az ml datastore create -f "$out/datastore.yml" -g "$RG" -w "$AML_WS" --output none &&
for split in train validation test; do
  az ml data create -g "$RG" -w "$AML_WS" --type mltable --path "$out/$split" --name "warehouse_$split" --version 1 || break
done
```

The original experiment ran in Studio. automl.yml is a CLI reconstruction. Running the following command starts a new billable job. It is optional.

```bash
az ml job create -f automl.yml -g "$RG" -w "$AML_WS"
```
