"""Input contract for the retrospective DEN departure-delay model."""

import pandas as pd
import numpy as np
from sklearn.base import BaseEstimator, RegressorMixin

SOURCE_FIELDS = ("airline", "destination", "distance_miles", "flight_date", "scheduled_departure_hhmm")
CATEGORICAL = ("airline", "destination")
NUMERIC = ("distance_miles", "scheduled_hour", "scheduled_minute", "day_of_week", "month")
FEATURES = CATEGORICAL + NUMERIC


def make_features(rows: pd.DataFrame) -> pd.DataFrame:
    """Project only scheduled fields. Calendar features follow BTS service date."""
    raw = rows.loc[:, list(SOURCE_FIELDS)]
    service_date = pd.to_datetime(raw.flight_date)
    hhmm = pd.to_numeric(raw.scheduled_departure_hhmm)
    if not ((hhmm.between(0, 2359) & (hhmm % 100 < 60) & (hhmm % 1 == 0)) | (hhmm == 2400)).all():
        raise ValueError("Invalid scheduled HHMM")
    return raw.loc[:, ["airline", "destination", "distance_miles"]].assign(
        scheduled_hour=(hhmm // 100 % 24).astype(int),
        scheduled_minute=(hhmm % 100).astype(int),
        day_of_week=service_date.dt.dayofweek,
        month=service_date.dt.month,
    ).loc[:, list(FEATURES)]


class HourMedian(RegressorMixin, BaseEstimator):
    """July hour medians with a global fallback for hours absent during fit."""

    def fit(self, X, y):
        self.global_median_ = float(np.median(y))
        self.by_hour_ = X.assign(target=np.asarray(y)).groupby("scheduled_hour").target.median()
        return self

    def predict(self, X):
        return X.scheduled_hour.map(self.by_hour_).fillna(self.global_median_).to_numpy()
