FROM ubuntu:22.04

# Install toolchain used to build pocketpy and the poc host.
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y \
    cmake \
    git \
    gcc \
    g++ \
    ninja-build \
    && rm -rf /var/lib/apt/lists/*

# Copy project sources into Linux container paths.
# Build context is repo root (d:\poc), so C sources are at "." and pocketpy is "./pocketpy".
COPY . /app/poc
COPY ./pocketpy /app/pocketpy

# Remove host-generated build directories/caches copied from Windows.
RUN rm -rf /app/poc/build /app/poc/pocketpy/build

# Build poc; CMakeLists links against sibling /app/pocketpy.
RUN cmake -S /app/poc -B /app/poc/build -G Ninja \
    && cmake --build /app/poc/build

# Runtime defaults.
WORKDIR /app/poc/build
CMD ["./poc"]
