cmake_minimum_required(VERSION 3.25)

project(
	CardioHub
	VERSION 0.0.1
	LANGUAGES CXX
)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>DLL")

if("${PROJECT_SOURCE_DIR}" STREQUAL "${PROJECT_BINARY_DIR}")
	message(FATAL_ERROR "in-source builds are not allowed")
endif()

# CommonLibSSE-NG (maintained fork, git submodule). SE + AE only; no VR, no tests.
set(ENABLE_SKYRIM_SE ON CACHE BOOL "" FORCE)
set(ENABLE_SKYRIM_AE ON CACHE BOOL "" FORCE)
set(ENABLE_SKYRIM_VR OFF CACHE BOOL "" FORCE)
set(BUILD_TESTS OFF CACHE BOOL "" FORCE)
add_subdirectory(lib/commonlibsse-ng EXCLUDE_FROM_ALL)
# The fork only includes its add_commonlibsse_plugin() helper on the prebuilt-binary path;
# for a source build via add_subdirectory we include it ourselves.
include(lib/commonlibsse-ng/cmake/CommonLibSSE.cmake)

find_package(tomlplusplus CONFIG REQUIRED)

add_commonlibsse_plugin(
	${PROJECT_NAME}
	NAME "CardioHub"
	AUTHOR "Skyrim Cardio Hub contributors"
	SOURCES
		src/main.cpp
)

target_link_libraries(${PROJECT_NAME} PRIVATE tomlplusplus::tomlplusplus)
target_precompile_headers(${PROJECT_NAME} PRIVATE src/PCH.h)
target_compile_options(${PROJECT_NAME} PRIVATE /W4 /permissive- /utf-8)

install(TARGETS ${PROJECT_NAME} RUNTIME DESTINATION "SKSE/Plugins")
install(FILES config/CardioHub.toml DESTINATION "SKSE/Plugins")
