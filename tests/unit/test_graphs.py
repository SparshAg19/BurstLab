import numpy as np
import pandas as pd
from burstlab.reporting.series import controller, ecdf, load_series


def test_sparse_seconds_and_limits():
    t = np.array([100., 100.2, 105.1])
    p95, k = controller(t, np.array([1., 3., 5.]), np.array([101., 104.]), np.array([8, 4]))
    np.testing.assert_allclose(p95.x, [0, 5])
    np.testing.assert_allclose(p95.y, [2.9, 5.])
    np.testing.assert_allclose(k.x, [1, 4])
    assert k.style == "step" and k.right


def test_ecdf_includes_equal_values():
    x, y = ecdf(np.array([2., 1., 1., 3.]))
    assert y[x.searchsorted(1, side="right")-1] == .5
    assert y[-1] == 1


def test_no_image_dependency(tmp_path):
    source = tmp_path/"overview.svg"
    pd.DataFrame({"arrival":[11.,12.],"latency":[.23,.4]}).to_csv(tmp_path/"adaptive_17.csv",index=False)
    pd.DataFrame({"time":[11.3],"k":[2]}).to_csv(tmp_path/"starts_17.csv",index=False)
    p95, k = load_series(source, "controller", 17)
    np.testing.assert_allclose(p95.y,[.23,.4])
    np.testing.assert_allclose(k.x,[.3])
    assert not source.exists()


def test_desktop_replay_graphs(tmp_path):
    out = tmp_path/"test1_17.npz"
    np.savez(out,arrival=[5.,6.],start_time=[5.1],start_k=[3],adaptive=[1.,2.],fixed=[4.,5.])
    curves = load_series(tmp_path/"run.json", "latency", out)
    assert len(curves)==2
    _,k = load_series(tmp_path/"run.json", "controller", out)
    np.testing.assert_allclose(k.x,[.1])
    assert k.y[0]==3
