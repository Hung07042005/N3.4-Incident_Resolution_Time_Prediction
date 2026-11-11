"""SCRUM-31: chronological 70/15/15 split from full time-feature dataset.
Usage: python N34_SCRUM31_split_data.py INPUT_CSV FEATURE_SELECTION_METADATA_JSON OUTPUT_DIR
This is a raw chronological split. It does not fit encoders or select features using validation/test.
"""
import json
import sys
from pathlib import Path
import pandas as pd


def main(source, metadata_path, outdir):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(source)
    meta = json.loads(Path(metadata_path).read_text(encoding='utf-8-sig'))
    features = meta['selected_features']
    needed = ['ticket_id','open_time','resolved_at',meta['target']] + features
    missing = sorted(set(needed) - set(df.columns))
    if missing:
        raise ValueError(f'Missing columns: {missing}')
    if df.ticket_id.isna().any() or df.ticket_id.duplicated().any():
        raise ValueError('ticket_id missing or duplicated')
    df['_opened'] = pd.to_datetime(df.open_time, errors='raise')
    df['_resolved'] = pd.to_datetime(df.resolved_at, errors='raise')
    if (df._resolved < df._opened).any():
        raise ValueError('resolved_at earlier than open_time')
    df = df.sort_values(['_opened','ticket_id'], kind='stable').reset_index(drop=True)
    n = len(df)
    train_end = round(n*.70)
    val_end = round(n*.85)
    splits = {'Train':df.iloc[:train_end].copy(), 'Validation':df.iloc[train_end:val_end].copy(), 'Test':df.iloc[val_end:].copy()}
    val_start = splits['Validation']['_opened'].min()
    test_start = splits['Test']['_opened'].min()
    export_cols = ['ticket_id','open_time','resolved_at'] + features + [meta['target']]
    for name, part in splits.items():
        part[export_cols].to_csv(outdir / f'N34_{name}_Set.csv', index=False, encoding='utf-8-sig')
    audit = df[['ticket_id','open_time','resolved_at']].copy()
    audit['split'] = ['Train']*len(splits['Train'])+['Validation']*len(splits['Validation'])+['Test']*len(splits['Test'])
    audit['label_available_at_validation_start'] = audit['resolved_at'].map(pd.to_datetime).le(val_start)
    audit['label_available_at_test_start'] = audit['resolved_at'].map(pd.to_datetime).le(test_start)
    audit.to_csv(outdir/'N34_SCRUM31_split_audit.csv',index=False,encoding='utf-8-sig')
    report = {
        'source':Path(source).name,'total_rows':n,
        'selected_features':features,'target':meta['target'],
        'split_strategy':'chronological by open_time, ticket_id tie breaker',
        'counts':{name:len(part) for name,part in splits.items()},
        'ranges':{name:{'first_open_time':part.open_time.iloc[0],'last_open_time':part.open_time.iloc[-1]} for name,part in splits.items()},
        'validation_start':str(val_start),'test_start':str(test_start),
        'train_labels_unavailable_at_validation_start':int((splits['Train']['_resolved']>val_start).sum()),
        'validation_labels_unavailable_at_test_start':int((splits['Validation']['_resolved']>test_start).sum()),
        'train_labels_unavailable_at_test_start':int((splits['Train']['_resolved']>test_start).sum()),
        'notes':[
            'All records retained; rows with unavailable labels at cutoffs are flagged, not removed.',
            'For a fixed-time model trained at Validation start, exclude Train tickets unresolved at that time or use a censoring-aware method.',
            'For a fixed-time model evaluated at Test start, exclude Validation tickets unresolved at that time from any fitting/tuning that requires their target.',
            'Feature selection metadata includes 15 columns; hour and weekday are not included.',
            'These files contain raw categorical features, not fully numeric encoded matrices; fit encoding on Train only and transform Validation/Test.',
            'The old data_split 80/20 was ignored; this is a new 70/15/15 chronological split.'
        ]
    }
    (outdir/'N34_SCRUM31_split_report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    with (outdir/'N34_SCRUM31_split_report.txt').open('w',encoding='utf-8') as f:
        f.write('SCRUM-31 – Chronological Train / Validation / Test split\n')
        f.write(f'Source: {report["source"]}; total {n} rows\n')
        for name,part in splits.items():
            f.write(f'{name}: {len(part)} rows, {part.open_time.iloc[0]} to {part.open_time.iloc[-1]}\n')
        f.write(f'Validation starts: {val_start}; Test starts: {test_start}\n')
        f.write(f'Train labels unavailable at validation start: {report["train_labels_unavailable_at_validation_start"]}\n')
        f.write(f'Validation labels unavailable at test start: {report["validation_labels_unavailable_at_test_start"]}\n')
        f.write('Selected feature count: 15; target: target_ttr_hours\n')
        for note in report['notes']: f.write('- '+note+'\n')
    return report

if __name__ == '__main__':
    if len(sys.argv)!=4:
        raise SystemExit('Usage: python N34_SCRUM31_split_data.py input.csv metadata.json output_dir')
    print(json.dumps(main(*sys.argv[1:]),ensure_ascii=False,indent=2))
