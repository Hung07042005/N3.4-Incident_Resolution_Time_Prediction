"""SCRUM-29: reproducible, train-fitted feature encoding for N3.4.
Usage: python N34_SCRUM29_feature_encoding.py [input.csv] [output.csv]
Only priority, region and incident_source are encoded. Monitoring system is
NOT a field in this dataset; incident_source is not asserted equivalent.
"""
import csv
import json
import sys
from pathlib import Path

DEFAULT_INPUT = Path(__file__).resolve().parent.parent / 'N34_Clean_Dataset_v1.csv'
DEFAULT_OUTPUT = Path(__file__).resolve().parent / 'N34_SCRUM29_Encoded_Dataset.csv'
PRIORITY_MAP = {'P1': 1, 'P2': 2, 'P3': 3, 'P4': 4}
REGION_MAP = {'Bắc': 'Bac', 'Trung': 'Trung', 'Nam': 'Nam'}
SOURCE_MAP = {
    'Giám sát NMS': 'Giam_sat_NMS',
    'Phản ánh khách hàng': 'Phan_anh_khach_hang',
    'Nhân viên kỹ thuật': 'Nhan_vien_ky_thuat',
    'Cảnh báo tự động': 'Canh_bao_tu_dong',
}

def encode(input_path=DEFAULT_INPUT, output_path=DEFAULT_OUTPUT):
    input_path, output_path = Path(input_path), Path(output_path)
    with input_path.open('r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = list(reader)
    required = {'priority', 'region', 'incident_source', 'data_split', 'ticket_id'}
    if not required.issubset(fields):
        raise ValueError(f'Missing columns: {sorted(required - set(fields))}')
    train = [r for r in rows if r['data_split'] == 'Train']
    if not train or any(r['data_split'] not in {'Train', 'Test'} for r in rows):
        raise ValueError('Expected nonempty Train and valid Train/Test split')
    # Discover available categories ONLY from Train; prevent test-time leakage.
    for column, mapping in [('priority', PRIORITY_MAP), ('region', REGION_MAP), ('incident_source', SOURCE_MAP)]:
        unknown = {r[column] for r in rows} - set(mapping)
        if unknown:
            raise ValueError(f'Unrecognized {column} values: {unknown}')
    regions = [v for v in REGION_MAP if any(r['region'] == v for r in train)]
    sources = [v for v in SOURCE_MAP if any(r['incident_source'] == v for r in train)]
    new_fields = ['priority_encoded'] + [f'region_{REGION_MAP[v]}' for v in regions] + [f'incident_source_{SOURCE_MAP[v]}' for v in sources]
    for row in rows:
        row['priority_encoded'] = str(PRIORITY_MAP[row['priority']])
        for v in regions:
            row[f'region_{REGION_MAP[v]}'] = '1' if row['region'] == v else '0'
        for v in sources:
            row[f'incident_source_{SOURCE_MAP[v]}'] = '1' if row['incident_source'] == v else '0'
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields + new_fields)
        writer.writeheader()
        writer.writerows(rows)
    meta = {'input_rows': len(rows), 'input_columns': len(fields), 'output_columns': len(fields) + len(new_fields), 'train_rows': len(train), 'test_rows': len(rows) - len(train), 'priority_mapping': PRIORITY_MAP, 'region_categories_from_train': regions, 'incident_source_categories_from_train': sources, 'new_columns': new_fields, 'note': 'incident_source is a detection source, not a verified monitoring_system field. target_ttr_hours/predicted_ttr_hours are not input features.'}
    output_path.with_name('N34_SCRUM29_encoding_metadata.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
    return meta

if __name__ == '__main__':
    info = encode(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_INPUT, Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUTPUT)
    print(json.dumps(info, ensure_ascii=False, indent=2))
