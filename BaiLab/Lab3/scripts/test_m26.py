import numpy as np
import pytest

from m26 import compare


def test_matrix_requires_provenance_and_corrects_white_too():
    signals = {"tam_trang": np.array([100,100,100]), "leaf": np.array([40,30,80])}
    assert set(compare(signals)) == {"before"}
    params = dict(filter="RGN", order=["red","green","nir"], source="synthetic test only",
                  matrix=[[1,0,-.25],[0,1,0],[0,0,1]])
    result = compare(signals, params)
    assert result["before"]["leaf"]["ndvi"] == pytest.approx(1/3)
    assert result["after"]["leaf"]["red"] == pytest.approx(20/75)
    assert result["after"]["leaf"]["ndvi"] == pytest.approx(.5)
    for invalid in (dict(source=""), dict(filter="OCN"), dict(matrix=[[1]])):
        with pytest.raises(ValueError):
            compare(signals, params | invalid)
