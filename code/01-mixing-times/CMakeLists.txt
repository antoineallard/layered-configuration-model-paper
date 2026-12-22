cmake_minimum_required(VERSION 3.15 FATAL_ERROR)
project(mixing-time)

set(CXX_STANDARD 20)
set(CXX_STANDARD_REQUIRED on)
set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -std=c++20")
set(CMAKE_CXX_FLAGS "-O3 -Wall -Wextra")

include_directories(../../lib/OnionGraphReshuffler/include)

set(PROGRAMS "mixing-time-sampler-cm" "mixing-time-sampler-ccm" "mixing-time-sampler-lcm")

foreach(program ${PROGRAMS})
    add_executable(${program} ${program}.cpp)
    target_link_libraries(${program}
                            "${CMAKE_SOURCE_DIR}/../../lib/OnionGraphReshuffler/build/libOgre.a")
endforeach()
