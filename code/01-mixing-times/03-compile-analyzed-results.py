import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml


def load_chain_df(
    graph_name: str,
    data_dir: Path,
    model: str,
    order: int,
    chain: int,
    fraction_to_shuffle: float,
    initial_assortativity: float,
) -> pd.Series | None:
    fname = (
        data_dir / "mixing-times" / "assortativity"
        / f"{graph_name}-mixing-times-samples-{model}-k{order:02}-{chain:02}-assortativity.txt"
    )
    if not fname.exists():
        return None
    values = np.insert(np.loadtxt(fname), 0, initial_assortativity)
    index = fraction_to_shuffle * np.arange(len(values))
    return pd.Series(values, index=index, name=(model, f"{order:02}", f"{chain:02}"))


def iter_chains(params: dict):
    models = params["mixing-times"]["simulations"]["models"]
    for model, orders in models.items():
        for order, cfg in orders.items():
            for chain, chain_cfg in cfg["chains"].items():
                yield model, order, chain, chain_cfg["fraction-to-shuffle"]


if __name__ == "__main__":

    graph_name = sys.argv[1]

    root       = Path(__file__).parent.parent.parent
    base_dir   = root / "data" / "graphs" / graph_name
    output_dir = base_dir / "mixing-times"
    data_dir   = root / "data" / "raw-results" / graph_name

    params_path = base_dir / f"{graph_name}-params.yml"
    if not params_path.exists():
        raise FileNotFoundError(f"File not found: {params_path}")
    with open(params_path, "r") as params_f:
        params = yaml.safe_load(params_f)

    info_path = base_dir / f"{graph_name}-info.json"
    if not info_path.exists():
        raise FileNotFoundError(f"File not found: {info_path}")
    with open(info_path, "r") as info_f:
        info = json.load(info_f)

    output_dir.mkdir(parents=True, exist_ok=True)
    parquet_all_chains_fname = output_dir / f"{graph_name}-assortativity-all-chains.parquet"
    parquet_stats_fname = output_dir / f"{graph_name}-assortativity-all-chains-stats.parquet"

    series = [
        s for model, order, chain, fts in iter_chains(params)
        if (s := load_chain_df(
            graph_name, data_dir, model, order, chain, fts,
            info["properties"]["assortativity"]
        )) is not None
    ]

    df = pd.concat(series, axis=1)
    df.columns.names = ["model", "swap order", "chain id"]
    df.to_parquet(parquet_all_chains_fname)

    g = df.T.groupby(level=["model", "swap order"])
    stats = pd.concat([
        g.mean(), g.std(), g.min(), g.max(),
        g.quantile(0.025), g.quantile(0.500), g.quantile(0.975),
    ], keys=["mean", "std", "min", "max", "q0.025", "q0.500", "q0.975"]
    ).T.reorder_levels(["model", "swap order", None], axis=1) # pyright: ignore[reportArgumentType]
    stats.columns.names = ["model", "swap order", "stat"]
    stats = stats.sort_index(axis=1)
    stats.to_parquet(parquet_stats_fname)
