import json
import sys
from pathlib import Path
from collections import defaultdict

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


# --------------------------------------------------------------------------------------------------
# Shared helpers
# --------------------------------------------------------------------------------------------------

def iter_chains(params: dict):
    models = params["mixing-times"]["simulations"]["models"]
    for model, orders in models.items():
        for order, cfg in orders.items():
            for chain, chain_cfg in cfg["chains"].items():
                yield model, order, chain, chain_cfg["fraction-to-shuffle"]


# --------------------------------------------------------------------------------------------------
# Step 1: compile the raw per-chain files into parquet (cf. 03-compile-analyzed-results.py)
# --------------------------------------------------------------------------------------------------

def load_chain_series(
    graph_name: str,
    data_dir: Path,
    model: str,
    order: int,
    chain: int,
    fraction_to_shuffle: float,
    initial_largest_eigenvalue: float,
) -> pd.Series | None:
    fname = (
        data_dir / "mixing-times" / "largest-eigenvalue"
        / f"{graph_name}-mixing-times-samples-{model}-k{order:02}-{chain:02}-largest-eigenvalue.txt"
    )
    if not fname.exists():
        return None
    values = np.insert(np.loadtxt(fname), 0, initial_largest_eigenvalue)
    index = fraction_to_shuffle * np.arange(len(values))
    return pd.Series(values, index=index, name=(model, f"{order:02}", f"{chain:02}"))


def compile_results(
    graph_name: str,
    params: dict,
    info: dict,
    data_dir: Path,
    output_dir: Path,
) -> tuple[pd.DataFrame, pd.DataFrame]:

    parquet_all_chains_fname = output_dir / f"{graph_name}-largest-eigenvalue-all-chains.parquet"
    parquet_stats_fname = output_dir / f"{graph_name}-largest-eigenvalue-all-chains-stats.parquet"

    series = [
        s for model, order, chain, fts in iter_chains(params)
        if (s := load_chain_series(
            graph_name, data_dir, model, order, chain, fts,
            info["properties"]["largest-eigenvalue"]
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

    return df, stats


# --------------------------------------------------------------------------------------------------
# Step 2: plot mean + band (+ individual chains) per (model, order) (cf. 04-plot-mixing-times-chain.py)
# --------------------------------------------------------------------------------------------------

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


def plot_chains(
    df: pd.DataFrame,
    stats: pd.DataFrame,
    params: dict,
    graph_name: str,
    pdf_dir: Path,
) -> None:

    figures_cfg = params["mixing-times"]["figures"]["largest-eigenval-each-model-all-chains"]["models"]

    for model in figures_cfg:
        for order in figures_cfg[model]:
            col = (model, f"{order:02}")
            color_id = figures_cfg[model][order]["color-id"]
            color = sns.color_palette()[color_id]
            end = figures_cfg[model][order]["plot-right-limit"]
            burn_in = figures_cfg[model][order]["burn-in"]

            # Optional: overlay/select a chosen list of chain ids, e.g. ["00", "02", "05"].
            individual_chains = figures_cfg[model][order].get("individual-chains")

            if individual_chains is not None:
                chain_subset = select_chains(df, model, f"{order:02}", individual_chains)
            else:
                chain_subset = None

            df_cleaned = df[col]
            stats_cleaned = stats[col].dropna()
            avg_largest_eigenvalue = stats_cleaned["mean"].loc[stats_cleaned.index > burn_in].mean()

            df_cleaned = df_cleaned.loc[df_cleaned.index <= end]
            stats_cleaned = stats_cleaned.loc[stats_cleaned.index <= end]
            if chain_subset is not None:
                chain_subset = chain_subset.loc[chain_subset.index <= end]

            # --- Plot: mean + band over ALL chains, with individual-chains overlaid ---
            fig, ax = plt.subplots(figsize=(12, 6))

            label = fr"{model.upper()} ($k = {order}$)"
            ax.plot(stats_cleaned.index, stats_cleaned["mean"], c=color, lw=1.0, label=label)
            ax.fill_between(stats_cleaned.index, stats_cleaned["q0.025"], stats_cleaned["q0.975"], color=color, lw=0, alpha=0.5)

            label = rf"burn in ({burn_in})"
            yy = np.array([stats_cleaned["mean"].iloc[0], stats_cleaned["q0.975"].max(), stats_cleaned["q0.025"].min()])
            ax.plot([burn_in, burn_in], [yy.min(), yy.max()], c="#636363", lw=1.5, ls="--", label=label)

            label = rf"average ({avg_largest_eigenvalue:.3f})"
            yy = avg_largest_eigenvalue * np.ones_like(stats_cleaned["mean"])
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
            ax.set_ylabel(r"largest eigenvalue")

            fig.savefig(pdf_dir / f"{graph_name}-largest-eigenvalue-{model}-{order:02}-all-chains.pdf")
            plt.close(fig)


# --------------------------------------------------------------------------------------------------
# Step 3: Gelman-Rubin convergence test (cf. 05-Gelman-Rubin-convergence-test.py)
# --------------------------------------------------------------------------------------------------

def load_chains_for_rhat(
    graph_name: str,
    data_dir: Path,
    model: str,
    order: int,
    chains_cfg: dict,
    initial_largest_eigenvalue: float,
) -> dict[float, list[np.ndarray]] | None:
    """
    Load all chains for a given (model, order), prepend the initial
    largest eigenvalue, and group them by fraction-to-shuffle.

    Returns a dict mapping each distinct fraction-to-shuffle value to the
    list of chain arrays sharing that value, or None if no files were found.
    """
    groups: dict[float, list[np.ndarray]] = defaultdict(list)

    for chain, chain_cfg in chains_cfg.items():
        fname = (
            data_dir / "mixing-times" / "largest-eigenvalue"
            / f"{graph_name}-mixing-times-samples-{model}-k{order:02}-{chain:02}-largest-eigenvalue.txt"
        )
        if not fname.exists():
            print(f"Warning: file not found, skipping: {fname}")
            continue
        values = np.insert(np.loadtxt(fname), 0, initial_largest_eigenvalue)
        fts = chain_cfg["fraction-to-shuffle"]
        groups[fts].append(values)

    if not groups:
        return None

    return dict(groups)


def gelman_rubin(chains: np.ndarray) -> float:
    """
    Compute the Gelman-Rubin statistic (R-hat).

    Parameters
    ----------
    chains : ndarray, shape (m, n)
        m chains of length n.

    Returns
    -------
    Rhat : float
    """
    m, n = chains.shape
    chain_means = np.mean(chains, axis=1)
    chain_vars  = np.var(chains, axis=1, ddof=1)
    grand_mean  = np.mean(chain_means)
    B           = n * np.var(chain_means, ddof=1)
    W           = np.mean(chain_vars)
    var_hat     = ((n - 1) / n) * W + B / n
    return np.sqrt(var_hat / W)


def compute_rhat_vs_fraction(
    series: list[np.ndarray],
    fts: float,
    start: int = 20,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Compute R-hat for a group of chains sharing the same fraction-to-shuffle
    `fts`, at each iteration t = start, ..., max_length, using only the
    chains long enough to provide t samples.

    Returns (x_rhat, rhats) where both arrays have one entry per iteration.
    Stops early if fewer than 2 chains remain available at iteration t.
    """
    max_len = max(len(s) for s in series)

    x_out = []
    rhats  = []

    for t in range(start, max_len + 1):
        active = np.array([s[:t] for s in series if len(s) >= t])
        if active.shape[0] < 2:
            break
        x_out.append(fts * (t - 1))
        rhats.append(gelman_rubin(active))

    return np.array(x_out), np.array(rhats)


def run_gelman_rubin_test(
    graph_name: str,
    params: dict,
    info: dict,
    data_dir: Path,
    pdf_dir: Path,
) -> None:

    initial_largest_eigenvalue = info["properties"]["largest-eigenvalue"]

    models_cfg = params["mixing-times"]["simulations"]["models"]
    figures_cfg = params["mixing-times"]["figures"]["largest-eigenval-each-model-all-chains"]["models"]

    for model in figures_cfg:
        for order in figures_cfg[model]:
            burn_in = figures_cfg[model][order]["burn-in"]
            end     = figures_cfg[model][order]["plot-right-limit"]

            chains_cfg = models_cfg[model][order]["chains"]
            groups = load_chains_for_rhat(
                graph_name, data_dir, model, order,
                chains_cfg, initial_largest_eigenvalue,
            )
            if groups is None:
                print(f"Warning: no chain data found for ({model}, {order}), skipping.")
                continue

            fig, ax = plt.subplots(figsize=(12, 6))

            palette = sns.color_palette()
            for i, (fts, series) in enumerate(sorted(groups.items())):
                x_rhat, rhats = compute_rhat_vs_fraction(series, fts)

                mask = x_rhat <= end
                x_rhat, rhats = x_rhat[mask], rhats[mask]

                if len(x_rhat) == 0:
                    print(f"Warning: no R-hat values within plot limits for "
                          f"({model}, {order}), fts={fts}. Skipping curve.")
                    continue

                color = palette[i % len(palette)]
                label = fr"{model.upper()} ($k = {order}$, $\delta = {fts}$)"
                ax.plot(x_rhat, rhats, c=color, lw=1.0, label=label)

            ax.axhline(1.01, c="red",    lw=1.0, ls="--", label=r"$\hat{R} = 1.01$")
            ax.axhline(1.05, c="orange", lw=1.0, ls="--", label=r"$\hat{R} = 1.05$")

            label = rf"burn in ({burn_in})"
            ax.axvline(burn_in, c="#636363", lw=1.5, ls="--", label=label)

            ax.legend()
            ax.set_xlabel(r"number of attempted swaps (as a fraction of the number of edges)")
            ax.set_ylabel(r"Gelman-Rubin $\hat{R}$")

            fig.savefig(pdf_dir / f"{graph_name}-gelman-rubin-largest-eigenvalue-{model}-{order:02}.pdf")
            plt.close(fig)


# --------------------------------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------------------------------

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
    pdf_dir = Path(f"../../data/graphs/{graph_name}/mixing-times/figures/pdf")
    pdf_dir.mkdir(parents=True, exist_ok=True)

    df, stats = compile_results(graph_name, params, info, data_dir, output_dir)
    plot_chains(df, stats, params, graph_name, pdf_dir)
    run_gelman_rubin_test(graph_name, params, info, data_dir, pdf_dir)
