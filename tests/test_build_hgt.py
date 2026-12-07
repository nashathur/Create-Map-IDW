import numpy as np
import rasterio
from rasterio.transform import from_origin

from tools.build_hgt import main


def test_build_hgt_halves_rounds_preserves_nodata_and_reports_bad_src(tmp_path, capsys):
    src = tmp_path / "source.tif"
    out = tmp_path / "hgt_v2.tif"
    data = np.arange(40 * 40, dtype=np.int16).reshape(40, 40) - 800
    data[:4, :4] = -32768
    data[4:6, 4:6] = 100
    data[4, 4] = -32768
    with rasterio.open(
        src,
        "w",
        driver="GTiff",
        width=40,
        height=40,
        count=1,
        dtype="int16",
        crs="EPSG:4326",
        transform=from_origin(129, 1, 0.005, 0.005),
        nodata=-32768,
    ) as dataset:
        dataset.write(data, 1)

    assert main(["--src", str(src), "--out", str(out)]) == 0
    with rasterio.open(out) as result:
        values = result.read(1)
        assert values.shape == (20, 20)
        assert result.nodata == -32768
        assert np.all(values[:2, :2] == -32768)
        assert values[2, 2] == 100  # average ignores the one nodata source pixel
        valid = values[values != -32768]
        assert np.all(valid % 10 == 0)
        assert result.compression.value == "DEFLATE"

    captured = capsys.readouterr()
    assert captured.err == ""
    assert "shape: [20, 20]" in captured.out

    assert main(["--src", str(tmp_path / "missing.tif"), "--out", str(out)]) != 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert len(captured.err.splitlines()) == 1
    assert captured.err.startswith("ERROR build_hgt NOT_FOUND:")
    assert " | fix: " in captured.err
