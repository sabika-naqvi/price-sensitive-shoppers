import numpy as np
import pandas as pd

from pss.response_model import CUTOFF, split, time_folds, top_k


def offers():
    return pd.DataFrame({
        "campaign_id": ["early", "train", "overlaps", "test", "cut_short"],
        "start_date": ["2016-12-06", "2017-05-08", "2017-09-04", "2017-10-30", "2017-12-28"],
        "end_date": ["2017-02-05", "2017-06-25", "2017-11-08", "2017-12-24", "2018-02-04"],
    })


def test_split_keeps_training_before_testing():
    train, test = split(offers())
    assert train.campaign_id.tolist() == ["train"]
    assert test.campaign_id.tolist() == ["test"]
    assert pd.to_datetime(train.end_date).max() < CUTOFF <= pd.to_datetime(test.start_date).min()


def test_folds_only_look_backwards():
    starts = pd.date_range("2017-02-08", "2017-08-08", freq="7D")
    train = pd.DataFrame({"start_date": starts})
    for fit_idx, val_idx in time_folds(train):
        assert starts[fit_idx].max() < starts[val_idx].min()


def test_top_k_counts():
    y, p = np.array([1, 0, 1, 0, 0, 0, 0, 0, 0, 0]), np.linspace(1, 0, 10)
    result = top_k(y, p, 0.2)
    assert result["precision"] == 0.5
    assert result["lift"] == 2.5
    assert result["share_of_redeemers_reached"] == 0.5
