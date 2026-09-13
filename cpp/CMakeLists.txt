cmake_minimum_required(VERSION 3.20)
project(HistoricalEngine CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_compile_definitions(NOMINMAX WIN32_LEAN_AND_MEAN)

# Include directory
include_directories(${CMAKE_CURRENT_SOURCE_DIR}/include)

# Source files
set(ENGINE_SOURCES
    src/rate_limiter.cpp
    src/job_queue.cpp
    src/validator.cpp
    src/aggregator.cpp
    src/metrics.cpp
    src/api_client.cpp
    src/engine.cpp
)

# Engine Static Library
add_library(historical_engine_lib STATIC ${ENGINE_SOURCES})

if (WIN32)
    target_link_libraries(historical_engine_lib PRIVATE winhttp)
endif()

# Standalone CLI Executable
add_executable(historical_engine_cli src/main.cpp)
target_link_libraries(historical_engine_cli PRIVATE historical_engine_lib)

if (WIN32)
    target_link_libraries(historical_engine_cli PRIVATE winhttp)
    target_link_options(historical_engine_cli PRIVATE -static)
endif()
