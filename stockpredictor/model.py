"""Gradient boosted trees for the price ranges and the odds of doubling."""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from .dates import HORIZONS

TREES = dict(max_iter=150, learning_rate=0.05, max_leaf_nodes=8,
             min_samples_leaf=40, l2_regularization=1.0, early_stopping=False)
MIN_ROWS = 300
# For a typed-in stock, its own past was the better teacher this far ahead, and the
# whole group was for the day and week (compared on 6 stocks, before 2025-12-22).
OWN_PAST = ("month", "year")


def inputs(table):
    ends = {f"{h}_end" for h in HORIZONS} | {f"{h}_move" for h in HORIZONS}
    return [c for c in table.columns if c not in ends | {"date", "ticker", "doubled"}]


def split_by_time(rows, end_column, share=0.75):
    """Older rows to learn from, newer rows to check on. A row whose answer came
    after the cut is in neither, so the check stays honest."""
    days = np.sort(rows["date"].unique())
    cut = pd.Timestamp(days[int(len(days) * share)])
    return rows[rows[end_column] <= cut], rows[rows["date"] > cut]


def _logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p)).reshape(-1, 1)


@dataclass
class Model:
    settings: object
    date: pd.Timestamp
    checks: dict = field(default_factory=dict)

    def fit(self, table):
        self.columns = inputs(table)
        self.ranges = {h: self._fit_range(table, h) for h in HORIZONS}
        self._fit_odds(table)
        return self

    # Every training set passes through here.
    def _known(self, table, answer, end_column):
        rows = table[table[answer].notna()]
        if (rows[end_column] > self.date).any():
            raise AssertionError("a training answer is later than the chosen date")
        if len(rows) < MIN_ROWS:
            raise ValueError(f"only {len(rows)} past days to learn {answer} from")
        return rows

    def _range_models(self, rows, answer):
        tail = (1 - self.settings.range_width) / 2
        return [HistGradientBoostingRegressor(
                    loss="quantile", quantile=q, random_state=self.settings.seed, **TREES,
                ).fit(rows[self.columns], rows[answer]) for q in (tail, 0.5, 1 - tail)]

    def _fit_range(self, table, horizon):
        answer, end = f"{horizon}_move", f"{horizon}_end"
        rows = self._known(table, answer, end)
        one = self.settings.only
        own = rows[rows["ticker"] == one]
        if horizon in OWN_PAST and len(own) >= MIN_ROWS:
            rows = own
        old, new = split_by_time(rows, end)
        if (new["ticker"] == one).sum() >= 50:  # check the range on the stock it is for
            new = new[new["ticker"] == one]
        margin, held = 0.0, None
        if len(old) >= MIN_ROWS and len(new) >= 50:
            low, _, high = self._predict_range(self._range_models(old, answer), new)
            truth = new[answer].to_numpy()
            held = float(np.mean((truth >= low) & (truth <= high)))
            miss = np.maximum(low - truth, truth - high)
            # Widen the range until it would have held often enough on the newer rows.
            margin = max(0.0, float(np.quantile(miss, self.settings.range_width)))
        self.checks[horizon] = {"rows": len(rows), "held_before_widening": held}
        return self._range_models(rows, answer), margin

    def _predict_range(self, models, rows):
        guesses = np.sort([m.predict(rows[self.columns]) for m in models], axis=0)
        return guesses[0], guesses[1], guesses[2]

    def _classifier(self, rows):
        return HistGradientBoostingClassifier(random_state=self.settings.seed, **TREES).fit(
            rows[self.columns], rows["doubled"].astype(int))

    def _fit_odds(self, table):
        rows = self._known(table, "doubled", "day_end")
        check = {"rows": len(rows), "doubled": int(rows["doubled"].sum())}
        self.slope, self.shift, self.scale = 1.0, 0.0, 1.0
        self.classifier = None
        if check["doubled"] >= 10:
            old, new = split_by_time(rows, "day_end")
            hits = int(new["doubled"].sum())
            if old["doubled"].sum() >= 5 and hits >= 5:
                guess = self._classifier(old).predict_proba(new[self.columns])[:, 1]
                truth = new["doubled"].astype(int)
                check.update(newer_rows=len(new), newer_doubled=hits,
                             guessed_rate=float(guess.mean()), real_rate=float(truth.mean()),
                             ranking=float(roc_auc_score(truth, guess)))
                fit = LogisticRegression().fit(_logit(guess), truth)
                # A negative slope would turn the ranking upside down on noise.
                if fit.coef_[0, 0] > 0:
                    self.slope, self.shift = float(fit.coef_[0, 0]), float(fit.intercept_[0])
                own = new[new["ticker"] == self.settings.only]
                if len(own) >= 50:
                    # The list is penny stocks. Pull the odds toward how often this
                    # stock really doubled on the newer days, against the guesses.
                    guessed = self._odds(self._classifier(old), own).sum()
                    self.scale = float((own["doubled"].sum() + 1) / (guessed + 1))
                    check["own_scale"] = self.scale
            self.classifier = self._classifier(rows)
        self.base_rate = check["doubled"] / len(rows)
        self.checks["odds"] = check

    def _odds(self, classifier, rows):
        raw = classifier.predict_proba(rows[self.columns])[:, 1]
        z = _logit(raw)[:, 0] * self.slope + self.shift
        return np.minimum(self.scale / (1 + np.exp(-z)), 1.0)

    def predict(self, rows):
        """Odds, and price moves as multiples of the close, for each row."""
        out = pd.DataFrame(index=rows.index)
        if self.classifier is None:
            out["odds"] = self.base_rate
        else:
            out["odds"] = self._odds(self.classifier, rows)
        for horizon, (models, margin) in self.ranges.items():
            low, mid, high = self._predict_range(models, rows)
            out[f"{horizon}_low"] = np.exp(low - margin)
            out[f"{horizon}_mid"] = np.exp(mid)
            out[f"{horizon}_high"] = np.exp(high + margin)
        return out
