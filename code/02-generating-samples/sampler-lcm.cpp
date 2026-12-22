#include <format>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>

#include "OnionGraphReshuffler/lcm_rewiring.h"

using namespace Ogre;
using namespace std;


int main(int argc, char* argv[]) {

    if (argc != 7) {
        cerr << "Error: wrong number of parameters." << endl;
        return 1;
    }

    string edgelist_filename = argv[1];
    string output_rootname = argv[2];
    double fraction_to_shuffle = atof(argv[3]);
    int num_iterations = atoi(argv[4]);
    int seed = atoi(argv[5]);
    string swap_order = argv[6];
    cout << "Bonjour" << endl;
    LCM_rewiring lcm_shuffled_graph(edgelist_filename, seed);

    for(int i(0), k(atoi(argv[6])); i < num_iterations; i++) {
        lcm_shuffled_graph.shuffle_k_edges(k, fraction_to_shuffle, true);
        ostringstream oss;
        oss << output_rootname << "-"
            << setfill('0') << setw(6) << i
            << "-edgelist.txt";
        lcm_shuffled_graph.write_edgelist(oss.str());
    }

    return 0;
}
