"""Build the compact, display-only bathymetry raster used by the maps."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile


DEFAULT_SRC = Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".create_map_idw" / "static_data" / "hgt1.tif"


class BuildError(Exception):
    def __init__(self, code: str, message: str, fix: str):
        super().__init__(message)
        self.code = code
        self.fix = fix


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise BuildError("BAD_ARG", message, "check the command arguments and provide --out")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def render_comparison(src_path: Path, out_path: Path, render_path: Path, vmin: float, vmax: float) -> int:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import rasterio
    from rasterio.windows import from_bounds

    bounds = (129.3, -2.4, 131.6, 0.6)
    extent = (bounds[0], bounds[2], bounds[1], bounds[3])
    arrays = []
    with rasterio.open(src_path) as old, rasterio.open(out_path) as new:
        for dataset in (old, new):
            window = from_bounds(*bounds, transform=dataset.transform)
            window = window.round_offsets().round_lengths()
            arrays.append(dataset.read(1, window=window, masked=True))

    figure, axes = plt.subplots(1, 2, figsize=(12, 5), dpi=100)
    for ax, data, title in zip(axes, arrays, ("hgt1.tif", "hgt_v2.tif")):
        ax.imshow(data, extent=extent, origin="upper", interpolation="bilinear", cmap="Blues_r", vmin=vmin, vmax=vmax)
        ax.set_xlim(bounds[0], bounds[2])
        ax.set_ylim(bounds[1], bounds[3])
        ax.set_title(title)
        ax.set_xlabel("Longitude")
        ax.set_ylabel("Latitude")
    figure.tight_layout()
    render_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(render_path)
    figure.canvas.draw()
    canvas = np.asarray(figure.canvas.buffer_rgba())[..., :3].copy()
    panel_images = []
    canvas_height = canvas.shape[0]
    for ax in axes:
        x0, y0, x1, y1 = ax.get_window_extent().extents
        panel_images.append(canvas[canvas_height - round(y1):canvas_height - round(y0), round(x0):round(x1)])
    plt.close(figure)

    # Matplotlib allocates equal-sized axes; compare RGB pixels in the panels.
    difference = np.abs(panel_images[0].astype(np.int16) - panel_images[1].astype(np.int16))
    return int(difference.max(initial=0))


def build(src_path: Path, out_path: Path, render_path: Path | None) -> dict:
    try:
        import numpy as np
        import rasterio
        from rasterio.enums import Resampling
    except Exception as exc:
        raise BuildError("TOOL_FAILED", f"could not import numpy/rasterio: {exc}", "use the configured work environment") from exc

    if not src_path.is_file():
        raise BuildError("NOT_FOUND", f"source raster not found: {src_path}", "check --src or restore hgt1.tif")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    manifest_path = Path(str(out_path) + ".json")
    try:
        with rasterio.open(src_path) as source:
            if source.width < 2 or source.height < 2:
                raise BuildError("BAD_ARG", "source raster must be at least 2 by 2 pixels", "provide a valid hgt1.tif raster")
            values = source.read(
                1,
                out_shape=(source.height // 2, source.width // 2),
                masked=True,
                resampling=Resampling.average,
            )
            profile = source.profile.copy()
            transform = source.transform @ source.transform.scale(2, 2)
            source_nodata = source.nodata
            source_crs = source.crs

        # A masked read lets GDAL's average resampler ignore nodata/masked source pixels.
        rounded = (np.round(np.asarray(values.data, dtype=np.float64) / 10.0) * 10.0).astype(np.int16)
        if np.ma.isMaskedArray(values) and np.ma.getmaskarray(values).any():
            rounded[np.ma.getmaskarray(values)] = source_nodata if source_nodata is not None else 0
        profile.update(
            driver="GTiff",
            height=rounded.shape[0],
            width=rounded.shape[1],
            transform=transform,
            crs=source_crs,
            nodata=source_nodata,
            dtype="int16",
            tiled=True,
            blockxsize=256,
            blockysize=256,
            compress="deflate",
            predictor=2,
            zlevel=9,
        )

        handle, temp_name = tempfile.mkstemp(prefix=f".{out_path.name}.", suffix=".tmp.tif", dir=out_path.parent)
        os.close(handle)
        temp_path = Path(temp_name)
        with rasterio.open(temp_path, "w", **profile) as destination:
            destination.write(rounded, 1)
        os.replace(temp_path, out_path)
        temp_path = None

        valid = rounded if source_nodata is None else rounded[rounded != source_nodata]
        if valid.size == 0:
            raise BuildError("TOOL_FAILED", "output raster contains no valid depth values", "check the source raster nodata metadata")

        facts = {
            "output": str(out_path),
            "output_size_mb": round(out_path.stat().st_size / 1_000_000, 3),
            "output_sha256": sha256_file(out_path),
            "source": str(src_path),
            "source_sha256": sha256_file(src_path),
            "shape": list(rounded.shape),
            "transform": list(transform)[:6],
            "value_range": [int(valid.min()), int(valid.max())],
            "nodata": source_nodata,
            "crs": str(source_crs) if source_crs is not None else None,
            "dtype": "int16",
            "versions": {
                "python": sys.version.split()[0],
                "numpy": np.__version__,
                "rasterio": rasterio.__version__,
                "GDAL": rasterio.__gdal_version__,
            },
        }
        if render_path is not None:
            with rasterio.open(src_path) as source:
                source_values = source.read(1, masked=True)
                source_valid = source_values.compressed()
                if source_valid.size == 0:
                    raise BuildError("TOOL_FAILED", "source raster contains no valid values to render", "check the source raster nodata metadata")
                vmin, vmax = float(source_valid.min()), float(source_valid.max())
            facts["render"] = str(render_path)
            facts["render_max_channel_difference"] = render_comparison(src_path, out_path, render_path, vmin, vmax)

        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_tmp = manifest_path.with_name(f".{manifest_path.name}.tmp")
        try:
            manifest_tmp.write_text(json.dumps(facts, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            os.replace(manifest_tmp, manifest_path)
        finally:
            if manifest_tmp.exists():
                manifest_tmp.unlink()
        return facts
    except BuildError:
        raise
    except FileNotFoundError as exc:
        raise BuildError("NOT_FOUND", str(exc), "check that the input and output folders exist") from exc
    except (ImportError, OSError, rasterio.errors.RasterioError) as exc:
        raise BuildError("TOOL_FAILED", str(exc), "check the work environment and raster file permissions") from exc
    except Exception as exc:
        raise BuildError("INTERNAL", f"{type(exc).__name__}: {exc}", "inspect the source raster and report this failure") from exc
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--src", type=Path, default=DEFAULT_SRC, help="source hgt1.tif raster")
    parser.add_argument("--out", type=Path, required=True, help="output hgt_v2.tif path")
    parser.add_argument("--render", type=Path, metavar="PNG", help="write an old/new Raja Ampat comparison PNG")
    try:
        args = parser.parse_args(argv)
        facts = build(args.src, args.out, args.render)
        for key, value in facts.items():
            print(f"{key}: {json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value}")
        print(f"manifest: {Path(str(args.out) + '.json')}")
        return 0
    except BuildError as exc:
        print(f"ERROR build_hgt {exc.code}: {exc} | fix: {exc.fix}", file=sys.stderr)
        return 2 if exc.code == "BAD_ARG" else 1
    except Exception as exc:
        print(f"ERROR build_hgt INTERNAL: {type(exc).__name__}: {exc} | fix: inspect the command and source raster", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
