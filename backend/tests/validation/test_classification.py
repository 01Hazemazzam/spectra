import numpy as np
import pytest

from spectra.classification import ClassifierSpec, example, extract_features, train_classifier

pytestmark = pytest.mark.validation


def test_features_ignore_gain_and_phase():
    spec = ClassifierSpec()
    x = example("16qam", 20, spec, np.random.default_rng(0))
    a = extract_features(x, spec.sps, spec.rolloff)
    b = extract_features(7.3 * np.exp(2j) * x, spec.sps, spec.rolloff)
    np.testing.assert_allclose(a, b, rtol=1e-8)


@pytest.mark.slow
def test_classifier_accuracy_on_unseen_signals():
    spec = ClassifierSpec(esn0_db=[5.0, 15.0, 25.0], train_per_class=30, test_per_class=20)
    model, report = train_classifier(spec)
    assert report.confusion.sum() == report.test_signals == 9 * 3 * 20
    by_level = dict(report.accuracy_by_esn0)
    print(report)
    assert by_level[25.0] > 0.95 and by_level[15.0] > 0.9
    votes = model.classify(example("2fsk", 20, spec, np.random.default_rng(99)))
    assert max(votes, key=votes.get) == "2fsk" and sum(votes.values()) == pytest.approx(1)
    assert train_classifier(spec)[1].accuracy == report.accuracy  # reproducible
