import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import yaml

sns.set_theme(context='paper',
              style='ticks',
              palette='deep',
              font='sans-serif',
              font_scale=1.25,
              color_codes=True,
              rc={
                  "axes.spines.right": False,
                  "axes.spines.top": False,
                  "figure.constrained_layout.use": True,
                  "figure.dpi": 300,
                  "font.sans-serif": ["Helvetica"],
                  "legend.frameon": True,
                  "legend.fancybox": True,
                  "lines.linewidth": 2.0,
                  "savefig.transparent": True,
                  "text.usetex": True
                 }
             )


def select_chains(
    df: pd.DataFrame,
    model: str,
    order: str,
    chain_ids: list[str],
) -> pd.DataFrame:
    """
    Return the sub-DataFrame of `df` containing only the chosen `chain_ids`
    for a given (model, order) block. Chain ids that don't exist in the
    data are skipped with a warning.
    """
    chain_block = df[model][order]

    available_chains = set(chain_block.columns)
    missing_chains = [c for c in chain_ids if c not in available_chains]
    selected_chains = [c for c in chain_ids if c in available_chains]

    if missing_chains:
        print(
            f"Warning: requested chain id(s) {missing_chains} not found for "
            f"({model}, {order}); available chains are {sorted(available_chains)}. "
            f"Using {selected_chains}."
        )

    return chain_block[selected_chains]


def compute_stats_for_chains(chain_subset: pd.DataFrame) -> pd.DataFrame:
    """
    Recompute mean/std/min/max/quantiles across the columns of
    `chain_subset` (one column per selected chain).

    Returns a DataFrame shaped like the precomputed `stats` columns
    for a single (model, order): columns are
    ["mean", "std", "min", "max", "q0.025", "q0.500", "q0.975"].
    """
    stats_subset = pd.concat({
        "mean":   chain_subset.mean(axis=1),
        "std":    chain_subset.std(axis=1),
        "min":    chain_subset.min(axis=1),
        "max":    chain_subset.max(axis=1),
        "q0.025": chain_subset.quantile(0.025, axis=1),
        "q0.500": chain_subset.quantile(0.500, axis=1),
        "q0.975": chain_subset.quantile(0.975, axis=1),
    }, axis=1)

    return stats_subset.dropna(subset=["mean"])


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

    if not parquet_stats_fname.exists():
        raise FileNotFoundError(f"File not found: {parquet_stats_fname}")
    df = pd.read_parquet(parquet_all_chains_fname)
    stats = pd.read_parquet(parquet_stats_fname)

    pdf_dir = Path(f"../../data/graphs/{graph_name}/mixing-times/figures/pdf")
    pdf_dir.mkdir(parents=True, exist_ok=True)

    for model in params["mixing-times"]["figures"]["assortativity-each-model-all-chains"]["models"]:
        for order in params["mixing-times"]["figures"]["assortativity-each-model-all-chains"]["models"][model]:
            col = (model, f"{order:02}")
            color_id = params["mixing-times"]["figures"]["assortativity-each-model-all-chains"]["models"][model][order]["color-id"]
            color = sns.color_palette()[color_id]
            end = params["mixing-times"]["figures"]["assortativity-each-model-all-chains"]["models"][model][order]["plot-right-limit"]
            burn_in = params["mixing-times"]["figures"]["assortativity-each-model-all-chains"]["models"][model][order]["burn-in"]

            # Optional: overlay/select a chosen list of chain ids, e.g. ["00", "02", "05"].
            individual_chains = params["mixing-times"]["figures"]["assortativity-each-model-all-chains"]["models"][model][order].get("individual-chains")

            if individual_chains is not None:
                chain_subset = select_chains(df, model, f"{order:02}", individual_chains)
            else:
                chain_subset = None

            df_cleaned = df[col]
            stats_cleaned = stats[col].dropna()
            avg_assortativity = stats_cleaned["mean"].loc[stats_cleaned.index > burn_in].mean()

            df_cleaned = df_cleaned.loc[df_cleaned.index <= end]
            stats_cleaned = stats_cleaned.loc[stats_cleaned.index <= end]
            if chain_subset is not None:
                chain_subset = chain_subset.loc[chain_subset.index <= end]

            # --- Plot 1: mean + band over ALL chains, with individual-chains overlaid ---
            fig, ax = plt.subplots(figsize=(12, 6))

            label = fr"{model.upper()} ($k = {order}$)"
            ax.plot(stats_cleaned.index, stats_cleaned["mean"], c=color, lw=1.0, label=label)
            ax.fill_between(stats_cleaned.index, stats_cleaned["q0.025"], stats_cleaned["q0.975"], color=color, lw=0, alpha=0.5)

            label = rf"burn in ({burn_in})"
            yy = np.array([stats_cleaned["mean"].iloc[0], stats_cleaned["q0.975"].max(), stats_cleaned["q0.025"].min()])
            ax.plot([burn_in, burn_in], [yy.min(), yy.max()], c="#636363", lw=1.5, ls="--", label=label)

            label = rf"average ({avg_assortativity:.3f})"
            yy = avg_assortativity * np.ones_like(stats_cleaned["mean"])
            ax.plot(stats_cleaned.index, yy, c="#636363", lw=1.5, ls="-.", label=label)

            # Individual chain traces, drawn thin and gray so they stand out
            # without obscuring the mean + band underneath.
            if chain_subset is not None:
                for i, chain_id in enumerate(chain_subset.columns):
                    chain_series = chain_subset[chain_id].dropna()
                    label = rf"individual chains ({', '.join(individual_chains)})" if i == 0 else None
                    ax.plot(chain_series.index, chain_series, c="#808080", lw=0.5, alpha=0.7, label=label)

            ax.legend()
            ax.set_xlabel(r"number of attempted swaps (as a fraction of the number of edges)")
            ax.set_ylabel(r"assortativity")

            fig.savefig(pdf_dir / f"{graph_name}-assortativity-{model}-{order:02}-all-chains.pdf")
            plt.close(fig)
