#include <format>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>

#include "OnionGraphReshuffler/ccm_rewiring.h"

using namespace Ogre;
using namespace std;


int main(int argc, char* argv[]) {

   if (argc != 6) {
        cerr << "Error: wrong number of parameters." << endl;
        return 1;
    }

    string edgelist_filename = argv[1];
    string output_rootname = argv[2];
    double fraction_to_shuffle = atof(argv[3]);
    int num_iterations = atoi(argv[4]);
    int seed = atoi(argv[5]);

    CCM_rewiring ccm_shuffled_graph(edgelist_filename, seed);

    for(int i = 0; i < num_iterations; i++) {
        ccm_shuffled_graph.shuffle_edges(fraction_to_shuffle, false);
        ostringstream oss;
        oss << output_rootname << "-"
            << setfill('0') << setw(6) << i
            << "-edgelist.txt";
        ccm_shuffled_graph.write_edgelist(oss.str());
    }

    return 0;
}
