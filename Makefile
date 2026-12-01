CXX ?= c++
CXXFLAGS ?= -O3 -std=c++20 -Wall -Wextra -Wpedantic
.PHONY: all test clean
all: build/ann build/libags.so

build:
	mkdir -p $@

build/ann: src/index.hpp src/index.cpp src/main.cpp | build
	$(CXX) $(CXXFLAGS) src/index.cpp src/main.cpp -o $@

build/libags.so: src/index.hpp src/index.cpp src/interop.cpp | build
	$(CXX) $(CXXFLAGS) -fPIC -shared src/index.cpp src/interop.cpp -o $@

build/test: src/index.hpp src/index.cpp tests/test_index.cpp | build
	$(CXX) $(CXXFLAGS) -Isrc src/index.cpp tests/test_index.cpp -o $@

test: build/test build/ann
	./build/test

clean:
	rm -rf build
