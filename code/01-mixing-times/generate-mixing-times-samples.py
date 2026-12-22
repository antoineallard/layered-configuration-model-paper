from pathlib import Path
import random
import shutil
import subprocess
import sys


def main():
    # Configuration
    graph_name = sys.argv[1]
    id_of_the_chain = sys.argv[2]
    fraction_to_shuffle = sys.argv[3]
    num_iterations = sys.argv[4]
    model = sys.argv[5]
    order_swap = "02"
    if model == "lcm":
        order_swap = sys.argv[6]

    # Paths
    root          = Path(__file__).parent.parent.parent
    base_dir      = root / "data" / "graphs" / graph_name
    data_dir      = root / "data" / "raw-results" / graph_name
    edgelist_path = base_dir / f"{graph_name}-edgelist.txt"

    sample_tag  = f"{graph_name}-mixing-times-samples-{model}-k{order_swap}-{id_of_the_chain}"
    output_dir  = data_dir / "mixing-times" / "edgelists" / sample_tag
    output_root = output_dir / sample_tag
    archive_path = output_dir.parent / f"{sample_tag}.tar.zst"

    executable = f"build/mixing-time-sampler-{model}"

    try:
        # Step 1: Create output subdirectory
        output_dir.mkdir(parents=True, exist_ok=True)

        # Step 2: Run the sampler
        seed = f"{id_of_the_chain}{order_swap}{random.randint(1, 10000)}"
        command = [
            executable,
            str(edgelist_path),
            str(output_root),
            fraction_to_shuffle,
            num_iterations,
            seed,
        ]
        if model == "lcm":
            command.append(order_swap)

        print(" ".join(command))
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        if result.stdout:
            print(result.stdout)

        # Step 3: Compress the subdirectory into a tar.zst archive
        subprocess.run(
            f"tar -c -C {str(output_dir.parent)} {output_dir.name} | zstd -T0 -12 > {str(archive_path)}",
            shell=True,
            check=True,
        )

        # Step 4: Remove the subdirectory
        shutil.rmtree(output_dir)

    except subprocess.CalledProcessError as e:
        print(f"Error running command: {e}", file=sys.stderr)
        if e.stdout:
            print(f"stdout: {e.stdout}", file=sys.stderr)
        if e.stderr:
            print(f"stderr: {e.stderr}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
