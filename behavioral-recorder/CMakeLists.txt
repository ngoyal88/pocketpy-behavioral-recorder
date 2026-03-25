cmake_minimum_required(VERSION 3.15)
project(recorder_poc C)

set(CMAKE_C_STANDARD 11)

set(POCKETPY_DIR "${CMAKE_CURRENT_SOURCE_DIR}/pocketpy")
add_subdirectory("${POCKETPY_DIR}" pocketpy_build)

add_executable(poc main.c recorder.c)
target_link_libraries(poc pocketpy)
target_include_directories(poc PRIVATE "${POCKETPY_DIR}/include")