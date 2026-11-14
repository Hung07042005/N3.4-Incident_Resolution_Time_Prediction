from pathlib import Path
import json, sys
import pandas as pd

# Paths
root = Path(__file__).resolve().parent.parent
data_path = root / 'data' / 'N34_Encoded_Dataset.csv'

# Load dataset
try:
    df = pd.read_csv(data_path)
except Exception as e:
    print(json.dumps({'error': f'Failed to read CSV: {e}'}))
    sys.exit(1)

# Helper reports
reports = {}

# 1. Nulls
null_counts = df.isnull().sum()
null_percent = (null_counts / len(df) * 100).round(2)
reports['nulls'] = pd.DataFrame({'null_count': null_counts, 'null_percent': null_percent}).to_dict(orient='index')

# 2. Duplicates on ticket_id (assume column name)
key = 'ticket_id' if 'ticket_id' in df.columns else None
if key:
    dup_mask = df.duplicated(subset=[key])
    dup_rows = df[dup_mask]
    reports['duplicates'] = {'count': int(dup_rows.shape[0]), 'sample': dup_rows.head().to_dict(orient='records')}
else:
    reports['duplicates'] = {'error': 'ticket_id column not found'}

# 3. Time logic (resolved_at >= open_time)
if {'resolved_at', 'open_time'}.issubset(df.columns):
    df['resolved_at'] = pd.to_datetime(df['resolved_at'], errors='coerce')
    df['open_time'] = pd.to_datetime(df['open_time'], errors='coerce')
    invalid_time = df[df['resolved_at'] < df['open_time']]
    reports['invalid_time'] = {'count': int(invalid_time.shape[0]), 'sample': invalid_time.head().to_dict(orient='records')}
else:
    reports['invalid_time'] = {'error': 'required columns missing'}

# 4. Categorical domain checks
categorical_rules = {
    'Priority': {'valid': {'P1','P2','P3','P4'}},
    'Region': {'valid': {'Bắc','Trung','Nam'}},
    'Network_Layer': {'valid': None},
    'Service_Type': {'valid': None},
}
for col, rule in categorical_rules.items():
    if col in df.columns and rule['valid'] is not None:
        invalid = df[~df[col].isin(rule['valid'])]
        reports[col] = {'invalid_count': int(invalid.shape[0]), 'sample': invalid.head().to_dict(orient='records')}
    elif col not in df.columns:
        reports[col] = {'error': 'column missing'}

# 5. Numeric constraints
numeric_constraints = {
    'target_ttr_hours': lambda s: s > 0,
    'affected_customers_est_at_open': lambda s: s >= 0,
    'distance_to_site_km_est_at_open': lambda s: s >= 0,
}
for col, cond in numeric_constraints.items():
    if col in df.columns:
        bad = df[~cond(df[col])]
        reports[col] = {'invalid_count': int(bad.shape[0]), 'sample': bad.head().to_dict(orient='records')}
    else:
        reports[col] = {'error': 'column missing'}

# 6. Outlier detection (IQR) for numeric cols
numeric_cols = ['target_ttr_hours','distance_to_site_km_est_at_open','affected_customers_est_at_open']
outlier_summary = {}
for col in numeric_cols:
    if col in df.columns:
        series = df[col].dropna()
        q1 = series.quantile(0.25)
        q3 = series.quantile(0.75)
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        out = series[(series < lower) | (series > upper)]
        outlier_summary[col] = int(out.shape[0])
    else:
        outlier_summary[col] = None
reports['outliers_iqr'] = outlier_summary

# 7. Data leakage columns (should be excluded from features)
leakage_cols = ['duration_hours','incident_status','predicted_ttr_hours']
reports['leakage_columns'] = leakage_cols

# 8. Chronological split sizes
if 'open_time' in df.columns:
    df['open_time'] = pd.to_datetime(df['open_time'], errors='coerce')
    df = df.sort_values('open_time')
    n = len(df)
    train_end = int(0.70 * n)
    valid_end = int(0.85 * n)
    reports['split'] = {
        'train': train_end,
        'validation': valid_end - train_end,
        'test': n - valid_end,
        'total': n
    }
else:
    reports['split'] = {'error': 'open_time column missing'}

print(json.dumps(reports, ensure_ascii=False, indent=2))

