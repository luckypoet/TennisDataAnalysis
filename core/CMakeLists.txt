cmake_minimum_required(VERSION 3.25)
project(tennis_core LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(tennis_core STATIC
  src/geometry.cpp
  src/trajectory.cpp
  src/analyzer.cpp
  src/fit.cpp
)
target_include_directories(tennis_core PUBLIC include)

enable_testing()
add_executable(core_tests tests/test_core.cpp)
target_link_libraries(core_tests PRIVATE tennis_core)
add_test(NAME core_tests COMMAND core_tests)

add_executable(fit_tests tests/test_fit.cpp)
target_link_libraries(fit_tests PRIVATE tennis_core)
add_test(NAME fit_tests COMMAND fit_tests)

add_executable(analyze_cli tools/analyze_cli.cpp)
target_link_libraries(analyze_cli PRIVATE tennis_core)

add_executable(fit_cli tools/fit_cli.cpp)
target_link_libraries(fit_cli PRIVATE tennis_core)
