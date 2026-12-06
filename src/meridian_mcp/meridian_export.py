"""Fit a Google Meridian MMM and export its results for rapid-mmm.

This is the offline half of rapid-mmm: it runs where Meridian and TensorFlow
are installed (a laptop, a GPU box or Colab), and writes the plain files the
MCP server reads. The server itself never imports Meridian.

    pip install -e ".[meridian]"

    # Fit from a CSV described by a JSON config, then export
    rapid-mmm-fit --config fit_config.json --out results/

    # Or export a model you already fitted and saved
    rapid-mmm-export --model model.binpb --out results/

See README, "Fit and export with Meridian".
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

DEFAULT_MULTIPLIERS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0)
MROI_MULTIPLIER = 1.01


# ------------------------------------------------------------------ extract

def extract(
    mmm,
    n_draws: int = 200,
    multipliers: tuple[float, ...] = DEFAULT_MULTIPLIERS,
    ci_level: float = 0.9,
    currency: str = "",
    model_name: str = "meridian-mmm",
    seed: int = 0,
) -> dict:
    """Turn a fitted Meridian model into plain Python data for write_export.

    Response curves are built the way Meridian builds them: each channel's
    historical media is scaled by a multiplier across all geos and weeks, and
    the incremental outcome is read off for every posterior draw. The point
    curve is the posterior mean over all draws; ``n_draws`` of them are kept
    as the draw curves the server uses for credible intervals.
    """
    import numpy as np
    from meridian.analysis import analyzer

    data = mmm.input_data
    an = analyzer.Analyzer(mmm)
    channels = [str(c) for c in data.get_all_paid_channels()]
    n_ch = len(channels)
    use_kpi = data.revenue_per_kpi is None

    spend = np.asarray(data.get_total_spend(), dtype=float).reshape(-1, n_ch).sum(axis=0)

    mults = sorted({float(m) for m in multipliers if m > 0} | {1.0, MROI_MULTIPLIER})

    def outcome_at(m: float) -> np.ndarray:
        io = an.incremental_outcome(
            use_posterior=True,
            scaling_factor0=0.0,
            scaling_factor1=m,
            include_non_paid_channels=False,
            use_kpi=use_kpi,
        )
        return np.asarray(io, dtype=float).reshape(-1, n_ch)  # (all draws, channel)

    by_mult = {m: outcome_at(m) for m in mults}
    total_draws = by_mult[1.0].shape[0]

    rng = np.random.default_rng(seed)
    keep = np.sort(rng.choice(total_draws, size=min(n_draws, total_draws), replace=False))

    curve_mults = [m for m in mults if m != MROI_MULTIPLIER]
    summary, curves, draws = [], [], []
    for j, name in enumerate(channels):
        s = float(spend[j])
        inc = float(by_mult[1.0][:, j].mean())
        mroi = ((by_mult[MROI_MULTIPLIER][:, j] - by_mult[1.0][:, j])
                / (s * (MROI_MULTIPLIER - 1))).mean() if s else float("nan")
        summary.append({
            "channel": name,
            "spend": s,
            "incremental_outcome": inc,
            "roi": inc / s if s else float("nan"),
            "mroi": float(mroi),
        })
        for m in curve_mults:
            curves.append({"channel": name, "spend": s * m,
                           "incremental_outcome": float(by_mult[m][:, j].mean())})
            for d_out, d in enumerate(keep):
                draws.append({"channel": name, "draw": d_out, "spend": s * m,
                              "incremental_outcome": float(by_mult[m][d, j])})

    total = float(np.sum(data.kpi.values)) if use_kpi else float(data.get_total_outcome())
    media = sum(r["incremental_outcome"] for r in summary)
    times = [str(t) for t in data.kpi.coords["time"].values]
    return {
        "model_info": {
            "model_name": model_name,
            "outcome": "kpi" if use_kpi else "revenue",
            "currency": currency,
            "period": f"{times[0]}/{times[-1]}" if times else "",
            "total_outcome": total,
            "baseline_outcome": total - media,
            "ci_level": ci_level,
            "notes": {
                "source": "Google Meridian",
                "posterior_draws_total": int(total_draws),
                "posterior_draws_exported": int(len(keep)),
                "curve_spend_multipliers": curve_mults,
            },
        },
        "channel_summary": summary,
        "response_curves": curves,
        "response_curve_draws": draws,
    }


def write_export(export: dict, out_dir: str | Path,
                 interactions: str | Path | None = None) -> Path:
    """Write the files the MCP server reads into ``out_dir``."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "model_info.json").write_text(
        json.dumps(export["model_info"], indent=2) + "\n", encoding="utf-8")
    _write_rows(out / "channel_summary.csv",
                ["channel", "spend", "incremental_outcome", "roi", "mroi"],
                export["channel_summary"])
    _write_rows(out / "response_curves.csv",
                ["channel", "spend", "incremental_outcome"],
                export["response_curves"])
    if export.get("response_curve_draws"):
        _write_rows(out / "response_curve_draws.csv",
                    ["channel", "draw", "spend", "incremental_outcome"],
                    export["response_curve_draws"])
    if interactions:
        # Meridian is additive and does not estimate interactions; a lift
        # file from elsewhere (an experiment, another model) is copied in.
        (out / "interactions.csv").write_text(
            Path(interactions).read_text(encoding="utf-8"), encoding="utf-8")
        _adjust_baseline_for_interactions(out)
    return out


def _adjust_baseline_for_interactions(out: Path) -> None:
    info_path = out / "model_info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    with (out / "interactions.csv").open(newline="", encoding="utf-8") as f:
        lift = sum(float(r["lift"]) for r in csv.DictReader(f))
    info["baseline_outcome"] = info["baseline_outcome"] - lift
    info.setdefault("notes", {})["interactions"] = (
        "Interaction lift supplied separately; not estimated by Meridian. "
        "Baseline reduced by the same amount so totals still add up.")
    info_path.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")


def _write_rows(path: Path, header: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        for r in rows:
            w.writerow([_fmt(r[h]) for h in header])


def _fmt(v):
    return round(v, 4) if isinstance(v, float) else v


# ---------------------------------------------------------------- fit/load

def fit(config: dict):
    """Fit a Meridian model from a CSV, as described by a JSON config.

    Config keys: ``csv_path``, ``kpi_type``, ``coord_to_columns`` (fields of
    meridian.data.load.CoordToColumns), the ``*_to_channel`` mappings,
    optional ``model_spec`` (simple ModelSpec keyword arguments, e.g.
    ``max_lag``, ``knots``) and ``sampling`` (``n_prior``, ``n_chains``,
    ``n_adapt``, ``n_burnin``, ``n_keep``, ``seed``).
    """
    from meridian.data import load
    from meridian.model import model, spec

    mapping_keys = ("media_to_channel", "media_spend_to_channel", "reach_to_channel",
                    "frequency_to_channel", "rf_spend_to_channel",
                    "organic_reach_to_channel", "organic_frequency_to_channel")
    loader = load.CsvDataLoader(
        csv_path=config["csv_path"],
        coord_to_columns=load.CoordToColumns(**config["coord_to_columns"]),
        kpi_type=config.get("kpi_type", "revenue"),
        **{k: config[k] for k in mapping_keys if k in config},
    )
    mmm = model.Meridian(input_data=loader.load(),
                         model_spec=spec.ModelSpec(**config.get("model_spec", {})))
    s = {"n_prior": 500, "n_chains": 4, "n_adapt": 500, "n_burnin": 500,
         "n_keep": 1000, "seed": 0, **config.get("sampling", {})}
    mmm.sample_prior(s["n_prior"], seed=s["seed"])
    mmm.sample_posterior(n_chains=s["n_chains"], n_adapt=s["n_adapt"],
                         n_burnin=s["n_burnin"], n_keep=s["n_keep"], seed=s["seed"])
    return mmm


def load_model(path: str | Path):
    path = str(path)
    if path.endswith((".binpb", ".txtpb", ".textproto")):
        from meridian.schema.serde import meridian_serde
        return meridian_serde.load_meridian(path)
    from meridian.model import model
    return model.load_mmm(path)


def save_model(mmm, out_dir: str | Path) -> Path:
    """Save the fitted model next to the export so it can be re-exported.

    Uses Meridian's proto format when the ``schema`` extra is installed, and
    falls back to its (deprecated) pickle format otherwise.
    """
    out_dir = Path(out_dir)
    try:
        from meridian.schema.serde import meridian_serde
        path = out_dir / "model.binpb"
        meridian_serde.save_meridian(mmm, str(path))
    except ImportError:
        import warnings
        from meridian.model import model
        path = out_dir / "model.pkl"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            model.save_mmm(mmm, str(path))
    return path


# --------------------------------------------------------------------- CLI

def _common_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--out", required=True, help="folder to write the export to")
    p.add_argument("--draws", type=int, default=200,
                   help="posterior draws to export for credible intervals (default 200)")
    p.add_argument("--ci-level", type=float, default=0.9)
    p.add_argument("--currency", default="")
    p.add_argument("--model-name", default="meridian-mmm")
    p.add_argument("--interactions", help="optional interactions.csv to include")
    p.add_argument("--multipliers", type=float, nargs="+", default=DEFAULT_MULTIPLIERS,
                   help="spend multipliers for the response curves")


def _export(mmm, args) -> None:
    export = extract(mmm, n_draws=args.draws, multipliers=tuple(args.multipliers),
                     ci_level=args.ci_level, currency=args.currency,
                     model_name=args.model_name)
    out = write_export(export, args.out, interactions=args.interactions)
    print(f"Wrote rapid-mmm export to {out}")


def main_export(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Export a fitted Meridian model for rapid-mmm.")
    p.add_argument("--model", required=True, help=".binpb/.txtpb (save_meridian) or .pkl")
    _common_args(p)
    args = p.parse_args(argv)
    _export(load_model(args.model), args)


def main_fit(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Fit Meridian from a CSV and export for rapid-mmm.")
    p.add_argument("--config", required=True, help="JSON fit config (see README)")
    _common_args(p)
    args = p.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    mmm = fit(config)
    _export(mmm, args)
    print(f"Saved fitted model to {save_model(mmm, args.out)}")


if __name__ == "__main__":
    main_export()
