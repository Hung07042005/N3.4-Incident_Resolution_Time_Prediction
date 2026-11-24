"""TASK-1 UI boundary for APIs being delivered by Backend (no SQL writes)."""
from importlib import import_module
from src import prediction_service
from dashboard import prediction_adapter


def backlog_predictor():
    try:
        module = import_module('src.backlog_prediction_service')
    except ModuleNotFoundError as exc:
        if exc.name == 'src.backlog_prediction_service':
            return None
        raise
    return getattr(module, 'predict_missing_backlog', None)


def prepare_missing(state, db_path):
    """Once per DB/session; refresh explicitly retries. Never invoked by Demo."""
    key = str(db_path)
    if state.get('backlog_prepared_for') == key:
        return state.get('backlog_preparation')
    function = backlog_predictor()
    if not callable(function):
        return None
    summary = function(db_path=db_path)
    required = ('total_active', 'already_predicted', 'predicted_count', 'failed_count', 'errors')
    if not isinstance(summary, dict) or any(k not in summary for k in required):
        raise ValueError('Kết quả chuẩn bị backlog không đúng contract.')
    state['backlog_prepared_for'] = key
    state['backlog_preparation'] = summary
    return summary


def attach_intervals(rows, *, demo=False):
    """Use calibrated backend intervals only; never turn a point into a fake band."""
    if demo:
        return [dict(row) for row in rows]
    function = getattr(prediction_adapter, 'interval_from_ttr', None)
    if not callable(function):
        return [dict(row) for row in rows]
    result = []
    from dashboard.results import validate_prediction
    for row in rows:
        item = dict(row)
        ttr = row.get('predicted_ttr_hours')
        if ttr is not None:
            try:
                band = validate_prediction(function(ttr))
                if band['ttr_hours'] != ttr:
                    raise ValueError('Khoảng không thuộc TTR hiện tại.')
                item.update({k: band.get(k) for k in ('lower_hours', 'upper_hours', 'interval_method')})
                item.pop('interval_error', None)
            except Exception:
                for k in ('lower_hours', 'upper_hours', 'interval_method'):
                    item.pop(k, None)
                item['interval_error'] = True
        result.append(item)
    return result


def pending_apis():
    missing = []
    if not callable(backlog_predictor()): missing.append('predict_missing_backlog')
    for name in ('rank_backlog', 'get_ranked_backlog'):
        if not callable(getattr(prediction_service, name, None)): missing.append(name)
    if not callable(getattr(prediction_adapter, 'interval_from_ttr', None)): missing.append('interval_from_ttr')
    return missing
