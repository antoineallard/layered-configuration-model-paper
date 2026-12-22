# Generating results on the Digital Research Alliance of Canada computing clusters



## Preliminary setup


### Cloning the repository

```zsh
module load git-lfs/3.4
git clone --recurse-submodules https://github.com/antoineallard/layered-configuration-model-data.git
```

> [!NOTE]
> On DRAC computing clusters, `git-lfs` needs to be loaded via `module load git-lfs/3.4`.


> [!TIP]
> To avoid having to always enter the username and password, run `git config --global credential.helper store` (not the most secure option, however).


### Create a symlink to the raw-results directory

The raw results are kept outside this repo.
A symbolic link must be added within the `data/` subfolder like so.
```zsh
cd data
ln -s <path-to-raw-results> raw-results
```

where `<path-to-raw-results>` should be `~/projects/def-aallard/layered-configuration-model/raw-results`


### Compiling OGRE

```zsh
module load gcc/14.3
cd lib/OnionGraphReshuffler
mkdir build
cd build
cmake ..
make
```

> [!NOTE]
> On DRAC computing clusters, a newer version of `gcc` needs ot be loaded via `module load gcc/14.3` (as January 2026, `gcc/12.3` is loaded by default, and does not include `std::format`).


### Creating the Python virtual environment

```zsh
module load python/3.13
virtualenv --no-download .venv
source .venv/bin/activate
pip install --no-index --upgrade pip
pip install --no-index -r requirements.txt
```

After that, the virtual environment is activated with
```zsh
source .venv/bin/activate
```
and is deactivated with
```zsh
deactivate
```

> [!IMPORTANT]
> From now on, when running jobs on DRAC, consider running
> ```zsh
> source initializing-drac-environment.sh
> ```
> from the root of the project to have all required softwares loaded.



## Downloading and prepare datasets

Network datasets should be downloaded from [Netzschleuder](https://networks.skewed.de) and saved in their own repository under `data/graphs/<dataset>/<dataset>.xml.zst`.

The edgelist should be extracted via
```zsh
cd code/00-extract-edgelist
python extract-edgelist.py <dataset>
```



## Determining the mixing times


### Compiling the code

```zsh
cd code/01-mixing-times
mkdir build
cd build
cmake ..
make
```

### Generating the samples

The following needs to be appended to `data/graphs/<dataset>/<dataset>-params.yml` to indicate the samples to generate.
```yml
mixing-times:
  simulations:
    models:
      cm:
        2:  # order of the swaps
          chains:
            0:  # id of the chain
              number-of-iterations: 1_000
              fraction-to-shuffle: 1
            1:  # id of the chain
              number-of-iterations: 1_000
              fraction-to-shuffle: 1
      lcm:
        2:  # order of the swaps
          chains:
            0:  # id of the chain
              number-of-iterations: 1_000
              fraction-to-shuffle: 1
            1:  # id of the chain
              number-of-iterations: 1_000
              fraction-to-shuffle: 1
        3:
          chains:
            0:
              number-of-iterations: 1_000
              fraction-to-shuffle: 1
            1:
              number-of-iterations: 1_000
              fraction-to-shuffle: 1
        8:
          chains:
            0:
              number-of-iterations: 10_000
              fraction-to-shuffle: 1
            1:
              number-of-iterations: 10_000
              fraction-to-shuffle: 1
  figures:
    assortativity-each-model-all-chains:
      models:
        cm:
          2:  # order of the swaps
            color-id: 0
            plot-right-limit: 1_000
            burn-in: 100
        lcm:
          2:  # order of the swaps
            color-id: 1
            plot-right-limit: 1_000
            burn-in: 100
          3:
            color-id: 2
            plot-right-limit: 1_000
            burn-in: 100
          8:
            color-id: 3
            plot-right-limit: 10_000
            burn-in: 1_000
```
Remarks:
- Each new chain requires a new entry and its own unique `id`.
- The parameter `number-of-iterations` indicates the number of samples to be outputted.
- The parameter `fraction-to-shuffle` indicates the number of attempted swaps between each sample (expressed in terms of the number of edges).
- The number of chains,  and `fraction-to-shuffle` can be customized as the experiments require.

The simulations can be submitted via
```zsh
cd code/01-mixing-times
python 01-launch-sample-generation-on-drac.py
```
Note that the parameters `drac_max_simultaneous_jobs`, `drac_min_memory`, `drac_walltime` in `01-launch-sample-generation-on-drac.py` can be adjusted to accelerate the production of samples.

> [!WARNING]
> Be careful if the number of samples to be generated reaches 100k due to the strict 500k limit on DRAC that would impede the files to be written on disk.

> [!TIP]
> A large number of log files will be generated while generating the samples.
> They are located in `code/01-mixing-times/logfiles`.
> Running
> ```zsh
> cd code/01-mixing-times
> python move-successful-logfiles.py
> ```
> will move log files associated with successful jobs to `code/01-mixing-times/logfiles/completed`.
> The remaining files either correspond to unfinished jobs, or failed jobs that require further attention.

### Analyzing the samples

Computing the assortativity times series of the chains is submitted via
```zsh
cd code/01-mixing-times
python 02-launch-sample-analysis-on-drac.py
```
This code computes the assortativity times series for chains that have not been analyzed yet.

The assortativity time series are compiled via
```zsh
cd code/01-mixing-times
python 03-compile-analyzed-results.py <dataset>
```
and the figures are generated via
```zsh
cd code/01-mixing-times
python 04-plot-mixing-times-chain.py <dataset>
```
Looking at the figure allows one to fix the burn-in period that will subsequently be used to generate samples.
Launching additionnal chain may also be required.



## Generating the samples of the configuration models

### Compiling the code

```zsh
cd code/02-generating-samples
mkdir build
cd build
cmake ..
make
```

### Generating the samples

The following needs to be appended to `data/graphs/<dataset>/<dataset>-params.yml` to indicate the samples to generate.
```yml
generating-samples:
  simulations:
    models:
      cm:
        2:  # order of the swaps
          burn-in: 100
          chains:
            0:  # id of the chain
              number-of-samples: 10_000
            1:  # id of the chain
              number-of-samples: 10_000
      lcm:
        2:  # order of the swaps
          burn-in: 100
          chains:
            0:  # id of the chain
              number-of-samples: 10_000
            1:  # id of the chain
              number-of-samples: 10_000
        3:
          burn-in: 100
          chains:
            0:
              number-of-samples: 10_000
            1:
              number-of-samples: 10_000
        8:
          burn-in: 1_000
          chains:
            0:
              number-of-samples: 10_000
            1:
              number-of-samples: 10_000
```
Remarks:
- Each new chain requires a new entry and its own unique `id`.
- The parameter `burn-in` fixes the number of attempted swaps between samples.
- The parameter `number-of-samples` indicates the number of _independent_ samples to generate.

The simulations can be submitted via
```zsh
cd code/02-generating-samples
python 01-launch-sample-generation-on-drac.py
```
Note that the parameters `drac_max_simultaneous_jobs`, `drac_min_memory`, `drac_walltime` in `01-launch-sample-generation-on-drac.py` can be adjusted to accelerate the production of samples.

> [!WARNING]
> Be careful if the number of samples to be generated reaches 100k due to the strict 500k limit on DRAC that would impede the files to be written on disk.

> [!TIP]
> A large number of log files will be generated while generating the samples.
> They are located in `code/02-generating-samples/logfiles`.
> Running
> ```zsh
> cd code/02-generating-samples
> python move-successful-logfiles.py
> ```
> will move log files associated with successful jobs to `code/02-generating-samples/logfiles/completed`.
> The remaining files either correspond to unfinished jobs, or failed jobs that require further attention.

