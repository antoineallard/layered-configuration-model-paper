import json
from pathlib import Path
import subprocess
import sys

import networkx as nx # pyright: ignore[reportMissingModuleSource]
import yaml

# For eigenvalue calculation
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import eigsh, ArpackNoConvergence


def load_netzschleuder_xml(graphml_path: Path):
    """Loads a nx.Graph from a xml file downloaded from networks.skewed.de"""
    graphml_content = graphml_path.read_text()
    strmap = {
            'attr.type="vector_string"': 'attr.type="string"',
            'attr.type="vector_float"': 'attr.type="string"',
            'attr.type="python_object"': 'attr.type="string"',
            'attr.type="short"': 'attr.type="int"'
            }
    for oldstr, newstr in strmap.items():
        graphml_content = graphml_content.replace(oldstr, newstr)
    graph = nx.Graph(nx.parse_graphml(graphml_content))

    if graph.is_directed():
        graph = graph.to_undirected()
    graph.remove_edges_from(nx.selfloop_edges(graph))
    graph.remove_nodes_from(list(nx.isolates(graph)))

    return graph



if __name__ == "__main__":

    name = sys.argv[1]
    root      = Path(__file__).parent.parent.parent
    base_dir  = root / "data" / "graphs"
    graph_dir = base_dir / name

    info = {
        'name': name,
        'properties': {},
        'vertex-name-to-int': {}
    }

    params = {
        'name': name,
        'valid': True
    }

    subprocess.run(
        ["unzstd", "-fk", str(graph_dir / f"{name}.xml.zst")],
        check=True
    )

    graph = load_netzschleuder_xml(graph_dir / f"{name}.xml")

    info['properties']['number-of-vertices'] = graph.number_of_nodes()
    info['properties']['number-of-edges'] = graph.number_of_edges()

    isolates = list(nx.isolates(graph))
    graph.remove_nodes_from(isolates)
    info['properties']['number-of-degree-zero-vertices'] = len(isolates)

    node_to_int = {node: i for i, node in enumerate(graph.nodes())}
    n = graph.number_of_nodes()
    for i, vertex in enumerate(isolates):
        node_to_int[vertex] = n + i

    info['properties']['degree-zero-vertices'] = [node_to_int[v] for v in isolates]

    info['properties']['assortativity'] = nx.degree_assortativity_coefficient(graph)

    # To calculate largest-eigenvalue
    A = nx.to_numpy_array(graph)
    try:
        eigenvalue = eigsh(A, k=1, which='LA', return_eigenvectors=False)[0]
    except ArpackNoConvergence:
        # Fall back to a dense solve rather than fail the whole sample
        eigenvalue = np.linalg.eigvalsh(A.toarray())[-1]
    info['properties']['largest-eigenvalue'] = float(eigenvalue)

    edgelist = []
    with (graph_dir / f"{name}-edgelist.txt").open('w', encoding='utf-8') as f:
        for v1, v2 in graph.edges():
            n1 = node_to_int[v1]
            n2 = node_to_int[v2]
            if n1 > n2:
                n1, n2 = n2, n1
            f.write(f"{n1} {n2}\n")
            edgelist.append((n1, n2))

    info['vertex-name-to-int'] = node_to_int
    info['edgelist'] = edgelist

    with (graph_dir / f"{name}-info.json").open('w', encoding='utf-8') as f:
        json.dump(info, f, ensure_ascii=False, indent=4)

# Commented to avoid overwriting my current parameters.
#    with (graph_dir / f"{name}-params.yml").open('w', encoding='utf-8') as f:
#        yaml.safe_dump(params, f, default_flow_style=False, sort_keys=False)
