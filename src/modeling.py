"""Small estimators used to package transformed-target XGBoost artifacts."""
from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, RegressorMixin
from xgboost import XGBRegressor


class Log1pXGBRegressor(BaseEstimator, RegressorMixin):
    """Fit XGBoost on log1p(target), but expose predictions in original hours."""

    def __init__(
        self,
        n_estimators=400,
        max_depth=4,
        learning_rate=0.05,
        reg_alpha=0.1,
        reg_lambda=10.0,
        min_child_weight=3,
        gamma=0.0,
        subsample=0.9,
        colsample_bytree=0.9,
        random_state=42,
        n_jobs=-1,
    ):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.learning_rate = learning_rate
        self.reg_alpha = reg_alpha
        self.reg_lambda = reg_lambda
        self.min_child_weight = min_child_weight
        self.gamma = gamma
        self.subsample = subsample
        self.colsample_bytree = colsample_bytree
        self.random_state = random_state
        self.n_jobs = n_jobs

    def _estimator(self):
        return XGBRegressor(
            objective="reg:squarederror",
            n_estimators=self.n_estimators,
            max_depth=self.max_depth,
            learning_rate=self.learning_rate,
            reg_alpha=self.reg_alpha,
            reg_lambda=self.reg_lambda,
            min_child_weight=self.min_child_weight,
            gamma=self.gamma,
            subsample=self.subsample,
            colsample_bytree=self.colsample_bytree,
            random_state=self.random_state,
            n_jobs=self.n_jobs,
            verbosity=0,
        )

    def fit(self, X, y, sample_weight=None):
        y = np.asarray(y, dtype=float)
        if not np.isfinite(y).all() or (y < 0).any():
            raise ValueError("Log1p target must be finite and non-negative")
        self.estimator_ = self._estimator()
        fit_kwargs = {} if sample_weight is None else {"sample_weight": sample_weight}
        self.estimator_.fit(X, np.log1p(y), **fit_kwargs)
        self.missing = getattr(self.estimator_, "missing", np.nan)
        return self

    def predict(self, X):
        if not hasattr(self.estimator_, "predict"):
            raise RuntimeError("Log1pXGBRegressor is not fitted")
        log_prediction = np.asarray(self.estimator_.predict(X), dtype=float)
        return np.maximum(np.expm1(log_prediction), 0.0)

    def predict_log1p(self, X):
        if not hasattr(self.estimator_, "predict"):
            raise RuntimeError("Log1pXGBRegressor is not fitted")
        return np.asarray(self.estimator_.predict(X), dtype=float)

    def get_booster(self):
        return self.estimator_.get_booster()

    def get_xgb_params(self):
        return self.estimator_.get_xgb_params()
